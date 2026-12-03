"""M04/M05/M06 Imports, Lines/Lots, Expenses, and Proration Results View."""

from __future__ import annotations

import logging
import uuid
from collections.abc import Callable
from datetime import date
from decimal import Decimal
from pathlib import Path

from PySide6.QtCore import QDate, Qt
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDateEdit,
    QDialog,
    QFileDialog,
    QFormLayout,
    QFrame,
    QHBoxLayout,
    QInputDialog,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QPlainTextEdit,
    QPushButton,
    QStackedWidget,
    QTableWidget,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from la_materia.application.container import AppContainer
from la_materia.application.security import Actor, Permission, has_permission
from la_materia.application.services.catalog_service import ProductDTO, SupplierDTO
from la_materia.application.services.import_service import (
    CalcVersionDetailDTO,
    ExpenseDraftInput,
    ImportDetailDTO,
    ImportSummaryDTO,
    LineDraftInput,
)
from la_materia.domain.rounding import round_clp
from la_materia.presentation.widgets import (
    configure_table,
    confirm_action,
    create_page_header,
    make_item,
    show_error,
    show_info,
)
from la_materia.shared.enums import (
    EXPENSE_CATEGORY_LABELS,
    IMPORT_STATUS_LABELS,
    PRORATION_METHOD_LABELS,
    CostNature,
    ExpenseCategory,
    ImportStatus,
    OperationType,
    ProrationMethod,
)
from la_materia.shared.exceptions import LaMateriaError, ValidationError
from la_materia.shared.formatting import format_clp, format_number, format_percent, to_decimal

logger = logging.getLogger(__name__)


class ImportHeaderDialog(QDialog):
    def __init__(
        self,
        suppliers: list[SupplierDTO],
        existing: ImportSummaryDTO | None = None,
        title: str = "Nueva importación",
        parent=None,
    ) -> None:
        super().__init__(parent)
        self.setWindowTitle(title)
        self.setMinimumWidth(460)
        layout = QVBoxLayout(self)

        form = QFormLayout()
        self.code_edit = QLineEdit(existing.code if existing else "")
        self.code_edit.setPlaceholderText("ej. IMP-2026-001")

        self.supplier_combo = QComboBox()
        for s in suppliers:
            self.supplier_combo.addItem(f"{s.code} — {s.name}", s.id)
        if existing:
            idx = self.supplier_combo.findData(existing.supplier_id)
            if idx >= 0:
                self.supplier_combo.setCurrentIndex(idx)

        self.ref_edit = QLineEdit(existing.reference if existing else "")
        self.ref_edit.setPlaceholderText("BL, AWB, factura o referencia")

        self.date_edit = QDateEdit()
        self.date_edit.setCalendarPopup(True)
        d = existing.operation_date if existing else date.today()
        self.date_edit.setDate(QDate(d.year, d.month, d.day))

        self.currency_combo = QComboBox()
        self.currency_combo.setEditable(True)
        self.currency_combo.addItems(["USD", "EUR", "CLP", "CNY", "GBP"])
        if existing:
            self.currency_combo.setCurrentText(existing.currency)
        self.currency_combo.currentTextChanged.connect(self._on_currency_changed)

        self.rate_edit = QLineEdit(str(existing.default_exchange_rate) if existing else "900")
        self.notes_edit = QPlainTextEdit(existing.notes if existing else "")
        self.notes_edit.setMaximumHeight(75)

        form.addRow("Código único *:", self.code_edit)
        form.addRow("Proveedor *:", self.supplier_combo)
        form.addRow("Referencia:", self.ref_edit)
        form.addRow("Fecha operación *:", self.date_edit)
        form.addRow("Moneda principal *:", self.currency_combo)
        form.addRow("Tipo de cambio (CLP) *:", self.rate_edit)
        form.addRow("Observaciones:", self.notes_edit)
        layout.addLayout(form)

        btns = QHBoxLayout()
        btns.addStretch()
        cancel_btn = QPushButton("Cancelar")
        cancel_btn.clicked.connect(self.reject)
        save_btn = QPushButton("Guardar")
        save_btn.setObjectName("PrimaryButton")
        save_btn.clicked.connect(self.accept)
        btns.addWidget(cancel_btn)
        btns.addWidget(save_btn)
        layout.addLayout(btns)

    def _on_currency_changed(self, text: str) -> None:
        if text.strip().upper() == "CLP":
            self.rate_edit.setText("1")

    def operation_date_value(self) -> date:
        qd = self.date_edit.date()
        return date(qd.year(), qd.month(), qd.day())


class LineEditorDialog(QDialog):
    def __init__(
        self,
        products: list[ProductDTO],
        default_currency: str,
        default_rate: Decimal,
        existing: dict | None = None,
        parent=None,
    ) -> None:
        super().__init__(parent)
        self.setWindowTitle("Editar línea de producto" if existing else "Agregar línea de producto")
        self.setMinimumWidth(480)
        self._products = {p.id: p for p in products}

        layout = QVBoxLayout(self)
        form = QFormLayout()

        self.product_combo = QComboBox()
        for p in products:
            self.product_combo.addItem(f"{p.sku} — {p.name} ({p.unit_of_measure})", p.id)
        if existing:
            idx = self.product_combo.findData(existing["product_id"])
            if idx >= 0:
                self.product_combo.setCurrentIndex(idx)
        self.product_combo.currentIndexChanged.connect(self._on_product_changed)

        self.lot_edit = QLineEdit(existing["lot_code"] if existing else "LOTE-001")
        self.qty_edit = QLineEdit(str(existing["quantity"]) if existing else "1")
        self.price_edit = QLineEdit(str(existing["unit_price_origin"]) if existing else "0")

        self.currency_combo = QComboBox()
        self.currency_combo.setEditable(True)
        self.currency_combo.addItems(["USD", "EUR", "CLP", "CNY", "GBP"])
        self.currency_combo.setCurrentText(existing["currency"] if existing else default_currency)

        self.rate_edit = QLineEdit(
            str(existing["exchange_rate"]) if existing else str(default_rate)
        )
        self.rate_date_edit = QDateEdit()
        self.rate_date_edit.setCalendarPopup(True)
        rd = (existing.get("exchange_rate_date") if existing else None) or date.today()
        self.rate_date_edit.setDate(QDate(rd.year, rd.month, rd.day))

        w_row = QHBoxLayout()
        self.weight_edit = QLineEdit(
            str(existing["unit_weight"])
            if (existing and existing.get("unit_weight") is not None)
            else ""
        )
        self.weight_edit.setPlaceholderText("Opcional")
        self.weight_unit_combo = QComboBox()
        self.weight_unit_combo.addItems(["kg", "g", "lb", "ton"])
        if existing and existing.get("weight_unit"):
            self.weight_unit_combo.setCurrentText(existing["weight_unit"])
        w_row.addWidget(self.weight_edit, 2)
        w_row.addWidget(self.weight_unit_combo, 1)

        v_row = QHBoxLayout()
        self.vol_edit = QLineEdit(
            str(existing["unit_volume"])
            if (existing and existing.get("unit_volume") is not None)
            else ""
        )
        self.vol_edit.setPlaceholderText("Opcional")
        self.vol_unit_combo = QComboBox()
        self.vol_unit_combo.addItems(["m3", "l", "cm3", "ft3"])
        if existing and existing.get("volume_unit"):
            self.vol_unit_combo.setCurrentText(existing["volume_unit"])
        v_row.addWidget(self.vol_edit, 2)
        v_row.addWidget(self.vol_unit_combo, 1)

        form.addRow("Producto (SKU) *:", self.product_combo)
        form.addRow("Identificador de lote *:", self.lot_edit)
        form.addRow("Cantidad *:", self.qty_edit)
        form.addRow("Precio unitario origen *:", self.price_edit)
        form.addRow("Moneda *:", self.currency_combo)
        form.addRow("Tipo de cambio (CLP) *:", self.rate_edit)
        form.addRow("Fecha ref. cambio:", self.rate_date_edit)
        form.addRow("Peso unitario:", w_row)
        form.addRow("Volumen unitario:", v_row)
        layout.addLayout(form)

        self.error_lbl = QLabel("")
        self.error_lbl.setObjectName("BannerDanger")
        self.error_lbl.setWordWrap(True)
        self.error_lbl.setVisible(False)
        layout.addWidget(self.error_lbl)

        if not existing:
            self._on_product_changed()

        self._sync_rate_lock(self.currency_combo.currentText())
        self.currency_combo.currentTextChanged.connect(self._sync_rate_lock)

        btns = QHBoxLayout()
        btns.addStretch()
        cancel_btn = QPushButton("Cancelar")
        cancel_btn.clicked.connect(self.reject)
        ok_btn = QPushButton("Aceptar")
        ok_btn.setObjectName("PrimaryButton")
        ok_btn.clicked.connect(self._on_accept)
        btns.addWidget(cancel_btn)
        btns.addWidget(ok_btn)
        layout.addLayout(btns)

    def _sync_rate_lock(self, text: str) -> None:
        is_clp = text.strip().upper() == "CLP"
        if is_clp:
            self.rate_edit.setText("1")
        self.rate_edit.setReadOnly(is_clp)

    def _on_accept(self) -> None:
        self.error_lbl.setVisible(False)
        try:
            self.build_record()
        except LaMateriaError as exc:
            self.error_lbl.setText(str(exc))
            self.error_lbl.setVisible(True)
            return
        self.accept()

    def _on_product_changed(self) -> None:
        pid = self.product_combo.currentData()
        prod = self._products.get(pid)
        if prod is None:
            return
        if prod.unit_weight is not None:
            self.weight_edit.setText(str(prod.unit_weight))
            self.weight_unit_combo.setCurrentText(prod.weight_unit)
        else:
            self.weight_edit.clear()
        if prod.unit_volume is not None:
            self.vol_edit.setText(str(prod.unit_volume))
            self.vol_unit_combo.setCurrentText(prod.volume_unit)
        else:
            self.vol_edit.clear()

    def build_record(self, existing_id: str | None = None) -> dict:
        pid = self.product_combo.currentData()
        prod = self._products[pid]
        qty = to_decimal(self.qty_edit.text(), "cantidad")
        if qty <= 0:
            raise ValidationError("La cantidad debe ser mayor que cero.")
        price = to_decimal(self.price_edit.text(), "precio unitario")
        if price < 0:
            raise ValidationError("El precio unitario no puede ser negativo.")
        curr = self.currency_combo.currentText().strip().upper()
        if len(curr) < 3:
            raise ValidationError("Ingrese un código de moneda válido (ej. USD, CLP, EUR).")
        rate = to_decimal(self.rate_edit.text(), "tipo de cambio")
        if rate <= 0:
            raise ValidationError("El tipo de cambio debe ser mayor que cero.")
        if curr == "CLP" and rate != Decimal("1"):
            raise ValidationError("Para moneda CLP el tipo de cambio debe ser exactamente 1.")
        w_raw = self.weight_edit.text().strip()
        v_raw = self.vol_edit.text().strip()
        weight = to_decimal(w_raw, "peso unitario") if w_raw else None
        if weight is not None and weight < 0:
            raise ValidationError("El peso unitario no puede ser negativo.")
        vol = to_decimal(v_raw, "volumen unitario") if v_raw else None
        if vol is not None and vol < 0:
            raise ValidationError("El volumen unitario no puede ser negativo.")
        qd = self.rate_date_edit.date()
        return {
            "id": existing_id or str(uuid.uuid4()),
            "product_id": pid,
            "sku": prod.sku,
            "product_name": prod.name,
            "unit_of_measure": prod.unit_of_measure,
            "lot_code": self.lot_edit.text().strip() or "LOTE-001",
            "quantity": qty,
            "unit_price_origin": price,
            "currency": curr,
            "exchange_rate": rate,
            "exchange_rate_date": date(qd.year(), qd.month(), qd.day()),
            "unit_weight": weight,
            "weight_unit": self.weight_unit_combo.currentText(),
            "unit_volume": vol,
            "volume_unit": self.vol_unit_combo.currentText(),
        }


class ExpenseEditorDialog(QDialog):
    def __init__(
        self,
        available_lines: list[dict],
        existing: dict | None = None,
        parent=None,
        import_currency: str = "USD",
        import_exchange_rate: Decimal = Decimal("1"),
    ) -> None:
        super().__init__(parent)
        self._import_currency = (import_currency or "USD").strip().upper()
        self._import_exchange_rate = import_exchange_rate
        self.setWindowTitle("Editar gasto" if existing else "Agregar gasto")
        self.setMinimumWidth(520)

        layout = QVBoxLayout(self)
        form = QFormLayout()

        self.cat_combo = QComboBox()
        for cat in ExpenseCategory:
            self.cat_combo.addItem(EXPENSE_CATEGORY_LABELS[cat], cat)
        if existing:
            idx = self.cat_combo.findData(existing["category"])
            if idx >= 0:
                self.cat_combo.setCurrentIndex(idx)

        self.desc_edit = QLineEdit(existing["description"] if existing else "")
        self.desc_edit.setPlaceholderText("ej. Flete marítimo (si queda vacío usa la categoría)")
        self.amount_edit = QLineEdit(str(existing["amount_origin"]) if existing else "0")

        self.currency_combo = QComboBox()
        self.currency_combo.setEditable(True)
        self.currency_combo.addItems(["CLP", "USD", "EUR", "CNY"])
        self.currency_combo.setCurrentText(existing["currency"] if existing else "CLP")

        self.rate_edit = QLineEdit(str(existing["exchange_rate"]) if existing else "1")
        self._sync_rate_for_currency(self.currency_combo.currentText(), initial=True)
        self.currency_combo.currentTextChanged.connect(
            lambda t: self._sync_rate_for_currency(t, initial=False)
        )

        self.date_edit = QDateEdit()
        self.date_edit.setCalendarPopup(True)
        ed = (existing.get("expense_date") if existing else None) or date.today()
        self.date_edit.setDate(QDate(ed.year, ed.month, ed.day))

        self.doc_ref_edit = QLineEdit(existing["document_ref"] if existing else "")
        self.include_chk = QCheckBox(
            "Incluir en el costo de adquisición (desmarque para impuestos recuperables)"
        )
        self.include_chk.setChecked(existing["include_in_cost"] if existing else True)

        self.method_combo = QComboBox()
        for m in ProrationMethod:
            self.method_combo.addItem(PRORATION_METHOD_LABELS[m], m)
        if existing:
            idx = self.method_combo.findData(existing["proration_method"])
            if idx >= 0:
                self.method_combo.setCurrentIndex(idx)

        self.all_lines_chk = QCheckBox("Aplicar a todas las líneas de la importación")
        has_lines = len(available_lines) > 0
        self.all_lines_chk.setChecked(
            (existing["applies_to_all"] if existing else True) or not has_lines
        )
        if not has_lines:
            self.all_lines_chk.setEnabled(False)
            self.all_lines_chk.setToolTip(
                "Agregue líneas de producto primero para restringir el gasto a líneas específicas."
            )

        self.lines_list = QListWidget()
        self.lines_list.setMaximumHeight(130)
        selected_ids = set(existing["eligible_line_ids"]) if existing else set()
        for ln in available_lines:
            item = QListWidgetItem(f"{ln['sku']} — {ln['product_name']} (Lote {ln['lot_code']})")
            item.setData(Qt.ItemDataRole.UserRole, ln["id"])
            item.setFlags(item.flags() | Qt.ItemFlag.ItemIsUserCheckable)
            checked = (
                ln["id"] in selected_ids if existing and not existing["applies_to_all"] else True
            )
            item.setCheckState(Qt.CheckState.Checked if checked else Qt.CheckState.Unchecked)
            self.lines_list.addItem(item)

        self.all_lines_chk.toggled.connect(lambda checked: self.lines_list.setEnabled(not checked))
        self.lines_list.setEnabled(not self.all_lines_chk.isChecked())

        form.addRow("Categoría *:", self.cat_combo)
        form.addRow("Descripción:", self.desc_edit)
        form.addRow("Monto origen *:", self.amount_edit)
        form.addRow("Moneda *:", self.currency_combo)
        form.addRow("Tipo de cambio (CLP) *:", self.rate_edit)
        form.addRow("Fecha gasto:", self.date_edit)
        form.addRow("Ref. documental:", self.doc_ref_edit)
        form.addRow("Clasificación:", self.include_chk)
        form.addRow("Base de prorrateo *:", self.method_combo)
        form.addRow("Alcance:", self.all_lines_chk)
        form.addRow("Líneas elegibles:", self.lines_list)
        layout.addLayout(form)

        self.error_lbl = QLabel("")
        self.error_lbl.setObjectName("BannerDanger")
        self.error_lbl.setWordWrap(True)
        self.error_lbl.setVisible(False)
        layout.addWidget(self.error_lbl)

        btns = QHBoxLayout()
        btns.addStretch()
        cancel_btn = QPushButton("Cancelar")
        cancel_btn.clicked.connect(self.reject)
        ok_btn = QPushButton("Aceptar")
        ok_btn.setObjectName("PrimaryButton")
        ok_btn.clicked.connect(self._on_accept)
        btns.addWidget(cancel_btn)
        btns.addWidget(ok_btn)
        layout.addLayout(btns)

    def _sync_rate_for_currency(self, text: str, initial: bool = False) -> None:
        curr = text.strip().upper()
        if curr == "CLP":
            self.rate_edit.setText("1")
            self.rate_edit.setReadOnly(True)
        else:
            self.rate_edit.setReadOnly(False)
            if not initial and curr == self._import_currency and self._import_exchange_rate > 0:
                self.rate_edit.setText(str(self._import_exchange_rate))

    def _on_accept(self) -> None:
        self.error_lbl.setVisible(False)
        try:
            self.build_record()
        except LaMateriaError as exc:
            self.error_lbl.setText(str(exc))
            self.error_lbl.setVisible(True)
            return
        self.accept()

    def build_record(self, existing_id: str | None = None) -> dict:
        cat = ExpenseCategory(self.cat_combo.currentData())
        method = ProrationMethod(self.method_combo.currentData())
        desc = self.desc_edit.text().strip() or EXPENSE_CATEGORY_LABELS[cat]
        amount = to_decimal(self.amount_edit.text(), "monto gasto")
        if amount < 0:
            raise ValidationError("El monto del gasto no puede ser negativo.")
        curr = self.currency_combo.currentText().strip().upper()
        if len(curr) < 3:
            raise ValidationError("Ingrese un código de moneda válido (ej. CLP, USD, EUR).")
        rate = to_decimal(self.rate_edit.text(), "tipo de cambio")
        if rate <= 0:
            raise ValidationError("El tipo de cambio debe ser mayor que cero.")
        if curr == "CLP" and rate != Decimal("1"):
            raise ValidationError("Para moneda CLP el tipo de cambio debe ser exactamente 1.")

        applies_all = self.all_lines_chk.isChecked()
        eligible: list[str] = []
        if not applies_all:
            for i in range(self.lines_list.count()):
                it = self.lines_list.item(i)
                if it.checkState() == Qt.CheckState.Checked:
                    eligible.append(it.data(Qt.ItemDataRole.UserRole))
            if not eligible:
                raise ValidationError(
                    "Seleccione al menos una línea elegible o marque 'Aplicar a todas las líneas'."
                )
        qd = self.date_edit.date()
        return {
            "id": existing_id or str(uuid.uuid4()),
            "category": cat,
            "description": desc,
            "amount_origin": amount,
            "currency": curr,
            "exchange_rate": rate,
            "expense_date": date(qd.year(), qd.month(), qd.day()),
            "document_ref": self.doc_ref_edit.text().strip(),
            "include_in_cost": self.include_chk.isChecked(),
            "proration_method": method,
            "applies_to_all": applies_all,
            "eligible_line_ids": tuple(eligible),
        }


class ImportsView(QWidget):
    """Combined list + detailed multi-tab Import Operation & Proration Editor."""

    def __init__(self, app: AppContainer, get_actor: Callable[[], Actor]) -> None:
        super().__init__()
        self._app = app
        self._get_actor = get_actor
        self._ops: list[ImportSummaryDTO] = []
        self._current_detail: ImportDetailDTO | None = None
        self._draft_lines: list[dict] = []
        self._draft_expenses: list[dict] = []
        self._unsaved_changes = False

        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        self._stack = QStackedWidget()
        outer.addWidget(self._stack)

        self._list_page = self._build_list_page()
        self._editor_page = self._build_editor_page()
        self._stack.addWidget(self._list_page)
        self._stack.addWidget(self._editor_page)

    def _build_list_page(self) -> QWidget:
        page = QWidget()
        lay = QVBoxLayout(page)
        lay.setContentsMargins(20, 18, 20, 18)
        lay.setSpacing(12)

        header, actions = create_page_header(
            "Importaciones y Prorrateo",
            "Administre operaciones, lotes, gastos, cálculos reproducibles y cierres.",
        )
        new_btn = QPushButton("+ Nueva importación")
        new_btn.setObjectName("PrimaryButton")
        new_btn.clicked.connect(self._on_new_import)
        actions.addWidget(new_btn)
        lay.addWidget(header)

        fbar = QHBoxLayout()
        self.search_edit = QLineEdit()
        self.search_edit.setPlaceholderText("Buscar por código, referencia o proveedor...")
        self.search_edit.textChanged.connect(self.refresh)
        self.sku_filter_edit = QLineEdit()
        self.sku_filter_edit.setPlaceholderText("Filtrar por SKU...")
        self.sku_filter_edit.setMaximumWidth(180)
        self.sku_filter_edit.textChanged.connect(self.refresh)

        self.status_combo = QComboBox()
        self.status_combo.addItem("Todos los estados", None)
        for st in ImportStatus:
            self.status_combo.addItem(IMPORT_STATUS_LABELS[st], st)
        self.status_combo.currentIndexChanged.connect(self.refresh)

        open_btn = QPushButton("Abrir editor")
        open_btn.setObjectName("PrimaryButton")
        open_btn.clicked.connect(self._on_open_selected)
        dup_btn = QPushButton("Duplicar")
        dup_btn.clicked.connect(self._on_duplicate_selected)

        fbar.addWidget(self.search_edit, 2)
        fbar.addWidget(self.sku_filter_edit, 1)
        fbar.addWidget(self.status_combo)
        fbar.addWidget(open_btn)
        fbar.addWidget(dup_btn)
        lay.addLayout(fbar)

        self.ops_table = QTableWidget()
        configure_table(
            self.ops_table,
            [
                "Código",
                "Proveedor",
                "Referencia",
                "Fecha",
                "Moneda",
                "Líneas",
                "Gastos",
                "Estado",
                "Rev.",
                "Costo Total CLP",
            ],
            stretch_col=1,
        )
        self.ops_table.cellDoubleClicked.connect(lambda _r, _c: self._on_open_selected())
        lay.addWidget(self.ops_table, 1)
        return page

    def _build_editor_page(self) -> QWidget:
        page = QWidget()
        lay = QVBoxLayout(page)
        lay.setContentsMargins(20, 14, 20, 14)
        lay.setSpacing(10)

        # Top bar
        top_bar = QHBoxLayout()
        back_btn = QPushButton("← Volver a importaciones")
        back_btn.clicked.connect(self._on_back_to_list)
        self.ed_title_lbl = QLabel("Importación")
        self.ed_title_lbl.setObjectName("PageTitle")
        self.ed_status_lbl = QLabel("")
        self.ed_status_lbl.setObjectName("BannerInfo")

        top_bar.addWidget(back_btn)
        top_bar.addWidget(self.ed_title_lbl, 1)
        top_bar.addWidget(self.ed_status_lbl)
        lay.addLayout(top_bar)

        # Action toolbar
        act_card = QFrame()
        act_card.setObjectName("Card")
        act_lay = QHBoxLayout(act_card)
        act_lay.setContentsMargins(10, 8, 10, 8)
        act_lay.setSpacing(8)

        self.ed_meta_lbl = QLabel("")
        self.ed_meta_lbl.setObjectName("PageSubtitle")
        act_lay.addWidget(self.ed_meta_lbl, 1)

        self.edit_hdr_btn = QPushButton("Editar encabezado")
        self.edit_hdr_btn.clicked.connect(self._on_edit_header)
        self.save_btn = QPushButton("Guardar entradas")
        self.save_btn.clicked.connect(self._on_save_entries)
        self.calc_btn = QPushButton("Calcular prorrateo")
        self.calc_btn.setObjectName("PrimaryButton")
        self.calc_btn.clicked.connect(self._on_calculate)
        self.close_btn = QPushButton("Cerrar (congelar)")
        self.close_btn.clicked.connect(self._on_close_operation)
        self.reopen_btn = QPushButton("Reabrir (Admin)")
        self.reopen_btn.setObjectName("WarningButton")
        self.reopen_btn.clicked.connect(self._on_reopen_operation)
        self.export_btn = QPushButton("Exportar Excel")
        self.export_btn.clicked.connect(self._on_export_current)

        for b in [
            self.edit_hdr_btn,
            self.save_btn,
            self.calc_btn,
            self.close_btn,
            self.reopen_btn,
            self.export_btn,
        ]:
            act_lay.addWidget(b)
        lay.addWidget(act_card)

        self.stale_banner = QLabel(
            "Atención: hay cambios sin guardar o el último cálculo está desactualizado. "
            "Guarde y ejecute 'Calcular prorrateo' antes de cerrar."
        )
        self.stale_banner.setObjectName("BannerWarning")
        self.stale_banner.setVisible(False)
        lay.addWidget(self.stale_banner)

        # Main editor tabs
        self.ed_tabs = QTabWidget()

        # Tab 1: Lines & Lots
        tab_lines = QWidget()
        tl_lay = QVBoxLayout(tab_lines)
        tl_lay.setContentsMargins(10, 10, 10, 10)
        tl_bar = QHBoxLayout()
        self.add_line_btn = QPushButton("+ Agregar línea")
        self.add_line_btn.setObjectName("PrimaryButton")
        self.add_line_btn.clicked.connect(self._on_add_line)
        self.edit_line_btn = QPushButton("Editar línea")
        self.edit_line_btn.clicked.connect(self._on_edit_line)
        self.del_line_btn = QPushButton("Quitar línea")
        self.del_line_btn.setObjectName("DangerButton")
        self.del_line_btn.clicked.connect(self._on_remove_line)
        self.lines_total_lbl = QLabel("Subtotal Mercancía: $0 CLP")
        self.lines_total_lbl.setObjectName("SectionTitle")
        tl_bar.addWidget(self.add_line_btn)
        tl_bar.addWidget(self.edit_line_btn)
        tl_bar.addWidget(self.del_line_btn)
        tl_bar.addStretch()
        tl_bar.addWidget(self.lines_total_lbl)
        tl_lay.addLayout(tl_bar)

        self.lines_table = QTableWidget()
        configure_table(
            self.lines_table,
            [
                "SKU",
                "Producto",
                "Lote",
                "Cantidad",
                "Unidad",
                "Precio Origen",
                "Moneda",
                "Tipo Cambio",
                "Peso Unit.",
                "Vol. Unit.",
                "Subtotal Origen",
                "Subtotal CLP",
            ],
            stretch_col=1,
        )
        self.lines_table.cellDoubleClicked.connect(lambda _r, _c: self._on_edit_line())
        tl_lay.addWidget(self.lines_table, 1)
        self.ed_tabs.addTab(tab_lines, "1. Líneas y Lotes")

        # Tab 2: Expenses
        tab_exp = QWidget()
        te_lay = QVBoxLayout(tab_exp)
        te_lay.setContentsMargins(10, 10, 10, 10)
        te_bar = QHBoxLayout()
        self.add_exp_btn = QPushButton("+ Agregar gasto")
        self.add_exp_btn.setObjectName("PrimaryButton")
        self.add_exp_btn.clicked.connect(self._on_add_expense)
        self.edit_exp_btn = QPushButton("Editar gasto")
        self.edit_exp_btn.clicked.connect(self._on_edit_expense)
        self.del_exp_btn = QPushButton("Quitar gasto")
        self.del_exp_btn.setObjectName("DangerButton")
        self.del_exp_btn.clicked.connect(self._on_remove_expense)
        self.exp_total_lbl = QLabel("Incluidos: $0 CLP · Excluidos: $0 CLP")
        self.exp_total_lbl.setObjectName("SectionTitle")
        te_bar.addWidget(self.add_exp_btn)
        te_bar.addWidget(self.edit_exp_btn)
        te_bar.addWidget(self.del_exp_btn)
        te_bar.addStretch()
        te_bar.addWidget(self.exp_total_lbl)
        te_lay.addLayout(te_bar)

        self.expenses_table = QTableWidget()
        configure_table(
            self.expenses_table,
            [
                "Categoría",
                "Descripción",
                "Monto Origen",
                "Moneda",
                "TC",
                "Monto CLP",
                "En Costo",
                "Método",
                "Alcance",
                "Ref. Doc.",
            ],
            stretch_col=1,
        )
        self.expenses_table.cellDoubleClicked.connect(lambda _r, _c: self._on_edit_expense())
        te_lay.addWidget(self.expenses_table, 1)
        self.ed_tabs.addTab(tab_exp, "2. Gastos")

        # Tab 3: Calculation Results & Reconciliation
        tab_res = QWidget()
        tr_lay = QVBoxLayout(tab_res)
        tr_lay.setContentsMargins(10, 10, 10, 10)
        tr_lay.setSpacing(8)

        ver_row = QHBoxLayout()
        ver_row.addWidget(QLabel("Versión de cálculo:"))
        self.version_combo = QComboBox()
        self.version_combo.setMinimumWidth(340)
        self.version_combo.currentIndexChanged.connect(self._on_version_selected)
        ver_row.addWidget(self.version_combo)
        ver_row.addStretch()
        tr_lay.addLayout(ver_row)

        self.reconcile_banner = QLabel("Aún no se ha ejecutado un cálculo para esta operación.")
        self.reconcile_banner.setObjectName("BannerInfo")
        self.reconcile_banner.setWordWrap(True)
        tr_lay.addWidget(self.reconcile_banner)

        self.res_subtabs = QTabWidget()

        self.res_lines_table = QTableWidget()
        configure_table(
            self.res_lines_table,
            [
                "SKU",
                "Producto",
                "Lote",
                "Cant.",
                "Mercancía CLP",
                "Flete",
                "Seguros",
                "Aduanas",
                "Impuestos",
                "Transporte",
                "Otros",
                "Total Gastos",
                "Costo Total CLP",
                "Costo Unit. CLP",
            ],
            stretch_col=1,
        )
        self.res_subtabs.addTab(self.res_lines_table, "Costos por Línea / Lote")

        self.res_sku_table = QTableWidget()
        configure_table(
            self.res_sku_table,
            [
                "SKU",
                "Producto",
                "Unidad",
                "Líneas",
                "Cant. Total",
                "Mercancía CLP",
                "Gastos CLP",
                "Costo Total CLP",
                "Costo Unit. Ponderado",
            ],
            stretch_col=1,
        )
        self.res_subtabs.addTab(self.res_sku_table, "Consolidado por SKU")

        self.res_alloc_table = QTableWidget()
        configure_table(
            self.res_alloc_table,
            [
                "Categoría",
                "Gasto",
                "Método",
                "En Costo",
                "Línea (SKU / Lote)",
                "Elegible",
                "Base Línea",
                "Proporción",
                "Asignado CLP",
            ],
            stretch_col=1,
        )
        self.res_subtabs.addTab(self.res_alloc_table, "Explicación del Prorrateo")

        tr_lay.addWidget(self.res_subtabs, 1)
        self.ed_tabs.addTab(tab_res, "3. Resultados y Conciliación")

        lay.addWidget(self.ed_tabs, 1)
        return page

    def refresh(self) -> None:
        raw_status = self.status_combo.currentData()
        status_filter = ImportStatus(raw_status) if raw_status else None
        self._ops = self._app.imports.list_operations(
            operation_type=OperationType.IMPORT,
            search=self.search_edit.text(),
            status=status_filter,
            sku_filter=self.sku_filter_edit.text(),
        )
        self.ops_table.setRowCount(len(self._ops))
        for idx, op in enumerate(self._ops):
            st_lbl = IMPORT_STATUS_LABELS.get(op.status, op.status.value)
            if op.status == ImportStatus.CALCULATED and op.is_calculation_stale:
                st_lbl += " *"
            self.ops_table.setItem(idx, 0, make_item(op.code, user_data=op.id))
            self.ops_table.setItem(idx, 1, make_item(op.supplier_name))
            self.ops_table.setItem(idx, 2, make_item(op.reference))
            self.ops_table.setItem(idx, 3, make_item(op.operation_date.isoformat()))
            self.ops_table.setItem(idx, 4, make_item(op.currency, Qt.AlignmentFlag.AlignCenter))
            self.ops_table.setItem(
                idx, 5, make_item(str(op.line_count), Qt.AlignmentFlag.AlignCenter)
            )
            self.ops_table.setItem(
                idx, 6, make_item(str(op.expense_count), Qt.AlignmentFlag.AlignCenter)
            )
            self.ops_table.setItem(idx, 7, make_item(st_lbl, Qt.AlignmentFlag.AlignCenter))
            self.ops_table.setItem(
                idx, 8, make_item(f"Rev {op.current_revision}", Qt.AlignmentFlag.AlignCenter)
            )
            self.ops_table.setItem(
                idx,
                9,
                make_item(
                    format_clp(op.grand_total_cost_clp),
                    Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter,
                ),
            )

    def open_operation(self, operation_id: str) -> None:
        try:
            detail = self._app.imports.get_operation_detail(operation_id)
        except LaMateriaError as exc:
            show_error(self, "Error al abrir importación", str(exc))
            return
        self._load_detail_into_editor(detail)
        self._stack.setCurrentWidget(self._editor_page)

    def _load_detail_into_editor(self, detail: ImportDetailDTO) -> None:
        self._current_detail = detail
        self._unsaved_changes = False
        hdr = detail.header

        self.ed_title_lbl.setText(f"{hdr.code} — {hdr.supplier_name}")
        st_text = f"Estado: {IMPORT_STATUS_LABELS[hdr.status]} · Revisión {hdr.current_revision}"
        self.ed_status_lbl.setText(st_text)
        self.ed_meta_lbl.setText(
            f"Ref: {hdr.reference or '—'} | Fecha: {hdr.operation_date.isoformat()} | "
            f"Moneda: {hdr.currency} (TC {format_number(hdr.default_exchange_rate, 2)})"
        )

        is_closed = hdr.status == ImportStatus.CLOSED
        can_reopen = has_permission(self._get_actor(), Permission.REOPEN_IMPORT)

        for btn in [
            self.edit_hdr_btn,
            self.save_btn,
            self.calc_btn,
            self.add_line_btn,
            self.edit_line_btn,
            self.del_line_btn,
            self.add_exp_btn,
            self.edit_exp_btn,
            self.del_exp_btn,
        ]:
            btn.setEnabled(not is_closed)

        self.close_btn.setEnabled(
            hdr.status == ImportStatus.CALCULATED and not hdr.is_calculation_stale
        )
        self.reopen_btn.setVisible(is_closed)
        self.reopen_btn.setEnabled(is_closed and can_reopen)

        self._draft_lines = [
            {
                "id": ln.id,
                "product_id": ln.product_id,
                "sku": ln.sku,
                "product_name": ln.product_name,
                "unit_of_measure": ln.unit_of_measure,
                "lot_code": ln.lot_code,
                "quantity": ln.quantity,
                "unit_price_origin": ln.unit_price_origin,
                "currency": ln.currency,
                "exchange_rate": ln.exchange_rate,
                "exchange_rate_date": ln.exchange_rate_date,
                "unit_weight": ln.unit_weight,
                "weight_unit": ln.weight_unit,
                "unit_volume": ln.unit_volume,
                "volume_unit": ln.volume_unit,
            }
            for ln in detail.lines
        ]
        self._draft_expenses = [
            {
                "id": ex.id,
                "category": ex.category,
                "description": ex.description,
                "amount_origin": ex.amount_origin,
                "currency": ex.currency,
                "exchange_rate": ex.exchange_rate,
                "expense_date": ex.expense_date,
                "document_ref": ex.document_ref,
                "include_in_cost": ex.include_in_cost,
                "proration_method": ex.proration_method,
                "applies_to_all": ex.applies_to_all,
                "eligible_line_ids": ex.eligible_line_ids,
            }
            for ex in detail.expenses
        ]

        self._render_draft_lines()
        self._render_draft_expenses()
        self._update_stale_banner()

        # Populate versions combo
        self.version_combo.blockSignals(True)
        self.version_combo.clear()
        for v in detail.versions:
            frozen_tag = " · CONGELADA" if v.is_frozen else ""
            nature_tag = "Efectivo" if v.cost_nature == CostNature.EFFECTIVE else "Estimado"
            ts = v.calculated_at.strftime("%Y-%m-%d %H:%M")
            label = (
                f"v{v.version_number} (Rev {v.revision_number} · {nature_tag}{frozen_tag}) — "
                f"{format_clp(v.grand_total_cost_clp)} · {ts}"
            )
            self.version_combo.addItem(label, v.id)
        if detail.active_version:
            idx = self.version_combo.findData(detail.active_version.id)
            if idx >= 0:
                self.version_combo.setCurrentIndex(idx)
        self.version_combo.blockSignals(False)

        self._render_version_results(detail.active_version)

    def _update_stale_banner(self) -> None:
        if self._current_detail is None:
            self.stale_banner.setVisible(False)
            return
        hdr = self._current_detail.header
        show = hdr.status != ImportStatus.CLOSED and (
            self._unsaved_changes
            or (hdr.status == ImportStatus.CALCULATED and hdr.is_calculation_stale)
        )
        self.stale_banner.setVisible(show)
        self.close_btn.setEnabled(
            hdr.status == ImportStatus.CALCULATED
            and not hdr.is_calculation_stale
            and not self._unsaved_changes
        )

    def _render_draft_lines(self) -> None:
        self.lines_table.setRowCount(len(self._draft_lines))
        total_clp = Decimal("0")
        for idx, ln in enumerate(self._draft_lines):
            sub_orig = ln["quantity"] * ln["unit_price_origin"]
            sub_clp = round_clp(sub_orig * ln["exchange_rate"])
            total_clp += sub_clp
            w_str = (
                f"{format_number(ln['unit_weight'], 3)} {ln['weight_unit']}"
                if ln["unit_weight"] is not None
                else "—"
            )
            v_str = (
                f"{format_number(ln['unit_volume'], 4)} {ln['volume_unit']}"
                if ln["unit_volume"] is not None
                else "—"
            )
            r_align = Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter
            self.lines_table.setItem(idx, 0, make_item(ln["sku"], user_data=ln["id"]))
            self.lines_table.setItem(idx, 1, make_item(ln["product_name"]))
            self.lines_table.setItem(idx, 2, make_item(ln["lot_code"]))
            self.lines_table.setItem(idx, 3, make_item(format_number(ln["quantity"], 2), r_align))
            self.lines_table.setItem(idx, 4, make_item(ln["unit_of_measure"]))
            self.lines_table.setItem(
                idx, 5, make_item(format_number(ln["unit_price_origin"], 4), r_align)
            )
            self.lines_table.setItem(
                idx, 6, make_item(ln["currency"], Qt.AlignmentFlag.AlignCenter)
            )
            self.lines_table.setItem(
                idx, 7, make_item(format_number(ln["exchange_rate"], 2), r_align)
            )
            self.lines_table.setItem(idx, 8, make_item(w_str, r_align))
            self.lines_table.setItem(idx, 9, make_item(v_str, r_align))
            self.lines_table.setItem(idx, 10, make_item(format_number(sub_orig, 2), r_align))
            self.lines_table.setItem(idx, 11, make_item(format_clp(sub_clp), r_align))
        self.lines_total_lbl.setText(f"Subtotal Mercancía: {format_clp(total_clp)} CLP")

    def _render_draft_expenses(self) -> None:
        self.expenses_table.setRowCount(len(self._draft_expenses))
        inc_total = Decimal("0")
        exc_total = Decimal("0")
        r_align = Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter
        for idx, ex in enumerate(self._draft_expenses):
            conv = round_clp(ex["amount_origin"] * ex["exchange_rate"])
            if ex["include_in_cost"]:
                inc_total += conv
            else:
                exc_total += conv
            scope_str = (
                "Todas" if ex["applies_to_all"] else f"{len(ex['eligible_line_ids'])} línea(s)"
            )
            self.expenses_table.setItem(
                idx, 0, make_item(EXPENSE_CATEGORY_LABELS[ex["category"]], user_data=ex["id"])
            )
            self.expenses_table.setItem(idx, 1, make_item(ex["description"]))
            self.expenses_table.setItem(
                idx, 2, make_item(format_number(ex["amount_origin"], 2), r_align)
            )
            self.expenses_table.setItem(
                idx, 3, make_item(ex["currency"], Qt.AlignmentFlag.AlignCenter)
            )
            self.expenses_table.setItem(
                idx, 4, make_item(format_number(ex["exchange_rate"], 2), r_align)
            )
            self.expenses_table.setItem(idx, 5, make_item(format_clp(conv), r_align))
            self.expenses_table.setItem(
                idx,
                6,
                make_item(
                    "Sí" if ex["include_in_cost"] else "Excluido", Qt.AlignmentFlag.AlignCenter
                ),
            )
            self.expenses_table.setItem(
                idx, 7, make_item(PRORATION_METHOD_LABELS[ex["proration_method"]])
            )
            self.expenses_table.setItem(idx, 8, make_item(scope_str, Qt.AlignmentFlag.AlignCenter))
            self.expenses_table.setItem(idx, 9, make_item(ex["document_ref"] or "—"))

        self.exp_total_lbl.setText(
            f"Incluidos: {format_clp(inc_total)} CLP · Excluidos: {format_clp(exc_total)} CLP"
        )

    def _render_version_results(self, ver: CalcVersionDetailDTO | None) -> None:
        self.res_lines_table.setRowCount(0)
        self.res_sku_table.setRowCount(0)
        self.res_alloc_table.setRowCount(0)

        if ver is None:
            self.reconcile_banner.setObjectName("BannerInfo")
            self.reconcile_banner.setText(
                "Aún no existe un cálculo guardado. Presione 'Calcular prorrateo' "
                "para generar la versión."
            )
            self.reconcile_banner.style().unpolish(self.reconcile_banner)
            self.reconcile_banner.style().polish(self.reconcile_banner)
            return

        nature = "COSTO EFECTIVO" if ver.cost_nature == CostNature.EFFECTIVE else "COSTO ESTIMADO"
        frozen = " · VERSIÓN CONGELADA" if ver.is_frozen else ""
        rec_state = (
            f"CONCILIADO EXACTO (Dif. {format_clp(ver.reconciliation_diff_clp)})"
            if ver.is_reconciled
            else f"DESCUADRE ({format_clp(ver.reconciliation_diff_clp)})"
        )
        self.reconcile_banner.setObjectName(
            "BannerSuccess" if ver.is_reconciled else "BannerDanger"
        )
        self.reconcile_banner.setText(
            f"v{ver.version_number} (Algoritmo {ver.algorithm_version} · "
            f"{nature}{frozen}) — {rec_state}\n"
            f"Mercancía: {format_clp(ver.total_merchandise_clp)}  +  "
            f"Gastos incluidos: {format_clp(ver.total_included_expenses_clp)}  =  "
            f"Costo Total: {format_clp(ver.grand_total_cost_clp)} CLP  |  "
            f"Gastos excluidos: {format_clp(ver.total_excluded_expenses_clp)}"
        )
        self.reconcile_banner.style().unpolish(self.reconcile_banner)
        self.reconcile_banner.style().polish(self.reconcile_banner)

        r_align = Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter
        self.res_lines_table.setRowCount(len(ver.line_results))
        line_label_map: dict[str, str] = {}
        for idx, lr in enumerate(ver.line_results):
            line_label_map[lr.line_id] = f"{lr.sku} ({lr.lot_code})"
            cats = lr.allocations_by_category
            self.res_lines_table.setItem(idx, 0, make_item(lr.sku))
            self.res_lines_table.setItem(idx, 1, make_item(lr.product_name))
            self.res_lines_table.setItem(idx, 2, make_item(lr.lot_code))
            self.res_lines_table.setItem(idx, 3, make_item(format_number(lr.quantity, 2), r_align))
            self.res_lines_table.setItem(idx, 4, make_item(format_clp(lr.subtotal_clp), r_align))
            self.res_lines_table.setItem(
                idx, 5, make_item(format_clp(cats.get("FREIGHT", Decimal("0"))), r_align)
            )
            self.res_lines_table.setItem(
                idx, 6, make_item(format_clp(cats.get("INSURANCE", Decimal("0"))), r_align)
            )
            self.res_lines_table.setItem(
                idx, 7, make_item(format_clp(cats.get("CUSTOMS", Decimal("0"))), r_align)
            )
            self.res_lines_table.setItem(
                idx, 8, make_item(format_clp(cats.get("TAXES", Decimal("0"))), r_align)
            )
            self.res_lines_table.setItem(
                idx, 9, make_item(format_clp(cats.get("TRANSPORT", Decimal("0"))), r_align)
            )
            self.res_lines_table.setItem(
                idx, 10, make_item(format_clp(cats.get("OTHER", Decimal("0"))), r_align)
            )
            self.res_lines_table.setItem(
                idx, 11, make_item(format_clp(lr.total_allocated_expenses_clp), r_align)
            )
            self.res_lines_table.setItem(idx, 12, make_item(format_clp(lr.total_cost_clp), r_align))
            self.res_lines_table.setItem(
                idx, 13, make_item(format_clp(lr.unit_cost_clp, decimals=4), r_align)
            )

        self.res_sku_table.setRowCount(len(ver.sku_summaries))
        for idx, ss in enumerate(ver.sku_summaries):
            self.res_sku_table.setItem(idx, 0, make_item(ss.sku))
            self.res_sku_table.setItem(idx, 1, make_item(ss.product_name))
            self.res_sku_table.setItem(idx, 2, make_item(ss.unit_of_measure))
            self.res_sku_table.setItem(
                idx, 3, make_item(str(ss.line_count), Qt.AlignmentFlag.AlignCenter)
            )
            self.res_sku_table.setItem(
                idx, 4, make_item(format_number(ss.total_quantity, 2), r_align)
            )
            self.res_sku_table.setItem(
                idx, 5, make_item(format_clp(ss.total_merchandise_clp), r_align)
            )
            self.res_sku_table.setItem(
                idx, 6, make_item(format_clp(ss.total_allocated_expenses_clp), r_align)
            )
            self.res_sku_table.setItem(idx, 7, make_item(format_clp(ss.total_cost_clp), r_align))
            self.res_sku_table.setItem(
                idx, 8, make_item(format_clp(ss.weighted_unit_cost_clp, decimals=4), r_align)
            )

        self.res_alloc_table.setRowCount(len(ver.allocations))
        for idx, al in enumerate(ver.allocations):
            self.res_alloc_table.setItem(
                idx, 0, make_item(EXPENSE_CATEGORY_LABELS[al.expense_category])
            )
            self.res_alloc_table.setItem(idx, 1, make_item(al.expense_description))
            self.res_alloc_table.setItem(
                idx, 2, make_item(PRORATION_METHOD_LABELS[al.proration_method])
            )
            self.res_alloc_table.setItem(
                idx,
                3,
                make_item("Sí" if al.include_in_cost else "No", Qt.AlignmentFlag.AlignCenter),
            )
            self.res_alloc_table.setItem(
                idx, 4, make_item(line_label_map.get(al.line_id, al.line_id))
            )
            self.res_alloc_table.setItem(
                idx, 5, make_item("Sí" if al.eligible else "No", Qt.AlignmentFlag.AlignCenter)
            )
            self.res_alloc_table.setItem(
                idx, 6, make_item(format_number(al.base_value, 4), r_align)
            )
            self.res_alloc_table.setItem(
                idx, 7, make_item(format_percent(al.proportion, 2), r_align)
            )
            self.res_alloc_table.setItem(idx, 8, make_item(format_clp(al.allocated_clp), r_align))

    def _on_new_import(self) -> None:
        sups = self._app.suppliers.list_suppliers(active_only=True)
        if not sups:
            show_error(
                self,
                "Sin proveedores activos",
                "Debe registrar al menos un proveedor activo antes de crear una importación.",
            )
            return
        dlg = ImportHeaderDialog(suppliers=sups, parent=self)
        if dlg.exec() != QDialog.DialogCode.Accepted:
            return
        try:
            op = self._app.imports.create_operation(
                actor=self._get_actor(),
                code=dlg.code_edit.text(),
                supplier_id=dlg.supplier_combo.currentData(),
                operation_date=dlg.operation_date_value(),
                currency=dlg.currency_combo.currentText(),
                default_exchange_rate=to_decimal(dlg.rate_edit.text(), "tipo de cambio"),
                reference=dlg.ref_edit.text(),
                notes=dlg.notes_edit.toPlainText(),
            )
            self.refresh()
            self.open_operation(op.id)
        except LaMateriaError as exc:
            show_error(self, "Error al crear importación", str(exc))

    def _selected_op(self) -> ImportSummaryDTO | None:
        row = self.ops_table.currentRow()
        if row < 0 or row >= len(self._ops):
            return None
        return self._ops[row]

    def _on_open_selected(self) -> None:
        op = self._selected_op()
        if op is not None:
            self.open_operation(op.id)

    def _on_duplicate_selected(self) -> None:
        op = self._selected_op()
        if op is None:
            return
        new_code, ok = QInputDialog.getText(
            self,
            "Duplicar importación",
            f"Ingrese el código único para la copia de '{op.code}':",
            text=f"{op.code}-COPIA",
        )
        if not ok or not new_code.strip():
            return
        try:
            dup = self._app.imports.duplicate_operation(self._get_actor(), op.id, new_code)
            self.refresh()
            self.open_operation(dup.header.id)
        except LaMateriaError as exc:
            show_error(self, "Error al duplicar", str(exc))

    def _on_back_to_list(self) -> None:
        if self._unsaved_changes and not confirm_action(
            self,
            "Cambios sin guardar",
            "Hay cambios sin guardar en líneas o gastos. ¿Desea volver sin guardarlos?",
        ):
            return
        self._unsaved_changes = False
        self._stack.setCurrentWidget(self._list_page)
        self.refresh()

    def _on_edit_header(self) -> None:
        if self._current_detail is None:
            return
        sups = self._app.suppliers.list_suppliers(active_only=False)
        hdr = self._current_detail.header
        dlg = ImportHeaderDialog(
            suppliers=sups, existing=hdr, title="Editar encabezado de importación", parent=self
        )
        if dlg.exec() != QDialog.DialogCode.Accepted:
            return
        try:
            self._app.imports.update_operation_header(
                actor=self._get_actor(),
                operation_id=hdr.id,
                code=dlg.code_edit.text(),
                supplier_id=dlg.supplier_combo.currentData(),
                operation_date=dlg.operation_date_value(),
                currency=dlg.currency_combo.currentText(),
                default_exchange_rate=to_decimal(dlg.rate_edit.text(), "tipo de cambio"),
                reference=dlg.ref_edit.text(),
                notes=dlg.notes_edit.toPlainText(),
                expected_row_version=hdr.row_version,
            )
            self.open_operation(hdr.id)
        except LaMateriaError as exc:
            show_error(self, "Error al editar encabezado", str(exc))

    def _on_add_line(self) -> None:
        if self._current_detail is None:
            return
        prods = self._app.products.list_products(active_only=True)
        if not prods:
            show_error(
                self,
                "Sin productos activos",
                "Debe crear al menos un producto activo en el catálogo primero.",
            )
            return
        hdr = self._current_detail.header
        dlg = LineEditorDialog(prods, hdr.currency, hdr.default_exchange_rate, parent=self)
        if dlg.exec() != QDialog.DialogCode.Accepted:
            return
        try:
            self._draft_lines.append(dlg.build_record())
            self._unsaved_changes = True
            self._render_draft_lines()
            self._update_stale_banner()
        except LaMateriaError as exc:
            show_error(self, "Datos inválidos", str(exc))

    def _on_edit_line(self) -> None:
        if (
            self._current_detail is None
            or self._current_detail.header.status == ImportStatus.CLOSED
        ):
            return
        row = self.lines_table.currentRow()
        if row < 0 or row >= len(self._draft_lines):
            return
        prods = self._app.products.list_products(active_only=False)
        hdr = self._current_detail.header
        existing = self._draft_lines[row]
        dlg = LineEditorDialog(
            prods, hdr.currency, hdr.default_exchange_rate, existing=existing, parent=self
        )
        if dlg.exec() != QDialog.DialogCode.Accepted:
            return
        try:
            self._draft_lines[row] = dlg.build_record(existing_id=existing["id"])
            self._unsaved_changes = True
            self._render_draft_lines()
            self._update_stale_banner()
        except LaMateriaError as exc:
            show_error(self, "Datos inválidos", str(exc))

    def _on_remove_line(self) -> None:
        row = self.lines_table.currentRow()
        if row < 0 or row >= len(self._draft_lines):
            return
        removed = self._draft_lines.pop(row)
        # Clean removed line ID from any restricted expense scopes
        for ex in self._draft_expenses:
            if not ex["applies_to_all"]:
                ex["eligible_line_ids"] = tuple(
                    lid for lid in ex["eligible_line_ids"] if lid != removed["id"]
                )
        self._unsaved_changes = True
        self._render_draft_lines()
        self._render_draft_expenses()
        self._update_stale_banner()

    def _on_add_expense(self) -> None:
        if self._current_detail is None:
            return
        hdr = self._current_detail.header
        dlg = ExpenseEditorDialog(
            self._draft_lines,
            parent=self,
            import_currency=hdr.currency,
            import_exchange_rate=hdr.default_exchange_rate,
        )
        if dlg.exec() != QDialog.DialogCode.Accepted:
            return
        try:
            self._draft_expenses.append(dlg.build_record())
            self._unsaved_changes = True
            self._render_draft_expenses()
            self._update_stale_banner()
        except LaMateriaError as exc:
            show_error(self, "Gasto inválido", str(exc))

    def _on_edit_expense(self) -> None:
        if (
            self._current_detail is None
            or self._current_detail.header.status == ImportStatus.CLOSED
        ):
            return
        row = self.expenses_table.currentRow()
        if row < 0 or row >= len(self._draft_expenses):
            return
        existing = self._draft_expenses[row]
        hdr = self._current_detail.header
        dlg = ExpenseEditorDialog(
            self._draft_lines,
            existing=existing,
            parent=self,
            import_currency=hdr.currency,
            import_exchange_rate=hdr.default_exchange_rate,
        )
        if dlg.exec() != QDialog.DialogCode.Accepted:
            return
        try:
            self._draft_expenses[row] = dlg.build_record(existing_id=existing["id"])
            self._unsaved_changes = True
            self._render_draft_expenses()
            self._update_stale_banner()
        except LaMateriaError as exc:
            show_error(self, "Gasto inválido", str(exc))

    def _on_remove_expense(self) -> None:
        row = self.expenses_table.currentRow()
        if row < 0 or row >= len(self._draft_expenses):
            return
        self._draft_expenses.pop(row)
        self._unsaved_changes = True
        self._render_draft_expenses()
        self._update_stale_banner()

    def _persist_entries(self) -> bool:
        if self._current_detail is None:
            return False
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
            for ln in self._draft_lines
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
            for ex in self._draft_expenses
        ]
        try:
            detail = self._app.imports.save_lines_and_expenses(
                self._get_actor(), self._current_detail.header.id, lines_in, exps_in
            )
            self._load_detail_into_editor(detail)
            return True
        except LaMateriaError as exc:
            show_error(self, "Error al guardar entradas", str(exc))
            return False
        except Exception as exc:
            logger.exception("Error inesperado al guardar entradas de importación")
            show_error(
                self,
                "Error inesperado al guardar entradas",
                f"No se pudieron guardar las líneas y gastos:\n{exc}",
            )
            return False

    def _on_save_entries(self) -> None:
        if self._persist_entries():
            show_info(self, "Guardado", "Líneas y gastos guardados correctamente.")

    def _on_calculate(self) -> None:
        if self._current_detail is None:
            return
        if self._unsaved_changes and not self._persist_entries():
            return
        try:
            ver = self._app.imports.calculate_operation(
                self._get_actor(), self._current_detail.header.id
            )
            detail = self._app.imports.get_operation_detail(self._current_detail.header.id)
            self._load_detail_into_editor(detail)
            self.ed_tabs.setCurrentIndex(2)
            if ver.warnings:
                msgs = "\n".join(w["message"] for w in ver.warnings)
                show_info(self, "Cálculo completado con advertencias", msgs)
        except LaMateriaError as exc:
            show_error(self, "Error en el cálculo de prorrateo", str(exc))

    def _on_version_selected(self) -> None:
        ver_id = self.version_combo.currentData()
        if not ver_id:
            return
        try:
            ver = self._app.imports.get_calculation_version(ver_id)
            self._render_version_results(ver)
        except LaMateriaError as exc:
            show_error(self, "Error al cargar versión", str(exc))

    def _on_close_operation(self) -> None:
        if self._current_detail is None:
            return
        code = self._current_detail.header.code
        if not confirm_action(
            self,
            "Cerrar y congelar importación",
            f"¿Confirma cerrar la importación '{code}'?\n\n"
            "La versión activa quedará congelada para consulta histórica. "
            "Para corregirla posteriormente se requerirá reapertura autorizada (Administrador).",
        ):
            return
        try:
            self._app.imports.close_operation(self._get_actor(), self._current_detail.header.id)
            self.open_operation(self._current_detail.header.id)
            show_info(self, "Importación cerrada", f"La importación '{code}' fue congelada.")
        except LaMateriaError as exc:
            show_error(self, "No se pudo cerrar", str(exc))

    def _on_reopen_operation(self) -> None:
        if self._current_detail is None:
            return
        reason, ok = QInputDialog.getText(
            self,
            "Reapertura autorizada",
            "Indique el motivo de la reapertura "
            "(se creará una nueva revisión sin eliminar versiones previas):",
        )
        if not ok or not reason.strip():
            return
        try:
            self._app.imports.reopen_operation(
                self._get_actor(), self._current_detail.header.id, reason
            )
            self.open_operation(self._current_detail.header.id)
        except LaMateriaError as exc:
            show_error(self, "Reapertura denegada", str(exc))

    def _on_export_current(self) -> None:
        if self._current_detail is None:
            return
        code = self._current_detail.header.code
        path, _ = QFileDialog.getSaveFileName(
            self,
            "Exportar importación a Excel",
            f"{code}_costos.xlsx",
            "Excel (*.xlsx)",
        )
        if not path:
            return
        try:
            ver_id = self.version_combo.currentData()
            self._app.excel.export_import_operation(
                self._get_actor(), self._current_detail.header.id, Path(path), version_id=ver_id
            )
            show_info(self, "Exportación completada", f"Archivo generado en:\n{path}")
        except LaMateriaError as exc:
            show_error(self, "Error al exportar", str(exc))
