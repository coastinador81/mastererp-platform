# Storefront Expo

## Color de TuMandaito

Por indicación del propietario (12-12-2026), `useBrand` aplica `#0064A4`
como color primario de TuMandaito y deriva sus variantes de contraste y fondo.
Las demás tiendas conservan su configuración. El logo original proporcionado
por el propietario se sirve desde `public/tumandaito-logo.png` en StoreWordmark,
con proporciones conservadas y sin modificar el archivo original.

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

El perfil incluye selector de país/indicativo junto al número nacional. La única
referencia activa del frontend está en `frontend/shared/phone/phone-countries.mjs`:
245 regiones, versión explícita y prefijos compartidos sin fusionar países.
Se distribuye con el bundle de todos los storefronts, sin petición a API/DB ni
caché adicional en localStorage. El perfil privado continúa cargándose por API.

La migración Database 190 ya publicada permanece intacta. Su tabla y la opción
legacy `phone_countries=1` quedan por compatibilidad con clientes anteriores;
el nuevo frontend no las consume. No se elimina historia ni información de DEV.

La API usa `phonenumbers==9.0.45` para interpretar prefijos nacionales, comprobar
región y guardar E.164, incluida la distinción de países con +1. No acredita
propiedad del teléfono ni sustituye una verificación por SMS. Fuente y reglas:
https://pypi.org/project/phonenumbers/. Los formatos del pagador bancario no cambian.
Si falla cargar el perfil se ofrece reintento y no se permite sobrescribirlo vacío.
Guardar teléfonos internacionales requiere la migración Database 189 y la API
(incluida su dependencia empaquetada). La lista frontend no requiere la 190. Hasta que la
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
- Fase 4: carrito compartido refinado con tarjetas compactas, cantidades/importes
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
  backend/retornos existentes. Cuenta invitada/autenticada, historial, seguimiento
  vertical y confirmación compartida están preparados; esto no acredita la fase.
  La revisión del adjunto de cuenta/compras detecta los pendientes descritos debajo.
- Fase 5: pendiente. No hay capturas comparativas ni mediciones de LCP/INP/CLS.

#### Contraste del adjunto de cuenta y compras · 11/12/2026

El documento original define cinco fases. El adjunto «Modernización de Mi cuenta,
Mis compras y seguimiento de pedidos» contiene trece apartados de requisitos,
no una sexta fase: amplía principalmente la fase 4.

Preparado en código: cuenta invitada con acciones separadas; perfil con saludo
neutro si falta nombre y correo una vez; accesos completos y cierre con
confirmación; compras invitadas y retorno de autenticación; historial con cuatro
filtros en URL, contadores del conjunto cargado, agrupación cronológica, hasta
tres productos, skeleton, vacíos y reintento; seguimiento vertical por método de
recepción, cancelación sin progreso ficticio; confirmación con copia y distinción
entre pedido recibido y pago confirmado; ayuda mediante WhatsApp configurado.
Todo ello es compartido, respetando marca y configuración de cada tienda.

Diferencias y correcciones tras la revisión de cierre:

- Internacionalización pendiente: sigue el adaptador temporal por dominio y
  quedan textos españoles. No se ha localizado/conectado el módulo canónico.
- Historial: mes y año ya son explícitos. Filtro en URL; retorno al mismo scroll
  pendiente de prueba real, sin restauración explícita propia en Screen.
- Historial y detalle consumen orderPresentation, que comparte etiquetas,
  descripciones, iconos y colores semánticos. PREPARED se normaliza a READY;
  ninguna transición de backend se cambia. Pendiente comprobar visualmente.
- Errores 401/session_expired de pedidos muestran la entrada de autenticación
  existente, conservando el destino mediante startLogin. Errores de conexión y
  403 no se convierten en sesión expirada. Falta prueba real de expiración/retorno.
- Stripe muestra pendiente de confirmación tras ocho consultas sin PAID; no
  vacía el carrito ni afirma que el pago no ocurrió. Consultar pedido evita
  inducir un segundo cobro. Pendiente prueba de retorno en sandbox.
- Confirmación animada reservada a PAID; pedido recibido con pago pendiente
  utiliza recibo estático y explica el estado. No se simula confirmación de pago.
- Typecheck/lint/tests/build de esta revisión y QA móvil siguen sin ejecutar.
  Ninguna de estas correcciones acredita cierre funcional, visual o rendimiento.

Esta auditoría es lectura de código y documentos; `git diff --check` pasó.
No se han ejecutado pruebas, AWS ni despliegues como parte de este contraste.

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
La primera integración de idiomas reutiliza ahora los catálogos de Ecommerce en
`../../src/messages` y `configuration.localization`. El adaptador `storefront-copy.ts`
resuelve el idioma configurado y las personalizaciones; la regla de dominio se conserva
solo para tiendas antiguas sin configuración. Esto todavía NO acredita traducción
completa del Storefront ni de la administración; ver el estado detallado al final.


La búsqueda dentro de Comprar filtra localmente el catálogo en su propia vista,
sin abrir ComposedSearchResults ni añadir una ruta al historial por cada envío.
Los parámetros q/search existentes se admiten como enlaces de entrada y conservan
el catálogo y sus categorías. Limpiar texto restaura los productos de la categoría
seleccionada; cambiar consulta vuelve a la primera página de resultados.
Pendiente validar: consulta red/red b, vacíos, limpieza, categorías y regreso
al mismo catálogo tras abrir una ficha.


### Ayuda de pedido por WhatsApp

El detalle autenticado de pedido usa `configuration.customerSupport.whatsapp`
de la tienda activa para mostrar una única acción de ayuda. Solo acepta un
número internacional, nunca URLs configuradas. El enlace fijo wa.me incluye un
texto localizado y la referencia del pedido; no incluye datos del cliente ni
envía mensajes automáticamente. Sin teléfono válido no aparece el botón.

Ecommerce administra el campo en Configuración de tienda → Atención al cliente.
Backend normaliza el número con phonenumbers y mantiene las autorizaciones de
edición existentes. Se utiliza el JSON de configuración y su proyección pública
actual, sin nueva tabla ni migración. Para verlo operativo hay que publicar API,
configuración de Ecommerce y Storefront y guardar un número público de atención.

Casos preparados en order-support.test.mjs y test_ecommerce_api.py. Pendientes
su ejecución, typecheck/lint/build y apertura en móvil con un pedido real de QA.


### Pantallas secundarias de Mi cuenta

Direcciones, métodos de pago, notificaciones, seguridad y privacidad reutilizan
AccountPage: fondo canvas, retorno accesible a la cuenta, título de marca de
25 px y descripción breve. Tarjetas blancas de 18 px, iconos de línea y texto
auxiliar legible siguen el patrón de /account en todos los storefronts.
Direcciones conserva su editor, mapa y acciones; el listado no duplica cabecera.
El formulario se agrupa en una superficie blanca y las opciones tienen objetivos
táctiles de al menos 44 px. No cambian endpoints ni persistencia de preferencias.
Ayuda recibe la misma base por ser consumidor del componente existente.

Preparado en código, pendiente de typecheck, lint, tests, build y revisión visual.
Los títulos usan el adaptador de traducción existente; la integración canónica
y los textos heredados de direcciones siguen pendientes, como se indica arriba.


El header compacto de Salas reutiliza HeaderMenu, el mismo panel lateral que
TuMandaito, en lugar del desplegable separado. Conserva el icono compacto y
los accesos Inicio/Catálogo/Cuenta y nodos reales. Las categorías de Salas se
muestran según su taxonomía; las agrupaciones de supermercado de TuMandaito
no se trasladan a otras tiendas. Los filtros reutilizan los parámetros que el
catálogo ya admite. El panel se ancla al borde izquierdo del viewport como el menú original de
TuMandaito, con ancho acotado y fondo oscurecido, también en escritorio.
Apertura lateral de 220 ms y cierre de 200 ms; respeta safe areas y reducción
de movimiento. Los filtros están abiertos por defecto y se pueden plegar. Pendiente verificar apertura,
cierre exterior/Atrás, categorías, filtros y cambio de nodo en navegador móvil.


Perfil reutiliza AccountPage y separa datos editables y correo de acceso en
tarjetas. La carga privada muestra skeleton estático conservando cabecera; el
guardado bloquea doble envío con ref síncrona, deshabilita campos y muestra
actividad mientras espera. Éxito solo tras saveProfile; fallo conserva datos y
permite reintentar. Se descartan actualizaciones visuales del guardado al salir.
Ayuda conserva las tres preguntas existentes, con respuestas adaptadas a
entrega/recogida, desplegables de 220 ms y respeto a movimiento reducido.
No se añaden servicios, canales de contacto ni operaciones ficticias.
Transición de ruta existente: 220 ms. Feedback de perfil: fade de 180 ms.
Pendientes typecheck/lint/tests/build, consulta fallida, guardado lento/fallido,
doble pulsación, selector de teléfono y navegación móvil con movimiento reducido.


Los colores de marca proceden exclusivamente de store.branding.primaryColor y
secondaryColor para todas las tiendas. Se retira la excepción que imponía azul/
amarillo por el nombre TuMandaito y el fondo fijo del preset Salas. Los presets
conservan su composición y assets, sin sustituir colores guardados en Ecommerce.
useBrand centraliza contrastes y derivados; valores ausentes o inválidos usan
los tokens de respaldo existentes. El botón IA conserva su amarillo aprobado.
Pruebas de precedencia y contraste preparadas en brand-colors.test.mjs; pendientes
de ejecución junto con typecheck/lint/build y revisión visual en ambas tiendas.


### Smart Product Sheet · solo Salas Correia

La ruta de producto conserva ProductDetail como dueño de variantes, favoritos,
precios y agregado al carrito. Solo el dominio salascorreia.pt renderiza
SalasProductSheet; TuMandaito y las demás tiendas conservan la ficha anterior.
Esta excepción de presentación fue solicitada expresamente por el propietario.
El modal mantiene la cabecera de categoría y acceso al carrito. Una galería de
altura proporcional con selección/swipe de imágenes, favorito, nombre y precio
da paso a información progresiva. La cabecera y el bloque cantidad/total/compra
no están dentro del scroll; hay un único scroll vertical central. La galería es
horizontal y no comparte los gestos de añadir/descartar de la ficha anterior.
No se cambia el contexto de catálogo al cerrar. Escape cierra la ficha web.

ProductInformation lee una lista explícita de campos ya publicados: marca,
categoría, SKU, código de barras, contenido de la presentación, embalaje, factor
y almacenamiento. El código de barras no se presenta como EAN validado. Unidades
por caja requiere venta en unidades, caja y factor entero positivo; no se hereda
a variantes. No hay volcado indiscriminado de attributes ni exposición de costes.
Máximo cuatro atributos rápidos y acordeones solo con filas reales, sin guiones
ni valores ficticios. Nutrición, alérgenos, documentación, ITF y validez por lote
no tienen aquí un contrato público confirmado y no se muestran. No se infiere
caducidad desde una fecha del catálogo ni se añaden datos de ejemplo.

Los acordeones usan 220 ms y respetan movimiento reducido. Variantes/cantidad se
deshabilitan durante el feedback de agregado existente; la ficha no simula
persistencia remota del carrito. En Salas el límite descuenta la cantidad de la
misma presentación ya en el carrito; el backend mantiene la validación final.
Sugeridos conserva la selección por categoría, prioriza stock y limita a seis
resultados. Su presentación específica de Salas es ahora el carrusel descrito abajo. No requiere API, SQL ni dependencias.
Los textos portugueses de esta vista específica siguen pendientes de conexión
al módulo canónico de traducciones, igual que el adaptador actual.

Validación preparada: product-sheet-information.test.mjs prueba campos vacíos,
lista permitida, variantes y factores. Pendientes typecheck/lint/tests/build y
QA en 320/375/390/414 px, Safari iPhone/Chrome Android, galería, expansión,
producto sin foto/datos/stock, variante, precio por cantidad, agregado repetido,
favoritos y retorno al catálogo en su posición. Comparar TuMandaito antes de
publicar para acreditar que conserva su ficha. Solo git diff --check ejecutado.


### Sugeridos de Salas · carrusel y navegación dentro de una ficha

SuggestedProductsRail sustituye el bloque con imagen de categoría y grid solo
en Salas. Su ancho permite ver aproximadamente 2,4 tarjetas, con scroll horizontal
nativo y flechas acotadas. Imagen, nombre y precio abren el producto; el botón
verde de compra es una acción hermana, sin botón anidado ni navegación. Añade
una unidad de la presentación elegida por la selección existente, respeta stock
del catálogo/nodo menos carrito, bloquea doble pulsación y confirma el cambio
local con feedback. No realiza checkout ni afirma persistencia remota.

useProductSheetTrail cambia id/presentación con router.setParams en la misma
ruta modal, sin push/replace de otra ficha. Su historial vive solo mientras esa
ficha está abierta y conserva scroll vertical, imagen, cantidad, descripción,
acordeones y posición horizontal de sugeridos. Volver restaura esos datos; con
el historial agotado, cierra hacia la tienda. usePreventRemove aplica el mismo
regreso a Atrás de navegación. El cambio de contenido tiene fade de 180 ms y
respeta movimiento reducido. TuMandaito mantiene la ficha y grid anteriores.

Pruebas de snapshots preparadas en product-sheet-history.test.mjs. No acreditan
restauración real: validar A→B→C→B→A con cabecera, Atrás del navegador/teléfono,
acordeones abiertos y scroll largo; probar compra rápida sin navegar, sin stock,
doble pulsación y variantes. Ejecutar typecheck/lint/tests/build antes de publicar.
La aplicación de usePreventRemove a historial web requiere prueba de navegador.


### Salas · barra persistente y galería ampliable

La barra continúa fuera del scroll: precio unitario y cantidad arriba, acción
y total calculado dentro del botón. El agregado mantiene la ficha abierta y
confirma temporalmente el cambio local; no acredita una operación de backend.
El carrito del canal es local y precios/stock se validan al confirmar checkout.
No se añade una petición artificial ni una confirmación de pago a este gesto.

Galería con contain para conservar proporción, swipe e indicadores solo cuando
hay varias imágenes. galleryImageWindow monta la foto actual y vecinas inmediatas,
sin descargar todas las imágenes al abrir. La ampliación ocupa una capa dentro
de la ficha, sin otro modal de producto: vista ajustada y zoom web 100–300 % con
desplazamiento de la imagen. Se informa carga/fallo, el fondo queda inerte y
el foco regresa al control al cerrar. Escape, cierre y Atrás resuelven primero
la ampliación; no se pierde la posición de la ficha. Movimiento reducido
conserva controles sin añadir animaciones decorativas.

Pruebas de ventana de carga preparadas en gallery-window.test.mjs. Pendientes
validación real de zoom/pinch, teclado/foco, Atrás en navegador y teléfono,
foto fallida, una/muchas imágenes, cantidad/stock y barra al final del contenido.
Solo git diff --check ejecutado; typecheck/lint/tests/build los ejecuta el dueño.

Ajuste de comportamiento de la ficha Salas: bloqueo del scroll y foco de los contenedores cubiertos en web, con restauración al desmontar; indicador vertical neutro de 3 px; apertura con fade/escala .98→1 de 240 ms que no se repite al explorar sugeridos, y fade del contenido de 220 ms. Respeta movimiento reducido. No se ha validado en navegador ni se han ejecutado typecheck/lint/tests en esta revisión. La salida animada de 200 ms y los tiempos exactos de galería/contador siguen pendientes de integrar con la navegación. No existe una consulta pública de detalle separada identificada: no se simula carga diferida de datos técnicos.

La ficha Salas consume ahora `attributes.product_information`: detalles, logística, ingredientes, alérgenos, nutrición y ficha técnica HTTPS; cada sección vacía se oculta. ITF del producto base no se atribuye a otra variante. La información nutricional conserva las unidades y base indicadas por el editor, sin cálculos ni datos ficticios. No se publica caducidad desde catálogo. El enlace abre la ficha técnica existente; no garantiza descarga forzada en dominios externos. El formulario y validación pertenecen a Catálogo/Productos. No requiere migración nueva porque se usa el JSONB versionado existente. Pendiente ejecutar las pruebas indicadas por el propietario.

Decisión de Andrea (11-12-2026): restaurar exclusivamente en TuMandaito la paleta fija anterior: azul `#003B71`, amarillo `#FFC928` y superficie suave `#F7F8FA`. Salas Correia y las otras tiendas mantienen los colores configurados. Es una excepción de presentación; no modifica branding persistido ni datos de empresa. Prueba de regresión añadida, pendiente de ejecución.

Decisión comercial de Andrea (11-12-2026): Salas Correia no ofrece asistente IA. Su botón central amarillo abre Carrinho, muestra unidades y confirma incrementos con un pulso breve. El host no monta ShoppingAssistant ni acepta aperturas programáticas para ese dominio, y se ocultan accesos por prompts en Home. TuMandaito y otras tiendas conservan IA. Es configuración de presentación, no cambia permisos backend. Validación typecheck/lint/tests pendiente del propietario.


## Pasillos — prototipo corregido, habilitación DEV

La bandera `EXPO_PUBLIC_STOREFRONT_AISLES_PREVIEW=true` activa en web la
navegación Principal → diez pasillos (ver organización acordada al final). Principal monta la
portada existente íntegra, incluidos banners, promociones y accesos actuales.
Cada pasillo agrupa varias categorías: banner principal, destacados y una
secuencia vertical de banner de categoría y sus productos. No hay un pasillo
por categoría. El gesto horizontal nativo, pestañas y flechas cambian de pasillo;
el vertical recorre su contenido. Los paneles no activos quedan inertes.

`src/shopping-aisles.mjs` contiene una agrupación editorial provisional por
nombre de categoría para esta revisión local; no es una configuración persistida
ni una nueva clasificación del catálogo. La asignación definitiva, banners
editoriales propios y el orden comercial quedan por acordar. Se usan imágenes,
productos, carrito y disponibilidad existentes del nodo; no se crean datos.
Sin la bandera se conserva la portada previa. El workflow `publish-storefront-dev.yml`
activa la bandera para revisión en DEV, por autorización del propietario. El código
limita esta vista a `tienda-dev.uonify.com` (también al usar su configuración local);
Salas Correia y los demás dominios conservan su portada. El resultado de despliegue
debe verificarse en GitHub Actions y en el sitio; esta documentación no lo acredita.

Código: `src/components/ShoppingAisles.tsx` y `shopping-aisles.css`.
Pruebas: `node --test src/shopping-aisles.test.mjs`.
Los gestos con el dedo requieren comprobarse en un dispositivo táctil real.

### Comercios de muestra a la izquierda — revisión local

Petición explícita del propietario: añadir dos comercios ficticios al carrusel
web de tienda-dev.uonify.com. Orden: Joyas → Ropa → Principal → pasillos reales.
Principal sigue siendo la entrada predeterminada. Los parámetros `pasillo=ropa`
y `pasillo=joyas` permiten revisar cada muestra. Cada comercio reemplaza la
cabecera; no cambia el catálogo, el tenant, los nodos ni el carrito de Tu Mandaito.
El contenido es editorial ficticio, sin precios, checkout, IA ni acciones de compra.
No es un respaldo de una API ni acredita una integración entre comercios.
Código: `DemoCommerce.tsx`, `demo-commerce.css`, `ShoppingAisles.tsx` y el shell.
Pendiente probar deslizamientos reales en móvil antes de dar el gesto por validado.

### Pisos y sótanos — prototipo local

Principal añade navegación vertical: Piso 1 y Piso 2 pertenecen a Tu Mandaito;
Sótano 1 y Sótano 2 muestran restaurantes ficticios con cabecera propia. No tienen
catálogo real, precios ni pedidos. Se conserva el carrito de la planta principal.
Los parámetros `nivel=piso-1`, `piso-2`, `sotano-1` y `sotano-2` permiten revisar
las reservas. El gesto nace en la cabecera, alrededor del logo: arrastrar hacia abajo sube.
En la parte inferior central, debajo del icono IA, arrastrar hacia arriba baja.
No se usa la franja táctil anterior. El contenido conserva su scroll normal y
los productos su gesto de compra; un arrastre de nivel no activa el botón IA.
Un movimiento corto o sobre tarjetas de producto no cambia el nivel.
Por decisión del propietario, no se muestran botones de subir/bajar; la navegación usa las zonas de arrastre. El scroll
normal sigue recorriendo el contenido. Validación táctil real pendiente.

El cambio de nivel desplaza un carril vertical de 420 ms, mediante las zonas de arrastre. La planta principal se mantiene montada, conservando su estado.
Solo el nivel activo admite interacción; `prefers-reduced-motion` elimina la
transición. Pendiente confirmar el acabado en dispositivo táctil.

Ajuste de comodidad de los niveles: zonas horizontales del 0 % al 100 % del
ancho; cabecera con 96 px adicionales y borde inferior con 96 px sobre la
navegación. El cambio requiere 28 px verticales y predominio vertical de 1,1.
Los gestos horizontales y las rutas ajenas a Principal conservan su manejo.

En la ficha TuMandaito, el gesto a la derecha agrega la cantidad seleccionada;
solo tras completar el agregado local sale la ficha y se abre el siguiente
producto disponible de la misma categoría que no se haya mostrado en el recorrido.
Sin relacionado disponible se cierra. Un error conserva la ficha y sus datos.
El botón Agregar conserva su comportamiento; no genera pedidos ni checkout.

Checkout y login (14-12-2026): antes de abrir Cognito se guardan, en sessionStorage de la pestaña y con caducidad de treinta minutos, solo nodo, identificador del método de entrega y método de pago elegido. El retorno explícito es `/checkout`. El borrador se limita al tenant/dominio/nodo; no guarda dirección, pagador, referencias, precios ni tokens. Al volver, la entrega se resuelve contra los métodos publicados y la cotización se recalcula; el pago debe seguir habilitado antes de enviar. Backend mantiene autoridad de stock, precios y permisos. Se borra al vaciar carrito o completar un pedido sin redirección. Pruebas de persistencia/aislamiento añadidas; pendiente typecheck/lint/tests y prueba interactiva de login por Andrea.

Evidencia facilitada por Andrea: compra Stripe en Salas, pedido ORD-D1C4EBB5B30D por 2,94 EUR, pago confirmado en Storefront y estado Pagado/Confirmado visible en Ecommerce (14-12-2026). Esto acredita esa compra, no PayPal ni el método específico subyacente de Stripe.


## Idiomas y traducciones — primera integración (14-12-2026)

Ecommerce es propietario de `frontend/modules/2.3-ecommerce/src/messages`: 431
textos estáticos existentes de cuenta, carrito, checkout, pedidos y componentes
se han extraído sin cambiar su texto. `es-ES`, `es-VE` y `pt-PT` distinguen idioma
y región; `es-VE` comparte el texto español, no su formato regional.

La configuración versionada de tienda guarda `localization.baseLocale`,
`enabledLocales` y `messages` (solo personalizaciones). El backend valida también
el alta, no solo PATCH. Las traducciones no necesitan tabla, API ni permisos
paralelos: siguen la escritura existente de la tienda y su versión. Los paquetes
compartidos no se copian a cada tienda si no se personalizan.

En Configuración de tienda están los selectores de base/idiomas y el editor de
original/destino, búsqueda, pendientes, paginación e importación/exportación JSON.
Importar conserva las personalizaciones existentes y valida original y variables.
El catálogo personalizado admite hasta 500 textos por idioma, 4000 caracteres por
texto y 256 KiB en total. No admite código ejecutable ni renderiza HTML.

El selector del Storefront aparece al habilitar más de un idioma. Su preferencia
se guarda en este navegador, aislada por tenant/dominio; no cambia idioma base,
moneda, nodo, carrito, sesión ni ruta. El documento web actualiza `lang`. Fechas
de pedidos y formato de importes utilizan el idioma activo. Las tiendas aún no
configuradas conservan el comportamiento anterior (Salas en pt-PT). Una elección
explícita siempre prevalece; no se detecta el idioma desde la moneda o el país.

Lotes locales, desde esta carpeta (no publican datos ni usan servicios externos):

```bash
node scripts/translations.mjs export --source pt-PT --target es-ES --out /tmp/salas-es-lote.json
# Después de traducir/revisar el JSON, importarlo desde el editor de la tienda.
# Opcional: validar y generar solo las personalizaciones localmente:
node scripts/translations.mjs import --source pt-PT --target es-ES --file /tmp/salas-es-lote.json --out /tmp/salas-es-personalizaciones.json
```

Los archivos de salida deben ser nuevos: el script no sobrescribe archivos. El
lote exportado es el que admite la pantalla de importación. El resultado del
comando import es un mapa de personalizaciones para herramientas, no otro lote.
No se ofrece traducción automática ni se llama a proveedores de pago.

Pendiente para cerrar la capacidad completa: migrar los textos aún escritos
directamente (incluidos Home, catálogo, formularios y errores); parametrizar las
frases interpoladas; traducir la administración/Uonify; completar las pantallas administrativas pendientes; añadir traducción
de contenido comercial si se prioriza. El selector de alta de Clientes ya recoge
un locale, pero la integración siguiente conserva ese dato en nuevas altas y lo proyecta
en el contexto ERP, pero aún no acredita traducción completa de las aplicaciones. La preferencia del comprador todavía es local, no de servidor.

Validaciones preparadas, a ejecutar por Andrea desde Platform:

```bash
node --test frontend/shared/i18n/*.test.mjs
PYTHONPATH=backend/shared/tenant-security:backend/modules/2.3-ecommerce/2.3.2-stores python3 -m unittest discover -s backend/modules/2.3-ecommerce/2.3.2-stores/tests -p test_localization.py -v
```

Además: typecheck/lint/tests/build del Storefront y typecheck/lint de Uonify,
porque la administración consume el editor de Ecommerce. Smoke en navegador:
guardar pt-PT, recargar, elegir español sin perder carrito/ruta; editar un texto
solo en Salas y comprobar que TuMandaito no cambia; exportar/importar conservando
una personalización; comprobar permiso de solo lectura y conflicto de versión.
No se ejecutaron suites, despliegues ni SQL para esta entrega.

El gesto de niveles ahora puede empezar en cualquier zona de la pantalla
principal, además de cabecera y pie. Se excluyen tarjetas de producto, campos y
el deslizador para conservar sus interacciones. En contenido desplazable, el
scroll tiene prioridad: bajar el dedo desde el inicio sube de nivel y subirlo
desde el final baja al siguiente. En zonas sin scroll admite ambas direcciones.
No se captura el gesto horizontal ni se habilita en fichas o asistente abiertos.

## Declaraciones de pago manual

`CustomPaymentStep` consume la definición publicada de cada método y valida
referencia y campos requeridos antes de confirmar; el servidor vuelve a validar.
No infiere pago, moneda o integración a partir del nombre comercial. Solo los
proveedores integrados usan su flujo de confirmación. La declaración no se guarda
en el borrador de sesión, y se borra al cambiar de método. Depende de Database 192
y la API Ecommerce actualizada; ejecutar las pruebas SQL en PostgreSQL desechable
antes de publicar. Validar en navegador el alta, envío y revisión de un método.

La transferencia internacional muestra titular, datos bancarios e instrucciones
en el checkout y, si la tienda lo configura, en la confirmación. Esta última usa
el snapshot devuelto por el servidor, no datos del catálogo que puedan quedar
antiguos. No pide declarar un pago ya realizado para crear el pedido. Los estados
de pago visibles al comprador no presuponen que el comercio contrató Finanzas.


## Checkout por pasos

Carrito → acceso (si falta sesión) → Entrega → Pago. Google utiliza Cognito y solicita selección de cuenta. Crear cuenta despliega campos locales de perfil; ese formulario todavía no registra una cuenta. Delivery permite ubicación actual o agregar dirección con mapa y buscador autenticado. Los pagos y la confirmación conservan sus validaciones de servidor y métodos existentes.


## Checkout DEV: dirección y pago por pantallas

Recorrido: acceso → Entrega → dirección guardada → Resumen de tu compra → método de pago → datos para pagar → Ya pagué → referencia. Usar mi ubicación actual abre el mapa y solicita geolocalización. La dirección encontrada se completa, puede corregirse y no sobrescribe lo escrito por el cliente. Los campos se revelan progresivamente, con subrayado azul y validación roja; la ayuda de Dirección más específica abre un popup. No se muestra otro buscador en este recorrido.

El resumen aparece antes del pago. Elegir Pago Móvil o Transferencia abre sus instrucciones, y Ya pagué abre la referencia en otra pantalla. Se ocultan efectivo al recibir y punto de venta en este checkout, sin borrar configuración ni historial. Los métodos personalizados y las transferencias internacionales conservan sus contratos existentes; la referencia internacional sigue siendo opcional y admite texto.

La tarifa procede de la cotización real; no se sustituye por cero mientras está pendiente. La declaración de pago por referencia conserva estado pendiente de revisión: no acredita recepción del dinero. La migración Database 195 habilita pagador desconocido sin datos inventados. En la tienda DEV Tumandaito se retiró por decisión del propietario el máximo de 15 km; el cálculo por distancia sigue activo. Corregir el pin si la ubicación del dispositivo es incorrecta y revisar el importe antes de pagar.

Validar tipos, lint, pruebas y build. Las pruebas de SQL/compilación no acreditan por sí solas un pedido HTTP del usuario. Conservar revisión manual del recorrido y persistencia, sin transacciones bancarias reales para probar la interfaz.

## Pasillos — organización acordada

Principal se conserva separada con su contenido informativo, banners y promociones. A su derecha se presentan diez pasillos, definidos en src/shopping-aisles.mjs, en este orden:

| # | Pasillo | Subcategorías |
|---|---|---|
| 1 | Víveres y Despensa | Arroz y Pastas, Harinas y Granos, Aceites y Salsas, Enlatados y Condimentos |
| 2 | Desayunos y Panadería | Panadería Artesanal, Café y Azúcar, Leche y Cereales, Galletas y Untables |
| 3 | Carnes, Aves y Congelados | Pollo y Aves, Carne de Res, Cerdo y Pescados, Congelados Listos |
| 4 | Charcutería y Lácteos | Quesos, Jamón y Embutidos, Mantequilla y Margarina, Huevos y Yogurt |
| 5 | Frutas y Verduras | Verduras y Aliños, Plátanos y Tubérculos, Frutas Frescas, Hortalizas |
| 6 | Bebidas y Licores | Agua y Hielo, Refrescos y Maltas, Jugos y Energéticas, Cervezas y Licores |
| 7 | Chucherías y Snacks | Papitas y Salados, Chocolates y Dulces, Frutos Secos, Caramelos y Chicles |
| 8 | Limpieza y Mascotas | Detergentes y Suavizantes, Lavaplatos y Cloro, Papel y Bolsas, Mascotas |
| 9 | Cuidado Personal y Bebé | Jabones y Champú, Cuidado Bucal, Desodorantes y Cremas, Pañales y Bebé |
| 10 | Combos y Ofertas | Combos Familiares, Combos Emprendedor, Ofertas del Día, Bultos al Mayor |

Cada pasillo conserva banner, destacados y bloques verticales de banner de subcategoría y productos. Solo se navega entre Principal y los diez pasillos a la derecha, con regreso al anterior; no se activan comercios laterales ni pisos/sótanos. Se conservan los IDs despensa, desayuno y limpieza.

Es una agrupación editorial frontend por nombres de categorías, normalizando tildes; no crea ni modifica datos del catálogo. Los bloques vacíos se muestran sin productos ficticios. Las categorías no clasificadas siguen en la portada/catálogo original. No se repiten productos entre bloques. Una clasificación administrativa explícita queda para otra tarea. El título Ofertas no acredita descuentos reales.


### Acabado visual de los banners de pasillo

Los banners principales usan composición editorial clara, degradado suave derivado de la marca, etiqueta de pasillo, título con peso moderado y producto del catálogo sobre un fondo circular decorativo. Las subcategorías usan una versión compacta del mismo componente. Sin fotografía disponible se muestra un icono decorativo, nunca una imagen de producto inventada. Los ajustes viven en ShoppingAisles.tsx y shopping-aisles.css; incluyen tamaños para pantallas estrechas y no alteran catálogo, precios ni gestos. Este acabado no reemplaza los banners de Principal.


### Banners principales fotográficos

Los diez pasillos ahora usan imágenes editoriales distintas en assets/aisles/*-v1.jpg, vinculadas desde src/aisle-banners.ts. Son escenas generadas sin marcas ni precios, no fotografías de SKU ni evidencia de existencias. El título HTML y el número de pasillo se superponen con fondo suave para legibilidad; las imágenes tienen carga diferida, tamaño reservado y no capturan el arrastre. Principal, subcategorías, carrito y datos de catálogo no cambian. Los banners compactos de subcategoría conservan imágenes del catálogo cuando existen. Ver assets/aisles/README.md para procedencia y límites de uso.


Los banners usan las exportaciones web de Metro (`uri` o cadena) mediante web-image-uri.mjs; no invocar Image.resolveAssetSource, que no existe en React Native Web. La prueba aisle-banners.test.mjs verifica que las diez imágenes se inicializan sin esa API nativa. Es una comprobación local de carga, no una prueba visual en navegador.


### Sub-banners fotográficos

Cada una de las cuarenta subcategorías usa su propia escena editorial en assets/aisles/subcategories/, referenciada por src/subcategory-banners.ts. Versión compacta del banner principal (140 px; 130 px en pantallas estrechas), con título HTML, fondo de contraste y carga diferida. Principal y banners de pasillo no cambian. Son ilustraciones generadas, no fotos de SKU ni evidencia de ofertas o disponibilidad. Las imágenes y el catálogo no se editan mutuamente. Se usa webImageUri, sin Image.resolveAssetSource, y la prueba de arranque comprueba las cuarenta referencias.


### Navegación vigente: Principal y pasillos a la derecha

Por decisión del propietario se retiran de la experiencia los comercios de muestra a la izquierda y los cambios de nivel verticales (pisos/sótanos). ShoppingAisles empieza en Principal y continúa con los diez pasillos. Se conserva el regreso a Principal o al pasillo anterior, teclado, desplazamiento vertical normal de productos, carrito y asistente. StorefrontAppShell ya no registra useFloorEdgeSwipe ni sustituye la cabecera por comercios de muestra. Los parámetros históricos ropa/joyas/nivel no activan esas vistas; una referencia de pasillo desconocida muestra Principal. Los archivos anteriores quedan sin conectar para no borrar trabajo histórico; sus descripciones previas no representan la navegación vigente. El deslizador amarillo solo desplaza el contenido, no cambia de planta.


Los banners principales de los pasillos igualan el primer banner de Principal: 174 px de alto, radio 22 px y ancho disponible con los mismos márgenes. El texto se ajusta a ese tamaño; los sub-banners mantienen 140 px (130 px en pantallas estrechas).


La alineación de los principales comparte también el inicio de Principal: 2 px desde el borde superior del contenido y 16 px de margen lateral, incluso en móvil estrecho. Los paneles ocultan la barra nativa sin desactivar el scroll; así no se resta ancho al banner. Alto fijo de 174 px, ancho completo de la misma zona útil y radio 22 px.


### Accesos y marca vigentes

Cada banner principal tiene cuatro enlaces reales a sus subcategorías: teclado, nueva pestaña y URL recargable `?pasillo=<id>&subcategoria=<slug>`. Al cambiar de pasillo se limpia la subcategoría anterior. Se mantiene el azul actual de Tumandaito (#0064A4), alto de 174 px, radio de 22 px y márgenes de 16 px. Los identificadores se conservan aunque cambien los títulos.

La clasificación prioriza las categorías específicas sobre sus padres y tolera ciclos sin modificar el catálogo. Quedan pendientes las reglas de stock mínimo, promociones reales, medición de clics y renovación de las escenas fotográficas conforme a todos los motivos propuestos. Las imágenes actuales son ilustrativas.


Los banners principales alternan por orden: azul de marca en los pasillos impares y amarillo de marca en los pares. Se usan primary/secondary y sus colores de texto calculados; no se cambia Principal ni el tamaño de los banners.

Las cuatro subcategorías de cada pasillo alternan también azul/amarillo (azul, amarillo, azul, amarillo), conservando imágenes, títulos y altura compacta de 140 px/130 px en móvil estrecho. El catálogo y los productos no se modifican.


### Gestos de cantidad en carrito

En la primera pantalla, arrastrar una fila hacia arriba aumenta una unidad y hacia abajo disminuye una unidad (mínimo uno; para quitar, usar el bote rojo o arrastrar a la izquierda). Se respeta el límite de disponibilidad vigente. Cada gesto cambia una sola unidad al soltar; movimientos menores de 40 px o diagonales ambiguas no cambian cantidades. Los botones conservan su operación y no inician el gesto. Sobre la fila se reserva el movimiento táctil para estas acciones; se puede desplazar la página desde fuera de las filas. No cambia checkout ni persistencia de pedidos.

Al pulsar una subcategoría del banner se desplaza únicamente el panel vertical del pasillo hasta su bloque, incluso al repetir la selección; no desplaza horizontalmente el carrusel ni la página exterior. Se mantiene el enlace y el parámetro para recarga/nueva pestaña.

Al aumentar o disminuir una unidad mediante el gesto vertical, la fila muestra un temblor breve de 225 ms y hasta 2 px. No se reproduce al alcanzar el stock máximo, al intentar bajar del mínimo de una unidad ni con movimiento reducido activado. El efecto no cambia cantidades adicionales ni el gesto para eliminar.


### Pasillo 1: banner móvil y logo principal

El Pasillo 1 de Tu Mandaito usa la composición aportada por el propietario con el fondo ajustado al azul #0064A4. Conserva alto de 174 px, radio de 22 px y márgenes del pasillo. Se recorta el fino marco blanco del arte; no cambia el resto de pasillos. La tarjeta derecha se renderiza por separado y tapa el arroz/precio impresos: muestra datos reales del catálogo del nodo, con imagen ampliada, texto compacto y + amarillo pequeño superpuesto arriba a la derecha. Clic y + abren la ficha existente. Mantener 480 ms y arrastrar muestra el producto flotante; la tarjeta del banner exige soltar sobre el carrito, lo resalta al entrar y respeta presentación, stock y confirmación existentes. El movimiento previo mayor a 8 px cancela el inicio del arrastre para permitir scroll. Conserva accesos reales a los cuatro bloques de categoría.

Sin selección administrativa publicada se usa el primer producto vendible del pasillo, sin precios ni identificadores fijos. Una selección explícita inválida o no disponible no se sustituye por otra. Se admite estado vacío y vigencia; la lectura propuesta es `configuration.aisleHighlights.despensa = {productId, imageUrl?, active, startsAt?, endsAt?}`. Admin no está implementado: acordar endpoint, permisos, versión/idempotencia y publicación/cache en Ecommerce → Tiendas → Configuración de banners, con tienda, pasillo, producto, imagen, inicio/fin y estado. No se simula guardado ni se modifica backend/SQL/AWS. `imageUrl` queda reservado: el arte aprobado es el asset local. Cambiar el producto desde Admin sigue pendiente.

`PantryHero.tsx` y `pantry-hero.css` poseen la composición; `pantry-highlight.mjs` resuelve el producto. La modificación de ProductCard es optativa (`banner`), sin cambiar tarjetas de otros pasillos. El archivo `assets/aisles/despensa-tumandaito-blue-v2.png` es una edición del arte aportado para ajustar el azul; no contiene la ficha comprable. El precio ilustrativo de la imagen queda tapado por la tarjeta real.

El logo principal usa el JPEG aportado en `public/tumandaito-logo-blue-v2.jpeg`, conservando 189 × 63 px y contain. Pie y fallbacks mantienen el recurso anterior.

Validación del candidato integrado con dev: 103 pruebas aprobadas, typecheck correcto y ESLint sin caché sin errores. El build integrado se comprobó reutilizando dependencias existentes con una ruta watchFolders exclusiva de la copia de validación; ese ajuste no se publica. Se revisaron escritorio y móvil emulado durante la implementación y apertura del modal; el arrastre táctil completo y la revisión visual final tras los últimos ajustes siguen pendientes. El validador estructural conserva avisos del checkout (node_modules y divergencias entre capas), sin certificación funcional. Sin recursos AWS ni persistencia Admin nuevos.

Se corrige además un punto y coma JSX inválido previamente presente en `AisleMenuCards.tsx`, sin cambiar su comportamiento.

El + de la tarjeta del Pasillo 1 agrega directamente una unidad de la presentación mostrada mediante el flujo de carrito existente; no abre el modal. Imagen/nombre conservan la apertura de ficha. Se bloquea durante la operación o al alcanzar el stock. Verificado en navegador local: carrito de 0 a 1 y URL del pasillo conservada; no acredita despliegue.

Menú hamburguesa móvil: panel lateral al 75% de ancho (máximo 390 px), dejando parte del home visible. Marca centrada arriba y botón de cierre independiente en la esquina. Se conservan las opciones, filtros, traducciones y accesos de pasillos existentes.

Corrección del menú de pasillos: `aisleDrawer` también queda al 75% (máximo 330 px), alineado al borde izquierdo. El antiguo ancho del 100% anulaba la regla general del panel. Se conservan navegación, traducciones y accesos existentes.

Ajuste posterior del propietario: menú general y menú de pasillos al 90% de ancho, con máximo 396 px para el shell móvil de 440 px. Conserva marca centrada y cierre independiente; sustituye el 75% anterior.
