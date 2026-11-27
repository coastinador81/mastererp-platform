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

La finalización vuelve a la SPA de NEXUS y usa la sesión Uonify para resolver el `state`,
canjear OAuth cuando corresponda y consultar directamente el estado de la cuenta. El
webhook público solo acepta firmas Stripe vigentes, deduplica eventos en PostgreSQL y
no confía en tenant o empresa enviados por el proveedor. Finance y Ecommerce aún no
habilitan cobros hasta completar el smoke Stripe sandbox y su contrato de capacidades.

Capa: backend. Correspondencia: `frontend/modules/0-uonify/0.3-nexus`, `modules/0-uonify/0.3-nexus` (Infrastructure y Database).
