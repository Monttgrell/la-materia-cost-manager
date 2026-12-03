"""Shared domain and application enumerations."""

from enum import StrEnum


class UserRole(StrEnum):
    ADMIN = "ADMIN"
    OPERATOR = "OPERATOR"


class OperationType(StrEnum):
    IMPORT = "IMPORT"
    QUOTATION = "QUOTATION"


class ImportStatus(StrEnum):
    DRAFT = "DRAFT"
    CALCULATED = "CALCULATED"
    CLOSED = "CLOSED"


class ExpenseCategory(StrEnum):
    FREIGHT = "FREIGHT"
    INSURANCE = "INSURANCE"
    CUSTOMS = "CUSTOMS"
    TAXES = "TAXES"
    TRANSPORT = "TRANSPORT"
    OTHER = "OTHER"


EXPENSE_CATEGORY_LABELS: dict[ExpenseCategory, str] = {
    ExpenseCategory.FREIGHT: "Flete",
    ExpenseCategory.INSURANCE: "Seguros",
    ExpenseCategory.CUSTOMS: "Aduanas",
    ExpenseCategory.TAXES: "Impuestos",
    ExpenseCategory.TRANSPORT: "Transporte",
    ExpenseCategory.OTHER: "Otros",
}


class ProrationMethod(StrEnum):
    VALUE = "VALUE"
    QUANTITY = "QUANTITY"
    WEIGHT = "WEIGHT"
    VOLUME = "VOLUME"


PRORATION_METHOD_LABELS: dict[ProrationMethod, str] = {
    ProrationMethod.VALUE: "Valor de mercancía",
    ProrationMethod.QUANTITY: "Cantidad",
    ProrationMethod.WEIGHT: "Peso total (kg)",
    ProrationMethod.VOLUME: "Volumen total (m³)",
}


class CostNature(StrEnum):
    EFFECTIVE = "EFFECTIVE"
    ESTIMATED = "ESTIMATED"


IMPORT_STATUS_LABELS: dict[ImportStatus, str] = {
    ImportStatus.DRAFT: "Borrador",
    ImportStatus.CALCULATED: "Calculado",
    ImportStatus.CLOSED: "Cerrado",
}


USER_ROLE_LABELS: dict[UserRole, str] = {
    UserRole.ADMIN: "Administrador",
    UserRole.OPERATOR: "Operador",
}


class AuditAction(StrEnum):
    CREATE = "CREATE"
    UPDATE = "UPDATE"
    DEACTIVATE = "DEACTIVATE"
    REACTIVATE = "REACTIVATE"
    CALCULATE = "CALCULATE"
    CLOSE = "CLOSE"
    REOPEN = "REOPEN"
    DUPLICATE = "DUPLICATE"
    EXCEL_IMPORT = "EXCEL_IMPORT"
    EXCEL_EXPORT = "EXCEL_EXPORT"
    BACKUP = "BACKUP"
    RESTORE = "RESTORE"
    LOGIN = "LOGIN"
    PASSWORD_CHANGE = "PASSWORD_CHANGE"
