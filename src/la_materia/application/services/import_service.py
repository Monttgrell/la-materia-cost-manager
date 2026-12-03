"""Import operations, lines/lots, expenses, proration calculation, versioning, close/reopen."""

from __future__ import annotations

import json
import uuid
from dataclasses import dataclass, field
from datetime import UTC, date, datetime
from decimal import Decimal
from typing import Any

from sqlalchemy import desc, or_, select
from sqlalchemy.orm import Session, joinedload

from la_materia.application.audit import record_audit, serialize_audit_payload
from la_materia.application.security import Actor, Permission, require_permission
from la_materia.domain.proration import ExpenseInput, LineInput, ProrationEngine
from la_materia.domain.rounding import round_clp
from la_materia.infrastructure.db.models import (
    CalculationAllocationModel,
    CalculationLineResultModel,
    CalculationSkuSummaryModel,
    CalculationVersionModel,
    ExpenseEligibleLineModel,
    ImportExpenseModel,
    ImportLineModel,
    ImportOperationModel,
    ProductModel,
    SupplierModel,
)
from la_materia.infrastructure.db.session import DatabaseManager
from la_materia.shared.enums import (
    AuditAction,
    CostNature,
    ExpenseCategory,
    ImportStatus,
    OperationType,
    ProrationMethod,
)
from la_materia.shared.exceptions import (
    ConcurrencyError,
    ConflictError,
    NotFoundError,
    ValidationError,
)


@dataclass(frozen=True)
class LineDraftInput:
    product_id: str
    lot_code: str
    quantity: Decimal
    unit_price_origin: Decimal
    currency: str
    exchange_rate: Decimal
    exchange_rate_date: date | None = None
    unit_weight: Decimal | None = None
    weight_unit: str = "kg"
    unit_volume: Decimal | None = None
    volume_unit: str = "m3"
    line_id: str | None = None  # Optional stable client/existing ID


@dataclass(frozen=True)
class ExpenseDraftInput:
    category: ExpenseCategory
    description: str
    amount_origin: Decimal
    currency: str
    exchange_rate: Decimal
    expense_date: date | None = None
    document_ref: str = ""
    include_in_cost: bool = True
    proration_method: ProrationMethod = ProrationMethod.VALUE
    applies_to_all: bool = True
    eligible_line_ids: tuple[str, ...] = ()
    expense_id: str | None = None


@dataclass(frozen=True)
class ImportSummaryDTO:
    id: str
    code: str
    operation_type: OperationType
    quotation_group_id: str | None
    supplier_id: str
    supplier_name: str
    reference: str
    operation_date: date
    arrival_date: date | None
    valid_until: date | None
    currency: str
    default_exchange_rate: Decimal
    notes: str
    status: ImportStatus
    is_calculation_stale: bool
    current_revision: int
    active_version_id: str | None
    line_count: int
    expense_count: int
    grand_total_cost_clp: Decimal | None
    row_version: int


@dataclass(frozen=True)
class ImportLineDTO:
    id: str
    line_order: int
    product_id: str
    sku: str
    product_name: str
    unit_of_measure: str
    lot_code: str
    quantity: Decimal
    unit_price_origin: Decimal
    currency: str
    exchange_rate: Decimal
    exchange_rate_date: date | None
    unit_weight: Decimal | None
    weight_unit: str
    unit_volume: Decimal | None
    volume_unit: str
    subtotal_origin: Decimal
    subtotal_clp: Decimal


@dataclass(frozen=True)
class ImportExpenseDTO:
    id: str
    category: ExpenseCategory
    description: str
    amount_origin: Decimal
    currency: str
    exchange_rate: Decimal
    expense_date: date | None
    document_ref: str
    include_in_cost: bool
    proration_method: ProrationMethod
    applies_to_all: bool
    eligible_line_ids: tuple[str, ...]
    converted_clp: Decimal


@dataclass(frozen=True)
class CalcLineResultDTO:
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
    total_allocated_expenses_clp: Decimal
    total_cost_clp: Decimal
    unit_cost_clp: Decimal
    allocations_by_category: dict[str, Decimal]


@dataclass(frozen=True)
class CalcAllocationDTO:
    expense_id: str
    expense_category: ExpenseCategory
    expense_description: str
    proration_method: ProrationMethod
    include_in_cost: bool
    line_id: str
    eligible: bool
    base_value: Decimal
    proportion: Decimal
    allocated_clp: Decimal


@dataclass(frozen=True)
class CalcSkuSummaryDTO:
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
class CalcVersionDetailDTO:
    id: str
    operation_id: str
    version_number: int
    revision_number: int
    algorithm_version: str
    cost_nature: CostNature
    is_frozen: bool
    total_merchandise_clp: Decimal
    total_included_expenses_clp: Decimal
    total_excluded_expenses_clp: Decimal
    grand_total_cost_clp: Decimal
    reconciliation_diff_clp: Decimal
    is_reconciled: bool
    calculated_at: datetime
    warnings: list[dict[str, Any]]
    line_results: list[CalcLineResultDTO]
    allocations: list[CalcAllocationDTO]
    sku_summaries: list[CalcSkuSummaryDTO]


@dataclass(frozen=True)
class CalcVersionBriefDTO:
    id: str
    version_number: int
    revision_number: int
    algorithm_version: str
    cost_nature: CostNature
    is_frozen: bool
    grand_total_cost_clp: Decimal
    calculated_at: datetime


@dataclass(frozen=True)
class ImportDetailDTO:
    header: ImportSummaryDTO
    lines: list[ImportLineDTO]
    expenses: list[ImportExpenseDTO]
    active_version: CalcVersionDetailDTO | None
    versions: list[CalcVersionBriefDTO] = field(default_factory=list)


def _to_version_detail(v: CalculationVersionModel) -> CalcVersionDetailDTO:
    line_results = []
    for lr in v.line_results:
        raw_cats = json.loads(lr.allocations_by_category_json or "{}")
        cat_map = {k: Decimal(str(val)) for k, val in raw_cats.items()}
        line_results.append(
            CalcLineResultDTO(
                line_id=lr.line_id,
                product_id=lr.product_id,
                sku=lr.sku,
                product_name=lr.product_name,
                lot_code=lr.lot_code,
                quantity=lr.quantity,
                unit_of_measure=lr.unit_of_measure,
                currency=lr.currency,
                exchange_rate=lr.exchange_rate,
                unit_price_origin=lr.unit_price_origin,
                subtotal_origin=lr.subtotal_origin,
                subtotal_clp=lr.subtotal_clp,
                total_allocated_expenses_clp=lr.total_allocated_expenses_clp,
                total_cost_clp=lr.total_cost_clp,
                unit_cost_clp=lr.unit_cost_clp,
                allocations_by_category=cat_map,
            )
        )
    allocations = [
        CalcAllocationDTO(
            expense_id=a.expense_id,
            expense_category=ExpenseCategory(a.expense_category),
            expense_description=a.expense_description,
            proration_method=ProrationMethod(a.proration_method),
            include_in_cost=a.include_in_cost,
            line_id=a.line_id,
            eligible=a.eligible,
            base_value=a.base_value,
            proportion=a.proportion,
            allocated_clp=a.allocated_clp,
        )
        for a in v.allocations
    ]
    sku_summaries = [
        CalcSkuSummaryDTO(
            sku=s.sku,
            product_name=s.product_name,
            unit_of_measure=s.unit_of_measure,
            line_count=s.line_count,
            total_quantity=s.total_quantity,
            total_merchandise_clp=s.total_merchandise_clp,
            total_allocated_expenses_clp=s.total_allocated_expenses_clp,
            total_cost_clp=s.total_cost_clp,
            weighted_unit_cost_clp=s.weighted_unit_cost_clp,
        )
        for s in v.sku_summaries
    ]
    return CalcVersionDetailDTO(
        id=v.id,
        operation_id=v.operation_id,
        version_number=v.version_number,
        revision_number=v.revision_number,
        algorithm_version=v.algorithm_version,
        cost_nature=CostNature(v.cost_nature),
        is_frozen=v.is_frozen,
        total_merchandise_clp=v.total_merchandise_clp,
        total_included_expenses_clp=v.total_included_expenses_clp,
        total_excluded_expenses_clp=v.total_excluded_expenses_clp,
        grand_total_cost_clp=v.grand_total_cost_clp,
        reconciliation_diff_clp=v.reconciliation_diff_clp,
        is_reconciled=v.is_reconciled,
        calculated_at=v.calculated_at,
        warnings=json.loads(v.warnings_json or "[]"),
        line_results=line_results,
        allocations=allocations,
        sku_summaries=sku_summaries,
    )


def _to_summary_dto(op: ImportOperationModel) -> ImportSummaryDTO:
    active_total: Decimal | None = None
    if op.active_version_id:
        for v in op.versions:
            if v.id == op.active_version_id:
                active_total = v.grand_total_cost_clp
                break
    return ImportSummaryDTO(
        id=op.id,
        code=op.code,
        operation_type=OperationType(op.operation_type),
        quotation_group_id=op.quotation_group_id,
        supplier_id=op.supplier_id,
        supplier_name=op.supplier.name if op.supplier else "",
        reference=op.reference,
        operation_date=op.operation_date,
        arrival_date=op.arrival_date,
        valid_until=op.valid_until,
        currency=op.currency,
        default_exchange_rate=op.default_exchange_rate,
        notes=op.notes,
        status=ImportStatus(op.status),
        is_calculation_stale=op.is_calculation_stale,
        current_revision=op.current_revision,
        active_version_id=op.active_version_id,
        line_count=len(op.lines),
        expense_count=len(op.expenses),
        grand_total_cost_clp=active_total,
        row_version=op.row_version,
    )


class ImportService:
    def __init__(self, db: DatabaseManager) -> None:
        self._db = db

    def list_operations(
        self,
        operation_type: OperationType = OperationType.IMPORT,
        search: str = "",
        supplier_id: str | None = None,
        status: ImportStatus | None = None,
        date_from: date | None = None,
        date_to: date | None = None,
        sku_filter: str = "",
        quotation_group_id: str | None = None,
    ) -> list[ImportSummaryDTO]:
        with self._db.session() as session:
            stmt = (
                select(ImportOperationModel)
                .options(
                    joinedload(ImportOperationModel.supplier),
                    joinedload(ImportOperationModel.lines),
                    joinedload(ImportOperationModel.expenses),
                    joinedload(ImportOperationModel.versions),
                )
                .where(ImportOperationModel.operation_type == operation_type.value)
                .order_by(
                    desc(ImportOperationModel.operation_date),
                    desc(ImportOperationModel.created_at),
                )
            )
            if quotation_group_id is not None:
                stmt = stmt.where(ImportOperationModel.quotation_group_id == quotation_group_id)
            if supplier_id:
                stmt = stmt.where(ImportOperationModel.supplier_id == supplier_id)
            if status:
                stmt = stmt.where(ImportOperationModel.status == status.value)
            if date_from:
                stmt = stmt.where(ImportOperationModel.operation_date >= date_from)
            if date_to:
                stmt = stmt.where(ImportOperationModel.operation_date <= date_to)
            if search and search.strip():
                pat = f"%{search.strip()}%"
                stmt = stmt.join(ImportOperationModel.supplier).where(
                    or_(
                        ImportOperationModel.code.ilike(pat),
                        ImportOperationModel.reference.ilike(pat),
                        SupplierModel.name.ilike(pat),
                    )
                )
            if sku_filter and sku_filter.strip():
                pat = f"%{sku_filter.strip()}%"
                stmt = stmt.where(
                    ImportOperationModel.lines.any(ImportLineModel.sku_snapshot.ilike(pat))
                )
            ops = session.scalars(stmt).unique().all()
            return [_to_summary_dto(op) for op in ops]

    def _load_operation_full(self, session: Session, operation_id: str) -> ImportOperationModel:
        stmt = (
            select(ImportOperationModel)
            .options(
                joinedload(ImportOperationModel.supplier),
                joinedload(ImportOperationModel.lines),
                joinedload(ImportOperationModel.expenses).joinedload(
                    ImportExpenseModel.eligible_links
                ),
                joinedload(ImportOperationModel.versions).joinedload(
                    CalculationVersionModel.line_results
                ),
                joinedload(ImportOperationModel.versions).joinedload(
                    CalculationVersionModel.allocations
                ),
                joinedload(ImportOperationModel.versions).joinedload(
                    CalculationVersionModel.sku_summaries
                ),
            )
            .where(ImportOperationModel.id == operation_id)
        )
        op = session.scalars(stmt).unique().first()
        if op is None:
            raise NotFoundError("Operación de importación no encontrada.")
        return op

    def get_operation_detail(self, operation_id: str) -> ImportDetailDTO:
        with self._db.session() as session:
            op = self._load_operation_full(session, operation_id)
            lines = [
                ImportLineDTO(
                    id=ln.id,
                    line_order=ln.line_order,
                    product_id=ln.product_id,
                    sku=ln.sku_snapshot,
                    product_name=ln.product_name_snapshot,
                    unit_of_measure=ln.unit_of_measure_snapshot,
                    lot_code=ln.lot_code,
                    quantity=ln.quantity,
                    unit_price_origin=ln.unit_price_origin,
                    currency=ln.currency,
                    exchange_rate=ln.exchange_rate,
                    exchange_rate_date=ln.exchange_rate_date,
                    unit_weight=ln.unit_weight,
                    weight_unit=ln.weight_unit,
                    unit_volume=ln.unit_volume,
                    volume_unit=ln.volume_unit,
                    subtotal_origin=ln.subtotal_origin,
                    subtotal_clp=ln.subtotal_clp,
                )
                for ln in op.lines
            ]
            expenses = [
                ImportExpenseDTO(
                    id=ex.id,
                    category=ExpenseCategory(ex.category),
                    description=ex.description,
                    amount_origin=ex.amount_origin,
                    currency=ex.currency,
                    exchange_rate=ex.exchange_rate,
                    expense_date=ex.expense_date,
                    document_ref=ex.document_ref,
                    include_in_cost=ex.include_in_cost,
                    proration_method=ProrationMethod(ex.proration_method),
                    applies_to_all=ex.applies_to_all,
                    eligible_line_ids=tuple(link.line_id for link in ex.eligible_links),
                    converted_clp=ex.converted_clp,
                )
                for ex in op.expenses
            ]
            active_ver: CalcVersionDetailDTO | None = None
            versions_brief: list[CalcVersionBriefDTO] = []
            for v in op.versions:
                versions_brief.append(
                    CalcVersionBriefDTO(
                        id=v.id,
                        version_number=v.version_number,
                        revision_number=v.revision_number,
                        algorithm_version=v.algorithm_version,
                        cost_nature=CostNature(v.cost_nature),
                        is_frozen=v.is_frozen,
                        grand_total_cost_clp=v.grand_total_cost_clp,
                        calculated_at=v.calculated_at,
                    )
                )
                if v.id == op.active_version_id:
                    active_ver = _to_version_detail(v)
            return ImportDetailDTO(
                header=_to_summary_dto(op),
                lines=lines,
                expenses=expenses,
                active_version=active_ver,
                versions=versions_brief,
            )

    def get_calculation_version(self, version_id: str) -> CalcVersionDetailDTO:
        with self._db.session() as session:
            stmt = (
                select(CalculationVersionModel)
                .options(
                    joinedload(CalculationVersionModel.line_results),
                    joinedload(CalculationVersionModel.allocations),
                    joinedload(CalculationVersionModel.sku_summaries),
                )
                .where(CalculationVersionModel.id == version_id)
            )
            ver = session.scalars(stmt).unique().first()
            if ver is None:
                raise NotFoundError("Versión de cálculo no encontrada.")
            return _to_version_detail(ver)

    def create_operation(
        self,
        actor: Actor,
        code: str,
        supplier_id: str,
        operation_date: date,
        currency: str = "USD",
        default_exchange_rate: Decimal = Decimal("1"),
        reference: str = "",
        arrival_date: date | None = None,
        valid_until: date | None = None,
        notes: str = "",
        operation_type: OperationType = OperationType.IMPORT,
        quotation_group_id: str | None = None,
    ) -> ImportSummaryDTO:
        require_permission(actor, Permission.WRITE_OPERATIONS)
        clean_code = (code or "").strip().upper()
        clean_curr = (currency or "").strip().upper()
        if not clean_code:
            raise ValidationError("El código de la operación es obligatorio.")
        if len(clean_curr) < 3:
            raise ValidationError("La moneda principal es inválida.")
        if default_exchange_rate <= 0:
            raise ValidationError("El tipo de cambio referencial debe ser positivo.")
        if clean_curr == "CLP" and default_exchange_rate != Decimal("1"):
            raise ValidationError("Para moneda CLP el tipo de cambio debe ser 1.")

        with self._db.session() as session:
            if session.scalar(
                select(ImportOperationModel).where(ImportOperationModel.code == clean_code)
            ):
                raise ConflictError(f"Ya existe una operación con código '{clean_code}'.")
            sup = session.get(SupplierModel, supplier_id)
            if sup is None:
                raise NotFoundError("Proveedor seleccionado no existe.")

            op = ImportOperationModel(
                code=clean_code,
                operation_type=operation_type.value,
                quotation_group_id=quotation_group_id,
                supplier_id=supplier_id,
                reference=(reference or "").strip(),
                operation_date=operation_date,
                arrival_date=arrival_date,
                valid_until=valid_until,
                currency=clean_curr,
                default_exchange_rate=default_exchange_rate,
                notes=(notes or "").strip(),
                status=ImportStatus.DRAFT.value,
                is_calculation_stale=True,
                current_revision=1,
                created_by_id=actor.user_id,
            )
            session.add(op)
            session.flush()
            record_audit(
                session,
                actor,
                entity_type="import_operation",
                entity_id=op.id,
                action=AuditAction.CREATE,
                new_values={
                    "code": op.code,
                    "type": op.operation_type,
                    "supplier_id": op.supplier_id,
                    "currency": op.currency,
                },
                summary=f"Creación de {op.operation_type} {op.code}",
            )
            op_full = self._load_operation_full(session, op.id)
            return _to_summary_dto(op_full)

    def update_operation_header(
        self,
        actor: Actor,
        operation_id: str,
        code: str,
        supplier_id: str,
        operation_date: date,
        currency: str,
        default_exchange_rate: Decimal,
        reference: str = "",
        arrival_date: date | None = None,
        valid_until: date | None = None,
        notes: str = "",
        expected_row_version: int | None = None,
    ) -> ImportSummaryDTO:
        require_permission(actor, Permission.WRITE_OPERATIONS)
        clean_code = (code or "").strip().upper()
        clean_curr = (currency or "").strip().upper()
        if not clean_code:
            raise ValidationError("El código de la operación es obligatorio.")
        if default_exchange_rate <= 0:
            raise ValidationError("El tipo de cambio debe ser positivo.")
        if clean_curr == "CLP" and default_exchange_rate != Decimal("1"):
            raise ValidationError("Para moneda CLP el tipo de cambio debe ser 1.")

        with self._db.session() as session:
            op = self._load_operation_full(session, operation_id)
            if op.status == ImportStatus.CLOSED.value:
                raise ConflictError(
                    "No se puede modificar una operación cerrada. Reábrala primero."
                )
            if expected_row_version is not None and op.row_version != expected_row_version:
                raise ConcurrencyError(
                    "La operación fue modificada por otro proceso. Recargue antes de guardar."
                )
            dup = session.scalar(
                select(ImportOperationModel).where(
                    ImportOperationModel.code == clean_code,
                    ImportOperationModel.id != operation_id,
                )
            )
            if dup is not None:
                raise ConflictError(f"Ya existe otra operación con código '{clean_code}'.")
            if session.get(SupplierModel, supplier_id) is None:
                raise NotFoundError("Proveedor seleccionado no existe.")

            old_vals = {
                "code": op.code,
                "supplier_id": op.supplier_id,
                "reference": op.reference,
                "currency": op.currency,
                "default_exchange_rate": op.default_exchange_rate,
            }
            op.code = clean_code
            op.supplier_id = supplier_id
            op.reference = (reference or "").strip()
            op.operation_date = operation_date
            op.arrival_date = arrival_date
            op.valid_until = valid_until
            op.currency = clean_curr
            op.default_exchange_rate = default_exchange_rate
            op.notes = (notes or "").strip()
            op.row_version += 1
            if op.status == ImportStatus.CALCULATED.value:
                op.is_calculation_stale = True

            session.flush()
            record_audit(
                session,
                actor,
                entity_type="import_operation",
                entity_id=op.id,
                action=AuditAction.UPDATE,
                old_values=old_vals,
                new_values={
                    "code": op.code,
                    "supplier_id": op.supplier_id,
                    "reference": op.reference,
                    "currency": op.currency,
                    "default_exchange_rate": op.default_exchange_rate,
                },
                summary=f"Edición de encabezado {op.code}",
            )
            op = self._load_operation_full(session, op.id)
            return _to_summary_dto(op)

    def save_lines_and_expenses(
        self,
        actor: Actor,
        operation_id: str,
        lines_data: list[LineDraftInput],
        expenses_data: list[ExpenseDraftInput],
    ) -> ImportDetailDTO:
        """Atomically save lines and expenses, marking existing calculation as stale."""
        require_permission(actor, Permission.WRITE_OPERATIONS)

        with self._db.session() as session:
            op = self._load_operation_full(session, operation_id)
            if op.status == ImportStatus.CLOSED.value:
                raise ConflictError(
                    "No se pueden editar líneas ni gastos en una operación cerrada."
                )

            old_snapshot = {
                "line_count": len(op.lines),
                "expense_count": len(op.expenses),
                "expenses": [
                    {
                        "description": ex.description,
                        "amount_origin": ex.amount_origin,
                        "currency": ex.currency,
                        "include_in_cost": ex.include_in_cost,
                        "proration_method": ex.proration_method,
                    }
                    for ex in op.expenses
                ],
            }

            # Load referenced products cleanly
            product_ids = {ld.product_id for ld in lines_data}
            products_by_id: dict[str, ProductModel] = {}
            if product_ids:
                prods = session.scalars(
                    select(ProductModel).where(ProductModel.id.in_(product_ids))
                ).all()
                products_by_id = {p.id: p for p in prods}

            # Clear existing expenses first (to drop scope links cleanly), then lines
            op.expenses.clear()
            session.flush()
            op.lines.clear()
            session.flush()

            new_line_ids: set[str] = set()
            for idx, ld in enumerate(lines_data, start=1):
                prod = products_by_id.get(ld.product_id)
                if prod is None:
                    raise NotFoundError(
                        f"Producto no encontrado en línea #{idx} (id={ld.product_id})."
                    )
                if ld.quantity <= 0:
                    raise ValidationError(
                        f"La cantidad en línea #{idx} ({prod.sku}) debe ser mayor que cero."
                    )
                if ld.unit_price_origin < 0:
                    raise ValidationError(
                        f"El precio unitario en línea #{idx} ({prod.sku}) no puede ser negativo."
                    )
                curr = (ld.currency or "").strip().upper()
                if len(curr) < 3:
                    raise ValidationError(f"Moneda inválida en línea #{idx}.")
                if ld.exchange_rate <= 0:
                    raise ValidationError(f"Tipo de cambio inválido en línea #{idx}.")
                if curr == "CLP" and ld.exchange_rate != Decimal("1"):
                    raise ValidationError(
                        f"En línea #{idx} con moneda CLP el tipo de cambio debe ser 1."
                    )

                lid = ld.line_id or str(uuid.uuid4())
                if lid in new_line_ids:
                    lid = str(uuid.uuid4())
                new_line_ids.add(lid)

                sub_origin = ld.quantity * ld.unit_price_origin
                sub_clp = round_clp(sub_origin * ld.exchange_rate)

                line_model = ImportLineModel(
                    id=lid,
                    operation_id=op.id,
                    line_order=idx,
                    product_id=prod.id,
                    sku_snapshot=prod.sku,
                    product_name_snapshot=prod.name,
                    unit_of_measure_snapshot=prod.unit_of_measure,
                    lot_code=(ld.lot_code or f"LOTE-{idx:03d}").strip(),
                    quantity=ld.quantity,
                    unit_price_origin=ld.unit_price_origin,
                    currency=curr,
                    exchange_rate=ld.exchange_rate,
                    exchange_rate_date=ld.exchange_rate_date,
                    unit_weight=ld.unit_weight,
                    weight_unit=(ld.weight_unit or prod.weight_unit or "kg").strip().lower(),
                    unit_volume=ld.unit_volume,
                    volume_unit=(ld.volume_unit or prod.volume_unit or "m3").strip().lower(),
                    subtotal_origin=sub_origin,
                    subtotal_clp=sub_clp,
                )
                session.add(line_model)
            session.flush()

            new_expense_ids: set[str] = set()
            for idx, ed in enumerate(expenses_data, start=1):
                desc_clean = (ed.description or "").strip()
                if not desc_clean:
                    raise ValidationError(f"La descripción del gasto #{idx} es obligatoria.")
                if ed.amount_origin < 0:
                    raise ValidationError(
                        f"El monto del gasto '{desc_clean}' no puede ser negativo."
                    )
                curr = (ed.currency or "").strip().upper()
                if len(curr) < 3:
                    raise ValidationError(f"Moneda inválida en gasto '{desc_clean}'.")
                if ed.exchange_rate <= 0:
                    raise ValidationError(f"Tipo de cambio inválido en gasto '{desc_clean}'.")
                if curr == "CLP" and ed.exchange_rate != Decimal("1"):
                    raise ValidationError(
                        f"En el gasto '{desc_clean}' con moneda CLP el tipo de cambio debe ser 1."
                    )

                exp_id = ed.expense_id or str(uuid.uuid4())
                if exp_id in new_expense_ids:
                    exp_id = str(uuid.uuid4())
                new_expense_ids.add(exp_id)
                converted = round_clp(ed.amount_origin * ed.exchange_rate)
                cat_enum = ExpenseCategory(ed.category)
                method_enum = ProrationMethod(ed.proration_method)
                exp_model = ImportExpenseModel(
                    id=exp_id,
                    operation_id=op.id,
                    category=cat_enum.value,
                    description=desc_clean,
                    amount_origin=ed.amount_origin,
                    currency=curr,
                    exchange_rate=ed.exchange_rate,
                    expense_date=ed.expense_date,
                    document_ref=(ed.document_ref or "").strip(),
                    include_in_cost=ed.include_in_cost,
                    proration_method=method_enum.value,
                    applies_to_all=ed.applies_to_all,
                    converted_clp=converted,
                )
                session.add(exp_model)
                session.flush()

                if not ed.applies_to_all:
                    if not ed.eligible_line_ids:
                        raise ValidationError(
                            f"El gasto '{desc_clean}' está restringido "
                            "pero no tiene líneas elegibles."
                        )
                    for target_lid in dict.fromkeys(ed.eligible_line_ids):
                        if target_lid not in new_line_ids:
                            raise ValidationError(
                                f"El gasto '{desc_clean}' referencia una línea inexistente."
                            )
                        session.add(
                            ExpenseEligibleLineModel(expense_id=exp_model.id, line_id=target_lid)
                        )

            op.is_calculation_stale = True
            op.row_version += 1
            session.flush()

            new_snapshot = {
                "line_count": len(lines_data),
                "expense_count": len(expenses_data),
                "expenses": [
                    {
                        "description": ed.description,
                        "amount_origin": ed.amount_origin,
                        "currency": ed.currency,
                        "include_in_cost": ed.include_in_cost,
                        "proration_method": ProrationMethod(ed.proration_method).value,
                    }
                    for ed in expenses_data
                ],
            }
            record_audit(
                session,
                actor,
                entity_type="import_operation",
                entity_id=op.id,
                action=AuditAction.UPDATE,
                old_values=old_snapshot,
                new_values=new_snapshot,
                summary=f"Actualización de líneas y gastos en {op.code}",
            )

        return self.get_operation_detail(operation_id)

    def calculate_operation(self, actor: Actor, operation_id: str) -> CalcVersionDetailDTO:
        """Execute pure ProrationEngine and persist an immutable CalculationVersion snapshot."""
        require_permission(actor, Permission.WRITE_OPERATIONS)

        with self._db.session() as session:
            op = self._load_operation_full(session, operation_id)
            if op.status == ImportStatus.CLOSED.value:
                raise ConflictError(
                    "La operación está cerrada y congelada. "
                    "Reábrala para recalcular una nueva revisión."
                )

            domain_lines = [
                LineInput(
                    line_id=ln.id,
                    product_id=ln.product_id,
                    sku=ln.sku_snapshot,
                    product_name=ln.product_name_snapshot,
                    lot_code=ln.lot_code,
                    quantity=ln.quantity,
                    unit_of_measure=ln.unit_of_measure_snapshot,
                    unit_price_origin=ln.unit_price_origin,
                    currency=ln.currency,
                    exchange_rate=ln.exchange_rate,
                    exchange_rate_date=ln.exchange_rate_date,
                    unit_weight=ln.unit_weight,
                    weight_unit=ln.weight_unit,
                    unit_volume=ln.unit_volume,
                    volume_unit=ln.volume_unit,
                )
                for ln in op.lines
            ]
            domain_expenses = [
                ExpenseInput(
                    expense_id=ex.id,
                    category=ExpenseCategory(ex.category),
                    description=ex.description,
                    amount_origin=ex.amount_origin,
                    currency=ex.currency,
                    exchange_rate=ex.exchange_rate,
                    exchange_rate_date=ex.expense_date,
                    document_ref=ex.document_ref,
                    include_in_cost=ex.include_in_cost,
                    proration_method=ProrationMethod(ex.proration_method),
                    eligible_line_ids=(
                        None
                        if ex.applies_to_all
                        else tuple(link.line_id for link in ex.eligible_links)
                    ),
                )
                for ex in op.expenses
            ]

            cost_nature = (
                CostNature.ESTIMATED
                if op.operation_type == OperationType.QUOTATION.value
                else CostNature.EFFECTIVE
            )
            result = ProrationEngine.calculate(
                lines=domain_lines,
                expenses=domain_expenses,
                cost_nature=cost_nature,
            )

            next_version_num = max((v.version_number for v in op.versions), default=0) + 1
            inputs_snapshot = serialize_audit_payload(
                {
                    "operation_code": op.code,
                    "revision": op.current_revision,
                    "lines": [
                        {
                            "line_id": ln.line_id,
                            "sku": ln.sku,
                            "lot_code": ln.lot_code,
                            "quantity": ln.quantity,
                            "unit": ln.unit_of_measure,
                            "unit_price_origin": ln.unit_price_origin,
                            "currency": ln.currency,
                            "exchange_rate": ln.exchange_rate,
                            "unit_weight": ln.unit_weight,
                            "unit_volume": ln.unit_volume,
                        }
                        for ln in domain_lines
                    ],
                    "expenses": [
                        {
                            "expense_id": ex.expense_id,
                            "category": ex.category.value,
                            "description": ex.description,
                            "amount_origin": ex.amount_origin,
                            "currency": ex.currency,
                            "exchange_rate": ex.exchange_rate,
                            "include_in_cost": ex.include_in_cost,
                            "proration_method": ex.proration_method.value,
                            "eligible_line_ids": list(ex.eligible_line_ids)
                            if ex.eligible_line_ids is not None
                            else "ALL",
                        }
                        for ex in domain_expenses
                    ],
                }
            )
            warnings_json = json.dumps(
                [
                    {"code": w.code, "message": w.message, "details": w.details}
                    for w in result.sku_warnings
                ],
                ensure_ascii=False,
            )

            version_model = CalculationVersionModel(
                operation_id=op.id,
                version_number=next_version_num,
                revision_number=op.current_revision,
                algorithm_version=result.algorithm_version,
                cost_nature=result.cost_nature.value,
                is_frozen=False,
                total_merchandise_clp=result.total_merchandise_clp,
                total_included_expenses_clp=result.total_included_expenses_clp,
                total_excluded_expenses_clp=result.total_excluded_expenses_clp,
                grand_total_cost_clp=result.grand_total_cost_clp,
                reconciliation_diff_clp=result.reconciliation_diff_clp,
                is_reconciled=result.is_reconciled,
                inputs_snapshot_json=inputs_snapshot or "{}",
                warnings_json=warnings_json,
                calculated_by_id=actor.user_id,
            )
            session.add(version_model)
            session.flush()

            for lr in result.line_results:
                cats_json = json.dumps(
                    {k.value: format(v, "f") for k, v in lr.allocations_by_category.items()},
                    ensure_ascii=False,
                )
                session.add(
                    CalculationLineResultModel(
                        version_id=version_model.id,
                        line_id=lr.line_id,
                        product_id=lr.product_id,
                        sku=lr.sku,
                        product_name=lr.product_name,
                        lot_code=lr.lot_code,
                        quantity=lr.quantity,
                        unit_of_measure=lr.unit_of_measure,
                        currency=lr.currency,
                        exchange_rate=lr.exchange_rate,
                        unit_price_origin=lr.unit_price_origin,
                        subtotal_origin=lr.subtotal_origin,
                        subtotal_clp=lr.subtotal_clp,
                        total_allocated_expenses_clp=lr.total_allocated_expenses_clp,
                        total_cost_clp=lr.total_cost_clp,
                        unit_cost_clp=lr.unit_cost_clp,
                        allocations_by_category_json=cats_json,
                    )
                )

            for er in result.expense_results:
                for alloc in er.allocations:
                    session.add(
                        CalculationAllocationModel(
                            version_id=version_model.id,
                            expense_id=er.expense_id,
                            expense_category=er.category.value,
                            expense_description=er.description,
                            proration_method=er.proration_method.value,
                            include_in_cost=er.include_in_cost,
                            line_id=alloc.line_id,
                            eligible=alloc.eligible,
                            base_value=alloc.base_value,
                            proportion=alloc.proportion,
                            allocated_clp=alloc.allocated_clp,
                        )
                    )

            for sku_s in result.sku_summaries:
                session.add(
                    CalculationSkuSummaryModel(
                        version_id=version_model.id,
                        sku=sku_s.sku,
                        product_name=sku_s.product_name,
                        unit_of_measure=sku_s.unit_of_measure,
                        line_count=sku_s.line_count,
                        total_quantity=sku_s.total_quantity,
                        total_merchandise_clp=sku_s.total_merchandise_clp,
                        total_allocated_expenses_clp=sku_s.total_allocated_expenses_clp,
                        total_cost_clp=sku_s.total_cost_clp,
                        weighted_unit_cost_clp=sku_s.weighted_unit_cost_clp,
                    )
                )

            op.status = ImportStatus.CALCULATED.value
            op.is_calculation_stale = False
            op.active_version_id = version_model.id
            op.row_version += 1
            session.flush()

            record_audit(
                session,
                actor,
                entity_type="import_operation",
                entity_id=op.id,
                action=AuditAction.CALCULATE,
                new_values={
                    "version_number": version_model.version_number,
                    "revision_number": version_model.revision_number,
                    "grand_total_cost_clp": version_model.grand_total_cost_clp,
                    "is_reconciled": version_model.is_reconciled,
                },
                related_version_id=version_model.id,
                summary=f"Cálculo v{version_model.version_number} de {op.code}",
            )
            ver_id = version_model.id

        return self.get_calculation_version(ver_id)

    def close_operation(self, actor: Actor, operation_id: str) -> ImportSummaryDTO:
        """Freeze the active calculation version and mark operation as CLOSED."""
        require_permission(actor, Permission.CLOSE_IMPORT)
        with self._db.session() as session:
            op = self._load_operation_full(session, operation_id)
            if op.operation_type != OperationType.IMPORT.value:
                raise ConflictError("Solo las operaciones de importación pueden cerrarse.")
            if op.status == ImportStatus.CLOSED.value:
                raise ConflictError("La operación ya se encuentra cerrada.")
            if op.status != ImportStatus.CALCULATED.value or not op.active_version_id:
                raise ConflictError("Debe calcular la operación antes de cerrarla.")
            if op.is_calculation_stale:
                raise ConflictError(
                    "Los datos cambiaron después del último cálculo. Recalcule antes de cerrar."
                )

            active_ver = session.get(CalculationVersionModel, op.active_version_id)
            if active_ver is None:
                raise NotFoundError("No se encontró la versión de cálculo activa.")

            active_ver.is_frozen = True
            op.status = ImportStatus.CLOSED.value
            op.closed_at = datetime.now(UTC).replace(tzinfo=None)
            op.closed_by_id = actor.user_id
            op.row_version += 1
            session.flush()

            record_audit(
                session,
                actor,
                entity_type="import_operation",
                entity_id=op.id,
                action=AuditAction.CLOSE,
                old_values={"status": ImportStatus.CALCULATED.value},
                new_values={
                    "status": ImportStatus.CLOSED.value,
                    "frozen_version": active_ver.version_number,
                },
                related_version_id=active_ver.id,
                summary=f"Cierre y congelamiento v{active_ver.version_number} de {op.code}",
            )
            op = self._load_operation_full(session, op.id)
            return _to_summary_dto(op)

    def reopen_operation(
        self, actor: Actor, operation_id: str, reason: str = ""
    ) -> ImportSummaryDTO:
        """Authorized reopen (ADMIN): opens a new revision while preserving all frozen versions."""
        require_permission(actor, Permission.REOPEN_IMPORT)
        clean_reason = (reason or "").strip()
        if not clean_reason:
            raise ValidationError("Debe indicar un motivo para reabrir la operación cerrada.")

        with self._db.session() as session:
            op = self._load_operation_full(session, operation_id)
            if op.status != ImportStatus.CLOSED.value:
                raise ConflictError("Solo se pueden reabrir operaciones que estén cerradas.")

            old_rev = op.current_revision
            op.current_revision += 1
            op.status = ImportStatus.DRAFT.value
            op.is_calculation_stale = True
            op.row_version += 1
            session.flush()

            record_audit(
                session,
                actor,
                entity_type="import_operation",
                entity_id=op.id,
                action=AuditAction.REOPEN,
                old_values={"status": ImportStatus.CLOSED.value, "revision": old_rev},
                new_values={
                    "status": ImportStatus.DRAFT.value,
                    "revision": op.current_revision,
                    "reason": clean_reason,
                },
                related_version_id=op.active_version_id,
                summary=(
                    f"Reapertura autorizada de {op.code} "
                    f"(rev {op.current_revision}): {clean_reason}"
                ),
            )
            op = self._load_operation_full(session, op.id)
            return _to_summary_dto(op)

    def duplicate_operation(
        self, actor: Actor, operation_id: str, new_code: str
    ) -> ImportDetailDTO:
        """Duplicate an existing operation (header, lines, expenses, scopes) as a new DRAFT."""
        require_permission(actor, Permission.WRITE_OPERATIONS)
        clean_code = (new_code or "").strip().upper()
        if not clean_code:
            raise ValidationError("Debe indicar un código único para la operación duplicada.")

        with self._db.session() as session:
            if session.scalar(
                select(ImportOperationModel).where(ImportOperationModel.code == clean_code)
            ):
                raise ConflictError(f"Ya existe una operación con código '{clean_code}'.")
            src = self._load_operation_full(session, operation_id)

            clone = ImportOperationModel(
                code=clean_code,
                operation_type=src.operation_type,
                quotation_group_id=src.quotation_group_id,
                supplier_id=src.supplier_id,
                reference=f"{src.reference} (copia)".strip(),
                operation_date=date.today(),
                arrival_date=src.arrival_date,
                valid_until=src.valid_until,
                currency=src.currency,
                default_exchange_rate=src.default_exchange_rate,
                notes=src.notes,
                status=ImportStatus.DRAFT.value,
                is_calculation_stale=True,
                current_revision=1,
                created_by_id=actor.user_id,
            )
            session.add(clone)
            session.flush()

            line_id_map: dict[str, str] = {}
            for ln in src.lines:
                new_lid = str(uuid.uuid4())
                line_id_map[ln.id] = new_lid
                session.add(
                    ImportLineModel(
                        id=new_lid,
                        operation_id=clone.id,
                        line_order=ln.line_order,
                        product_id=ln.product_id,
                        sku_snapshot=ln.sku_snapshot,
                        product_name_snapshot=ln.product_name_snapshot,
                        unit_of_measure_snapshot=ln.unit_of_measure_snapshot,
                        lot_code=ln.lot_code,
                        quantity=ln.quantity,
                        unit_price_origin=ln.unit_price_origin,
                        currency=ln.currency,
                        exchange_rate=ln.exchange_rate,
                        exchange_rate_date=ln.exchange_rate_date,
                        unit_weight=ln.unit_weight,
                        weight_unit=ln.weight_unit,
                        unit_volume=ln.unit_volume,
                        volume_unit=ln.volume_unit,
                        subtotal_origin=ln.subtotal_origin,
                        subtotal_clp=ln.subtotal_clp,
                    )
                )
            session.flush()

            for ex in src.expenses:
                new_exp = ImportExpenseModel(
                    operation_id=clone.id,
                    category=ex.category,
                    description=ex.description,
                    amount_origin=ex.amount_origin,
                    currency=ex.currency,
                    exchange_rate=ex.exchange_rate,
                    expense_date=ex.expense_date,
                    document_ref=ex.document_ref,
                    include_in_cost=ex.include_in_cost,
                    proration_method=ex.proration_method,
                    applies_to_all=ex.applies_to_all,
                    converted_clp=ex.converted_clp,
                )
                session.add(new_exp)
                session.flush()
                if not ex.applies_to_all:
                    for link in ex.eligible_links:
                        mapped_lid = line_id_map.get(link.line_id)
                        if mapped_lid:
                            session.add(
                                ExpenseEligibleLineModel(expense_id=new_exp.id, line_id=mapped_lid)
                            )

            record_audit(
                session,
                actor,
                entity_type="import_operation",
                entity_id=clone.id,
                action=AuditAction.DUPLICATE,
                new_values={"source_code": src.code, "new_code": clone.code},
                summary=f"Duplicación de {src.code} hacia {clone.code}",
            )
            clone_id = clone.id

        return self.get_operation_detail(clone_id)
