# Rutas

Objetivo específico: Planificar recorridos operativos sin poseer repartidores.

Responsabilidad: Rutas, dentro de Transporte.
Estado: contrato funcional publicado y consumido por Operaciones y Repartidores en DEV.

Rutas planifica pedidos `READY`, enlaza un repartidor disponible del módulo
Transporte y gobierna paradas y entrega. No posee perfiles de repartidor. Incluye
API, repositorio SQL, paquete Lambda reproducible y pruebas unitarias.

El contrato de repartidor resuelve el perfil exclusivamente desde el usuario
autenticado vinculado. Permite consultar su ruta activa y registrar el resultado
de una parada con evidencia. Database valida propiedad y ubicación, actualiza el
pedido, cierra automáticamente la última parada y libera al repartidor dentro de
la misma transacción; el frontend no compone esas transiciones.

El comando administrativo `operations.routes.archive` realiza archivado lógico
auditado. No elimina rutas ni evidencias y repara de forma transaccional la
disponibilidad del repartidor y los pedidos pendientes todavía vinculados.


## Contrato y estado de esta capa

Código: 2.10.5. Nombre/ruta: `2.10.5-routes`. Objetivo y alcance: los descritos arriba; esta carpeta no amplía las responsabilidades de su módulo padre. Propietario funcional: dominio Transporte; responsable nominal pendiente de asignación. Propietario de los datos: módulo que define sus entidades; no copiar datos de otros dominios.

Capa: backend. Dependencias: contexto autenticado, tenant y contratos del padre cuando correspondan; contratos adicionales pendientes de definición. Exclusiones: lógica y recursos de otros módulos; conectores técnicos fuera de Digital Sales. APIs/eventos/MCP: no declarar disponibles por existir esta carpeta; revisar implementación y contrato antes de consumir. Propuestas sin contrato confirmado permanecen pendientes.

Estado verificable: flujo funcional DEV y pruebas unitarias aprobados. El
candidato local añade directorio paginado y búsqueda; aún no está publicado.

Validaciones: estructura local mediante scripts/validate_structure.py. Pendientes: contratos específicos, responsable nominal y pruebas funcionales antes de habilitar esta capacidad.

### Persistencia Standard

El selector canónico usa el repositorio DynamoDB para instalaciones Standard con vínculo operativo válido; Scale mantiene SQL. Rutas, asignación de repartidor y eventos comparten control de versión. Las entregas exigen identidad del repartidor y evidencia geográfica. Un fallo libera el pedido de la ruta pero no repone stock; requiere recepción física en Pedidos. El paquete Lambda incluye `standard_serverless` y `tenant_security`. No se activa almacenamiento por publicar el ZIP.
