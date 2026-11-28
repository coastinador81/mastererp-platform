# Compras de Ecommerce (frontend)

Objetivo específico: Pantalla Catálogo > Orden de compra del Ecommerce.

Responsabilidad: listar las órdenes de compra completadas de la empresa activa, abrir su detalle y cambiar
su estado manualmente. Reutiliza `purchaseOrders.mjs`, `OrderDirectoryFilters.jsx` y `purchaseOrders.css`
de Gestión de compras (Finanzas); no duplica reglas de estados.
Estado: implementado en local (fase 1); la API `/v1/ecommerce/purchases/orders` no existe en DEV hasta
desplegar el stack `mastererp-dev-ecommerce-purchases`.

## Contrato y estado de esta capa

Código: 2.3.7. Ruta hash: `#/purchase-orders` y `#/purchase-orders/{id}`. Acceso TEMP: cualquier usuario
con empresa activa (sin permiso específico); la base de datos reautoriza tenant y empresa. Alta de órdenes
(fase 2) pendiente: seguirá exigiendo solicitud de compra previa.
Validaciones: `node --test src/*.test.mjs` y `npm run build` del módulo 2.3-ecommerce.
