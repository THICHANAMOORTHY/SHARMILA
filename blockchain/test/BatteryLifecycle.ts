import { expect } from "chai";
import { ethers } from "hardhat";

describe("BatteryLifecycle", function () {
  async function deployFixture() {
    const [admin, manufacturer, serviceProvider, diagnostic, secondLifeAssessor, recycler, owner1, owner2, outsider] =
      await ethers.getSigners();

    const contract = await ethers.deployContract("BatteryLifecycle", [admin.address]);

    const MANUFACTURER_ROLE = await contract.MANUFACTURER_ROLE();
    const SERVICE_PROVIDER_ROLE = await contract.SERVICE_PROVIDER_ROLE();
    const DIAGNOSTIC_ROLE = await contract.DIAGNOSTIC_ROLE();
    const SECOND_LIFE_ROLE = await contract.SECOND_LIFE_ROLE();
    const RECYCLER_ROLE = await contract.RECYCLER_ROLE();

    await contract.connect(admin).grantRole(MANUFACTURER_ROLE, manufacturer.address);
    await contract.connect(admin).grantRole(SERVICE_PROVIDER_ROLE, serviceProvider.address);
    await contract.connect(admin).grantRole(DIAGNOSTIC_ROLE, diagnostic.address);
    await contract.connect(admin).grantRole(SECOND_LIFE_ROLE, secondLifeAssessor.address);
    await contract.connect(admin).grantRole(RECYCLER_ROLE, recycler.address);

    return {
      contract,
      admin,
      manufacturer,
      serviceProvider,
      diagnostic,
      secondLifeAssessor,
      recycler,
      owner1,
      owner2,
      outsider,
      MANUFACTURER_ROLE,
      SERVICE_PROVIDER_ROLE,
      DIAGNOSTIC_ROLE,
      SECOND_LIFE_ROLE,
      RECYCLER_ROLE,
    };
  }

  it("registers a battery, enforces AccessControl, and verifies registration metadata hash", async function () {
    const { contract, manufacturer, owner1, outsider, MANUFACTURER_ROLE } = await deployFixture();
    const metadataHash = ethers.keccak256(ethers.toUtf8Bytes("bat-spec-v1"));

    await expect(
      contract
        .connect(outsider)
        .registerBattery("BAT-001", "NMC811", 75000n, "BatteryChain OEM", owner1.address, metadataHash),
    )
      .to.be.revertedWithCustomError(contract, "AccessControlUnauthorizedAccount")
      .withArgs(outsider.address, MANUFACTURER_ROLE);

    await expect(
      contract
        .connect(manufacturer)
        .registerBattery("BAT-001", "NMC811", 75000n, "BatteryChain OEM", owner1.address, metadataHash),
    ).to.emit(contract, "BatteryRegistered");

    const battery = await contract.getBattery("BAT-001");
    expect(battery.batteryId).to.equal("BAT-001");
    expect(battery.chemistry).to.equal("NMC811");
    expect(battery.nominalCapacityWh).to.equal(75000n);
    expect(battery.currentOwner).to.equal(owner1.address);
    expect(battery.latestSohBps).to.equal(10000);
    expect(battery.stage).to.equal(0n); // Manufactured

    const [verified, recordType, , recordedBy] = await contract.verifyRecord("BAT-001", metadataHash);
    expect(verified).to.equal(true);
    expect(recordType).to.equal(0n); // Registration
    expect(recordedBy).to.equal(manufacturer.address);
  });

  it("handles two-step ownership transfer and lifecycle stage updates", async function () {
    const { contract, manufacturer, owner1, owner2, outsider } = await deployFixture();
    await contract
      .connect(manufacturer)
      .registerBattery("BAT-002", "LFP", 60000n, "BatteryChain OEM", owner1.address, ethers.ZeroHash);

    await expect(contract.connect(outsider).initiateTransfer("BAT-002", owner2.address)).to.be.revertedWithCustomError(
      contract,
      "NotBatteryOwner",
    );

    await expect(contract.connect(owner1).initiateTransfer("BAT-002", owner2.address)).to.emit(
      contract,
      "TransferInitiated",
    );

    await expect(contract.connect(outsider).acceptTransfer("BAT-002")).to.be.revertedWithCustomError(
      contract,
      "NotPendingOwner",
    );

    await expect(contract.connect(owner2).acceptTransfer("BAT-002")).to.emit(contract, "TransferAccepted");

    const battery = await contract.getBattery("BAT-002");
    expect(battery.currentOwner).to.equal(owner2.address);
    expect(battery.pendingOwner).to.equal(ethers.ZeroAddress);

    await expect(contract.connect(owner2).updateLifecycleStage("BAT-002", 1)) // ActiveUse
      .to.emit(contract, "LifecycleStageUpdated");
  });

  it("records maintenance, health assessment, safety events, second life, and recycling with hash verification", async function () {
    const { contract, manufacturer, serviceProvider, diagnostic, secondLifeAssessor, recycler, owner1, outsider } =
      await deployFixture();

    await contract
      .connect(manufacturer)
      .registerBattery("BAT-003", "NMC811", 82000n, "BatteryChain OEM", owner1.address, ethers.ZeroHash);

    const maintHash = ethers.keccak256(ethers.toUtf8Bytes("maint-report-1"));
    const healthHash = ethers.keccak256(ethers.toUtf8Bytes("soh-8850"));
    const safetyHash = ethers.keccak256(ethers.toUtf8Bytes("thermal-spike-1"));
    const secondLifeHash = ethers.keccak256(ethers.toUtf8Bytes("grid-storage-eval"));
    const recycleHash = ethers.keccak256(ethers.toUtf8Bytes("recycle-cert-99"));

    await expect(
      contract.connect(serviceProvider).recordMaintenance("BAT-003", maintHash, "Thermal paste & BMS firmware update"),
    ).to.emit(contract, "MaintenanceRecorded");

    await expect(contract.connect(diagnostic).recordHealthAssessment("BAT-003", 8850, healthHash)).to.emit(
      contract,
      "HealthAssessmentRecorded",
    );

    await expect(contract.connect(diagnostic).recordSafetyEvent("BAT-003", "OverTemperature", 3, safetyHash)).to.emit(
      contract,
      "SafetyEventRecorded",
    );

    await expect(
      contract.connect(secondLifeAssessor).recordSecondLife("BAT-003", "Stationary Grid Storage", 7400, secondLifeHash),
    ).to.emit(contract, "SecondLifeRecorded");

    await expect(contract.connect(outsider).recordRecycling("BAT-003", "FAC-01", 9500, recycleHash)).to.be.reverted;

    await expect(contract.connect(recycler).recordRecycling("BAT-003", "FAC-01", 9500, recycleHash)).to.emit(
      contract,
      "RecyclingRecorded",
    );

    const battery = await contract.getBattery("BAT-003");
    expect(battery.stage).to.equal(5n); // Recycled
    expect(battery.latestSohBps).to.equal(7400);

    for (const [hash, expectedType] of [
      [maintHash, 1n],
      [healthHash, 2n],
      [safetyHash, 3n],
      [secondLifeHash, 4n],
      [recycleHash, 5n],
    ] as const) {
      const [verified, recordType] = await contract.verifyRecord("BAT-003", hash);
      expect(verified).to.equal(true);
      expect(recordType).to.equal(expectedType);
    }

    const [unverified] = await contract.verifyRecord("BAT-003", ethers.keccak256(ethers.toUtf8Bytes("tampered")));
    expect(unverified).to.equal(false);
  });
});
