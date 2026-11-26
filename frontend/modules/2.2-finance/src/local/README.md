# Revisión local de Gestión de compras

Propietario: Finanzas → Administración → Gestión de compras. Estado: interfaz local con candidatos de backend, SQL y rutas sin desplegar. Las sugerencias locales siguen sin persistencia hasta publicar el backend.

## Entradas Vite DEV

- `/?vista=resumen-compras`: Resumen, primero en el menú. Indicadores sin cifras y tablas vacías; filtros de nodo, fechas y moneda.
- `/?vista=solicitudes-compra`: Compras con doce fixtures DEMO. Búsqueda y filtros de nodo, fechas y moneda.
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

## Creacion manual de sugerencias desde Finanzas

El boton Crear sugerencia abre `?vista=sugerencias-compras&accion=crear`.
Tres pasos: Destino y necesidad, Proveedor y productos, Revision. Reutiliza los
estilos del asistente administrativo. El nodo se selecciona del directorio real de la empresa activa, previa
revalidacion de sesion y contexto por los servicios existentes. Proveedor y productos se seleccionan del maestro autorizado; las cantidades
se capturan por linea y el costo base se lee de la ficha, sin crear maestros. No hay filas iniciales, datos generados ni stock ficticio.
El borrador se identifica como local y vive en memoria del contenedor; permite
volver al listado y a la ficha, pero se pierde al recargar. No realiza escrituras de negocio ni
simula una respuesta de la Lambda. La creacion persistida requerira contexto
autorizado, seleccion de IDs reales e idempotencia mediante adm-compras.

### Selector de nodos real

Crear sugerencia consulta GET `/v1/companies/{company_id}/nodes?limit=100`
mediante el proxy local, JWT y X-Tenant-Id. Reutiliza la sesion Cognito y
revalida tenant/empresa con `/v1/uonify/spaces` antes de leer nodos. El valor
del select es el UUID real, no el nombre ni una referencia local. No se usan
nodos de ejemplo como respaldo. Sin sesion, contexto o permiso, el selector
queda cerrado con mensaje y reintento. Sin filas, informa lista vacia. Al
cambiar contexto se invalida la carga y el nodo previo. El endpoint vigente
no pagina: si devuelve 100 filas se muestra ese limite. No se habilitan
permisos ni se cambia backend. Los borradores de sugerencias siguen locales.

### Proveedor, productos y costo en la sugerencia

El segundo paso selecciona un proveedor activo del maestro canónico de Catálogo
(`/v1/catalog/suppliers`). Consulta los productos activos y sus detalles para
comprobar la asociación real `suppliers[].id`, incluyendo proveedores secundarios.
No filtra únicamente por proveedor preferido. El catálogo actual no ofrece
filtro servidor por proveedor: se pagina el directorio y se leen detalles con
concurrencia de cuatro; se rechaza un directorio mayor de 2.000 sin devolver una
lista parcial. Una API filtrada será necesaria para un catálogo de mayor tamaño.

Permite seleccionar varios productos e introducir una cantidad por línea. Los
UUID, códigos y versiones se conservan en el borrador. El costo usado es el base
de la ficha (`attributes.cost_price`) y la moneda explícita
`attributes.pricing_currency`; nunca `price` (venta), valores demo ni una tasa
inventada. La relación proveedor-producto dispone de `cost` sin moneda propia:
no se asume que ese precio pactado tiene la misma divisa. Usarlo requiere
completar ese contrato; por ahora se identifica el costo como base de Catálogo.

Subtotales y totales usan cálculo decimal con BigInt, sin sumar monedas distintas,
sin impuestos ni conversión. Costo o moneda ausentes quedan pendientes, nunca
se convierten en cero. Cambiar proveedor limpia las líneas; cambiar contexto
invalida proveedores y productos. Fallos de API no usan datos de respaldo.
Las revisiones antiguas de una sola línea no se aplican a estos borradores de
varios productos; la aprobación y persistencia requerirán comandos del backend.
La tabla 113 sigue como candidato sin aplicar: antes de persistir se debe fijar
el contrato de cabecera/líneas o agrupación de recomendaciones por producto.

## Flujo vigente de Sugerencias: fecha, origen y responsable

El listado muestra sugerencia, fecha, nodo, proveedor, productos (sin otra columna
redundante de cantidad de productos), origen, responsable, estimado, estado y
acciones. Se retiran Stock disponible, Revision del nodo y Jefe de compras como
columnas de decision. Jefe de compras sigue siendo una opcion de origen junto a
Operador de nodo; esa etiqueta no concede permisos ni autentica un rol.

La fecha y el origen son obligatorios al crear. La ficha compara cantidad
original del sistema (Inventario), propuesta original del operador y cantidad
final a comprar. Cantidades ausentes se muestran como Sin propuesta, no cero.
Los ajustes finales conservan los originales. El responsable real se obtiene
del actor confirmado por el servidor al aprobar, sin usuarios inventados.

Eliminar solicita confirmacion: borra un borrador local o cancela logicamente
un registro persistido. No elimina ordenes aprobadas. Guardar en base de datos
usa la API candidata y solo sustituye el borrador tras confirmacion del servidor;
un fallo conserva el contenido. Aprobar se bloquea en borradores locales o con
ajustes pendientes. Reintentos usan la misma Idempotency-Key para igual contenido.
El enlace a la orden aparece solo al recibir orderId confirmado. No se simula
el exito ni se inserta una fila ficticia en Ordenes de compra.

Candidatos: 114 cabecera/lineas y 115 comandos en Database; adaptador
purchase_suggestions.py en la Lambda existente mastererp-dev-adm-compras;
seis rutas JWT nativas y permisos en el YAML propietario de Gestion de compras.
Se conservan API Gateway, autorizador, CORS y circuito solicitud interna → orden.
SQL 114/115 validado, aplicado y reaplicado en AWS DEV mediante el migrador oficial.
La evidencia HTTP y la concurrencia se documentan al completar la verificacion del despliegue.

El ingreso automatico de Inventario y su captura confiable de propuestas originales
queda pendiente; el formulario no fabrica recomendaciones del sistema. El caso
de orden con moneda distinta de la base exige tipo, fecha y fuente de cambio
introducidos explicitamente en la decision; el UI bloquea aprobar si faltan. Varias monedas no se suman ni
se convierten automaticamente para una sola orden.
