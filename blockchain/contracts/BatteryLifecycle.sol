// SPDX-License-Identifier: MIT
pragma solidity ^0.8.20;

import {AccessControl} from "@openzeppelin/contracts/access/AccessControl.sol";

/**
 * @title BatteryLifecycle
 * @notice Tracks EV battery identity, ownership transfers, lifecycle stages,
 *         maintenance, AI health assessments, safety events, second-life usage,
 *         recycling records, and cryptographic record integrity verification.
 */
contract BatteryLifecycle is AccessControl {
    bytes32 public constant MANUFACTURER_ROLE = keccak256("MANUFACTURER_ROLE");
    bytes32 public constant SERVICE_PROVIDER_ROLE = keccak256("SERVICE_PROVIDER_ROLE");
    bytes32 public constant DIAGNOSTIC_ROLE = keccak256("DIAGNOSTIC_ROLE");
    bytes32 public constant SECOND_LIFE_ROLE = keccak256("SECOND_LIFE_ROLE");
    bytes32 public constant RECYCLER_ROLE = keccak256("RECYCLER_ROLE");
    bytes32 public constant OPERATOR_ROLE = keccak256("OPERATOR_ROLE");

    enum LifecycleStage {
        Manufactured,
        ActiveUse,
        Maintenance,
        SecondLife,
        EndOfLife,
        Recycled
    }

    enum RecordType {
        Registration,
        Maintenance,
        HealthAssessment,
        SafetyEvent,
        SecondLife,
        Recycling
    }

    struct Battery {
        string batteryId;
        string chemistry;
        uint256 nominalCapacityWh;
        string manufacturer;
        uint256 manufacturedAt;
        address currentOwner;
        address pendingOwner;
        LifecycleStage stage;
        uint16 latestSohBps; // State of Health in basis points (10000 = 100.00%)
        bool exists;
    }

    struct RecordProof {
        bool exists;
        RecordType recordType;
        uint256 timestamp;
        address recordedBy;
    }

    struct MaintenanceRecord {
        bytes32 recordHash;
        string summary;
        uint256 timestamp;
        address recordedBy;
    }

    struct HealthAssessment {
        uint16 sohBps;
        bytes32 reportHash;
        uint256 timestamp;
        address assessedBy;
    }

    struct SafetyEvent {
        string eventType;
        uint8 severity; // 1 = Low, 2 = Medium, 3 = High, 4 = Critical
        bytes32 eventHash;
        uint256 timestamp;
        address reportedBy;
    }

    struct SecondLifeRecord {
        string applicationType;
        uint16 sohBps;
        bytes32 assessmentHash;
        uint256 timestamp;
        address assessedBy;
    }

    struct RecyclingRecord {
        string facilityId;
        uint16 recoveryRateBps; // Material recovery percentage in basis points (0..10000)
        bytes32 certificateHash;
        uint256 timestamp;
        address recycledBy;
        bool exists;
    }

    mapping(bytes32 batteryKey => Battery) private _batteries;
    bytes32[] private _batteryKeys;

    mapping(bytes32 batteryKey => mapping(bytes32 recordHash => RecordProof)) private _recordProofs;
    mapping(bytes32 batteryKey => bytes32[]) private _batteryRecordHashes;

    mapping(bytes32 batteryKey => MaintenanceRecord[]) private _maintenanceRecords;
    mapping(bytes32 batteryKey => HealthAssessment[]) private _healthAssessments;
    mapping(bytes32 batteryKey => SafetyEvent[]) private _safetyEvents;
    mapping(bytes32 batteryKey => SecondLifeRecord[]) private _secondLifeRecords;
    mapping(bytes32 batteryKey => RecyclingRecord) private _recyclingRecords;

    event BatteryRegistered(
        string indexed batteryIdIndexed,
        string batteryId,
        address indexed owner,
        string chemistry,
        uint256 nominalCapacityWh,
        bytes32 metadataHash,
        uint256 timestamp
    );
    event TransferInitiated(
        string indexed batteryIdIndexed,
        string batteryId,
        address indexed from,
        address indexed to,
        uint256 timestamp
    );
    event TransferAccepted(
        string indexed batteryIdIndexed,
        string batteryId,
        address indexed previousOwner,
        address indexed newOwner,
        uint256 timestamp
    );
    event LifecycleStageUpdated(
        string indexed batteryIdIndexed,
        string batteryId,
        LifecycleStage previousStage,
        LifecycleStage newStage,
        address indexed updatedBy,
        uint256 timestamp
    );
    event MaintenanceRecorded(
        string indexed batteryIdIndexed,
        string batteryId,
        bytes32 indexed recordHash,
        string summary,
        address indexed recordedBy,
        uint256 timestamp
    );
    event HealthAssessmentRecorded(
        string indexed batteryIdIndexed,
        string batteryId,
        uint16 sohBps,
        bytes32 indexed reportHash,
        address indexed assessedBy,
        uint256 timestamp
    );
    event SafetyEventRecorded(
        string indexed batteryIdIndexed,
        string batteryId,
        string eventType,
        uint8 severity,
        bytes32 indexed eventHash,
        address indexed reportedBy,
        uint256 timestamp
    );
    event SecondLifeRecorded(
        string indexed batteryIdIndexed,
        string batteryId,
        string applicationType,
        uint16 sohBps,
        bytes32 indexed assessmentHash,
        address indexed assessedBy,
        uint256 timestamp
    );
    event RecyclingRecorded(
        string indexed batteryIdIndexed,
        string batteryId,
        string facilityId,
        uint16 recoveryRateBps,
        bytes32 indexed certificateHash,
        address indexed recycledBy,
        uint256 timestamp
    );

    error BatteryAlreadyExists(string batteryId);
    error BatteryNotFound(string batteryId);
    error InvalidInput(string reason);
    error NotBatteryOwner(address caller, address owner);
    error NotPendingOwner(address caller, address pendingOwner);
    error NoPendingTransfer(string batteryId);
    error AlreadyRecycled(string batteryId);
    error RecordAlreadyExists(bytes32 recordHash);
    error UnauthorizedLifecycleUpdate(address caller);

    constructor(address initialAdmin) {
        address admin = initialAdmin == address(0) ? msg.sender : initialAdmin;
        _grantRole(DEFAULT_ADMIN_ROLE, admin);
        _grantRole(MANUFACTURER_ROLE, admin);
        _grantRole(SERVICE_PROVIDER_ROLE, admin);
        _grantRole(DIAGNOSTIC_ROLE, admin);
        _grantRole(SECOND_LIFE_ROLE, admin);
        _grantRole(RECYCLER_ROLE, admin);
        _grantRole(OPERATOR_ROLE, admin);
    }

    function _batteryKey(string memory batteryId) private pure returns (bytes32) {
        return keccak256(bytes(batteryId));
    }

    function _requireBatteryExists(string memory batteryId) private view returns (bytes32 key) {
        if (bytes(batteryId).length == 0) {
            revert InvalidInput("batteryId cannot be empty");
        }
        key = _batteryKey(batteryId);
        if (!_batteries[key].exists) {
            revert BatteryNotFound(batteryId);
        }
    }

    function _storeRecordProof(
        bytes32 key,
        bytes32 recordHash,
        RecordType recordType,
        address recorder
    ) private {
        if (recordHash == bytes32(0)) {
            revert InvalidInput("recordHash cannot be zero");
        }
        if (_recordProofs[key][recordHash].exists) {
            revert RecordAlreadyExists(recordHash);
        }
        _recordProofs[key][recordHash] = RecordProof({
            exists: true,
            recordType: recordType,
            timestamp: block.timestamp,
            recordedBy: recorder
        });
        _batteryRecordHashes[key].push(recordHash);
    }

    /**
     * @notice Register a new EV battery identity on-chain.
     */
    function registerBattery(
        string calldata batteryId,
        string calldata chemistry,
        uint256 nominalCapacityWh,
        string calldata manufacturer,
        address initialOwner,
        bytes32 metadataHash
    ) external onlyRole(MANUFACTURER_ROLE) {
        if (bytes(batteryId).length == 0) revert InvalidInput("batteryId cannot be empty");
        if (bytes(chemistry).length == 0) revert InvalidInput("chemistry cannot be empty");
        if (nominalCapacityWh == 0) revert InvalidInput("nominalCapacityWh must be > 0");
        if (bytes(manufacturer).length == 0) revert InvalidInput("manufacturer cannot be empty");
        if (initialOwner == address(0)) revert InvalidInput("initialOwner cannot be zero");

        bytes32 key = _batteryKey(batteryId);
        if (_batteries[key].exists) {
            revert BatteryAlreadyExists(batteryId);
        }

        _batteries[key] = Battery({
            batteryId: batteryId,
            chemistry: chemistry,
            nominalCapacityWh: nominalCapacityWh,
            manufacturer: manufacturer,
            manufacturedAt: block.timestamp,
            currentOwner: initialOwner,
            pendingOwner: address(0),
            stage: LifecycleStage.Manufactured,
            latestSohBps: 10000,
            exists: true
        });
        _batteryKeys.push(key);

        if (metadataHash != bytes32(0)) {
            _storeRecordProof(key, metadataHash, RecordType.Registration, msg.sender);
        }

        emit BatteryRegistered(
            batteryId,
            batteryId,
            initialOwner,
            chemistry,
            nominalCapacityWh,
            metadataHash,
            block.timestamp
        );
    }

    /**
     * @notice Initiate a two-step ownership transfer to `newOwner`.
     */
    function initiateTransfer(
        string calldata batteryId,
        address newOwner
    ) external {
        bytes32 key = _requireBatteryExists(batteryId);
        Battery storage battery = _batteries[key];

        if (msg.sender != battery.currentOwner) {
            revert NotBatteryOwner(msg.sender, battery.currentOwner);
        }
        if (battery.stage == LifecycleStage.Recycled) {
            revert AlreadyRecycled(batteryId);
        }
        if (newOwner == address(0) || newOwner == battery.currentOwner) {
            revert InvalidInput("invalid newOwner");
        }

        battery.pendingOwner = newOwner;

        emit TransferInitiated(batteryId, batteryId, msg.sender, newOwner, block.timestamp);
    }

    /**
     * @notice Accept a pending ownership transfer.
     */
    function acceptTransfer(string calldata batteryId) external {
        bytes32 key = _requireBatteryExists(batteryId);
        Battery storage battery = _batteries[key];

        if (battery.pendingOwner == address(0)) {
            revert NoPendingTransfer(batteryId);
        }
        if (msg.sender != battery.pendingOwner) {
            revert NotPendingOwner(msg.sender, battery.pendingOwner);
        }

        address previousOwner = battery.currentOwner;
        battery.currentOwner = msg.sender;
        battery.pendingOwner = address(0);

        emit TransferAccepted(batteryId, batteryId, previousOwner, msg.sender, block.timestamp);
    }

    /**
     * @notice Update the battery's current lifecycle stage.
     */
    function updateLifecycleStage(
        string calldata batteryId,
        LifecycleStage newStage
    ) external {
        bytes32 key = _requireBatteryExists(batteryId);
        Battery storage battery = _batteries[key];

        bool isAuthorized = msg.sender == battery.currentOwner ||
            hasRole(OPERATOR_ROLE, msg.sender) ||
            hasRole(DEFAULT_ADMIN_ROLE, msg.sender);
        if (!isAuthorized) {
            revert UnauthorizedLifecycleUpdate(msg.sender);
        }
        if (battery.stage == LifecycleStage.Recycled) {
            revert AlreadyRecycled(batteryId);
        }

        LifecycleStage previousStage = battery.stage;
        battery.stage = newStage;

        emit LifecycleStageUpdated(
            batteryId,
            batteryId,
            previousStage,
            newStage,
            msg.sender,
            block.timestamp
        );
    }

    /**
     * @notice Record a maintenance event hash and summary.
     */
    function recordMaintenance(
        string calldata batteryId,
        bytes32 recordHash,
        string calldata summary
    ) external onlyRole(SERVICE_PROVIDER_ROLE) {
        bytes32 key = _requireBatteryExists(batteryId);
        if (_batteries[key].stage == LifecycleStage.Recycled) {
            revert AlreadyRecycled(batteryId);
        }
        if (bytes(summary).length == 0) {
            revert InvalidInput("summary cannot be empty");
        }

        _storeRecordProof(key, recordHash, RecordType.Maintenance, msg.sender);
        _maintenanceRecords[key].push(
            MaintenanceRecord({
                recordHash: recordHash,
                summary: summary,
                timestamp: block.timestamp,
                recordedBy: msg.sender
            })
        );

        emit MaintenanceRecorded(
            batteryId,
            batteryId,
            recordHash,
            summary,
            msg.sender,
            block.timestamp
        );
    }

    /**
     * @notice Record an AI-estimated State of Health (SOH) and health report hash.
     */
    function recordHealthAssessment(
        string calldata batteryId,
        uint16 sohBps,
        bytes32 reportHash
    ) external onlyRole(DIAGNOSTIC_ROLE) {
        bytes32 key = _requireBatteryExists(batteryId);
        if (_batteries[key].stage == LifecycleStage.Recycled) {
            revert AlreadyRecycled(batteryId);
        }
        if (sohBps > 10000) {
            revert InvalidInput("sohBps cannot exceed 10000");
        }

        _storeRecordProof(key, reportHash, RecordType.HealthAssessment, msg.sender);
        _batteries[key].latestSohBps = sohBps;
        _healthAssessments[key].push(
            HealthAssessment({
                sohBps: sohBps,
                reportHash: reportHash,
                timestamp: block.timestamp,
                assessedBy: msg.sender
            })
        );

        emit HealthAssessmentRecorded(
            batteryId,
            batteryId,
            sohBps,
            reportHash,
            msg.sender,
            block.timestamp
        );
    }

    /**
     * @notice Record a significant abnormal safety event (e.g., thermal runaway risk, overvoltage).
     */
    function recordSafetyEvent(
        string calldata batteryId,
        string calldata eventType,
        uint8 severity,
        bytes32 eventHash
    ) external onlyRole(DIAGNOSTIC_ROLE) {
        bytes32 key = _requireBatteryExists(batteryId);
        if (_batteries[key].stage == LifecycleStage.Recycled) {
            revert AlreadyRecycled(batteryId);
        }
        if (bytes(eventType).length == 0) {
            revert InvalidInput("eventType cannot be empty");
        }
        if (severity == 0 || severity > 4) {
            revert InvalidInput("severity must be between 1 and 4");
        }

        _storeRecordProof(key, eventHash, RecordType.SafetyEvent, msg.sender);
        _safetyEvents[key].push(
            SafetyEvent({
                eventType: eventType,
                severity: severity,
                eventHash: eventHash,
                timestamp: block.timestamp,
                reportedBy: msg.sender
            })
        );

        emit SafetyEventRecorded(
            batteryId,
            batteryId,
            eventType,
            severity,
            eventHash,
            msg.sender,
            block.timestamp
        );
    }

    /**
     * @notice Record a second-life repurposing assessment and transition stage to SecondLife.
     */
    function recordSecondLife(
        string calldata batteryId,
        string calldata applicationType,
        uint16 sohBps,
        bytes32 assessmentHash
    ) external onlyRole(SECOND_LIFE_ROLE) {
        bytes32 key = _requireBatteryExists(batteryId);
        Battery storage battery = _batteries[key];
        if (battery.stage == LifecycleStage.Recycled) {
            revert AlreadyRecycled(batteryId);
        }
        if (bytes(applicationType).length == 0) {
            revert InvalidInput("applicationType cannot be empty");
        }
        if (sohBps > 10000) {
            revert InvalidInput("sohBps cannot exceed 10000");
        }

        _storeRecordProof(key, assessmentHash, RecordType.SecondLife, msg.sender);
        battery.latestSohBps = sohBps;
        if (battery.stage != LifecycleStage.SecondLife) {
            LifecycleStage previousStage = battery.stage;
            battery.stage = LifecycleStage.SecondLife;
            emit LifecycleStageUpdated(
                batteryId,
                batteryId,
                previousStage,
                LifecycleStage.SecondLife,
                msg.sender,
                block.timestamp
            );
        }

        _secondLifeRecords[key].push(
            SecondLifeRecord({
                applicationType: applicationType,
                sohBps: sohBps,
                assessmentHash: assessmentHash,
                timestamp: block.timestamp,
                assessedBy: msg.sender
            })
        );

        emit SecondLifeRecorded(
            batteryId,
            batteryId,
            applicationType,
            sohBps,
            assessmentHash,
            msg.sender,
            block.timestamp
        );
    }

    /**
     * @notice Record final battery recycling and transition stage to Recycled.
     */
    function recordRecycling(
        string calldata batteryId,
        string calldata facilityId,
        uint16 recoveryRateBps,
        bytes32 certificateHash
    ) external onlyRole(RECYCLER_ROLE) {
        bytes32 key = _requireBatteryExists(batteryId);
        Battery storage battery = _batteries[key];
        if (battery.stage == LifecycleStage.Recycled || _recyclingRecords[key].exists) {
            revert AlreadyRecycled(batteryId);
        }
        if (bytes(facilityId).length == 0) {
            revert InvalidInput("facilityId cannot be empty");
        }
        if (recoveryRateBps > 10000) {
            revert InvalidInput("recoveryRateBps cannot exceed 10000");
        }

        _storeRecordProof(key, certificateHash, RecordType.Recycling, msg.sender);

        LifecycleStage previousStage = battery.stage;
        battery.stage = LifecycleStage.Recycled;
        battery.pendingOwner = address(0);

        _recyclingRecords[key] = RecyclingRecord({
            facilityId: facilityId,
            recoveryRateBps: recoveryRateBps,
            certificateHash: certificateHash,
            timestamp: block.timestamp,
            recycledBy: msg.sender,
            exists: true
        });

        emit LifecycleStageUpdated(
            batteryId,
            batteryId,
            previousStage,
            LifecycleStage.Recycled,
            msg.sender,
            block.timestamp
        );
        emit RecyclingRecorded(
            batteryId,
            batteryId,
            facilityId,
            recoveryRateBps,
            certificateHash,
            msg.sender,
            block.timestamp
        );
    }

    /**
     * @notice Verify whether a record hash is anchored on-chain for a given battery.
     */
    function verifyRecord(
        string calldata batteryId,
        bytes32 recordHash
    )
        external
        view
        returns (
            bool verified,
            RecordType recordType,
            uint256 timestamp,
            address recordedBy
        )
    {
        bytes32 key = _requireBatteryExists(batteryId);
        RecordProof storage proof = _recordProofs[key][recordHash];
        return (proof.exists, proof.recordType, proof.timestamp, proof.recordedBy);
    }

    function getBattery(string calldata batteryId) external view returns (Battery memory) {
        bytes32 key = _requireBatteryExists(batteryId);
        return _batteries[key];
    }

    function getBatteryRecordHashes(string calldata batteryId) external view returns (bytes32[] memory) {
        bytes32 key = _requireBatteryExists(batteryId);
        return _batteryRecordHashes[key];
    }

    function getMaintenanceRecords(string calldata batteryId) external view returns (MaintenanceRecord[] memory) {
        bytes32 key = _requireBatteryExists(batteryId);
        return _maintenanceRecords[key];
    }

    function getHealthAssessments(string calldata batteryId) external view returns (HealthAssessment[] memory) {
        bytes32 key = _requireBatteryExists(batteryId);
        return _healthAssessments[key];
    }

    function getSafetyEvents(string calldata batteryId) external view returns (SafetyEvent[] memory) {
        bytes32 key = _requireBatteryExists(batteryId);
        return _safetyEvents[key];
    }

    function getSecondLifeRecords(string calldata batteryId) external view returns (SecondLifeRecord[] memory) {
        bytes32 key = _requireBatteryExists(batteryId);
        return _secondLifeRecords[key];
    }

    function getRecyclingRecord(string calldata batteryId) external view returns (RecyclingRecord memory) {
        bytes32 key = _requireBatteryExists(batteryId);
        return _recyclingRecords[key];
    }

    function getTotalBatteries() external view returns (uint256) {
        return _batteryKeys.length;
    }
}
