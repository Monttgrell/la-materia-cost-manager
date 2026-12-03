"""Unit tests for shared formatting and domain unit normalization."""

from __future__ import annotations

from decimal import Decimal

import pytest

from la_materia.domain.units import (
    canonical_unit,
    normalize_volume_to_m3,
    normalize_weight_to_kg,
)
from la_materia.shared.exceptions import FinancialCalculationError, ValidationError
from la_materia.shared.formatting import format_clp, format_percent, to_decimal


def test_formatting_helpers() -> None:
    assert format_clp(Decimal("259000")) == "$259.000"
    assert format_clp(Decimal("5300.1234"), decimals=4) == "$5.300,1234"
    assert format_clp(None) == "—"
    assert format_percent(Decimal("0.20")) == "20,00%"
    assert format_percent(None) == "No aplicable"


def test_to_decimal_parsing() -> None:
    assert to_decimal("1.234,56") == Decimal("1234.56")
    assert to_decimal("1.250.000") == Decimal("1250000")
    assert to_decimal("$1.250.000") == Decimal("1250000")
    assert to_decimal("$45.000") == Decimal("45.000")
    assert to_decimal("1250.50") == Decimal("1250.50")
    assert to_decimal(42) == Decimal("42")
    with pytest.raises(ValidationError):
        to_decimal("abc")
    with pytest.raises(ValidationError):
        to_decimal(True)


def test_unit_normalizations() -> None:
    assert canonical_unit("Unidades") == "unidad"
    assert canonical_unit("CAJAS") == "caja"
    assert normalize_weight_to_kg(Decimal("500"), "g") == Decimal("0.500")
    assert normalize_volume_to_m3(Decimal("250"), "l") == Decimal("0.250")
    with pytest.raises(FinancialCalculationError):
        normalize_weight_to_kg(Decimal("1"), "unknown")
    with pytest.raises(FinancialCalculationError):
        normalize_volume_to_m3(Decimal("1"), "unknown")
