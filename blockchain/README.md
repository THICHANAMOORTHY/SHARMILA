# BatteryChain AI — Future Blockchain Integration Module

> **Status:** Reserved for Future Phase (Phase 11). **Not installed or active in the current build.**

## Purpose
This directory is reserved for future Ethereum/Sepolia smart contract integration that will anchor SHA-256 hashes of critical battery lifecycle events, ownership transfers, maintenance records, second-life assessments, and recycling certificates produced by `LifecycleIntegrityService` (`backend/app/integrity/`).

## Planned Contracts
- `BatteryRegistry.sol` — On-chain battery identity and manufacturer attestation
- `OwnershipManager.sol` — Authorized ownership transfer anchoring
- `LifecycleManager.sol` — Lifecycle stage & event hash verification
- `AccessControlManager.sol` — Role permissions aligned with BatteryChain AI RBAC

## Current Behaviour
- `BLOCKCHAIN_ENABLED=false`
- No Solidity, Hardhat, Web3.py, or Ethers.js dependencies are installed.
- The backend uses `HashOutboxIntegrityService` to generate deterministic canonical SHA-256 record hashes and stage events in the `integrity_outbox` table.
- The UI explicitly displays: **"Blockchain verification not enabled."**

See [BLOCKCHAIN_INTEGRATION_PLAN.md](../BLOCKCHAIN_INTEGRATION_PLAN.md) for the complete architecture, API contract, synchronization strategy, and security model.
