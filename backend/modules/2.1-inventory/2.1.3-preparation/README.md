# Preparación

Objetivo específico: Organizar preparación operativa de pedidos.

Responsabilidad: Preparación, dentro de Inventario.
Estado: contrato funcional publicado y consumido por Operaciones en DEV.

La API permite listar, iniciar, marcar líneas y completar una preparación. Solo
acepta pedidos `CONFIRMED`; al completar todas las líneas compromete la reserva
de Inventario y deja el pedido `READY`. Implementación en `preparation_api/`,
paquete reproducible en `lambdas/mastererp-dev-preparation/` y pruebas en
`tests/`. Permisos: `operations.preparation.read/write`.


## Contrato y estado de esta capa

Código: 2.1.3. Nombre/ruta: `2.1.3-preparation`. Objetivo y alcance: los descritos arriba; esta carpeta no amplía las responsabilidades de su módulo padre. Propietario funcional: dominio Inventario; responsable nominal pendiente de asignación. Propietario de los datos: módulo que define sus entidades; no copiar datos de otros dominios.

Capa: backend. Dependencias: contexto autenticado, tenant y contratos del padre cuando correspondan; contratos adicionales pendientes de definición. Exclusiones: lógica y recursos de otros módulos; conectores técnicos fuera de Digital Sales. APIs/eventos/MCP: no declarar disponibles por existir esta carpeta; revisar implementación y contrato antes de consumir. Propuestas sin contrato confirmado permanecen pendientes.

Estado verificable: flujo DEV comprobado y pruebas unitarias aprobadas. El
candidato local añade directorio paginado y búsqueda; aún no está publicado.

Validaciones: estructura local mediante scripts/validate_structure.py. Pendientes: contratos específicos, responsable nominal y pruebas funcionales antes de habilitar esta capacidad.

## Candidato de datos Standard Serverless

`preparation_api/dynamo_repository.py` implementa iniciar checklist, marcar líneas
y completar preparación mediante `AdminContext` y `BoundStore`. Completar agrupa
checklist, versión del pedido, reserva, existencias, movimiento, evento y auditoría
en una sola transacción. Comprueba nodo, cantidades reservadas y líneas del pedido;
un conflicto no consume stock ni deja el pedido listo. El control de permisos
debe consultar Uonify mediante el callback canónico de `AdminContext`.

Validación reproducible: `python3 scripts/validate_standard_preparation_local.py`
desde la raíz de Platform. Usa la imagen fijada de DynamoDB Local, un puerto
loopback aleatorio y almacenamiento en memoria; retira su contenedor al salir.
Incluye escrituras simultáneas, conflicto durante el cierre y binding inactivo.
No utiliza AWS ni activa el binding de Salas.

El mismo ensayo incluye revisión manual y confirmación desde el servicio de
Pedidos, antes de iniciar Preparación. La compatibilidad de lectura con un
snapshot importado se comprueba opcionalmente con
`--snapshot-staging /ruta/staging.jsonl`; la copia solo vive en el contenedor.

Estado: candidato local, sin selección desde el handler HTTP ni publicación.
Faltan directorio paginado DynamoDB, integración del control de permisos y binding
operativo conjunto con los demás dominios antes de sustituir PostgreSQL.


### Integración HTTP Standard

El handler selecciona el repositorio mediante el binding autenticado y el registro
de despliegue compartido standard_serverless.routing. El directorio DynamoDB
incluye filtros, paginación estable y permisos por nodo antes de contar/paginar.
Lectura directa también valida el nodo. Se comprueban instalación, recurso,
versión, cuenta/región y runtime; un binding inválido no vuelve al repositorio SQL.
El paquete incluye la biblioteca compartida. Las pruebas HTTP usan el motor real
DynamoDB Local para leer, marcar líneas y rechazar runtime congelado o sustituido.
No hay cambios de IAM, activación ni despliegue por esta integración de código.
