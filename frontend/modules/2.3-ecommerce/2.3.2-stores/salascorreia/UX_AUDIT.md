# Auditoría UX local de Salas Correia

Fecha: 16 de diciembre de 2026. Navegador Chrome aislado, sesión anónima.
Destino observado: http://127.0.0.1:4173, exportación estática servida localmente.

## Comprobaciones realizadas

- Home, catálogo, carrito, cuenta, compras y Sobre nós a 1440 y 375 px: sin excepciones JavaScript ni desbordamiento horizontal observado.
- Catálogo a 440, 1024 y 1280 px: sin desbordamiento horizontal. A 1024 px la cabecera ocupa dos filas (145 px); a 1280 px mide 120 px.
- Ficha de producto: panel desktop de 920 px, foco dentro al abrir y cierre mediante Escape.
- Añadir un producto disponible: aparece en el carrito al navegar desde la ficha.
- Toast desktop: esquina superior derecha (x=1196, y=140, ancho=220 en viewport 1440).
- Carrito desktop: resumen lateral de 340 px; eliminar y cantidad sin solapamiento en la captura revisada.
- Finalizar compra abre /checkout y solicita autenticación; el contador conserva el producto.
- Sobre nós: imagen cuadrada completa y texto a la izquierda en la captura desktop.

No se enviaron pedidos ni se usaron credenciales personales.

## Ajustes derivados de la auditoría

- Indicadores del banner: área pulsable de 32×32, conservando el indicador visible.
- Enlaces de navegación desktop: mayor área vertical de interacción.
- Lupa de búsqueda: margen adicional de interacción (hitSlop).

Estos ajustes están en fuente. La exportación estática auditada precede a ellos: falta recompilar para verificar su resultado visual.

## Pendiente de validación con sesión real

- Vuelta del login y conservación de entrega/pago previamente elegidos.
- Direcciones y configuración de cuenta.
- Checkout autenticado: entrega, instrucciones y errores de pago, sin crear pedidos accidentales.
- Historial con más de cinco pedidos: paginación, filtros y vuelta desde detalle.
- Comportamiento táctil y teclado en un teléfono físico.

Esta revisión no certifica el lanzamiento ni sustituye las comprobaciones de backend o infraestructura.

## Evidencia temporal local

Informes: /tmp/salas-ux-audit.json, /tmp/salas-ux-interactions.json,
/tmp/salas-ux-breakpoints.json y /tmp/salas-ux-checkout.json.
Capturas iniciales: /tmp/salas-ux-{ancho}-{pantalla}.png.
Estos archivos son temporales y no forman parte del repositorio.

## Registro de referencia (implementado después de la auditoría visual)

Confirmación y ficha del pedido incorporan registro de referencia y banco opcional
para pagos manuales pendientes. Reutilizan el estado de revisión sin confirmar el
pago. Database 196 comprueba identidad, pertenencia, versión, estados, duplicados,
auditoría y reintento. Validación local: 53 tests API, 33 entradas de tests de
storefront, ESLint acotado, TypeScript y build local pasan. PostgreSQL 17.9
desechable aplica el modelo dos veces y pasa los SQL de reporte y métodos manuales.
No se han probado carreras concurrentes ni el recorrido autenticado contra DEV.
El validador general de estructura falla por carpetas heredadas y node_modules.
Pendiente publicar datos, API/ruta y frontend, y comprobar con sesión real.
