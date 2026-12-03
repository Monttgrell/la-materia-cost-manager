"""M11 Settings, Storage, Backups/Restore, and Admin User Management View."""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDialog,
    QFileDialog,
    QFormLayout,
    QHBoxLayout,
    QInputDialog,
    QLabel,
    QLineEdit,
    QPushButton,
    QSpinBox,
    QTableWidget,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from la_materia.application.container import AppContainer
from la_materia.application.security import Actor, Permission, has_permission
from la_materia.application.services.auth_service import UserDTO
from la_materia.presentation.widgets import (
    configure_table,
    confirm_action,
    create_page_header,
    make_item,
    show_error,
    show_info,
)
from la_materia.shared.enums import USER_ROLE_LABELS, UserRole
from la_materia.shared.exceptions import LaMateriaError


class UserEditorDialog(QDialog):
    def __init__(self, user: UserDTO | None = None, parent=None) -> None:
        super().__init__(parent)
        self.setWindowTitle("Editar usuario" if user else "Nuevo usuario")
        self.setMinimumWidth(410)
        lay = QVBoxLayout(self)
        form = QFormLayout()

        self.username_edit = QLineEdit(user.username if user else "")
        self.username_edit.setReadOnly(user is not None)
        self.full_name_edit = QLineEdit(user.full_name if user else "")
        self.role_combo = QComboBox()
        for r in UserRole:
            self.role_combo.addItem(USER_ROLE_LABELS[r], r)
        if user:
            idx = self.role_combo.findData(user.role)
            if idx >= 0:
                self.role_combo.setCurrentIndex(idx)
        self.active_chk = QCheckBox("Usuario activo")
        self.active_chk.setChecked(user.is_active if user else True)

        self.password_edit = QLineEdit()
        self.password_edit.setEchoMode(QLineEdit.EchoMode.Password)
        self.password_edit.setPlaceholderText("Mínimo 8 caracteres")

        form.addRow("Usuario *:", self.username_edit)
        form.addRow("Nombre completo *:", self.full_name_edit)
        form.addRow("Rol *:", self.role_combo)
        if user is None:
            form.addRow("Contraseña inicial *:", self.password_edit)
        else:
            form.addRow("Estado:", self.active_chk)
        lay.addLayout(form)

        btns = QHBoxLayout()
        btns.addStretch()
        c_btn = QPushButton("Cancelar")
        c_btn.clicked.connect(self.reject)
        ok_btn = QPushButton("Guardar")
        ok_btn.setObjectName("PrimaryButton")
        ok_btn.clicked.connect(self.accept)
        btns.addWidget(c_btn)
        btns.addWidget(ok_btn)
        lay.addLayout(btns)


class SettingsView(QWidget):
    def __init__(
        self,
        app: AppContainer,
        get_actor: Callable[[], Actor],
        on_after_restore: Callable[[], None],
    ) -> None:
        super().__init__()
        self._app = app
        self._get_actor = get_actor
        self._on_after_restore = on_after_restore
        self._users: list[UserDTO] = []

        root = QVBoxLayout(self)
        root.setContentsMargins(20, 18, 20, 18)
        root.setSpacing(12)

        header, _actions = create_page_header(
            "Configuración, Respaldos y Usuarios",
            "Preferencias locales, respaldos SQLite, restauración validada y gestión de accesos.",
        )
        root.addWidget(header)

        self.tabs = QTabWidget()
        self.tabs.addTab(self._build_general_tab(), "Preferencias y Almacenamiento")
        self.tabs.addTab(self._build_backups_tab(), "Respaldos y Restauración")
        self._users_tab = self._build_users_tab()
        self.tabs.addTab(self._users_tab, "Usuarios y Roles")
        root.addWidget(self.tabs, 1)

    def _build_general_tab(self) -> QWidget:
        tab = QWidget()
        lay = QVBoxLayout(tab)
        lay.setContentsMargins(16, 16, 16, 16)
        lay.setSpacing(12)

        form = QFormLayout()
        self.company_edit = QLineEdit()
        self.default_curr_edit = QLineEdit()
        self.auto_bkp_chk = QCheckBox(
            "Activar respaldo automático diario mientras la app esté abierta"
        )
        self.retention_spin = QSpinBox()
        self.retention_spin.setRange(1, 365)

        paths = self._app.storage_paths
        mode_lbl = QLabel(f"{paths.mode.upper()} — Base de datos: {paths.db_path}")
        mode_lbl.setWordWrap(True)
        bkp_dir_lbl = QLabel(str(paths.backups_dir))
        bkp_dir_lbl.setWordWrap(True)

        form.addRow("Empresa:", self.company_edit)
        form.addRow("Moneda de origen por defecto:", self.default_curr_edit)
        form.addRow("Respaldos automáticos:", self.auto_bkp_chk)
        form.addRow("Retención de copias automáticas:", self.retention_spin)
        form.addRow("Modo de almacenamiento:", mode_lbl)
        form.addRow("Carpeta de respaldos:", bkp_dir_lbl)
        lay.addLayout(form)

        note = QLabel(
            "Importante: no abra la misma base SQLite simultáneamente desde carpetas sincronizadas "
            "(OneDrive/Google Drive) o unidades de red. Para trasladar datos entre equipos utilice "
            "un respaldo consistente desde la pestaña 'Respaldos y Restauración'."
        )
        note.setObjectName("BannerInfo")
        note.setWordWrap(True)
        lay.addWidget(note)

        row = QHBoxLayout()
        self.save_settings_btn = QPushButton("Guardar preferencias (Admin)")
        self.save_settings_btn.setObjectName("PrimaryButton")
        self.save_settings_btn.clicked.connect(self._on_save_settings)
        row.addWidget(self.save_settings_btn)
        row.addStretch()
        lay.addLayout(row)
        lay.addStretch()
        return tab

    def _build_backups_tab(self) -> QWidget:
        tab = QWidget()
        lay = QVBoxLayout(tab)
        lay.setContentsMargins(16, 16, 16, 16)
        lay.setSpacing(10)

        bar = QHBoxLayout()
        manual_btn = QPushButton("Crear respaldo manual ahora")
        manual_btn.setObjectName("PrimaryButton")
        manual_btn.clicked.connect(self._on_manual_backup)
        self.restore_btn = QPushButton("Restaurar desde archivo (Admin)...")
        self.restore_btn.setObjectName("WarningButton")
        self.restore_btn.clicked.connect(self._on_restore_backup)
        bar.addWidget(manual_btn)
        bar.addWidget(self.restore_btn)
        bar.addStretch()
        lay.addLayout(bar)

        self.backups_table = QTableWidget()
        configure_table(
            self.backups_table,
            ["Archivo de respaldo", "Fecha", "Tipo", "Tamaño (KB)"],
            stretch_col=0,
        )
        lay.addWidget(self.backups_table, 1)
        return tab

    def _build_users_tab(self) -> QWidget:
        tab = QWidget()
        lay = QVBoxLayout(tab)
        lay.setContentsMargins(16, 16, 16, 16)
        lay.setSpacing(10)

        self.users_notice_lbl = QLabel(
            "Solo los Administradores pueden gestionar cuentas de usuario y permisos."
        )
        self.users_notice_lbl.setObjectName("BannerInfo")
        lay.addWidget(self.users_notice_lbl)

        bar = QHBoxLayout()
        self.add_user_btn = QPushButton("+ Nuevo usuario")
        self.add_user_btn.setObjectName("PrimaryButton")
        self.add_user_btn.clicked.connect(self._on_add_user)
        self.edit_user_btn = QPushButton("Editar usuario")
        self.edit_user_btn.clicked.connect(self._on_edit_user)
        self.reset_pw_btn = QPushButton("Restablecer contraseña")
        self.reset_pw_btn.clicked.connect(self._on_reset_password)
        bar.addWidget(self.add_user_btn)
        bar.addWidget(self.edit_user_btn)
        bar.addWidget(self.reset_pw_btn)
        bar.addStretch()
        lay.addLayout(bar)

        self.users_table = QTableWidget()
        configure_table(
            self.users_table,
            ["Usuario", "Nombre completo", "Rol", "Estado", "Último acceso"],
            stretch_col=1,
        )
        lay.addWidget(self.users_table, 1)
        return tab

    def refresh(self) -> None:
        actor = self._get_actor()
        is_admin = has_permission(actor, Permission.MANAGE_USERS)

        settings = self._app.settings.get_all_settings()
        self.company_edit.setText(settings.get("company_name", "La Matería"))
        self.default_curr_edit.setText(settings.get("default_exchange_currency", "USD"))
        self.auto_bkp_chk.setChecked(settings.get("auto_backup_enabled", "true").lower() == "true")
        self.retention_spin.setValue(int(settings.get("auto_backup_retention", "30")))
        self.save_settings_btn.setEnabled(is_admin)
        self.restore_btn.setEnabled(has_permission(actor, Permission.RESTORE_BACKUP))

        backups = self._app.settings.list_backups()
        self.backups_table.setRowCount(len(backups))
        for idx, b in enumerate(backups):
            self.backups_table.setItem(idx, 0, make_item(b.path.name, user_data=b.path))
            self.backups_table.setItem(
                idx, 1, make_item(b.created_at.strftime("%Y-%m-%d %H:%M:%S"))
            )
            self.backups_table.setItem(
                idx,
                2,
                make_item("Automático" if b.is_auto else "Manual", Qt.AlignmentFlag.AlignCenter),
            )
            self.backups_table.setItem(
                idx,
                3,
                make_item(
                    f"{b.size_bytes / 1024:.1f}",
                    Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter,
                ),
            )

        self.users_notice_lbl.setVisible(not is_admin)
        self.add_user_btn.setEnabled(is_admin)
        self.edit_user_btn.setEnabled(is_admin)
        self.reset_pw_btn.setEnabled(is_admin)
        if is_admin:
            self._users = self._app.auth.list_users(actor)
            self.users_table.setRowCount(len(self._users))
            for idx, u in enumerate(self._users):
                last = u.last_login_at.strftime("%Y-%m-%d %H:%M") if u.last_login_at else "—"
                self.users_table.setItem(idx, 0, make_item(u.username, user_data=u.id))
                self.users_table.setItem(idx, 1, make_item(u.full_name))
                self.users_table.setItem(idx, 2, make_item(USER_ROLE_LABELS[u.role]))
                self.users_table.setItem(
                    idx,
                    3,
                    make_item(
                        "Activo" if u.is_active else "Inactivo", Qt.AlignmentFlag.AlignCenter
                    ),
                )
                self.users_table.setItem(idx, 4, make_item(last))
        else:
            self._users = []
            self.users_table.setRowCount(0)

    def _on_save_settings(self) -> None:
        try:
            self._app.settings.update_settings(
                self._get_actor(),
                {
                    "company_name": self.company_edit.text().strip() or "La Matería",
                    "default_exchange_currency": self.default_curr_edit.text().strip().upper()
                    or "USD",
                    "auto_backup_enabled": "true" if self.auto_bkp_chk.isChecked() else "false",
                    "auto_backup_retention": str(self.retention_spin.value()),
                },
            )
            show_info(self, "Configuración guardada", "Preferencias actualizadas correctamente.")
        except LaMateriaError as exc:
            show_error(self, "Error", str(exc))

    def _on_manual_backup(self) -> None:
        try:
            path = self._app.settings.create_manual_backup(self._get_actor())
            self.refresh()
            show_info(self, "Respaldo creado", f"Respaldo consistente verificado:\n{path}")
        except LaMateriaError as exc:
            show_error(self, "Error de respaldo", str(exc))

    def _on_restore_backup(self) -> None:
        path, _ = QFileDialog.getOpenFileName(
            self,
            "Seleccionar respaldo SQLite para restaurar",
            str(self._app.storage_paths.backups_dir),
            "Base de datos SQLite (*.sqlite3 *.db)",
        )
        if not path:
            return
        if not confirm_action(
            self,
            "Confirmar restauración de base de datos",
            f"¿Confirma restaurar la base de datos desde:\n{path}?\n\n"
            "Se creará una copia de seguridad previa antes de reemplazar los datos actuales.",
        ):
            return
        try:
            safety = self._app.settings.restore_backup(self._get_actor(), Path(path))
            self.refresh()
            self._on_after_restore()
            show_info(
                self,
                "Restauración completada",
                f"Base de datos restaurada y validada.\nCopia previa guardada en:\n{safety.name}",
            )
        except LaMateriaError as exc:
            show_error(self, "Error al restaurar", str(exc))

    def _selected_user(self) -> UserDTO | None:
        row = self.users_table.currentRow()
        if row < 0 or row >= len(self._users):
            return None
        return self._users[row]

    def _on_add_user(self) -> None:
        dlg = UserEditorDialog(parent=self)
        if dlg.exec() != QDialog.DialogCode.Accepted:
            return
        try:
            self._app.auth.create_user(
                actor=self._get_actor(),
                username=dlg.username_edit.text(),
                full_name=dlg.full_name_edit.text(),
                role=UserRole(dlg.role_combo.currentData()),
                password=dlg.password_edit.text(),
            )
            self.refresh()
        except LaMateriaError as exc:
            show_error(self, "Error al crear usuario", str(exc))

    def _on_edit_user(self) -> None:
        u = self._selected_user()
        if u is None:
            return
        dlg = UserEditorDialog(user=u, parent=self)
        if dlg.exec() != QDialog.DialogCode.Accepted:
            return
        try:
            self._app.auth.update_user(
                actor=self._get_actor(),
                user_id=u.id,
                full_name=dlg.full_name_edit.text(),
                role=UserRole(dlg.role_combo.currentData()),
                is_active=dlg.active_chk.isChecked(),
            )
            self.refresh()
        except LaMateriaError as exc:
            show_error(self, "Error al actualizar usuario", str(exc))

    def _on_reset_password(self) -> None:
        u = self._selected_user()
        if u is None:
            return
        new_pw, ok = QInputDialog.getText(
            self,
            "Restablecer contraseña",
            f"Nueva contraseña para '{u.username}' (mínimo 8 caracteres):",
            QLineEdit.EchoMode.Password,
        )
        if not ok or not new_pw:
            return
        try:
            self._app.auth.reset_password(self._get_actor(), u.id, new_pw)
            show_info(
                self, "Contraseña actualizada", f"Se restableció la contraseña de '{u.username}'."
            )
        except LaMateriaError as exc:
            show_error(self, "Error", str(exc))
