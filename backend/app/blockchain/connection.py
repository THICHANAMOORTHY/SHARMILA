"""Web3 connection manager for connecting FastAPI with the BatteryLifecycle smart contract."""

from __future__ import annotations

import json
import os
from functools import lru_cache
from pathlib import Path
from typing import Any

from web3 import Web3
from web3.contract import Contract

DEFAULT_RPC_URL = "http://127.0.0.1:8545"
DEFAULT_CHAIN_ID = 31337
IGNITION_MODULE_KEY = "BatteryLifecycleModule#BatteryLifecycle"

# Resolve project root relative to backend/app/blockchain/connection.py
PROJECT_ROOT = Path(__file__).resolve().parents[3]
DEFAULT_ARTIFACT_PATH = (
    PROJECT_ROOT
    / "blockchain"
    / "artifacts"
    / "contracts"
    / "BatteryLifecycle.sol"
    / "BatteryLifecycle.json"
)
DEFAULT_IGNITION_DEPLOYMENTS_DIR = (
    PROJECT_ROOT / "blockchain" / "ignition" / "deployments"
)


class BlockchainConnectionError(RuntimeError):
    """Raised when the blockchain node or deployed contract cannot be accessed."""


class BlockchainConnection:
    """Manages the Web3 provider and BatteryLifecycle contract instance."""

    def __init__(
        self,
        rpc_url: str | None = None,
        contract_address: str | None = None,
        abi_path: str | Path | None = None,
        chain_id: int | None = None,
        private_key: str | None = None,
    ) -> None:
        self.rpc_url = rpc_url or os.getenv("BLOCKCHAIN_RPC_URL", DEFAULT_RPC_URL)
        self.chain_id = chain_id or int(
            os.getenv("BLOCKCHAIN_CHAIN_ID", str(DEFAULT_CHAIN_ID))
        )
        self.abi_path = Path(
            abi_path or os.getenv("CONTRACT_ABI_PATH", str(DEFAULT_ARTIFACT_PATH))
        )
        self.private_key = private_key or os.getenv("BLOCKCHAIN_PRIVATE_KEY")
        self._explicit_address = contract_address or os.getenv(
            "BATTERY_CONTRACT_ADDRESS"
        )

        self.w3 = Web3(Web3.HTTPProvider(self.rpc_url))
        self._abi: list[dict[str, Any]] | None = None
        self._contract: Contract | None = None

    def is_connected(self) -> bool:
        """Return True if the JSON-RPC node is reachable."""
        return bool(self.w3.is_connected())

    def load_abi(self) -> list[dict[str, Any]]:
        """Load the BatteryLifecycle contract ABI from the Hardhat artifact."""
        if self._abi is not None:
            return self._abi
        if not self.abi_path.exists():
            raise BlockchainConnectionError(
                f"Contract ABI artifact not found at {self.abi_path}. "
                "Run `npx hardhat compile` inside blockchain/ first."
            )
        artifact = json.loads(self.abi_path.read_text(encoding="utf-8"))
        abi = artifact.get("abi")
        if not isinstance(abi, list):
            raise BlockchainConnectionError(
                f"Invalid ABI format in artifact {self.abi_path}."
            )
        self._abi = abi
        return abi

    def resolve_contract_address(self) -> str:
        """Resolve the deployed BatteryLifecycle contract address from env or Ignition artifacts."""
        if self._explicit_address:
            return self.w3.to_checksum_address(self._explicit_address)

        deployed_file = (
            DEFAULT_IGNITION_DEPLOYMENTS_DIR
            / f"chain-{self.chain_id}"
            / "deployed_addresses.json"
        )
        if not deployed_file.exists():
            raise BlockchainConnectionError(
                f"No deployed address configured and Ignition deployment file not found at {deployed_file}. "
                "Deploy the contract with Hardhat Ignition or set BATTERY_CONTRACT_ADDRESS."
            )
        deployments = json.loads(deployed_file.read_text(encoding="utf-8"))
        address = deployments.get(IGNITION_MODULE_KEY)
        if not address:
            raise BlockchainConnectionError(
                f"Deployment key '{IGNITION_MODULE_KEY}' missing in {deployed_file}."
            )
        return self.w3.to_checksum_address(address)

    @property
    def contract(self) -> Contract:
        """Return the bound Web3 Contract instance, loading ABI and address lazily."""
        if self._contract is None:
            if not self.is_connected():
                raise BlockchainConnectionError(
                    f"Unable to connect to Ethereum JSON-RPC at {self.rpc_url}."
                )
            abi = self.load_abi()
            address = self.resolve_contract_address()
            self._contract = self.w3.eth.contract(address=address, abi=abi)
        return self._contract

    def get_default_account(self) -> str:
        """Return the signing account address (from private key or node unlocked accounts)."""
        if self.private_key:
            return self.w3.eth.account.from_key(self.private_key).address
        accounts = self.w3.eth.accounts
        if not accounts:
            raise BlockchainConnectionError(
                "No unlocked accounts available on the node and BLOCKCHAIN_PRIVATE_KEY is not set."
            )
        return self.w3.to_checksum_address(accounts[0])

    def send_transaction(self, contract_function: Any, sender: str | None = None) -> dict[str, Any]:
        """Execute a state-changing contract call using either a private key or unlocked node account."""
        from_address = self.w3.to_checksum_address(sender) if sender else self.get_default_account()

        if self.private_key and sender is None:
            nonce = self.w3.eth.get_transaction_count(from_address)
            tx = contract_function.build_transaction(
                {
                    "from": from_address,
                    "nonce": nonce,
                    "chainId": self.w3.eth.chain_id,
                }
            )
            signed = self.w3.eth.account.sign_transaction(tx, private_key=self.private_key)
            tx_hash = self.w3.eth.send_raw_transaction(signed.raw_transaction)
        else:
            tx_hash = contract_function.transact({"from": from_address})

        receipt = self.w3.eth.wait_for_transaction_receipt(tx_hash)
        return {
            "transaction_hash": receipt.transactionHash.hex(),
            "block_number": receipt.blockNumber,
            "gas_used": receipt.gasUsed,
            "status": receipt.status,
        }

    def get_status(self) -> dict[str, Any]:
        """Return diagnostic details about the node and deployed BatteryLifecycle contract."""
        connected = self.is_connected()
        status: dict[str, Any] = {
            "connected": connected,
            "rpc_url": self.rpc_url,
            "expected_chain_id": self.chain_id,
        }
        if not connected:
            return status

        status["chain_id"] = self.w3.eth.chain_id
        status["block_number"] = self.w3.eth.block_number
        status["accounts_count"] = len(self.w3.eth.accounts)

        try:
            contract = self.contract
            status["contract_address"] = contract.address
            status["total_batteries"] = contract.functions.getTotalBatteries().call()
        except Exception as exc:  # noqa: BLE001
            status["contract_error"] = str(exc)

        return status


@lru_cache(maxsize=1)
def get_blockchain_connection() -> BlockchainConnection:
    """FastAPI dependency provider returning a cached BlockchainConnection instance."""
    return BlockchainConnection()


if __name__ == "__main__":
    conn = get_blockchain_connection()
    print(json.dumps(conn.get_status(), indent=2))
