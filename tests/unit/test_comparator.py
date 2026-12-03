"""Unit tests for QuotationComparator (RF-07, M08)."""

from __future__ import annotations

from datetime import date
from decimal import Decimal

from la_materia.domain.comparator import QuotationAlternativeInput, QuotationComparator
from la_materia.domain.proration import ExpenseInput, LineInput
from la_materia.shared.enums import CostNature, ExpenseCategory, ProrationMethod


def test_compare_two_alternatives_with_quantity_and_currency_warnings() -> None:
    """RF-07 acceptance: normalized CLP comparison + warning on 100 vs 200 units."""
    alt1 = QuotationAlternativeInput(
        alternative_id="Q-1",
        name="Proveedor China USD",
        supplier_name="Shenzhen Co",
        currency="USD",
        valid_until=date(2026, 12, 31),
        lines=[
            LineInput(
                line_id="Q1-L1",
                product_id="P1",
                sku="SKU-100",
                product_name="Botella Térmica",
                lot_code="COT-1",
                quantity=Decimal("100"),
                unit_of_measure="unidad",
                unit_price_origin=Decimal("5"),
                currency="USD",
                exchange_rate=Decimal("900"),
            )
        ],
        expenses=[
            ExpenseInput(
                expense_id="Q1-E1",
                category=ExpenseCategory.FREIGHT,
                description="Flete estimado",
                amount_origin=Decimal("50000"),
                currency="CLP",
                exchange_rate=Decimal("1"),
                proration_method=ProrationMethod.VALUE,
            )
        ],
    )
    alt2 = QuotationAlternativeInput(
        alternative_id="Q-2",
        name="Proveedor Europa EUR",
        supplier_name="Madrid Imports",
        currency="EUR",
        valid_until=date(2026, 12, 20),
        lines=[
            LineInput(
                line_id="Q2-L1",
                product_id="P1",
                sku="SKU-100",
                product_name="Botella Térmica",
                lot_code="COT-2",
                quantity=Decimal("200"),
                unit_of_measure="unidad",
                unit_price_origin=Decimal("4"),
                currency="EUR",
                exchange_rate=Decimal("1000"),
            )
        ],
        expenses=[
            ExpenseInput(
                expense_id="Q2-E1",
                category=ExpenseCategory.FREIGHT,
                description="Flete estimado",
                amount_origin=Decimal("100000"),
                currency="CLP",
                exchange_rate=Decimal("1"),
                proration_method=ProrationMethod.VALUE,
            )
        ],
    )

    comp = QuotationComparator.compare("Campaña Verano", [alt1, alt2])

    assert len(comp.alternatives) == 2
    assert all(a.proration_result.cost_nature == CostNature.ESTIMATED for a in comp.alternatives)

    # Alt 1 total = 450.000 + 50.000 = 500.000 (unit = 5.000)
    # Alt 2 total = 800.000 + 100.000 = 900.000 (unit = 4.500)
    s1, s2 = comp.alternatives
    assert s1.grand_total_cost_clp == Decimal("500000")
    assert s1.rank == 1
    assert s2.grand_total_cost_clp == Decimal("900000")
    assert s2.diff_vs_best_clp == Decimal("400000")
    assert s2.rank == 2

    assert len(comp.sku_rows) == 1
    row = comp.sku_rows[0]
    assert row.has_quantity_mismatch is True
    assert row.has_unit_mismatch is False
    assert row.best_alternative_id == "Q-2"  # Lower unit cost ($4.500 vs $5.000)

    warning_codes = {w.code for w in comp.warnings}
    assert "QUANTITY_MISMATCH" in warning_codes
    assert "MIXED_ORIGIN_CURRENCIES" in warning_codes
