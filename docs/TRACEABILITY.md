# Matriz de Trazabilidad — LM-PRR-ERS v0.1

Estado: `Pending` · `In Progress` · `Implemented` · `Verified`

| Req ID | Descripción | Módulo / Código | Pruebas | Estado |
| --- | --- | --- | --- | --- |
| `RF-01` | Proveedores, productos e importaciones | `application/services/`, `infrastructure/db/models.py`, `presentation/views/` | `tests/integration/`, `tests/ui/` | Pending |
| `RF-02` | Valores de origen, divisas y normalización CLP | `domain/proration.py`, `application/services/import_service.py` | `tests/unit/test_proration.py` | Pending |
| `RF-03` | Registro de gastos, categorías, inclusión y alcance | `domain/proration.py`, `application/services/import_service.py` | `tests/unit/test_proration.py`, `tests/integration/` | Pending |
| `RF-04` | Prorrateo por 4 bases (valor, cantidad, peso, volumen) | `domain/proration.py` | `tests/unit/test_proration.py` | Pending |
| `RF-05` | Costo real por producto/lote y consolidado SKU | `domain/proration.py`, `presentation/views/imports_view.py` | `tests/unit/test_proration.py`, `tests/integration/` | Pending |
| `RF-06` | Simulador comercial (margen, markup, utilidad bruta) | `domain/commercial.py`, `presentation/views/simulator_view.py` | `tests/unit/test_commercial.py` | Pending |
| `RF-07` | Comparador de cotizaciones y advertencias | `domain/comparator.py`, `presentation/views/quotations_view.py` | `tests/unit/test_comparator.py` | Pending |
| `RF-08` | Auditoría e historial inmutable de versiones | `application/services/audit_service.py`, `presentation/views/history_view.py` | `tests/integration/test_audit.py` | Pending |
| `RF-09` | Plantillas, importación transaccional y exportación Excel | `infrastructure/excel/`, `application/services/excel_service.py` | `tests/integration/test_excel.py` | Pending |
| `RN-01..09` | Reglas financieras, redondeo, mayores restos, conciliación | `domain/proration.py`, `domain/rounding.py`, `domain/units.py` | `tests/unit/test_proration.py` | Pending |
| `RN-10..11` | Reglas comerciales y denominadores inválidos | `domain/commercial.py` | `tests/unit/test_commercial.py` | Pending |
| `RNF-01` | Autenticación Argon2id y RBAC en capa de aplicación | `infrastructure/security/`, `application/services/auth_service.py` | `tests/integration/test_auth_rbac.py` | Pending |
| `RNF-02` | Integridad transaccional, FK y bloqueo concurrencia | `infrastructure/db/` | `tests/integration/test_persistence.py` | Pending |
| `RNF-03` | Reproducibilidad y versionado de algoritmo | `domain/proration.py` | `tests/unit/test_proration.py` | Pending |
| `RNF-04` | Respaldos SQLite consistentes y restauración validada | `infrastructure/db/backup.py`, `application/services/backup_service.py` | `tests/integration/test_backup.py` | Pending |
| `RNF-05` | UI en español, HiDPI, desgloses y errores accionables | `presentation/` | `tests/ui/` | Pending |
| `RNF-06` | Rendimiento ≤ 3 s para 500 líneas × 30 gastos | `domain/proration.py` | `tests/unit/test_performance.py` | Pending |
| `RNF-07` | Seguridad Excel (sin macros/fórmulas, neutralización CSV/Excel) | `infrastructure/excel/` | `tests/integration/test_excel.py` | Pending |
