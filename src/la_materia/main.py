"""Desktop application entry point for La Matería Cost Manager."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from PySide6.QtWidgets import QApplication, QDialog, QMessageBox

from la_materia.application.container import AppContainer
from la_materia.presentation.dialogs.auth_dialogs import FirstAdminDialog, LoginDialog
from la_materia.presentation.main_window import MainWindow
from la_materia.presentation.theme import APP_STYLESHEET
from la_materia.shared.exceptions import ConcurrencyError


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        prog="la-materia",
        description="La Matería Cost Manager — Prorrateo de Importaciones",
    )
    parser.add_argument(
        "--portable",
        action="store_true",
        help="Guardar BD, respaldos y logs en portable_data/ junto al ejecutable.",
    )
    parser.add_argument(
        "--data-dir",
        type=Path,
        default=None,
        help="Directorio personalizado para almacenar la base de datos y respaldos.",
    )
    parser.add_argument(
        "--smoke-test",
        action="store_true",
        help="Verifica inicialización de BD, migraciones y Qt sin abrir ventana interactiva.",
    )
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    qt_app = QApplication(sys.argv)
    qt_app.setApplicationName("La Matería Cost Manager")
    qt_app.setOrganizationName("La Matería")
    qt_app.setStyleSheet(APP_STYLESHEET)

    try:
        container = AppContainer.create(
            custom_data_dir=args.data_dir,
            force_portable=args.portable,
            acquire_lock=True,
            use_migrations=True,
        )
    except ConcurrencyError as exc:
        QMessageBox.warning(None, "Instancia ya abierta", str(exc))
        return 2
    except Exception as exc:
        QMessageBox.critical(
            None,
            "Error de inicio",
            f"No se pudo inicializar La Matería Cost Manager:\n{exc}",
        )
        return 1

    try:
        if args.smoke_test:
            return 0

        if not container.auth.has_any_user():
            wizard = FirstAdminDialog(container.auth)
            if wizard.exec() != QDialog.DialogCode.Accepted or wizard.created_actor is None:
                return 0
            actor = wizard.created_actor
        else:
            login = LoginDialog(container.auth)
            if login.exec() != QDialog.DialogCode.Accepted or login.authenticated_actor is None:
                return 0
            actor = login.authenticated_actor

        window = MainWindow(container, actor)
        window.show()
        return qt_app.exec()
    finally:
        container.close()


if __name__ == "__main__":
    raise SystemExit(main())
