import { buildModule } from "@nomicfoundation/hardhat-ignition/modules";

export default buildModule("BatteryLifecycleModule", (m) => {
  const initialAdmin = m.getAccount(0);
  const batteryLifecycle = m.contract("BatteryLifecycle", [initialAdmin]);

  return { batteryLifecycle };
});
