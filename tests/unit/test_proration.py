"""Comprehensive unit tests for ProrationEngine (RF-02..RF-05, RN-01..RN-09)."""

from __future__ import annotations

from datetime import date
from decimal import Decimal

import pytest

from la_materia.domain.proration import ExpenseInput, LineInput, ProrationEngine
from la_materia.domain.rounding import allocate_largest_remainder
from la_materia.shared.enums import CostNature, ExpenseCategory, ProrationMethod
from la_materia.shared.exceptions import FinancialCalculationError


def test_reference_financial_case_ers_section_9() -> None:
    """Exact reference case from LM-PRR-ERS v0.1 Section 9."""
    lines = [
        LineInput(
            line_id="L-A",
            product_id="P-A",
            sku="SKU-A",
            product_name="Producto A",
            lot_code="LOTE-A1",
            quantity=Decimal("10"),
            unit_of_measure="unidad",
            unit_price_origin=Decimal("5"),
            currency="USD",
            exchange_rate=Decimal("900"),
            exchange_rate_date=date(2026, 12, 1),
        ),
        LineInput(
            line_id="L-B",
            product_id="P-B",
            sku="SKU-B",
            product_name="Producto B",
            lot_code="LOTE-B1",
            quantity=Decimal("20"),
            unit_of_measure="unidad",
            unit_price_origin=Decimal("10"),
            currency="USD",
            exchange_rate=Decimal("900"),
            exchange_rate_date=date(2026, 12, 1),
        ),
    ]
    expenses = [
        ExpenseInput(
            expense_id="E-1",
            category=ExpenseCategory.FREIGHT,
            description="Flete internacional",
            amount_origin=Decimal("25000"),
            currency="CLP",
            exchange_rate=Decimal("1"),
            include_in_cost=True,
            proration_method=ProrationMethod.VALUE,
        ),
        ExpenseInput(
            expense_id="E-2",
            category=ExpenseCategory.TRANSPORT,
            description="Transporte local",
            amount_origin=Decimal("9000"),
            currency="CLP",
            exchange_rate=Decimal("1"),
            include_in_cost=True,
            proration_method=ProrationMethod.QUANTITY,
        ),
    ]

    result = ProrationEngine.calculate(lines, expenses, cost_nature=CostNature.EFFECTIVE)

    assert result.is_reconciled is True
    assert result.reconciliation_diff_clp == Decimal("0")
    assert result.total_merchandise_clp == Decimal("225000")
    assert result.total_included_expenses_clp == Decimal("34000")
    assert result.total_excluded_expenses_clp == Decimal("0")
    assert result.grand_total_cost_clp == Decimal("259000")

    res_a, res_b = result.line_results
    assert res_a.subtotal_clp == Decimal("45000")
    assert res_a.allocations_by_category[ExpenseCategory.FREIGHT] == Decimal("5000")
    assert res_a.allocations_by_category[ExpenseCategory.TRANSPORT] == Decimal("3000")
    assert res_a.total_cost_clp == Decimal("53000")
    assert res_a.unit_cost_clp == Decimal("5300.0000")

    assert res_b.subtotal_clp == Decimal("180000")
    assert res_b.allocations_by_category[ExpenseCategory.FREIGHT] == Decimal("20000")
    assert res_b.allocations_by_category[ExpenseCategory.TRANSPORT] == Decimal("6000")
    assert res_b.total_cost_clp == Decimal("206000")
    assert res_b.unit_cost_clp == Decimal("10300.0000")


def test_proration_weight_and_volume_with_unit_normalization() -> None:
    """Proration by normalized weight (g vs kg) and volume (l vs m3)."""
    lines = [
        LineInput(
            line_id="L-1",
            product_id="P-1",
            sku="SKU-1",
            product_name="Item 1",
            lot_code="L1",
            quantity=Decimal("10"),
            unit_of_measure="unidad",
            unit_price_origin=Decimal("1000"),
            currency="CLP",
            exchange_rate=Decimal("1"),
            unit_weight=Decimal("500"),  # 500 g = 0.5 kg => total 5 kg (25%)
            weight_unit="g",
            unit_volume=Decimal("100"),  # 100 l = 0.1 m3 => total 1 m3 (25%)
            volume_unit="l",
        ),
        LineInput(
            line_id="L-2",
            product_id="P-2",
            sku="SKU-2",
            product_name="Item 2",
            lot_code="L2",
            quantity=Decimal("15"),
            unit_of_measure="caja",
            unit_price_origin=Decimal("2000"),
            currency="CLP",
            exchange_rate=Decimal("1"),
            unit_weight=Decimal("1"),  # 1 kg => total 15 kg (75%)
            weight_unit="kg",
            unit_volume=Decimal("0.2"),  # 0.2 m3 => total 3 m3 (75%)
            volume_unit="m3",
        ),
    ]
    expenses = [
        ExpenseInput(
            expense_id="E-W",
            category=ExpenseCategory.FREIGHT,
            description="Flete peso",
            amount_origin=Decimal("10000"),
            currency="CLP",
            exchange_rate=Decimal("1"),
            proration_method=ProrationMethod.WEIGHT,
        ),
        ExpenseInput(
            expense_id="E-V",
            category=ExpenseCategory.INSURANCE,
            description="Seguro volumen",
            amount_origin=Decimal("10000"),
            currency="CLP",
            exchange_rate=Decimal("1"),
            proration_method=ProrationMethod.VOLUME,
        ),
    ]

    result = ProrationEngine.calculate(lines, expenses)
    assert result.is_reconciled is True
    assert result.line_results[0].allocations_by_expense["E-W"] == Decimal("2500")
    assert result.line_results[1].allocations_by_expense["E-W"] == Decimal("7500")
    assert result.line_results[0].allocations_by_expense["E-V"] == Decimal("2500")
    assert result.line_results[1].allocations_by_expense["E-V"] == Decimal("7500")


def test_largest_remainder_residual_and_deterministic_tie_break() -> None:
    """1 CLP residual split across 3 equal lines uses deterministic line_id tie-break."""
    alloc = allocate_largest_remainder(
        total=Decimal("100"),
        weights=[
            ("L-3", Decimal("1")),
            ("L-1", Decimal("1")),
            ("L-2", Decimal("1")),
        ],
    )
    assert sum(alloc.values()) == Decimal("100")
    assert alloc == {"L-1": Decimal("34"), "L-2": Decimal("33"), "L-3": Decimal("33")}

    # Two residuals of 1 CLP across 3 equal lines => L-1 and L-2 get +1
    alloc2 = allocate_largest_remainder(
        total=Decimal("101"),
        weights=[
            ("L-3", Decimal("1")),
            ("L-1", Decimal("1")),
            ("L-2", Decimal("1")),
        ],
    )
    assert sum(alloc2.values()) == Decimal("101")
    assert alloc2 == {"L-1": Decimal("34"), "L-2": Decimal("34"), "L-3": Decimal("33")}


def test_multicurrency_excluded_and_restricted_scope_expenses() -> None:
    """Multi-currency lines/expenses, excluded tax visible without adding cost, restricted scope."""
    lines = [
        LineInput(
            line_id="L-1",
            product_id="P-1",
            sku="SKU-1",
            product_name="Prod 1",
            lot_code="B1",
            quantity=Decimal("10"),
            unit_of_measure="unidad",
            unit_price_origin=Decimal("10"),
            currency="USD",
            exchange_rate=Decimal("950"),
            unit_weight=Decimal("2"),
        ),
        LineInput(
            line_id="L-2",
            product_id="P-2",
            sku="SKU-2",
            product_name="Prod 2",
            lot_code="B2",
            quantity=Decimal("5"),
            unit_of_measure="unidad",
            unit_price_origin=Decimal("20"),
            currency="EUR",
            exchange_rate=Decimal("1020"),
            unit_weight=None,  # Missing weight, NOT eligible for weight expense => allowed!
        ),
    ]
    expenses = [
        ExpenseInput(
            expense_id="E-CUSTOMS",
            category=ExpenseCategory.CUSTOMS,
            description="Aduana solo línea 1",
            amount_origin=Decimal("100"),
            currency="USD",
            exchange_rate=Decimal("950"),
            include_in_cost=True,
            proration_method=ProrationMethod.WEIGHT,
            eligible_line_ids=("L-1",),
        ),
        ExpenseInput(
            expense_id="E-IVA",
            category=ExpenseCategory.TAXES,
            description="IVA importación (recuperable)",
            amount_origin=Decimal("37430"),
            currency="CLP",
            exchange_rate=Decimal("1"),
            include_in_cost=False,
            proration_method=ProrationMethod.VALUE,
        ),
    ]

    result = ProrationEngine.calculate(lines, expenses)
    assert result.is_reconciled is True
    assert result.total_merchandise_clp == Decimal("197000")  # 95.000 + 102.000
    assert result.total_included_expenses_clp == Decimal("95000")
    assert result.total_excluded_expenses_clp == Decimal("37430")
    assert result.grand_total_cost_clp == Decimal("292000")

    r1, r2 = result.line_results
    assert r1.total_allocated_expenses_clp == Decimal("95000")
    assert r2.total_allocated_expenses_clp == Decimal("0")
    assert r2.total_cost_clp == Decimal("102000")


def test_multiple_lots_sku_weighted_consolidation_and_unit_warning() -> None:
    """Multiple lots of same SKU aggregate with weighted average; incompatible units warn."""
    lines = [
        LineInput(
            line_id="L-1",
            product_id="P-1",
            sku="SKU-X",
            product_name="Prod X",
            lot_code="LOTE-1",
            quantity=Decimal("10"),
            unit_of_measure="unidad",
            unit_price_origin=Decimal("1000"),
            currency="CLP",
            exchange_rate=Decimal("1"),
        ),
        LineInput(
            line_id="L-2",
            product_id="P-1",
            sku="SKU-X",
            product_name="Prod X",
            lot_code="LOTE-2",
            quantity=Decimal("30"),
            unit_of_measure="unidades",  # Alias compatible with unidad
            unit_price_origin=Decimal("2000"),
            currency="CLP",
            exchange_rate=Decimal("1"),
        ),
    ]
    res = ProrationEngine.calculate(lines, [])
    assert len(res.sku_summaries) == 1
    assert res.sku_warnings == []
    sku_sum = res.sku_summaries[0]
    assert sku_sum.total_quantity == Decimal("40")
    assert sku_sum.total_cost_clp == Decimal("70000")
    assert sku_sum.weighted_unit_cost_clp == Decimal("1750.0000")

    # Incompatible units for same SKU emit warning and keep separate summaries
    lines_mixed = [
        lines[0],
        LineInput(
            line_id="L-3",
            product_id="P-1",
            sku="SKU-X",
            product_name="Prod X",
            lot_code="LOTE-3",
            quantity=Decimal("2"),
            unit_of_measure="caja",
            unit_price_origin=Decimal("10000"),
            currency="CLP",
            exchange_rate=Decimal("1"),
        ),
    ]
    res_mixed = ProrationEngine.calculate(lines_mixed, [])
    assert len(res_mixed.sku_summaries) == 2
    assert len(res_mixed.sku_warnings) == 1
    assert res_mixed.sku_warnings[0].code == "SKU_INCOMPATIBLE_UNITS"


@pytest.mark.parametrize(
    ("case", "lines", "expenses", "expected_substr"),
    [
        (
            "missing_weight_on_eligible",
            [
                LineInput(
                    "L1",
                    "P1",
                    "A",
                    "A",
                    "B1",
                    Decimal("5"),
                    "unidad",
                    Decimal("100"),
                    "CLP",
                    Decimal("1"),
                    unit_weight=None,
                ),
            ],
            [
                ExpenseInput(
                    "E1",
                    ExpenseCategory.FREIGHT,
                    "Flete",
                    Decimal("1000"),
                    "CLP",
                    Decimal("1"),
                    proration_method=ProrationMethod.WEIGHT,
                ),
            ],
            "falta peso unitario",
        ),
        (
            "missing_volume_on_eligible",
            [
                LineInput(
                    "L1",
                    "P1",
                    "A",
                    "A",
                    "B1",
                    Decimal("5"),
                    "unidad",
                    Decimal("100"),
                    "CLP",
                    Decimal("1"),
                    unit_volume=None,
                ),
            ],
            [
                ExpenseInput(
                    "E1",
                    ExpenseCategory.FREIGHT,
                    "Flete",
                    Decimal("1000"),
                    "CLP",
                    Decimal("1"),
                    proration_method=ProrationMethod.VOLUME,
                ),
            ],
            "falta volumen unitario",
        ),
        (
            "zero_denominator_value",
            [
                LineInput(
                    "L1",
                    "P1",
                    "A",
                    "A",
                    "B1",
                    Decimal("5"),
                    "unidad",
                    Decimal("0"),
                    "CLP",
                    Decimal("1"),
                ),
            ],
            [
                ExpenseInput(
                    "E1",
                    ExpenseCategory.FREIGHT,
                    "Flete",
                    Decimal("1000"),
                    "CLP",
                    Decimal("1"),
                    proration_method=ProrationMethod.VALUE,
                ),
            ],
            "Denominador igual a cero",
        ),
        (
            "incompatible_quantity_units",
            [
                LineInput(
                    "L1",
                    "P1",
                    "A",
                    "A",
                    "B1",
                    Decimal("5"),
                    "unidad",
                    Decimal("100"),
                    "CLP",
                    Decimal("1"),
                ),
                LineInput(
                    "L2",
                    "P2",
                    "B",
                    "B",
                    "B2",
                    Decimal("2"),
                    "caja",
                    Decimal("100"),
                    "CLP",
                    Decimal("1"),
                ),
            ],
            [
                ExpenseInput(
                    "E1",
                    ExpenseCategory.TRANSPORT,
                    "Transp",
                    Decimal("1000"),
                    "CLP",
                    Decimal("1"),
                    proration_method=ProrationMethod.QUANTITY,
                ),
            ],
            "unidades incompatibles",
        ),
        (
            "zero_exchange_rate_usd",
            [
                LineInput(
                    "L1",
                    "P1",
                    "A",
                    "A",
                    "B1",
                    Decimal("5"),
                    "unidad",
                    Decimal("10"),
                    "USD",
                    Decimal("0"),
                ),
            ],
            [],
            "Tipo de cambio inválido",
        ),
        (
            "clp_rate_not_one",
            [
                LineInput(
                    "L1",
                    "P1",
                    "A",
                    "A",
                    "B1",
                    Decimal("5"),
                    "unidad",
                    Decimal("10"),
                    "CLP",
                    Decimal("2"),
                ),
            ],
            [],
            "debe ser exactamente 1",
        ),
        (
            "non_positive_quantity",
            [
                LineInput(
                    "L1",
                    "P1",
                    "A",
                    "A",
                    "B1",
                    Decimal("0"),
                    "unidad",
                    Decimal("10"),
                    "CLP",
                    Decimal("1"),
                ),
            ],
            [],
            "debe ser positiva",
        ),
        (
            "negative_expense",
            [
                LineInput(
                    "L1",
                    "P1",
                    "A",
                    "A",
                    "B1",
                    Decimal("5"),
                    "unidad",
                    Decimal("10"),
                    "CLP",
                    Decimal("1"),
                ),
            ],
            [
                ExpenseInput(
                    "E1", ExpenseCategory.OTHER, "Descuento", Decimal("-100"), "CLP", Decimal("1")
                ),
            ],
            "no puede ser negativo",
        ),
    ],
)
def test_proration_validation_errors(
    case: str,
    lines: list[LineInput],
    expenses: list[ExpenseInput],
    expected_substr: str,
) -> None:
    with pytest.raises(FinancialCalculationError, match=expected_substr):
        ProrationEngine.calculate(lines, expenses)
