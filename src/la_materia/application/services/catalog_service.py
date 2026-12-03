"""Suppliers (M02) and Products (M03) catalog services with referential protection."""

from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal

from sqlalchemy import func, or_, select

from la_materia.application.audit import record_audit
from la_materia.application.security import Actor, Permission, require_permission
from la_materia.domain.units import (
    canonical_unit,
    normalize_volume_to_m3,
    normalize_weight_to_kg,
)
from la_materia.infrastructure.db.models import (
    ImportLineModel,
    ImportOperationModel,
    ProductModel,
    SupplierModel,
)
from la_materia.infrastructure.db.session import DatabaseManager
from la_materia.shared.enums import AuditAction
from la_materia.shared.exceptions import (
    ConcurrencyError,
    ConflictError,
    NotFoundError,
    ValidationError,
)


@dataclass(frozen=True)
class SupplierDTO:
    id: str
    code: str
    name: str
    country: str
    contact_name: str
    contact_email: str
    contact_phone: str
    notes: str
    is_active: bool
    row_version: int


@dataclass(frozen=True)
class ProductDTO:
    id: str
    sku: str
    name: str
    description: str
    category: str
    unit_of_measure: str
    unit_weight: Decimal | None
    weight_unit: str
    unit_volume: Decimal | None
    volume_unit: str
    is_active: bool
    row_version: int


def _to_supplier_dto(m: SupplierModel) -> SupplierDTO:
    return SupplierDTO(
        id=m.id,
        code=m.code,
        name=m.name,
        country=m.country,
        contact_name=m.contact_name,
        contact_email=m.contact_email,
        contact_phone=m.contact_phone,
        notes=m.notes,
        is_active=m.is_active,
        row_version=m.row_version,
    )


def _to_product_dto(m: ProductModel) -> ProductDTO:
    return ProductDTO(
        id=m.id,
        sku=m.sku,
        name=m.name,
        description=m.description,
        category=m.category,
        unit_of_measure=m.unit_of_measure,
        unit_weight=m.unit_weight,
        weight_unit=m.weight_unit,
        unit_volume=m.unit_volume,
        volume_unit=m.volume_unit,
        is_active=m.is_active,
        row_version=m.row_version,
    )


class SupplierService:
    def __init__(self, db: DatabaseManager) -> None:
        self._db = db

    def list_suppliers(self, search: str = "", active_only: bool = False) -> list[SupplierDTO]:
        with self._db.session() as session:
            stmt = select(SupplierModel).order_by(SupplierModel.name)
            if active_only:
                stmt = stmt.where(SupplierModel.is_active.is_(True))
            if search and search.strip():
                pat = f"%{search.strip()}%"
                stmt = stmt.where(
                    or_(
                        SupplierModel.code.ilike(pat),
                        SupplierModel.name.ilike(pat),
                        SupplierModel.country.ilike(pat),
                    )
                )
            return [_to_supplier_dto(s) for s in session.scalars(stmt).all()]

    def get_supplier(self, supplier_id: str) -> SupplierDTO:
        with self._db.session() as session:
            sup = session.get(SupplierModel, supplier_id)
            if sup is None:
                raise NotFoundError("Proveedor no encontrado.")
            return _to_supplier_dto(sup)

    def create_supplier(
        self,
        actor: Actor,
        code: str,
        name: str,
        country: str = "",
        contact_name: str = "",
        contact_email: str = "",
        contact_phone: str = "",
        notes: str = "",
    ) -> SupplierDTO:
        require_permission(actor, Permission.WRITE_OPERATIONS)
        clean_code = (code or "").strip().upper()
        clean_name = (name or "").strip()
        if not clean_code:
            raise ValidationError("El código del proveedor es obligatorio.")
        if not clean_name:
            raise ValidationError("El nombre del proveedor es obligatorio.")

        with self._db.session() as session:
            exists = session.scalar(select(SupplierModel).where(SupplierModel.code == clean_code))
            if exists is not None:
                raise ConflictError(f"Ya existe un proveedor con código '{clean_code}'.")

            sup = SupplierModel(
                code=clean_code,
                name=clean_name,
                country=(country or "").strip(),
                contact_name=(contact_name or "").strip(),
                contact_email=(contact_email or "").strip(),
                contact_phone=(contact_phone or "").strip(),
                notes=(notes or "").strip(),
                is_active=True,
            )
            session.add(sup)
            session.flush()
            record_audit(
                session,
                actor,
                entity_type="supplier",
                entity_id=sup.id,
                action=AuditAction.CREATE,
                new_values={"code": sup.code, "name": sup.name, "country": sup.country},
                summary=f"Alta de proveedor {sup.code} - {sup.name}",
            )
            return _to_supplier_dto(sup)

    def update_supplier(
        self,
        actor: Actor,
        supplier_id: str,
        code: str,
        name: str,
        country: str = "",
        contact_name: str = "",
        contact_email: str = "",
        contact_phone: str = "",
        notes: str = "",
        expected_row_version: int | None = None,
    ) -> SupplierDTO:
        require_permission(actor, Permission.WRITE_OPERATIONS)
        clean_code = (code or "").strip().upper()
        clean_name = (name or "").strip()
        if not clean_code or not clean_name:
            raise ValidationError("Código y nombre del proveedor son obligatorios.")

        with self._db.session() as session:
            sup = session.get(SupplierModel, supplier_id)
            if sup is None:
                raise NotFoundError("Proveedor no encontrado.")
            if expected_row_version is not None and sup.row_version != expected_row_version:
                raise ConcurrencyError(
                    "El proveedor fue modificado recientemente. Recargue antes de guardar."
                )
            dup = session.scalar(
                select(SupplierModel).where(
                    SupplierModel.code == clean_code, SupplierModel.id != supplier_id
                )
            )
            if dup is not None:
                raise ConflictError(f"Ya existe otro proveedor con código '{clean_code}'.")

            old_vals = {
                "code": sup.code,
                "name": sup.name,
                "country": sup.country,
                "contact_name": sup.contact_name,
                "contact_email": sup.contact_email,
            }
            sup.code = clean_code
            sup.name = clean_name
            sup.country = (country or "").strip()
            sup.contact_name = (contact_name or "").strip()
            sup.contact_email = (contact_email or "").strip()
            sup.contact_phone = (contact_phone or "").strip()
            sup.notes = (notes or "").strip()
            sup.row_version += 1
            session.flush()
            record_audit(
                session,
                actor,
                entity_type="supplier",
                entity_id=sup.id,
                action=AuditAction.UPDATE,
                old_values=old_vals,
                new_values={
                    "code": sup.code,
                    "name": sup.name,
                    "country": sup.country,
                    "contact_name": sup.contact_name,
                    "contact_email": sup.contact_email,
                },
                summary=f"Edición de proveedor {sup.code}",
            )
            return _to_supplier_dto(sup)

    def set_supplier_active(self, actor: Actor, supplier_id: str, is_active: bool) -> SupplierDTO:
        require_permission(actor, Permission.WRITE_OPERATIONS)
        with self._db.session() as session:
            sup = session.get(SupplierModel, supplier_id)
            if sup is None:
                raise NotFoundError("Proveedor no encontrado.")
            old_active = sup.is_active
            sup.is_active = is_active
            sup.row_version += 1
            session.flush()
            record_audit(
                session,
                actor,
                entity_type="supplier",
                entity_id=sup.id,
                action=AuditAction.REACTIVATE if is_active else AuditAction.DEACTIVATE,
                old_values={"is_active": old_active},
                new_values={"is_active": is_active},
                summary=(
                    f"{'Reactivación' if is_active else 'Desactivación'} de proveedor {sup.code}"
                ),
            )
            return _to_supplier_dto(sup)

    def delete_supplier(self, actor: Actor, supplier_id: str) -> None:
        require_permission(actor, Permission.WRITE_OPERATIONS)
        with self._db.session() as session:
            sup = session.get(SupplierModel, supplier_id)
            if sup is None:
                raise NotFoundError("Proveedor no encontrado.")
            ref_count = session.scalar(
                select(func.count())
                .select_from(ImportOperationModel)
                .where(ImportOperationModel.supplier_id == supplier_id)
            )
            if ref_count and ref_count > 0:
                raise ConflictError(
                    f"No se puede eliminar el proveedor '{sup.name}' porque está referenciado "
                    f"por {ref_count} operación(es) histórica(s). Desactívelo en su lugar."
                )
            old_vals = {"code": sup.code, "name": sup.name}
            session.delete(sup)
            record_audit(
                session,
                actor,
                entity_type="supplier",
                entity_id=supplier_id,
                action=AuditAction.DEACTIVATE,
                old_values=old_vals,
                summary=f"Eliminación de proveedor sin uso {sup.code}",
            )


class ProductService:
    def __init__(self, db: DatabaseManager) -> None:
        self._db = db

    def list_products(
        self,
        search: str = "",
        category: str = "",
        active_only: bool = False,
    ) -> list[ProductDTO]:
        with self._db.session() as session:
            stmt = select(ProductModel).order_by(ProductModel.sku)
            if active_only:
                stmt = stmt.where(ProductModel.is_active.is_(True))
            if category and category.strip():
                stmt = stmt.where(ProductModel.category == category.strip())
            if search and search.strip():
                pat = f"%{search.strip()}%"
                stmt = stmt.where(
                    or_(
                        ProductModel.sku.ilike(pat),
                        ProductModel.name.ilike(pat),
                        ProductModel.category.ilike(pat),
                    )
                )
            return [_to_product_dto(p) for p in session.scalars(stmt).all()]

    def list_categories(self) -> list[str]:
        with self._db.session() as session:
            stmt = (
                select(ProductModel.category)
                .where(ProductModel.category != "")
                .distinct()
                .order_by(ProductModel.category)
            )
            return list(session.scalars(stmt).all())

    def get_product(self, product_id: str) -> ProductDTO:
        with self._db.session() as session:
            prod = session.get(ProductModel, product_id)
            if prod is None:
                raise NotFoundError("Producto no encontrado.")
            return _to_product_dto(prod)

    def _validate_product_fields(
        self,
        sku: str,
        name: str,
        unit_of_measure: str,
        unit_weight: Decimal | None,
        weight_unit: str,
        unit_volume: Decimal | None,
        volume_unit: str,
    ) -> tuple[str, str, str]:
        clean_sku = (sku or "").strip().upper()
        clean_name = (name or "").strip()
        if not clean_sku:
            raise ValidationError("El SKU del producto es obligatorio.")
        if not clean_name:
            raise ValidationError("El nombre del producto es obligatorio.")
        c_unit = canonical_unit(unit_of_measure)
        if unit_weight is not None:
            normalize_weight_to_kg(unit_weight, weight_unit)
        if unit_volume is not None:
            normalize_volume_to_m3(unit_volume, volume_unit)
        return clean_sku, clean_name, c_unit

    def create_product(
        self,
        actor: Actor,
        sku: str,
        name: str,
        unit_of_measure: str = "unidad",
        description: str = "",
        category: str = "",
        unit_weight: Decimal | None = None,
        weight_unit: str = "kg",
        unit_volume: Decimal | None = None,
        volume_unit: str = "m3",
    ) -> ProductDTO:
        require_permission(actor, Permission.WRITE_OPERATIONS)
        clean_sku, clean_name, clean_unit = self._validate_product_fields(
            sku, name, unit_of_measure, unit_weight, weight_unit, unit_volume, volume_unit
        )

        with self._db.session() as session:
            exists = session.scalar(select(ProductModel).where(ProductModel.sku == clean_sku))
            if exists is not None:
                raise ConflictError(f"Ya existe un producto con SKU '{clean_sku}'.")

            prod = ProductModel(
                sku=clean_sku,
                name=clean_name,
                description=(description or "").strip(),
                category=(category or "").strip(),
                unit_of_measure=clean_unit,
                unit_weight=unit_weight,
                weight_unit=(weight_unit or "kg").strip().lower(),
                unit_volume=unit_volume,
                volume_unit=(volume_unit or "m3").strip().lower(),
                is_active=True,
            )
            session.add(prod)
            session.flush()
            record_audit(
                session,
                actor,
                entity_type="product",
                entity_id=prod.id,
                action=AuditAction.CREATE,
                new_values={
                    "sku": prod.sku,
                    "name": prod.name,
                    "unit_of_measure": prod.unit_of_measure,
                },
                summary=f"Alta de producto {prod.sku} - {prod.name}",
            )
            return _to_product_dto(prod)

    def update_product(
        self,
        actor: Actor,
        product_id: str,
        sku: str,
        name: str,
        unit_of_measure: str = "unidad",
        description: str = "",
        category: str = "",
        unit_weight: Decimal | None = None,
        weight_unit: str = "kg",
        unit_volume: Decimal | None = None,
        volume_unit: str = "m3",
        expected_row_version: int | None = None,
    ) -> ProductDTO:
        """Update product catalog without modifying historical snapshots of closed imports."""
        require_permission(actor, Permission.WRITE_OPERATIONS)
        clean_sku, clean_name, clean_unit = self._validate_product_fields(
            sku, name, unit_of_measure, unit_weight, weight_unit, unit_volume, volume_unit
        )

        with self._db.session() as session:
            prod = session.get(ProductModel, product_id)
            if prod is None:
                raise NotFoundError("Producto no encontrado.")
            if expected_row_version is not None and prod.row_version != expected_row_version:
                raise ConcurrencyError(
                    "El producto fue modificado recientemente. Recargue antes de guardar."
                )
            dup = session.scalar(
                select(ProductModel).where(
                    ProductModel.sku == clean_sku, ProductModel.id != product_id
                )
            )
            if dup is not None:
                raise ConflictError(f"Ya existe otro producto con SKU '{clean_sku}'.")

            old_vals = {
                "sku": prod.sku,
                "name": prod.name,
                "unit_of_measure": prod.unit_of_measure,
                "unit_weight": prod.unit_weight,
                "unit_volume": prod.unit_volume,
            }
            prod.sku = clean_sku
            prod.name = clean_name
            prod.description = (description or "").strip()
            prod.category = (category or "").strip()
            prod.unit_of_measure = clean_unit
            prod.unit_weight = unit_weight
            prod.weight_unit = (weight_unit or "kg").strip().lower()
            prod.unit_volume = unit_volume
            prod.volume_unit = (volume_unit or "m3").strip().lower()
            prod.row_version += 1
            session.flush()
            record_audit(
                session,
                actor,
                entity_type="product",
                entity_id=prod.id,
                action=AuditAction.UPDATE,
                old_values=old_vals,
                new_values={
                    "sku": prod.sku,
                    "name": prod.name,
                    "unit_of_measure": prod.unit_of_measure,
                    "unit_weight": prod.unit_weight,
                    "unit_volume": prod.unit_volume,
                },
                summary=f"Edición de producto {prod.sku}",
            )
            return _to_product_dto(prod)

    def set_product_active(self, actor: Actor, product_id: str, is_active: bool) -> ProductDTO:
        require_permission(actor, Permission.WRITE_OPERATIONS)
        with self._db.session() as session:
            prod = session.get(ProductModel, product_id)
            if prod is None:
                raise NotFoundError("Producto no encontrado.")
            old_active = prod.is_active
            prod.is_active = is_active
            prod.row_version += 1
            session.flush()
            record_audit(
                session,
                actor,
                entity_type="product",
                entity_id=prod.id,
                action=AuditAction.REACTIVATE if is_active else AuditAction.DEACTIVATE,
                old_values={"is_active": old_active},
                new_values={"is_active": is_active},
                summary=(
                    f"{'Reactivación' if is_active else 'Desactivación'} de producto {prod.sku}"
                ),
            )
            return _to_product_dto(prod)

    def delete_product(self, actor: Actor, product_id: str) -> None:
        require_permission(actor, Permission.WRITE_OPERATIONS)
        with self._db.session() as session:
            prod = session.get(ProductModel, product_id)
            if prod is None:
                raise NotFoundError("Producto no encontrado.")
            ref_count = session.scalar(
                select(func.count())
                .select_from(ImportLineModel)
                .where(ImportLineModel.product_id == product_id)
            )
            if ref_count and ref_count > 0:
                raise ConflictError(
                    f"No se puede eliminar el producto '{prod.sku}' porque está referenciado "
                    f"en {ref_count} línea(s) de operación. Desactívelo en su lugar."
                )
            old_vals = {"sku": prod.sku, "name": prod.name}
            session.delete(prod)
            record_audit(
                session,
                actor,
                entity_type="product",
                entity_id=product_id,
                action=AuditAction.DEACTIVATE,
                old_values=old_vals,
                summary=f"Eliminación de producto sin uso {prod.sku}",
            )
