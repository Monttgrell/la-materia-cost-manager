"""Explicit Decimal rounding policy and Largest Remainder monetary allocation."""

from __future__ import annotations

from decimal import ROUND_FLOOR, ROUND_HALF_UP, Decimal

from la_materia.shared.exceptions import FinancialCalculationError

CLP_QUANTUM = Decimal("1")
UNIT_COST_QUANTUM = Decimal("0.0001")
PROPORTION_QUANTUM = Decimal("0.000001")


def round_clp(value: Decimal) -> Decimal:
    """Round CLP total to integer peso using explicit ROUND_HALF_UP."""
    return value.quantize(CLP_QUANTUM, rounding=ROUND_HALF_UP)


def round_unit_cost(value: Decimal) -> Decimal:
    """Round unit cost preserving 4 internal decimals using ROUND_HALF_UP."""
    return value.quantize(UNIT_COST_QUANTUM, rounding=ROUND_HALF_UP)


def round_proportion(value: Decimal) -> Decimal:
    """Round allocation proportion to 6 decimals for display/audit traceability."""
    return value.quantize(PROPORTION_QUANTUM, rounding=ROUND_HALF_UP)


def allocate_largest_remainder(
    total: Decimal,
    weights: list[tuple[str, Decimal]],
    quantum: Decimal = CLP_QUANTUM,
) -> dict[str, Decimal]:
    """Distribute `total` proportionally across `weights` using Largest Remainder Method.

    Tie-breaker: deterministic ascending `line_id` order.
    Guarantees exact reconciliation: sum(result.values()) == total (quantized to `quantum`).
    """
    if not weights:
        raise FinancialCalculationError("No existen líneas elegibles para distribuir el gasto.")
    if quantum <= 0:
        raise FinancialCalculationError("El cuanto de redondeo debe ser positivo.")
    if total < 0:
        raise FinancialCalculationError("El monto total a distribuir no puede ser negativo.")

    quantized_total = total.quantize(quantum, rounding=ROUND_HALF_UP)
    total_weight = sum((w for _, w in weights), Decimal("0"))
    if total_weight <= 0:
        raise FinancialCalculationError(
            "La suma de bases elegibles es cero o negativa; no es posible prorratear."
        )

    if quantized_total == 0:
        return {line_id: Decimal("0").quantize(quantum) for line_id, _ in weights}

    floors: dict[str, Decimal] = {}
    remainders: list[tuple[Decimal, str]] = []

    for line_id, weight in weights:
        if weight < 0:
            raise FinancialCalculationError(
                f"La base de prorrateo para la línea '{line_id}' no puede ser negativa."
            )
        exact = (quantized_total * weight) / total_weight
        units = (exact / quantum).to_integral_value(rounding=ROUND_FLOOR)
        floored = (units * quantum).quantize(quantum)
        floors[line_id] = floored
        remainders.append((exact - floored, line_id))

    allocated_sum = sum(floors.values(), Decimal("0"))
    residual = quantized_total - allocated_sum
    steps = int((residual / quantum).to_integral_value(rounding=ROUND_HALF_UP))

    if steps > 0:
        # Sort by largest remainder descending, then deterministic ascending line_id
        remainders.sort(key=lambda item: (-item[0], item[1]))
        for idx in range(steps):
            target_id = remainders[idx % len(remainders)][1]
            floors[target_id] = (floors[target_id] + quantum).quantize(quantum)

    return floors
