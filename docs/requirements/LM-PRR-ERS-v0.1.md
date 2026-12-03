# La Matería — Especificación de Requisitos de Software (LM-PRR-ERS v0.1)

| Identificación | Estado |
| --- | --- |
| **LM-PRR-ERS · Versión 0.1** | 03 de diciembre de 2026 · Borrador |
| **Producto mínimo viable (MVP)** | Pendiente de revisión y aprobación del negocio |

> Fuente original preservada textualmente en [LM-PRR-ERS-v0.1.txt](LM-PRR-ERS-v0.1.txt).

## 1. Propósito y problema

Centralizar los datos y gastos de una importación para distribuirlos de forma reproducible entre sus productos, determinar costos unitarios y evaluar alternativas de compra y venta. El MVP debe reducir cálculos manuales y permitir explicar cómo se obtuvo cada resultado, sin sustituir la contabilidad ni el ERP de la empresa.

## 2. Alcance funcional

Incluye nueve capacidades obligatorias:
1. Registros de importaciones, proveedores y productos.
2. Cantidades, precios y tipo de cambio.
3. Gastos.
4. Prorrateo por cuatro bases.
5. Costos por producto y lote.
6. Simulación comercial.
7. Comparación de cotizaciones.
8. Auditoría.
9. Intercambio Excel.

**Fuera de alcance propuesto**: integración Facto, inventario físico, facturación, pagos, contabilidad formal, cálculo automático de tributos aduaneros, consulta automática de divisas, OCR, pronósticos y flujos de aprobación multinivel.

## 3. Actores propuestos

| Actor | Responsabilidad |
| --- | --- |
| **Operador** | Registra datos, gastos y cotizaciones; calcula, simula e importa/exporta. |
| **Administrador / responsable** | Administra accesos, revisa historial y corrige o cierra operaciones. Una misma persona puede asumir ambos roles. |

## 4. Resultado esperado

Una operación de importación puede reconstruirse desde sus datos de origen hasta el costo final y los escenarios de venta, conservando las versiones y diferencias. Las cotizaciones son escenarios separados de los costos efectivos.

## Requisitos Funcionales (Prioridad: Must)

### RF-01 | Gestionar registros maestros e importaciones
Crear, consultar, editar y desactivar proveedores y productos (identificador, nombre, SKU único para productos, unidad de medida). Crear importaciones con código único, referencia, proveedor, fechas, moneda, estado y líneas de productos/lotes. Permitir buscar por código, proveedor, SKU y fecha.

- **Aceptación**: Al guardar una importación con dos líneas válidas, se recuperan ambas y sus referencias. Se impiden códigos/SKU duplicados y borrar maestros ya utilizados.

### RF-02 | Registrar valores de origen y divisas
Por línea: producto, identificador de lote, cantidad positiva, precio unitario de origen no negativo, moneda, tipo de cambio y fecha de referencia; peso y volumen unitarios opcionales. Normalizar los valores a CLP. Los datos históricos conservan el cambio aplicado.

- **Aceptación**: Una línea de 10 unidades a USD 5 y cambio 900 CLP/USD registra un subtotal de $45.000 CLP. Un cambio cero o ausente para moneda extranjera bloquea el cálculo.

### RF-03 | Registrar gastos
Ingresar múltiples gastos por importación, indicando categoría (flete, seguro, aduanas, impuestos, transporte u otro), descripción, monto, moneda, cambio, fecha, referencia documental, inclusión en costo y base de reparto. Permitir imputación a todas o a determinadas líneas.

- **Aceptación**: Se guardan gastos separados de distintas monedas y categorías. Un gasto excluido del costo permanece visible, pero no incrementa el costo unitario.

### RF-04 | Distribuir gastos
Permitir elegir para cada gasto una base: valor de mercancía en CLP, cantidad, peso total o volumen total. Mostrar base de cada línea, proporción, gasto asignado y conciliación. Recalcular cuando cambien datos; no distribuir si faltan bases válidas.

- **Aceptación**: Para un gasto de $10.000 y bases 1:3, asigna $2.500 y $7.500. El total asignado coincide con el gasto. Si falta peso en una línea incluida, se informa el error.

### RF-05 | Obtener costo real por producto y lote
Mostrar subtotal de origen, gastos asignados por categoría, costo total y costo unitario por línea/lote; agregar por SKU con promedio ponderado por cantidad cuando las unidades sean comparables. Diferenciar costos estimados de efectivos.

- **Aceptación**: El costo total de las líneas coincide con el costo de mercancía más los gastos incluidos; el costo unitario se obtiene de dividir por la cantidad de la línea.

### RF-06 | Simular precios y rentabilidad
Crear escenarios sin alterar el costo de importación. Permitir ingresar precio neto de venta o margen/markup objetivo; calcular precio sugerido, utilidad bruta unitaria, margen, markup y utilidad bruta estimada según unidades simuladas. Identificar los valores netos de impuestos de venta.

- **Aceptación**: Con costo $1.000 y precio $1.250, el margen es 20%, el markup 25% y la utilidad unitaria $250. Cambiar el escenario no modifica el costo base.

### RF-07 | Comparar cotizaciones
Registrar alternativas de compra vinculadas a un grupo de comparación, con proveedor, productos, cantidades, precio, cambio, gastos estimados y fecha de validez opcional. Calcular costos con el mismo motor y mostrar diferencias por SKU, total y costo unitario. Advertir si moneda normalizada, cantidades o unidades no son comparables.

- **Aceptación**: Dos alternativas muestran sus costos normalizados a CLP y diferencias. Una cotización de 100 unidades frente a otra de 200 se identifica como comparación de cantidades distintas. Ninguna se registra como costo efectivo automáticamente.

### RF-08 | Conservar historial auditable
Registrar quién, cuándo, qué entidad, qué acción y valores anteriores/nuevos en altas, cambios, cierres, reaperturas, cálculos e importaciones Excel. Asociar cada resultado guardado a la versión de entradas, criterios y algoritmo. Evitar modificación o eliminación del historial desde la interfaz.

- **Aceptación**: Al modificar un gasto, se conserva la versión previa y el usuario/fecha. Un resultado cerrado permanece consultable aun después de una corrección autorizada que crea nueva versión.

### RF-09 | Importar y exportar Excel
Ofrecer plantilla `.xlsx` con hojas de proveedores, productos, importaciones, líneas/lotes y gastos; validar formato, encabezados, campos obligatorios, referencias y duplicados antes de confirmar. Exportar datos, resultados por línea/lote, distribución de gastos y comparaciones a `.xlsx`.

- **Aceptación**: Un archivo válido se importa tras vista previa; uno con errores identifica hoja, fila y motivo y no aplica cambios parciales. La exportación incluye identificadores, moneda, cambio, totales y versión del cálculo.

## 5. Flujo de operación propuesto

`Borrador → carga de líneas y gastos → validación → cálculo → revisión → cierre`

Una corrección posterior genera una versión nueva mediante reapertura autorizada. Los escenarios comerciales y cotizaciones pueden guardarse independientemente del cierre.

> **Nota**: cierre significa congelar una versión de cálculo para consulta, no emitir un documento contable ni acreditar cumplimiento tributario.

## Reglas de Negocio

### Motor de prorrateo (RN-01 a RN-09)

| ID | Regla / fórmula |
| --- | --- |
| **RN-01** | `Vᵢ = qᵢ × pᵢ × TCᵢ`. Valor de origen de la línea en CLP; `TC` = CLP por unidad de moneda. Para CLP, `TC = 1`. |
| **RN-02** | `Gⱼ = montoⱼ × TCⱼ`. Gasto convertido a CLP; solo se reparte si se marca como incorporable al costo. |
| **RN-03** | Base `Bᵢ`: `Vᵢ` (valor), `qᵢ` (cantidad), `qᵢ × peso_unitario_kg`, o `qᵢ × volumen_unitario_m3`. Usar unidades normalizadas y compatibles. |
| **RN-04** | `Aᵢⱼ = Gⱼ × Bᵢ / Σ Bₖ`, sumando solo líneas elegibles del gasto `j`. Para las no elegibles, `Aᵢⱼ = 0`. Bloquear si el denominador es cero o faltan datos. |
| **RN-05** | `Cᵢ = Vᵢ + Σ Aᵢⱼ`; `CUᵢ = Cᵢ / qᵢ`. Costo agregado por SKU = `Σ Cᵢ / Σ qᵢ` para líneas del mismo SKU y unidad. |
| **RN-06** | Conciliación: `Σ Aᵢⱼ = Gⱼ` para cada gasto incluido y `Σ Cᵢ = Σ Vᵢ + Σ Gⱼ` incluidos (tras normalizar moneda y redondeo). |
| **RN-07** | Impuestos: indicar si se incluyen o excluyen del costo. No automatizar la clasificación ni asumir una tasa. |
| **RN-08** | Calcular con aritmética decimal. Totales CLP a peso entero, costos unitarios con al menos 4 decimales internos; repartir residuos mediante mayores restos y desempate por ID de línea. Conservar totales originales y convertidos. |
| **RN-09** | Cantidad positiva; precio, peso, volumen y gastos no negativos en MVP; cambio positivo. Si se elige base de peso o volumen, exigir datos para todas las líneas elegibles. No repartir por cantidades de unidades incompatibles. |

### Reglas comerciales (RN-10 a RN-11)

- **RN-10**: Precio neto `P`, costo unitario `C`:
  - `utilidad_bruta = P − C`
  - `margen = (P − C) / P`
  - `markup = (P − C) / C`
  - `precio_margen_objetivo(m) = C / (1 − m)`
  - `precio_markup_objetivo(u) = C × (1 + u)`
- **RN-11**: Exigir `P > 0` para margen, `C > 0` para markup y `m < 100%` para precio objetivo. Mostrar `"no aplicable"` si no hay denominador. `utilidad_bruta_estimada = (P − C) × unidades_venta`. No equivale a utilidad neta de la empresa.

## 7. Entidades conceptuales mínimas

- **Proveedor / Producto**: identificador estable, nombre; SKU y unidad del producto. Un proveedor tiene muchas operaciones.
- **Importación / Cotización**: código, tipo de operación, proveedor, moneda, fechas, estado; cotización pertenece a grupo comparativo.
- **Línea / Lote**: pertenece a una operación y referencia producto; cantidad, precio, TC, peso, volumen, lote.
- **Gasto / Asignación**: gasto pertenece a operación; categoría, monto, inclusión, base y alcance. Asignación relaciona gasto con línea y versión.
- **Versión de cálculo**: instantánea de entradas, reglas, distribución, resultados y fecha.
- **Escenario de venta**: referencia a línea/lote o costo agregado y versión; precio, margen o markup objetivo, unidades.
- **Usuario / Evento de auditoría**: identidad, rol, fecha/hora, entidad, acción y cambio; vínculo con versión.

## 8. Requisitos No Funcionales (RNF-01 a RNF-07)

| ID | Requisito y verificación |
| --- | --- |
| **RNF-01** | Acceso autenticado, mínimo privilegio y permisos de operador/administrador; un usuario sin permiso no puede reabrir operaciones ni modificar accesos. |
| **RNF-02** | Integridad: validación en servidor/capa de aplicación, operaciones atómicas y control de edición concurrente. |
| **RNF-03** | Reproducibilidad: mismas entradas, reglas y versión producen igual resultado; pruebas automáticas de las cuatro bases, errores y redondeos. |
| **RNF-04** | Respaldo: copia diaria automática cuando la app esté abierta y respaldo manual; restauración probada y validada. |
| **RNF-05** | Usabilidad: formularios en español, moneda/unidad visibles, errores accionables y resultados desglosados. |
| **RNF-06** | Rendimiento: cálculo ≤ 3 s para 500 líneas y 30 gastos en entorno documentado. |
| **RNF-07** | Excel seguro: no ejecutar macros ni fórmulas de archivos cargados; aceptar datos tabulares, validar tamaño y neutralizar fórmulas en exportaciones de texto. |

## 9. Caso de prueba de referencia (datos ficticios)

- Producto A: 10 unidades × USD 5; Producto B: 20 unidades × USD 10; `TC = 900 CLP/USD`.
- Flete: `$25.000 CLP` por valor; Transporte: `$9.000 CLP` por cantidad.

| Concepto (CLP) | A | B | Total |
| --- | ---: | ---: | ---: |
| Mercancía | 45.000 | 180.000 | 225.000 |
| Flete (20% / 80%) | 5.000 | 20.000 | 25.000 |
| Transporte (1/3 y 2/3) | 3.000 | 6.000 | 9.000 |
| **Costo total** | **53.000** | **206.000** | **259.000** |
| **Costo por unidad** | **5.300** | **10.300** | — |

## 10. Criterios de salida del MVP

- RF-01 a RF-09 verificados y aprobados.
- Caso de referencia y pruebas de borde pasan.
- Sin defectos críticos de cálculo, pérdida de información o acceso.
- Restauración de respaldo demostrada y validación con operador real.

## 11. Decisiones pendientes de validación empresarial

| Tema | Pregunta para La Matería |
| --- | --- |
| Gastos y tributos | ¿Qué conceptos integran el costo? ¿Cuáles son recuperables? ¿Qué bases se aplican a cada tipo de gasto? |
| Divisas y lotes | ¿Qué fuente/fecha de cambio se usa? ¿Lote interno o del proveedor? ¿Cómo tratar mermas, descuentos y gastos posteriores? |
| Venta y cotización | ¿Precios netos o brutos en la operación habitual? ¿Qué margen objetivo usan? ¿Cómo homologar productos y cantidades? |
| Excel y operación | ¿Qué planillas y columnas existen? ¿Quién puede cerrar/reabrir? ¿Volumen esperado, retención de historial y respaldo? |
