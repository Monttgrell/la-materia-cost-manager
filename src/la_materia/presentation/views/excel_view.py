"""M10 Excel Import/Export View — Templates, validated preview, atomic import, exports."""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path

from PySide6.QtWidgets import (
    QComboBox,
    QFileDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QTableWidget,
    QVBoxLayout,
    QWidget,
)

from la_materia.application.container import AppContainer
from la_materia.application.security import Actor
from la_materia.application.services.excel_service import ExcelImportPreview
from la_materia.presentation.widgets import (
    configure_table,
    confirm_action,
    create_page_header,
    make_item,
    show_error,
    show_info,
)
from la_materia.shared.enums import OperationType
from la_materia.shared.exceptions import LaMateriaError


class ExcelView(QWidget):
    def __init__(self, app: AppContainer, get_actor: Callable[[], Actor]) -> None:
        super().__init__()
        self._app = app
        self._get_actor = get_actor
        self._preview: ExcelImportPreview | None = None

        root = QVBoxLayout(self)
        root.setContentsMargins(20, 18, 20, 18)
        root.setSpacing(14)

        header, actions = create_page_header(
            "Importar / Exportar Excel (.xlsx)",
            "Intercambio seguro sin macros ni fórmulas, con vista previa e importación atómica.",
        )
        tpl_btn = QPushButton("Descargar plantilla oficial .xlsx")
        tpl_btn.setObjectName("PrimaryButton")
        tpl_btn.clicked.connect(self._on_download_template)
        actions.addWidget(tpl_btn)
        root.addWidget(header)

        # Import section
        imp_card = QFrame()
        imp_card.setObjectName("Card")
        il = QVBoxLayout(imp_card)
        il.setContentsMargins(14, 14, 14, 14)
        il.setSpacing(10)

        i_title = QLabel("1. Importación masiva validada (todo o nada)")
        i_title.setObjectName("SectionTitle")
        il.addWidget(i_title)

        i_bar = QHBoxLayout()
        pick_btn = QPushButton("Seleccionar archivo .xlsx y validar...")
        pick_btn.clicked.connect(self._on_select_and_preview)
        self.commit_btn = QPushButton("Confirmar e importar a base de datos")
        self.commit_btn.setObjectName("PrimaryButton")
        self.commit_btn.setEnabled(False)
        self.commit_btn.clicked.connect(self._on_commit_import)
        i_bar.addWidget(pick_btn)
        i_bar.addWidget(self.commit_btn)
        i_bar.addStretch()
        il.addLayout(i_bar)

        self.preview_status_lbl = QLabel(
            "Seleccione un archivo .xlsx basado en la plantilla oficial para ver la vista previa."
        )
        self.preview_status_lbl.setObjectName("BannerInfo")
        self.preview_status_lbl.setWordWrap(True)
        il.addWidget(self.preview_status_lbl)

        self.errors_table = QTableWidget()
        configure_table(
            self.errors_table,
            ["Hoja", "Fila", "Columna", "Motivo del error"],
            stretch_col=3,
        )
        il.addWidget(self.errors_table, 1)
        root.addWidget(imp_card, 3)

        # Export section
        exp_card = QFrame()
        exp_card.setObjectName("Card")
        el = QVBoxLayout(exp_card)
        el.setContentsMargins(14, 14, 14, 14)
        el.setSpacing(10)

        e_title = QLabel("2. Exportación conciliada a Excel (.xlsx)")
        e_title.setObjectName("SectionTitle")
        el.addWidget(e_title)

        row1 = QHBoxLayout()
        btn_cat = QPushButton("Exportar catálogos (Proveedores + Productos)")
        btn_cat.clicked.connect(self._on_export_catalogs)
        btn_scen = QPushButton("Exportar escenarios comerciales")
        btn_scen.clicked.connect(self._on_export_scenarios)
        row1.addWidget(btn_cat)
        row1.addWidget(btn_scen)
        row1.addStretch()
        el.addLayout(row1)

        row2 = QHBoxLayout()
        row2.addWidget(QLabel("Importación:"))
        self.imp_combo = QComboBox()
        self.imp_combo.setMinimumWidth(260)
        btn_exp_imp = QPushButton("Exportar operación y costos")
        btn_exp_imp.clicked.connect(self._on_export_import)
        row2.addWidget(self.imp_combo)
        row2.addWidget(btn_exp_imp)
        row2.addStretch()
        el.addLayout(row2)

        row3 = QHBoxLayout()
        row3.addWidget(QLabel("Grupo de cotizaciones:"))
        self.grp_combo = QComboBox()
        self.grp_combo.setMinimumWidth(260)
        btn_exp_grp = QPushButton("Exportar comparación")
        btn_exp_grp.clicked.connect(self._on_export_group)
        row3.addWidget(self.grp_combo)
        row3.addWidget(btn_exp_grp)
        row3.addStretch()
        el.addLayout(row3)

        root.addWidget(exp_card, 2)

    def refresh(self) -> None:
        self.imp_combo.clear()
        for op in self._app.imports.list_operations(operation_type=OperationType.IMPORT):
            self.imp_combo.addItem(f"{op.code} — {op.supplier_name}", op.id)
        self.grp_combo.clear()
        for g in self._app.quotations.list_groups():
            self.grp_combo.addItem(f"{g.code} — {g.name}", g.id)

    def _on_download_template(self) -> None:
        path, _ = QFileDialog.getSaveFileName(
            self,
            "Guardar plantilla Excel oficial",
            "plantilla_la_materia.xlsx",
            "Excel (*.xlsx)",
        )
        if not path:
            return
        try:
            self._app.excel.create_template(Path(path))
            show_info(self, "Plantilla generada", f"Plantilla guardada en:\n{path}")
        except LaMateriaError as exc:
            show_error(self, "Error", str(exc))

    def _on_select_and_preview(self) -> None:
        path, _ = QFileDialog.getOpenFileName(
            self, "Seleccionar libro Excel (.xlsx)", "", "Excel sin macros (*.xlsx)"
        )
        if not path:
            return
        preview = self._app.excel.preview_import(Path(path))
        self._preview = preview

        self.errors_table.setRowCount(len(preview.errors))
        for idx, err in enumerate(preview.errors):
            self.errors_table.setItem(idx, 0, make_item(err.sheet))
            self.errors_table.setItem(idx, 1, make_item(str(err.row)))
            self.errors_table.setItem(idx, 2, make_item(err.column))
            self.errors_table.setItem(idx, 3, make_item(err.reason))

        if preview.is_valid:
            summary = ", ".join(f"{k}: {v}" for k, v in preview.counts.items() if v > 0)
            self.preview_status_lbl.setObjectName("BannerSuccess")
            self.preview_status_lbl.setText(
                f"Validación exitosa ({preview.source_path.name}). "
                f"Registros listos: {summary or '0'}."
            )
            self.commit_btn.setEnabled(sum(preview.counts.values()) > 0)
        else:
            self.preview_status_lbl.setObjectName("BannerDanger")
            self.preview_status_lbl.setText(
                f"Se detectaron {len(preview.errors)} error(es) en '{preview.source_path.name}'. "
                "Corrija el archivo y vuelva a validar; no se aplicarán cambios parciales."
            )
            self.commit_btn.setEnabled(False)

        self.preview_status_lbl.style().unpolish(self.preview_status_lbl)
        self.preview_status_lbl.style().polish(self.preview_status_lbl)

    def _on_commit_import(self) -> None:
        if self._preview is None or not self._preview.is_valid:
            return
        if not confirm_action(
            self,
            "Confirmar importación Excel",
            "¿Confirma importar todos los registros validados en una transacción única?",
        ):
            return
        try:
            report = self._app.excel.commit_import(self._get_actor(), self._preview)
            self._preview = None
            self.commit_btn.setEnabled(False)
            self.refresh()
            show_info(
                self,
                "Importación completada",
                f"Archivo: {report.source_filename}\n"
                f"• Proveedores creados: {report.suppliers_created}\n"
                f"• Productos creados: {report.products_created}\n"
                f"• Importaciones creadas: {report.imports_created}\n"
                f"• Líneas creadas: {report.lines_created}\n"
                f"• Gastos creados: {report.expenses_created}",
            )
        except LaMateriaError as exc:
            show_error(self, "Error en importación", str(exc))

    def _on_export_catalogs(self) -> None:
        path, _ = QFileDialog.getSaveFileName(
            self, "Exportar catálogos", "catalogos_la_materia.xlsx", "Excel (*.xlsx)"
        )
        if path:
            try:
                self._app.excel.export_catalogs(self._get_actor(), Path(path))
                show_info(self, "Exportado", f"Archivo generado:\n{path}")
            except LaMateriaError as exc:
                show_error(self, "Error", str(exc))

    def _on_export_scenarios(self) -> None:
        path, _ = QFileDialog.getSaveFileName(
            self, "Exportar escenarios", "escenarios_la_materia.xlsx", "Excel (*.xlsx)"
        )
        if path:
            try:
                self._app.excel.export_commercial_scenarios(self._get_actor(), Path(path))
                show_info(self, "Exportado", f"Archivo generado:\n{path}")
            except LaMateriaError as exc:
                show_error(self, "Error", str(exc))

    def _on_export_import(self) -> None:
        op_id = self.imp_combo.currentData()
        if not op_id:
            show_error(self, "Sin importación", "Seleccione una importación para exportar.")
            return
        path, _ = QFileDialog.getSaveFileName(
            self, "Exportar importación", "importacion_costos.xlsx", "Excel (*.xlsx)"
        )
        if path:
            try:
                self._app.excel.export_import_operation(self._get_actor(), op_id, Path(path))
                show_info(self, "Exportado", f"Archivo generado:\n{path}")
            except LaMateriaError as exc:
                show_error(self, "Error", str(exc))

    def _on_export_group(self) -> None:
        grp_id = self.grp_combo.currentData()
        if not grp_id:
            show_error(self, "Sin grupo", "Seleccione un grupo de cotizaciones.")
            return
        path, _ = QFileDialog.getSaveFileName(
            self, "Exportar comparación", "comparacion_cotizaciones.xlsx", "Excel (*.xlsx)"
        )
        if path:
            try:
                self._app.excel.export_quotation_comparison(self._get_actor(), grp_id, Path(path))
                show_info(self, "Exportado", f"Archivo generado:\n{path}")
            except LaMateriaError as exc:
                show_error(self, "Error", str(exc))
