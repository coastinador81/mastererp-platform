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

Permisos: `transport.delivery_methods.read/write`. Toda API revalida módulo,
empresa y nodo en backend. Las escrituras usan idempotencia o versión optimista.

El listado normal excluye archivados. `GET ?status=ARCHIVED` ofrece la vista
histórica y el detalle por ID sigue disponible. `POST /{id}/restore` exige
versión y motivo, deja el método inactivo y no vuelve a publicar ninguna
asignación tienda/nodo. Estado de despliegue y smoke se documentan por entrega.
