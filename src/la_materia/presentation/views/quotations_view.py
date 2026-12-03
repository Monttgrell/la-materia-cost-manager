"""M08 Quotation Comparator View (RF-07)."""

from __future__ import annotations

from collections.abc import Callable
from datetime import date
from decimal import Decimal
from pathlib import Path

from PySide6.QtCore import QDate, Qt
from PySide6.QtWidgets import (
    QComboBox,
    QDateEdit,
    QDialog,
    QFileDialog,
    QFormLayout,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QPushButton,
    QTableWidget,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from la_materia.application.container import AppContainer
from la_materia.application.security import Actor
from la_materia.application.services.import_service import ExpenseDraftInput, LineDraftInput
from la_materia.application.services.quotation_service import QuotationGroupDTO
from la_materia.presentation.views.imports_view import ExpenseEditorDialog, LineEditorDialog
from la_materia.presentation.widgets import (
    configure_table,
    create_page_header,
    make_item,
    show_error,
    show_info,
)
from la_materia.shared.exceptions import LaMateriaError
from la_materia.shared.formatting import format_clp, format_number, format_percent, to_decimal


class QuotationGroupDialog(QDialog):
    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self.setWindowTitle("Nuevo grupo comparativo de cotizaciones")
        self.setMinimumWidth(420)
        lay = QVBoxLayout(self)
        form = QFormLayout()
        self.code_edit = QLineEdit()
        self.code_edit.setPlaceholderText("ej. COT-2026-01")
        self.name_edit = QLineEdit()
        self.name_edit.setPlaceholderText("ej. Compra botellas térmicas Q4")
        self.desc_edit = QLineEdit()
        form.addRow("Código *:", self.code_edit)
        form.addRow("Nombre *:", self.name_edit)
        form.addRow("Descripción:", self.desc_edit)
        lay.addLayout(form)
        btns = QHBoxLayout()
        btns.addStretch()
        c_btn = QPushButton("Cancelar")
        c_btn.clicked.connect(self.reject)
        ok_btn = QPushButton("Crear grupo")
        ok_btn.setObjectName("PrimaryButton")
        ok_btn.clicked.connect(self.accept)
        btns.addWidget(c_btn)
        btns.addWidget(ok_btn)
        lay.addLayout(btns)


class QuotationAlternativeDialog(QDialog):
    """Dialog to create a quotation alternative with its lines and estimated expenses."""

    def __init__(self, app: AppContainer, parent=None) -> None:
        super().__init__(parent)
        self._app = app
        self._lines: list[dict] = []
        self._expenses: list[dict] = []
        self.setWindowTitle("Nueva alternativa de cotización (costo estimado)")
        self.setMinimumSize(680, 540)

        lay = QVBoxLayout(self)
        form = QFormLayout()
        self.code_edit = QLineEdit()
        self.code_edit.setPlaceholderText("ej. ALT-CHINA-01")
        self.supplier_combo = QComboBox()
        for s in app.suppliers.list_suppliers(active_only=True):
            self.supplier_combo.addItem(f"{s.code} — {s.name}", s.id)
        self.ref_edit = QLineEdit()
        self.ref_edit.setPlaceholderText("Referencia o nombre comercial")
        self.currency_combo = QComboBox()
        self.currency_combo.setEditable(True)
        self.currency_combo.addItems(["USD", "EUR", "CLP", "CNY"])
        self.currency_combo.currentTextChanged.connect(
            lambda t: self.rate_edit.setText("1") if t.strip().upper() == "CLP" else None
        )
        self.rate_edit = QLineEdit("900")
        self.valid_edit = QDateEdit()
        self.valid_edit.setCalendarPopup(True)
        today = date.today()
        self.valid_edit.setDate(QDate(today.year, today.month, today.day).addDays(30))

        form.addRow("Código alternativa *:", self.code_edit)
        form.addRow("Proveedor *:", self.supplier_combo)
        form.addRow("Referencia:", self.ref_edit)
        form.addRow("Moneda *:", self.currency_combo)
        form.addRow("Tipo de cambio (CLP) *:", self.rate_edit)
        form.addRow("Válida hasta:", self.valid_edit)
        lay.addLayout(form)

        # Lines & expenses mini tabs
        tabs = QTabWidget()
        t_lines = QWidget()
        tl = QVBoxLayout(t_lines)
        add_l = QPushButton("+ Agregar línea de producto")
        add_l.clicked.connect(self._on_add_line)
        tl.addWidget(add_l)
        self.lines_tbl = QTableWidget()
        configure_table(
            self.lines_tbl, ["SKU", "Producto", "Cant.", "Precio", "Moneda"], stretch_col=1
        )
        tl.addWidget(self.lines_tbl)
        tabs.addTab(t_lines, "Productos")

        t_exp = QWidget()
        te = QVBoxLayout(t_exp)
        add_e = QPushButton("+ Agregar gasto estimado")
        add_e.clicked.connect(self._on_add_expense)
        te.addWidget(add_e)
        self.exp_tbl = QTableWidget()
        configure_table(self.exp_tbl, ["Descripción", "Monto", "Moneda", "Método"], stretch_col=0)
        te.addWidget(self.exp_tbl)
        tabs.addTab(t_exp, "Gastos estimados")
        lay.addWidget(tabs, 1)

        btns = QHBoxLayout()
        btns.addStretch()
        c_btn = QPushButton("Cancelar")
        c_btn.clicked.connect(self.reject)
        ok_btn = QPushButton("Guardar alternativa")
        ok_btn.setObjectName("PrimaryButton")
        ok_btn.clicked.connect(self.accept)
        btns.addWidget(c_btn)
        btns.addWidget(ok_btn)
        lay.addLayout(btns)

    def _on_add_line(self) -> None:
        prods = self._app.products.list_products(active_only=True)
        if not prods:
            show_error(self, "Sin productos", "Cree productos en el catálogo primero.")
            return
        try:
            rate = to_decimal(self.rate_edit.text(), "tipo de cambio")
        except LaMateriaError:
            rate = Decimal("1")
        dlg = LineEditorDialog(prods, self.currency_combo.currentText(), rate, parent=self)
        if dlg.exec() != QDialog.DialogCode.Accepted:
            return
        try:
            rec = dlg.build_record()
            self._lines.append(rec)
            self.lines_tbl.setRowCount(len(self._lines))
            r = len(self._lines) - 1
            self.lines_tbl.setItem(r, 0, make_item(rec["sku"]))
            self.lines_tbl.setItem(r, 1, make_item(rec["product_name"]))
            self.lines_tbl.setItem(r, 2, make_item(str(rec["quantity"])))
            self.lines_tbl.setItem(r, 3, make_item(str(rec["unit_price_origin"])))
            self.lines_tbl.setItem(r, 4, make_item(rec["currency"]))
        except LaMateriaError as exc:
            show_error(self, "Línea inválida", str(exc))

    def _on_add_expense(self) -> None:
        dlg = ExpenseEditorDialog(self._lines, parent=self)
        if dlg.exec() != QDialog.DialogCode.Accepted:
            return
        try:
            rec = dlg.build_record()
            self._expenses.append(rec)
            self.exp_tbl.setRowCount(len(self._expenses))
            r = len(self._expenses) - 1
            self.exp_tbl.setItem(r, 0, make_item(rec["description"]))
            self.exp_tbl.setItem(r, 1, make_item(str(rec["amount_origin"])))
            self.exp_tbl.setItem(r, 2, make_item(rec["currency"]))
            self.exp_tbl.setItem(r, 3, make_item(rec["proration_method"].value))
        except LaMateriaError as exc:
            show_error(self, "Gasto inválido", str(exc))

    def build_inputs(self) -> tuple[list[LineDraftInput], list[ExpenseDraftInput]]:
        lines_in = [
            LineDraftInput(
                product_id=ln["product_id"],
                lot_code=ln["lot_code"],
                quantity=ln["quantity"],
                unit_price_origin=ln["unit_price_origin"],
                currency=ln["currency"],
                exchange_rate=ln["exchange_rate"],
                exchange_rate_date=ln["exchange_rate_date"],
                unit_weight=ln["unit_weight"],
                weight_unit=ln["weight_unit"],
                unit_volume=ln["unit_volume"],
                volume_unit=ln["volume_unit"],
                line_id=ln["id"],
            )
            for ln in self._lines
        ]
        exps_in = [
            ExpenseDraftInput(
                category=ex["category"],
                description=ex["description"],
                amount_origin=ex["amount_origin"],
                currency=ex["currency"],
                exchange_rate=ex["exchange_rate"],
                expense_date=ex["expense_date"],
                document_ref=ex["document_ref"],
                include_in_cost=ex["include_in_cost"],
                proration_method=ex["proration_method"],
                applies_to_all=ex["applies_to_all"],
                eligible_line_ids=ex["eligible_line_ids"],
                expense_id=ex["id"],
            )
            for ex in self._expenses
        ]
        return lines_in, exps_in


class QuotationsView(QWidget):
    def __init__(self, app: AppContainer, get_actor: Callable[[], Actor]) -> None:
        super().__init__()
        self._app = app
        self._get_actor = get_actor
        self._groups: list[QuotationGroupDTO] = []

        root = QVBoxLayout(self)
        root.setContentsMargins(20, 18, 20, 18)
        root.setSpacing(12)

        header, actions = create_page_header(
            "Comparador de Cotizaciones",
            "Compare alternativas en CLP (costos estimados; no pasan a costo efectivo solas).",
        )
        new_grp_btn = QPushButton("+ Nuevo grupo comparativo")
        new_grp_btn.setObjectName("PrimaryButton")
        new_grp_btn.clicked.connect(self._on_new_group)
        actions.addWidget(new_grp_btn)
        root.addWidget(header)

        split = QHBoxLayout()
        split.setSpacing(12)

        # Left groups list
        left_card = QFrame()
        left_card.setObjectName("Card")
        ll = QVBoxLayout(left_card)
        ll.setContentsMargins(10, 10, 10, 10)
        ll.addWidget(QLabel("Grupos comparativos"))
        self.groups_list = QListWidget()
        self.groups_list.currentRowChanged.connect(self._on_group_selected)
        ll.addWidget(self.groups_list, 1)
        split.addWidget(left_card, 1)

        # Right comparison workspace
        right_card = QFrame()
        right_card.setObjectName("Card")
        rl = QVBoxLayout(right_card)
        rl.setContentsMargins(12, 12, 12, 12)
        rl.setSpacing(10)

        r_bar = QHBoxLayout()
        self.grp_title_lbl = QLabel("Seleccione o cree un grupo comparativo")
        self.grp_title_lbl.setObjectName("SectionTitle")
        self.add_alt_btn = QPushButton("+ Agregar alternativa")
        self.add_alt_btn.setObjectName("PrimaryButton")
        self.add_alt_btn.clicked.connect(self._on_add_alternative)
        self.export_btn = QPushButton("Exportar comparación Excel")
        self.export_btn.clicked.connect(self._on_export)
        r_bar.addWidget(self.grp_title_lbl, 1)
        r_bar.addWidget(self.add_alt_btn)
        r_bar.addWidget(self.export_btn)
        rl.addLayout(r_bar)

        self.warnings_lbl = QLabel("")
        self.warnings_lbl.setObjectName("BannerWarning")
        self.warnings_lbl.setWordWrap(True)
        self.warnings_lbl.setVisible(False)
        rl.addWidget(self.warnings_lbl)

        tabs = QTabWidget()
        self.alt_table = QTableWidget()
        configure_table(
            self.alt_table,
            [
                "Rank",
                "Alternativa",
                "Proveedor",
                "Moneda",
                "Validez",
                "Mercancía CLP",
                "Gastos CLP",
                "Costo Total Estimado",
                "Dif. vs Mejor CLP",
                "Dif. %",
            ],
            stretch_col=1,
        )
        tabs.addTab(self.alt_table, "Resumen de Alternativas")

        self.sku_table = QTableWidget()
        configure_table(
            self.sku_table,
            [
                "SKU",
                "Producto",
                "Alternativa",
                "Cantidad",
                "Unidad",
                "Costo Unit. CLP",
                "Costo Total CLP",
                "Dif. Unit. CLP",
                "Dif. %",
                "Observación",
            ],
            stretch_col=1,
        )
        tabs.addTab(self.sku_table, "Comparación por SKU")

        rl.addWidget(tabs, 1)
        split.addWidget(right_card, 3)
        root.addLayout(split, 1)

    def refresh(self) -> None:
        self._groups = self._app.quotations.list_groups()
        self.groups_list.blockSignals(True)
        self.groups_list.clear()
        for g in self._groups:
            item = QListWidgetItem(f"{g.code} — {g.name}\n({g.alternative_count} alternativa/s)")
            item.setData(Qt.ItemDataRole.UserRole, g.id)
            self.groups_list.addItem(item)
        self.groups_list.blockSignals(False)
        if self._groups:
            self.groups_list.setCurrentRow(0)
            self._on_group_selected(0)
        else:
            self._clear_comparison()

    def _current_group(self) -> QuotationGroupDTO | None:
        row = self.groups_list.currentRow()
        if row < 0 or row >= len(self._groups):
            return None
        return self._groups[row]

    def _clear_comparison(self) -> None:
        self.grp_title_lbl.setText("Seleccione o cree un grupo comparativo")
        self.warnings_lbl.setVisible(False)
        self.alt_table.setRowCount(0)
        self.sku_table.setRowCount(0)

    def _on_group_selected(self, row: int) -> None:
        if row < 0 or row >= len(self._groups):
            self._clear_comparison()
            return
        grp = self._groups[row]
        self.grp_title_lbl.setText(f"{grp.code} — {grp.name}")
        try:
            comp = self._app.quotations.compare_group(grp.id)
        except LaMateriaError:
            self.warnings_lbl.setText(
                "Este grupo aún no tiene alternativas con productos. "
                "Agregue al menos una alternativa."
            )
            self.warnings_lbl.setObjectName("BannerInfo")
            self.warnings_lbl.setVisible(True)
            self.alt_table.setRowCount(0)
            self.sku_table.setRowCount(0)
            return

        if comp.warnings:
            self.warnings_lbl.setObjectName("BannerWarning")
            self.warnings_lbl.setText("\n".join(f"• {w.message}" for w in comp.warnings))
            self.warnings_lbl.setVisible(True)
        else:
            self.warnings_lbl.setVisible(False)

        r_align = Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter
        self.alt_table.setRowCount(len(comp.alternatives))
        for idx, alt in enumerate(comp.alternatives):
            self.alt_table.setItem(idx, 0, make_item(f"#{alt.rank}", Qt.AlignmentFlag.AlignCenter))
            self.alt_table.setItem(idx, 1, make_item(alt.name))
            self.alt_table.setItem(idx, 2, make_item(alt.supplier_name))
            self.alt_table.setItem(idx, 3, make_item(alt.currency, Qt.AlignmentFlag.AlignCenter))
            self.alt_table.setItem(
                idx, 4, make_item(alt.valid_until.isoformat() if alt.valid_until else "—")
            )
            self.alt_table.setItem(
                idx, 5, make_item(format_clp(alt.total_merchandise_clp), r_align)
            )
            self.alt_table.setItem(
                idx, 6, make_item(format_clp(alt.total_included_expenses_clp), r_align)
            )
            self.alt_table.setItem(idx, 7, make_item(format_clp(alt.grand_total_cost_clp), r_align))
            self.alt_table.setItem(idx, 8, make_item(format_clp(alt.diff_vs_best_clp), r_align))
            self.alt_table.setItem(
                idx, 9, make_item(format_percent(alt.diff_vs_best_pct, 2), r_align)
            )

        flat_rows = []
        for srow in comp.sku_rows:
            for e in srow.entries:
                obs = []
                if srow.has_quantity_mismatch:
                    obs.append("Cantidades distintas")
                if srow.has_unit_mismatch:
                    obs.append("Unidades incompatibles")
                if srow.best_alternative_id == e.alternative_id:
                    obs.append("Mejor costo unit.")
                flat_rows.append((srow, e, " · ".join(obs)))

        self.sku_table.setRowCount(len(flat_rows))
        for idx, (srow, e, obs_text) in enumerate(flat_rows):
            self.sku_table.setItem(idx, 0, make_item(srow.sku))
            self.sku_table.setItem(idx, 1, make_item(srow.product_name))
            self.sku_table.setItem(idx, 2, make_item(e.alternative_name))
            self.sku_table.setItem(idx, 3, make_item(format_number(e.quantity, 2), r_align))
            self.sku_table.setItem(idx, 4, make_item(e.unit_of_measure))
            self.sku_table.setItem(idx, 5, make_item(format_clp(e.unit_cost_clp, 4), r_align))
            self.sku_table.setItem(idx, 6, make_item(format_clp(e.total_cost_clp), r_align))
            self.sku_table.setItem(
                idx, 7, make_item(format_clp(e.diff_unit_vs_best_clp, 4), r_align)
            )
            self.sku_table.setItem(
                idx, 8, make_item(format_percent(e.diff_unit_vs_best_pct, 2), r_align)
            )
            self.sku_table.setItem(idx, 9, make_item(obs_text))

    def _on_new_group(self) -> None:
        dlg = QuotationGroupDialog(parent=self)
        if dlg.exec() != QDialog.DialogCode.Accepted:
            return
        try:
            self._app.quotations.create_group(
                self._get_actor(),
                dlg.code_edit.text(),
                dlg.name_edit.text(),
                dlg.desc_edit.text(),
            )
            self.refresh()
        except LaMateriaError as exc:
            show_error(self, "Error al crear grupo", str(exc))

    def _on_add_alternative(self) -> None:
        grp = self._current_group()
        if grp is None:
            show_error(self, "Seleccione grupo", "Primero cree o seleccione un grupo comparativo.")
            return
        if not self._app.suppliers.list_suppliers(active_only=True):
            show_error(self, "Sin proveedores", "Cree al menos un proveedor activo primero.")
            return
        dlg = QuotationAlternativeDialog(self._app, parent=self)
        if dlg.exec() != QDialog.DialogCode.Accepted:
            return
        try:
            lines_in, exps_in = dlg.build_inputs()
            qd = dlg.valid_edit.date()
            self._app.quotations.create_alternative(
                actor=self._get_actor(),
                group_id=grp.id,
                code=dlg.code_edit.text(),
                supplier_id=dlg.supplier_combo.currentData(),
                operation_date=date.today(),
                currency=dlg.currency_combo.currentText(),
                default_exchange_rate=to_decimal(dlg.rate_edit.text(), "tipo de cambio"),
                valid_until=date(qd.year(), qd.month(), qd.day()),
                reference=dlg.ref_edit.text(),
                lines=lines_in,
                expenses=exps_in,
            )
            self.refresh()
        except LaMateriaError as exc:
            show_error(self, "Error al agregar alternativa", str(exc))

    def _on_export(self) -> None:
        grp = self._current_group()
        if grp is None:
            return
        path, _ = QFileDialog.getSaveFileName(
            self,
            "Exportar comparación de cotizaciones",
            f"{grp.code}_comparacion.xlsx",
            "Excel (*.xlsx)",
        )
        if not path:
            return
        try:
            self._app.excel.export_quotation_comparison(self._get_actor(), grp.id, Path(path))
            show_info(self, "Exportación completada", f"Comparación exportada en:\n{path}")
        except LaMateriaError as exc:
            show_error(self, "Error al exportar", str(exc))
