"""Main enterprise desktop window with 9-module sidebar navigation and auto-backup timer."""

from __future__ import annotations

import contextlib
from typing import ClassVar

from PySide6.QtCore import QTimer
from PySide6.QtWidgets import (
    QDialog,
    QFormLayout,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMainWindow,
    QPushButton,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from la_materia import __version__
from la_materia.application.container import AppContainer
from la_materia.application.security import Actor
from la_materia.presentation.dialogs.auth_dialogs import LoginDialog
from la_materia.presentation.views.dashboard_view import DashboardView
from la_materia.presentation.views.excel_view import ExcelView
from la_materia.presentation.views.history_view import HistoryView
from la_materia.presentation.views.imports_view import ImportsView
from la_materia.presentation.views.products_view import ProductsView
from la_materia.presentation.views.quotations_view import QuotationsView
from la_materia.presentation.views.settings_view import SettingsView
from la_materia.presentation.views.simulator_view import SimulatorView
from la_materia.presentation.views.suppliers_view import SuppliersView
from la_materia.presentation.widgets import show_error, show_info
from la_materia.shared.enums import USER_ROLE_LABELS
from la_materia.shared.exceptions import LaMateriaError


class ChangePasswordDialog(QDialog):
    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self.setWindowTitle("Cambiar mi contraseña")
        self.setMinimumWidth(380)
        lay = QVBoxLayout(self)
        form = QFormLayout()
        self.current_edit = QLineEdit()
        self.current_edit.setEchoMode(QLineEdit.EchoMode.Password)
        self.new_edit = QLineEdit()
        self.new_edit.setEchoMode(QLineEdit.EchoMode.Password)
        self.confirm_edit = QLineEdit()
        self.confirm_edit.setEchoMode(QLineEdit.EchoMode.Password)
        form.addRow("Contraseña actual:", self.current_edit)
        form.addRow("Nueva contraseña:", self.new_edit)
        form.addRow("Confirmar nueva:", self.confirm_edit)
        lay.addLayout(form)
        btns = QHBoxLayout()
        btns.addStretch()
        c_btn = QPushButton("Cancelar")
        c_btn.clicked.connect(self.reject)
        ok_btn = QPushButton("Actualizar contraseña")
        ok_btn.setObjectName("PrimaryButton")
        ok_btn.clicked.connect(self.accept)
        btns.addWidget(c_btn)
        btns.addWidget(ok_btn)
        lay.addLayout(btns)


class MainWindow(QMainWindow):
    NAV_ITEMS: ClassVar[tuple[tuple[str, str], ...]] = (
        ("dashboard", "Inicio"),
        ("imports", "Importaciones"),
        ("products", "Productos"),
        ("suppliers", "Proveedores"),
        ("quotations", "Cotizaciones"),
        ("simulator", "Simulador"),
        ("history", "Historial"),
        ("excel", "Importar / Exportar"),
        ("settings", "Configuración"),
    )

    def __init__(self, app: AppContainer, actor: Actor) -> None:
        super().__init__()
        self._app = app
        self._actor = actor

        self.setWindowTitle(f"La Matería Cost Manager v{__version__}")
        self.resize(1280, 800)
        self.setMinimumSize(1024, 680)

        central = QWidget()
        self.setCentralWidget(central)
        root = QHBoxLayout(central)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)

        # Sidebar
        sidebar = QFrame()
        sidebar.setObjectName("SidebarFrame")
        sidebar.setFixedWidth(226)
        sb_lay = QVBoxLayout(sidebar)
        sb_lay.setContentsMargins(12, 16, 12, 14)
        sb_lay.setSpacing(4)

        brand = QLabel("LA MATERÍA")
        brand.setObjectName("BrandTitle")
        brand_sub = QLabel(f"Cost Manager · v{__version__}")
        brand_sub.setObjectName("BrandSubtitle")
        sb_lay.addWidget(brand)
        sb_lay.addWidget(brand_sub)
        sb_lay.addSpacing(14)

        self._nav_buttons: dict[str, QPushButton] = {}
        for key, label in self.NAV_ITEMS:
            btn = QPushButton(label)
            btn.setObjectName("NavButton")
            btn.setProperty("active", False)
            btn.clicked.connect(lambda _=False, k=key: self.navigate(k))
            self._nav_buttons[key] = btn
            sb_lay.addWidget(btn)

        sb_lay.addStretch()

        # User profile card
        user_card = QFrame()
        user_card.setObjectName("SidebarUserCard")
        uc_lay = QVBoxLayout(user_card)
        uc_lay.setContentsMargins(10, 8, 10, 8)
        uc_lay.setSpacing(4)

        self._user_name_lbl = QLabel("")
        self._user_name_lbl.setObjectName("SidebarUserName")
        self._user_meta_lbl = QLabel("")
        self._user_meta_lbl.setObjectName("SidebarUserMeta")
        uc_lay.addWidget(self._user_name_lbl)
        uc_lay.addWidget(self._user_meta_lbl)

        u_btns = QHBoxLayout()
        pw_btn = QPushButton("Clave")
        pw_btn.clicked.connect(self._on_change_password)
        logout_btn = QPushButton("Cambiar usuario")
        logout_btn.clicked.connect(self._on_switch_user)
        u_btns.addWidget(pw_btn)
        u_btns.addWidget(logout_btn)
        uc_lay.addLayout(u_btns)
        sb_lay.addWidget(user_card)

        root.addWidget(sidebar)

        # Stacked Views
        self._stack = QStackedWidget()
        self._views: dict[str, QWidget] = {
            "dashboard": DashboardView(
                self._app, on_navigate=self.navigate, on_open_import=self.open_import
            ),
            "imports": ImportsView(self._app, self.current_actor),
            "products": ProductsView(self._app, self.current_actor),
            "suppliers": SuppliersView(self._app, self.current_actor),
            "quotations": QuotationsView(self._app, self.current_actor),
            "simulator": SimulatorView(self._app, self.current_actor),
            "history": HistoryView(self._app, self.current_actor),
            "excel": ExcelView(self._app, self.current_actor),
            "settings": SettingsView(
                self._app, self.current_actor, on_after_restore=self._refresh_all_views
            ),
        }
        for view in self._views.values():
            self._stack.addWidget(view)
        root.addWidget(self._stack, 1)

        self._update_user_card()
        self.navigate("dashboard")

        # Daily auto-backup timer while app stays open (every 6 hours)
        self._backup_timer = QTimer(self)
        self._backup_timer.setInterval(6 * 60 * 60 * 1000)
        self._backup_timer.timeout.connect(self._run_auto_backup_safe)
        self._backup_timer.start()
        self._run_auto_backup_safe()

    def current_actor(self) -> Actor:
        return self._actor

    def _update_user_card(self) -> None:
        self._user_name_lbl.setText(self._actor.full_name)
        role_lbl = USER_ROLE_LABELS.get(self._actor.role, self._actor.role.value)
        mode_lbl = self._app.storage_paths.mode.capitalize()
        self._user_meta_lbl.setText(f"{role_lbl} · Modo {mode_lbl}")

    def navigate(self, key: str) -> None:
        view = self._views.get(key)
        if view is None:
            return
        for k, btn in self._nav_buttons.items():
            btn.setProperty("active", k == key)
            btn.style().unpolish(btn)
            btn.style().polish(btn)
        self._stack.setCurrentWidget(view)
        if hasattr(view, "refresh"):
            view.refresh()

    def open_import(self, operation_id: str) -> None:
        self.navigate("imports")
        imp_view = self._views["imports"]
        assert isinstance(imp_view, ImportsView)
        imp_view.open_operation(operation_id)

    def _refresh_all_views(self) -> None:
        self.navigate("dashboard")

    def _run_auto_backup_safe(self) -> None:
        with contextlib.suppress(Exception):
            self._app.settings.run_daily_auto_backup_if_needed()

    def _on_change_password(self) -> None:
        dlg = ChangePasswordDialog(self)
        if dlg.exec() != QDialog.DialogCode.Accepted:
            return
        if dlg.new_edit.text() != dlg.confirm_edit.text():
            show_error(self, "Error", "Las contraseñas nuevas no coinciden.")
            return
        try:
            self._app.auth.change_own_password(
                self._actor, dlg.current_edit.text(), dlg.new_edit.text()
            )
            show_info(self, "Listo", "Su contraseña ha sido actualizada.")
        except LaMateriaError as exc:
            show_error(self, "Error", str(exc))

    def _on_switch_user(self) -> None:
        dlg = LoginDialog(self._app.auth, self)
        if dlg.exec() == QDialog.DialogCode.Accepted and dlg.authenticated_actor:
            self._actor = dlg.authenticated_actor
            self._update_user_card()
            self.navigate("dashboard")
