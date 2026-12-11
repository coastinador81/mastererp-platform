# Storefront Expo

## Salas Correia: revisión de experiencia pendiente de validar

Se conserva la identidad azul y la composición del prototipo de Salas. El buscador
permanece en su fila original. El catálogo muestra cuatro filas y permite recorrer
el resto con scroll interno y sus controles. No se limita a ocho productos.
La ficha usa el mismo componente y ancho que TuMandaito en todas las tiendas:
marca, idioma, imágenes, precios y presentaciones proceden de la tienda/catálogo.
La composición compartida sigue la referencia: volver/categoría/carrito, imagen
cuadrada, miniaturas reales seleccionables, nombre y precio en una fila, cantidad,
descripción ampliable y acción de añadir antes de los sugeridos. No se publican
marcas ficticias, texto de relleno ni promesas de envío gratuito de la maqueta.
Se retira el render alternativo específico de Salas. Los sugeridos priorizan
disponibilidad y no apilan fichas modales.
Añadir al carrito conserva la ficha y desbloquea el botón al terminar la
confirmación; no abre otro producto ni cierra el modal. Favoritos comparte un
botón con pulso breve, corazón relleno y confirmación textual, sin movimiento
cuando el dispositivo lo reduce.

Las transiciones de páginas y apertura del producto son breves; web respeta
`prefers-reduced-motion` y la navegación nativa escucha `reduceMotionChanged`.
No se altera la composición para añadir movimiento.

Carrito distingue subtotal y entrega pendiente. Compara las líneas con el catálogo
del nodo activo, señala cambios de disponibilidad y permite corregir cantidades o
eliminar líneas sin perder el carrito. El servidor sigue validando la compra.
Cuenta, perfil, carrito, navegación y confirmaciones de tarjetas usan textos en
portugués para el dominio configurado de Salas; las demás tiendas conservan español.
Esto no acredita todavía la traducción completa de checkout, direcciones y ayuda.

El perfil incluye selector de país/indicativo junto al número nacional. El catálogo
único de 245 países y territorios con numeración geográfica vive en Database
`190_phone_country_reference.sql`; los indicativos compartidos conservan países
separados. La API lo entrega mediante `GET /v1/storefront/me?domain=…&phone_countries=1`
solo cuando el cliente no tiene la referencia en caché. Esta referencia pública
se cachea durante 24 horas en el proceso de API y el navegador; los perfiles no.
Los nombres ES/PT vienen del catálogo, sin un array paralelo de países en la UI.

La API usa `phonenumbers==9.0.45` para interpretar prefijos nacionales, comprobar
región y guardar E.164, incluida la distinción de países con +1. No acredita
propiedad del teléfono ni sustituye una verificación por SMS. Fuente y reglas:
https://pypi.org/project/phonenumbers/. Los formatos del pagador bancario no cambian.
Si falla cargar el perfil se ofrece reintento y no se permite sobrescribirlo vacío.
Publicar requiere primero las migraciones Database 189 y 190, después la API
(incluida su nueva dependencia empaquetada) y después el frontend. Hasta que la
API publique el catálogo, el selector no tendrá datos y el guardado queda bloqueado.

Puntos comunica que el programa aún no está activo: no hay saldo, niveles ni canjes
simulados. Implementar fidelización requiere su contrato y servicio canónicos.

Validación de esta revisión: `git diff --check` realizado. Por instrucción del
propietario, pruebas, compilación, revisión visual y despliegue los ejecuta él;
no se declaran aprobados ni publicados con estos cambios locales.

```bash
npm run typecheck
npm run lint
npm test
EXPO_PUBLIC_STOREFRONT_PREVIEW_LAYOUT=salas-correia npm run build:local
npm run preview:local
```

En la vista local comprobar 320/390/440 px: buscar, abrir una ficha, seleccionar
presentación, abrir sugerido, añadir, editar carrito, cambiar nodo y comprobar
agotados; después carga fallida/reintento y guardado de perfil con teléfono +351.
Comprobar buscador en su posición original, cuatro filas con scroll, selector de
países con búsqueda (+351/PT, +58/VE y +1/US/CA), y que el botón de compra no tapa contenido y que Puntos no muestra datos
inventados. Los assets y productos de muestra existentes no acreditan un catálogo
comercial listo para lanzar.

App universal Expo/React Native Web, pública, multi-tenant y configurable. La
primera recuperación visual conserva la experiencia de TuMandadito para inicio,
catálogo, producto, carrito y checkout, usando la paleta de MasterERP. Consume
las capacidades canónicas por API y no copia Productos ni Inventario.

Los módulos opcionales llegan en `store.modules`; el checkout emite el evento
`mastererp:checkout` y llama al adaptador autenticado `/v1/storefront/checkout`.
El servidor deriva tienda, nodo, cliente y precios canónicos; reserva Inventario
y crea el Pedido en una transacción idempotente, sin confiar en esos valores del
navegador. Esto no acopla la tienda base a Repartidores. Variables:
`EXPO_PUBLIC_STOREFRONT_API_URL`, `EXPO_PUBLIC_TENANT_ID` y
`EXPO_PUBLIC_STOREFRONT_DOMAIN`. La API deriva y valida el contexto efectivo;
estas variables no conceden acceso. El carrito se separa por tenant y dominio.
No usa access tokens públicos ni secretos.

El piloto `salascorreia.pt` resuelve exclusivamente el tenant
`672a0493-5912-4a0d-8059-476f3289d631`. El callback Cognito usa el origen
efectivo únicamente cuando el hostname está incluido en el mapa de tenants del
build; un dominio desconocido continúa fallando cerrado y nunca hereda el
tenant de Tu Mandaito.

Decisión de identidad para el corte: los clientes migran al Cognito de
MasterERP y deben autenticarse nuevamente. Una invitación explícita conserva el
carrito durante PKCE y vincula exclusivamente por `issuer + sub`; nunca por
coincidencia de correo. Los access e ID tokens viven solo en memoria. Estado:
catálogo público validado en DEV; identidad candidata aprobada localmente y
checkout canónico desplegado y probado en DEV. Cognito, invitación de un solo
uso y checkout real aprobaron; MasterERP crea atómicamente reserva y pedido.
Mis compras presenta los estados financieros canónicos como solo lectura:
`PENDING_VERIFICATION`, `VALIDATED`, `REJECTED` y `PENDING_COLLECTION`, dejando
la revisión y modificación exclusivamente en Finanzas.

Si el primer acceso ya creó un cliente provisional `WEB-*`, una invitación
administrativa puede reclamar el cliente histórico solo cuando el provisional
permanece vacío. El backend rechaza cualquier caso que requiera fusionar o
descartar pedidos, perfil, direcciones, pagos u otras referencias.

El checkout separa la selección del medio de pago de los datos bancarios. Pago
móvil y transferencia abren un paso adicional con los datos configurados por la
tienda, copia individual, copia completa en formato bancario, referencia y banco
emisor venezolano. Efectivo al recibir y punto de venta pasan directamente a la
revisión. La copia completa del monto exige una tasa de cambio real publicada en
la configuración; nunca usa una tasa simulada. El backend conserva la validación
de la referencia, del pagador y del estado financiero.

La entrega exige una dirección guardada por el cliente con latitud y longitud
válidas. El checkout no acepta texto libre sin geocodificación; la API y la
función transaccional vuelven a validar este contrato antes de crear el pedido.
El pedido conserva nombre y teléfono operativo en su snapshot de cliente.

Stripe solo aparece cuando Ecommerce publicó el proveedor conectado y cobrable para la
tienda. Al confirmar, el Storefront crea primero el pedido pendiente y solicita a NEXUS
una Checkout Session; no recibe claves ni confía en el regreso del navegador como prueba
de pago. `/payment-result` consulta el estado autorizado mientras el webhook firmado
confirma el cobro de forma idempotente. Cancelar conserva el carrito para reintentar y
solo un estado `PAID` confirmado lo vacía.

La moneda visible se deriva de `store.configuration.currency`: catálogo, ficha,
carrito, filtros y checkout usan el mismo código que la orden y la cotización de
entrega. El navegador no convierte importes ni fija USD; el servidor vuelve a
validar precios, tarifa, total y moneda antes de crear la orden y cobrarla.

Ubicación canónica: `frontend/modules/2.3-ecommerce/2.3.2-stores/storefront/`.
Hosting DEV: https://tienda-dev.uonify.com

Para ejecutar la tienda local con el contexto DEV configurado:

```bash
npm run dev:configured
```

El script exporta Expo Web con `.env.dev`, configura la API como `/dev-api` y
levanta el proxy local existente en `http://127.0.0.1:4173`. Esto evita enviar
peticiones cross-origin desde localhost al API Gateway. Ejecutar `npx expo
start --web` directamente no carga `.env.dev` y, aunque se cargue manualmente,
el navegador rechazará el origen local por CORS.
Si el puerto 4173 ya está ocupado, `preview-local.mjs` acepta
`STOREFRONT_PREVIEW_PORT` para elegir otro puerto local.

La exportación web usa `npm run build` y genera `dist/`. Android/iOS comparten
los componentes React Native; el flujo Cognito universal y su almacenamiento
seguro nativo forman parte de la siguiente entrega antes de distribuir binarios.

## Modernización visual móvil

Home, Header, Cuenta pública y Explorar adoptan progresivamente la composición
documentada en `Mobile actual/Modernizar una aplicación`, manteniendo Expo,
Expo Router, Cognito y los contratos reales del Storefront. El prototipo se usa
solo como referencia visual: no se copian sus fixtures, rutas hash, catálogo,
ubicación, pagos ni comportamiento simulado. La primera etapa conserva el nodo,
la identidad de tienda, las categorías, los productos, el carrito y las acciones
de inicio de sesión y registro provenientes de la implementación canónica.

La portada móvil presenta un carrusel horizontal de banners, búsqueda tradicional
y cuatro accesos circulares a Ofertas, Frescos, Recetas y Categorías. Ofertas y
Frescos abren las vistas/categorías de catálogo existentes; Categorías abre el
catálogo. Recetas abre el asistente con una consulta preparada, sin enviarla hasta
que el cliente lo decida; las respuestas dependen del endpoint conversacional
configurado y no hay una ruta ni catálogo de recetas independiente.

“Destacados para ti” muestra un producto real de oferta si la tienda publica
ofertas, o un producto disponible si no las hay, seguido de hasta tres tarjetas
del catálogo. No existe un motor de recomendaciones de portada. Imágenes, precios,
disponibilidad, ofertas y nodo vienen del catálogo seleccionado; no se agregan
productos ni precios de muestra. El botón IA ocupa el centro de la navegación
inferior, Comprar conserva el catálogo y el perfil abre la ruta existente.
Las tarjetas mantienen la navegación a `/product/[id]` y agregan una unidad con
el estado de carrito existente; la miniatura vuela al carrito y una confirmación
breve informa el resultado. Imágenes ausentes o fallidas muestran la marca y las
categorías reutilizan los recursos locales de frescos, despensa y hogar cuando
no hay una imagen real disponible.

Validación local de esta etapa: viewport web de 440 × 768 px, `typecheck`,
`lint`, pruebas unitarias y exportación web local.

## Contrato pendiente del asistente de compra

El frontend queda preparado para conectar el asistente exclusivamente a través
de la API de MasterERP. La ruta se activa con
`EXPO_PUBLIC_STOREFRONT_ASSISTANT_PATH`; sin esa variable, el compositor conserva
la búsqueda normal del catálogo y no simula respuestas ni consulta proveedores
externos.

La propuesta de integración envía `domain`, `message`, `conversation_id` y
`node_id`, además de `X-Tenant-Id`. Espera una respuesta con
`conversation_id`, `message` y opcionalmente `product_ids`. El backend pendiente
debe resolver y volver a autorizar tenant, empresa, tienda y nodo, consultar las
APIs canónicas de Catálogo e Inventario y limitar cualquier herramienta de
Pedidos al usuario autenticado. Esta preparación frontend no acredita que el
endpoint, el agente ni su infraestructura estén implementados o desplegados.

`Screen` monta el `ShoppingAssistant` como panel conversacional controlado por el
botón IA del centro de la navegación inferior. Puede abrirse o cerrarse desde
cualquier pantalla; al cerrar conserva el historial y el texto pendiente. El
compositor IA queda separado de `SmartSearch`: el campo tradicional sigue
enviando consultas al catálogo, mientras que recetas y soporte dependen del
endpoint configurado. Las respuestas muestran solo IDs de productos devueltos
por el asistente y agregan al carrito canónico. El cierre automático se ajusta
con `ASSISTANT_IDLE_MS` y se suspende si hay texto sin enviar, una respuesta
pendiente o dictado activo. El micrófono usa el reconocimiento de voz del
navegador si está disponible; si no, informa que se escriba la consulta. Sin
`EXPO_PUBLIC_STOREFRONT_ASSISTANT_PATH`, no simula respuestas de IA y la
búsqueda local usa únicamente el catálogo recibido.

Al seleccionar una variante, la ficha, la compra rápida y el carrito muestran
su imagen asociada o el icono neutro. El precio de una variante sigue el precio
base más su ajuste, como en el checkout canónico.

Una ficha con original_presentation ofrece el producto original y sus alternativas.
El original usa el precio base y puede comprarse sin enviar una clave de variante.
Las alternativas conservan su clave y el checkout admite la clave histórica del original.

En la ficha, «Productos sugeridos» reúne la imagen de la categoría exacta
(`category.image_url`) y todas las fichas de esa categoría que devuelve el
catálogo de la tienda. Incluye el producto abierto y los productos agotados.


### Native Motion · referencia y estado de implementación

Referencia aprobada: `Salas_Correia_Native_Motion.md` facilitado por el usuario.
Sus extractos posteriores aclaran los mismos criterios; no representan fases
nuevas ni justifican volver a implementar componentes ya resueltos.

Alcance global: shell móvil persistente, cabecera y navegación fuera del Stack,
carrito/sesión en StoreProvider, IA y feedback en sus proveedores existentes.
Ancho máximo existente: 440 px. Cada tienda conserva identidad y composición.
Solo Salas Correia utiliza la home de dos scrolls y el preset visual aprobado.
Sus tarjetas son blancas, con descripción sobre gris claro; no alternan azul.

Estado por fases (implementación y verificación son estados distintos):

- Fase 1: cambios de shell, safe areas y viewport preparados en código. El scroll
  principal pertenece a la ruta; el listado de cuatro filas de Salas mantiene
  encadenamiento nativo auto. Baseline visual y pruebas de dispositivo pendientes.
- Fase 2: cabecera compacta con iconos finos, banner con swipe/snap e indicadores,
  categorías con flechas acotadas, búsqueda compacta con limpieza, listado y grid
  conservados. La ficha mantiene galería y miniaturas, variantes y agregado sin
  navegación automática. Pendiente validar scroll/filtros al volver, gestos,
  contraste, zonas táctiles y geometría en 320/375/390/414/480 px.
- Fase 3: bienvenida visual compartida con nombre de tienda y estado real del
  servicio, chips existentes, mensajes de usuario con contraste de marca y envío
  amarillo habilitado por texto. Indicador de proceso ligado a petición real.
  Navegación persistente, indicador activo y pulsación breve de IA;
  panel con apertura 300 ms/cierre 220 ms, movimiento reducido, foco/Escape,
  Atrás nativo, conservación de borrador/conversación y bloqueo de doble envío.
  Error de red recupera el texto para reintento explícito. Voz se marca activa
  tras onstart real y evita arrancar otra captura mientras exista una.
  El panel es no modal y no modifica el historial web.
  Contraste de estados del apartado 6: disponible sin bucles; abierto con acción
  de minimizar; procesando solo durante petición real; escuchando tras onstart
  con micrófono resaltado. Minimizar no desmonta el asistente ni cancela la
  petición, por lo que conserva la respuesta al reabrir durante esta sesión.
  No hay estado genérico de operación completada: AssistantReply no proporciona
  un recibo de ejecución. El carrito actual es local en StoreProvider: su toast
  no confirma una operación de backend, un pedido o un pago. No se añade un
  check de éxito al recibir cualquier respuesta. Persistencia tras recargar,
  cerrar pestaña o cambiar sesión no queda acreditada por este mecanismo. Pendientes teclado real,
  foco, errores, micrófono, historial web y notificaciones sobre el panel.
- Fase 4: carrito de Salas refinado con tarjetas compactas, cantidades/importes
  inmediatos, resumen y retorno al catálogo. Por indicación posterior del usuario,
  las tarjetas horizontales permiten ajustar cantidad tras añadir;
  esta instrucción sustituye la restricción inicial de no incorporar steppers.
  Reserva espacio para el selector y limita incrementos al stock del catálogo.
  El acceso al carrito aparece debajo de la última tarjeta modificada, dentro
  del listado; no al final del bloque ni superpuesto a IA/nav. No se añade
  undo ni CTA flotante; no hay carrito remoto que permita acreditar rollback de
  servidor. Checkout conserva validación final de precios/stock existente.
  Fast Checkout compartido por todos los storefronts: una pantalla con secciones expandibles
  de entrega/pago y resumen; reutiliza DeliveryStep, PaymentMethods y campos
  condicionales existentes. No hay bifurcación de checkout por dominio.
  Cotización asociada a selección/carrito, validación previa, bloqueo síncrono
  de doble envío y protección de navegación/IA durante creación del pedido.
  Idempotencia se conserva durante el salto al proveedor; bfcache desbloquea
  al volver. Total previo se etiqueta estimado; pago confirmado depende del
  backend/retornos existentes. Aún no revisada íntegramente contra el documento. Hay cambios previos
  en carrito/cuenta/puntos, pero no acreditan la fase. Faltan contraste completo
  de checkout, compras, idiomas y protección de transacción activa.
- Fase 5: pendiente. No hay capturas comparativas ni mediciones de LCP/INP/CLS.

`src/theme.ts` reutiliza tokens de marca y centraliza duraciones compartidas.
No se han cambiado APIs, autenticación ni reglas de pago por Native Motion.
Los cambios de teléfonos son trabajo previo separado, con dependencias,
migraciones y validación independientes.

Comprobación ejecutada sobre estas ediciones: `git diff --check`.
No se han ejecutado typecheck, lint, tests ni build de esta revisión: el usuario
mantiene su ejecución, así como AWS y despliegues. Ninguna fase está cerrada
hasta acreditar sus criterios; revisar código no equivale a probar el navegador.

Desde Storefront: `npm run typecheck && npm run lint && npm test && npm run build`.
Preview Salas:
`EXPO_PUBLIC_STOREFRONT_PREVIEW_LAYOUT=salas-correia npm run dev:configured`.
Validar Safari iPhone y Chrome Android, teclado, ambos extremos de scroll,
pulsación larga/arrastre sin acciones accidentales, rutas/modales y estados de
carrito/IA. No usar compras reales para estas comprobaciones.


Validación específica pendiente de Fast Checkout: ejecutar
`node --test src/checkout-confirmation.test.mjs`, typecheck, lint y suite existente.
Los casos nuevos cubren cotización obsoleta al cambiar dirección/entrega/local/
carrito y tarifa nula, inválida o pendiente, sin confundirla con retiro gratuito.
En DEV autorizado probar pickup/delivery, métodos realmente publicados,
referencias, fallo/reintento, doble clic, regreso desde direcciones y cancelación/
retorno de Stripe/PayPal. No se han ejecutado estas pruebas ni cobros.


Corrección de alcance: carrito compacto, selector de cantidad en tarjetas
horizontales y Fast Checkout son compartidos por todos los storefronts.
Traducciones pendientes de conexión al módulo canónico de Ecommerce: la búsqueda
local no lo ha localizado. `storefront-copy.ts` sigue siendo un adaptador temporal
por dominio y NO acredita la integración de idiomas. No publicar esta dependencia
como resuelta ni crear un diccionario alternativo al módulo solicitado.
