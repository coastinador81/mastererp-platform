# Compras de Ecommerce (frontend)

Objetivo específico: Pantalla Catálogo > Orden de compra del Ecommerce.

Responsabilidad: listar las órdenes de compra completadas de la empresa activa, abrir su detalle y cambiar
su estado manualmente. Reutiliza `purchaseOrders.mjs`, `OrderDirectoryFilters.jsx` y `purchaseOrders.css`
de Gestión de compras (Finanzas); no duplica reglas de estados.

Revisión de costo (Database 139): el listado muestra la columna Costos (alerta "N líneas con diferencia",
"Revisado" o "Sin diferencias") y el filtro "Con alerta de costos"; el detalle compara cada producto ligado
(costo de la orden, costo de catálogo, diferencia ↑/↓ y %) con las acciones Actualizar precio / Dejar así por
línea y Actualizar todos / Dejar todos así. Actualizar cambia solo el costo del catálogo, no el precio de
venta; Dejar así es definitivo. Solo órdenes Completadas. Sin la migración 139 el detalle muestra las líneas
sin comparación.
Estado: fase 1 desplegada en DEV; revisión de costo implementada en local, pendiente de desplegar.

## Contrato y estado de esta capa

Código: 2.3.7. Ruta hash: `#/purchase-orders` y `#/purchase-orders/{id}`. Acceso TEMP: cualquier usuario
con empresa activa (sin permiso específico); la base de datos reautoriza tenant y empresa. Alta de órdenes
(fase 2) pendiente: seguirá exigiendo solicitud de compra previa.
Validaciones: `node --test src/*.test.mjs` y `npm run build` del módulo 2.3-ecommerce.
