"""M07 Commercial Simulator View (RF-06, RN-10, RN-11)."""

from __future__ import annotations

from collections.abc import Callable
from decimal import Decimal
from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QComboBox,
    QFileDialog,
    QFormLayout,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QTableWidget,
    QVBoxLayout,
    QWidget,
)

from la_materia.application.container import AppContainer
from la_materia.application.security import Actor
from la_materia.application.services.commercial_service import CommercialScenarioDTO
from la_materia.domain.commercial import GROSS_PROFIT_DISCLAIMER
from la_materia.presentation.widgets import (
    KpiCard,
    configure_table,
    confirm_action,
    create_page_header,
    make_item,
    show_error,
    show_info,
)
from la_materia.shared.enums import OperationType
from la_materia.shared.exceptions import LaMateriaError
from la_materia.shared.formatting import format_clp, format_number, format_percent, to_decimal


class SimulatorView(QWidget):
    def __init__(self, app: AppContainer, get_actor: Callable[[], Actor]) -> None:
        super().__init__()
        self._app = app
        self._get_actor = get_actor
        self._scenarios: list[CommercialScenarioDTO] = []

        root = QVBoxLayout(self)
        root.setContentsMargins(20, 18, 20, 18)
        root.setSpacing(12)

        header, actions = create_page_header(
            "Simulador Comercial",
            "Evalúe precios netos, margen bruto y markup sobre cálculos sin alterar costos.",
        )
        export_btn = QPushButton("Exportar escenarios Excel")
        export_btn.clicked.connect(self._on_export)
        actions.addWidget(export_btn)
        root.addWidget(header)

        disclaimer = QLabel(GROSS_PROFIT_DISCLAIMER)
        disclaimer.setObjectName("BannerInfo")
        disclaimer.setWordWrap(True)
        root.addWidget(disclaimer)

        top_split = QHBoxLayout()
        top_split.setSpacing(12)

        # Left form card
        form_card = QFrame()
        form_card.setObjectName("Card")
        flay = QVBoxLayout(form_card)
        flay.setContentsMargins(14, 14, 14, 14)
        flay.setSpacing(10)

        form = QFormLayout()
        self.op_combo = QComboBox()
        self.op_combo.currentIndexChanged.connect(self._on_op_changed)
        self.ver_combo = QComboBox()
        self.ver_combo.currentIndexChanged.connect(self._on_ver_changed)
        self.sku_combo = QComboBox()
        self.sku_combo.currentIndexChanged.connect(self._on_sku_changed)

        self.cost_lbl = QLabel("$0,0000")
        self.cost_lbl.setObjectName("SectionTitle")

        self.name_edit = QLineEdit()
        self.name_edit.setPlaceholderText("ej. Lista Mayorista Q4")
        self.price_edit = QLineEdit()
        self.price_edit.setPlaceholderText("Precio neto CLP (sin IVA)")
        self.margin_edit = QLineEdit()
        self.margin_edit.setPlaceholderText("Margen objetivo % (ej. 25)")
        self.markup_edit = QLineEdit()
        self.markup_edit.setPlaceholderText("Markup objetivo % (ej. 35)")
        self.units_edit = QLineEdit("100")

        for edit in [self.price_edit, self.margin_edit, self.markup_edit, self.units_edit]:
            edit.textChanged.connect(self._update_preview)

        form.addRow("Importación:", self.op_combo)
        form.addRow("Versión de cálculo:", self.ver_combo)
        form.addRow("Producto / Lote:", self.sku_combo)
        form.addRow("Costo unitario base:", self.cost_lbl)
        form.addRow("Nombre escenario:", self.name_edit)
        form.addRow("Precio neto venta (CLP):", self.price_edit)
        form.addRow("Margen objetivo (%):", self.margin_edit)
        form.addRow("Markup objetivo (%):", self.markup_edit)
        form.addRow("Unidades estimadas:", self.units_edit)
        flay.addLayout(form)

        btn_row = QHBoxLayout()
        calc_btn = QPushButton("Recalcular vista previa")
        calc_btn.clicked.connect(self._update_preview)
        save_btn = QPushButton("Guardar escenario")
        save_btn.setObjectName("PrimaryButton")
        save_btn.clicked.connect(self._on_save)
        btn_row.addWidget(calc_btn)
        btn_row.addWidget(save_btn)
        flay.addLayout(btn_row)
        top_split.addWidget(form_card, 3)

        # Right live KPI results card
        res_card = QFrame()
        res_card.setObjectName("Card")
        rlay = QVBoxLayout(res_card)
        rlay.setContentsMargins(14, 14, 14, 14)
        rlay.setSpacing(10)
        r_title = QLabel("Resultado de la simulación (valores netos)")
        r_title.setObjectName("SectionTitle")
        rlay.addWidget(r_title)

        self.sim_error_lbl = QLabel("")
        self.sim_error_lbl.setObjectName("BannerDanger")
        self.sim_error_lbl.setVisible(False)
        self.sim_error_lbl.setWordWrap(True)
        rlay.addWidget(self.sim_error_lbl)

        grid = QGridLayout()
        grid.setSpacing(8)
        self.k_price = KpiCard("Precio Neto Activo", "—")
        self.k_profit_u = KpiCard("Utilidad Bruta Unit.", "—", accent=True)
        self.k_profit_t = KpiCard("Utilidad Bruta Total", "—", accent=True)
        self.k_margin = KpiCard("Margen Bruto", "—")
        self.k_markup = KpiCard("Markup", "—")
        self.k_suggested = KpiCard("Precios Sugeridos", "—")
        grid.addWidget(self.k_price, 0, 0)
        grid.addWidget(self.k_profit_u, 0, 1)
        grid.addWidget(self.k_profit_t, 1, 0)
        grid.addWidget(self.k_margin, 1, 1)
        grid.addWidget(self.k_markup, 2, 0)
        grid.addWidget(self.k_suggested, 2, 1)
        rlay.addLayout(grid)
        rlay.addStretch()
        top_split.addWidget(res_card, 3)

        root.addLayout(top_split)

        # Saved scenarios table
        saved_hdr = QHBoxLayout()
        s_lbl = QLabel("Escenarios comerciales guardados")
        s_lbl.setObjectName("SectionTitle")
        del_btn = QPushButton("Eliminar escenario seleccionado")
        del_btn.setObjectName("DangerButton")
        del_btn.clicked.connect(self._on_delete)
        saved_hdr.addWidget(s_lbl)
        saved_hdr.addStretch()
        saved_hdr.addWidget(del_btn)
        root.addLayout(saved_hdr)

        self.scenarios_table = QTableWidget()
        configure_table(
            self.scenarios_table,
            [
                "Escenario",
                "SKU",
                "Lote",
                "Costo Unit. CLP",
                "Precio Neto CLP",
                "Util. Unit.",
                "Margen",
                "Markup",
                "Unidades",
                "Util. Bruta Total",
            ],
            stretch_col=0,
        )
        root.addWidget(self.scenarios_table, 1)

    def refresh(self) -> None:
        ops = self._app.imports.list_operations(operation_type=OperationType.IMPORT)
        self.op_combo.blockSignals(True)
        self.op_combo.clear()
        for op in ops:
            if op.active_version_id:
                self.op_combo.addItem(f"{op.code} — {op.supplier_name}", op.id)
        self.op_combo.blockSignals(False)
        self._on_op_changed()
        self._load_scenarios()

    def _on_op_changed(self) -> None:
        op_id = self.op_combo.currentData()
        self.ver_combo.blockSignals(True)
        self.ver_combo.clear()
        if op_id:
            detail = self._app.imports.get_operation_detail(op_id)
            for v in detail.versions:
                tag = " (Congelada)" if v.is_frozen else ""
                self.ver_combo.addItem(f"v{v.version_number} · Rev {v.revision_number}{tag}", v.id)
        self.ver_combo.blockSignals(False)
        self._on_ver_changed()

    def _on_ver_changed(self) -> None:
        ver_id = self.ver_combo.currentData()
        self.sku_combo.blockSignals(True)
        self.sku_combo.clear()
        if ver_id:
            ver = self._app.imports.get_calculation_version(ver_id)
            for ss in ver.sku_summaries:
                c_str = format_clp(ss.weighted_unit_cost_clp, 4)
                self.sku_combo.addItem(
                    f"[Consolidado SKU] {ss.sku} — {ss.product_name} ({c_str})",
                    (ss.sku, None, ss.weighted_unit_cost_clp),
                )
            for lr in ver.line_results:
                u_str = format_clp(lr.unit_cost_clp, 4)
                self.sku_combo.addItem(
                    f"[Lote {lr.lot_code}] {lr.sku} — {lr.product_name} ({u_str})",
                    (lr.sku, lr.lot_code, lr.unit_cost_clp),
                )
        self.sku_combo.blockSignals(False)
        self._on_sku_changed()

    def _on_sku_changed(self) -> None:
        data = self.sku_combo.currentData()
        if data:
            self.cost_lbl.setText(format_clp(data[2], decimals=4))
        else:
            self.cost_lbl.setText("—")
        self._update_preview()

    def _parse_inputs(
        self,
    ) -> tuple[Decimal | None, Decimal | None, Decimal | None, Decimal]:
        p_raw = self.price_edit.text().strip()
        m_raw = self.margin_edit.text().strip()
        u_raw = self.markup_edit.text().strip()
        q_raw = self.units_edit.text().strip() or "1"

        price = to_decimal(p_raw, "precio neto") if p_raw else None
        margin = to_decimal(m_raw, "margen objetivo") / Decimal("100") if m_raw else None
        markup = to_decimal(u_raw, "markup objetivo") / Decimal("100") if u_raw else None
        units = to_decimal(q_raw, "unidades")
        return price, margin, markup, units

    def _update_preview(self) -> None:
        self.sim_error_lbl.setVisible(False)
        data = self.sku_combo.currentData()
        if not data:
            return
        unit_cost: Decimal = data[2]
        try:
            price, margin, markup, units = self._parse_inputs()
            res = self._app.commercial.preview(
                unit_cost_clp=unit_cost,
                net_sale_price_clp=price,
                target_margin=margin,
                target_markup=markup,
                estimated_units=units,
            )
        except LaMateriaError as exc:
            self.sim_error_lbl.setText(str(exc))
            self.sim_error_lbl.setVisible(True)
            return

        self.k_price.set_value(format_clp(res.effective_net_sale_price_clp, 2))
        self.k_profit_u.set_value(format_clp(res.gross_profit_unit_clp, 2))
        self.k_profit_t.set_value(format_clp(res.gross_profit_total_clp, 0))
        self.k_margin.set_value(format_percent(res.gross_margin, 2))
        self.k_markup.set_value(format_percent(res.markup, 2))
        sug_parts = []
        if res.suggested_price_for_margin_clp is not None:
            sug_parts.append(f"Margen: {format_clp(res.suggested_price_for_margin_clp, 2)}")
        if res.suggested_price_for_markup_clp is not None:
            sug_parts.append(f"Markup: {format_clp(res.suggested_price_for_markup_clp, 2)}")
        self.k_suggested.set_value(" / ".join(sug_parts) if sug_parts else "—")

    def _load_scenarios(self) -> None:
        self._scenarios = self._app.commercial.list_scenarios()
        self.scenarios_table.setRowCount(len(self._scenarios))
        r_align = Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter
        for idx, sc in enumerate(self._scenarios):
            self.scenarios_table.setItem(idx, 0, make_item(sc.name, user_data=sc.id))
            self.scenarios_table.setItem(idx, 1, make_item(sc.sku))
            self.scenarios_table.setItem(idx, 2, make_item(sc.lot_code or "Consolidado"))
            self.scenarios_table.setItem(
                idx, 3, make_item(format_clp(sc.unit_cost_clp, 4), r_align)
            )
            self.scenarios_table.setItem(
                idx, 4, make_item(format_clp(sc.effective_net_sale_price_clp, 2), r_align)
            )
            self.scenarios_table.setItem(
                idx, 5, make_item(format_clp(sc.gross_profit_unit_clp, 2), r_align)
            )
            self.scenarios_table.setItem(
                idx, 6, make_item(format_percent(sc.gross_margin, 2), r_align)
            )
            self.scenarios_table.setItem(idx, 7, make_item(format_percent(sc.markup, 2), r_align))
            self.scenarios_table.setItem(
                idx, 8, make_item(format_number(sc.estimated_units, 0), r_align)
            )
            self.scenarios_table.setItem(
                idx, 9, make_item(format_clp(sc.gross_profit_total_clp, 0), r_align)
            )

    def _on_save(self) -> None:
        ver_id = self.ver_combo.currentData()
        sku_data = self.sku_combo.currentData()
        if not ver_id or not sku_data:
            show_error(
                self,
                "Sin versión seleccionada",
                "Calcule al menos una importación antes de guardar escenarios comerciales.",
            )
            return
        try:
            price, margin, markup, units = self._parse_inputs()
            self._app.commercial.save_scenario(
                actor=self._get_actor(),
                name=self.name_edit.text(),
                calculation_version_id=ver_id,
                sku=sku_data[0],
                lot_code=sku_data[1],
                net_sale_price_clp=price,
                target_margin=margin,
                target_markup=markup,
                estimated_units=units,
            )
            self.name_edit.clear()
            self._load_scenarios()
            show_info(
                self, "Escenario guardado", "Escenario comercial guardado sin alterar costos."
            )
        except LaMateriaError as exc:
            show_error(self, "Error al guardar escenario", str(exc))

    def _on_delete(self) -> None:
        row = self.scenarios_table.currentRow()
        if row < 0 or row >= len(self._scenarios):
            return
        sc = self._scenarios[row]
        if not confirm_action(
            self, "Eliminar escenario", f"¿Confirma eliminar el escenario '{sc.name}'?"
        ):
            return
        try:
            self._app.commercial.delete_scenario(self._get_actor(), sc.id)
            self._load_scenarios()
        except LaMateriaError as exc:
            show_error(self, "Error", str(exc))

    def _on_export(self) -> None:
        path, _ = QFileDialog.getSaveFileName(
            self, "Exportar escenarios comerciales", "escenarios_comerciales.xlsx", "Excel (*.xlsx)"
        )
        if not path:
            return
        try:
            self._app.excel.export_commercial_scenarios(self._get_actor(), Path(path))
            show_info(self, "Exportación completada", f"Escenarios exportados en:\n{path}")
        except LaMateriaError as exc:
            show_error(self, "Error al exportar", str(exc))
