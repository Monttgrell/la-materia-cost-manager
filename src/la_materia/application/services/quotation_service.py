"""Quotation comparison groups service (M08, RF-07)."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime
from decimal import Decimal

from sqlalchemy import desc, select
from sqlalchemy.orm import joinedload

from la_materia.application.audit import record_audit
from la_materia.application.security import Actor, Permission, require_permission
from la_materia.application.services.import_service import (
    ExpenseDraftInput,
    ImportService,
    ImportSummaryDTO,
    LineDraftInput,
)
from la_materia.domain.comparator import (
    QuotationAlternativeInput,
    QuotationComparator,
    QuotationComparisonResult,
)
from la_materia.domain.proration import ExpenseInput, LineInput
from la_materia.infrastructure.db.models import (
    ImportExpenseModel,
    ImportOperationModel,
    QuotationGroupModel,
)
from la_materia.infrastructure.db.session import DatabaseManager
from la_materia.shared.enums import (
    AuditAction,
    ExpenseCategory,
    OperationType,
    ProrationMethod,
)
from la_materia.shared.exceptions import ConflictError, NotFoundError, ValidationError


@dataclass(frozen=True)
class QuotationGroupDTO:
    id: str
    code: str
    name: str
    description: str
    alternative_count: int
    created_at: datetime


class QuotationService:
    def __init__(self, db: DatabaseManager, import_service: ImportService) -> None:
        self._db = db
        self._import_service = import_service

    def list_groups(self, search: str = "") -> list[QuotationGroupDTO]:
        with self._db.session() as session:
            stmt = (
                select(QuotationGroupModel)
                .options(joinedload(QuotationGroupModel.alternatives))
                .order_by(desc(QuotationGroupModel.created_at))
            )
            if search and search.strip():
                pat = f"%{search.strip()}%"
                stmt = stmt.where(
                    QuotationGroupModel.name.ilike(pat) | QuotationGroupModel.code.ilike(pat)
                )
            groups = session.scalars(stmt).unique().all()
            return [
                QuotationGroupDTO(
                    id=g.id,
                    code=g.code,
                    name=g.name,
                    description=g.description,
                    alternative_count=len(g.alternatives),
                    created_at=g.created_at,
                )
                for g in groups
            ]

    def create_group(
        self, actor: Actor, code: str, name: str, description: str = ""
    ) -> QuotationGroupDTO:
        require_permission(actor, Permission.WRITE_OPERATIONS)
        clean_code = (code or "").strip().upper()
        clean_name = (name or "").strip()
        if not clean_code or not clean_name:
            raise ValidationError("Código y nombre del grupo comparativo son obligatorios.")

        with self._db.session() as session:
            if session.scalar(
                select(QuotationGroupModel).where(QuotationGroupModel.code == clean_code)
            ):
                raise ConflictError(f"Ya existe un grupo comparativo con código '{clean_code}'.")
            grp = QuotationGroupModel(
                code=clean_code,
                name=clean_name,
                description=(description or "").strip(),
                created_by_id=actor.user_id,
            )
            session.add(grp)
            session.flush()
            record_audit(
                session,
                actor,
                entity_type="quotation_group",
                entity_id=grp.id,
                action=AuditAction.CREATE,
                new_values={"code": grp.code, "name": grp.name},
                summary=f"Creación de grupo comparativo {grp.code}",
            )
            return QuotationGroupDTO(
                id=grp.id,
                code=grp.code,
                name=grp.name,
                description=grp.description,
                alternative_count=0,
                created_at=grp.created_at,
            )

    def create_alternative(
        self,
        actor: Actor,
        group_id: str,
        code: str,
        supplier_id: str,
        operation_date: date,
        currency: str,
        default_exchange_rate: Decimal,
        valid_until: date | None = None,
        reference: str = "",
        notes: str = "",
        lines: list[LineDraftInput] | None = None,
        expenses: list[ExpenseDraftInput] | None = None,
    ) -> ImportSummaryDTO:
        """Create a quotation alternative (always ESTIMATED, never effective cost)."""
        with self._db.session() as session:
            if session.get(QuotationGroupModel, group_id) is None:
                raise NotFoundError("Grupo de cotización no encontrado.")

        op = self._import_service.create_operation(
            actor=actor,
            code=code,
            supplier_id=supplier_id,
            operation_date=operation_date,
            currency=currency,
            default_exchange_rate=default_exchange_rate,
            reference=reference,
            valid_until=valid_until,
            notes=notes,
            operation_type=OperationType.QUOTATION,
            quotation_group_id=group_id,
        )
        if lines is not None or expenses is not None:
            self._import_service.save_lines_and_expenses(
                actor=actor,
                operation_id=op.id,
                lines_data=lines or [],
                expenses_data=expenses or [],
            )
            if lines:
                self._import_service.calculate_operation(actor=actor, operation_id=op.id)
        return self._import_service.get_operation_detail(op.id).header

    def list_alternatives(self, group_id: str) -> list[ImportSummaryDTO]:
        return self._import_service.list_operations(
            operation_type=OperationType.QUOTATION,
            quotation_group_id=group_id,
        )

    def compare_group(self, group_id: str) -> QuotationComparisonResult:
        """Compare all alternatives in a group using pure QuotationComparator."""
        with self._db.session() as session:
            grp = session.get(QuotationGroupModel, group_id)
            if grp is None:
                raise NotFoundError("Grupo comparativo no encontrado.")

            stmt = (
                select(ImportOperationModel)
                .options(
                    joinedload(ImportOperationModel.supplier),
                    joinedload(ImportOperationModel.lines),
                    joinedload(ImportOperationModel.expenses).joinedload(
                        ImportExpenseModel.eligible_links
                    ),
                )
                .where(
                    ImportOperationModel.quotation_group_id == group_id,
                    ImportOperationModel.operation_type == OperationType.QUOTATION.value,
                )
                .order_by(ImportOperationModel.code)
            )
            ops = session.scalars(stmt).unique().all()

            alt_inputs: list[QuotationAlternativeInput] = []
            for op in ops:
                if not op.lines:
                    continue
                d_lines = [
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
                d_exps = [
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
                alt_inputs.append(
                    QuotationAlternativeInput(
                        alternative_id=op.id,
                        name=f"{op.code} ({op.reference})" if op.reference else op.code,
                        supplier_name=op.supplier.name if op.supplier else "",
                        currency=op.currency,
                        valid_until=op.valid_until,
                        lines=d_lines,
                        expenses=d_exps,
                    )
                )

            return QuotationComparator.compare(grp.name, alt_inputs)
