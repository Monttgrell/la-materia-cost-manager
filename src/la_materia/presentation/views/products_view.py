"""M03 Products View — Catalog CRUD, category filter, deactivate, and Excel export."""

from __future__ import annotations

from collections.abc import Callable
from decimal import Decimal
from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDialog,
    QFileDialog,
    QFormLayout,
    QHBoxLayout,
    QLineEdit,
    QPlainTextEdit,
    QPushButton,
    QTableWidget,
    QVBoxLayout,
    QWidget,
)

from la_materia.application.container import AppContainer
from la_materia.application.security import Actor
from la_materia.application.services.catalog_service import ProductDTO
from la_materia.presentation.widgets import (
    configure_table,
    confirm_action,
    create_page_header,
    make_item,
    show_error,
    show_info,
)
from la_materia.shared.exceptions import LaMateriaError
from la_materia.shared.formatting import format_number, to_decimal


class ProductDialog(QDialog):
    def __init__(self, product: ProductDTO | None = None, parent=None) -> None:
        super().__init__(parent)
        self.setWindowTitle("Editar producto" if product else "Nuevo producto")
        self.setMinimumWidth(470)
        layout = QVBoxLayout(self)

        form = QFormLayout()
        self.sku_edit = QLineEdit(product.sku if product else "")
        self.name_edit = QLineEdit(product.name if product else "")
        self.cat_edit = QLineEdit(product.category if product else "")
        self.unit_edit = QLineEdit(product.unit_of_measure if product else "unidad")

        w_row = QHBoxLayout()
        self.weight_edit = QLineEdit(
            str(product.unit_weight) if (product and product.unit_weight is not None) else ""
        )
        self.weight_edit.setPlaceholderText("Opcional")
        self.weight_unit_combo = QComboBox()
        self.weight_unit_combo.addItems(["kg", "g", "lb", "ton"])
        if product and product.weight_unit in ("kg", "g", "lb", "ton"):
            self.weight_unit_combo.setCurrentText(product.weight_unit)
        w_row.addWidget(self.weight_edit, 2)
        w_row.addWidget(self.weight_unit_combo, 1)

        v_row = QHBoxLayout()
        self.vol_edit = QLineEdit(
            str(product.unit_volume) if (product and product.unit_volume is not None) else ""
        )
        self.vol_edit.setPlaceholderText("Opcional")
        self.vol_unit_combo = QComboBox()
        self.vol_unit_combo.addItems(["m3", "l", "cm3", "ft3"])
        if product and product.volume_unit in ("m3", "l", "cm3", "ft3"):
            self.vol_unit_combo.setCurrentText(product.volume_unit)
        v_row.addWidget(self.vol_edit, 2)
        v_row.addWidget(self.vol_unit_combo, 1)

        self.desc_edit = QPlainTextEdit(product.description if product else "")
        self.desc_edit.setMaximumHeight(80)

        form.addRow("SKU único *:", self.sku_edit)
        form.addRow("Nombre *:", self.name_edit)
        form.addRow("Categoría:", self.cat_edit)
        form.addRow("Unidad de medida *:", self.unit_edit)
        form.addRow("Peso unitario:", w_row)
        form.addRow("Volumen unitario:", v_row)
        form.addRow("Descripción:", self.desc_edit)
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

    def parsed_weight(self) -> Decimal | None:
        raw = self.weight_edit.text().strip()
        return to_decimal(raw, "peso unitario") if raw else None

    def parsed_volume(self) -> Decimal | None:
        raw = self.vol_edit.text().strip()
        return to_decimal(raw, "volumen unitario") if raw else None


class ProductsView(QWidget):
    def __init__(self, app: AppContainer, get_actor: Callable[[], Actor]) -> None:
        super().__init__()
        self._app = app
        self._get_actor = get_actor
        self._products: list[ProductDTO] = []

        root = QVBoxLayout(self)
        root.setContentsMargins(20, 18, 20, 18)
        root.setSpacing(12)

        header, actions = create_page_header(
            "Productos",
            "Catálogo SKU. Editar productos no altera instantáneas de importaciones cerradas.",
        )
        export_btn = QPushButton("Exportar catálogo Excel")
        export_btn.clicked.connect(self._on_export)
        add_btn = QPushButton("+ Nuevo producto")
        add_btn.setObjectName("PrimaryButton")
        add_btn.clicked.connect(self._on_add)
        actions.addWidget(export_btn)
        actions.addWidget(add_btn)
        root.addWidget(header)

        filter_bar = QHBoxLayout()
        self.search_edit = QLineEdit()
        self.search_edit.setPlaceholderText("Buscar por SKU, nombre o categoría...")
        self.search_edit.textChanged.connect(self.refresh)

        self.cat_combo = QComboBox()
        self.cat_combo.setMinimumWidth(150)
        self.cat_combo.currentIndexChanged.connect(self._load_table)

        self.active_only_chk = QCheckBox("Solo activos")
        self.active_only_chk.setChecked(True)
        self.active_only_chk.toggled.connect(self._load_table)

        edit_btn = QPushButton("Editar")
        edit_btn.clicked.connect(self._on_edit)
        toggle_btn = QPushButton("Activar / Desactivar")
        toggle_btn.clicked.connect(self._on_toggle_active)
        del_btn = QPushButton("Eliminar")
        del_btn.setObjectName("DangerButton")
        del_btn.clicked.connect(self._on_delete)

        filter_bar.addWidget(self.search_edit, 1)
        filter_bar.addWidget(self.cat_combo)
        filter_bar.addWidget(self.active_only_chk)
        filter_bar.addWidget(edit_btn)
        filter_bar.addWidget(toggle_btn)
        filter_bar.addWidget(del_btn)
        root.addLayout(filter_bar)

        self.table = QTableWidget()
        configure_table(
            self.table,
            ["SKU", "Nombre", "Categoría", "Unidad", "Peso Unit.", "Volumen Unit.", "Estado"],
            stretch_col=1,
        )
        self.table.cellDoubleClicked.connect(lambda _r, _c: self._on_edit())
        root.addWidget(self.table, 1)

    def refresh(self) -> None:
        current_cat = self.cat_combo.currentData()
        self.cat_combo.blockSignals(True)
        self.cat_combo.clear()
        self.cat_combo.addItem("Todas las categorías", "")
        for cat in self._app.products.list_categories():
            self.cat_combo.addItem(cat, cat)
        if current_cat:
            idx = self.cat_combo.findData(current_cat)
            if idx >= 0:
                self.cat_combo.setCurrentIndex(idx)
        self.cat_combo.blockSignals(False)
        self._load_table()

    def _load_table(self) -> None:
        cat = self.cat_combo.currentData() or ""
        self._products = self._app.products.list_products(
            search=self.search_edit.text(),
            category=cat,
            active_only=self.active_only_chk.isChecked(),
        )
        self.table.setRowCount(len(self._products))
        for idx, p in enumerate(self._products):
            w_str = (
                f"{format_number(p.unit_weight, 4)} {p.weight_unit}"
                if p.unit_weight is not None
                else "—"
            )
            v_str = (
                f"{format_number(p.unit_volume, 4)} {p.volume_unit}"
                if p.unit_volume is not None
                else "—"
            )
            self.table.setItem(idx, 0, make_item(p.sku, user_data=p.id))
            self.table.setItem(idx, 1, make_item(p.name))
            self.table.setItem(idx, 2, make_item(p.category or "—"))
            self.table.setItem(idx, 3, make_item(p.unit_of_measure))
            self.table.setItem(
                idx,
                4,
                make_item(w_str, Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter),
            )
            self.table.setItem(
                idx,
                5,
                make_item(v_str, Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter),
            )
            self.table.setItem(
                idx,
                6,
                make_item("Activo" if p.is_active else "Inactivo", Qt.AlignmentFlag.AlignCenter),
            )

    def _selected(self) -> ProductDTO | None:
        row = self.table.currentRow()
        if row < 0 or row >= len(self._products):
            return None
        return self._products[row]

    def _on_add(self) -> None:
        dlg = ProductDialog(parent=self)
        if dlg.exec() != QDialog.DialogCode.Accepted:
            return
        try:
            self._app.products.create_product(
                actor=self._get_actor(),
                sku=dlg.sku_edit.text(),
                name=dlg.name_edit.text(),
                unit_of_measure=dlg.unit_edit.text(),
                description=dlg.desc_edit.toPlainText(),
                category=dlg.cat_edit.text(),
                unit_weight=dlg.parsed_weight(),
                weight_unit=dlg.weight_unit_combo.currentText(),
                unit_volume=dlg.parsed_volume(),
                volume_unit=dlg.vol_unit_combo.currentText(),
            )
            self.refresh()
        except LaMateriaError as exc:
            show_error(self, "Error al crear producto", str(exc))

    def _on_edit(self) -> None:
        prod = self._selected()
        if prod is None:
            return
        dlg = ProductDialog(product=prod, parent=self)
        if dlg.exec() != QDialog.DialogCode.Accepted:
            return
        try:
            self._app.products.update_product(
                actor=self._get_actor(),
                product_id=prod.id,
                sku=dlg.sku_edit.text(),
                name=dlg.name_edit.text(),
                unit_of_measure=dlg.unit_edit.text(),
                description=dlg.desc_edit.toPlainText(),
                category=dlg.cat_edit.text(),
                unit_weight=dlg.parsed_weight(),
                weight_unit=dlg.weight_unit_combo.currentText(),
                unit_volume=dlg.parsed_volume(),
                volume_unit=dlg.vol_unit_combo.currentText(),
                expected_row_version=prod.row_version,
            )
            self.refresh()
        except LaMateriaError as exc:
            show_error(self, "Error al editar producto", str(exc))

    def _on_toggle_active(self) -> None:
        prod = self._selected()
        if prod is None:
            return
        try:
            self._app.products.set_product_active(self._get_actor(), prod.id, not prod.is_active)
            self.refresh()
        except LaMateriaError as exc:
            show_error(self, "Error al cambiar estado", str(exc))

    def _on_delete(self) -> None:
        prod = self._selected()
        if prod is None:
            return
        if not confirm_action(
            self,
            "Eliminar producto",
            f"¿Confirma eliminar el producto '{prod.sku} - {prod.name}'?",
        ):
            return
        try:
            self._app.products.delete_product(self._get_actor(), prod.id)
            self.refresh()
        except LaMateriaError as exc:
            show_error(self, "No se puede eliminar", str(exc))

    def _on_export(self) -> None:
        path, _ = QFileDialog.getSaveFileName(
            self,
            "Exportar catálogos a Excel",
            "catalogo_la_materia.xlsx",
            "Excel (*.xlsx)",
        )
        if not path:
            return
        try:
            self._app.excel.export_catalogs(self._get_actor(), Path(path))
            show_info(self, "Exportación completada", f"Catálogo exportado en:\n{path}")
        except LaMateriaError as exc:
            show_error(self, "Error al exportar", str(exc))
