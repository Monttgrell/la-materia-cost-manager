# Manual de Usuario — La Matería Cost Manager (MVP v0.1.0)

## 1. Primer Inicio y Acceso Seguro
1. Ejecute `LaMateria.exe` (Windows) o `LaMateria.app` (macOS).
2. En el primer arranque, el asistente solicitará crear la cuenta del **primer Administrador** (usuario, nombre completo y contraseña de al menos 8 caracteres). No existen contraseñas predeterminadas.
3. En accesos posteriores, inicie sesión con su usuario y contraseña.
4. Desde el panel lateral inferior puede cambiar su contraseña o cambiar de usuario.

### Roles disponibles
- **Administrador**: Acceso completo, incluyendo gestión de usuarios, preferencias globales, **reapertura de importaciones cerradas** y **restauración de respaldos**.
- **Operador**: Gestión de proveedores, productos, importaciones, gastos, cálculos, cierre de operaciones, simulaciones comerciales, cotizaciones, intercambio Excel y consulta de historial.

## 2. Flujo de Trabajo Recomendado
1. **Proveedores**: Registre sus proveedores (código único, nombre, país, contacto).
2. **Productos**: Registre su catálogo con SKU único, unidad de medida y opcionalmente peso y volumen unitario (obligatorios si usará prorrateo por peso o volumen).
3. **Importaciones y Prorrateo**:
   - Cree una nueva importación con código único, proveedor, fecha, moneda principal y tipo de cambio.
   - En la pestaña **1. Líneas y Lotes**, agregue los productos con lote, cantidad, precio unitario de origen, moneda y tipo de cambio (para `CLP` el cambio es `1`).
   - En la pestaña **2. Gastos**, registre fletes, seguros, aduanas, impuestos, transporte u otros. Indique si cada gasto se **incluye o excluye del costo** (por ejemplo, impuestos recuperables), su **método de prorrateo** (*Valor, Cantidad, Peso o Volumen*) y su **alcance** (*Todas las líneas* o líneas específicas).
   - Presione **Guardar entradas** y luego **Calcular prorrateo**.
   - Revise la pestaña **3. Resultados y Conciliación**: verá el banner de conciliación exacta (`Dif. $0 CLP`), los costos por línea/lote, el promedio ponderado consolidado por SKU y el desglose exacto de cómo se asignó cada gasto.
   - Cuando los valores estén revisados, presione **Cerrar (congelar)** para inmovilizar esa versión de cálculo.
   - Si posteriormente necesita corregir una importación cerrada, un Administrador puede usar **Reabrir (Admin)** indicando el motivo: se abrirá una nueva revisión conservando intactas y consultables todas las versiones congeladas anteriores.

## 3. Simulador Comercial
- Seleccione una importación calculada, la versión de cálculo y el SKU o lote.
- Ingrese un **Precio neto de venta (sin IVA)**, un **Margen objetivo (%)** o un **Markup objetivo (%)**, junto con las unidades estimadas.
- El sistema calcula utilidad bruta unitaria, utilidad bruta total, margen bruto, markup y precios sugeridos en tiempo real.
- Guarde escenarios independientes para consulta o exportación sin modificar nunca el costo base de la importación.
- *Importante*: La utilidad bruta estimada **no equivale a la utilidad neta empresarial**.

## 4. Comparador de Cotizaciones
- Cree un **Grupo comparativo** (p. ej. campaña o licitación) y agregue una o más **Alternativas** con sus productos y gastos estimados.
- El comparador normaliza todas las monedas a CLP reutilizando el mismo motor de prorrateo, ordena las alternativas por costo total estimado y muestra diferencias monetarias y porcentuales por SKU.
- Si las alternativas tienen cantidades distintas (p. ej. 100 vs 200 unidades), monedas diferentes o unidades incompatibles, se mostrará una advertencia explícita.
- Las cotizaciones son siempre **costos estimados** y nunca se convierten automáticamente en costos efectivos.

## 5. Importar y Exportar Excel (`.xlsx`)
- Descargue la **plantilla oficial `.xlsx`** desde el módulo *Importar / Exportar*.
- Complete las hojas necesarias (`Proveedores`, `Productos`, `Importaciones`, `Lineas`, `Gastos`) sin macros ni fórmulas activas.
- Seleccione el archivo y ejecute **Validar**: verá una vista previa y, si existe algún error, la tabla indicará exactamente **hoja, fila, columna y motivo**.
- Solo cuando existan **0 errores** podrá confirmar la importación (transaccional todo-o-nada).
- Exporte catálogos, operaciones con conciliación completa, comparaciones de cotizaciones y escenarios comerciales a `.xlsx`.

## 6. Historial, Respaldos y Modo Portable
- **Historial**: Permite auditar quién realizó cada operación, cuándo y qué valores cambiaron. No es modificable desde la interfaz.
- **Respaldos**: La aplicación realiza un respaldo automático diario mientras permanece abierta y permite crear respaldos manuales en cualquier momento desde *Configuración → Respaldos y Restauración*.
- **Restauración**: Un Administrador puede restaurar cualquier respaldo `.sqlite3` validado; antes de reemplazar la base actual se crea automáticamente una copia preventiva.
- **Traslado entre equipos**: Use siempre un respaldo creado desde la aplicación. Nunca abra la misma base de datos simultáneamente desde carpetas sincronizadas (OneDrive/Google Drive) ni unidades de red.
