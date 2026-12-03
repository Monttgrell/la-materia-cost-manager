"""Application service container wiring DB, storage, and all services."""

from __future__ import annotations

from pathlib import Path

from la_materia.application.audit import AuditQueryService
from la_materia.application.services.auth_service import AuthService
from la_materia.application.services.catalog_service import ProductService, SupplierService
from la_materia.application.services.commercial_service import CommercialService
from la_materia.application.services.dashboard_settings_service import (
    DashboardService,
    SettingsAndBackupService,
)
from la_materia.application.services.excel_service import ExcelService
from la_materia.application.services.import_service import ImportService
from la_materia.application.services.quotation_service import QuotationService
from la_materia.infrastructure.db.session import DatabaseManager
from la_materia.infrastructure.storage import (
    SingleInstanceLock,
    StoragePaths,
    resolve_storage_paths,
)
from la_materia.shared.logging_config import configure_logging


class AppContainer:
    """Central service container for desktop UI and integration tests."""

    def __init__(
        self,
        storage_paths: StoragePaths,
        acquire_lock: bool = True,
        use_migrations: bool = True,
    ) -> None:
        self.storage_paths = storage_paths
        self.storage_paths.ensure_dirs()
        configure_logging(self.storage_paths.logs_dir)

        self._lock: SingleInstanceLock | None = None
        if acquire_lock:
            self._lock = SingleInstanceLock(self.storage_paths.lock_path)
            self._lock.acquire()

        self.db = DatabaseManager(db_path=self.storage_paths.db_path)
        self.db.init_schema(use_migrations=use_migrations)

        self.auth = AuthService(self.db)
        self.audit = AuditQueryService(self.db)
        self.suppliers = SupplierService(self.db)
        self.products = ProductService(self.db)
        self.imports = ImportService(self.db)
        self.commercial = CommercialService(self.db)
        self.quotations = QuotationService(self.db, self.imports)
        self.dashboard = DashboardService(self.db)
        self.settings = SettingsAndBackupService(self.db, self.storage_paths)
        self.excel = ExcelService(
            db=self.db,
            suppliers=self.suppliers,
            products=self.products,
            imports=self.imports,
            commercial=self.commercial,
            quotations=self.quotations,
        )

    @classmethod
    def create(
        cls,
        custom_data_dir: Path | None = None,
        force_portable: bool = False,
        acquire_lock: bool = True,
        use_migrations: bool = True,
    ) -> AppContainer:
        paths = resolve_storage_paths(
            custom_data_dir=custom_data_dir,
            force_portable=force_portable,
        )
        return cls(
            storage_paths=paths,
            acquire_lock=acquire_lock,
            use_migrations=use_migrations,
        )

    def close(self) -> None:
        self.db.dispose()
        if self._lock is not None:
            self._lock.release()
