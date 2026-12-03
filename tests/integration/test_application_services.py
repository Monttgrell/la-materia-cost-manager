"""End-to-end integration tests for Auth, RBAC, Catalog, Imports, Simulator, Quotations, Audit."""

from __future__ import annotations

from datetime import date
from decimal import Decimal
from pathlib import Path

import pytest

from la_materia.application.container import AppContainer
from la_materia.application.services.import_service import ExpenseDraftInput, LineDraftInput
from la_materia.shared.enums import (
    CostNature,
    ExpenseCategory,
    ImportStatus,
    ProrationMethod,
    UserRole,
)
from la_materia.shared.exceptions import (
    AuthenticationError,
    AuthorizationError,
    ConflictError,
)


def test_full_vertical_flow_rbac_versioning_audit_and_backup(tmp_path: Path) -> None:
    app = AppContainer.create(custom_data_dir=tmp_path / "data", acquire_lock=True)
    try:
        # 1. First-admin setup (no default passwords)
        assert app.auth.has_any_user() is False
        admin = app.auth.create_first_admin("admin", "Admin Principal", "SecretPass123!")
        assert app.auth.has_any_user() is True

        with pytest.raises(ConflictError):
            app.auth.create_first_admin("admin2", "Otro", "SecretPass123!")

        # Create operator user and test auth
        app.auth.create_user(admin, "operador", "Operador Uno", UserRole.OPERATOR, "OperPass123!")
        operator = app.auth.authenticate("operador", "OperPass123!")
        assert operator.role == UserRole.OPERATOR

        with pytest.raises(AuthenticationError):
            app.auth.authenticate("operador", "WrongPass999")

        # Operator cannot manage users or settings
        with pytest.raises(AuthorizationError):
            app.auth.list_users(operator)
        with pytest.raises(AuthorizationError):
            app.settings.update_settings(operator, {"company_name": "Hack"})

        # 2. Masters: Suppliers & Products
        sup = app.suppliers.create_supplier(operator, "PROV-01", "Proveedor Global", "China")
        prod_a = app.products.create_product(
            operator, "SKU-A", "Producto A", "unidad", unit_weight=Decimal("1.5")
        )
        prod_b = app.products.create_product(
            operator, "SKU-B", "Producto B", "unidad", unit_weight=Decimal("2.0")
        )

        # Duplicate SKU rejected
        with pytest.raises(ConflictError):
            app.products.create_product(operator, "SKU-A", "Duplicado", "unidad")

        # 3. Create Import and execute Reference Financial Case (ERS Section 9)
        op = app.imports.create_operation(
            operator,
            code="IMP-2026-001",
            supplier_id=sup.id,
            operation_date=date(2026, 12, 1),
            currency="USD",
            default_exchange_rate=Decimal("900"),
            reference="BL-9988",
        )
        detail = app.imports.save_lines_and_expenses(
            operator,
            op.id,
            lines_data=[
                LineDraftInput(
                    product_id=prod_a.id,
                    lot_code="LOTE-A",
                    quantity=Decimal("10"),
                    unit_price_origin=Decimal("5"),
                    currency="USD",
                    exchange_rate=Decimal("900"),
                    exchange_rate_date=date(2026, 12, 1),
                ),
                LineDraftInput(
                    product_id=prod_b.id,
                    lot_code="LOTE-B",
                    quantity=Decimal("20"),
                    unit_price_origin=Decimal("10"),
                    currency="USD",
                    exchange_rate=Decimal("900"),
                    exchange_rate_date=date(2026, 12, 1),
                ),
            ],
            expenses_data=[
                ExpenseDraftInput(
                    category=ExpenseCategory.FREIGHT,
                    description="Flete",
                    amount_origin=Decimal("25000"),
                    currency="CLP",
                    exchange_rate=Decimal("1"),
                    include_in_cost=True,
                    proration_method=ProrationMethod.VALUE,
                    applies_to_all=True,
                ),
                ExpenseDraftInput(
                    category=ExpenseCategory.TRANSPORT,
                    description="Transporte",
                    amount_origin=Decimal("9000"),
                    currency="CLP",
                    exchange_rate=Decimal("1"),
                    include_in_cost=True,
                    proration_method=ProrationMethod.QUANTITY,
                    applies_to_all=True,
                ),
            ],
        )
        assert detail.header.is_calculation_stale is True

        # Cannot delete referenced supplier or product
        with pytest.raises(ConflictError):
            app.suppliers.delete_supplier(operator, sup.id)
        with pytest.raises(ConflictError):
            app.products.delete_product(operator, prod_a.id)

        # Calculate v1
        v1 = app.imports.calculate_operation(operator, op.id)
        assert v1.version_number == 1
        assert v1.is_reconciled is True
        assert v1.grand_total_cost_clp == Decimal("259000")
        assert v1.line_results[0].unit_cost_clp == Decimal("5300.0000")
        assert v1.line_results[1].unit_cost_clp == Decimal("10300.0000")

        # Close and freeze v1
        closed = app.imports.close_operation(operator, op.id)
        assert closed.status == ImportStatus.CLOSED

        # Editing closed import is blocked
        with pytest.raises(ConflictError):
            app.imports.save_lines_and_expenses(operator, op.id, [], [])

        # Editing catalog product DOES NOT alter closed import snapshot
        app.products.update_product(operator, prod_a.id, "SKU-A-NEW", "Nombre Cambiado", "unidad")
        closed_detail = app.imports.get_operation_detail(op.id)
        assert closed_detail.lines[0].sku == "SKU-A"
        assert closed_detail.active_version is not None
        assert closed_detail.active_version.is_frozen is True
        assert closed_detail.active_version.line_results[0].sku == "SKU-A"

        # Operator CANNOT reopen closed import; Admin CAN
        with pytest.raises(AuthorizationError):
            app.imports.reopen_operation(operator, op.id, "Intento sin permiso")

        reopened = app.imports.reopen_operation(admin, op.id, "Ajuste de gasto portuario")
        assert reopened.status == ImportStatus.DRAFT
        assert reopened.current_revision == 2
        assert reopened.is_calculation_stale is True

        # Frozen v1 remains consultable after reopening and recalculating v2
        v2 = app.imports.calculate_operation(admin, op.id)
        assert v2.version_number == 2
        assert v2.revision_number == 2
        v1_again = app.imports.get_calculation_version(v1.id)
        assert v1_again.is_frozen is True
        assert v1_again.grand_total_cost_clp == Decimal("259000")

        # Duplicate operation
        dup = app.imports.duplicate_operation(operator, op.id, "IMP-2026-002")
        assert dup.header.code == "IMP-2026-002"
        assert len(dup.lines) == 2
        assert len(dup.expenses) == 2

        # 4. Commercial simulator scenario linked to v1 (never alters import cost)
        scen = app.commercial.save_scenario(
            operator,
            name="Lista Mayorista",
            calculation_version_id=v1.id,
            sku="SKU-A",
            lot_code="LOTE-A",
            net_sale_price_clp=Decimal("6625"),
            estimated_units=Decimal("10"),
        )
        assert scen.unit_cost_clp == Decimal("5300.0000")
        assert scen.gross_margin == Decimal("0.200000")
        assert scen.markup == Decimal("0.250000")

        # 5. Quotation comparator group (estimated only)
        grp = app.quotations.create_group(operator, "COT-GRP-1", "Comparación Q4")
        app.quotations.create_alternative(
            operator,
            group_id=grp.id,
            code="COT-01",
            supplier_id=sup.id,
            operation_date=date(2026, 12, 2),
            currency="USD",
            default_exchange_rate=Decimal("900"),
            lines=[
                LineDraftInput(
                    product_id=prod_a.id,
                    lot_code="C1",
                    quantity=Decimal("100"),
                    unit_price_origin=Decimal("5"),
                    currency="USD",
                    exchange_rate=Decimal("900"),
                )
            ],
            expenses=[],
        )
        app.quotations.create_alternative(
            operator,
            group_id=grp.id,
            code="COT-02",
            supplier_id=sup.id,
            operation_date=date(2026, 12, 2),
            currency="EUR",
            default_exchange_rate=Decimal("1000"),
            lines=[
                LineDraftInput(
                    product_id=prod_a.id,
                    lot_code="C2",
                    quantity=Decimal("200"),
                    unit_price_origin=Decimal("4"),
                    currency="EUR",
                    exchange_rate=Decimal("1000"),
                )
            ],
            expenses=[],
        )
        comp = app.quotations.compare_group(grp.id)
        assert len(comp.alternatives) == 2
        assert all(
            a.proration_result.cost_nature == CostNature.ESTIMATED for a in comp.alternatives
        )
        assert any(w.code == "QUANTITY_MISMATCH" for w in comp.warnings)

        # 6. Dashboard real DB summary & Audit log
        dash = app.dashboard.get_summary()
        assert dash.total_imports == 2
        assert dash.total_quotations == 2
        assert dash.total_merchandise_clp == Decimal("225000")

        logs = app.audit.list_logs(operator)
        actions = {log.action for log in logs}
        assert {"CREATE", "CALCULATE", "CLOSE", "REOPEN", "DUPLICATE"} <= actions

        # 7. Backup & Admin-only Restore
        bkp = app.settings.create_manual_backup(operator)
        assert bkp.exists()
        with pytest.raises(AuthorizationError):
            app.settings.restore_backup(operator, bkp)
        safety = app.settings.restore_backup(admin, bkp)
        assert safety.exists()
    finally:
        app.close()
