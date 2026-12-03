"""M02 Suppliers View — CRUD, search, deactivate, and referential protection."""

from __future__ import annotations

from collections.abc import Callable

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QCheckBox,
    QDialog,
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
from la_materia.application.services.catalog_service import SupplierDTO
from la_materia.presentation.widgets import (
    configure_table,
    confirm_action,
    create_page_header,
    make_item,
    show_error,
)
from la_materia.shared.exceptions import LaMateriaError


class SupplierDialog(QDialog):
    def __init__(self, supplier: SupplierDTO | None = None, parent=None) -> None:
        super().__init__(parent)
        self.setWindowTitle("Editar proveedor" if supplier else "Nuevo proveedor")
        self.setMinimumWidth(440)
        layout = QVBoxLayout(self)

        form = QFormLayout()
        self.code_edit = QLineEdit(supplier.code if supplier else "")
        self.name_edit = QLineEdit(supplier.name if supplier else "")
        self.country_edit = QLineEdit(supplier.country if supplier else "")
        self.contact_edit = QLineEdit(supplier.contact_name if supplier else "")
        self.email_edit = QLineEdit(supplier.contact_email if supplier else "")
        self.phone_edit = QLineEdit(supplier.contact_phone if supplier else "")
        self.notes_edit = QPlainTextEdit(supplier.notes if supplier else "")
        self.notes_edit.setMaximumHeight(80)

        form.addRow("Código único *:", self.code_edit)
        form.addRow("Nombre *:", self.name_edit)
        form.addRow("País:", self.country_edit)
        form.addRow("Contacto:", self.contact_edit)
        form.addRow("Correo:", self.email_edit)
        form.addRow("Teléfono:", self.phone_edit)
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


class SuppliersView(QWidget):
    def __init__(self, app: AppContainer, get_actor: Callable[[], Actor]) -> None:
        super().__init__()
        self._app = app
        self._get_actor = get_actor
        self._suppliers: list[SupplierDTO] = []

        root = QVBoxLayout(self)
        root.setContentsMargins(20, 18, 20, 18)
        root.setSpacing(12)

        header, actions = create_page_header(
            "Proveedores",
            "Maestro de proveedores. Proveedores con operaciones históricas no pueden borrarse.",
        )
        add_btn = QPushButton("+ Nuevo proveedor")
        add_btn.setObjectName("PrimaryButton")
        add_btn.clicked.connect(self._on_add)
        actions.addWidget(add_btn)
        root.addWidget(header)

        filter_bar = QHBoxLayout()
        self.search_edit = QLineEdit()
        self.search_edit.setPlaceholderText("Buscar por código, nombre o país...")
        self.search_edit.textChanged.connect(self.refresh)
        self.active_only_chk = QCheckBox("Solo activos")
        self.active_only_chk.setChecked(True)
        self.active_only_chk.toggled.connect(self.refresh)

        edit_btn = QPushButton("Editar")
        edit_btn.clicked.connect(self._on_edit)
        toggle_btn = QPushButton("Activar / Desactivar")
        toggle_btn.clicked.connect(self._on_toggle_active)
        del_btn = QPushButton("Eliminar")
        del_btn.setObjectName("DangerButton")
        del_btn.clicked.connect(self._on_delete)

        filter_bar.addWidget(self.search_edit, 1)
        filter_bar.addWidget(self.active_only_chk)
        filter_bar.addWidget(edit_btn)
        filter_bar.addWidget(toggle_btn)
        filter_bar.addWidget(del_btn)
        root.addLayout(filter_bar)

        self.table = QTableWidget()
        configure_table(
            self.table,
            ["Código", "Nombre", "País", "Contacto", "Correo", "Teléfono", "Estado"],
            stretch_col=1,
        )
        self.table.cellDoubleClicked.connect(lambda _r, _c: self._on_edit())
        root.addWidget(self.table, 1)

    def refresh(self) -> None:
        self._suppliers = self._app.suppliers.list_suppliers(
            search=self.search_edit.text(),
            active_only=self.active_only_chk.isChecked(),
        )
        self.table.setRowCount(len(self._suppliers))
        for idx, s in enumerate(self._suppliers):
            self.table.setItem(idx, 0, make_item(s.code, user_data=s.id))
            self.table.setItem(idx, 1, make_item(s.name))
            self.table.setItem(idx, 2, make_item(s.country))
            self.table.setItem(idx, 3, make_item(s.contact_name))
            self.table.setItem(idx, 4, make_item(s.contact_email))
            self.table.setItem(idx, 5, make_item(s.contact_phone))
            self.table.setItem(
                idx,
                6,
                make_item("Activo" if s.is_active else "Inactivo", Qt.AlignmentFlag.AlignCenter),
            )

    def _selected(self) -> SupplierDTO | None:
        row = self.table.currentRow()
        if row < 0 or row >= len(self._suppliers):
            return None
        return self._suppliers[row]

    def _on_add(self) -> None:
        dlg = SupplierDialog(parent=self)
        if dlg.exec() != QDialog.DialogCode.Accepted:
            return
        try:
            self._app.suppliers.create_supplier(
                actor=self._get_actor(),
                code=dlg.code_edit.text(),
                name=dlg.name_edit.text(),
                country=dlg.country_edit.text(),
                contact_name=dlg.contact_edit.text(),
                contact_email=dlg.email_edit.text(),
                contact_phone=dlg.phone_edit.text(),
                notes=dlg.notes_edit.toPlainText(),
            )
            self.refresh()
        except LaMateriaError as exc:
            show_error(self, "Error al crear proveedor", str(exc))

    def _on_edit(self) -> None:
        sup = self._selected()
        if sup is None:
            return
        dlg = SupplierDialog(supplier=sup, parent=self)
        if dlg.exec() != QDialog.DialogCode.Accepted:
            return
        try:
            self._app.suppliers.update_supplier(
                actor=self._get_actor(),
                supplier_id=sup.id,
                code=dlg.code_edit.text(),
                name=dlg.name_edit.text(),
                country=dlg.country_edit.text(),
                contact_name=dlg.contact_edit.text(),
                contact_email=dlg.email_edit.text(),
                contact_phone=dlg.phone_edit.text(),
                notes=dlg.notes_edit.toPlainText(),
                expected_row_version=sup.row_version,
            )
            self.refresh()
        except LaMateriaError as exc:
            show_error(self, "Error al editar proveedor", str(exc))

    def _on_toggle_active(self) -> None:
        sup = self._selected()
        if sup is None:
            return
        try:
            self._app.suppliers.set_supplier_active(self._get_actor(), sup.id, not sup.is_active)
            self.refresh()
        except LaMateriaError as exc:
            show_error(self, "Error al cambiar estado", str(exc))

    def _on_delete(self) -> None:
        sup = self._selected()
        if sup is None:
            return
        if not confirm_action(
            self,
            "Eliminar proveedor",
            f"¿Confirma eliminar al proveedor '{sup.name}' ({sup.code})?",
        ):
            return
        try:
            self._app.suppliers.delete_supplier(self._get_actor(), sup.id)
            self.refresh()
        except LaMateriaError as exc:
            show_error(self, "No se puede eliminar", str(exc))
