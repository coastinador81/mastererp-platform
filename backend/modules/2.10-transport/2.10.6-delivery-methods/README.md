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

Estado: candidato local pendiente de integración Database/Infrastructure, build,
smoke autenticado y despliegue DEV.
