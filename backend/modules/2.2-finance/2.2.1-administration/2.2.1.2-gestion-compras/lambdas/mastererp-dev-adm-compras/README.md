# mastererp-dev-adm-compras

La Lambda también atiende los endpoints privados de factura de proveedor empaquetados desde `shared/invoice_objects.py`. Al cerrar una recepción coincidente, llama `operaciones.recepcion_conteo_cerrar`; con Database migration 165, esa transacción actualiza primero el costo de Ecommerce usando la orden de compra (promedio ponderado por producto) y después registra la entrada de stock por nodo. Si falla cualquiera de las escrituras, se revierte el cierre completo. Las recepciones incompletas no publican costo ni stock.

El endpoint técnico `GET /v1/administration/compras/health` devuelve HTTP 200 y JSON `status=ok`. Python 3.12; no tiene Function URL. Los endpoints de factura conservan el JWT y los permisos actuales.

Código propietario: `shared/invoice_objects.py` para factura/cierre y este handler para diagnóstico. Infraestructura: módulo Administración en `mastererp-infrastructure`. Empaquetado y despliegue: scripts del módulo de Administración y `deploy_invoice_objects.py`.
