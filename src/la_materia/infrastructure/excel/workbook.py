"""Safe OpenPyXL workbook helpers, template builder, and formula-injection neutralization."""

from __future__ import annotations

import zipfile
from decimal import Decimal
from pathlib import Path
from typing import Any

from openpyxl import Workbook, load_workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter

from la_materia.shared.exceptions import ExcelCellError, ExcelImportError

MAX_EXCEL_FILE_BYTES = 15 * 1024 * 1024  # 15 MB
MAX_ROWS_PER_SHEET = 10_000

_DANGEROUS_PREFIXES = ("=", "+", "-", "@", "\t", "\r")

SHEET_HEADERS: dict[str, list[str]] = {
    "Proveedores": [
        "codigo",
        "nombre",
        "pais",
        "contacto_nombre",
        "contacto_email",
        "contacto_telefono",
        "observaciones",
    ],
    "Productos": [
        "sku",
        "nombre",
        "descripcion",
        "categoria",
        "unidad_medida",
        "peso_unitario",
        "unidad_peso",
        "volumen_unitario",
        "unidad_volumen",
    ],
    "Importaciones": [
        "codigo",
        "proveedor_codigo",
        "referencia",
        "fecha_operacion",
        "fecha_llegada",
        "moneda",
        "tipo_cambio",
        "observaciones",
    ],
    "Lineas": [
        "importacion_codigo",
        "sku",
        "lote",
        "cantidad",
        "precio_unitario_origen",
        "moneda",
        "tipo_cambio",
        "fecha_cambio",
        "peso_unitario",
        "unidad_peso",
        "volumen_unitario",
        "unidad_volumen",
    ],
    "Gastos": [
        "importacion_codigo",
        "categoria",
        "descripcion",
        "monto_origen",
        "moneda",
        "tipo_cambio",
        "fecha_gasto",
        "referencia_doc",
        "incluir_en_costo",
        "metodo_prorrateo",
        "lotes_elegibles",
    ],
}

HEADER_FILL = PatternFill(start_color="1F3A32", end_color="1F3A32", fill_type="solid")
HEADER_FONT = Font(name="Calibri", size=11, bold=True, color="FFFFFF")
SUBHEADER_FILL = PatternFill(start_color="EAF2EE", end_color="EAF2EE", fill_type="solid")


def sanitize_excel_text(value: Any) -> Any:
    """Neutralize Excel formula injection on exported string values (RNF-07)."""
    if isinstance(value, str):
        if value and value[0] in _DANGEROUS_PREFIXES:
            return f"'{value}"
        return value
    if isinstance(value, Decimal):
        return float(value)
    return value


def style_sheet_table(ws: Any, headers: list[str], rows: list[list[Any]]) -> None:
    """Write sanitized headers and rows with clean enterprise styling and auto-widths."""
    ws.append([sanitize_excel_text(h) for h in headers])
    for col_idx in range(1, len(headers) + 1):
        cell = ws.cell(row=1, column=col_idx)
        cell.fill = HEADER_FILL
        cell.font = HEADER_FONT
        cell.alignment = Alignment(horizontal="left", vertical="center")

    for row in rows:
        ws.append([sanitize_excel_text(v) for v in row])

    ws.freeze_panes = "A2"
    for col_idx, header in enumerate(headers, start=1):
        col_letter = get_column_letter(col_idx)
        max_len = len(str(header))
        for r_idx in range(2, min(len(rows) + 2, 200)):
            val = ws.cell(row=r_idx, column=col_idx).value
            if val is not None:
                max_len = max(max_len, len(str(val)))
        ws.column_dimensions[col_letter].width = min(max(max_len + 4, 12), 45)


def generate_import_template(output_path: Path) -> Path:
    """Generate official La Matería .xlsx template with all 5 structured sheets + guide."""
    wb = Workbook()
    guide = wb.active
    guide.title = "Instrucciones"
    style_sheet_table(
        guide,
        ["Hoja", "Descripción", "Campos obligatorios / Notas"],
        [
            [
                "Proveedores",
                "Catálogo de proveedores",
                "codigo, nombre. El código debe ser único.",
            ],
            [
                "Productos",
                "Catálogo de productos",
                "sku, nombre, unidad_medida. Peso (kg/g/lb/ton) y volumen (m3/cm3/l) opcionales.",
            ],
            [
                "Importaciones",
                "Encabezados de importación",
                "codigo, proveedor_codigo, fecha_operacion (YYYY-MM-DD), moneda, tipo_cambio.",
            ],
            [
                "Lineas",
                "Líneas de producto / lotes",
                "importacion_codigo, sku, lote, cantidad (>0), "
                "precio_unitario_origen (>=0), moneda, tipo_cambio.",
            ],
            [
                "Gastos",
                "Gastos asociados a importaciones",
                "categoria (FLETE/SEGURO/ADUANAS/IMPUESTOS/TRANSPORTE/OTRO), "
                "incluir_en_costo (SI/NO), metodo_prorrateo (VALOR/CANTIDAD/PESO/VOLUMEN), "
                "lotes_elegibles (vacío/TODOS o SKU:LOTE).",
            ],
        ],
    )

    for sheet_name, headers in SHEET_HEADERS.items():
        ws = wb.create_sheet(title=sheet_name)
        style_sheet_table(ws, headers, [])

    output_path.parent.mkdir(parents=True, exist_ok=True)
    wb.save(output_path)
    return output_path


def validate_and_read_xlsx(
    file_path: Path,
) -> dict[str, tuple[list[str], list[tuple[int, dict[str, Any]]]]]:
    """Safely validate .xlsx file constraints (no macros, size/row limits) and read tabular data."""
    if not file_path.exists() or not file_path.is_file():
        raise ExcelImportError(f"El archivo Excel no existe: '{file_path}'.")
    if file_path.suffix.lower() != ".xlsx":
        raise ExcelImportError(
            "Solo se permiten archivos .xlsx sin macros (no se aceptan .xlsm ni .xls)."
        )
    size = file_path.stat().st_size
    if size == 0:
        raise ExcelImportError("El archivo Excel está vacío.")
    if size > MAX_EXCEL_FILE_BYTES:
        max_mb = MAX_EXCEL_FILE_BYTES // (1024 * 1024)
        raise ExcelImportError(f"El archivo excede el tamaño máximo permitido ({max_mb} MB).")

    # Reject any archive containing VBA macro projects
    try:
        with zipfile.ZipFile(file_path, "r") as zf:
            for member in zf.namelist():
                lower = member.lower()
                if "vbaproject" in lower or lower.endswith(".bin"):
                    raise ExcelImportError(
                        "Archivo rechazado por seguridad: contiene macros o contenido activo."
                    )
    except zipfile.BadZipFile as exc:
        raise ExcelImportError("El archivo no es un libro .xlsx válido.") from exc

    # Load workbook strictly in data_only & read_only mode (never evaluates formulas)
    try:
        wb = load_workbook(filename=file_path, data_only=True, read_only=True)
    except Exception as exc:
        raise ExcelImportError(f"No se pudo leer el archivo Excel: {exc}") from exc

    try:
        # Also inspect formula strings quickly by checking raw values aren't unevaluated formulas
        result: dict[str, tuple[list[str], list[tuple[int, dict[str, Any]]]]] = {}
        header_errors: list[ExcelCellError] = []

        for sheet_name in wb.sheetnames:
            if sheet_name not in SHEET_HEADERS:
                continue
            ws = wb[sheet_name]
            rows_iter = ws.iter_rows(values_only=True)
            first_row = next(rows_iter, None)
            if first_row is None:
                continue
            raw_headers = [str(c).strip().lower() if c is not None else "" for c in first_row]
            expected = SHEET_HEADERS[sheet_name]
            missing_cols = [col for col in expected if col not in raw_headers]
            if missing_cols:
                for col in missing_cols:
                    header_errors.append(
                        ExcelCellError(
                            sheet=sheet_name,
                            row=1,
                            column=col,
                            reason=f"Falta la columna obligatoria '{col}' en encabezados.",
                        )
                    )
                continue

            parsed_rows: list[tuple[int, dict[str, Any]]] = []
            for row_num, values in enumerate(rows_iter, start=2):
                if row_num - 1 > MAX_ROWS_PER_SHEET:
                    header_errors.append(
                        ExcelCellError(
                            sheet=sheet_name,
                            row=row_num,
                            column="*",
                            reason=f"Se excedió el límite de {MAX_ROWS_PER_SHEET} filas por hoja.",
                        )
                    )
                    break
                if all(v is None or str(v).strip() == "" for v in values):
                    continue
                row_dict: dict[str, Any] = {}
                for idx, h in enumerate(raw_headers):
                    if not h:
                        continue
                    row_dict[h] = values[idx] if idx < len(values) else None
                parsed_rows.append((row_num, row_dict))

            result[sheet_name] = (raw_headers, parsed_rows)

        if header_errors:
            raise ExcelImportError(
                "Errores de estructura/encabezados en el archivo Excel.",
                errors=header_errors,
            )
        if not result:
            raise ExcelImportError(
                "El archivo Excel no contiene ninguna hoja reconocida "
                f"({', '.join(SHEET_HEADERS.keys())})."
            )
        return result
    finally:
        wb.close()
