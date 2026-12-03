"""Commercial simulator persistence service (M07, RF-06)."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal

from sqlalchemy import desc, select
from sqlalchemy.orm import joinedload

from la_materia.application.audit import record_audit
from la_materia.application.security import Actor, Permission, require_permission
from la_materia.domain.commercial import (
    GROSS_PROFIT_DISCLAIMER,
    CommercialScenarioInput,
    CommercialScenarioResult,
    CommercialSimulator,
)
from la_materia.infrastructure.db.models import (
    CalculationVersionModel,
    CommercialScenarioModel,
)
from la_materia.infrastructure.db.session import DatabaseManager
from la_materia.shared.enums import AuditAction
from la_materia.shared.exceptions import NotFoundError, ValidationError


@dataclass(frozen=True)
class CommercialScenarioDTO:
    id: str
    name: str
    operation_id: str
    calculation_version_id: str
    sku: str
    lot_code: str | None
    unit_cost_clp: Decimal
    net_sale_price_clp: Decimal | None
    target_margin: Decimal | None
    target_markup: Decimal | None
    estimated_units: Decimal
    effective_net_sale_price_clp: Decimal | None
    suggested_price_for_margin_clp: Decimal | None
    suggested_price_for_markup_clp: Decimal | None
    gross_profit_unit_clp: Decimal | None
    gross_profit_total_clp: Decimal | None
    gross_margin: Decimal | None
    markup: Decimal | None
    notes: str
    created_at: datetime
    disclaimer: str = GROSS_PROFIT_DISCLAIMER


def _to_dto(m: CommercialScenarioModel) -> CommercialScenarioDTO:
    return CommercialScenarioDTO(
        id=m.id,
        name=m.name,
        operation_id=m.operation_id,
        calculation_version_id=m.calculation_version_id,
        sku=m.sku,
        lot_code=m.lot_code,
        unit_cost_clp=m.unit_cost_clp,
        net_sale_price_clp=m.net_sale_price_clp,
        target_margin=m.target_margin,
        target_markup=m.target_markup,
        estimated_units=m.estimated_units,
        effective_net_sale_price_clp=m.effective_net_sale_price_clp,
        suggested_price_for_margin_clp=m.suggested_price_for_margin_clp,
        suggested_price_for_markup_clp=m.suggested_price_for_markup_clp,
        gross_profit_unit_clp=m.gross_profit_unit_clp,
        gross_profit_total_clp=m.gross_profit_total_clp,
        gross_margin=m.gross_margin,
        markup=m.markup,
        notes=m.notes,
        created_at=m.created_at,
    )


class CommercialService:
    def __init__(self, db: DatabaseManager) -> None:
        self._db = db

    @staticmethod
    def preview(
        unit_cost_clp: Decimal,
        net_sale_price_clp: Decimal | None = None,
        target_margin: Decimal | None = None,
        target_markup: Decimal | None = None,
        estimated_units: Decimal = Decimal("1"),
    ) -> CommercialScenarioResult:
        return CommercialSimulator.simulate(
            CommercialScenarioInput(
                unit_cost_clp=unit_cost_clp,
                net_sale_price_clp=net_sale_price_clp,
                target_margin=target_margin,
                target_markup=target_markup,
                estimated_units=estimated_units,
            )
        )

    def list_scenarios(self, operation_id: str | None = None) -> list[CommercialScenarioDTO]:
        with self._db.session() as session:
            stmt = select(CommercialScenarioModel).order_by(
                desc(CommercialScenarioModel.created_at)
            )
            if operation_id:
                stmt = stmt.where(CommercialScenarioModel.operation_id == operation_id)
            return [_to_dto(row) for row in session.scalars(stmt).all()]

    def save_scenario(
        self,
        actor: Actor,
        name: str,
        calculation_version_id: str,
        sku: str,
        lot_code: str | None = None,
        net_sale_price_clp: Decimal | None = None,
        target_margin: Decimal | None = None,
        target_markup: Decimal | None = None,
        estimated_units: Decimal = Decimal("1"),
        notes: str = "",
    ) -> CommercialScenarioDTO:
        """Persist an independent scenario linked to a specific calculation version."""
        require_permission(actor, Permission.WRITE_OPERATIONS)
        clean_name = (name or "").strip()
        clean_sku = (sku or "").strip().upper()
        if not clean_name:
            raise ValidationError("El nombre del escenario comercial es obligatorio.")
        if not clean_sku:
            raise ValidationError("Debe seleccionar un SKU para el escenario.")

        with self._db.session() as session:
            stmt = (
                select(CalculationVersionModel)
                .options(
                    joinedload(CalculationVersionModel.line_results),
                    joinedload(CalculationVersionModel.sku_summaries),
                )
                .where(CalculationVersionModel.id == calculation_version_id)
            )
            ver = session.scalars(stmt).unique().first()
            if ver is None:
                raise NotFoundError("Versión de cálculo no encontrada.")

            unit_cost: Decimal | None = None
            if lot_code:
                for lr in ver.line_results:
                    if lr.sku.upper() == clean_sku and lr.lot_code == lot_code:
                        unit_cost = lr.unit_cost_clp
                        break
            if unit_cost is None:
                for ss in ver.sku_summaries:
                    if ss.sku.upper() == clean_sku:
                        unit_cost = ss.weighted_unit_cost_clp
                        break
            if unit_cost is None:
                raise NotFoundError(
                    f"No se encontró costo calculado para SKU '{clean_sku}' en la versión elegida."
                )

            sim = CommercialSimulator.simulate(
                CommercialScenarioInput(
                    unit_cost_clp=unit_cost,
                    net_sale_price_clp=net_sale_price_clp,
                    target_margin=target_margin,
                    target_markup=target_markup,
                    estimated_units=estimated_units,
                )
            )

            model = CommercialScenarioModel(
                name=clean_name,
                operation_id=ver.operation_id,
                calculation_version_id=ver.id,
                sku=clean_sku,
                lot_code=lot_code,
                unit_cost_clp=unit_cost,
                net_sale_price_clp=net_sale_price_clp,
                target_margin=target_margin,
                target_markup=target_markup,
                estimated_units=estimated_units,
                effective_net_sale_price_clp=sim.effective_net_sale_price_clp,
                suggested_price_for_margin_clp=sim.suggested_price_for_margin_clp,
                suggested_price_for_markup_clp=sim.suggested_price_for_markup_clp,
                gross_profit_unit_clp=sim.gross_profit_unit_clp,
                gross_profit_total_clp=sim.gross_profit_total_clp,
                gross_margin=sim.gross_margin,
                markup=sim.markup,
                notes=(notes or "").strip(),
                created_by_id=actor.user_id,
            )
            session.add(model)
            session.flush()
            record_audit(
                session,
                actor,
                entity_type="commercial_scenario",
                entity_id=model.id,
                action=AuditAction.CREATE,
                new_values={
                    "name": model.name,
                    "sku": model.sku,
                    "unit_cost_clp": model.unit_cost_clp,
                    "effective_net_sale_price_clp": model.effective_net_sale_price_clp,
                },
                related_version_id=ver.id,
                summary=f"Escenario comercial '{model.name}' para {model.sku}",
            )
            return _to_dto(model)

    def delete_scenario(self, actor: Actor, scenario_id: str) -> None:
        require_permission(actor, Permission.WRITE_OPERATIONS)
        with self._db.session() as session:
            model = session.get(CommercialScenarioModel, scenario_id)
            if model is None:
                raise NotFoundError("Escenario comercial no encontrado.")
            old_vals = {"name": model.name, "sku": model.sku}
            session.delete(model)
            record_audit(
                session,
                actor,
                entity_type="commercial_scenario",
                entity_id=scenario_id,
                action=AuditAction.DEACTIVATE,
                old_values=old_vals,
                summary=f"Eliminación de escenario comercial '{old_vals['name']}'",
            )
