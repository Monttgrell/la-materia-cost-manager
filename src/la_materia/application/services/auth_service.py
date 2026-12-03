"""Authentication, first-admin setup, and RBAC user management service (M11, RNF-01)."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, datetime

from sqlalchemy import func, select

from la_materia.application.audit import record_audit
from la_materia.application.security import Actor, Permission, require_permission
from la_materia.infrastructure.db.models import UserModel
from la_materia.infrastructure.db.session import DatabaseManager
from la_materia.infrastructure.security.passwords import (
    hash_password,
    needs_rehash,
    verify_password,
)
from la_materia.shared.enums import AuditAction, UserRole
from la_materia.shared.exceptions import (
    AuthenticationError,
    ConflictError,
    NotFoundError,
    ValidationError,
)


@dataclass(frozen=True)
class UserDTO:
    id: str
    username: str
    full_name: str
    role: UserRole
    is_active: bool
    created_at: datetime
    last_login_at: datetime | None


def _to_user_dto(model: UserModel) -> UserDTO:
    return UserDTO(
        id=model.id,
        username=model.username,
        full_name=model.full_name,
        role=UserRole(model.role),
        is_active=model.is_active,
        created_at=model.created_at,
        last_login_at=model.last_login_at,
    )


class AuthService:
    def __init__(self, db: DatabaseManager) -> None:
        self._db = db

    def has_any_user(self) -> bool:
        with self._db.session() as session:
            count = session.scalar(select(func.count()).select_from(UserModel))
            return bool(count and count > 0)

    def create_first_admin(self, username: str, full_name: str, password: str) -> Actor:
        """Create the initial administrator when no users exist (no default passwords)."""
        clean_user = (username or "").strip().lower()
        clean_name = (full_name or "").strip()
        if len(clean_user) < 3:
            raise ValidationError("El nombre de usuario debe tener al menos 3 caracteres.")
        if not clean_name:
            raise ValidationError("El nombre completo es obligatorio.")

        pw_hash = hash_password(password)
        with self._db.session() as session:
            count = session.scalar(select(func.count()).select_from(UserModel))
            if count and count > 0:
                raise ConflictError("Ya existe un usuario administrador configurado.")

            user = UserModel(
                username=clean_user,
                full_name=clean_name,
                role=UserRole.ADMIN.value,
                password_hash=pw_hash,
                is_active=True,
                last_login_at=datetime.now(UTC).replace(tzinfo=None),
            )
            session.add(user)
            session.flush()
            actor = Actor(
                user_id=user.id,
                username=user.username,
                full_name=user.full_name,
                role=UserRole.ADMIN,
            )
            record_audit(
                session,
                actor,
                entity_type="user",
                entity_id=user.id,
                action=AuditAction.CREATE,
                new_values={"username": user.username, "role": user.role},
                summary="Configuración inicial del primer administrador",
            )
            return actor

    def authenticate(self, username: str, password: str) -> Actor:
        clean_user = (username or "").strip().lower()
        if not clean_user or not password:
            raise AuthenticationError("Debe ingresar usuario y contraseña.")

        with self._db.session() as session:
            user = session.scalar(select(UserModel).where(UserModel.username == clean_user))
            if user is None or not verify_password(user.password_hash, password):
                raise AuthenticationError("Usuario o contraseña incorrectos.")
            if not user.is_active:
                raise AuthenticationError("El usuario se encuentra desactivado.")

            if needs_rehash(user.password_hash):
                user.password_hash = hash_password(password)
            user.last_login_at = datetime.now(UTC).replace(tzinfo=None)

            actor = Actor(
                user_id=user.id,
                username=user.username,
                full_name=user.full_name,
                role=UserRole(user.role),
            )
            record_audit(
                session,
                actor,
                entity_type="user",
                entity_id=user.id,
                action=AuditAction.LOGIN,
                summary=f"Inicio de sesión de {user.username}",
            )
            return actor

    def list_users(self, actor: Actor) -> list[UserDTO]:
        require_permission(actor, Permission.MANAGE_USERS)
        with self._db.session() as session:
            users = session.scalars(select(UserModel).order_by(UserModel.username)).all()
            return [_to_user_dto(u) for u in users]

    def create_user(
        self,
        actor: Actor,
        username: str,
        full_name: str,
        role: UserRole,
        password: str,
    ) -> UserDTO:
        require_permission(actor, Permission.MANAGE_USERS)
        clean_user = (username or "").strip().lower()
        clean_name = (full_name or "").strip()
        if len(clean_user) < 3:
            raise ValidationError("El nombre de usuario debe tener al menos 3 caracteres.")
        if not clean_name:
            raise ValidationError("El nombre completo es obligatorio.")
        pw_hash = hash_password(password)

        with self._db.session() as session:
            existing = session.scalar(select(UserModel).where(UserModel.username == clean_user))
            if existing is not None:
                raise ConflictError(f"El usuario '{clean_user}' ya existe.")
            user = UserModel(
                username=clean_user,
                full_name=clean_name,
                role=role.value,
                password_hash=pw_hash,
                is_active=True,
            )
            session.add(user)
            session.flush()
            record_audit(
                session,
                actor,
                entity_type="user",
                entity_id=user.id,
                action=AuditAction.CREATE,
                new_values={
                    "username": user.username,
                    "full_name": user.full_name,
                    "role": user.role,
                },
                summary=f"Alta de usuario {user.username} ({user.role})",
            )
            return _to_user_dto(user)

    def update_user(
        self,
        actor: Actor,
        user_id: str,
        full_name: str,
        role: UserRole,
        is_active: bool,
    ) -> UserDTO:
        require_permission(actor, Permission.MANAGE_USERS)
        clean_name = (full_name or "").strip()
        if not clean_name:
            raise ValidationError("El nombre completo es obligatorio.")

        with self._db.session() as session:
            user = session.get(UserModel, user_id)
            if user is None:
                raise NotFoundError("Usuario no encontrado.")

            # Prevent removing or demoting the last active administrator
            was_active_admin = user.role == UserRole.ADMIN.value and user.is_active
            will_be_active_admin = role == UserRole.ADMIN and is_active
            if was_active_admin and not will_be_active_admin:
                active_admins = session.scalar(
                    select(func.count())
                    .select_from(UserModel)
                    .where(UserModel.role == UserRole.ADMIN.value, UserModel.is_active.is_(True))
                )
                if (active_admins or 0) <= 1:
                    raise ConflictError(
                        "Debe existir al menos un administrador activo en el sistema."
                    )

            old_vals = {
                "full_name": user.full_name,
                "role": user.role,
                "is_active": user.is_active,
            }
            user.full_name = clean_name
            user.role = role.value
            user.is_active = is_active
            session.flush()
            record_audit(
                session,
                actor,
                entity_type="user",
                entity_id=user.id,
                action=AuditAction.UPDATE if is_active else AuditAction.DEACTIVATE,
                old_values=old_vals,
                new_values={
                    "full_name": user.full_name,
                    "role": user.role,
                    "is_active": user.is_active,
                },
                summary=f"Actualización de usuario {user.username}",
            )
            return _to_user_dto(user)

    def reset_password(self, actor: Actor, user_id: str, new_password: str) -> None:
        require_permission(actor, Permission.MANAGE_USERS)
        pw_hash = hash_password(new_password)
        with self._db.session() as session:
            user = session.get(UserModel, user_id)
            if user is None:
                raise NotFoundError("Usuario no encontrado.")
            user.password_hash = pw_hash
            record_audit(
                session,
                actor,
                entity_type="user",
                entity_id=user.id,
                action=AuditAction.PASSWORD_CHANGE,
                summary=f"Restablecimiento de contraseña para {user.username}",
            )

    def change_own_password(self, actor: Actor, current_password: str, new_password: str) -> None:
        pw_hash = hash_password(new_password)
        with self._db.session() as session:
            user = session.get(UserModel, actor.user_id)
            if user is None:
                raise NotFoundError("Usuario no encontrado.")
            if not verify_password(user.password_hash, current_password):
                raise AuthenticationError("La contraseña actual es incorrecta.")
            user.password_hash = pw_hash
            record_audit(
                session,
                actor,
                entity_type="user",
                entity_id=user.id,
                action=AuditAction.PASSWORD_CHANGE,
                summary=f"Cambio de contraseña propia por {user.username}",
            )
