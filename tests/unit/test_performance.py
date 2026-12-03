"""Performance benchmark test (RNF-06): 500 lines x 30 expenses <= 3.0 seconds."""

from __future__ import annotations

import time
from decimal import Decimal

from la_materia.domain.proration import ExpenseInput, LineInput, ProrationEngine
from la_materia.shared.enums import ExpenseCategory, ProrationMethod


def test_proration_performance_500_lines_30_expenses() -> None:
    lines = [
        LineInput(
            line_id=f"L-{i:04d}",
            product_id=f"P-{i % 100:03d}",
            sku=f"SKU-{i % 100:03d}",
            product_name=f"Producto {i % 100:03d}",
            lot_code=f"LOTE-{i:04d}",
            quantity=Decimal(str((i % 25) + 1)),
            unit_of_measure="unidad",
            unit_price_origin=Decimal(str(5 + (i % 50))),
            currency="USD",
            exchange_rate=Decimal("915.50"),
            unit_weight=Decimal(str(Decimal("0.25") * ((i % 10) + 1))),
            unit_volume=Decimal(str(Decimal("0.01") * ((i % 8) + 1))),
        )
        for i in range(500)
    ]

    methods = [
        ProrationMethod.VALUE,
        ProrationMethod.QUANTITY,
        ProrationMethod.WEIGHT,
        ProrationMethod.VOLUME,
    ]
    categories = list(ExpenseCategory)
    expenses = [
        ExpenseInput(
            expense_id=f"E-{j:02d}",
            category=categories[j % len(categories)],
            description=f"Gasto #{j}",
            amount_origin=Decimal(str(10000 + j * 1337)),
            currency="CLP",
            exchange_rate=Decimal("1"),
            include_in_cost=(j != 29),  # Last one excluded
            proration_method=methods[j % len(methods)],
            eligible_line_ids=None if j % 5 != 0 else tuple(f"L-{k:04d}" for k in range(0, 250)),
        )
        for j in range(30)
    ]

    start = time.perf_counter()
    result = ProrationEngine.calculate(lines, expenses)
    elapsed = time.perf_counter() - start

    assert result.is_reconciled is True
    assert result.reconciliation_diff_clp == Decimal("0")
    assert len(result.line_results) == 500
    assert len(result.expense_results) == 30
    assert elapsed <= 3.0, f"Proration took {elapsed:.3f}s (> 3.0s RNF-06 budget)"
