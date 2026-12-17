# Resource set STANDARD_SERVERLESS

Preparación del almacenamiento operativo DynamoDB, reutilizable por empresa.
Primer destino solicitado: Salas Correia, cuenta Eticayservicios 277352717693;
DEV/us-west-1 corresponde a la región actual observada, pendiente de corte.
Uonify conserva identidad y plano de control. No hay frontend nuevo para este
recurso; la separación visual de Salas no duplica reglas de negocio.

Infraestructura propietaria: Infrastructure en esta ruta, resources.yml.
Datos/contrato de snapshot: Database en esta ruta. Backend canónico en Platform;
los adaptadores operativos y la activación de routing siguen pendientes.
La plantilla NO habilita una instalación ni cambia un binding por existir.
No copiar datos reales hasta validar exportación consistente, adaptadores,
reconciliación, backup/restore, autorización e idempotencia de pedidos/pagos.
Conservar el origen; nada en esta preparación lo elimina.

Guías oficiales: docs/FRONTEND_ARCHITECTURE.md, docs/UX_UI_STANDARD.md y
product/SALAS_DYNAMODB_MIGRATION_READINESS_2026-12-16.md (Documentation).
