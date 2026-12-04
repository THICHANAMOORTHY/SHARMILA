# BatteryChain AI — Future Blockchain Integration Plan (Phase 11)

> **Current Phase Status:** Blockchain integration is **NOT ENABLED** (`BLOCKCHAIN_ENABLED=false`). No Solidity, Hardhat, Web3.py, or Ethers.js dependencies are installed, and no fake transaction hashes are generated.

---

## 1. Hybrid On-Chain / Off-Chain Architecture

| Data Class | Storage Location | Rationale |
|---|---|---|
| Raw sensor telemetry (5s intervals) | Supabase / PostgreSQL (`telemetry`) | High-frequency time-series data would be prohibitively expensive on-chain |
| Calculated analytics & ML predictions | Supabase / PostgreSQL (`battery_metrics`, `ml_predictions`) | Rapidly evolving computed state and research models |
| User profiles, PII, emails, credentials | Supabase / PostgreSQL (`profiles`) | Privacy compliance (GDPR/PII never stored on public ledger) |
| Lifecycle event hashes & ownership proofs | Ethereum / Sepolia Smart Contracts | Tamper-evident public auditability of battery provenance |

---

## 2. Current Off-Chain Preparation (`LifecycleIntegrityService`)

Implemented in [`backend/app/integrity/service.py`](backend/app/integrity/service.py):
- **Canonical Serialization (`schema_version = "1.0"`):** Deterministic JSON (`sort_keys=True, separators=(",", ":"), UTC ISO-8601 timestamps`) wrapped with `record_type`.
- **SHA-256 Digest:** Stored on every `lifecycle_events`, `maintenance_records`, and `recycling_records` row.
- **Transactional Outbox (`integrity_outbox`):** Every lifecycle event atomically writes an outbox record with reserved columns `tx_hash`, `chain_id`, `contract_address`, `block_number`, and state `not_enabled`.
- **Interface Abstraction:** `HashOutboxIntegrityService` is active now; `EthereumLifecycleIntegrityService` is reserved as an unimplemented stub for Phase 11.

---

## 3. Planned Smart Contracts (`blockchain/contracts/`)

1. **`AccessControlManager.sol`**
   - Inherits OpenZeppelin `AccessControl`.
   - Defines roles `MANUFACTURER_ROLE`, `DISTRIBUTOR_ROLE`, `SERVICE_CENTRE_ROLE`, `RECYCLER_ROLE`, `RELAYER_ROLE`.
2. **`BatteryRegistry.sol`**
   - `registerBattery(bytes32 batteryIdHash, string batteryCode, bytes32 specHash)`
   - Emits `BatteryRegistered(bytes32 indexed batteryIdHash, address indexed manufacturer, uint256 timestamp)`.
3. **`OwnershipManager.sol`**
   - Two-step on-chain transfer matching off-chain workflow: `initiateTransfer` -> `acceptTransfer` / `rejectTransfer`.
   - Emits `OwnershipTransferred`.
4. **`LifecycleManager.sol`**
   - `anchorLifecycleEvent(bytes32 batteryIdHash, uint8 stageCode, bytes32 canonicalRecordHash, string schemaVersion)`
   - Stores event hash merkle/sequence proof for maintenance, safety events, second-life assessments, and recycling certificates.

---

## 4. Synchronization & Outbox Worker Strategy

```mermaid
sequenceDiagram
    participant API as FastAPI Backend
    participant DB as Supabase PostgreSQL
    participant Worker as Phase 11 Relayer Worker
    participant Chain as Ethereum Sepolia

    API->>DB: Commit lifecycle_event + integrity_outbox (status='pending')
    Worker->>DB: Poll pending outbox rows (FOR UPDATE SKIP LOCKED)
    Worker->>Chain: Submit anchorLifecycleEvent(batteryIdHash, recordHash)
    Chain-->>Worker: tx_hash (status='submitted')
    Chain-->>Worker: Block confirmation (status='confirmed', block_number)
    Worker->>DB: Update integrity_outbox + lifecycle_events.integrity_status
```

- **Retry & Idempotency:** Exponential backoff with nonce management and on-chain duplicate hash checks (`mapping(bytes32 => bool) anchoredHashes`).
- **Transaction States:** `not_enabled` -> `pending` -> `submitted` -> `confirmed` / `failed`.

---

## 5. Planned Phase 11 API Additions

- `GET /api/v1/integrity/{battery_id}/verify` — Recomputes canonical SHA-256 from DB record and verifies presence on-chain via `Web3.py`.
- `POST /api/v1/integrity/outbox/retry` — Admin retry trigger for `failed` blockchain submissions.

---

## 6. Security Considerations

- **Private Key Custody:** Relayer signing keys stored in KMS/HSM or dedicated backend secret manager—never in frontend or `.env` templates committed to Git.
- **No PII On-Chain:** Only opaque `battery_id` UUID hashes and SHA-256 payload digests are anchored; owner emails and names remain off-chain.
- **Testnet First:** Deploy and audit on Ethereum Sepolia testnet using Hardhat + OpenZeppelin Contracts v5 before any mainnet consideration.
