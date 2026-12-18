# STANDARD_SERVERLESS storage primitives

Propietario: Platform backend shared. Snapshot e importación: Database,
modules/1.0-platform-base/1.1-tenant-onboarding/standard-serverless. Recursos AWS:
Infrastructure en esa misma ruta. Los servicios canónicos conservan las reglas
compartidas; este paquete no crea reglas de negocio por tienda.

## Contrato

BoundStore recibe tabla y Scope resueltos por servidor. No autentica ni autoriza:
cada servicio debe resolver identidad, tenant, empresa y permisos mediante Uonify.
PK/SK son compatibles con el snapshot importado. Usa Decimal exacto, lecturas
consistentes y condiciones optimistas sobre las filas observadas. Cada escritura
incluye una condición runtime ACTIVE con versión de binding coincidente.
No hace fallback a SQL, no cambia bindings y no activa tráfico por existir.

Una transacción admite hasta 99 registros más la condición de binding y un límite
conservador de 3 MiB. El exceso se rechaza antes de escribir. Este límite todavía
no cubre todos los tamaños de operación válidos en SQL; no dividir comandos en
commits parciales ni reducir silenciosamente el contrato público para activarlo.

ReservationPlanner prepara reserva, liberación, consumo y reposición; el servicio
propietario incorpora esas mutaciones a su transacción completa. AdminContext
exige permisos canónicos y auditoría. Command conserva actor, operación,
idempotencia y fingerprint versionado. La entrega calcula tarifa y cobertura en
servidor y aporta guardas; no admite conversión de moneda pendiente de conformidad.
El encoder HTTP conserva números Decimal exactos. Timestamps normaliza la precisión
fraccionaria de ISO PostgreSQL para Python 3.10; payment_units aplica unidades
mínimas por proveedor sin conversión de moneda.

## Validación

Desde Platform:

```bash
PYTHONPATH=backend/shared/standard-serverless:backend/shared/tenant-security python3 -m unittest discover -s backend/shared/standard-serverless/tests -q
python3 scripts/validate_standard_preparation_local.py
```

Las suites se amplían con cada contrato integrado. El ensayo ejecuta pruebas de
preparación y recorridos sobre DynamoDB Local desechable en loopback; el proveedor
Stripe es simulado. Se prueban pagos manuales y Stripe, confirmación, preparación,
recogida, devoluciones, cierre financiero, precisión, carreras e idempotencia.
No llama a Stripe real ni modifica AWS. La opción --snapshot-staging permite
comprobar una copia local de las 614 filas importadas y los 17 pedidos existentes.

Los candidatos de Ecommerce, Pedidos, Productos, Inventario y Preparación consumen
este contrato. NEXUS empaqueta la biblioteca para su candidato Stripe. Los handlers
operativos desplegados siguen sobre SQL: faltan resolución del binding, integración
de todos los handlers y callbacks, onboarding de proveedores, Rutas/entrega fallida,
restricciones y acciones administrativas restantes, operaciones grandes,
reconciliación final, rollback y aceptación con sesión real. No se certifica el
corte por pasar las pruebas locales ni por estar importado el snapshot.


## Selección operativa

`python3 scripts/inspect_salas_cutover.py --profile andrea_madriz_mastererp
--snapshot-staging /ruta/privada/staging.jsonl` inventaría exclusivamente Salas
en DEV mediante consultas consistentes y la acción de inspección de solo lectura
del migrador. Compara las filas con semántica numérica Decimal y revisa los
destinos de los nueve consumidores iniciales y de la autoridad NEXUS, además de
comparar los modos Stripe de Ecommerce, conector y autoridad. No imprime secretos, cambia configuración, crea
bindings ni activa tráfico. El informe conserva las comprobaciones funcionales
y de recuperación pendientes aunque coincidan todos los valores de configuración.

La aprobación de un plan crea bindings `PLANNED`. El selector operativo rechaza
estos bindings Standard mientras no estén activos y registrados. Por ello,
materializar el binding de una empresa existente requiere coordinar la ventana
de corte, después de preparar el destino y comprobar los recorridos pendientes.

routing.py valida el binding canónico y el registro de destinos suministrado por
el despliegue. Una empresa seleccionada para Standard sin binding activo o con
registry discordante se bloquea, nunca cae a SQL. ControlPlane mantiene identidad,
permisos y suscripción en Uonify. Pedidos, Inventario y Preparación integran esta
selección en sus handlers; los demás todavía requieren integración. El runtime
local incluye resource_set_id, versión y estado; todas las escrituras resueltas
por el selector comprueban esos tres valores atómicamente. AtomicBuffer compone
comandos agrupados antes de un único commit; no aumenta los límites de DynamoDB.
El parser HTTP Standard conserva decimales antes de ejecutar comandos.

### Operaciones grandes: protocolo optativo

`standard-journal-v1` prepara fragmentos inmutables y publica una revisión mediante CAS; lectores de una petición fijan esa revisión. Requiere coincidencia de protocolo, vínculo y versión en runtime y en todos sus consumidores. `direct-v1` sigue siendo el valor predeterminado. No hay compactación de historial: medir coste/latencia antes de activar. Copiar/restaurar la tabla completa, incluidos chunks, commits, recibos y runtime. No volver a binarios antiguos ni a SQL después de nuevas escrituras sin reconciliación.

La sonda `standard.storage.probe` solo admite invocación directa IAM; rechaza eventos HTTP, comprueba conectividad y denegación entre particiones y no escribe datos. No reemplaza aceptación con sesión real.

La consulta de nombres en ControlPlane valida cada UUID y enlaza el array como texto PostgreSQL (`%s::uuid[]`), porque db_connection registra listas Python como JSONB. No sustituir ese parámetro por una lista ni cambiar globalmente los adaptadores JSONB: los demás contratos dependen de ellos.
