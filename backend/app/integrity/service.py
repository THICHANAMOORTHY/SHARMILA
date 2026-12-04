from __future__ import annotations

import hashlib
import json
import uuid
from abc import ABC, abstractmethod
from datetime import datetime, timezone
from typing import Any, Dict, Optional

from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.models.entities import IntegrityOutbox, LifecycleEvent

CANONICAL_SCHEMA_VERSION = "1.0"


def canonicalize_payload(payload: Dict[str, Any]) -> str:
    """Serialize payload deterministically (sorted keys, compact separators, UTC ISO dates)."""
    return json.dumps(payload, sort_keys=True, separators=(",", ":"), default=str)


def compute_record_hash(record_type: str, payload: Dict[str, Any], schema_version: str = CANONICAL_SCHEMA_VERSION) -> str:
    envelope = {
        "schema_version": schema_version,
        "record_type": record_type,
        "payload": payload,
    }
    encoded = canonicalize_payload(envelope).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()


class LifecycleIntegrityService(ABC):
    """Abstraction for lifecycle record integrity & future blockchain anchoring."""

    @abstractmethod
    def hash_and_stage_lifecycle_event(
        self,
        db: Session,
        battery_id: uuid.UUID,
        event_type: str,
        previous_stage: Optional[str],
        new_stage: Optional[str],
        performed_by: Optional[uuid.UUID],
        event_payload: Dict[str, Any],
        event_timestamp: Optional[datetime] = None,
    ) -> LifecycleEvent:
        raise NotImplementedError

    @abstractmethod
    def get_integrity_summary(self, db: Session, battery_id: uuid.UUID) -> Dict[str, Any]:
        raise NotImplementedError


class HashOutboxIntegrityService(LifecycleIntegrityService):
    """Phase 1-10 implementation: deterministic SHA-256 hashing + transactional outbox."""

    def hash_and_stage_lifecycle_event(
        self,
        db: Session,
        battery_id: uuid.UUID,
        event_type: str,
        previous_stage: Optional[str],
        new_stage: Optional[str],
        performed_by: Optional[uuid.UUID],
        event_payload: Dict[str, Any],
        event_timestamp: Optional[datetime] = None,
    ) -> LifecycleEvent:
        ts = event_timestamp or datetime.now(timezone.utc)
        canonical_input = {
            "battery_id": str(battery_id),
            "event_type": event_type,
            "previous_stage": previous_stage,
            "new_stage": new_stage,
            "performed_by": str(performed_by) if performed_by else None,
            "event_timestamp": ts.astimezone(timezone.utc).isoformat(),
            "event_payload": event_payload,
        }
        record_hash = compute_record_hash("lifecycle_event", canonical_input)

        event_row = LifecycleEvent(
            battery_id=battery_id,
            event_type=event_type,
            previous_stage=previous_stage,
            new_stage=new_stage,
            performed_by=performed_by,
            event_timestamp=ts,
            event_payload=event_payload,
            record_hash=record_hash,
            integrity_status="hashed_offchain",
        )
        db.add(event_row)
        db.flush()

        outbox = IntegrityOutbox(
            lifecycle_event_id=event_row.id,
            schema_version=CANONICAL_SCHEMA_VERSION,
            canonical_record_hash=record_hash,
            processing_status="not_enabled",
        )
        db.add(outbox)
        return event_row

    def get_integrity_summary(self, db: Session, battery_id: uuid.UUID) -> Dict[str, Any]:
        events = (
            db.query(LifecycleEvent)
            .filter(LifecycleEvent.battery_id == battery_id)
            .order_by(LifecycleEvent.event_timestamp.desc())
            .all()
        )
        return {
            "blockchain_enabled": False,
            "verification_banner": "Blockchain verification not enabled.",
            "integrity_mode": "offchain_sha256_outbox",
            "schema_version": CANONICAL_SCHEMA_VERSION,
            "total_hashed_events": len(events),
            "latest_record_hash": events[0].record_hash if events else None,
            "note": "Database SHA-256 hashes provide tamper-evidence checks locally, not blockchain immutability.",
        }


class EthereumLifecycleIntegrityService(LifecycleIntegrityService):
    """Reserved Phase 11 Ethereum/Sepolia implementation stub (never active when BLOCKCHAIN_ENABLED=false)."""

    def hash_and_stage_lifecycle_event(self, *args, **kwargs) -> LifecycleEvent:
        raise NotImplementedError(
            "EthereumLifecycleIntegrityService is reserved for Phase 11 and not enabled in this release."
        )

    def get_integrity_summary(self, db: Session, battery_id: uuid.UUID) -> Dict[str, Any]:
        raise NotImplementedError("Blockchain verification is not enabled.")


def get_integrity_service() -> LifecycleIntegrityService:
    settings = get_settings()
    if settings.BLOCKCHAIN_ENABLED:
        # Even if flipped accidentally, refuse until Phase 11 contracts are deployed.
        raise RuntimeError("BLOCKCHAIN_ENABLED=true is not supported before Phase 11 contract deployment.")
    return HashOutboxIntegrityService()
