# Revisión local de Gestión de compras

Propietario: Finanzas → Administración → Gestión de compras. Estado: interfaz local con candidatos de backend, SQL y rutas sin desplegar. Las sugerencias locales siguen sin persistencia hasta publicar el backend.

## Entradas Vite DEV

- `/?vista=resumen-compras`: Resumen, primero en el menú. Indicadores sin cifras y tablas vacías; filtros de nodo, fechas y moneda.
 - `/?vista=solicitudes-compra` abre siempre las compras reales. La demo de diseño queda en `/?demo=compras&vista=resumen-compras` (Resumen y Sugerencias).
- `/?vista=ordenes-compra`: Órdenes DEMO con filtros adicionales de estado, origen y entrega prevista.
- `/?vista=sugerencias-compras`: Sugerencias inmediatamente debajo de Compras, sin fixtures; la tabla se muestra vacia hasta conectar la API de Compras. No se ejecuta IA ni se consulta Inventario.

Bolívares (Bs.) por defecto; alternativas USD y EUR. No hay Todas las monedas ni conversiones. Nodos de ejemplo identificados. Rangos de fechas invertidos conservan el contenido y muestran error.

## Fichas y navegación

Clic de fila o enlace accesible en referencia abre `compra_demo`, `orden_demo` o `sugerencia_demo`. Se conservan teclado, nueva pestaña y selección de texto. Historial, enlaces directos y recarga para fixtures estáticas. Volver desde la ficha mantiene los filtros en memoria. Fichas de compras/órdenes con proveedor, destino, líneas, importes, condiciones, documentos y trazabilidad. Sin tasas fiscales, condiciones o conversiones inventadas.

Estados de órdenes ilustrativos: Borrador, Pendiente de aprobación, Aprobada, Enviada al proveedor, En tránsito, Recibida parcialmente, Completado y Cancelada. No implementan transiciones reales.

## Historico: sugerencias con dos revisiones (sustituido)

La ficha muestra stock de ejemplo, producto, proveedor, cantidad e importe estimados y observaciones opcionales del Jefe de nodo. Primero el operador del nodo confirma la revisión; después el Jefe de compras aprueba. No existe selector de rol. Las fases secuenciales son visuales: no representan separación autenticada de personas ni permisos.

Las observaciones se conservan al navegar y quedan de solo lectura tras la primera confirmación. La aprobación final abre un borrador DEMO en Compras con origen, nodo, proveedor, cantidad, precio y observaciones conservados. Solo se crea un borrador por sugerencia durante la sesión. No se generan órdenes, deudas, pagos ni movimientos de inventario.

Se registra fecha y hora de ambas confirmaciones por separado (ISO en memoria, presentación local del navegador con segundos). Antes de confirmar aparece Pendiente. No es auditoría de servidor ni un plazo de aprobación.

Recargar borra notas, revisiones y compras generadas. Una referencia generada que ya no existe muestra documento no disponible. No hay localStorage ni llamadas a servicios.

## Preparación y publicación

Desde la raíz de Finanzas: `npm run dev -- --port 5180 --strictPort`. El guard `import.meta.env.DEV` limita este montaje a Vite local, sin parámetros id/accion. `npm run build` excluye el prototipo y sus fixtures; publicar el commit no habilita esta demo en el hosting. El WorkspaceProvider y los CRUD conectados mantienen sus contratos originales fuera del montaje local.

Resumen reutiliza `../../2.2.1-administration/2.2.1.2-gestion-compras/screens/purchases/PurchasesSummary.jsx`. Los archivos de esta carpeta son soporte técnico de diseño, no nuevas rutas funcionales entre capas.

Pendientes: reglas IA, contrato autorizado de stock/nodos, autorización de ambas revisiones, persistencia, auditoría y transición revisada para publicar interfaces funcionales. Consultar el estándar UX/UI y contratos antes de conectar datos.

## Publicación DEMO DEV autorizada

Excepción explícita del propietario: incluir estas pantallas DEMO en el build DEV, aisladas del producto conectado. Abrir `https://finanzas-dev.uonify.com/?demo=compras&vista=resumen-compras`. El parámetro `demo=compras` se conserva en enlaces, fichas e historial. Sin parámetro, las rutas conectadas mantienen su comportamiento y autorización. No se cambia ninguna API ni se usa la demo como fallback ante errores.

El build con modo `dev` incluye esta demostración, identificada permanentemente como DEMO sin datos reales; otros modos no habilitan su entrada. Los ejemplos son públicos y ficticios; las observaciones no se envían ni persisten. No introducir información sensible. Revisiones y borradores siguen en memoria y desaparecen al recargar. Los apartados anteriores que describen exclusión del build son el estado previo a esta autorización.

Recuperación: revertir este commit mediante un nuevo commit en dev y dejar que el pipeline vuelva a publicar. No se alteran hosting, datos o recursos.

Filtro de aprobación en Sugerencias: todas las etapas, pendiente del nodo, pendiente del Jefe de compras o aprobada/pasada a Compras. Se combina con nodo y deriva de las revisiones en memoria; no inventa aprobaciones. Incluye contador, vacío y restablecer. Disponible en la entrada DEMO tras la publicación por el pipeline de Finanzas.

## Revisión con ajustes y prioridad — DEMO DEV

La recomendación original DEMO es inmutable. Jefe de nodo y Jefe de compras pueden aceptar sin cambios o ajustar cantidad, precio estimado y proveedor de la única línea de ejemplo. Los formularios conservan borradores en memoria al navegar; invalidaciones conservan el contenido. Cambiar valores u observaciones exige confirmar nuevamente.

Primera confirmación: se conserva una instantánea del nodo, observaciones y hora. La segunda revisión parte de esa versión. Una modificación del nodo se señala para revisión del Jefe de compras, quien puede ajustar de nuevo, dejar sus observaciones y marcar prioridad explícita (no se impone automáticamente).

El comparativo IA → nodo → Compras muestra cantidad, precio, proveedor y total, con diferencias resaltadas frente a la etapa anterior. Se mantiene después de aprobar en la sugerencia y el borrador de Compras; este último recibe únicamente valores finales. Ambas instantáneas y notas se conservan; el aprobado ya no es editable desde Sugerencias. La prioridad también aparece en listado y ficha.

Límites técnicos del prototipo: unidades enteras positivas hasta 1.000.000, precio positivo hasta 1.000.000 con dos decimales, proveedor de hasta 160 caracteres. Cálculo monetario por céntimos, sin impuestos ni conversión. Estos límites no definen políticas comerciales del backend. La elección de proveedor es texto DEMO, no un maestro conectado. Agregar/quitar productos, reglas IA, identidades, permisos y persistencia siguen pendientes.

No se crea una orden de compra real ni se ejecutan servicios. Todas las versiones se pierden al recargar. La publicación del candidato se realiza mediante el pipeline de Finanzas; no conecta servicios ni persiste datos.

## Filtros de Compras

La lista demo de Compras utiliza filtros compactos y automaticos: Nodo, fechas, moneda y busqueda se aplican al cambiar, sin boton Aplicar. La busqueda propone referencias, proveedores y conceptos de los ejemplos que respetan el resto de filtros; permite elegir con mouse o flechas/Enter y cerrar con Escape. Un rango de fechas invalido conserva los ultimos resultados validos y lo indica sin borrar lo escrito. Los filtros mantienen el orden Nodo, Desde, Hasta, Estado, Moneda y buscador; Nodo siempre va primero. El titulo accesible de la tabla no se muestra como texto duplicado. No se muestran Aplicar, Restablecer, avisos de actualizacion automatica ni la linea de resumen de filtros. Cada filtro se limpia desde su propio control; la moneda inicial sigue siendo Bs. Ordenes conserva su comportamiento anterior. Solo frontend demo: no hay consultas ni persistencia backend.

Estado filtra automaticamente y ofrece los estados presentes en los documentos demo, sin inventar transiciones ni modificar documentos. Los controles comparten margenes y alturas para mantener el buscador alineado.

Sugerencias: se retiraron las tres filas ficticias por decision del propietario.
La tabla prevista es `administracion.sugerencias_compra`, de Finanzas. La Lambda
a reutilizar es `mastererp-dev-adm-compras`; su existencia no acredita que las
rutas de sugerencias esten implementadas. El SQL candidato queda en Database.

## Sugerencias: estado vigente conectado

Aunque esta carpeta conserva el nombre técnico local, Sugerencias usa la API y
RDS DEV reales. No carga filas ficticias ni respuestas de respaldo. Otros
prototipos de Compras en este directorio mantienen su estado documental propio.

### Creación del jefe de compras desde Finanzas

Entrada: ?vista=sugerencias-compras&accion=crear. Tres pasos: Destino y necesidad,
Proveedor y productos, Revisión. Origen fijo Jefe de compras · Finanzas. Fecha,
nodo y motivo se capturan antes de seleccionar un proveedor y sus productos.

Crear compra aprobada guarda sugerencia, aprobación, responsable y orden en una
transacción. No hay segundo botón de aprobación para este caso. La identidad y
read/write/approve se validan en backend; la etiqueta de origen no autoriza.
La confirmación solo aparece al recibir status=aprobada y orderId reales.
Los errores conservan el formulario y los reintentos mantienen la clave lógica.

### Datos reales y costos

Nodo: GET /v1/companies/{company_id}/nodes?limit=100, JWT y X-Tenant-Id, tras
revalidar tenant/empresa con /v1/uonify/spaces. UUID reales; no hay nodos demo de
respaldo. El directorio limita a 100 y muestra ese límite si corresponde.

Proveedor: /v1/catalog/suppliers. Productos: directorio paginado y detalles para
verificar suppliers[].id, incluyendo asociaciones secundarias. El catálogo no
ofrece aún filtro por proveedor: se leen detalles con concurrencia cuatro y se
rechazan más de 2.000 productos antes de presentar un listado parcial.

Costo base: attributes.cost_price y moneda explícita attributes.pricing_currency;
nunca precio de venta ni costo de la asociación sin contrato de moneda. Totales
con BigInt, sin sumar monedas distintas ni usar cero para datos ausentes. Cuando
se requiere conversión, el backend captura la tasa canónica, fecha y fuente;
no se usan tasas locales ni de ejemplo. Sin tasa, revierte toda la creación.

### Edición

Editar productos permite añadir los asociados al mismo proveedor y cambiar
cantidades. Los productos originales no se retiran; sus propuestas y costos
capturados se conservan. La orden enlazada se sincroniza en la misma transacción
si es borrador, sin documentos posteriores y con versión coincidente. Cambios
externos producen conflicto. La autorización editable del servidor se respeta.

### Caso nodo: segundo paso

Conserva su aprobación posterior existente. No se implementa aquí ingestión
automática de Inventario ni otra etapa de revisión. Cantidades del sistema y
operador permanecen separadas; ausentes significa Sin propuesta, no cero.

### Implementación y validación

API: mastererp-dev-adm-compras; seis rutas nativas JWT ya existentes. Database
120/121 amplía 114/115 sin reejecutarlas. No se crean recursos AWS adicionales.
El marcador approval_mode=on_create hace rechazar al backend antiguo antes de
insertar un pendiente. No se aprueban ni concilian registros antiguos en lote.

Validado en RDS DEV, API concurrente y navegador publicado: creación aprobada,
agregado de producto, cantidades, orden única, conflictos, recarga y móvil.
La fixture QA se suspendió y quedó denegada; no se añadieron datos a Tumandaito.
Ver el contrato y las evidencias del [módulo](../../README.md).
