# Nexus (0.3) — backend

Responsabilidad: APIs y orquestación de conexiones de proveedores por tenant y empresa.

El primer corte implementa el inicio de Stripe mediante el contrato
`payment-provider-onboarding-v1`: cuenta existente por OAuth Standard y cuenta nueva
mediante Accounts v2 + onboarding alojado por Stripe. El backend deriva el `state` con
HMAC, PostgreSQL conserva solo su hash y AWS Secrets Manager custodia la configuración.
No se guardan códigos OAuth, tokens ni claves en el frontend o en tablas funcionales.

Este corte aún no acredita una conexión: el callback, la verificación de la cuenta y la
proyección hacia Finance deben completarse y probarse antes de habilitar cobros.

Capa: backend. Correspondencia: `frontend/modules/0-uonify/0.3-nexus`, `modules/0-uonify/0.3-nexus` (Infrastructure y Database).
