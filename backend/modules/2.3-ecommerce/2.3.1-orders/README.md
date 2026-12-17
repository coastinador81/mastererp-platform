# Pedidos

Objetivo específico: Gestionar pedidos y sus transiciones autorizadas.

Responsabilidad: Pedidos, dentro de Ecommerce.
Estado: desplegado y validado en DEV. Incluye reglas de dominio,
repositorio sobre funciones PostgreSQL controladas, adapter HTTP para API
Gateway v2 y entrada/paquete reproducible de Lambda.
El comportamiento transversal vigente está descrito en
[`docs/ORDERS_CURRENT_BEHAVIOR.md`](../../../../docs/ORDERS_CURRENT_BEHAVIOR.md).
La primera etapa de devoluciones es administrativa: Pedidos coordina el
expediente, Inventario conserva movimientos y Finanzas los reembolsos y notas
de crédito. El adapter expone lectura, solicitud, decisión, recepción y
liquidación mediante rutas JWT; cada función reautoriza tenant, empresa,
permiso y nodo cuando corresponde. La liquidación no debe exponerse en UI hasta
que Finanzas proporcione referencias verificables de sus documentos reales.


## Contrato y estado de esta capa

Código: 2.3.1. Nombre/ruta: `2.3.1-orders`. Objetivo y alcance: los descritos arriba; esta carpeta no amplía las responsabilidades de su módulo padre. Propietario funcional: dominio Ecommerce; responsable nominal pendiente de asignación. Propietario de los datos: módulo que define sus entidades; no copiar datos de otros dominios.

Capa: backend. Dependencias: contexto autenticado, tenant y contratos del padre cuando correspondan; contratos adicionales pendientes de definición. Exclusiones: lógica y recursos de otros módulos; conectores técnicos fuera de Digital Sales. APIs/eventos/MCP: no declarar disponibles por existir esta carpeta; revisar implementación y contrato antes de consumir. Propuestas sin contrato confirmado permanecen pendientes.

Estado verificable: 18 pruebas en `tests/` cubren dominio y adapter HTTP. La
Lambda exige claims verificados de API Gateway, resuelve `issuer + sub` contra
la identidad interna y delega autorización de tenant/empresa a PostgreSQL.
La creación exige `Idempotency-Key` y una referencia opaca de reserva emitida
por Inventario. El artefacto se genera con
`lambdas/mastererp-dev-orders/package.py`.
El checkout Storefront crea esa reserva y el Pedido atómicamente mediante
`ventas_digitales.checkout_crear`, resolviendo identidad, tienda y precios en el
servidor. El endpoint administrativo de Pedidos conserva su contrato separado.
La lectura de la ficha incluye `history`, proyectado desde los eventos
inmutables del pedido con estado, motivo, detalle, actor y fecha; el Admin no
fabrica historial local.

El comando `operations.orders.address.correct` corrige únicamente la dirección
operativa de un pedido histórico en estado seguro. Exige permiso backend,
versión optimista, coordenadas válidas, motivo, correlación y ausencia de ruta
activa; no modifica la dirección maestra del cliente.
Las notas internas se persisten de forma idempotente mediante
`POST /v1/companies/{company_id}/orders/{order_id}/notes`. La cancelación previa
al despacho coordina pedido, reserva de inventario y venta vinculada en una sola
transacción; si alguna autorización o precondición falla, no deja efectos parciales.

El contrato administrativo de devoluciones está publicado y validado en DEV
hasta `RECEIVED`: lectura, solicitud idempotente, autorización/rechazo y
recepción con reintegro selectivo. El adapter nunca completa el expediente con
referencias libres; `COMPLETED` exige los registros reales que genera Finanzas.
La disponibilidad restante se vuelve a validar en PostgreSQL aunque la UI ya
oculte líneas agotadas.

Para el punto 9, esta capa enruta `CANCELLED` al comando coordinado SQL. El
estado actual comprobado sólo cubre `PENDING` y `CONFIRMED`; no debe anunciar
cancelación desde `PREPARING`, `READY` u `OUT_FOR_DELIVERY` hasta que la matriz
de efectos propietarios exista en datos y tenga pruebas integradas.
La lectura y escritura de notas tipa explícitamente los UUID en el adapter para
resolver las firmas PostgreSQL controladas sin depender de parámetros `unknown`.
El listado expone filtros y paginación keyset mediante `next_cursor`. Las
acciones agrupadas se ejecutan en una sola transacción y cualquier error
revierte el lote completo.

Validaciones: `python -m unittest discover -s backend/modules/2.3-ecommerce/2.3.1-orders/tests -p 'test_*.py'`
y estructura local mediante `scripts/validate_structure.py`. El checkout E2E,
la observación DEV y el retiro reversible de escritores legacy aprobaron.

## Confirmación eCommerce y Ventas — AWS DEV validado

Al confirmar un pedido de eCommerce, el adapter resuelve su origen en PostgreSQL y ejecuta `administracion.venta_desde_pedido` en la misma transacción mastererp_app/SSL. Devuelve el pedido y un bloque `sale`. Otros orígenes/transiciones mantienen su comando previo. Depende de 046 y 047 de Database, aplicadas/reaplicadas en DEV. Ver [contrato oficial de datos](https://github.com/eticayservicios/mastererp-database/blob/dev/docs/SALES_ORDER_COMMAND.md).

Endpoint existente: `POST /v1/companies/{company_id}/orders/{order_id}/transitions`. JWT, `X-Tenant-Id` y cuerpo `{version,status:"CONFIRMED",reason,detail?}`. Idempotency-Key opcional; fallback estable `sv:<pedido_id>:<version>`. Campos opcionales: sale_date, exchange_rate, exchange_date, exchange_source. Fecha omitida: zona horaria de empresa; moneda distinta requiere cambio explícito. Reason/detail se conservan y participan en idempotencia.

Rol aprobado `tenant.finance_admin` (Administradores de Finanzas): administration.sales.write + administration.read + operations.orders.read, sin escritura operativa general. No se modificaron pertenencias de usuarios reales ni se reemplazó su rol de propietario. El helper privado confirma únicamente PENDING→CONFIRMED, con pago efectivo pendiente de cobro o métodos actuales/legacy VALIDATED. No verifica pagos bancarios por sí mismo ni inventa su validación.

Despliegue: source e2013ad, artefacto CI 42318856201, ZIP ARM64 SHA-256 61f69a11947e9fe16f0070f846f366c3d2d17a8801c2aa09d289e68c447aadc8; stack propietario mastererp-dev-operations. Se conservaron IDs, rol de ejecución, entorno, red, rutas, integración, JWT y CORS. El workflow Validate Orders backend candidate prueba y empaqueta en Linux remoto; no despliega automáticamente. Infrastructure usa scripts/deploy_orders_sales.py y change set revisado; no reimporta la API.

Resultados: 18 pruebas unitarias remotas; importación del driver y comprobación de binarios/dependencias; 14 casos HTTP reales, incluidos datos persistidos, replay, contenido distinto, versión, denegaciones y concurrencia con commit. Misma clave: 200/200 con mismo ID; distinta clave para el mismo pedido: 200/409 y una sola venta. Tres pedidos CONFIRMED, tres ventas y auditoría comprobados. Ver [evidencia HTTP](../../../../docs/sales-dev-evidence/sales-http-result-v2.json) y [persistencia](../../../../docs/sales-dev-evidence/sales-final-persisted-evidence.json).

Se conservan ventas selladas de prueba en un tenant DEV suspendido con pertenencia inactiva; no se desactivan triggers para borrarlas. No son un ambiente QA nuevo. Hubo un fallo inicial de empaquetado por typing_extensions.py ausente: se restauró el ZIP previo por CloudFormation, se corrigió el paquete y se repitió la suite con éxito. El artefacto x86 inicial se bloqueó antes de desplegar; el runtime real es Python 3.12 ARM64.

Pendientes: frontend propio de Ventas, otros orígenes, documentos fiscales,
comprobantes de entrega y contrato separado de devoluciones/reembolsos. La
validación del pago pertenece a Finanzas y Pedidos solo consume su estado.

## Comprobación manual sin Finanzas

Con Database 194, el detalle incluye payment_review derivado de permisos y del
contrato real de módulos, no de si el actor ve el menú de Finanzas. Un POST a
transitions con payment_review=true, CONFIRMED, PAYMENT_VALIDATED, evidencia e
Idempotency-Key ejecuta la revisión canónica y confirma en una transacción.
Requiere orders.write y digital_sales.ecommerce.payments.review, con alcance de
empresa/sede. Reutiliza revisiones_pago, auditoría e idempotencia; no emite venta
ni asiento financiero para un tenant sin Finanzas. Rechaza pagos de proveedor,
usuarios sin permiso, versiones antiguas y el uso de este flujo con Finanzas
contratado. Si está contratado, se conserva la revisión de Finanzas existente.

## Confirmación candidata Standard Serverless

`orders_api/dynamo_confirmation.py` implementa el comando de dominio para confirmar
sin Finanzas y revisar pagos manuales. Exige `AdminContext`, permiso de escritura
de Pedidos y, para revisión, lectura de Pedidos más el permiso específico
`digital_sales.ecommerce.payments.review` en la sede. Un resolver obligatorio
consulta la contratación real de Finanzas en el control plane; un resultado no
verificable o Finanzas contratado bloquea este comando.

Pedido, revisión, evento, auditoría e idempotencia se escriben atómicamente.
Transferencia, Pago Móvil y métodos personalizados conservan el contrato de
Database 194. Efectivo sigue pendiente de cobro; Stripe y PayPal requieren el
comando de su proveedor y no pueden validarse manualmente aquí. El servicio
devuelve el registro de dominio: no sustituye la proyección HTTP de Pedidos.

Validación: 52 pruebas de Pedidos, incluida revisión, permisos, idempotencia,
conflictos y contratación de Finanzas. El script
`scripts/validate_standard_preparation_local.py` comprueba en DynamoDB Local el
recorrido revisión → confirmación → preparación → READY y dos revisores
simultáneos; no genera dos revisiones ni confirmaciones para el mismo pedido.
Con `--snapshot-staging <archivo>` comprueba una copia temporal de las claves
importadas y preparaciones del snapshot, sin modificar el archivo ni AWS.

Estado: candidato sin selección en handler, binding o despliegue. Cancelación,
entrega, devoluciones, notas, directorio y proyecciones completas conservan el
backend PostgreSQL hasta su adaptación y aceptación conjunta.

### Cancelación, retiro y devoluciones Standard candidatos

`dynamo_fulfillment.py` incorpora cancelación coordinada sin Finanzas: libera
reservas ACTIVE o repone consumos COMMITTED de un pedido READY, cancela su
preparación y conserva el pago revisado para trazabilidad de reembolso. Una
condición de ausencia impide que un checklist creado concurrentemente escape a
la cancelación. Proveedores, ventas financieras vinculadas y retorno físico de
entrega fallida exigen sus comandos propietarios; no se simulan efectos.

El retiro exige READY, método PICKUP, ausencia de ruta y evidencia de receptor.
Deja DELIVERED sin consumir stock otra vez. `dynamo_returns.py` incorpora lectura
del expediente, solicitud idempotente, autorización/rechazo y recepción. Un
registro interno versionado `runtime.return_books` por pedido serializa las
autorizaciones entre expedientes para impedir devolver más de lo entregado.
Recepción admite cantidades cero, excluye mercancía DAMAGED del stock vendible
y agrega presentaciones del mismo producto antes de restituir inventario.

`dynamo_return_settlement.py` exige permiso de Finanzas y referencias reales a
reembolso, salida de tesorería y nota de crédito sellada de ese expediente y
pedido. Todas las referencias se protegen en la transacción de cierre; no crea
asientos ni acepta texto libre como prueba de reembolso.

Validación local: 70 pruebas de Pedidos y 20 de Preparación/recorridos (12 con
DynamoDB Local), incluyendo devolución completa, carreras, rollback y snapshot.
Shared 21, Productos 19, Inventario 19 y Ecommerce 86 también pasan: 235 en total.
No hay despliegue ni selección de estos servicios desde los handlers actuales.

Bloqueos adicionales: el contrato transaccional del adaptador admite hasta 99
registros más su guarda de binding. Operaciones válidas en SQL con muchas líneas
pueden excederlo; antes del corte se requiere un diseño de agregados que conserve
atomicidad, sin partir el pedido en commits independientes ni reducir a ciegas
los límites públicos existentes. Continúan pendientes rutas/entrega fallida,
proveedores/webhooks, notas y proyecciones completas, y la integración runtime.

### Lectura administrativa y notas candidatas

`dynamo_read.py` implementa ficha con líneas/historial, notas idempotentes y
directorio con filtros de estado, texto, pago, nodo, fechas y cursor. Fechas se
interpretan en la zona horaria de la empresa; el cursor compara instante e ID
en ambos sentidos. Nodos sin permiso quedan fuera antes de paginar. Identidad
visible y contratación de Finanzas requieren resolvers del control plane; no
se guardan copias de usuarios ni se inventa una suscripción desde la interfaz.

El dispatcher HTTP existente `_request` se probó con este repositorio para GET.
`standard_serverless.http.standard_response` mantiene números JSON exactos desde
Decimal, sin float ni conversión a texto. Su renderer de errores conserva
403/409/503 y oculta detalles internos. El handler Lambda continúa PostgreSQL;
estos helpers aún no están seleccionados por el binding de runtime.

La copia local del snapshot verifica todas las fichas y páginas de cinco pedidos.
Se corrigieron microsegundos PostgreSQL de longitud variable para Python 3.10,
sin redondear. Pruebas: Pedidos 82, shared 24, Productos 19, Inventario 19,
Ecommerce 86 y Preparación/recorridos 21 (13 con DynamoDB Local): 251 aprobadas.
Siguen pendientes corrección de dirección y acciones agrupadas de Pedidos,
rutas/entrega fallida, proveedores, modelo de transacciones grandes e integración.


### Selección operativa desde el handler

El handler ahora resuelve el binding canónico después de autenticar al actor.
STANDARD_OPERATIONAL_TARGETS es un registro de despliegue por empresa con
 tenant_id, resource_set_id, resource_ref, binding_version y table_arn; no procede
del navegador. STANDARD_AWS_ACCOUNT_ID, STANDARD_ENVIRONMENT y AWS_REGION fijan
la identidad del despliegue. Un recurso Standard sin configuración coincidente
falla con 503, sin fallback a SQL. Empresas legacy sin binding Standard conservan
el repositorio anterior. Lecturas y escrituras comprueban runtime activo; las
escrituras comprueban también resource_set_id y versión dentro de la transacción.
Identidad, capacidades y suscripción se consultan en el control plane Uonify.

DynamoOrdersRepository conecta ficha, directorio, notas, confirmación/revisión,
cancelación, recogida y devoluciones con el dispatcher existente. Las respuestas
mantienen proyecciones HTTP y decimales exactos. La corrección de dirección añade
permisos, versión, prohibición de rutas asignadas, historial y auditoría atómicos.
Las transiciones agrupadas componen todos los comandos antes de un único commit;
un pedido obsoleto impide cualquier cambio parcial. El límite de transacción
sigue bloqueando grupos grandes: todavía no cubre todo el contrato de 50 pedidos.
Crear pedidos administrativos y retorno de entrega fallida siguen pendientes.

El paquete incluye standard_serverless y CI proporciona el PYTHONPATH. No se ha
activado configuración runtime ni desplegado esta selección. Identidades ocultas
por RLS no muestran un nombre; falta certificar equivalencia con los labels de la
función SQL original antes del corte completo. La existencia del selector no
certifica el conjunto de escritores ni habilita una migración parcial.
