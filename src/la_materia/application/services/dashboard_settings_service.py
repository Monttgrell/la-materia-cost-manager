"""Dashboard real-DB analytics (M01), App Settings, and SQLite Backup/Restore (M11)."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, timedelta
from decimal import Decimal
from pathlib import Path

from sqlalchemy import desc, func, select
from sqlalchemy.orm import joinedload

from la_materia.application.audit import record_audit
from la_materia.application.security import Actor, Permission, require_permission
from la_materia.infrastructure.db.backup import (
    BackupInfo,
    create_sqlite_backup,
    list_backups,
    needs_daily_auto_backup,
    restore_sqlite_backup,
)
from la_materia.infrastructure.db.models import (
    AppSettingModel,
    CalculationVersionModel,
    ImportOperationModel,
    ProductModel,
    QuotationGroupModel,
    SupplierModel,
)
from la_materia.infrastructure.db.session import DatabaseManager
from la_materia.infrastructure.storage import StoragePaths
from la_materia.shared.enums import AuditAction, ImportStatus, OperationType
from la_materia.shared.exceptions import BackupError

DEFAULT_SETTINGS: dict[str, str] = {
    "company_name": "La Matería",
    "base_currency": "CLP",
    "locale": "es_CL",
    "unit_cost_display_decimals": "2",
    "auto_backup_enabled": "true",
    "auto_backup_retention": "30",
    "default_exchange_currency": "USD",
}


@dataclass(frozen=True)
class DashboardAlert:
    severity: str  # "warning" | "info"
    title: str
    detail: str
    operation_id: str | None = None


@dataclass(frozen=True)
class RecentOperationRow:
    id: str
    code: str
    operation_type: OperationType
    supplier_name: str
    operation_date: date
    status: ImportStatus
    is_stale: bool
    total_cost_clp: Decimal | None


@dataclass(frozen=True)
class DashboardSummaryDTO:
    total_imports: int
    open_imports: int
    closed_imports: int
    total_quotations: int
    total_quotation_groups: int
    active_suppliers: int
    active_products: int
    total_merchandise_clp: Decimal
    total_included_expenses_clp: Decimal
    total_landed_cost_clp: Decimal
    recent_operations: list[RecentOperationRow] = field(default_factory=list)
    alerts: list[DashboardAlert] = field(default_factory=list)


class DashboardService:
    def __init__(self, db: DatabaseManager) -> None:
        self._db = db

    def get_summary(self) -> DashboardSummaryDTO:
        """Compute strictly real metrics and alerts directly from SQLite."""
        with self._db.session() as session:
            active_suppliers = (
                session.scalar(
                    select(func.count())
                    .select_from(SupplierModel)
                    .where(SupplierModel.is_active.is_(True))
                )
                or 0
            )
            active_products = (
                session.scalar(
                    select(func.count())
                    .select_from(ProductModel)
                    .where(ProductModel.is_active.is_(True))
                )
                or 0
            )
            total_groups = (
                session.scalar(select(func.count()).select_from(QuotationGroupModel)) or 0
            )

            all_ops = (
                session.scalars(
                    select(ImportOperationModel)
                    .options(
                        joinedload(ImportOperationModel.supplier),
                        joinedload(ImportOperationModel.lines),
                        joinedload(ImportOperationModel.versions),
                    )
                    .order_by(desc(ImportOperationModel.updated_at))
                )
                .unique()
                .all()
            )

            imports = [op for op in all_ops if op.operation_type == OperationType.IMPORT.value]
            quotations = [
                op for op in all_ops if op.operation_type == OperationType.QUOTATION.value
            ]

            open_imports = sum(1 for op in imports if op.status != ImportStatus.CLOSED.value)
            closed_imports = sum(1 for op in imports if op.status == ImportStatus.CLOSED.value)

            tot_merch = Decimal("0")
            tot_exp = Decimal("0")
            tot_cost = Decimal("0")
            alerts: list[DashboardAlert] = []

            for op in imports:
                active_ver: CalculationVersionModel | None = None
                if op.active_version_id:
                    for v in op.versions:
                        if v.id == op.active_version_id:
                            active_ver = v
                            break
                if active_ver is not None:
                    tot_merch += active_ver.total_merchandise_clp
                    tot_exp += active_ver.total_included_expenses_clp
                    tot_cost += active_ver.grand_total_cost_clp

                if len(op.lines) == 0:
                    alerts.append(
                        DashboardAlert(
                            severity="warning",
                            title=f"Importación {op.code} sin líneas",
                            detail="Agregue productos/lotes para poder calcular el prorrateo.",
                            operation_id=op.id,
                        )
                    )
                elif op.status == ImportStatus.CALCULATED.value and op.is_calculation_stale:
                    alerts.append(
                        DashboardAlert(
                            severity="warning",
                            title=f"Cálculo desactualizado en {op.code}",
                            detail=(
                                "Se modificaron entradas después del último cálculo. "
                                "Recalcule antes de cerrar."
                            ),
                            operation_id=op.id,
                        )
                    )

            # Check active products missing weight or volume (informational alert)
            missing_dims = (
                session.scalar(
                    select(func.count())
                    .select_from(ProductModel)
                    .where(
                        ProductModel.is_active.is_(True),
                        (ProductModel.unit_weight.is_(None)) | (ProductModel.unit_volume.is_(None)),
                    )
                )
                or 0
            )
            if missing_dims > 0:
                alerts.append(
                    DashboardAlert(
                        severity="info",
                        title=f"{missing_dims} producto(s) sin peso o volumen",
                        detail=(
                            "Recuerde completar peso/volumen si utilizará prorrateo "
                            "por peso o volumen."
                        ),
                    )
                )

            soon = date.today() + timedelta(days=7)
            for q in quotations:
                if q.valid_until and q.valid_until <= soon:
                    alerts.append(
                        DashboardAlert(
                            severity="info",
                            title=f"Cotización {q.code} vence el {q.valid_until.isoformat()}",
                            detail=f"Proveedor: {q.supplier.name if q.supplier else 'N/A'}",
                            operation_id=q.id,
                        )
                    )

            recent_rows: list[RecentOperationRow] = []
            for op in all_ops[:12]:
                active_total: Decimal | None = None
                if op.active_version_id:
                    for v in op.versions:
                        if v.id == op.active_version_id:
                            active_total = v.grand_total_cost_clp
                            break
                recent_rows.append(
                    RecentOperationRow(
                        id=op.id,
                        code=op.code,
                        operation_type=OperationType(op.operation_type),
                        supplier_name=op.supplier.name if op.supplier else "",
                        operation_date=op.operation_date,
                        status=ImportStatus(op.status),
                        is_stale=op.is_calculation_stale,
                        total_cost_clp=active_total,
                    )
                )

            return DashboardSummaryDTO(
                total_imports=len(imports),
                open_imports=open_imports,
                closed_imports=closed_imports,
                total_quotations=len(quotations),
                total_quotation_groups=total_groups,
                active_suppliers=active_suppliers,
                active_products=active_products,
                total_merchandise_clp=tot_merch,
                total_included_expenses_clp=tot_exp,
                total_landed_cost_clp=tot_cost,
                recent_operations=recent_rows,
                alerts=alerts[:15],
            )


class SettingsAndBackupService:
    def __init__(self, db: DatabaseManager, storage_paths: StoragePaths) -> None:
        self._db = db
        self._paths = storage_paths

    @property
    def storage_paths(self) -> StoragePaths:
        return self._paths

    def get_all_settings(self) -> dict[str, str]:
        merged = dict(DEFAULT_SETTINGS)
        with self._db.session() as session:
            rows = session.scalars(select(AppSettingModel)).all()
            for r in rows:
                merged[r.key] = r.value
        return merged

    def update_settings(self, actor: Actor, updates: dict[str, str]) -> dict[str, str]:
        require_permission(actor, Permission.MANAGE_SETTINGS)
        with self._db.session() as session:
            old_map: dict[str, str] = {}
            for key, val in updates.items():
                existing = session.get(AppSettingModel, key)
                old_map[key] = existing.value if existing else DEFAULT_SETTINGS.get(key, "")
                if existing is None:
                    session.add(
                        AppSettingModel(key=key, value=str(val), updated_by_id=actor.user_id)
                    )
                else:
                    existing.value = str(val)
                    existing.updated_by_id = actor.user_id
            record_audit(
                session,
                actor,
                entity_type="app_settings",
                entity_id="global",
                action=AuditAction.UPDATE,
                old_values=old_map,
                new_values=updates,
                summary="Actualización de configuración del sistema",
            )
        return self.get_all_settings()

    def create_manual_backup(self, actor: Actor) -> Path:
        require_permission(actor, Permission.WRITE_OPERATIONS)
        if self._db.db_path is None:
            raise BackupError("No se puede respaldar una base de datos en memoria.")
        backup_path = create_sqlite_backup(
            source_db=self._db.db_path,
            backups_dir=self._paths.backups_dir,
            prefix="manual",
            retention_count=0,
        )
        with self._db.session() as session:
            record_audit(
                session,
                actor,
                entity_type="backup",
                entity_id=backup_path.name,
                action=AuditAction.BACKUP,
                new_values={"file": backup_path.name},
                summary=f"Respaldo manual creado: {backup_path.name}",
            )
        return backup_path

    def run_daily_auto_backup_if_needed(self) -> Path | None:
        settings = self.get_all_settings()
        if settings.get("auto_backup_enabled", "true").lower() != "true":
            return None
        if self._db.db_path is None or not self._db.db_path.exists():
            return None
        if not needs_daily_auto_backup(self._paths.backups_dir):
            return None
        retention = int(settings.get("auto_backup_retention", "30"))
        return create_sqlite_backup(
            source_db=self._db.db_path,
            backups_dir=self._paths.backups_dir,
            prefix="auto",
            retention_count=retention,
        )

    def list_backups(self) -> list[BackupInfo]:
        return list_backups(self._paths.backups_dir)

    def restore_backup(self, actor: Actor, backup_file: Path) -> Path:
        """Admin-only validated SQLite restore with pre-restore safety snapshot."""
        require_permission(actor, Permission.RESTORE_BACKUP)
        if self._db.db_path is None:
            raise BackupError("No se puede restaurar sobre una base de datos en memoria.")
        self._db.dispose()
        safety_path = restore_sqlite_backup(
            backup_file=backup_file,
            target_db=self._db.db_path,
            backups_dir=self._paths.backups_dir,
        )
        # Re-run migrations cleanly in case backup came from an older schema version
        self._db.init_schema(use_migrations=True)
        with self._db.session() as session:
            record_audit(
                session,
                actor,
                entity_type="backup",
                entity_id=backup_file.name,
                action=AuditAction.RESTORE,
                new_values={"restored_from": backup_file.name, "safety_backup": safety_path.name},
                summary=f"Restauración validada desde {backup_file.name}",
            )
        return safety_path
