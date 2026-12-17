# Nexus (0.3) — backend

Responsabilidad: APIs y orquestación de conexiones de proveedores por tenant y empresa.

El primer corte implementa el inicio de Stripe mediante el contrato
`payment-provider-onboarding-v1`: cuenta existente por OAuth Standard y cuenta nueva
mediante Accounts v2 + onboarding alojado por Stripe. El backend deriva el `state` con
HMAC, PostgreSQL conserva solo su hash y AWS Secrets Manager custodia la configuración.
No se guardan códigos OAuth, tokens ni claves en el frontend o en tablas funcionales.
Los rechazos de validación de Stripe se traducen a errores funcionales saneados: por
ejemplo, una empresa cuyo país legal no admita cuentas conectadas recibe
`provider_country_unsupported` y no un falso error de disponibilidad ni el detalle
interno devuelto por el proveedor.

`GET /v1/companies/{company_id}/nexus/payment-providers` expone la política
`payment-provider-eligibility-v1`, derivada siempre del país legal que devuelve la
autoridad de empresa. La revisión `2026-11-27` habilita Stripe y PayPal para Portugal;
para Venezuela ofrece PayPal y bloquea Stripe antes de crear intentos o llamar al
proveedor. Mercantil Banco, Banesco e InstaPago quedan documentados como alternativas
futuras, pero no se publican en la elegibilidad operativa hasta implementar y certificar
sus adaptadores. Klarna no se ofrece en Venezuela; MB WAY y Payshop son métodos portugueses
que se descubren tras conectar un proveedor compatible, no proveedores independientes.
Fuentes de esta revisión: listas oficiales de Stripe y PayPal, Portal API de Mercantil,
Comercio Electrónico de Banesco y guía API de InstaPago. La disponibilidad se vuelve a
revisar antes de implementar cada adaptador y no se deriva únicamente del catálogo.

La finalización vuelve a la SPA de NEXUS y usa la sesión Uonify para resolver el `state`,
canjear OAuth cuando corresponda y consultar directamente el estado de la cuenta. El
webhook público solo acepta firmas Stripe vigentes, deduplica eventos en PostgreSQL y
no confía en tenant o empresa enviados por el proveedor. El secreto administrado
conserva `webhook_secret` para el destino de cuentas v2 y admite
`checkout_webhook_secret` para un destino independiente de Checkout. Este segundo
destino debe recibir eventos de **cuentas conectadas** e incluir
`checkout.session.completed`; una respuesta del navegador nunca confirma el pago.

El contrato `stripe-checkout-session-v1` crea una Checkout Session como cargo directo en
la cuenta conectada. La autoridad verifica identidad, tenant, tienda, pedido pendiente,
importe, moneda y publicación de Stripe antes de devolver al conector una referencia
opaca. El webhook firmado cambia el intento a `PAID` y el pedido a `CONFIRMED` dentro de
la misma transacción idempotente. El Storefront consulta únicamente la proyección de su
propio pedido. El conector valida el país legal de la cuenta y consulta Country Specs para la moneda del pedido.
Los webhooks aceptan la moneda firmada y SQL exige coincidencia exacta con el intento persistido; no se convierten importes.

## Entornos Stripe y claves restringidas

El conector valida el entorno antes de iniciar onboarding, completar conexión,
crear Checkout o procesar webhooks. `NEXUS_STRIPE_MODE` admite `test` o `live`;
si falta, conserva `test` por compatibilidad con DEV. Reconoce claves servidor
`sk_test_`, `rk_test_`, `sk_live_` y `rk_live_`; no admite claves publicables ni
claves de organización en este contrato de cuenta individual.

Live requiere las tres condiciones simultáneas: despliegue configurado con
`NEXUS_STRIPE_MODE=live`, clave servidor live y campo `environment: "live"` en
el secreto referenciado por `NEXUS_STRIPE_SECRET_ARN`. Un secreto test puede
omitir `environment` por compatibilidad, o declarar `"test"`. Si se declara,
debe coincidir con el despliegue y la clave. Cambiar solo la clave de DEV por
una live produce `503 provider_configuration_required` antes de invocar a
Stripe o escribir un intento mediante la autoridad.

Cada webhook conserva la verificación HMAC y caducidad de firma, exige un
`livemode` booleano explícito y lo compara con el entorno autorizado. La
discordancia produce `400` sin llamar a la autoridad. Las claves restringidas
necesitan los permisos efectivos correspondientes a las APIs utilizadas;
reconocer el prefijo no certifica permisos ni comprueba una clave contra Stripe.

Operación: mantener secretos, firma de destinos, HMAC de onboarding y autoridad
de pagos separados por entorno. No sustituir el secreto compartido de DEV para
habilitar live. Esta corrección no crea recursos, destinos de eventos, claves ni
conexiones reales. La clave publicable no se utiliza como credencial de backend.

`authority_handler.py` selecciona los adaptadores Standard mediante bindings
canónicos. Las empresas relacionales conservan `NexusRepository`. La selección
Standard incompleta se rechaza. Cambiar el modo del conector no activa un binding
ni mueve datos. La implementación local requiere publicación y aceptación antes
de habilitar cobros reales de Salas.

Validación local inicial: 110 pruebas de NEXUS, incluyendo aislamiento de modos,
ambos tipos de clave, firmas, validación HTTP y ausencia de escrituras ante
configuración incompatible. Ejecutar desde Platform:
`PYTHONPATH=backend/shared/standard-serverless:backend/shared/tenant-security:backend/modules/0-uonify/0.3-nexus python3 -m unittest discover -s backend/modules/0-uonify/0.3-nexus/tests -q`.
No acredita llamadas reales a Stripe ni despliegue AWS.

El candidato `dynamo_stripe_checkout.py` conserva intentos, sesiones y eventos en
el almacenamiento operativo de la empresa; exige identidad canónica, vinculación
del comprador, entorno explícito y runtime activo. Importe y métodos proceden del
servidor. Solo el webhook verificado confirma el pedido; eventos duplicados,
concurrentes o tardíos no duplican la confirmación ni revierten un pago recibido.
Los registros importados sin entorno se interpretan exclusivamente como test.

El paquete Lambda incluye `standard_serverless` y su dependencia boto3.
`standard_authority.py` conecta onboarding, reanudación, desconexión, Checkout y
callbacks Stripe a DynamoDB. `dynamo_stripe_connections.py` exige permisos
canónicos, recibos idempotentes, versiones y runtime activo. Las conexiones y
sus eventos conservan su entorno; los registros importados sin entorno solo
pertenecen a test. Un webhook no reactiva una conexión desconectada.

La migración Database 199 conserva en Uonify únicamente propiedad opaca de cuenta,
entorno y destino operativo. Su reserva, confirmada antes de publicar la cuenta
en DynamoDB, impide reutilizarla por otra empresa y se conserva si falla la
transacción operativa. Los webhooks resuelven esa propiedad en el servidor y
comprueban el binding y runtime, sin tomar tenant/empresa del evento del proveedor.
La lectura de propiedad heredada protege las cuentas importadas durante la
adopción del registro. No conserva pedidos, importes, secretos ni eventos de pago.
La autoridad debe recibir `STANDARD_OPERATIONAL_TARGETS`, identidad de AWS y el
mismo `NEXUS_STRIPE_MODE` que el conector, junto con permisos DynamoDB para la
partición correspondiente. La migración 199 debe aplicarse antes de publicar
esta versión de NEXUS, incluso si el registro de destinos está vacío: los webhooks
siempre consultan la propiedad canónica antes de autorizar la ruta relacional.
Así, retirar accidentalmente el registro no reabre escrituras SQL para una cuenta
Standard. Los callbacks de cuentas importadas live requieren reconexión
explícita; nunca se reinterpreta una conexión test como live.

El estado Checkout acepta `domain` para resolver la tienda con identidad
canónica, incluido el caso de un comprador sin membresía administrativa. Salas
envía ese dominio. La compatibilidad sin dominio solo cubre tenants de una
empresa; un tenant mixto/multiempresa requiere el dominio explícito. PayPal
Standard sigue pendiente. Ecommerce valida la publicación Stripe contra la
conexión de su mismo entorno y guarda condiciones sobre la conexión y su índice
en la transacción de tienda. Esa activación requiere publicar también Ecommerce
y mantener sus modos coincidentes; las pruebas locales no certifican cobros reales.
El recorrido checkout → sesión simulada → evento firmado → preparación → recogida
se verifica en DynamoDB Local con `scripts/validate_standard_preparation_local.py`;
la variante de evento firmado live también es enteramente local, sin cobros reales.

`GET /v1/companies/{company_id}/nexus/payment-providers/stripe/connection`
devuelve una proyección sin secretos del último estado persistido. La autoridad
usa `integrations.provider_onboarding.complete` tanto para resolver como para
completar el retorno; `refresh_url` y `return_url` de Stripe permanecen
diferenciadas para regenerar enlaces expirados sin crear otra cuenta.

Capa: backend. Correspondencia: `frontend/modules/0-uonify/0.3-nexus`, `modules/0-uonify/0.3-nexus` (Infrastructure y Database).

## Preparación PayPal (2026-12-04, solo local)

`payment_provider.py` define la frontera interna de inicio de checkout y un puente
Stripe que conserva el contrato HTTP y la idempotencia existentes. `checkout.py`
lo utiliza; la autoridad/SQL Stripe no cambian.

`paypal_client.py`, `paypal_adapter.py` y `paypal_webhook.py` preparan OAuth de
plataforma, Orders v2 CAPTURE, consulta/captura y verificación postback oficial en
sandbox. El transporte rechaza live. El handler público no los invoca todavía;
no existe ruta PayPal ni conexión publicable por este incremento.

La entrada del adaptador debe provenir de un intento autorizado/persistido, nunca
del body del navegador: tenant_id, company_id, store_id, order_id, attempt_id,
provider_account_ref (merchant), amount_minor, currency (moneda REST admitida para el país legal)
y domain canónico. La autoridad futura debe comprobar permisos, proveedor habilitado,
conexión/capacidades y estado pagable. El adaptador coteja evidencia PayPal y devuelve
solo datos de pago sanitizados; no escribe ni confirma pedidos. La dirección de
entrega canónica aún no está proyectada al proveedor.

Las claves de creación/captura son distintas y estables por intento y contexto.
No sustituyen locks, recibos deduplicados ni reconciliación tras expirar la retención
PayPal. El webhook verifica y entrega un evento interno; no debe registrarse su
cuerpo, devolverse a clientes ni tratarlo como transición canónica automática.

Faltan onboarding multiparty, SQL y persistencia PayPal, estados de reembolso/disputa,
configuración por tienda, rutas/IAM y UI. Sandbox no está configurado (confirmado por
el propietario). No usar credenciales REST de vendedores como sustituto de partner.
Plan, fuentes, requisitos y límites en Documentation:
`product/HANDOFF_STOREFRONT_PAYPAL_2026-12-04.md`, sección 7.

Pruebas locales del módulo (sin AWS ni SQL):

```bash
PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=backend/modules/0-uonify/0.3-nexus:backend/shared/tenant-security:backend/shared/standard-serverless python3 -m unittest discover -s backend/modules/0-uonify/0.3-nexus/tests -p 'test_*.py'
```

El workflow vigente `deploy-nexus-backend-dev.yml` observa esta carpeta y puede
publicar al hacer push a dev; no usar la descripción histórica del README padre
como autorización. No hubo commit, push ni despliegue en este corte.

Evidencia local de este corte: 68 pruebas NEXUS aprobadas (19 nuevas PayPal),
sintaxis, límite de 500 líneas, ZIP fuente y diff-check comprobados. El validador
de estructura conserva advertencias ajenas al cambio. No se probaron SQL, firma
real ni cobros sandbox; no se acredita integración end-to-end.


## PayPal sandbox: onboarding y cobro por tienda (2026-12-04)

El conector es compartido: autorización por tenant/empresa, publicación explícita por tienda y
un intento canónico por pedido. Ninguna cuenta está ligada por código a un cliente concreto.
`provider_eligibility.py` publica la política Business/before/PayPal Checkout y la migración 167
aplica la misma lista en SQL. Se excluyen países send-only. La moneda base de la empresa no
impide vincular la cuenta; el adaptador sandbox procesa las monedas REST admitidas para el país legal, sin convertir
importes. La migración 170 elimina los límites iniciales EUR/USD y aplica unidades por proveedor
(JPY, HUF y TWD sin decimales en PayPal; Stripe tiene sus propias reglas).

Rutas admin: `GET/DELETE .../payment-providers/paypal/connection`,
`POST .../payment-providers/paypal/onboarding` (consentimiento explícito),
`POST .../payment-providers/paypal/connection/verify` (state opcional para revisión manual autorizada).
Rutas comprador: `POST /v1/storefront/payments/paypal/orders`,
`POST /v1/storefront/payments/paypal/orders/{order_id}/capture`,
`GET /v1/storefront/payments/paypal/orders/{order_id}`.
Webhook: `POST /v1/nexus/webhooks/paypal`, validación postback oficial y consulta servidor a servidor.

El retorno del navegador nunca confirma el pago ni selecciona el merchant. El backend consulta
tracking, cuenta, país real, permisos del client_id de la plataforma y capacidad de cobro.
Desconectar retira PayPal de las tiendas; reconectar requiere volver a habilitar cada tienda.
La desconexión es local: el vendedor puede revocar también el consentimiento en PayPal.
Se permite reconciliar una captura ya completada después de desconectar, sin iniciar una nueva.
Los reintentos usan el intento SQL persistido y un PayPal-Request-Id estable. Si una creación
sigue sin referencia después de cinco horas, se bloquea para revisión, evitando recreaciones
fuera de la ventana de idempotencia. No se admiten cambios silenciosos de merchant.

Infraestructura: `PayPalEnabled=false` por defecto; secreto separado con `client_id`,
`client_secret`, `partner_merchant_id`, `attribution_id`, `webhook_id`, `environment=sandbox`
y `state_hmac_secret` generado. Credenciales únicamente en Secrets Manager.
Migraciones 167–169 y prueba SQL `paypal_provider_connection_test.sql` preparadas, no ejecutadas.

Límites: todavía no certificado con una transacción real de sandbox. Reembolsos, disputas,
reversos, conciliación programada y la correspondencia de dirección para Seller Protection
no forman parte de este corte. El webhook de onboarding no activa automáticamente cuentas:
el administrador usa Verificar cuenta. No habilitar producción a partir de pruebas simuladas.

Los pedidos Standard fijan el entorno Stripe (`test` o `live`) al crearse, desde configuración del servidor. NEXUS rechaza iniciar o confirmar un cobro en otro entorno; los pedidos importados sin entorno se consideran de prueba. Cambiar a producción requiere un pedido nuevo de producción.
