# Compras de Ecommerce

Objetivo específico: Exponer a Ecommerce (Catálogo > Orden de compra) las órdenes de compra de la empresa.

Responsabilidad: listado de órdenes completadas, detalle, cambio manual de estado y revisión del costo
de cada línea contra el costo del catálogo, dentro de Ecommerce.
Lambda: `mastererp-<env>-ecommerce-purchases`, stack propio `mastererp-<env>-ecommerce-purchases`.
Estado: fase 1 desplegada en DEV; revisión de costo (139) implementada en local, sin desplegar.

## Contrato HTTP (API admin, JWT + scope `mastererp-<env>/identity.spaces.read`)

Cabecera obligatoria `X-MasterERP-Tenant-Id`. Respuestas `{data, correlation_id}` o `{error, correlation_id}`.

- `GET /v1/ecommerce/purchases/orders?company_id=&limit=&after=`: solo órdenes en estado `completada`,
  `data = {items, next_cursor}` con la misma forma que Compras de Finanzas.
- `GET /v1/ecommerce/purchases/orders/{order_id}?company_id=`: detalle con líneas, en cualquier estado.
- `PATCH /v1/ecommerce/purchases/orders/{order_id}/estado` con `{company_id, estado, estado_version?}`:
  cambio manual; `estado_version` activa el control optimista (409 `stale_version`).
- `POST /v1/ecommerce/purchases/orders/{order_id}/cost-review` con cabecera `Idempotency-Key` y
  `{company_id, decisions: [{line_id, action: actualizar|dejar, expected_product_version?}]}` (1..200;
  `expected_product_version` obligatorio para `actualizar`). Respuesta: el detalle actualizado y `replayed`.
  Errores: 409 `stale_version` (producto cambiado o línea ya decidida), 409 `order_not_completed`,
  409 `idempotency_conflict`, 400 `invalid_request`.

### Revisión de costo (migración 139)

- El listado trae `cost_review` por orden (`pendientes`, `iguales`, `actualizados`, `dejados`,
  `sin_vinculo`, `sin_costo`, `sin_tasa`, `alerta`); el detalle trae `cost_review`, `cost_lines` y
  `cost_review_accionable`, y las líneas incluyen `id` y `producto_id`.
- Solo se comparan líneas ligadas a producto (`producto_id`); el costo es `atributos.cost_price` en
  `atributos.pricing_currency` (USD por defecto). Igualdad exacta con la misma moneda; tolerancia 0.01
  cuando hay conversión por VES con la tasa vigente.
- `actualizar` cambia solo `cost_price` (convertido a la moneda del producto, 6 decimales); no toca
  `pricing_currency` ni el precio de venta. `dejar` cierra la línea para siempre. Solo órdenes `completada`.

Fases siguientes: `POST /v1/ecommerce/purchases/orders` (alta, sigue exigiendo solicitud de compra previa).

## Datos y autorización

Funciones `ecommerce.purchase_order_list`, `ecommerce.purchase_order_read`,
`ecommerce.purchase_order_status_change` (migración 138) y `ecommerce.purchase_order_cost_compare` /
`ecommerce.purchase_order_cost_apply` (migración 139, tablas `ecommerce.revision_costo_orden_compra` e
`ecommerce.historial_costo_catalogo`, append-only) sobre `administracion.documentos`
y la tabla unificada `administracion.estados_orden_compra`. TEMP: cualquier usuario activo del tenant
puede operar las órdenes de sus empresas y actualizar el costo del catálogo desde la revisión; la Lambda
no decide permisos, solo valida forma y contexto.

## Contrato y estado de esta capa

Código: 2.3.7. Nombre/ruta: `2.3.7-purchases`. Capa: backend. Propietario de los datos: Administración
(documentos de compra); esta capa no copia datos. Validaciones: `python -m unittest discover -s tests`
y `scripts/validate_structure.py`. Pendientes: despliegue DEV autorizado y smoke HTTP.
