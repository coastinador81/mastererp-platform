# Tenant Onboarding backend

Objetivo específico: Guiar el alta de tenants, conservar su progreso y aprovisionar las capacidades autorizadas.

Responsabilidad: alta de tenant, sesiones, módulos y aprovisionamiento idempotente.

## Estructura

- `tenant_onboarding/services/` — lógica compartida (Uonify reutiliza esta capa).
- `lambdas/*/` — puntos de entrada Lambda (`lambda_handler`).
- `tests/` — unitarias + integración (`MASTERERP_TEST_DATABASE_URL`).

El contrato `mastererp-installation-v1` vincula empresas a resource sets sin
guardar secretos. `installation_manifest.py` valida referencias, perfiles,
aislamiento y entitlements, y produce el SHA-256 canónico que debe ligarse a la
aprobación antes de provisionar. Las fixtures Portugal/TuMandadito son pilotos
de conformidad; no son constantes de runtime ni acreditan despliegue.

La API de control permite crear y consultar instalaciones, registrar/decidir
assessments, generar un plan canónico y aprobar o rechazar su hash exacto. Una
aprobación materializa resource sets y bindings en estado `PLANNED`; nunca
ejecuta CloudFormation ni marca la instalación como activa.
El estado agregado avanza `DRAFT → PLANNING → AWAITING_APPROVAL → PLANNING`;
`PROVISIONING` queda reservado para un deployment run real. Repetir una
aprobación ya aplicada reconcilia el estado sin crear recursos adicionales.

La Lambda interna `onboarding-provisioner` acepta `operation=deployment.prepare`
para crear un `deployment_run` idempotente ligado al hash aprobado. Los modos
son `ADOPT_EXISTING` y `CREATE_NEW`; el target solo conserva cuenta, región,
referencia opaca NEXUS y nombre de stack. Preparar deja el run en `QUEUED`: no
ejecuta CloudFormation, no asume roles y no marca recursos como activos.
El detalle de instalación incluye `plans` y `deployment_runs` para que Uonify
presente el historial real sin inferir estados desde resource sets o bindings.

Cada run conserva además un `deployment-intent-v1` determinista ligado al hash
aprobado. La intención valida que la región coincida con el manifiesto y enumera
foundation, resource sets, entitlements y etapas permitidas. No contiene
credenciales, no resuelve conexiones NEXUS y no ejecuta AWS; Infrastructure la
consume para inventariar y preparar un change set revisable.

`operation=deployment.supersede` reemplaza de forma explícita un plan aprobado
solo cuando sus runs siguen en cola y sus bindings continúan planificados.
Conserva aprobaciones y recibos históricos, marca el plan/run/binding anterior
como supersedido y nunca toca recursos activos ni infraestructura AWS.

`operation=deployment.complete_adoption` cierra exclusivamente runs
`ADOPT_EXISTING` en cola. Exige hashes SHA-256 del inventario y comparación,
el mismo plan/intent aprobado y una decisión sin bloqueos con estrategia
`NO_MUTATION`. En una sola transacción registra el recibo, activa plan, resource
set y binding, y marca el run `SUCCEEDED`; nunca crea ni modifica recursos AWS.
El run se actualiza antes de solicitar `ACTIVE` en la instalación, dentro de la
misma transacción, para que la guarda de activación pueda comprobar ese éxito.
La falta de conexiones o evidencias continúa provocando rollback completo.

Empaquetado SAM: incluir dependencia editable `backend/shared/tenant-security` en el artefacto o capa Lambda.

## Contrato y estado de esta capa

Código: 1.1. Nombre/ruta: `1.1-tenant-onboarding`. Objetivo y alcance: los descritos arriba; esta carpeta no amplía las responsabilidades de su módulo padre. Propietario funcional: dominio Plataforma Base; responsable nominal pendiente de asignación. Propietario de los datos: módulo que define sus entidades; no copiar datos de otros dominios.

Capa: backend. Dependencias: contexto autenticado, tenant y contratos del padre cuando correspondan; contratos adicionales pendientes de definición. Exclusiones: lógica y recursos de otros módulos; conectores técnicos fuera de Digital Sales. APIs/eventos/MCP: no declarar disponibles por existir esta carpeta; revisar implementación y contrato antes de consumir. Propuestas sin contrato confirmado permanecen pendientes.

Estado verificable: parcial: código tenant_onboarding y lambdas existente; validación end-to-end del backend no acreditada.

Validaciones: estructura local mediante scripts/validate_structure.py. Pendientes: contratos específicos, responsable nominal y pruebas funcionales antes de habilitar esta capacidad.


## Idioma elegido durante el alta (14-12-2026)

`customer_creation` conserva el `locale` recibido del alta de Clientes y lo
pasa a `create_tenant` y a la configuración inicial del Storefront. El tenant
usa los campos existentes `default_locale`, `default_country_code` y
`default_timezone`; no se crea otra tabla de preferencias. Solo una fila creada
en la transacción actual y que aún conserve el valor heredado `es` puede
recibir esta inicialización. Reintentar un alta no restablece el idioma de un
tenant existente ni sus personalizaciones de tienda. La tienda nueva recibe
`configuration.localization` sin modificar la moneda declarada.

Validación pendiente por Andrea (sin DB): unittest `test_customer_locale.py`.
La condición SQL de inicialización necesita además la QA de integración con
el rol de aplicación; las pruebas con dobles no certifican RLS ni DEV. No se
ejecutan escrituras ni se reparan registros existentes al modificar el código.
