"""Pure import cost proration engine (RF-02..RF-05, RN-01..RN-09).

Independent of SQLite, SQLAlchemy, OpenPyXL, and PySide6.
"""

from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass, field
from datetime import date
from decimal import Decimal

from la_materia import ALGORITHM_VERSION
from la_materia.domain.rounding import (
    CLP_QUANTUM,
    allocate_largest_remainder,
    round_clp,
    round_proportion,
    round_unit_cost,
)
from la_materia.domain.units import (
    canonical_unit,
    normalize_volume_to_m3,
    normalize_weight_to_kg,
)
from la_materia.shared.enums import CostNature, ExpenseCategory, ProrationMethod
from la_materia.shared.exceptions import FinancialCalculationError, OperationWarning

BASE_CURRENCY = "CLP"


@dataclass(frozen=True)
class LineInput:
    line_id: str
    product_id: str
    sku: str
    product_name: str
    lot_code: str
    quantity: Decimal
    unit_of_measure: str
    unit_price_origin: Decimal
    currency: str
    exchange_rate: Decimal
    exchange_rate_date: date | None = None
    unit_weight: Decimal | None = None
    weight_unit: str = "kg"
    unit_volume: Decimal | None = None
    volume_unit: str = "m3"


@dataclass(frozen=True)
class ExpenseInput:
    expense_id: str
    category: ExpenseCategory
    description: str
    amount_origin: Decimal
    currency: str
    exchange_rate: Decimal
    exchange_rate_date: date | None = None
    document_ref: str = ""
    include_in_cost: bool = True
    proration_method: ProrationMethod = ProrationMethod.VALUE
    eligible_line_ids: tuple[str, ...] | None = None  # None => all lines eligible


@dataclass(frozen=True)
class AllocationDetail:
    expense_id: str
    category: ExpenseCategory
    line_id: str
    eligible: bool
    base_value: Decimal
    proportion: Decimal
    allocated_clp: Decimal


@dataclass(frozen=True)
class ExpenseCalculationResult:
    expense_id: str
    category: ExpenseCategory
    description: str
    amount_origin: Decimal
    currency: str
    exchange_rate: Decimal
    converted_clp: Decimal
    include_in_cost: bool
    proration_method: ProrationMethod
    eligible_line_ids: tuple[str, ...]
    total_base: Decimal
    total_allocated_clp: Decimal
    reconciliation_diff_clp: Decimal
    allocations: list[AllocationDetail] = field(default_factory=list)


@dataclass(frozen=True)
class LineCalculationResult:
    line_id: str
    product_id: str
    sku: str
    product_name: str
    lot_code: str
    quantity: Decimal
    unit_of_measure: str
    currency: str
    exchange_rate: Decimal
    unit_price_origin: Decimal
    subtotal_origin: Decimal
    subtotal_clp: Decimal
    allocations_by_category: dict[ExpenseCategory, Decimal]
    allocations_by_expense: dict[str, Decimal]
    total_allocated_expenses_clp: Decimal
    total_cost_clp: Decimal
    unit_cost_clp: Decimal


@dataclass(frozen=True)
class SkuSummaryResult:
    sku: str
    product_name: str
    unit_of_measure: str
    line_count: int
    total_quantity: Decimal
    total_merchandise_clp: Decimal
    total_allocated_expenses_clp: Decimal
    total_cost_clp: Decimal
    weighted_unit_cost_clp: Decimal


@dataclass(frozen=True)
class ProrationResult:
    algorithm_version: str
    cost_nature: CostNature
    line_results: list[LineCalculationResult]
    expense_results: list[ExpenseCalculationResult]
    sku_summaries: list[SkuSummaryResult]
    sku_warnings: list[OperationWarning]
    total_merchandise_clp: Decimal
    total_included_expenses_clp: Decimal
    total_excluded_expenses_clp: Decimal
    grand_total_cost_clp: Decimal
    reconciliation_diff_clp: Decimal
    is_reconciled: bool


def _validate_currency_and_rate(currency: str, exchange_rate: Decimal, context: str) -> str:
    code = (currency or "").strip().upper()
    if len(code) < 3:
        raise FinancialCalculationError(
            f"Moneda inválida en {context}: '{currency}'. Use código ISO (p. ej. CLP, USD, EUR)."
        )
    if exchange_rate is None or exchange_rate <= 0:
        raise FinancialCalculationError(
            f"Tipo de cambio inválido en {context} ({code}): debe ser mayor que cero."
        )
    if code == BASE_CURRENCY and exchange_rate != Decimal("1"):
        raise FinancialCalculationError(
            f"Para moneda base CLP en {context}, el tipo de cambio debe ser exactamente 1."
        )
    return code


class ProrationEngine:
    """Stateless, deterministic import cost proration calculator."""

    @staticmethod
    def calculate(
        lines: list[LineInput],
        expenses: list[ExpenseInput],
        cost_nature: CostNature = CostNature.EFFECTIVE,
    ) -> ProrationResult:
        if not lines:
            raise FinancialCalculationError(
                "La operación debe tener al menos una línea de producto para calcular."
            )

        # 1. Validate lines and compute origin/CLP subtotals (RN-01, RN-09)
        line_map: dict[str, LineInput] = {}
        line_canonical_units: dict[str, str] = {}
        line_subtotals_origin: dict[str, Decimal] = {}
        line_subtotals_clp: dict[str, Decimal] = {}
        line_weights_kg: dict[str, Decimal | None] = {}
        line_volumes_m3: dict[str, Decimal | None] = {}

        for line in lines:
            if not line.line_id or not line.line_id.strip():
                raise FinancialCalculationError("Toda línea debe tener un identificador válido.")
            if line.line_id in line_map:
                raise FinancialCalculationError(
                    f"Identificador de línea duplicado: '{line.line_id}'."
                )
            if line.quantity <= 0:
                raise FinancialCalculationError(
                    f"La cantidad en línea '{line.sku}' (lote {line.lot_code}) debe ser positiva."
                )
            if line.unit_price_origin < 0:
                raise FinancialCalculationError(
                    f"El precio unitario en línea '{line.sku}' (lote {line.lot_code}) "
                    "no puede ser negativo."
                )
            _validate_currency_and_rate(
                line.currency,
                line.exchange_rate,
                f"línea '{line.sku}' (lote {line.lot_code})",
            )
            c_unit = canonical_unit(line.unit_of_measure)
            line_canonical_units[line.line_id] = c_unit

            w_kg: Decimal | None = None
            if line.unit_weight is not None:
                w_kg = normalize_weight_to_kg(line.unit_weight, line.weight_unit)
            line_weights_kg[line.line_id] = w_kg

            v_m3: Decimal | None = None
            if line.unit_volume is not None:
                v_m3 = normalize_volume_to_m3(line.unit_volume, line.volume_unit)
            line_volumes_m3[line.line_id] = v_m3

            subtotal_origin = line.quantity * line.unit_price_origin
            subtotal_clp = round_clp(subtotal_origin * line.exchange_rate)

            line_map[line.line_id] = line
            line_subtotals_origin[line.line_id] = subtotal_origin
            line_subtotals_clp[line.line_id] = subtotal_clp

        # 2. Validate & prorate expenses (RN-02, RN-03, RN-04, RN-06, RN-07, RN-08)
        seen_expense_ids: set[str] = set()
        expense_results: list[ExpenseCalculationResult] = []
        line_alloc_by_category: dict[str, dict[ExpenseCategory, Decimal]] = {
            lid: defaultdict(lambda: Decimal("0")) for lid in line_map
        }
        line_alloc_by_expense: dict[str, dict[str, Decimal]] = {lid: {} for lid in line_map}

        total_included_expenses_clp = Decimal("0")
        total_excluded_expenses_clp = Decimal("0")

        for exp in expenses:
            if not exp.expense_id or not exp.expense_id.strip():
                raise FinancialCalculationError("Todo gasto debe tener un identificador válido.")
            if exp.expense_id in seen_expense_ids:
                raise FinancialCalculationError(
                    f"Identificador de gasto duplicado: '{exp.expense_id}'."
                )
            seen_expense_ids.add(exp.expense_id)

            if exp.amount_origin < 0:
                raise FinancialCalculationError(
                    f"El monto del gasto '{exp.description}' no puede ser negativo."
                )
            exp_currency = _validate_currency_and_rate(
                exp.currency,
                exp.exchange_rate,
                f"gasto '{exp.description}'",
            )
            converted_clp = round_clp(exp.amount_origin * exp.exchange_rate)

            if exp.eligible_line_ids is None:
                eligible_ids = tuple(line.line_id for line in lines)
            else:
                if len(exp.eligible_line_ids) == 0:
                    raise FinancialCalculationError(
                        f"El gasto '{exp.description}' no tiene líneas elegibles seleccionadas."
                    )
                unknown = [lid for lid in exp.eligible_line_ids if lid not in line_map]
                if unknown:
                    raise FinancialCalculationError(
                        f"El gasto '{exp.description}' referencia líneas inexistentes: {unknown}."
                    )
                # Preserve deterministic unique order matching input lines
                eligible_set = set(exp.eligible_line_ids)
                eligible_ids = tuple(line.line_id for line in lines if line.line_id in eligible_set)

            if not exp.include_in_cost:
                total_excluded_expenses_clp += converted_clp
                expense_results.append(
                    ExpenseCalculationResult(
                        expense_id=exp.expense_id,
                        category=exp.category,
                        description=exp.description,
                        amount_origin=exp.amount_origin,
                        currency=exp_currency,
                        exchange_rate=exp.exchange_rate,
                        converted_clp=converted_clp,
                        include_in_cost=False,
                        proration_method=exp.proration_method,
                        eligible_line_ids=eligible_ids,
                        total_base=Decimal("0"),
                        total_allocated_clp=Decimal("0"),
                        reconciliation_diff_clp=Decimal("0"),
                        allocations=[],
                    )
                )
                continue

            total_included_expenses_clp += converted_clp

            # Build bases for eligible lines according to proration method
            bases: list[tuple[str, Decimal]] = []
            if exp.proration_method == ProrationMethod.VALUE:
                for lid in eligible_ids:
                    bases.append((lid, line_subtotals_clp[lid]))

            elif exp.proration_method == ProrationMethod.QUANTITY:
                units_present = {line_canonical_units[lid] for lid in eligible_ids}
                if len(units_present) > 1:
                    raise FinancialCalculationError(
                        f"No se puede prorratear el gasto '{exp.description}' por cantidad: "
                        f"las líneas elegibles tienen unidades incompatibles "
                        f"({', '.join(sorted(units_present))})."
                    )
                for lid in eligible_ids:
                    bases.append((lid, line_map[lid].quantity))

            elif exp.proration_method == ProrationMethod.WEIGHT:
                missing_skus = [
                    f"{line_map[lid].sku} (lote {line_map[lid].lot_code})"
                    for lid in eligible_ids
                    if line_weights_kg[lid] is None
                ]
                if missing_skus:
                    raise FinancialCalculationError(
                        f"No se puede prorratear el gasto '{exp.description}' por peso: "
                        f"falta peso unitario en {', '.join(missing_skus)}."
                    )
                for lid in eligible_ids:
                    w_kg = line_weights_kg[lid]
                    assert w_kg is not None
                    bases.append((lid, line_map[lid].quantity * w_kg))

            elif exp.proration_method == ProrationMethod.VOLUME:
                missing_skus = [
                    f"{line_map[lid].sku} (lote {line_map[lid].lot_code})"
                    for lid in eligible_ids
                    if line_volumes_m3[lid] is None
                ]
                if missing_skus:
                    raise FinancialCalculationError(
                        f"No se puede prorratear el gasto '{exp.description}' por volumen: "
                        f"falta volumen unitario en {', '.join(missing_skus)}."
                    )
                for lid in eligible_ids:
                    v_m3 = line_volumes_m3[lid]
                    assert v_m3 is not None
                    bases.append((lid, line_map[lid].quantity * v_m3))
            else:
                raise FinancialCalculationError(
                    f"Método de prorrateo desconocido: '{exp.proration_method}'."
                )

            total_base = sum((b for _, b in bases), Decimal("0"))
            if total_base <= 0:
                raise FinancialCalculationError(
                    f"Denominador igual a cero para el gasto '{exp.description}' "
                    f"(método {exp.proration_method.value}). Verifique las bases de las líneas."
                )

            allocated_map = allocate_largest_remainder(
                total=converted_clp,
                weights=bases,
                quantum=CLP_QUANTUM,
            )

            base_lookup = dict(bases)
            eligible_set = set(eligible_ids)
            alloc_details: list[AllocationDetail] = []
            for line in lines:
                lid = line.line_id
                if lid in eligible_set:
                    b_val = base_lookup[lid]
                    prop = round_proportion(b_val / total_base)
                    alloc_clp = allocated_map[lid]
                    line_alloc_by_category[lid][exp.category] += alloc_clp
                    line_alloc_by_expense[lid][exp.expense_id] = alloc_clp
                    alloc_details.append(
                        AllocationDetail(
                            expense_id=exp.expense_id,
                            category=exp.category,
                            line_id=lid,
                            eligible=True,
                            base_value=b_val,
                            proportion=prop,
                            allocated_clp=alloc_clp,
                        )
                    )
                else:
                    line_alloc_by_expense[lid][exp.expense_id] = Decimal("0")
                    alloc_details.append(
                        AllocationDetail(
                            expense_id=exp.expense_id,
                            category=exp.category,
                            line_id=lid,
                            eligible=False,
                            base_value=Decimal("0"),
                            proportion=Decimal("0"),
                            allocated_clp=Decimal("0"),
                        )
                    )

            total_allocated_for_exp = sum(allocated_map.values(), Decimal("0"))
            exp_diff = converted_clp - total_allocated_for_exp

            expense_results.append(
                ExpenseCalculationResult(
                    expense_id=exp.expense_id,
                    category=exp.category,
                    description=exp.description,
                    amount_origin=exp.amount_origin,
                    currency=exp_currency,
                    exchange_rate=exp.exchange_rate,
                    converted_clp=converted_clp,
                    include_in_cost=True,
                    proration_method=exp.proration_method,
                    eligible_line_ids=eligible_ids,
                    total_base=total_base,
                    total_allocated_clp=total_allocated_for_exp,
                    reconciliation_diff_clp=exp_diff,
                    allocations=alloc_details,
                )
            )

        # 3. Assemble per-line totals and unit costs (RN-05)
        line_results: list[LineCalculationResult] = []
        total_merchandise_clp = Decimal("0")
        grand_total_cost_clp = Decimal("0")

        for line in lines:
            lid = line.line_id
            sub_clp = line_subtotals_clp[lid]
            cat_allocs = dict(line_alloc_by_category[lid])
            exp_allocs = dict(line_alloc_by_expense[lid])
            total_exp_for_line = sum(cat_allocs.values(), Decimal("0"))
            total_cost = sub_clp + total_exp_for_line
            unit_cost = round_unit_cost(total_cost / line.quantity)

            total_merchandise_clp += sub_clp
            grand_total_cost_clp += total_cost

            line_results.append(
                LineCalculationResult(
                    line_id=lid,
                    product_id=line.product_id,
                    sku=line.sku,
                    product_name=line.product_name,
                    lot_code=line.lot_code,
                    quantity=line.quantity,
                    unit_of_measure=line.unit_of_measure,
                    currency=line.currency.strip().upper(),
                    exchange_rate=line.exchange_rate,
                    unit_price_origin=line.unit_price_origin,
                    subtotal_origin=line_subtotals_origin[lid],
                    subtotal_clp=sub_clp,
                    allocations_by_category=cat_allocs,
                    allocations_by_expense=exp_allocs,
                    total_allocated_expenses_clp=total_exp_for_line,
                    total_cost_clp=total_cost,
                    unit_cost_clp=unit_cost,
                )
            )

        # 4. Aggregate consolidated cost by SKU (only compatible units) (RF-05, RN-05)
        sku_units: dict[str, set[str]] = defaultdict(set)
        grouped: dict[tuple[str, str], list[LineCalculationResult]] = defaultdict(list)
        for lr in line_results:
            c_unit = line_canonical_units[lr.line_id]
            sku_units[lr.sku].add(c_unit)
            grouped[(lr.sku, c_unit)].append(lr)

        sku_warnings: list[OperationWarning] = []
        for sku, units_set in sorted(sku_units.items()):
            if len(units_set) > 1:
                sku_warnings.append(
                    OperationWarning(
                        code="SKU_INCOMPATIBLE_UNITS",
                        message=(
                            f"El SKU '{sku}' tiene líneas con unidades incompatibles "
                            f"({', '.join(sorted(units_set))}); se consolidó por separado "
                            "por unidad de medida."
                        ),
                        details={"sku": sku, "units": ",".join(sorted(units_set))},
                    )
                )

        sku_summaries: list[SkuSummaryResult] = []
        for (sku, c_unit), grp_lines in sorted(grouped.items()):
            tot_qty = sum((x.quantity for x in grp_lines), Decimal("0"))
            tot_merch = sum((x.subtotal_clp for x in grp_lines), Decimal("0"))
            tot_exp = sum((x.total_allocated_expenses_clp for x in grp_lines), Decimal("0"))
            tot_cost = sum((x.total_cost_clp for x in grp_lines), Decimal("0"))
            weighted_unit = round_unit_cost(tot_cost / tot_qty)
            sku_summaries.append(
                SkuSummaryResult(
                    sku=sku,
                    product_name=grp_lines[0].product_name,
                    unit_of_measure=c_unit,
                    line_count=len(grp_lines),
                    total_quantity=tot_qty,
                    total_merchandise_clp=tot_merch,
                    total_allocated_expenses_clp=tot_exp,
                    total_cost_clp=tot_cost,
                    weighted_unit_cost_clp=weighted_unit,
                )
            )

        expected_grand_total = total_merchandise_clp + total_included_expenses_clp
        reconciliation_diff = grand_total_cost_clp - expected_grand_total
        is_reconciled = reconciliation_diff == Decimal("0") and all(
            er.reconciliation_diff_clp == Decimal("0") for er in expense_results
        )

        return ProrationResult(
            algorithm_version=ALGORITHM_VERSION,
            cost_nature=cost_nature,
            line_results=line_results,
            expense_results=expense_results,
            sku_summaries=sku_summaries,
            sku_warnings=sku_warnings,
            total_merchandise_clp=total_merchandise_clp,
            total_included_expenses_clp=total_included_expenses_clp,
            total_excluded_expenses_clp=total_excluded_expenses_clp,
            grand_total_cost_clp=grand_total_cost_clp,
            reconciliation_diff_clp=reconciliation_diff,
            is_reconciled=is_reconciled,
        )
