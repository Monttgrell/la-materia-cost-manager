"""Immutable audit trail recording and read-only query service (RF-08, M09)."""

from __future__ import annotations

import json
from dataclasses import dataclass
from datetime import date, datetime
from decimal import Decimal
from typing import Any

from sqlalchemy import desc, or_, select
from sqlalchemy.orm import Session

from la_materia.application.security import Actor, Permission, require_permission
from la_materia.infrastructure.db.models import AuditLogModel
from la_materia.infrastructure.db.session import DatabaseManager
from la_materia.shared.enums import AuditAction


def _json_default(obj: Any) -> Any:
    if isinstance(obj, Decimal):
        return format(obj, "f")
    if isinstance(obj, (datetime, date)):
        return obj.isoformat()
    return str(obj)


def serialize_audit_payload(payload: dict[str, Any] | None) -> str | None:
    if payload is None:
        return None
    return json.dumps(payload, default=_json_default, ensure_ascii=False, sort_keys=True)


def record_audit(
    session: Session,
    actor: Actor | None,
    entity_type: str,
    entity_id: str,
    action: AuditAction,
    old_values: dict[str, Any] | None = None,
    new_values: dict[str, Any] | None = None,
    related_version_id: str | None = None,
    summary: str = "",
) -> AuditLogModel:
    """Append an immutable audit event within the caller's active DB transaction."""
    log = AuditLogModel(
        user_id=actor.user_id if actor else None,
        username_snapshot=actor.username if actor else "system",
        entity_type=entity_type,
        entity_id=entity_id,
        action=action.value,
        old_values_json=serialize_audit_payload(old_values),
        new_values_json=serialize_audit_payload(new_values),
        related_version_id=related_version_id,
        summary=summary,
    )
    session.add(log)
    return log


@dataclass(frozen=True)
class AuditLogDTO:
    id: str
    username: str
    occurred_at: datetime
    entity_type: str
    entity_id: str
    action: str
    old_values_json: str | None
    new_values_json: str | None
    related_version_id: str | None
    summary: str


class AuditQueryService:
    """Read-only audit query service. Deliberately exposes no edit or delete methods."""

    def __init__(self, db: DatabaseManager) -> None:
        self._db = db

    def list_logs(
        self,
        actor: Actor,
        entity_type: str | None = None,
        action: str | None = None,
        search: str | None = None,
        limit: int = 200,
    ) -> list[AuditLogDTO]:
        require_permission(actor, Permission.READ_AUDIT)
        with self._db.session() as session:
            stmt = select(AuditLogModel).order_by(desc(AuditLogModel.occurred_at)).limit(limit)
            if entity_type:
                stmt = stmt.where(AuditLogModel.entity_type == entity_type)
            if action:
                stmt = stmt.where(AuditLogModel.action == action)
            if search and search.strip():
                pattern = f"%{search.strip()}%"
                stmt = stmt.where(
                    or_(
                        AuditLogModel.username_snapshot.ilike(pattern),
                        AuditLogModel.entity_id.ilike(pattern),
                        AuditLogModel.summary.ilike(pattern),
                    )
                )
            rows = session.scalars(stmt).all()
            return [
                AuditLogDTO(
                    id=r.id,
                    username=r.username_snapshot,
                    occurred_at=r.occurred_at,
                    entity_type=r.entity_type,
                    entity_id=r.entity_id,
                    action=r.action,
                    old_values_json=r.old_values_json,
                    new_values_json=r.new_values_json,
                    related_version_id=r.related_version_id,
                    summary=r.summary,
                )
                for r in rows
            ]
