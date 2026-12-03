"""Unit tests for CommercialSimulator (RF-06, RN-10, RN-11)."""

from __future__ import annotations

from decimal import Decimal

import pytest

from la_materia.domain.commercial import (
    GROSS_PROFIT_DISCLAIMER,
    CommercialScenarioInput,
    CommercialSimulator,
)
from la_materia.shared.exceptions import FinancialCalculationError


def test_reference_commercial_case_rf06() -> None:
    """RF-06 acceptance: cost $1.000, net price $1.250 => margin 20%, markup 25%, profit $250."""
    res = CommercialSimulator.simulate(
        CommercialScenarioInput(
            unit_cost_clp=Decimal("1000"),
            net_sale_price_clp=Decimal("1250"),
            estimated_units=Decimal("100"),
        )
    )
    assert res.gross_profit_unit_clp == Decimal("250.0000")
    assert res.gross_profit_total_clp == Decimal("25000")
    assert res.gross_margin == Decimal("0.200000")
    assert res.markup == Decimal("0.250000")
    assert res.disclaimer == GROSS_PROFIT_DISCLAIMER


def test_suggested_price_for_target_margin_and_markup() -> None:
    res = CommercialSimulator.simulate(
        CommercialScenarioInput(
            unit_cost_clp=Decimal("1000"),
            target_margin=Decimal("0.20"),
            target_markup=Decimal("0.30"),
            estimated_units=Decimal("10"),
        )
    )
    assert res.suggested_price_for_margin_clp == Decimal("1250.0000")
    assert res.suggested_price_for_markup_clp == Decimal("1300.0000")
    # Active price falls back to margin-based suggested price
    assert res.effective_net_sale_price_clp == Decimal("1250.0000")
    assert res.gross_profit_total_clp == Decimal("2500")


def test_zero_denominators_return_none_not_applicable() -> None:
    res_zero_price = CommercialSimulator.simulate(
        CommercialScenarioInput(
            unit_cost_clp=Decimal("1000"),
            net_sale_price_clp=Decimal("0"),
        )
    )
    assert res_zero_price.gross_margin is None
    assert res_zero_price.markup == Decimal("-1.000000")

    res_zero_cost = CommercialSimulator.simulate(
        CommercialScenarioInput(
            unit_cost_clp=Decimal("0"),
            net_sale_price_clp=Decimal("500"),
        )
    )
    assert res_zero_cost.markup is None
    assert res_zero_cost.gross_margin == Decimal("1.000000")


def test_invalid_margin_100_percent_blocked() -> None:
    with pytest.raises(FinancialCalculationError, match="menor a 100%"):
        CommercialSimulator.simulate(
            CommercialScenarioInput(
                unit_cost_clp=Decimal("1000"),
                target_margin=Decimal("1"),
            )
        )
