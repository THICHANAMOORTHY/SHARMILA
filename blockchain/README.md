# BatteryChain AI — Blockchain Module

Hardhat + Solidity smart contract workspace for anchoring EV battery identities, ownership transfers, lifecycle stage transitions, maintenance hashes, AI SOH health assessments, safety events, second-life evaluations, and recycling records on-chain.

## Structure

- `contracts/BatteryLifecycle.sol` — OpenZeppelin `AccessControl`-protected lifecycle contract
- `ignition/modules/BatteryLifecycle.ts` — Hardhat Ignition deployment module
- `test/BatteryLifecycle.ts` — TypeScript Mocha/Chai/Ethers unit tests
- `hardhat.config.ts` — Hardhat `2.19.5` config with `localhost` (`http://127.0.0.1:8545`, `chainId: 31337`) and `solc` `0.8.24` (`solcjs`)

## Quick Start

Install dependencies:

```powershell
cd blockchain
npm install
```

Run local Ethereum node (Terminal 1):

```powershell
npx hardhat node
```

Compile, test, and deploy (Terminal 2):

```powershell
npx hardhat compile
npx hardhat test
npx hardhat ignition deploy ignition/modules/BatteryLifecycle.ts --network localhost
```

*(On Windows PowerShell with script execution restricted, use `npx.cmd` or run `npm.cmd run node` / `compile` / `test` / `deploy` from the workspace root.)*

## FastAPI Backend Connection

See [backend/app/blockchain/connection.py](../backend/app/blockchain/connection.py) (`BlockchainConnection` / `get_blockchain_connection()`), which connects via `web3.py` to `http://127.0.0.1:8545` and automatically loads the compiled ABI and Ignition deployment address for Chain ID `31337`.
