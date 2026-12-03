"""PySide6 UI tests (pytest-qt) covering Auth wizards, all 9 views, RBAC UI, and calculations."""

from __future__ import annotations

from datetime import date
from decimal import Decimal
from pathlib import Path

from PySide6.QtCore import Qt

from la_materia.application.container import AppContainer
from la_materia.application.services.import_service import ExpenseDraftInput, LineDraftInput
from la_materia.presentation.dialogs.auth_dialogs import FirstAdminDialog, LoginDialog
from la_materia.presentation.main_window import MainWindow
from la_materia.presentation.views.imports_view import ImportsView
from la_materia.presentation.views.settings_view import SettingsView
from la_materia.presentation.views.simulator_view import SimulatorView
from la_materia.shared.enums import ExpenseCategory, ProrationMethod, UserRole


def test_first_admin_and_login_dialogs(qtbot, tmp_path: Path) -> None:
    app = AppContainer.create(custom_data_dir=tmp_path / "ui_auth", acquire_lock=False)
    try:
        wizard = FirstAdminDialog(app.auth)
        qtbot.addWidget(wizard)
        wizard.show()
        wizard.username_edit.setText("admin")
        wizard.full_name_edit.setText("Administrador Principal")
        wizard.password_edit.setText("Pass12345!")
        wizard.confirm_edit.setText("Mismatch!")
        qtbot.mouseClick(wizard.submit_btn, Qt.MouseButton.LeftButton)
        assert wizard.error_lbl.isVisible() is True
        assert wizard.created_actor is None

        wizard.confirm_edit.setText("Pass12345!")
        qtbot.mouseClick(wizard.submit_btn, Qt.MouseButton.LeftButton)
        assert wizard.created_actor is not None
        assert wizard.created_actor.username == "admin"

        login = LoginDialog(app.auth)
        qtbot.addWidget(login)
        login.show()
        login.username_edit.setText("admin")
        login.password_edit.setText("WrongPassword")
        qtbot.mouseClick(login.login_btn, Qt.MouseButton.LeftButton)
        assert login.authenticated_actor is None
        assert login.error_lbl.isVisible() is True

        login.password_edit.setText("Pass12345!")
        qtbot.mouseClick(login.login_btn, Qt.MouseButton.LeftButton)
        assert login.authenticated_actor is not None
        assert login.authenticated_actor.role == UserRole.ADMIN
    finally:
        app.close()


def test_main_window_all_nine_modules_and_rbac(qtbot, tmp_path: Path) -> None:
    app = AppContainer.create(custom_data_dir=tmp_path / "ui_main", acquire_lock=False)
    try:
        admin = app.auth.create_first_admin("admin", "Admin", "AdminPass123!")
        app.auth.create_user(admin, "oper", "Operador", UserRole.OPERATOR, "OperPass123!")
        operator = app.auth.authenticate("oper", "OperPass123!")

        sup = app.suppliers.create_supplier(admin, "SUP-1", "Proveedor Uno", "China")
        p_a = app.products.create_product(admin, "SKU-A", "Producto A", "unidad")
        p_b = app.products.create_product(admin, "SKU-B", "Producto B", "unidad")

        op = app.imports.create_operation(
            admin, "IMP-UI-01", sup.id, date(2026, 12, 1), "USD", Decimal("900")
        )
        app.imports.save_lines_and_expenses(
            admin,
            op.id,
            lines_data=[
                LineDraftInput(p_a.id, "LA", Decimal("10"), Decimal("5"), "USD", Decimal("900")),
                LineDraftInput(p_b.id, "LB", Decimal("20"), Decimal("10"), "USD", Decimal("900")),
            ],
            expenses_data=[
                ExpenseDraftInput(
                    ExpenseCategory.FREIGHT,
                    "Flete",
                    Decimal("25000"),
                    "CLP",
                    Decimal("1"),
                    proration_method=ProrationMethod.VALUE,
                ),
                ExpenseDraftInput(
                    ExpenseCategory.TRANSPORT,
                    "Transporte",
                    Decimal("9000"),
                    "CLP",
                    Decimal("1"),
                    proration_method=ProrationMethod.QUANTITY,
                ),
            ],
        )
        app.imports.calculate_operation(admin, op.id)
        app.imports.close_operation(admin, op.id)

        # Open MainWindow as ADMIN and traverse all 9 modules
        win = MainWindow(app, admin)
        qtbot.addWidget(win)
        for key, _label in MainWindow.NAV_ITEMS:
            win.navigate(key)

        # Inspect closed import in ImportsView
        win.open_import(op.id)
        imp_view = win._views["imports"]
        assert isinstance(imp_view, ImportsView)
        assert "CONCILIADO EXACTO" in imp_view.reconcile_banner.text()
        assert "$259.000" in imp_view.reconcile_banner.text()
        assert imp_view.res_lines_table.rowCount() == 2
        assert imp_view.res_lines_table.item(0, 13).text() == "$5.300,0000"
        assert imp_view.res_lines_table.item(1, 13).text() == "$10.300,0000"
        assert imp_view.reopen_btn.isEnabled() is True

        # Test Commercial Simulator live preview
        win.navigate("simulator")
        sim_view = win._views["simulator"]
        assert isinstance(sim_view, SimulatorView)
        sim_view.price_edit.setText("6625")
        assert sim_view.k_margin._value_lbl.text() == "20,00%"
        assert sim_view.k_markup._value_lbl.text() == "25,00%"

        # Verify RBAC in SettingsView for Admin vs Operator
        win.navigate("settings")
        set_view = win._views["settings"]
        assert isinstance(set_view, SettingsView)
        assert set_view.users_table.rowCount() == 2
        assert set_view.add_user_btn.isEnabled() is True
        win.close()

        # Open as OPERATOR -> restricted admin controls disabled
        win_op = MainWindow(app, operator)
        qtbot.addWidget(win_op)
        win_op.open_import(op.id)
        imp_op = win_op._views["imports"]
        assert isinstance(imp_op, ImportsView)
        assert imp_op.reopen_btn.isEnabled() is False

        win_op.navigate("settings")
        set_op = win_op._views["settings"]
        assert isinstance(set_op, SettingsView)
        assert set_op.add_user_btn.isEnabled() is False
        assert set_op.restore_btn.isEnabled() is False
        win_op.close()
    finally:
        app.close()
