# Inventario

Objetivo general: Administrar existencias, reservas, movimientos, recepciones, conteos y ajustes. Nodos y Preparación se consumirán desde Ecommerce según la decisión del propietario; por ahora nodo representa una sucursal, sin almacenes.

Responsabilidad: Inventario, en la capa frontend/modules. Estado: estructura organizativa; capacidades existentes trasladadas conservando sus contratos.

Dependencias: identidad, autorización y contratos compartidos según el módulo; no crear datos ni recursos duplicados. Propietario funcional: Inventario; responsable nominal pendiente.

UX/UI: consultar el estándar común docs/UX_UI_STANDARD.md desde la raíz. No se implementan funciones por crear esta carpeta.

## Frontend independiente DEV

Base visual y menú en src/, con build propio. Consultar [FRONTEND_BASE.md](FRONTEND_BASE.md) para alcance, Nodos opcional, dependencias y publicación. No reemplaza las capacidades ni contratos existentes.

## Recepciones

En órdenes en tránsito, el detalle permite iniciar el conteo ciego con el número
de factura y registrar la cantidad recibida por línea. Durante el conteo no se
muestran cantidades esperadas ni costos. Depende de la API `mastererp-dev-inventory-receipts`,
de la migración 141 de Database y de las rutas protegidas de Infrastructure.
Al guardar se comparan las cantidades con la orden y se muestran diferencias
por línea; el operador puede corregir el conteo tras verificar físicamente.
La factura se consulta y adjunta mediante el contrato de Finanzas
`archivos-factura`, sin crear otra API ni duplicar el almacenamiento. La carga
desde el nodo acepta `catalog.inventory.write` en el nodo asociado. Antes de
habilitarla en DEV, S3 CORS debe permitir `https://inventario-dev.uonify.com`
y `http://127.0.0.1:5182` además de sus orígenes actuales.
Para completar, el conteo debe coincidir y la pantalla debe mostrar una factura
del listado privado de la orden. El cierre cambia la orden a `completada` y,
mediante Database migration 172, actualiza el costo del Catálogo Ecommerce con
los precios de la orden y suma las cantidades recibidas al stock del nodo en la
misma transacción. La respuesta muestra cuántos productos tuvieron costo y
stock actualizados. Si persiste una diferencia después de verificar la factura,
puede marcarse `incompleta`; ese cierre no modifica costo ni stock. Cambiar
manualmente el estado de la orden no contabiliza la recepción.

## Entradas

El filtro consulta los nodos autorizados de la empresa activa. La lista reutiliza
las recepciones de compra completadas y filtra por el identificador del nodo.
La fecha corresponde a la orden de compra.
