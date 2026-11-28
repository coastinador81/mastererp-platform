# Compras de Ecommerce

Objetivo específico: Exponer a Ecommerce (Catálogo > Orden de compra) las órdenes de compra de la empresa.

Responsabilidad: listado de órdenes completadas, detalle y cambio manual de estado, dentro de Ecommerce.
Lambda: `mastererp-<env>-ecommerce-purchases`, stack propio `mastererp-<env>-ecommerce-purchases`.
Estado: implementado en local (fase 1); no desplegado en DEV.

## Contrato HTTP (API admin, JWT + scope `mastererp-<env>/identity.spaces.read`)

Cabecera obligatoria `X-MasterERP-Tenant-Id`. Respuestas `{data, correlation_id}` o `{error, correlation_id}`.

- `GET /v1/ecommerce/purchases/orders?company_id=&limit=&after=`: solo órdenes en estado `completada`,
  `data = {items, next_cursor}` con la misma forma que Compras de Finanzas.
- `GET /v1/ecommerce/purchases/orders/{order_id}?company_id=`: detalle con líneas, en cualquier estado.
- `PATCH /v1/ecommerce/purchases/orders/{order_id}/estado` con `{company_id, estado, estado_version?}`:
  cambio manual; `estado_version` activa el control optimista (409 `stale_version`).

Fases siguientes: `POST /v1/ecommerce/purchases/orders` (alta, sigue exigiendo solicitud de compra previa).

## Datos y autorización

Funciones `ecommerce.purchase_order_list`, `ecommerce.purchase_order_read` y
`ecommerce.purchase_order_status_change` (migración 138 de Database) sobre `administracion.documentos`
y la tabla unificada `administracion.estados_orden_compra`. TEMP: cualquier usuario activo del tenant
puede operar las órdenes de sus empresas; la Lambda no decide permisos, solo valida forma y contexto.

## Contrato y estado de esta capa

Código: 2.3.7. Nombre/ruta: `2.3.7-purchases`. Capa: backend. Propietario de los datos: Administración
(documentos de compra); esta capa no copia datos. Validaciones: `python -m unittest discover -s tests`
y `scripts/validate_structure.py`. Pendientes: despliegue DEV autorizado y smoke HTTP.
