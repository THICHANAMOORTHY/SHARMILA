from __future__ import annotations

import json
import logging
import re
from datetime import datetime, timezone
from typing import Any


SENSITIVE_PATTERN = re.compile(
    r"(?i)(authorization|password|secret|token|service_role|api_key)\s*[:=]\s*[^\s,;\"']+"
)


def redact_sensitive(text: str) -> str:
    return SENSITIVE_PATTERN.sub(r"\1=[REDACTED]", text)


class StructuredFormatter(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        payload: dict[str, Any] = {
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "level": record.levelname,
            "logger": record.name,
            "message": redact_sensitive(record.getMessage()),
        }
        if hasattr(record, "extra_fields") and isinstance(record.extra_fields, dict):
            for k, v in record.extra_fields.items():
                if any(s in k.lower() for s in ("password", "secret", "token", "key")):
                    payload[k] = "[REDACTED]"
                else:
                    payload[k] = v
        if record.exc_info:
            payload["exception"] = redact_sensitive(self.formatException(record.exc_info))
        return json.dumps(payload, default=str)


def setup_logging(level: str = "INFO") -> None:
    root = logging.getLogger()
    root.setLevel(getattr(logging, level.upper(), logging.INFO))
    if not root.handlers:
        handler = logging.StreamHandler()
        handler.setFormatter(StructuredFormatter())
        root.addHandler(handler)
    else:
        for h in root.handlers:
            h.setFormatter(StructuredFormatter())


def get_logger(name: str) -> logging.Logger:
    return logging.getLogger(name)
