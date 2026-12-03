"""First-admin setup wizard and login dialogs (M11, RNF-01)."""

from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QDialog,
    QFormLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QVBoxLayout,
)

from la_materia.application.security import Actor
from la_materia.application.services.auth_service import AuthService
from la_materia.shared.exceptions import LaMateriaError


class FirstAdminDialog(QDialog):
    """Initial setup wizard creating the first Administrator without default passwords."""

    def __init__(self, auth_service: AuthService, parent=None) -> None:
        super().__init__(parent)
        self._auth = auth_service
        self.created_actor: Actor | None = None
        self.setWindowTitle("Configuración Inicial — La Matería Cost Manager")
        self.setMinimumWidth(440)
        self.setModal(True)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(24, 22, 24, 22)
        layout.setSpacing(14)

        title = QLabel("Bienvenido a La Matería Cost Manager")
        title.setObjectName("PageTitle")
        subtitle = QLabel(
            "No existen usuarios registrados. Cree la cuenta del primer Administrador "
            "para proteger el acceso local (mínimo 8 caracteres)."
        )
        subtitle.setObjectName("PageSubtitle")
        subtitle.setWordWrap(True)
        layout.addWidget(title)
        layout.addWidget(subtitle)

        self.error_lbl = QLabel("")
        self.error_lbl.setObjectName("BannerDanger")
        self.error_lbl.setWordWrap(True)
        self.error_lbl.setVisible(False)
        layout.addWidget(self.error_lbl)

        form = QFormLayout()
        form.setSpacing(10)
        self.username_edit = QLineEdit()
        self.username_edit.setPlaceholderText("ej. admin")
        self.full_name_edit = QLineEdit()
        self.full_name_edit.setPlaceholderText("Nombre y apellido")
        self.password_edit = QLineEdit()
        self.password_edit.setEchoMode(QLineEdit.EchoMode.Password)
        self.password_edit.setPlaceholderText("Mínimo 8 caracteres")
        self.confirm_edit = QLineEdit()
        self.confirm_edit.setEchoMode(QLineEdit.EchoMode.Password)
        self.confirm_edit.setPlaceholderText("Repita la contraseña")

        form.addRow("Usuario:", self.username_edit)
        form.addRow("Nombre completo:", self.full_name_edit)
        form.addRow("Contraseña:", self.password_edit)
        form.addRow("Confirmar contraseña:", self.confirm_edit)
        layout.addLayout(form)

        btn_row = QHBoxLayout()
        btn_row.addStretch()
        cancel_btn = QPushButton("Salir")
        cancel_btn.clicked.connect(self.reject)
        self.submit_btn = QPushButton("Crear administrador e ingresar")
        self.submit_btn.setObjectName("PrimaryButton")
        self.submit_btn.setDefault(True)
        self.submit_btn.clicked.connect(self._on_submit)
        btn_row.addWidget(cancel_btn)
        btn_row.addWidget(self.submit_btn)
        layout.addLayout(btn_row)

    def _on_submit(self) -> None:
        self.error_lbl.setVisible(False)
        pw = self.password_edit.text()
        if pw != self.confirm_edit.text():
            self.error_lbl.setText("Las contraseñas no coinciden.")
            self.error_lbl.setVisible(True)
            return
        try:
            self.created_actor = self._auth.create_first_admin(
                username=self.username_edit.text(),
                full_name=self.full_name_edit.text(),
                password=pw,
            )
        except LaMateriaError as exc:
            self.error_lbl.setText(str(exc))
            self.error_lbl.setVisible(True)
            return
        self.accept()


class LoginDialog(QDialog):
    """Local Argon2id authentication dialog."""

    def __init__(self, auth_service: AuthService, parent=None) -> None:
        super().__init__(parent)
        self._auth = auth_service
        self.authenticated_actor: Actor | None = None
        self.setWindowTitle("Iniciar Sesión — La Matería Cost Manager")
        self.setMinimumWidth(390)
        self.setModal(True)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(24, 22, 24, 22)
        layout.setSpacing(14)

        title = QLabel("La Matería Cost Manager")
        title.setObjectName("PageTitle")
        title.setAlignment(Qt.AlignmentFlag.AlignLeft)
        subtitle = QLabel("Ingrese sus credenciales locales para continuar.")
        subtitle.setObjectName("PageSubtitle")
        layout.addWidget(title)
        layout.addWidget(subtitle)

        self.error_lbl = QLabel("")
        self.error_lbl.setObjectName("BannerDanger")
        self.error_lbl.setWordWrap(True)
        self.error_lbl.setVisible(False)
        layout.addWidget(self.error_lbl)

        form = QFormLayout()
        form.setSpacing(10)
        self.username_edit = QLineEdit()
        self.username_edit.setPlaceholderText("Usuario")
        self.password_edit = QLineEdit()
        self.password_edit.setEchoMode(QLineEdit.EchoMode.Password)
        self.password_edit.setPlaceholderText("Contraseña")
        form.addRow("Usuario:", self.username_edit)
        form.addRow("Contraseña:", self.password_edit)
        layout.addLayout(form)

        btn_row = QHBoxLayout()
        btn_row.addStretch()
        exit_btn = QPushButton("Salir")
        exit_btn.clicked.connect(self.reject)
        self.login_btn = QPushButton("Ingresar")
        self.login_btn.setObjectName("PrimaryButton")
        self.login_btn.setDefault(True)
        self.login_btn.clicked.connect(self._on_login)
        btn_row.addWidget(exit_btn)
        btn_row.addWidget(self.login_btn)
        layout.addLayout(btn_row)

    def _on_login(self) -> None:
        self.error_lbl.setVisible(False)
        try:
            self.authenticated_actor = self._auth.authenticate(
                username=self.username_edit.text(),
                password=self.password_edit.text(),
            )
        except LaMateriaError as exc:
            self.error_lbl.setText(str(exc))
            self.error_lbl.setVisible(True)
            self.password_edit.clear()
            self.password_edit.setFocus()
            return
        self.accept()
