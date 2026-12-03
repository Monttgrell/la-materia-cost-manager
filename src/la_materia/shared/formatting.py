"""Formatting and safe Decimal parsing utilities (Chilean/CLP defaults)."""

from __future__ import annotations

from decimal import ROUND_HALF_UP, Decimal, InvalidOperation

from la_materia.shared.exceptions import ValidationError


def to_decimal(value: object, field_name: str = "valor") -> Decimal:
    """Convert numeric/string values safely to Decimal without float precision bugs."""
    if isinstance(value, Decimal):
        if not value.is_finite():
            raise ValidationError(f"El campo '{field_name}' debe ser un número finito.")
        return value
    if isinstance(value, bool):
        raise ValidationError(f"El campo '{field_name}' no puede ser booleano.")
    if isinstance(value, int):
        return Decimal(value)
    if isinstance(value, float):
        d = Decimal(str(value))
        if not d.is_finite():
            raise ValidationError(f"El campo '{field_name}' debe ser un número finito.")
        return d
    if isinstance(value, str):
        cleaned = value.strip().replace(" ", "").replace("$", "")
        if not cleaned:
            raise ValidationError(f"El campo '{field_name}' es obligatorio.")
        # Handle Chilean/European format like "1.234,56" or "1.250.000" vs standard "1234.56"
        if "," in cleaned and "." in cleaned:
            if cleaned.rfind(",") > cleaned.rfind("."):
                cleaned = cleaned.replace(".", "").replace(",", ".")
            else:
                cleaned = cleaned.replace(",", "")
        elif cleaned.count(".") > 1:
            # Multiple dots (e.g. "1.250.000") are unambiguously thousand separators
            cleaned = cleaned.replace(".", "")
        elif "," in cleaned:
            # Single comma treated as decimal separator unless looks like thousands (e.g. 1,000,000)
            parts = cleaned.split(",")
            if len(parts) == 2 and len(parts[1]) != 3:
                cleaned = cleaned.replace(",", ".")
            elif len(parts) == 2 and len(parts[1]) == 3 and len(parts[0]) <= 3:
                # Ambiguous e.g. "1,250" -> in Spanish input usually 1.250 decimal or thousands;
                # prefer dot-decimal convention for comma when single comma
                cleaned = cleaned.replace(",", ".")
            else:
                cleaned = cleaned.replace(",", "")
        try:
            d = Decimal(cleaned)
        except InvalidOperation as exc:
            raise ValidationError(
                f"El campo '{field_name}' contiene un valor numérico inválido: '{value}'."
            ) from exc
        if not d.is_finite():
            raise ValidationError(f"El campo '{field_name}' debe ser un número finito.")
        return d
    raise ValidationError(f"El campo '{field_name}' tiene un tipo no soportado.")


def format_clp(amount: Decimal | int | None, decimals: int = 0) -> str:
    """Format a CLP amount using Chilean thousand separators (.) and decimal comma (,)."""
    if amount is None:
        return "—"
    dec = amount if isinstance(amount, Decimal) else Decimal(str(amount))
    quant = Decimal("1") if decimals == 0 else Decimal("1").scaleb(-decimals)
    rounded = dec.quantize(quant, rounding=ROUND_HALF_UP)
    sign = "-" if rounded < 0 else ""
    abs_val = abs(rounded)
    formatted = f"{abs_val:,.{decimals}f}"
    # Swap US separators to Chilean separators
    formatted = formatted.replace(",", "_").replace(".", ",").replace("_", ".")
    return f"{sign}${formatted}"


def format_number(value: Decimal | int | None, decimals: int = 2) -> str:
    """Format generic decimal number with Chilean separators."""
    if value is None:
        return "—"
    dec = value if isinstance(value, Decimal) else Decimal(str(value))
    quant = Decimal("1") if decimals == 0 else Decimal("1").scaleb(-decimals)
    rounded = dec.quantize(quant, rounding=ROUND_HALF_UP)
    formatted = f"{rounded:,.{decimals}f}"
    return formatted.replace(",", "_").replace(".", ",").replace("_", ".")


def format_percent(ratio: Decimal | None, decimals: int = 2) -> str:
    """Format a ratio (e.g. Decimal('0.20')) as percentage ('20,00%')."""
    if ratio is None:
        return "No aplicable"
    return f"{format_number(ratio * Decimal('100'), decimals=decimals)}%"
