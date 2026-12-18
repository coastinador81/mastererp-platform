# Métodos de entrega

Objetivo: configurar cómo una empresa entrega pedidos sin confundir pickup,
reparto propio y transportistas externos.

Propietario funcional: Transporte. El submódulo pertenece a `erp.transport` y
no constituye por sí solo un producto facturable independiente. Tiendas publica
los métodos al canal; Pedidos guarda el snapshot; Rutas ejecuta únicamente
`OWN_DELIVERY`; Nodos aporta puntos de retiro; Finanzas conserva impuestos y
cobros.

Tipos: `PICKUP`, `OWN_DELIVERY` y `EXTERNAL_CARRIER`. El candidato inicial
expone CRUD administrativo por tenant + empresa, asociación a nodos y reglas de
precio declarativas. No cotiza todavía ni modifica Checkout.

`PICKUP` y `OWN_DELIVERY` son capacidades internas y no dependen de NEXUS. Un
`EXTERNAL_CARRIER` sí debe enlazarse mediante una referencia opaca conforme a
`commerce-provider-binding-v1`: NEXUS acredita `CONNECTED`, Transporte decide
`OPERATIONAL` y E-commerce publica por tienda después. El endpoint
`POST /v1/companies/{company_id}/delivery-methods/{id}/provider-binding` exige
versión, `provider_code` y `connection_ref`; el binding siempre deja el método
inactivo para que la activación sea una decisión posterior.

Permisos: `transport.delivery_methods.read/write`. Toda API revalida módulo,
empresa y nodo en backend. Las escrituras usan idempotencia o versión optimista.
Las reglas tarifarias deben usar exactamente `base_currency_code` de la empresa;
la API la consulta dentro del contexto autorizado y rechaza otra moneda. La UI
solo presenta esa moneda y el checkout verifica además que coincida con la tienda.

El listado normal excluye archivados. `GET ?status=ARCHIVED` ofrece la vista
histórica y el detalle por ID sigue disponible. `POST /{id}/restore` exige
versión y motivo, deja el método inactivo y no vuelve a publicar ninguna
asignación tienda/nodo. Estado de despliegue y smoke se documentan por entrega.

### Persistencia Standard

Standard incorpora configuración, publicaciones por tienda/nodo y cotización decimal en DynamoDB; Scale conserva SQL. Los transportistas externos requieren una conexión SHIPPING NEXUS del mismo ámbito y estado CONNECTED; sin ella se excluyen de publicación/cotización. Esto no certifica el ciclo de conexión de proveedores externos de NEXUS. Salas dispone de retiro y entrega propia en su snapshot revisado. El paquete incluye almacenamiento y seguridad compartidos.
