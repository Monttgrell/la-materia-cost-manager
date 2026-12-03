"""Excel template, preview, transactional import, and reconciled export service (RF-09, M10)."""

from __future__ import annotations

import uuid
from dataclasses import dataclass, field
from datetime import date, datetime
from decimal import Decimal
from pathlib import Path
from typing import Any

from openpyxl import Workbook
from sqlalchemy import select

from la_materia.application.audit import record_audit
from la_materia.application.security import Actor, Permission, require_permission
from la_materia.application.services.catalog_service import ProductService, SupplierService
from la_materia.application.services.commercial_service import CommercialService
from la_materia.application.services.import_service import ImportService
from la_materia.application.services.quotation_service import QuotationService
from la_materia.domain.commercial import GROSS_PROFIT_DISCLAIMER
from la_materia.domain.rounding import round_clp
from la_materia.domain.units import (
    canonical_unit,
    normalize_volume_to_m3,
    normalize_weight_to_kg,
)
from la_materia.infrastructure.db.models import (
    ExpenseEligibleLineModel,
    ImportExpenseModel,
    ImportLineModel,
    ImportOperationModel,
    ProductModel,
    SupplierModel,
)
from la_materia.infrastructure.db.session import DatabaseManager
from la_materia.infrastructure.excel.workbook import (
    generate_import_template,
    style_sheet_table,
    validate_and_read_xlsx,
)
from la_materia.shared.enums import (
    EXPENSE_CATEGORY_LABELS,
    PRORATION_METHOD_LABELS,
    AuditAction,
    CostNature,
    ExpenseCategory,
    ImportStatus,
    OperationType,
    ProrationMethod,
)
from la_materia.shared.exceptions import (
    ExcelCellError,
    ExcelImportError,
    ValidationError,
)
from la_materia.shared.formatting import to_decimal

_CATEGORY_MAP: dict[str, ExpenseCategory] = {
    "FREIGHT": ExpenseCategory.FREIGHT,
    "FLETE": ExpenseCategory.FREIGHT,
    "INSURANCE": ExpenseCategory.INSURANCE,
    "SEGURO": ExpenseCategory.INSURANCE,
    "SEGUROS": ExpenseCategory.INSURANCE,
    "CUSTOMS": ExpenseCategory.CUSTOMS,
    "ADUANA": ExpenseCategory.CUSTOMS,
    "ADUANAS": ExpenseCategory.CUSTOMS,
    "TAXES": ExpenseCategory.TAXES,
    "IMPUESTO": ExpenseCategory.TAXES,
    "IMPUESTOS": ExpenseCategory.TAXES,
    "TRANSPORT": ExpenseCategory.TRANSPORT,
    "TRANSPORTE": ExpenseCategory.TRANSPORT,
    "OTHER": ExpenseCategory.OTHER,
    "OTRO": ExpenseCategory.OTHER,
    "OTROS": ExpenseCategory.OTHER,
}

_METHOD_MAP: dict[str, ProrationMethod] = {
    "VALUE": ProrationMethod.VALUE,
    "VALOR": ProrationMethod.VALUE,
    "QUANTITY": ProrationMethod.QUANTITY,
    "CANTIDAD": ProrationMethod.QUANTITY,
    "WEIGHT": ProrationMethod.WEIGHT,
    "PESO": ProrationMethod.WEIGHT,
    "VOLUME": ProrationMethod.VOLUME,
    "VOLUMEN": ProrationMethod.VOLUME,
}


def _parse_date(value: Any, required: bool = False) -> date | None:
    if value is None or str(value).strip() == "":
        if required:
            raise ValidationError("Fecha obligatoria ausente.")
        return None
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    raw = str(value).strip()
    for fmt in ("%Y-%m-%d", "%d/%m/%Y", "%d-%m-%Y"):
        try:
            return datetime.strptime(raw, fmt).date()
        except ValueError:
            continue
    raise ValidationError(f"Formato de fecha inválido '{raw}'. Use YYYY-MM-DD.")


def _parse_bool(value: Any, default: bool = True) -> bool:
    if value is None or str(value).strip() == "":
        return default
    if isinstance(value, bool):
        return value
    raw = str(value).strip().upper()
    if raw in ("SI", "SÍ", "S", "YES", "Y", "TRUE", "1"):
        return True
    if raw in ("NO", "N", "FALSE", "0"):
        return False
    raise ValidationError(f"Valor booleano inválido '{value}'. Use SI o NO.")


def _clean_str(value: Any) -> str:
    if value is None:
        return ""
    return str(value).strip()


@dataclass
class _ParsedPayload:
    suppliers: list[dict[str, Any]] = field(default_factory=list)
    products: list[dict[str, Any]] = field(default_factory=list)
    imports: list[dict[str, Any]] = field(default_factory=list)
    lines: list[dict[str, Any]] = field(default_factory=list)
    expenses: list[dict[str, Any]] = field(default_factory=list)


@dataclass
class ExcelImportPreview:
    source_path: Path
    is_valid: bool
    counts: dict[str, int]
    errors: list[ExcelCellError]
    preview_rows: dict[str, list[dict[str, Any]]]
    _payload: _ParsedPayload


@dataclass(frozen=True)
class ExcelImportReport:
    source_filename: str
    suppliers_created: int
    products_created: int
    imports_created: int
    lines_created: int
    expenses_created: int


class ExcelService:
    def __init__(
        self,
        db: DatabaseManager,
        suppliers: SupplierService,
        products: ProductService,
        imports: ImportService,
        commercial: CommercialService,
        quotations: QuotationService,
    ) -> None:
        self._db = db
        self._suppliers = suppliers
        self._products = products
        self._imports = imports
        self._commercial = commercial
        self._quotations = quotations

    @staticmethod
    def create_template(output_path: Path) -> Path:
        return generate_import_template(output_path)

    def preview_import(self, file_path: Path) -> ExcelImportPreview:
        """Read, validate headers/types/references/duplicates without mutating the DB."""
        try:
            sheets = validate_and_read_xlsx(file_path)
        except ExcelImportError as exc:
            return ExcelImportPreview(
                source_path=file_path,
                is_valid=False,
                counts={},
                errors=exc.errors
                or [ExcelCellError(sheet="*", row=0, column="*", reason=str(exc))],
                preview_rows={},
                _payload=_ParsedPayload(),
            )

        errors: list[ExcelCellError] = []
        payload = _ParsedPayload()
        preview_rows: dict[str, list[dict[str, Any]]] = {}

        # Load existing DB identifiers for reference and duplicate checks
        with self._db.session() as session:
            existing_sup_codes = {
                s.code: s.id for s in session.scalars(select(SupplierModel)).all()
            }
            existing_skus = {p.sku: p for p in session.scalars(select(ProductModel)).all()}
            existing_imp_codes = {
                op.code: op for op in session.scalars(select(ImportOperationModel)).all()
            }

        file_sup_codes: set[str] = set()
        file_skus: set[str] = set()
        file_imp_codes: set[str] = set()
        file_line_keys: dict[str, set[str]] = {}  # imp_code -> set of "SKU:LOT" and "LOT"

        # 1. Validate Proveedores
        if "Proveedores" in sheets:
            _, rows = sheets["Proveedores"]
            preview_rows["Proveedores"] = []
            for rnum, r in rows:
                code = _clean_str(r.get("codigo")).upper()
                name = _clean_str(r.get("nombre"))
                if not code:
                    errors.append(
                        ExcelCellError("Proveedores", rnum, "codigo", "Código obligatorio.")
                    )
                elif code in file_sup_codes:
                    errors.append(
                        ExcelCellError(
                            "Proveedores", rnum, "codigo", f"Código duplicado en archivo: '{code}'."
                        )
                    )
                elif code in existing_sup_codes:
                    errors.append(
                        ExcelCellError(
                            "Proveedores",
                            rnum,
                            "codigo",
                            f"El proveedor '{code}' ya existe en la BD.",
                        )
                    )
                if not name:
                    errors.append(
                        ExcelCellError("Proveedores", rnum, "nombre", "Nombre obligatorio.")
                    )
                if code:
                    file_sup_codes.add(code)
                rec = {
                    "code": code,
                    "name": name,
                    "country": _clean_str(r.get("pais")),
                    "contact_name": _clean_str(r.get("contacto_nombre")),
                    "contact_email": _clean_str(r.get("contacto_email")),
                    "contact_phone": _clean_str(r.get("contacto_telefono")),
                    "notes": _clean_str(r.get("observaciones")),
                }
                payload.suppliers.append(rec)
                preview_rows["Proveedores"].append(rec)

        # 2. Validate Productos
        if "Productos" in sheets:
            _, rows = sheets["Productos"]
            preview_rows["Productos"] = []
            for rnum, r in rows:
                sku = _clean_str(r.get("sku")).upper()
                name = _clean_str(r.get("nombre"))
                unit_raw = _clean_str(r.get("unidad_medida")) or "unidad"
                w_unit = (_clean_str(r.get("unidad_peso")) or "kg").lower()
                v_unit = (_clean_str(r.get("unidad_volumen")) or "m3").lower()
                if not sku:
                    errors.append(ExcelCellError("Productos", rnum, "sku", "SKU obligatorio."))
                elif sku in file_skus:
                    errors.append(
                        ExcelCellError(
                            "Productos", rnum, "sku", f"SKU duplicado en archivo: '{sku}'."
                        )
                    )
                elif sku in existing_skus:
                    errors.append(
                        ExcelCellError(
                            "Productos", rnum, "sku", f"El SKU '{sku}' ya existe en la BD."
                        )
                    )
                if not name:
                    errors.append(
                        ExcelCellError("Productos", rnum, "nombre", "Nombre obligatorio.")
                    )
                try:
                    c_unit = canonical_unit(unit_raw)
                except ValidationError as exc:
                    errors.append(ExcelCellError("Productos", rnum, "unidad_medida", str(exc)))
                    c_unit = unit_raw

                unit_weight: Decimal | None = None
                if r.get("peso_unitario") not in (None, ""):
                    try:
                        unit_weight = to_decimal(r.get("peso_unitario"), "peso_unitario")
                        normalize_weight_to_kg(unit_weight, w_unit)
                    except ValidationError as exc:
                        errors.append(ExcelCellError("Productos", rnum, "peso_unitario", str(exc)))

                unit_volume: Decimal | None = None
                if r.get("volumen_unitario") not in (None, ""):
                    try:
                        unit_volume = to_decimal(r.get("volumen_unitario"), "volumen_unitario")
                        normalize_volume_to_m3(unit_volume, v_unit)
                    except ValidationError as exc:
                        errors.append(
                            ExcelCellError("Productos", rnum, "volumen_unitario", str(exc))
                        )

                if sku:
                    file_skus.add(sku)
                rec = {
                    "sku": sku,
                    "name": name,
                    "description": _clean_str(r.get("descripcion")),
                    "category": _clean_str(r.get("categoria")),
                    "unit_of_measure": c_unit,
                    "unit_weight": unit_weight,
                    "weight_unit": w_unit,
                    "unit_volume": unit_volume,
                    "volume_unit": v_unit,
                }
                payload.products.append(rec)
                preview_rows["Productos"].append(rec)

        # 3. Validate Importaciones
        if "Importaciones" in sheets:
            _, rows = sheets["Importaciones"]
            preview_rows["Importaciones"] = []
            for rnum, r in rows:
                code = _clean_str(r.get("codigo")).upper()
                sup_code = _clean_str(r.get("proveedor_codigo")).upper()
                curr = (_clean_str(r.get("moneda")) or "USD").upper()
                if not code:
                    errors.append(
                        ExcelCellError("Importaciones", rnum, "codigo", "Código obligatorio.")
                    )
                elif code in file_imp_codes:
                    errors.append(
                        ExcelCellError(
                            "Importaciones",
                            rnum,
                            "codigo",
                            f"Código duplicado en archivo: '{code}'.",
                        )
                    )
                elif code in existing_imp_codes:
                    errors.append(
                        ExcelCellError(
                            "Importaciones", rnum, "codigo", f"La importación '{code}' ya existe."
                        )
                    )
                if not sup_code:
                    errors.append(
                        ExcelCellError(
                            "Importaciones", rnum, "proveedor_codigo", "Proveedor obligatorio."
                        )
                    )
                elif sup_code not in existing_sup_codes and sup_code not in file_sup_codes:
                    errors.append(
                        ExcelCellError(
                            "Importaciones",
                            rnum,
                            "proveedor_codigo",
                            f"Proveedor '{sup_code}' no existe en BD ni en hoja Proveedores.",
                        )
                    )
                try:
                    op_date = _parse_date(r.get("fecha_operacion"), required=True)
                except ValidationError as exc:
                    errors.append(
                        ExcelCellError("Importaciones", rnum, "fecha_operacion", str(exc))
                    )
                    op_date = date.today()
                try:
                    arr_date = _parse_date(r.get("fecha_llegada"), required=False)
                except ValidationError as exc:
                    errors.append(ExcelCellError("Importaciones", rnum, "fecha_llegada", str(exc)))
                    arr_date = None
                try:
                    rate = to_decimal(r.get("tipo_cambio"), "tipo_cambio")
                    if rate <= 0:
                        raise ValidationError("El tipo de cambio debe ser mayor que cero.")
                    if curr == "CLP" and rate != Decimal("1"):
                        raise ValidationError("Para CLP el tipo de cambio debe ser 1.")
                except ValidationError as exc:
                    errors.append(ExcelCellError("Importaciones", rnum, "tipo_cambio", str(exc)))
                    rate = Decimal("1")

                if code:
                    file_imp_codes.add(code)
                rec = {
                    "code": code,
                    "supplier_code": sup_code,
                    "reference": _clean_str(r.get("referencia")),
                    "operation_date": op_date,
                    "arrival_date": arr_date,
                    "currency": curr,
                    "default_exchange_rate": rate,
                    "notes": _clean_str(r.get("observaciones")),
                }
                payload.imports.append(rec)
                preview_rows["Importaciones"].append(rec)

        # 4. Validate Lineas
        if "Lineas" in sheets:
            _, rows = sheets["Lineas"]
            preview_rows["Lineas"] = []
            for rnum, r in rows:
                imp_code = _clean_str(r.get("importacion_codigo")).upper()
                sku = _clean_str(r.get("sku")).upper()
                lot = _clean_str(r.get("lote")) or f"LOTE-{rnum:03d}"
                curr = (_clean_str(r.get("moneda")) or "USD").upper()
                w_unit = (_clean_str(r.get("unidad_peso")) or "kg").lower()
                v_unit = (_clean_str(r.get("unidad_volumen")) or "m3").lower()

                if not imp_code:
                    errors.append(
                        ExcelCellError("Lineas", rnum, "importacion_codigo", "Código obligatorio.")
                    )
                elif imp_code not in file_imp_codes and imp_code not in existing_imp_codes:
                    errors.append(
                        ExcelCellError(
                            "Lineas",
                            rnum,
                            "importacion_codigo",
                            f"Importación '{imp_code}' no existe en BD ni en hoja Importaciones.",
                        )
                    )
                elif (
                    imp_code in existing_imp_codes
                    and existing_imp_codes[imp_code].status == ImportStatus.CLOSED.value
                ):
                    errors.append(
                        ExcelCellError(
                            "Lineas",
                            rnum,
                            "importacion_codigo",
                            f"La importación '{imp_code}' está cerrada y no admite nuevas líneas.",
                        )
                    )

                if not sku:
                    errors.append(ExcelCellError("Lineas", rnum, "sku", "SKU obligatorio."))
                elif sku not in existing_skus and sku not in file_skus:
                    errors.append(
                        ExcelCellError(
                            "Lineas",
                            rnum,
                            "sku",
                            f"SKU '{sku}' no existe en BD ni en hoja Productos.",
                        )
                    )

                try:
                    qty = to_decimal(r.get("cantidad"), "cantidad")
                    if qty <= 0:
                        raise ValidationError("La cantidad debe ser positiva.")
                except ValidationError as exc:
                    errors.append(ExcelCellError("Lineas", rnum, "cantidad", str(exc)))
                    qty = Decimal("1")

                try:
                    price = to_decimal(r.get("precio_unitario_origen"), "precio_unitario_origen")
                    if price < 0:
                        raise ValidationError("El precio no puede ser negativo.")
                except ValidationError as exc:
                    errors.append(
                        ExcelCellError("Lineas", rnum, "precio_unitario_origen", str(exc))
                    )
                    price = Decimal("0")

                try:
                    rate = to_decimal(r.get("tipo_cambio"), "tipo_cambio")
                    if rate <= 0:
                        raise ValidationError("Tipo de cambio debe ser positivo.")
                    if curr == "CLP" and rate != Decimal("1"):
                        raise ValidationError("Para CLP el tipo de cambio debe ser 1.")
                except ValidationError as exc:
                    errors.append(ExcelCellError("Lineas", rnum, "tipo_cambio", str(exc)))
                    rate = Decimal("1")

                try:
                    rate_date = _parse_date(r.get("fecha_cambio"), required=False)
                except ValidationError as exc:
                    errors.append(ExcelCellError("Lineas", rnum, "fecha_cambio", str(exc)))
                    rate_date = None

                u_weight: Decimal | None = None
                if r.get("peso_unitario") not in (None, ""):
                    try:
                        u_weight = to_decimal(r.get("peso_unitario"), "peso_unitario")
                        normalize_weight_to_kg(u_weight, w_unit)
                    except ValidationError as exc:
                        errors.append(ExcelCellError("Lineas", rnum, "peso_unitario", str(exc)))

                u_volume: Decimal | None = None
                if r.get("volumen_unitario") not in (None, ""):
                    try:
                        u_volume = to_decimal(r.get("volumen_unitario"), "volumen_unitario")
                        normalize_volume_to_m3(u_volume, v_unit)
                    except ValidationError as exc:
                        errors.append(ExcelCellError("Lineas", rnum, "volumen_unitario", str(exc)))

                if imp_code:
                    file_line_keys.setdefault(imp_code, set()).update({f"{sku}:{lot}", lot})
                rec = {
                    "import_code": imp_code,
                    "sku": sku,
                    "lot_code": lot,
                    "quantity": qty,
                    "unit_price_origin": price,
                    "currency": curr,
                    "exchange_rate": rate,
                    "exchange_rate_date": rate_date,
                    "unit_weight": u_weight,
                    "weight_unit": w_unit,
                    "unit_volume": u_volume,
                    "volume_unit": v_unit,
                }
                payload.lines.append(rec)
                preview_rows["Lineas"].append(rec)

        # 5. Validate Gastos
        if "Gastos" in sheets:
            _, rows = sheets["Gastos"]
            preview_rows["Gastos"] = []
            for rnum, r in rows:
                imp_code = _clean_str(r.get("importacion_codigo")).upper()
                cat_raw = _clean_str(r.get("categoria")).upper()
                desc = _clean_str(r.get("descripcion"))
                curr = (_clean_str(r.get("moneda")) or "CLP").upper()
                method_raw = (_clean_str(r.get("metodo_prorrateo")) or "VALOR").upper()
                scope_raw = _clean_str(r.get("lotes_elegibles"))

                if not imp_code:
                    errors.append(
                        ExcelCellError("Gastos", rnum, "importacion_codigo", "Código obligatorio.")
                    )
                elif imp_code not in file_imp_codes and imp_code not in existing_imp_codes:
                    errors.append(
                        ExcelCellError(
                            "Gastos",
                            rnum,
                            "importacion_codigo",
                            f"Importación '{imp_code}' no existe en BD ni en archivo.",
                        )
                    )
                elif (
                    imp_code in existing_imp_codes
                    and existing_imp_codes[imp_code].status == ImportStatus.CLOSED.value
                ):
                    errors.append(
                        ExcelCellError(
                            "Gastos",
                            rnum,
                            "importacion_codigo",
                            f"La importación '{imp_code}' está cerrada.",
                        )
                    )

                category = _CATEGORY_MAP.get(cat_raw)
                if category is None:
                    errors.append(
                        ExcelCellError(
                            "Gastos",
                            rnum,
                            "categoria",
                            f"Categoría inválida '{cat_raw}'. "
                            "Use FLETE, SEGURO, ADUANAS, IMPUESTOS, TRANSPORTE u OTRO.",
                        )
                    )
                    category = ExpenseCategory.OTHER

                if not desc:
                    errors.append(
                        ExcelCellError("Gastos", rnum, "descripcion", "Descripción obligatoria.")
                    )

                try:
                    amount = to_decimal(r.get("monto_origen"), "monto_origen")
                    if amount < 0:
                        raise ValidationError("El monto no puede ser negativo.")
                except ValidationError as exc:
                    errors.append(ExcelCellError("Gastos", rnum, "monto_origen", str(exc)))
                    amount = Decimal("0")

                try:
                    rate = to_decimal(r.get("tipo_cambio"), "tipo_cambio")
                    if rate <= 0:
                        raise ValidationError("Tipo de cambio debe ser positivo.")
                    if curr == "CLP" and rate != Decimal("1"):
                        raise ValidationError("Para CLP el tipo de cambio debe ser 1.")
                except ValidationError as exc:
                    errors.append(ExcelCellError("Gastos", rnum, "tipo_cambio", str(exc)))
                    rate = Decimal("1")

                try:
                    exp_date = _parse_date(r.get("fecha_gasto"), required=False)
                except ValidationError as exc:
                    errors.append(ExcelCellError("Gastos", rnum, "fecha_gasto", str(exc)))
                    exp_date = None

                try:
                    include = _parse_bool(r.get("incluir_en_costo"), default=True)
                except ValidationError as exc:
                    errors.append(ExcelCellError("Gastos", rnum, "incluir_en_costo", str(exc)))
                    include = True

                method = _METHOD_MAP.get(method_raw)
                if method is None:
                    errors.append(
                        ExcelCellError(
                            "Gastos",
                            rnum,
                            "metodo_prorrateo",
                            f"Método inválido '{method_raw}'. Use VALOR, CANTIDAD, PESO o VOLUMEN.",
                        )
                    )
                    method = ProrationMethod.VALUE

                eligible_tokens: list[str] = []
                applies_to_all = True
                if scope_raw and scope_raw.upper() not in ("TODOS", "ALL", "*"):
                    applies_to_all = False
                    eligible_tokens = [t.strip().upper() for t in scope_raw.split(",") if t.strip()]
                    known_keys = file_line_keys.get(imp_code, set())
                    for tok in eligible_tokens:
                        if imp_code in file_imp_codes and tok not in known_keys:
                            errors.append(
                                ExcelCellError(
                                    "Gastos",
                                    rnum,
                                    "lotes_elegibles",
                                    f"Lote/SKU '{tok}' no existe en líneas de '{imp_code}'.",
                                )
                            )

                rec = {
                    "import_code": imp_code,
                    "category": category,
                    "description": desc,
                    "amount_origin": amount,
                    "currency": curr,
                    "exchange_rate": rate,
                    "expense_date": exp_date,
                    "document_ref": _clean_str(r.get("referencia_doc")),
                    "include_in_cost": include,
                    "proration_method": method,
                    "applies_to_all": applies_to_all,
                    "eligible_tokens": eligible_tokens,
                }
                payload.expenses.append(rec)
                preview_rows["Gastos"].append(rec)

        counts = {
            "Proveedores": len(payload.suppliers),
            "Productos": len(payload.products),
            "Importaciones": len(payload.imports),
            "Lineas": len(payload.lines),
            "Gastos": len(payload.expenses),
        }
        return ExcelImportPreview(
            source_path=file_path,
            is_valid=len(errors) == 0,
            counts=counts,
            errors=errors,
            preview_rows=preview_rows,
            _payload=payload,
        )

    def commit_import(self, actor: Actor, preview: ExcelImportPreview) -> ExcelImportReport:
        """Atomically persist all validated records in a single DB transaction (all-or-nothing)."""
        require_permission(actor, Permission.WRITE_OPERATIONS)
        if not preview.is_valid or preview.errors:
            raise ExcelImportError(
                f"La importación contiene {len(preview.errors)} error(es) y no puede aplicarse.",
                errors=preview.errors,
            )

        payload = preview._payload
        with self._db.session() as session:
            sup_by_code = {s.code: s for s in session.scalars(select(SupplierModel)).all()}
            prod_by_sku = {p.sku: p for p in session.scalars(select(ProductModel)).all()}
            imp_by_code = {
                op.code: op for op in session.scalars(select(ImportOperationModel)).all()
            }

            for s in payload.suppliers:
                model = SupplierModel(**s, is_active=True)
                session.add(model)
                session.flush()
                sup_by_code[model.code] = model

            for p in payload.products:
                model = ProductModel(**p, is_active=True)
                session.add(model)
                session.flush()
                prod_by_sku[model.sku] = model

            for imp in payload.imports:
                sup = sup_by_code[imp["supplier_code"]]
                op = ImportOperationModel(
                    code=imp["code"],
                    operation_type=OperationType.IMPORT.value,
                    supplier_id=sup.id,
                    reference=imp["reference"],
                    operation_date=imp["operation_date"],
                    arrival_date=imp["arrival_date"],
                    currency=imp["currency"],
                    default_exchange_rate=imp["default_exchange_rate"],
                    notes=imp["notes"],
                    status=ImportStatus.DRAFT.value,
                    is_calculation_stale=True,
                    current_revision=1,
                    created_by_id=actor.user_id,
                )
                session.add(op)
                session.flush()
                imp_by_code[op.code] = op

            line_lookup_by_imp: dict[str, dict[str, str]] = {}
            line_orders: dict[str, int] = {}
            for ln in payload.lines:
                op = imp_by_code[ln["import_code"]]
                prod = prod_by_sku[ln["sku"]]
                next_ord = line_orders.get(op.code, len(op.lines)) + 1
                line_orders[op.code] = next_ord
                lid = str(uuid.uuid4())
                sub_orig = ln["quantity"] * ln["unit_price_origin"]
                sub_clp = round_clp(sub_orig * ln["exchange_rate"])
                line_model = ImportLineModel(
                    id=lid,
                    operation_id=op.id,
                    line_order=next_ord,
                    product_id=prod.id,
                    sku_snapshot=prod.sku,
                    product_name_snapshot=prod.name,
                    unit_of_measure_snapshot=prod.unit_of_measure,
                    lot_code=ln["lot_code"],
                    quantity=ln["quantity"],
                    unit_price_origin=ln["unit_price_origin"],
                    currency=ln["currency"],
                    exchange_rate=ln["exchange_rate"],
                    exchange_rate_date=ln["exchange_rate_date"],
                    unit_weight=ln["unit_weight"]
                    if ln["unit_weight"] is not None
                    else prod.unit_weight,
                    weight_unit=ln["weight_unit"],
                    unit_volume=ln["unit_volume"]
                    if ln["unit_volume"] is not None
                    else prod.unit_volume,
                    volume_unit=ln["volume_unit"],
                    subtotal_origin=sub_orig,
                    subtotal_clp=sub_clp,
                )
                session.add(line_model)
                op.is_calculation_stale = True
                lu = line_lookup_by_imp.setdefault(op.code, {})
                lu[f"{prod.sku.upper()}:{ln['lot_code'].upper()}"] = lid
                lu[ln["lot_code"].upper()] = lid
            session.flush()

            for ex in payload.expenses:
                op = imp_by_code[ex["import_code"]]
                converted = round_clp(ex["amount_origin"] * ex["exchange_rate"])
                exp_model = ImportExpenseModel(
                    operation_id=op.id,
                    category=ex["category"].value,
                    description=ex["description"],
                    amount_origin=ex["amount_origin"],
                    currency=ex["currency"],
                    exchange_rate=ex["exchange_rate"],
                    expense_date=ex["expense_date"],
                    document_ref=ex["document_ref"],
                    include_in_cost=ex["include_in_cost"],
                    proration_method=ex["proration_method"].value,
                    applies_to_all=ex["applies_to_all"],
                    converted_clp=converted,
                )
                session.add(exp_model)
                session.flush()
                op.is_calculation_stale = True
                if not ex["applies_to_all"]:
                    lu = line_lookup_by_imp.get(op.code, {})
                    for tok in ex["eligible_tokens"]:
                        target_lid = lu.get(tok)
                        if target_lid:
                            session.add(
                                ExpenseEligibleLineModel(
                                    expense_id=exp_model.id, line_id=target_lid
                                )
                            )

            report = ExcelImportReport(
                source_filename=preview.source_path.name,
                suppliers_created=len(payload.suppliers),
                products_created=len(payload.products),
                imports_created=len(payload.imports),
                lines_created=len(payload.lines),
                expenses_created=len(payload.expenses),
            )
            record_audit(
                session,
                actor,
                entity_type="excel_import",
                entity_id=preview.source_path.name,
                action=AuditAction.EXCEL_IMPORT,
                new_values={
                    "suppliers": report.suppliers_created,
                    "products": report.products_created,
                    "imports": report.imports_created,
                    "lines": report.lines_created,
                    "expenses": report.expenses_created,
                },
                summary=f"Importación Excel transaccional desde {preview.source_path.name}",
            )
            return report

    def export_catalogs(self, actor: Actor, output_path: Path) -> Path:
        require_permission(actor, Permission.WRITE_OPERATIONS)
        wb = Workbook()
        ws_sup = wb.active
        ws_sup.title = "Proveedores"
        sups = self._suppliers.list_suppliers()
        style_sheet_table(
            ws_sup,
            [
                "Código",
                "Nombre",
                "País",
                "Contacto",
                "Email",
                "Teléfono",
                "Activo",
                "Observaciones",
            ],
            [
                [
                    s.code,
                    s.name,
                    s.country,
                    s.contact_name,
                    s.contact_email,
                    s.contact_phone,
                    "SI" if s.is_active else "NO",
                    s.notes,
                ]
                for s in sups
            ],
        )

        ws_prod = wb.create_sheet("Productos")
        prods = self._products.list_products()
        style_sheet_table(
            ws_prod,
            [
                "SKU",
                "Nombre",
                "Descripción",
                "Categoría",
                "Unidad",
                "Peso Unit.",
                "Unid. Peso",
                "Volumen Unit.",
                "Unid. Vol.",
                "Activo",
            ],
            [
                [
                    p.sku,
                    p.name,
                    p.description,
                    p.category,
                    p.unit_of_measure,
                    p.unit_weight,
                    p.weight_unit,
                    p.unit_volume,
                    p.volume_unit,
                    "SI" if p.is_active else "NO",
                ]
                for p in prods
            ],
        )
        output_path.parent.mkdir(parents=True, exist_ok=True)
        wb.save(output_path)
        with self._db.session() as session:
            record_audit(
                session,
                actor,
                entity_type="excel_export",
                entity_id=output_path.name,
                action=AuditAction.EXCEL_EXPORT,
                summary=f"Exportación de catálogos a {output_path.name}",
            )
        return output_path

    def export_import_operation(
        self,
        actor: Actor,
        operation_id: str,
        output_path: Path,
        version_id: str | None = None,
    ) -> Path:
        """Export full reconciled import calculation, line costs, SKU summary, and allocations."""
        require_permission(actor, Permission.WRITE_OPERATIONS)
        detail = self._imports.get_operation_detail(operation_id)
        ver = (
            self._imports.get_calculation_version(version_id)
            if version_id
            else detail.active_version
        )

        wb = Workbook()
        ws_sum = wb.active
        ws_sum.title = "Resumen"
        summary_rows: list[list[Any]] = [
            ["Código Operación", detail.header.code],
            ["Proveedor", detail.header.supplier_name],
            ["Referencia", detail.header.reference],
            ["Fecha Operación", detail.header.operation_date.isoformat()],
            ["Moneda Principal", detail.header.currency],
            ["Tipo Cambio Referencial", detail.header.default_exchange_rate],
            ["Estado", detail.header.status.value],
            ["Revisión", detail.header.current_revision],
        ]
        if ver is not None:
            summary_rows.extend(
                [
                    ["Versión de Cálculo", f"v{ver.version_number}"],
                    ["Versión Algoritmo", ver.algorithm_version],
                    [
                        "Naturaleza Costo",
                        "Efectivo" if ver.cost_nature == CostNature.EFFECTIVE else "Estimado",
                    ],
                    ["Congelada", "SI" if ver.is_frozen else "NO"],
                    ["Total Mercancía (CLP)", ver.total_merchandise_clp],
                    ["Gastos Incluidos (CLP)", ver.total_included_expenses_clp],
                    ["Gastos Excluidos (CLP)", ver.total_excluded_expenses_clp],
                    ["Costo Total Importación (CLP)", ver.grand_total_cost_clp],
                    ["Diferencia Conciliación (CLP)", ver.reconciliation_diff_clp],
                    ["Conciliado", "SI" if ver.is_reconciled else "NO"],
                ]
            )
        style_sheet_table(ws_sum, ["Concepto", "Valor"], summary_rows)

        ws_lines = wb.create_sheet("Costos_Lineas")
        if ver is not None:
            line_rows = [
                [
                    lr.sku,
                    lr.product_name,
                    lr.lot_code,
                    lr.quantity,
                    lr.unit_of_measure,
                    lr.currency,
                    lr.unit_price_origin,
                    lr.exchange_rate,
                    lr.subtotal_origin,
                    lr.subtotal_clp,
                    lr.total_allocated_expenses_clp,
                    lr.total_cost_clp,
                    lr.unit_cost_clp,
                ]
                for lr in ver.line_results
            ]
            line_rows.append(
                [
                    "TOTAL",
                    "",
                    "",
                    "",
                    "",
                    "CLP",
                    "",
                    "",
                    "",
                    ver.total_merchandise_clp,
                    ver.total_included_expenses_clp,
                    ver.grand_total_cost_clp,
                    "",
                ]
            )
        else:
            line_rows = [
                [
                    ln.sku,
                    ln.product_name,
                    ln.lot_code,
                    ln.quantity,
                    ln.unit_of_measure,
                    ln.currency,
                    ln.unit_price_origin,
                    ln.exchange_rate,
                    ln.subtotal_origin,
                    ln.subtotal_clp,
                    0,
                    ln.subtotal_clp,
                    "",
                ]
                for ln in detail.lines
            ]
        style_sheet_table(
            ws_lines,
            [
                "SKU",
                "Producto",
                "Lote",
                "Cantidad",
                "Unidad",
                "Moneda",
                "Precio Unit. Origen",
                "Tipo Cambio",
                "Subtotal Origen",
                "Subtotal CLP",
                "Gastos Asignados CLP",
                "Costo Total CLP",
                "Costo Unitario CLP",
            ],
            line_rows,
        )

        ws_sku = wb.create_sheet("Consolidado_SKU")
        sku_rows = (
            [
                [
                    s.sku,
                    s.product_name,
                    s.unit_of_measure,
                    s.line_count,
                    s.total_quantity,
                    s.total_merchandise_clp,
                    s.total_allocated_expenses_clp,
                    s.total_cost_clp,
                    s.weighted_unit_cost_clp,
                ]
                for s in ver.sku_summaries
            ]
            if ver
            else []
        )
        style_sheet_table(
            ws_sku,
            [
                "SKU",
                "Producto",
                "Unidad",
                "Líneas",
                "Cantidad Total",
                "Mercancía CLP",
                "Gastos Asignados CLP",
                "Costo Total CLP",
                "Costo Unit. Ponderado CLP",
            ],
            sku_rows,
        )

        ws_alloc = wb.create_sheet("Distribucion_Gastos")
        line_label_map = {ln.id: f"{ln.sku} ({ln.lot_code})" for ln in detail.lines}
        alloc_rows = (
            [
                [
                    EXPENSE_CATEGORY_LABELS.get(a.expense_category, a.expense_category.value),
                    a.expense_description,
                    PRORATION_METHOD_LABELS.get(a.proration_method, a.proration_method.value),
                    "SI" if a.include_in_cost else "NO",
                    line_label_map.get(a.line_id, a.line_id),
                    "SI" if a.eligible else "NO",
                    a.base_value,
                    a.proportion,
                    a.allocated_clp,
                ]
                for a in ver.allocations
            ]
            if ver
            else []
        )
        style_sheet_table(
            ws_alloc,
            [
                "Categoría",
                "Descripción Gasto",
                "Base Prorrateo",
                "Incluido en Costo",
                "Línea (SKU / Lote)",
                "Elegible",
                "Base Línea",
                "Proporción",
                "Monto Asignado CLP",
            ],
            alloc_rows,
        )

        output_path.parent.mkdir(parents=True, exist_ok=True)
        wb.save(output_path)
        with self._db.session() as session:
            record_audit(
                session,
                actor,
                entity_type="import_operation",
                entity_id=operation_id,
                action=AuditAction.EXCEL_EXPORT,
                related_version_id=ver.id if ver else None,
                summary=f"Exportación Excel de {detail.header.code} a {output_path.name}",
            )
        return output_path

    def export_quotation_comparison(self, actor: Actor, group_id: str, output_path: Path) -> Path:
        require_permission(actor, Permission.WRITE_OPERATIONS)
        comp = self._quotations.compare_group(group_id)
        wb = Workbook()

        ws_alt = wb.active
        ws_alt.title = "Resumen_Alternativas"
        style_sheet_table(
            ws_alt,
            [
                "Ranking",
                "Alternativa",
                "Proveedor",
                "Moneda Origen",
                "Validez",
                "Mercancía CLP",
                "Gastos Incluidos CLP",
                "Costo Total Estimado CLP",
                "Dif. vs Mejor CLP",
                "Dif. vs Mejor (%)",
            ],
            [
                [
                    a.rank,
                    a.name,
                    a.supplier_name,
                    a.currency,
                    a.valid_until.isoformat() if a.valid_until else "",
                    a.total_merchandise_clp,
                    a.total_included_expenses_clp,
                    a.grand_total_cost_clp,
                    a.diff_vs_best_clp,
                    (a.diff_vs_best_pct * Decimal("100"))
                    if a.diff_vs_best_pct is not None
                    else "No aplicable",
                ]
                for a in comp.alternatives
            ],
        )

        ws_sku = wb.create_sheet("Comparacion_SKU")
        sku_rows: list[list[Any]] = []
        for row in comp.sku_rows:
            for e in row.entries:
                sku_rows.append(
                    [
                        row.sku,
                        row.product_name,
                        e.alternative_name,
                        e.quantity,
                        e.unit_of_measure,
                        e.unit_cost_clp,
                        e.total_cost_clp,
                        e.diff_unit_vs_best_clp,
                        (e.diff_unit_vs_best_pct * Decimal("100"))
                        if e.diff_unit_vs_best_pct is not None
                        else "No aplicable",
                        "SI" if row.has_quantity_mismatch else "NO",
                        "SI" if row.has_unit_mismatch else "NO",
                    ]
                )
        style_sheet_table(
            ws_sku,
            [
                "SKU",
                "Producto",
                "Alternativa",
                "Cantidad",
                "Unidad",
                "Costo Unit. Estimado CLP",
                "Costo Total Estimado CLP",
                "Dif. Unit. vs Mejor CLP",
                "Dif. Unit. (%)",
                "Cantidades Distintas",
                "Unidades Distintas",
            ],
            sku_rows,
        )

        ws_warn = wb.create_sheet("Advertencias")
        style_sheet_table(
            ws_warn,
            ["Código", "Advertencia"],
            [[w.code, w.message] for w in comp.warnings],
        )

        output_path.parent.mkdir(parents=True, exist_ok=True)
        wb.save(output_path)
        with self._db.session() as session:
            record_audit(
                session,
                actor,
                entity_type="quotation_group",
                entity_id=group_id,
                action=AuditAction.EXCEL_EXPORT,
                summary=f"Exportación comparativa de cotizaciones '{comp.group_name}'",
            )
        return output_path

    def export_commercial_scenarios(
        self, actor: Actor, output_path: Path, operation_id: str | None = None
    ) -> Path:
        require_permission(actor, Permission.WRITE_OPERATIONS)
        scenarios = self._commercial.list_scenarios(operation_id=operation_id)
        wb = Workbook()
        ws = wb.active
        ws.title = "Escenarios_Comerciales"
        style_sheet_table(
            ws,
            [
                "Escenario",
                "SKU",
                "Lote",
                "Costo Unitario CLP",
                "Precio Neto Venta CLP",
                "Utilidad Bruta Unit. CLP",
                "Margen Bruto (%)",
                "Markup (%)",
                "Unidades Estimadas",
                "Utilidad Bruta Total CLP",
                "Nota Legal",
            ],
            [
                [
                    s.name,
                    s.sku,
                    s.lot_code or "Consolidado",
                    s.unit_cost_clp,
                    s.effective_net_sale_price_clp,
                    s.gross_profit_unit_clp,
                    (s.gross_margin * Decimal("100"))
                    if s.gross_margin is not None
                    else "No aplicable",
                    (s.markup * Decimal("100")) if s.markup is not None else "No aplicable",
                    s.estimated_units,
                    s.gross_profit_total_clp,
                    GROSS_PROFIT_DISCLAIMER,
                ]
                for s in scenarios
            ],
        )
        output_path.parent.mkdir(parents=True, exist_ok=True)
        wb.save(output_path)
        with self._db.session() as session:
            record_audit(
                session,
                actor,
                entity_type="commercial_scenario",
                entity_id=operation_id or "all",
                action=AuditAction.EXCEL_EXPORT,
                summary=f"Exportación de escenarios comerciales a {output_path.name}",
            )
        return output_path
