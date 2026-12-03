"""M09 Audit & History View — Strictly read-only audit trail with diff inspection."""

from __future__ import annotations

from collections.abc import Callable

from PySide6.QtWidgets import (
    QComboBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPlainTextEdit,
    QPushButton,
    QSplitter,
    QTableWidget,
    QVBoxLayout,
    QWidget,
)

from la_materia.application.audit import AuditLogDTO
from la_materia.application.container import AppContainer
from la_materia.application.security import Actor
from la_materia.presentation.widgets import (
    configure_table,
    create_page_header,
    make_item,
)
from la_materia.shared.enums import AuditAction


class HistoryView(QWidget):
    def __init__(self, app: AppContainer, get_actor: Callable[[], Actor]) -> None:
        super().__init__()
        self._app = app
        self._get_actor = get_actor
        self._logs: list[AuditLogDTO] = []

        root = QVBoxLayout(self)
        root.setContentsMargins(20, 18, 20, 18)
        root.setSpacing(12)

        header, actions = create_page_header(
            "Historial y Auditoría",
            "Registro inmutable de altas, cambios, cálculos, cierres, reaperturas y Excel.",
        )
        refresh_btn = QPushButton("Actualizar")
        refresh_btn.clicked.connect(self.refresh)
        actions.addWidget(refresh_btn)
        root.addWidget(header)

        note = QLabel(
            "El historial no puede editarse ni eliminarse desde la interfaz. "
            "Nota técnica: en instalaciones locales SQLite, el acceso directo al archivo .sqlite3 "
            "fuera de la aplicación podría comprometer la integridad de la auditoría."
        )
        note.setObjectName("BannerInfo")
        note.setWordWrap(True)
        root.addWidget(note)

        fbar = QHBoxLayout()
        self.search_edit = QLineEdit()
        self.search_edit.setPlaceholderText("Buscar por usuario, entidad o resumen...")
        self.search_edit.textChanged.connect(self.refresh)

        self.entity_combo = QComboBox()
        self.entity_combo.addItem("Todas las entidades", None)
        for et in [
            "import_operation",
            "supplier",
            "product",
            "commercial_scenario",
            "quotation_group",
            "excel_import",
            "excel_export",
            "user",
            "backup",
            "app_settings",
        ]:
            self.entity_combo.addItem(et, et)
        self.entity_combo.currentIndexChanged.connect(self.refresh)

        self.action_combo = QComboBox()
        self.action_combo.addItem("Todas las acciones", None)
        for act in AuditAction:
            self.action_combo.addItem(act.value, act.value)
        self.action_combo.currentIndexChanged.connect(self.refresh)

        fbar.addWidget(self.search_edit, 2)
        fbar.addWidget(self.entity_combo, 1)
        fbar.addWidget(self.action_combo, 1)
        root.addLayout(fbar)

        splitter = QSplitter()
        self.table = QTableWidget()
        configure_table(
            self.table,
            ["Fecha / Hora (UTC)", "Usuario", "Acción", "Entidad", "Resumen", "Versión"],
            stretch_col=4,
        )
        self.table.currentCellChanged.connect(self._on_row_changed)
        splitter.addWidget(self.table)

        detail_panel = QWidget()
        d_lay = QVBoxLayout(detail_panel)
        d_lay.setContentsMargins(8, 0, 0, 0)
        d_lay.addWidget(QLabel("Valores anteriores (JSON):"))
        self.old_view = QPlainTextEdit()
        self.old_view.setReadOnly(True)
        d_lay.addWidget(self.old_view, 1)
        d_lay.addWidget(QLabel("Valores nuevos (JSON):"))
        self.new_view = QPlainTextEdit()
        self.new_view.setReadOnly(True)
        d_lay.addWidget(self.new_view, 1)
        splitter.addWidget(detail_panel)
        splitter.setSizes([720, 320])
        root.addWidget(splitter, 1)

    def refresh(self) -> None:
        self._logs = self._app.audit.list_logs(
            actor=self._get_actor(),
            entity_type=self.entity_combo.currentData(),
            action=self.action_combo.currentData(),
            search=self.search_edit.text(),
            limit=300,
        )
        self.table.setRowCount(len(self._logs))
        for idx, log in enumerate(self._logs):
            self.table.setItem(idx, 0, make_item(log.occurred_at.strftime("%Y-%m-%d %H:%M:%S")))
            self.table.setItem(idx, 1, make_item(log.username))
            self.table.setItem(idx, 2, make_item(log.action))
            self.table.setItem(idx, 3, make_item(log.entity_type))
            self.table.setItem(idx, 4, make_item(log.summary))
            self.table.setItem(idx, 5, make_item(log.related_version_id or "—"))

        self.old_view.clear()
        self.new_view.clear()

    def _on_row_changed(self, row: int, *_args) -> None:
        if row < 0 or row >= len(self._logs):
            self.old_view.clear()
            self.new_view.clear()
            return
        log = self._logs[row]
        self.old_view.setPlainText(log.old_values_json or "(sin valores anteriores)")
        self.new_view.setPlainText(log.new_values_json or "(sin valores nuevos)")
