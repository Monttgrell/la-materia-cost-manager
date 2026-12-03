"""Reusable UI components and standardized Spanish dialog helpers."""

from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QMessageBox,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)


class KpiCard(QFrame):
    """Compact high-density KPI metric card."""

    def __init__(
        self, title: str, value: str = "0", subtitle: str = "", accent: bool = False
    ) -> None:
        super().__init__()
        self.setObjectName("KpiCard")
        layout = QVBoxLayout(self)
        layout.setContentsMargins(14, 12, 14, 12)
        layout.setSpacing(4)

        self._title_lbl = QLabel(title)
        self._title_lbl.setObjectName("KpiTitle")
        self._value_lbl = QLabel(value)
        self._value_lbl.setObjectName("KpiAccentValue" if accent else "KpiValue")
        self._sub_lbl = QLabel(subtitle)
        self._sub_lbl.setObjectName("PageSubtitle")
        self._sub_lbl.setVisible(bool(subtitle))

        layout.addWidget(self._title_lbl)
        layout.addWidget(self._value_lbl)
        layout.addWidget(self._sub_lbl)

    def set_value(self, value: str, subtitle: str | None = None) -> None:
        self._value_lbl.setText(value)
        if subtitle is not None:
            self._sub_lbl.setText(subtitle)
            self._sub_lbl.setVisible(bool(subtitle))


def create_page_header(title: str, subtitle: str = "") -> tuple[QWidget, QHBoxLayout]:
    """Build a consistent top header bar with title/subtitle on left and action slot on right."""
    container = QWidget()
    outer = QHBoxLayout(container)
    outer.setContentsMargins(0, 0, 0, 4)

    text_col = QVBoxLayout()
    text_col.setSpacing(2)
    title_lbl = QLabel(title)
    title_lbl.setObjectName("PageTitle")
    text_col.addWidget(title_lbl)
    if subtitle:
        sub_lbl = QLabel(subtitle)
        sub_lbl.setObjectName("PageSubtitle")
        text_col.addWidget(sub_lbl)

    outer.addLayout(text_col, 1)
    actions_layout = QHBoxLayout()
    actions_layout.setSpacing(8)
    outer.addLayout(actions_layout)
    return container, actions_layout


def configure_table(
    table: QTableWidget, headers: list[str], stretch_col: int | None = None
) -> None:
    """Apply consistent enterprise styling and behavior to a QTableWidget."""
    table.setColumnCount(len(headers))
    table.setHorizontalHeaderLabels(headers)
    table.setAlternatingRowColors(True)
    table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
    table.setSelectionMode(QTableWidget.SelectionMode.SingleSelection)
    table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
    table.verticalHeader().setVisible(False)
    table.verticalHeader().setDefaultSectionSize(30)
    header = table.horizontalHeader()
    header.setHighlightSections(False)
    header.setStretchLastSection(stretch_col is None)
    if stretch_col is not None and 0 <= stretch_col < len(headers):
        header.setSectionResizeMode(stretch_col, QHeaderView.ResizeMode.Stretch)


def make_item(
    text: str,
    align: Qt.AlignmentFlag = Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
    user_data: object = None,
) -> QTableWidgetItem:
    item = QTableWidgetItem(text)
    item.setTextAlignment(align)
    if user_data is not None:
        item.setData(Qt.ItemDataRole.UserRole, user_data)
    return item


def show_error(parent: QWidget | None, title: str, message: str) -> None:
    QMessageBox.critical(parent, title, message)


def show_info(parent: QWidget | None, title: str, message: str) -> None:
    QMessageBox.information(parent, title, message)


def confirm_action(parent: QWidget | None, title: str, message: str) -> bool:
    reply = QMessageBox.question(
        parent,
        title,
        message,
        QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
        QMessageBox.StandardButton.No,
    )
    return reply == QMessageBox.StandardButton.Yes
