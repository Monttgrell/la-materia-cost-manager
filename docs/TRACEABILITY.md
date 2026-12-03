# Matriz de Trazabilidad — LM-PRR-ERS v0.1

Estado: `Verified` (técnicamente implementado y cubierto por pruebas automatizadas; aprobación empresarial pendiente de validación con operador real).

| Req ID | Descripción | Módulo / Código | Pruebas | Estado |
| --- | --- | --- | --- | --- |
| `RF-01` | Proveedores, productos e importaciones | `application/services/{catalog,import}_service.py`, `infrastructure/db/models.py`, `presentation/views/{suppliers,products,imports}_view.py` | `tests/integration/test_application_services.py`, `tests/ui/test_desktop_ui.py` | Verified |
| `RF-02` | Valores de origen, divisas y normalización CLP | `domain/proration.py`, `application/services/import_service.py` | `tests/unit/test_proration.py`, `tests/integration/test_application_services.py` | Verified |
| `RF-03` | Registro de gastos, categorías, inclusión y alcance | `domain/proration.py`, `application/services/import_service.py`, `presentation/views/imports_view.py` | `tests/unit/test_proration.py`, `tests/integration/test_application_services.py` | Verified |
| `RF-04` | Prorrateo por 4 bases (valor, cantidad, peso, volumen) | `domain/proration.py`, `domain/rounding.py`, `domain/units.py` | `tests/unit/test_proration.py`, `tests/unit/test_formatting_and_units.py` | Verified |
| `RF-05` | Costo real por producto/lote y consolidado SKU | `domain/proration.py`, `presentation/views/imports_view.py` | `tests/unit/test_proration.py`, `tests/ui/test_desktop_ui.py` | Verified |
| `RF-06` | Simulador comercial (margen, markup, utilidad bruta) | `domain/commercial.py`, `application/services/commercial_service.py`, `presentation/views/simulator_view.py` | `tests/unit/test_commercial.py`, `tests/integration/test_application_services.py`, `tests/ui/test_desktop_ui.py` | Verified |
| `RF-07` | Comparador de cotizaciones y advertencias | `domain/comparator.py`, `application/services/quotation_service.py`, `presentation/views/quotations_view.py` | `tests/unit/test_comparator.py`, `tests/integration/test_application_services.py` | Verified |
| `RF-08` | Auditoría e historial inmutable de versiones | `application/audit.py`, `application/services/import_service.py`, `presentation/views/history_view.py` | `tests/integration/test_application_services.py`, `tests/ui/test_desktop_ui.py` | Verified |
| `RF-09` | Plantillas, importación transaccional y exportación Excel | `infrastructure/excel/workbook.py`, `application/services/excel_service.py`, `presentation/views/excel_view.py` | `tests/integration/test_excel.py` | Verified |
| `RN-01..09` | Reglas financieras, redondeo, mayores restos, conciliación | `domain/{proration,rounding,units}.py` | `tests/unit/test_proration.py` (91% branch cov) | Verified |
| `RN-10..11` | Reglas comerciales y denominadores inválidos | `domain/commercial.py` | `tests/unit/test_commercial.py` | Verified |
| `RNF-01` | Autenticación Argon2id y RBAC en capa de aplicación | `infrastructure/security/passwords.py`, `application/security.py`, `application/services/auth_service.py` | `tests/integration/test_application_services.py`, `tests/ui/test_desktop_ui.py` | Verified |
| `RNF-02` | Integridad transaccional, FK y bloqueo concurrencia | `infrastructure/db/{models,session}.py`, `infrastructure/storage.py` | `tests/integration/test_persistence_and_migrations.py` | Verified |
| `RNF-03` | Reproducibilidad y versionado de algoritmo | `domain/proration.py`, `application/services/import_service.py` | `tests/unit/test_proration.py`, `tests/integration/test_application_services.py` | Verified |
| `RNF-04` | Respaldos SQLite consistentes y restauración validada | `infrastructure/db/backup.py`, `application/services/dashboard_settings_service.py` | `tests/integration/test_persistence_and_migrations.py`, `tests/integration/test_application_services.py` | Verified |
| `RNF-05` | UI en español, HiDPI, desgloses y errores accionables | `presentation/{theme,widgets,main_window}.py`, `presentation/views/*.py` | `tests/ui/test_desktop_ui.py` | Verified |
| `RNF-06` | Rendimiento ≤ 3 s para 500 líneas × 30 gastos | `domain/proration.py` | `tests/unit/test_performance.py` (< 0.5 s) | Verified |
| `RNF-07` | Seguridad Excel (sin macros/fórmulas, neutralización) | `infrastructure/excel/workbook.py` | `tests/integration/test_excel.py` | Verified |
