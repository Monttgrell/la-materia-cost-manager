"""Commercial profitability simulator (RF-06, RN-10, RN-11)."""

from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal

from la_materia.domain.rounding import round_clp, round_proportion, round_unit_cost
from la_materia.shared.exceptions import FinancialCalculationError

GROSS_PROFIT_DISCLAIMER = (
    "Todos los precios son netos de impuestos de venta (sin IVA). "
    "La utilidad bruta estimada no equivale a la utilidad neta empresarial."
)


@dataclass(frozen=True)
class CommercialScenarioInput:
    unit_cost_clp: Decimal
    net_sale_price_clp: Decimal | None = None
    target_margin: Decimal | None = None  # Ratio e.g. Decimal("0.20") => 20%
    target_markup: Decimal | None = None  # Ratio e.g. Decimal("0.25") => 25%
    estimated_units: Decimal = Decimal("1")


@dataclass(frozen=True)
class CommercialScenarioResult:
    unit_cost_clp: Decimal
    effective_net_sale_price_clp: Decimal | None
    suggested_price_for_margin_clp: Decimal | None
    suggested_price_for_markup_clp: Decimal | None
    gross_profit_unit_clp: Decimal | None
    gross_profit_total_clp: Decimal | None
    gross_margin: Decimal | None  # None => "No aplicable"
    markup: Decimal | None  # None => "No aplicable"
    estimated_units: Decimal
    disclaimer: str = GROSS_PROFIT_DISCLAIMER


class CommercialSimulator:
    """Pure commercial pricing and gross margin/markup calculator."""

    @staticmethod
    def simulate(inp: CommercialScenarioInput) -> CommercialScenarioResult:
        if inp.unit_cost_clp < 0:
            raise FinancialCalculationError("El costo unitario no puede ser negativo.")
        if inp.estimated_units < 0:
            raise FinancialCalculationError(
                "Las unidades estimadas de venta no pueden ser negativas."
            )
        if inp.net_sale_price_clp is not None and inp.net_sale_price_clp < 0:
            raise FinancialCalculationError("El precio neto de venta no puede ser negativo.")

        suggested_margin_price: Decimal | None = None
        if inp.target_margin is not None:
            if inp.target_margin >= Decimal("1"):
                raise FinancialCalculationError(
                    "El margen objetivo debe ser estrictamente menor a 100%."
                )
            if inp.target_margin < Decimal("-10"):
                raise FinancialCalculationError("El margen objetivo está fuera de rango válido.")
            suggested_margin_price = round_unit_cost(
                inp.unit_cost_clp / (Decimal("1") - inp.target_margin)
            )

        suggested_markup_price: Decimal | None = None
        if inp.target_markup is not None:
            if inp.target_markup < Decimal("-1"):
                raise FinancialCalculationError("El markup objetivo no puede ser menor a -100%.")
            suggested_markup_price = round_unit_cost(
                inp.unit_cost_clp * (Decimal("1") + inp.target_markup)
            )

        effective_price = inp.net_sale_price_clp
        if effective_price is None:
            effective_price = (
                suggested_margin_price
                if suggested_margin_price is not None
                else suggested_markup_price
            )

        if effective_price is None:
            return CommercialScenarioResult(
                unit_cost_clp=inp.unit_cost_clp,
                effective_net_sale_price_clp=None,
                suggested_price_for_margin_clp=suggested_margin_price,
                suggested_price_for_markup_clp=suggested_markup_price,
                gross_profit_unit_clp=None,
                gross_profit_total_clp=None,
                gross_margin=None,
                markup=None,
                estimated_units=inp.estimated_units,
            )

        gross_profit_unit = round_unit_cost(effective_price - inp.unit_cost_clp)
        gross_profit_total = round_clp(gross_profit_unit * inp.estimated_units)

        # RN-11: require P > 0 for margin, C > 0 for markup; else None ("No aplicable")
        gross_margin = (
            round_proportion(gross_profit_unit / effective_price) if effective_price > 0 else None
        )
        markup = (
            round_proportion(gross_profit_unit / inp.unit_cost_clp)
            if inp.unit_cost_clp > 0
            else None
        )

        return CommercialScenarioResult(
            unit_cost_clp=inp.unit_cost_clp,
            effective_net_sale_price_clp=round_unit_cost(effective_price),
            suggested_price_for_margin_clp=suggested_margin_price,
            suggested_price_for_markup_clp=suggested_markup_price,
            gross_profit_unit_clp=gross_profit_unit,
            gross_profit_total_clp=gross_profit_total,
            gross_margin=gross_margin,
            markup=markup,
            estimated_units=inp.estimated_units,
        )
