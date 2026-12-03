"""Structured technical logging without leaking secrets."""

from __future__ import annotations

import logging
import re
from logging.handlers import RotatingFileHandler
from pathlib import Path

_SECRET_PATTERN = re.compile(
    r"(password|password_hash|passwd|secret|token|api_key)\s*[=:]\s*['\"]?[^'\"\s,;]+",
    re.IGNORECASE,
)


class SecretRedactingFilter(logging.Filter):
    """Scrubs potential secret values from log messages."""

    def filter(self, record: logging.LogRecord) -> bool:
        if isinstance(record.msg, str):
            record.msg = _SECRET_PATTERN.sub(r"\1=[REDACTED]", record.msg)
        return True


def configure_logging(log_dir: Path, level: int = logging.INFO) -> Path:
    """Configure rotating file logging inside the app data directory."""
    log_dir.mkdir(parents=True, exist_ok=True)
    log_file = log_dir / "la_materia.log"

    root_logger = logging.getLogger("la_materia")
    root_logger.setLevel(level)
    root_logger.handlers.clear()

    handler = RotatingFileHandler(
        log_file, maxBytes=2 * 1024 * 1024, backupCount=5, encoding="utf-8"
    )
    formatter = logging.Formatter(
        fmt="%(asctime)s | %(levelname)-8s | %(name)s | %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S",
    )
    handler.setFormatter(formatter)
    handler.addFilter(SecretRedactingFilter())
    root_logger.addHandler(handler)
    return log_file
