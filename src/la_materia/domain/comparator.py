"""Quotation comparison engine (RF-07, M08)."""

from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass, field
from datetime import date
from decimal import Decimal

from la_materia.domain.proration import (
    ExpenseInput,
    LineInput,
    ProrationEngine,
    ProrationResult,
)
from la_materia.domain.rounding import round_proportion, round_unit_cost
from la_materia.domain.units import canonical_unit
from la_materia.shared.enums import CostNature
from la_materia.shared.exceptions import FinancialCalculationError, OperationWarning


@dataclass(frozen=True)
class QuotationAlternativeInput:
    alternative_id: str
    name: str
    supplier_name: str
    currency: str
    valid_until: date | None
    lines: list[LineInput]
    expenses: list[ExpenseInput]


@dataclass(frozen=True)
class AlternativeSummary:
    alternative_id: str
    name: str
    supplier_name: str
    currency: str
    valid_until: date | None
    total_merchandise_clp: Decimal
    total_included_expenses_clp: Decimal
    total_excluded_expenses_clp: Decimal
    grand_total_cost_clp: Decimal
    diff_vs_best_clp: Decimal
    diff_vs_best_pct: Decimal | None
    rank: int
    proration_result: ProrationResult


@dataclass(frozen=True)
class SkuAlternativeEntry:
    alternative_id: str
    alternative_name: str
    quantity: Decimal
    unit_of_measure: str
    unit_cost_clp: Decimal
    total_cost_clp: Decimal
    diff_unit_vs_best_clp: Decimal
    diff_unit_vs_best_pct: Decimal | None


@dataclass(frozen=True)
class SkuComparisonRow:
    sku: str
    product_name: str
    entries: list[SkuAlternativeEntry]
    best_alternative_id: str | None
    has_quantity_mismatch: bool
    has_unit_mismatch: bool


@dataclass(frozen=True)
class QuotationComparisonResult:
    group_name: str
    alternatives: list[AlternativeSummary]
    sku_rows: list[SkuComparisonRow]
    warnings: list[OperationWarning] = field(default_factory=list)


class QuotationComparator:
    """Compare multiple quotation alternatives reusing ProrationEngine (estimated costs only)."""

    @staticmethod
    def compare(
        group_name: str,
        alternatives: list[QuotationAlternativeInput],
    ) -> QuotationComparisonResult:
        if not alternatives:
            raise FinancialCalculationError(
                "Debe incluir al menos una alternativa de cotización para comparar."
            )

        calculated: list[tuple[QuotationAlternativeInput, ProrationResult]] = []
        for alt in alternatives:
            res = ProrationEngine.calculate(
                lines=alt.lines,
                expenses=alt.expenses,
                cost_nature=CostNature.ESTIMATED,
            )
            calculated.append((alt, res))

        warnings: list[OperationWarning] = []

        # Warn if original currencies differ (all normalized to CLP)
        currencies = {alt.currency.strip().upper() for alt, _ in calculated}
        if len(currencies) > 1:
            warnings.append(
                OperationWarning(
                    code="MIXED_ORIGIN_CURRENCIES",
                    message=(
                        "Las cotizaciones provienen de distintas monedas de origen "
                        f"({', '.join(sorted(currencies))}); todos los costos "
                        "se normalizaron a CLP."
                    ),
                )
            )

        # Rank alternatives by lowest grand_total_cost_clp
        sorted_totals = sorted(
            calculated, key=lambda pair: (pair[1].grand_total_cost_clp, pair[0].alternative_id)
        )
        best_total = sorted_totals[0][1].grand_total_cost_clp
        rank_map = {pair[0].alternative_id: idx + 1 for idx, pair in enumerate(sorted_totals)}

        alt_summaries: list[AlternativeSummary] = []
        for alt, res in calculated:
            diff_clp = res.grand_total_cost_clp - best_total
            diff_pct = round_proportion(diff_clp / best_total) if best_total > 0 else None
            alt_summaries.append(
                AlternativeSummary(
                    alternative_id=alt.alternative_id,
                    name=alt.name,
                    supplier_name=alt.supplier_name,
                    currency=alt.currency.strip().upper(),
                    valid_until=alt.valid_until,
                    total_merchandise_clp=res.total_merchandise_clp,
                    total_included_expenses_clp=res.total_included_expenses_clp,
                    total_excluded_expenses_clp=res.total_excluded_expenses_clp,
                    grand_total_cost_clp=res.grand_total_cost_clp,
                    diff_vs_best_clp=diff_clp,
                    diff_vs_best_pct=diff_pct,
                    rank=rank_map[alt.alternative_id],
                    proration_result=res,
                )
            )

        # Check product set differences across alternatives
        all_skus: set[str] = set()
        alt_skus: dict[str, set[str]] = {}
        sku_entries_raw: dict[
            str, list[tuple[QuotationAlternativeInput, str, Decimal, str, Decimal, Decimal]]
        ] = defaultdict(list)
        sku_names: dict[str, str] = {}

        for alt, res in calculated:
            present = set()
            for sku_sum in res.sku_summaries:
                present.add(sku_sum.sku)
                all_skus.add(sku_sum.sku)
                sku_names.setdefault(sku_sum.sku, sku_sum.product_name)
                sku_entries_raw[sku_sum.sku].append(
                    (
                        alt,
                        sku_sum.product_name,
                        sku_sum.total_quantity,
                        canonical_unit(sku_sum.unit_of_measure),
                        sku_sum.weighted_unit_cost_clp,
                        sku_sum.total_cost_clp,
                    )
                )
            alt_skus[alt.alternative_id] = present

        if len(alternatives) > 1:
            missing_any = [
                alt.name for alt, _ in calculated if alt_skus[alt.alternative_id] != all_skus
            ]
            if missing_any:
                warnings.append(
                    OperationWarning(
                        code="SKU_SET_MISMATCH",
                        message=(
                            "Las cotizaciones no contienen exactamente los mismos productos/SKU; "
                            f"revise las diferencias en: {', '.join(missing_any)}."
                        ),
                    )
                )

        sku_rows: list[SkuComparisonRow] = []
        for sku in sorted(all_skus):
            raw_list = sku_entries_raw[sku]
            quantities = {item[2] for item in raw_list}
            units = {item[3] for item in raw_list}
            qty_mismatch = len(quantities) > 1
            unit_mismatch = len(units) > 1

            if unit_mismatch:
                warnings.append(
                    OperationWarning(
                        code="UNIT_MISMATCH",
                        message=(
                            f"El SKU '{sku}' tiene unidades no comparables entre cotizaciones "
                            f"({', '.join(sorted(units))})."
                        ),
                        details={"sku": sku},
                    )
                )
            if qty_mismatch:
                qty_str = ", ".join(str(q) for q in sorted(quantities))
                warnings.append(
                    OperationWarning(
                        code="QUANTITY_MISMATCH",
                        message=(
                            f"El SKU '{sku}' compara cantidades distintas entre cotizaciones "
                            f"({qty_str})."
                        ),
                        details={"sku": sku},
                    )
                )

            best_unit_cost: Decimal | None = None
            best_alt_id: str | None = None
            if not unit_mismatch and raw_list:
                best_item = min(raw_list, key=lambda x: (x[4], x[0].alternative_id))
                best_unit_cost = best_item[4]
                best_alt_id = best_item[0].alternative_id

            entries: list[SkuAlternativeEntry] = []
            for alt, _pname, qty, unit, unit_cost, tot_cost in raw_list:
                if best_unit_cost is not None:
                    diff_u = round_unit_cost(unit_cost - best_unit_cost)
                    diff_u_pct = (
                        round_proportion(diff_u / best_unit_cost) if best_unit_cost > 0 else None
                    )
                else:
                    diff_u = Decimal("0")
                    diff_u_pct = None
                entries.append(
                    SkuAlternativeEntry(
                        alternative_id=alt.alternative_id,
                        alternative_name=alt.name,
                        quantity=qty,
                        unit_of_measure=unit,
                        unit_cost_clp=unit_cost,
                        total_cost_clp=tot_cost,
                        diff_unit_vs_best_clp=diff_u,
                        diff_unit_vs_best_pct=diff_u_pct,
                    )
                )

            sku_rows.append(
                SkuComparisonRow(
                    sku=sku,
                    product_name=sku_names[sku],
                    entries=entries,
                    best_alternative_id=best_alt_id,
                    has_quantity_mismatch=qty_mismatch,
                    has_unit_mismatch=unit_mismatch,
                )
            )

        return QuotationComparisonResult(
            group_name=group_name,
            alternatives=alt_summaries,
            sku_rows=sku_rows,
            warnings=warnings,
        )
