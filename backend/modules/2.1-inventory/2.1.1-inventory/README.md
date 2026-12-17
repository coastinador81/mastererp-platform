# Inventario

Objetivo específico: Consultar y controlar existencias; reglas de movimientos pendientes de contrato.

Responsabilidad: Inventario, dentro de Inventario.
Estado: desplegado y validado en DEV. Incluye lectura, ajuste versionado,
reservas/finalización y paquete Lambda sobre funciones SQL controladas.
El checkout Storefront usa la misma propiedad de Inventario mediante la función
transaccional `ventas_digitales.checkout_crear`; no replica stock ni acepta nodo
o disponibilidad enviados por el navegador.


## Contrato y estado de esta capa

Código: 2.1.1. Nombre/ruta: `2.1.1-inventory`. Objetivo y alcance: los descritos arriba; esta carpeta no amplía las responsabilidades de su módulo padre. Propietario funcional: dominio Inventario; responsable nominal pendiente de asignación. Propietario de los datos: módulo que define sus entidades; no copiar datos de otros dominios.

Capa: backend. Dependencias: contexto autenticado, tenant y contratos del padre cuando correspondan; contratos adicionales pendientes de definición. Exclusiones: lógica y recursos de otros módulos; conectores técnicos fuera de Digital Sales. APIs/eventos/MCP: no declarar disponibles por existir esta carpeta; revisar implementación y contrato antes de consumir. Propuestas sin contrato confirmado permanecen pendientes.

Estado verificable: pruebas unitarias del adapter, ZIP determinista y pruebas
SQL de stock, reserva, consumo e insuficiencia.

La consulta de existencias por nodo devuelve el catálogo completo con paginación
de hasta 200 registros por página. Incluye productos sin inventario inicializado y
productos discontinuados, para que Inventario pueda consultar el catálogo
compartido completo; las operaciones de stock continúan sujetas a los permisos
y reglas actuales.

## Recepciones de órdenes de compra

`mastererp-dev-inventory-receipts` consulta órdenes mediante la función
controlada `administracion.purchase_read`, propiedad de Finanzas. Inventario
comparte con Finanzas un único estado por orden (`borrador`, `enviada`, `recibida`,
`aprobada`, `transito`, `recepcion`, `completada`) en `administracion.estados_orden_compra`:
lo lee de `purchase_read` (`estado`, `estado_version`) y lo cambia con
`administracion.purchase_order_status_change(..., 'inventario')`, sin reglas de
transición, con versión optimista (409 `stale_version`) e historial con
`origen_modulo`. Requiere `administration.purchases.write` o `catalog.inventory.write`
y la migración 135 de `mastererp-database`, que debe aplicarse antes de desplegar la
Lambda. `inventory_receipts_api/migrations/001_receipt_order_status.sql` queda
reemplazada (135 migra su tabla a `*_legacy`). Guardar el estado no ajusta
existencias. El conteo ciego guarda el número de factura informado por el
operador y las cantidades capturadas por línea. Antes de guardar no expone
cantidad esperada ni costo; después compara cada línea. La factura se adjunta
mediante el contrato privado de Finanzas. El cierre exige un archivo existente
y conteo coincidente para completar; si persisten diferencias se marca
incompleta. Migraciones 141 y 142 y rutas protegidas pendientes de aplicación y
despliegue. Al completar una recepción coincidente, la migración 172 de Database actualiza el costo de catálogo a partir de la orden y registra la entrada de stock del nodo dentro de la misma transacción. Una recepción incompleta no afecta costos ni stock.

Validaciones: estructura local mediante `scripts/validate_structure.py`, E2E
Storefront y consistencia Pedido–Reserva. Los escritores legacy del corte están
retirados reversiblemente; el retiro físico requiere autorización separada.

## Repositorio Standard candidato

inventory_api/dynamo_repository.py implementa lectura/paginación, ajuste, reserva
standalone y finalización bajo autorización por empresa/nodo. Ajuste respeta
reservas; comandos usan idempotencia y transacciones optimistas. Finalización de
reservas ligadas a pedidos se bloquea hasta integrar su comando propietario para
no dejar pedido/stock desincronizados. Catálogo paginado incluye productos sin
stock inicializado y proveedores/categorías como SQL 173. Suite local de Inventario:
19 tests pasan; la prueba antigua del listado se alineó al contrato paginado ya
vigente. No seleccionado por handler, no desplegado ni certificado para cutover.


### Integración HTTP Standard

El handler selecciona DynamoInventoryRepository mediante binding canónico después
de autenticar al actor. El registro del servidor fija tabla/cuenta/región/versión;
Standard sin destino válido falla explícitamente, sin fallback. El paquete incluye
la biblioteca compartida. STANDARD_SOURCE_COLLATION debe contener la colación
verificada del origen y estar disponible en la imagen Lambda; no se improvisa un
orden alternativo. La entrada JSON conserva Decimal antes de ajustar stock o
reservar y la respuesta emite números exactos. Una prueba HTTP en DynamoDB Local
conserva 123456789012.123456 desde la petición hasta el registro. No se ha activado
esta configuración ni concedido IAM/desplegado por este cambio de código.
