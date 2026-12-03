"""M01 Dashboard View — Strictly real database KPIs, alerts, recent ops, and quick actions."""

from __future__ import annotations

from collections.abc import Callable

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QListWidget,
    QListWidgetItem,
    QPushButton,
    QTableWidget,
    QVBoxLayout,
    QWidget,
)

from la_materia.application.container import AppContainer
from la_materia.presentation.widgets import (
    KpiCard,
    configure_table,
    create_page_header,
    make_item,
)
from la_materia.shared.enums import IMPORT_STATUS_LABELS, OperationType
from la_materia.shared.formatting import format_clp


class DashboardView(QWidget):
    def __init__(
        self,
        app: AppContainer,
        on_navigate: Callable[[str], None],
        on_open_import: Callable[[str], None],
    ) -> None:
        super().__init__()
        self._app = app
        self._on_navigate = on_navigate
        self._on_open_import = on_open_import

        root = QVBoxLayout(self)
        root.setContentsMargins(20, 18, 20, 18)
        root.setSpacing(14)

        header, actions = create_page_header(
            "Inicio",
            "Resumen real de operaciones, costos normalizados a CLP y alertas pendientes.",
        )
        refresh_btn = QPushButton("Actualizar")
        refresh_btn.clicked.connect(self.refresh)
        new_imp_btn = QPushButton("+ Nueva importación")
        new_imp_btn.setObjectName("PrimaryButton")
        new_imp_btn.clicked.connect(lambda: self._on_navigate("imports"))
        actions.addWidget(refresh_btn)
        actions.addWidget(new_imp_btn)
        root.addWidget(header)

        # KPI Grid (6 real cards)
        kpi_grid = QGridLayout()
        kpi_grid.setSpacing(10)
        self.card_imports = KpiCard("Importaciones", "0", "0 abiertas · 0 cerradas")
        self.card_quotes = KpiCard("Cotizaciones", "0", "0 grupos comparativos")
        self.card_masters = KpiCard("Maestros Activos", "0", "0 proveedores · 0 productos")
        self.card_merch = KpiCard("Mercancía Calculada (CLP)", "$0", "Importaciones con cálculo")
        self.card_exp = KpiCard("Gastos Incluidos (CLP)", "$0", "Prorrateados en costo")
        self.card_total = KpiCard(
            "Costo Total Importado (CLP)", "$0", "Mercancía + gastos incluidos", accent=True
        )
        kpi_grid.addWidget(self.card_imports, 0, 0)
        kpi_grid.addWidget(self.card_quotes, 0, 1)
        kpi_grid.addWidget(self.card_masters, 0, 2)
        kpi_grid.addWidget(self.card_merch, 1, 0)
        kpi_grid.addWidget(self.card_exp, 1, 1)
        kpi_grid.addWidget(self.card_total, 1, 2)
        root.addLayout(kpi_grid)

        # Quick shortcuts bar
        shortcuts_card = QFrame()
        shortcuts_card.setObjectName("Card")
        sc_layout = QHBoxLayout(shortcuts_card)
        sc_layout.setContentsMargins(12, 10, 12, 10)
        sc_layout.setSpacing(8)
        sc_lbl = QLabel("Accesos rápidos:")
        sc_lbl.setObjectName("SectionTitle")
        sc_layout.addWidget(sc_lbl)
        for label, key in [
            ("Importaciones", "imports"),
            ("Productos", "products"),
            ("Proveedores", "suppliers"),
            ("Cotizaciones", "quotations"),
            ("Simulador comercial", "simulator"),
            ("Importar / Exportar Excel", "excel"),
        ]:
            btn = QPushButton(label)
            btn.clicked.connect(lambda _=False, k=key: self._on_navigate(k))
            sc_layout.addWidget(btn)
        sc_layout.addStretch()
        root.addWidget(shortcuts_card)

        # Lower split: Recent operations (left) + Incomplete alerts (right)
        lower = QHBoxLayout()
        lower.setSpacing(12)

        recent_card = QFrame()
        recent_card.setObjectName("Card")
        recent_lay = QVBoxLayout(recent_card)
        recent_lay.setContentsMargins(12, 12, 12, 12)
        recent_title = QLabel("Últimas operaciones registradas")
        recent_title.setObjectName("SectionTitle")
        recent_lay.addWidget(recent_title)

        self.recent_table = QTableWidget()
        configure_table(
            self.recent_table,
            ["Código", "Tipo", "Proveedor", "Fecha", "Estado", "Costo Total CLP"],
            stretch_col=2,
        )
        self.recent_table.cellDoubleClicked.connect(self._on_recent_double_click)
        recent_lay.addWidget(self.recent_table)
        lower.addWidget(recent_card, 3)

        alerts_card = QFrame()
        alerts_card.setObjectName("Card")
        alerts_lay = QVBoxLayout(alerts_card)
        alerts_lay.setContentsMargins(12, 12, 12, 12)
        alerts_title = QLabel("Alertas de información incompleta")
        alerts_title.setObjectName("SectionTitle")
        alerts_lay.addWidget(alerts_title)

        self.alerts_list = QListWidget()
        self.alerts_list.setStyleSheet(
            "QListWidget { border: 1px solid #E2E6EA; border-radius: 5px; }"
        )
        self.alerts_list.itemDoubleClicked.connect(self._on_alert_double_click)
        alerts_lay.addWidget(self.alerts_list)
        lower.addWidget(alerts_card, 2)

        root.addLayout(lower, 1)

    def refresh(self) -> None:
        summary = self._app.dashboard.get_summary()
        self.card_imports.set_value(
            str(summary.total_imports),
            f"{summary.open_imports} abiertas · {summary.closed_imports} cerradas",
        )
        self.card_quotes.set_value(
            str(summary.total_quotations),
            f"{summary.total_quotation_groups} grupo(s) comparativo(s)",
        )
        self.card_masters.set_value(
            str(summary.active_suppliers + summary.active_products),
            f"{summary.active_suppliers} proveedores · {summary.active_products} productos",
        )
        self.card_merch.set_value(format_clp(summary.total_merchandise_clp))
        self.card_exp.set_value(format_clp(summary.total_included_expenses_clp))
        self.card_total.set_value(format_clp(summary.total_landed_cost_clp))

        self.recent_table.setRowCount(len(summary.recent_operations))
        for row_idx, op in enumerate(summary.recent_operations):
            tipo = "Importación" if op.operation_type == OperationType.IMPORT else "Cotización"
            estado = IMPORT_STATUS_LABELS.get(op.status, op.status.value)
            if op.is_stale and op.status.value == "CALCULATED":
                estado += " (Desactualizado)"
            self.recent_table.setItem(
                row_idx, 0, make_item(op.code, user_data=(op.id, op.operation_type))
            )
            self.recent_table.setItem(row_idx, 1, make_item(tipo))
            self.recent_table.setItem(row_idx, 2, make_item(op.supplier_name))
            self.recent_table.setItem(row_idx, 3, make_item(op.operation_date.isoformat()))
            self.recent_table.setItem(row_idx, 4, make_item(estado))
            self.recent_table.setItem(
                row_idx,
                5,
                make_item(
                    format_clp(op.total_cost_clp),
                    Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter,
                ),
            )

        self.alerts_list.clear()
        if not summary.alerts:
            self.alerts_list.addItem(
                "Sin alertas pendientes. Todos los registros están consistentes."
            )
        else:
            for alert in summary.alerts:
                prefix = "[Atención] " if alert.severity == "warning" else "[Info] "
                item = QListWidgetItem(f"{prefix}{alert.title}\n{alert.detail}")
                item.setData(Qt.ItemDataRole.UserRole, alert.operation_id)
                self.alerts_list.addItem(item)

    def _on_recent_double_click(self, row: int, _col: int) -> None:
        item = self.recent_table.item(row, 0)
        if not item:
            return
        data = item.data(Qt.ItemDataRole.UserRole)
        if data and data[1] == OperationType.IMPORT:
            self._on_open_import(data[0])
        else:
            self._on_navigate("quotations")

    def _on_alert_double_click(self, item: QListWidgetItem) -> None:
        op_id = item.data(Qt.ItemDataRole.UserRole)
        if op_id:
            self._on_open_import(op_id)
