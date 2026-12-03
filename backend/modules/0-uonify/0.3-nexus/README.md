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
propio pedido. El primer corte transaccional está restringido a EUR y al modo de prueba.

`GET /v1/companies/{company_id}/nexus/payment-providers/stripe/connection`
devuelve una proyección sin secretos del último estado persistido. La autoridad
usa `integrations.provider_onboarding.complete` tanto para resolver como para
completar el retorno; `refresh_url` y `return_url` de Stripe permanecen
diferenciadas para regenerar enlaces expirados sin crear otra cuenta.

Capa: backend. Correspondencia: `frontend/modules/0-uonify/0.3-nexus`, `modules/0-uonify/0.3-nexus` (Infrastructure y Database).
