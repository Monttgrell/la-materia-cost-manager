"""SQLAlchemy 2.x ORM models for La Matería Cost Manager (SQLite & PostgreSQL ready)."""

from __future__ import annotations

import uuid
from datetime import UTC, date, datetime
from decimal import Decimal

from sqlalchemy import (
    Boolean,
    Date,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship

from la_materia.infrastructure.db.types import ExactDecimal
from la_materia.shared.enums import (
    CostNature,
    ExpenseCategory,
    ImportStatus,
    OperationType,
    ProrationMethod,
    UserRole,
)


def _uuid() -> str:
    return str(uuid.uuid4())


def _utcnow() -> datetime:
    return datetime.now(UTC).replace(tzinfo=None)


class Base(DeclarativeBase):
    pass


class UserModel(Base):
    __tablename__ = "users"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    username: Mapped[str] = mapped_column(String(64), unique=True, nullable=False, index=True)
    full_name: Mapped[str] = mapped_column(String(160), nullable=False)
    role: Mapped[str] = mapped_column(String(20), nullable=False, default=UserRole.OPERATOR.value)
    password_hash: Mapped[str] = mapped_column(String(255), nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, nullable=False, default=_utcnow)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, nullable=False, default=_utcnow, onupdate=_utcnow
    )
    last_login_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)


class SupplierModel(Base):
    __tablename__ = "suppliers"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    code: Mapped[str] = mapped_column(String(50), unique=True, nullable=False, index=True)
    name: Mapped[str] = mapped_column(String(200), nullable=False, index=True)
    country: Mapped[str] = mapped_column(String(100), nullable=False, default="")
    contact_name: Mapped[str] = mapped_column(String(150), nullable=False, default="")
    contact_email: Mapped[str] = mapped_column(String(150), nullable=False, default="")
    contact_phone: Mapped[str] = mapped_column(String(80), nullable=False, default="")
    notes: Mapped[str] = mapped_column(Text, nullable=False, default="")
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True, index=True)
    row_version: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    created_at: Mapped[datetime] = mapped_column(DateTime, nullable=False, default=_utcnow)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, nullable=False, default=_utcnow, onupdate=_utcnow
    )

    operations: Mapped[list[ImportOperationModel]] = relationship(back_populates="supplier")


class ProductModel(Base):
    __tablename__ = "products"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    sku: Mapped[str] = mapped_column(String(80), unique=True, nullable=False, index=True)
    name: Mapped[str] = mapped_column(String(200), nullable=False, index=True)
    description: Mapped[str] = mapped_column(Text, nullable=False, default="")
    category: Mapped[str] = mapped_column(String(100), nullable=False, default="", index=True)
    unit_of_measure: Mapped[str] = mapped_column(String(40), nullable=False, default="unidad")
    unit_weight: Mapped[Decimal | None] = mapped_column(ExactDecimal, nullable=True)
    weight_unit: Mapped[str] = mapped_column(String(20), nullable=False, default="kg")
    unit_volume: Mapped[Decimal | None] = mapped_column(ExactDecimal, nullable=True)
    volume_unit: Mapped[str] = mapped_column(String(20), nullable=False, default="m3")
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True, index=True)
    row_version: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    created_at: Mapped[datetime] = mapped_column(DateTime, nullable=False, default=_utcnow)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, nullable=False, default=_utcnow, onupdate=_utcnow
    )


class QuotationGroupModel(Base):
    __tablename__ = "quotation_groups"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    code: Mapped[str] = mapped_column(String(60), unique=True, nullable=False, index=True)
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False, default="")
    created_by_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(DateTime, nullable=False, default=_utcnow)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, nullable=False, default=_utcnow, onupdate=_utcnow
    )

    alternatives: Mapped[list[ImportOperationModel]] = relationship(
        back_populates="quotation_group", cascade="all, delete-orphan"
    )


class ImportOperationModel(Base):
    __tablename__ = "import_operations"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    code: Mapped[str] = mapped_column(String(60), unique=True, nullable=False, index=True)
    operation_type: Mapped[str] = mapped_column(
        String(20), nullable=False, default=OperationType.IMPORT.value, index=True
    )
    quotation_group_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("quotation_groups.id", ondelete="CASCADE"), nullable=True, index=True
    )
    supplier_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("suppliers.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    reference: Mapped[str] = mapped_column(String(120), nullable=False, default="")
    operation_date: Mapped[date] = mapped_column(Date, nullable=False, index=True)
    arrival_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    valid_until: Mapped[date | None] = mapped_column(Date, nullable=True)
    currency: Mapped[str] = mapped_column(String(10), nullable=False, default="USD")
    default_exchange_rate: Mapped[Decimal] = mapped_column(
        ExactDecimal, nullable=False, default=Decimal("1")
    )
    notes: Mapped[str] = mapped_column(Text, nullable=False, default="")
    status: Mapped[str] = mapped_column(
        String(20), nullable=False, default=ImportStatus.DRAFT.value, index=True
    )
    is_calculation_stale: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    current_revision: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    active_version_id: Mapped[str | None] = mapped_column(String(36), nullable=True)
    row_version: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    created_by_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    closed_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    closed_by_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(DateTime, nullable=False, default=_utcnow)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, nullable=False, default=_utcnow, onupdate=_utcnow
    )

    supplier: Mapped[SupplierModel] = relationship(back_populates="operations")
    quotation_group: Mapped[QuotationGroupModel | None] = relationship(
        back_populates="alternatives"
    )
    lines: Mapped[list[ImportLineModel]] = relationship(
        back_populates="operation",
        cascade="all, delete-orphan",
        order_by="ImportLineModel.line_order",
    )
    expenses: Mapped[list[ImportExpenseModel]] = relationship(
        back_populates="operation",
        cascade="all, delete-orphan",
        order_by="ImportExpenseModel.created_at",
    )
    versions: Mapped[list[CalculationVersionModel]] = relationship(
        back_populates="operation",
        cascade="all, delete-orphan",
        order_by="CalculationVersionModel.version_number.desc()",
    )


class ImportLineModel(Base):
    __tablename__ = "import_lines"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    operation_id: Mapped[str] = mapped_column(
        String(36),
        ForeignKey("import_operations.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    line_order: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    product_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("products.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    sku_snapshot: Mapped[str] = mapped_column(String(80), nullable=False, index=True)
    product_name_snapshot: Mapped[str] = mapped_column(String(200), nullable=False)
    unit_of_measure_snapshot: Mapped[str] = mapped_column(String(40), nullable=False)
    lot_code: Mapped[str] = mapped_column(String(80), nullable=False, default="LOTE-001")
    quantity: Mapped[Decimal] = mapped_column(ExactDecimal, nullable=False)
    unit_price_origin: Mapped[Decimal] = mapped_column(ExactDecimal, nullable=False)
    currency: Mapped[str] = mapped_column(String(10), nullable=False, default="USD")
    exchange_rate: Mapped[Decimal] = mapped_column(ExactDecimal, nullable=False)
    exchange_rate_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    unit_weight: Mapped[Decimal | None] = mapped_column(ExactDecimal, nullable=True)
    weight_unit: Mapped[str] = mapped_column(String(20), nullable=False, default="kg")
    unit_volume: Mapped[Decimal | None] = mapped_column(ExactDecimal, nullable=True)
    volume_unit: Mapped[str] = mapped_column(String(20), nullable=False, default="m3")
    subtotal_origin: Mapped[Decimal] = mapped_column(
        ExactDecimal, nullable=False, default=Decimal("0")
    )
    subtotal_clp: Mapped[Decimal] = mapped_column(
        ExactDecimal, nullable=False, default=Decimal("0")
    )

    operation: Mapped[ImportOperationModel] = relationship(back_populates="lines")
    product: Mapped[ProductModel] = relationship()


class ImportExpenseModel(Base):
    __tablename__ = "import_expenses"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    operation_id: Mapped[str] = mapped_column(
        String(36),
        ForeignKey("import_operations.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    category: Mapped[str] = mapped_column(
        String(30), nullable=False, default=ExpenseCategory.OTHER.value
    )
    description: Mapped[str] = mapped_column(String(250), nullable=False)
    amount_origin: Mapped[Decimal] = mapped_column(ExactDecimal, nullable=False)
    currency: Mapped[str] = mapped_column(String(10), nullable=False, default="CLP")
    exchange_rate: Mapped[Decimal] = mapped_column(
        ExactDecimal, nullable=False, default=Decimal("1")
    )
    expense_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    document_ref: Mapped[str] = mapped_column(String(120), nullable=False, default="")
    include_in_cost: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    proration_method: Mapped[str] = mapped_column(
        String(20), nullable=False, default=ProrationMethod.VALUE.value
    )
    applies_to_all: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    converted_clp: Mapped[Decimal] = mapped_column(
        ExactDecimal, nullable=False, default=Decimal("0")
    )
    created_at: Mapped[datetime] = mapped_column(DateTime, nullable=False, default=_utcnow)

    operation: Mapped[ImportOperationModel] = relationship(back_populates="expenses")
    eligible_links: Mapped[list[ExpenseEligibleLineModel]] = relationship(
        back_populates="expense", cascade="all, delete-orphan"
    )


class ExpenseEligibleLineModel(Base):
    __tablename__ = "expense_eligible_lines"
    __table_args__ = (UniqueConstraint("expense_id", "line_id", name="uq_expense_line_scope"),)

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    expense_id: Mapped[str] = mapped_column(
        String(36),
        ForeignKey("import_expenses.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    line_id: Mapped[str] = mapped_column(
        String(36),
        ForeignKey("import_lines.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )

    expense: Mapped[ImportExpenseModel] = relationship(back_populates="eligible_links")


class CalculationVersionModel(Base):
    __tablename__ = "calculation_versions"
    __table_args__ = (
        UniqueConstraint("operation_id", "version_number", name="uq_operation_calc_version"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    operation_id: Mapped[str] = mapped_column(
        String(36),
        ForeignKey("import_operations.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    version_number: Mapped[int] = mapped_column(Integer, nullable=False)
    revision_number: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    algorithm_version: Mapped[str] = mapped_column(String(30), nullable=False)
    cost_nature: Mapped[str] = mapped_column(
        String(20), nullable=False, default=CostNature.EFFECTIVE.value
    )
    is_frozen: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    total_merchandise_clp: Mapped[Decimal] = mapped_column(ExactDecimal, nullable=False)
    total_included_expenses_clp: Mapped[Decimal] = mapped_column(ExactDecimal, nullable=False)
    total_excluded_expenses_clp: Mapped[Decimal] = mapped_column(ExactDecimal, nullable=False)
    grand_total_cost_clp: Mapped[Decimal] = mapped_column(ExactDecimal, nullable=False)
    reconciliation_diff_clp: Mapped[Decimal] = mapped_column(ExactDecimal, nullable=False)
    is_reconciled: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    inputs_snapshot_json: Mapped[str] = mapped_column(Text, nullable=False)
    warnings_json: Mapped[str] = mapped_column(Text, nullable=False, default="[]")
    calculated_by_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    calculated_at: Mapped[datetime] = mapped_column(DateTime, nullable=False, default=_utcnow)

    operation: Mapped[ImportOperationModel] = relationship(back_populates="versions")
    line_results: Mapped[list[CalculationLineResultModel]] = relationship(
        back_populates="version", cascade="all, delete-orphan"
    )
    allocations: Mapped[list[CalculationAllocationModel]] = relationship(
        back_populates="version", cascade="all, delete-orphan"
    )
    sku_summaries: Mapped[list[CalculationSkuSummaryModel]] = relationship(
        back_populates="version", cascade="all, delete-orphan"
    )


class CalculationLineResultModel(Base):
    __tablename__ = "calculation_line_results"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    version_id: Mapped[str] = mapped_column(
        String(36),
        ForeignKey("calculation_versions.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    line_id: Mapped[str] = mapped_column(String(36), nullable=False)
    product_id: Mapped[str] = mapped_column(String(36), nullable=False)
    sku: Mapped[str] = mapped_column(String(80), nullable=False)
    product_name: Mapped[str] = mapped_column(String(200), nullable=False)
    lot_code: Mapped[str] = mapped_column(String(80), nullable=False)
    quantity: Mapped[Decimal] = mapped_column(ExactDecimal, nullable=False)
    unit_of_measure: Mapped[str] = mapped_column(String(40), nullable=False)
    currency: Mapped[str] = mapped_column(String(10), nullable=False)
    exchange_rate: Mapped[Decimal] = mapped_column(ExactDecimal, nullable=False)
    unit_price_origin: Mapped[Decimal] = mapped_column(ExactDecimal, nullable=False)
    subtotal_origin: Mapped[Decimal] = mapped_column(ExactDecimal, nullable=False)
    subtotal_clp: Mapped[Decimal] = mapped_column(ExactDecimal, nullable=False)
    total_allocated_expenses_clp: Mapped[Decimal] = mapped_column(ExactDecimal, nullable=False)
    total_cost_clp: Mapped[Decimal] = mapped_column(ExactDecimal, nullable=False)
    unit_cost_clp: Mapped[Decimal] = mapped_column(ExactDecimal, nullable=False)
    allocations_by_category_json: Mapped[str] = mapped_column(Text, nullable=False, default="{}")

    version: Mapped[CalculationVersionModel] = relationship(back_populates="line_results")


class CalculationAllocationModel(Base):
    __tablename__ = "calculation_allocations"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    version_id: Mapped[str] = mapped_column(
        String(36),
        ForeignKey("calculation_versions.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    expense_id: Mapped[str] = mapped_column(String(36), nullable=False)
    expense_category: Mapped[str] = mapped_column(String(30), nullable=False)
    expense_description: Mapped[str] = mapped_column(String(250), nullable=False)
    proration_method: Mapped[str] = mapped_column(String(20), nullable=False)
    include_in_cost: Mapped[bool] = mapped_column(Boolean, nullable=False)
    line_id: Mapped[str] = mapped_column(String(36), nullable=False)
    eligible: Mapped[bool] = mapped_column(Boolean, nullable=False)
    base_value: Mapped[Decimal] = mapped_column(ExactDecimal, nullable=False)
    proportion: Mapped[Decimal] = mapped_column(ExactDecimal, nullable=False)
    allocated_clp: Mapped[Decimal] = mapped_column(ExactDecimal, nullable=False)

    version: Mapped[CalculationVersionModel] = relationship(back_populates="allocations")


class CalculationSkuSummaryModel(Base):
    __tablename__ = "calculation_sku_summaries"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    version_id: Mapped[str] = mapped_column(
        String(36),
        ForeignKey("calculation_versions.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    sku: Mapped[str] = mapped_column(String(80), nullable=False)
    product_name: Mapped[str] = mapped_column(String(200), nullable=False)
    unit_of_measure: Mapped[str] = mapped_column(String(40), nullable=False)
    line_count: Mapped[int] = mapped_column(Integer, nullable=False)
    total_quantity: Mapped[Decimal] = mapped_column(ExactDecimal, nullable=False)
    total_merchandise_clp: Mapped[Decimal] = mapped_column(ExactDecimal, nullable=False)
    total_allocated_expenses_clp: Mapped[Decimal] = mapped_column(ExactDecimal, nullable=False)
    total_cost_clp: Mapped[Decimal] = mapped_column(ExactDecimal, nullable=False)
    weighted_unit_cost_clp: Mapped[Decimal] = mapped_column(ExactDecimal, nullable=False)

    version: Mapped[CalculationVersionModel] = relationship(back_populates="sku_summaries")


class CommercialScenarioModel(Base):
    __tablename__ = "commercial_scenarios"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    operation_id: Mapped[str] = mapped_column(
        String(36),
        ForeignKey("import_operations.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    calculation_version_id: Mapped[str] = mapped_column(
        String(36),
        ForeignKey("calculation_versions.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    sku: Mapped[str] = mapped_column(String(80), nullable=False)
    lot_code: Mapped[str | None] = mapped_column(String(80), nullable=True)
    unit_cost_clp: Mapped[Decimal] = mapped_column(ExactDecimal, nullable=False)
    net_sale_price_clp: Mapped[Decimal | None] = mapped_column(ExactDecimal, nullable=True)
    target_margin: Mapped[Decimal | None] = mapped_column(ExactDecimal, nullable=True)
    target_markup: Mapped[Decimal | None] = mapped_column(ExactDecimal, nullable=True)
    estimated_units: Mapped[Decimal] = mapped_column(
        ExactDecimal, nullable=False, default=Decimal("1")
    )
    effective_net_sale_price_clp: Mapped[Decimal | None] = mapped_column(
        ExactDecimal, nullable=True
    )
    suggested_price_for_margin_clp: Mapped[Decimal | None] = mapped_column(
        ExactDecimal, nullable=True
    )
    suggested_price_for_markup_clp: Mapped[Decimal | None] = mapped_column(
        ExactDecimal, nullable=True
    )
    gross_profit_unit_clp: Mapped[Decimal | None] = mapped_column(ExactDecimal, nullable=True)
    gross_profit_total_clp: Mapped[Decimal | None] = mapped_column(ExactDecimal, nullable=True)
    gross_margin: Mapped[Decimal | None] = mapped_column(ExactDecimal, nullable=True)
    markup: Mapped[Decimal | None] = mapped_column(ExactDecimal, nullable=True)
    notes: Mapped[str] = mapped_column(Text, nullable=False, default="")
    created_by_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(DateTime, nullable=False, default=_utcnow)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, nullable=False, default=_utcnow, onupdate=_utcnow
    )


class AuditLogModel(Base):
    __tablename__ = "audit_logs"
    __table_args__ = (Index("ix_audit_entity_time", "entity_type", "entity_id", "occurred_at"),)

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    user_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("users.id", ondelete="SET NULL"), nullable=True, index=True
    )
    username_snapshot: Mapped[str] = mapped_column(String(64), nullable=False)
    occurred_at: Mapped[datetime] = mapped_column(
        DateTime, nullable=False, default=_utcnow, index=True
    )
    entity_type: Mapped[str] = mapped_column(String(60), nullable=False, index=True)
    entity_id: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    action: Mapped[str] = mapped_column(String(40), nullable=False, index=True)
    old_values_json: Mapped[str | None] = mapped_column(Text, nullable=True)
    new_values_json: Mapped[str | None] = mapped_column(Text, nullable=True)
    related_version_id: Mapped[str | None] = mapped_column(String(36), nullable=True)
    summary: Mapped[str] = mapped_column(String(400), nullable=False, default="")


class AppSettingModel(Base):
    __tablename__ = "app_settings"

    key: Mapped[str] = mapped_column(String(100), primary_key=True)
    value: Mapped[str] = mapped_column(Text, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, nullable=False, default=_utcnow, onupdate=_utcnow
    )
    updated_by_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
