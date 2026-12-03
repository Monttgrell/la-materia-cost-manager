"""Integration tests for Alembic migrations, SQLite FK integrity, locks, and backup/restore."""

from __future__ import annotations

from datetime import date
from decimal import Decimal
from pathlib import Path

import pytest
from sqlalchemy.exc import IntegrityError

from la_materia.infrastructure.db.backup import (
    create_sqlite_backup,
    list_backups,
    needs_daily_auto_backup,
    restore_sqlite_backup,
    verify_sqlite_integrity,
)
from la_materia.infrastructure.db.models import (
    ImportLineModel,
    ImportOperationModel,
    ProductModel,
    SupplierModel,
)
from la_materia.infrastructure.db.session import DatabaseManager
from la_materia.infrastructure.storage import SingleInstanceLock, resolve_storage_paths
from la_materia.shared.exceptions import BackupError, ConcurrencyError


def test_alembic_migration_exact_decimal_and_fk_enforcement(tmp_path: Path) -> None:
    db_path = tmp_path / "test_la_materia.sqlite3"
    db = DatabaseManager(db_path=db_path)
    db.init_schema(use_migrations=True)

    precise_weight = Decimal("12.34567891")
    precise_rate = Decimal("945.123456")

    with db.session() as session:
        sup = SupplierModel(code="SUP-001", name="Proveedor Test", country="Chile")
        prod = ProductModel(
            sku="SKU-001",
            name="Producto Test",
            unit_of_measure="unidad",
            unit_weight=precise_weight,
        )
        session.add_all([sup, prod])
        session.flush()

        op = ImportOperationModel(
            code="IMP-2026-001",
            supplier_id=sup.id,
            operation_date=date(2026, 12, 1),
            currency="USD",
            default_exchange_rate=precise_rate,
        )
        session.add(op)
        session.flush()

        line = ImportLineModel(
            operation_id=op.id,
            line_order=1,
            product_id=prod.id,
            sku_snapshot=prod.sku,
            product_name_snapshot=prod.name,
            unit_of_measure_snapshot=prod.unit_of_measure,
            lot_code="LOTE-1",
            quantity=Decimal("10"),
            unit_price_origin=Decimal("5.5555"),
            currency="USD",
            exchange_rate=precise_rate,
        )
        session.add(line)
        sup_id = sup.id
        prod_id = prod.id

    # Reopen a fresh DatabaseManager to test persistence across restart
    db.dispose()
    db2 = DatabaseManager(db_path=db_path)
    with db2.session() as session:
        loaded_prod = session.get(ProductModel, prod_id)
        assert loaded_prod is not None
        assert loaded_prod.unit_weight == precise_weight

    # Foreign key RESTRICT must block deleting referenced supplier
    with pytest.raises(IntegrityError), db2.session() as session:
        loaded_sup = session.get(SupplierModel, sup_id)
        assert loaded_sup is not None
        session.delete(loaded_sup)
        session.flush()

    db2.dispose()


def test_single_instance_lock_and_storage_paths(tmp_path: Path) -> None:
    paths = resolve_storage_paths(custom_data_dir=tmp_path / "custom_data")
    paths.ensure_dirs()
    assert paths.mode == "custom"
    assert paths.backups_dir.exists()

    lock1 = SingleInstanceLock(paths.lock_path)
    lock2 = SingleInstanceLock(paths.lock_path)
    lock1.acquire()
    try:
        with pytest.raises(ConcurrencyError):
            lock2.acquire()
    finally:
        lock1.release()

    # Now lock2 can acquire cleanly
    lock2.acquire()
    lock2.release()


def test_sqlite_backup_integrity_and_validated_restore(tmp_path: Path) -> None:
    db_path = tmp_path / "app.sqlite3"
    backups_dir = tmp_path / "backups"
    db = DatabaseManager(db_path=db_path)
    db.init_schema(use_migrations=True)

    with db.session() as session:
        session.add(SupplierModel(code="SUP-KEEP", name="Original Supplier", country="CL"))

    assert needs_daily_auto_backup(backups_dir) is True
    backup_file = create_sqlite_backup(db_path, backups_dir, prefix="auto", retention_count=5)
    assert backup_file.exists()
    assert needs_daily_auto_backup(backups_dir) is False
    assert len(list_backups(backups_dir)) == 1
    verify_sqlite_integrity(backup_file)

    # Mutate database after backup
    with db.session() as session:
        session.add(SupplierModel(code="SUP-NEW", name="Later Supplier", country="US"))

    # Corrupt file must be rejected before restore
    corrupt_file = tmp_path / "corrupt.sqlite3"
    corrupt_file.write_text("not a sqlite database", encoding="utf-8")
    with pytest.raises(BackupError):
        restore_sqlite_backup(corrupt_file, db_path, backups_dir)

    # Valid restore rolls DB back to backup point and creates safety snapshot
    db.dispose()
    safety = restore_sqlite_backup(backup_file, db_path, backups_dir)
    assert safety.exists()

    db_restored = DatabaseManager(db_path=db_path)
    with db_restored.session() as session:
        codes = [s.code for s in session.query(SupplierModel).all()]
        assert codes == ["SUP-KEEP"]
    db_restored.dispose()
