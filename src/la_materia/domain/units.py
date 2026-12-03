"""Unit normalization and compatibility checks for weight, volume, and quantity."""

from __future__ import annotations

from decimal import Decimal

from la_materia.shared.exceptions import FinancialCalculationError

WEIGHT_TO_KG: dict[str, Decimal] = {
    "kg": Decimal("1"),
    "kgs": Decimal("1"),
    "kilogramo": Decimal("1"),
    "kilogramos": Decimal("1"),
    "g": Decimal("0.001"),
    "gr": Decimal("0.001"),
    "gramo": Decimal("0.001"),
    "gramos": Decimal("0.001"),
    "mg": Decimal("0.000001"),
    "ton": Decimal("1000"),
    "t": Decimal("1000"),
    "tonelada": Decimal("1000"),
    "toneladas": Decimal("1000"),
    "lb": Decimal("0.45359237"),
    "lbs": Decimal("0.45359237"),
    "oz": Decimal("0.028349523125"),
}

VOLUME_TO_M3: dict[str, Decimal] = {
    "m3": Decimal("1"),
    "m³": Decimal("1"),
    "cbm": Decimal("1"),
    "dm3": Decimal("0.001"),
    "dm³": Decimal("0.001"),
    "l": Decimal("0.001"),
    "lt": Decimal("0.001"),
    "lts": Decimal("0.001"),
    "litro": Decimal("0.001"),
    "litros": Decimal("0.001"),
    "cm3": Decimal("0.000001"),
    "cm³": Decimal("0.000001"),
    "cc": Decimal("0.000001"),
    "ml": Decimal("0.000001"),
    "ft3": Decimal("0.028316846592"),
    "ft³": Decimal("0.028316846592"),
}

_UNIT_ALIASES: dict[str, str] = {
    "u": "unidad",
    "un": "unidad",
    "und": "unidad",
    "unid": "unidad",
    "unidad": "unidad",
    "unidades": "unidad",
    "unit": "unidad",
    "units": "unidad",
    "pcs": "unidad",
    "pz": "unidad",
    "pza": "unidad",
    "pieza": "unidad",
    "piezas": "unidad",
    "caja": "caja",
    "cajas": "caja",
    "box": "caja",
    "pack": "pack",
    "paquete": "pack",
    "paquetes": "pack",
    "docena": "docena",
    "docenas": "docena",
    "par": "par",
    "pares": "par",
    "kg": "kg",
    "kgs": "kg",
    "kilogramo": "kg",
    "kilogramos": "kg",
    "g": "g",
    "gr": "g",
    "l": "litro",
    "lt": "litro",
    "lts": "litro",
    "litro": "litro",
    "litros": "litro",
    "m": "metro",
    "mt": "metro",
    "mts": "metro",
    "metro": "metro",
    "metros": "metro",
    "m2": "m2",
    "m²": "m2",
    "m3": "m3",
    "m³": "m3",
    "rollo": "rollo",
    "rollos": "rollo",
    "saco": "saco",
    "sacos": "saco",
    "bolsa": "bolsa",
    "bolsas": "bolsa",
    "set": "set",
    "kit": "kit",
}


def canonical_unit(unit: str) -> str:
    """Return normalized canonical unit key for compatibility checks."""
    cleaned = (unit or "").strip().lower()
    if not cleaned:
        raise FinancialCalculationError("La unidad de medida no puede estar vacía.")
    return _UNIT_ALIASES.get(cleaned, cleaned)


def normalize_weight_to_kg(weight: Decimal, unit: str = "kg") -> Decimal:
    """Convert a weight value into kilograms using exact Decimal factors."""
    if weight < 0:
        raise FinancialCalculationError("El peso unitario no puede ser negativo.")
    key = (unit or "kg").strip().lower()
    factor = WEIGHT_TO_KG.get(key)
    if factor is None:
        raise FinancialCalculationError(
            f"Unidad de peso no soportada: '{unit}'. Use kg, g, ton, lb u oz."
        )
    return weight * factor


def normalize_volume_to_m3(volume: Decimal, unit: str = "m3") -> Decimal:
    """Convert a volume value into cubic meters using exact Decimal factors."""
    if volume < 0:
        raise FinancialCalculationError("El volumen unitario no puede ser negativo.")
    key = (unit or "m3").strip().lower()
    factor = VOLUME_TO_M3.get(key)
    if factor is None:
        raise FinancialCalculationError(
            f"Unidad de volumen no soportada: '{unit}'. Use m3, cm3, l o ft3."
        )
    return volume * factor
