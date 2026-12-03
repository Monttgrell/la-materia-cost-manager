"""Application-layer RBAC authorization and authenticated actor context (RNF-01)."""

from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum

from la_materia.shared.enums import UserRole
from la_materia.shared.exceptions import AuthorizationError


class Permission(StrEnum):
    MANAGE_USERS = "MANAGE_USERS"
    REOPEN_IMPORT = "REOPEN_IMPORT"
    CLOSE_IMPORT = "CLOSE_IMPORT"
    RESTORE_BACKUP = "RESTORE_BACKUP"
    MANAGE_SETTINGS = "MANAGE_SETTINGS"
    WRITE_OPERATIONS = "WRITE_OPERATIONS"
    READ_AUDIT = "READ_AUDIT"


_ROLE_PERMISSIONS: dict[UserRole, frozenset[Permission]] = {
    UserRole.ADMIN: frozenset(Permission),
    UserRole.OPERATOR: frozenset(
        {
            Permission.WRITE_OPERATIONS,
            Permission.CLOSE_IMPORT,
            Permission.READ_AUDIT,
        }
    ),
}


@dataclass(frozen=True)
class Actor:
    user_id: str
    username: str
    full_name: str
    role: UserRole


def has_permission(actor: Actor | None, permission: Permission) -> bool:
    if actor is None:
        return False
    return permission in _ROLE_PERMISSIONS.get(actor.role, frozenset())


def require_permission(actor: Actor | None, permission: Permission) -> Actor:
    if actor is None:
        raise AuthorizationError("Debe iniciar sesión para realizar esta operación.")
    if not has_permission(actor, permission):
        raise AuthorizationError(
            f"El rol '{actor.role.value}' no tiene permisos para ejecutar '{permission.value}'."
        )
    return actor
