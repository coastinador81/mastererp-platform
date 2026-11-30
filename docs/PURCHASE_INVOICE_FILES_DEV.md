# Archivos de facturas de compra en S3 — DEV

## Propiedad y alcance

Bucket privado desplegado: `mastererp-dev-finance-invoices-277352717693-us-west-1`, `us-west-1`. Propietario funcional: Finanzas → Administración. Declaración única en Infrastructure `modules/2.2-finance/2.2.1-administration/resources.yml`, ensamblada en el hijo `mastererp-dev-administration` del padre `mastererp-dev-finance`.

Código de carga en Platform `backend/modules/2.2-finance/2.2.1-administration/shared/invoice_objects.py`, empaquetado solo para `mastererp-dev-adm-compras`. Rutas nativas y permisos en el YAML raíz de Facturas de proveedores; no hay YAML por Lambda ni otra API. API existente `mastererp-dev-admin-api` (`qx8nmypdhi`), propietario `mastererp-dev-onboarding`. Compras conserva su integración `8h8xxe1`, rol, subnets y SG. Database no cambia: **sin migraciones, DDL ni escrituras SQL para archivos**. Se reutilizan las consultas existentes de autorización y lectura de la orden con `mastererp_app`.

Desde el detalle de una orden se pueden subir/listar/descargar archivos. No es necesario crear una factura financiera. Guardar un PDF no registra, aprueba, contabiliza ni paga una factura. Ventas y su futuro prefijo quedan reservados, sin código ni permisos anticipados.

## Objetos y contrato

Prefijo generado por el servidor:
`tenants/<tenant>/companies/<empresa>/purchase-invoices/orders/<orden>/<uuid>_<nombre-seguro>`.

El archivo es el registro persistido en S3. No hay tabla de adjuntos ni dependencia de administracion.soportes. Nombre normalizado, MIME y checksum describen el objeto; el tenant/empresa/orden provienen del contexto autorizado, nunca de una clave libre enviada por el navegador.

Base HTTP: `/v1/administration/compras/ordenes/{id}/archivos-factura`.

- `POST /subida`: JSON `{company_id,filename,content_type,size,sha256}`. SHA-256 hexadecimal de los bytes. Devuelve `data.upload_url`, `data.headers`, `data.object`, method PUT y expires_in=300. El navegador hace PUT directo a S3 con esos headers y el archivo crudo, sin Authorization de Cognito ni cookies. Content-Length queda firmado; el navegador lo establece al enviar el File.
- `GET ?company_id=...&continuation=...`: devuelve `data.listing_url` firmado, `data.prefix` y expires_in=120. El navegador consulta el XML de S3, muestra únicamente ese prefijo y usa NextContinuationToken para la página siguiente (50 objetos). No es una lista SQL ni una lista de facturas financieras.
- `GET /descarga?company_id=...&object=<uuid_nombre>`: valida un nombre de objeto, firma exclusivamente la clave bajo la orden autorizada y fuerza Content-Disposition attachment (120 s). Un nombre inexistente puede obtener URL; S3 determina existencia al descargar.
- `POST /cierre`: JSON `{company_id,invoice_object,version,result}`. El cliente obtiene `invoice_object` del listado firmado del prefijo de la orden; la API valida el formato, tenant, empresa y orden, y llama el cierre de recepción de Inventario. `result` solo acepta `completada` (conteo sin diferencias) o `incompleta` (diferencias persistentes); exige `catalog.inventory.write` en el nodo. No comprueba en servidor que el objeto exista en S3; la pantalla debe tomarlo del listado privado que recibió de S3.

Las rutas exigen JWT/scope `mastererp-dev/identity.spaces.read`. Se resuelve issuer+sub a usuario interno y se comprueban usuario, tenant, pertenencia, empresa/sucursal y módulo Finanzas mediante los contratos existentes. Lecturas requieren `administration.purchases.read`; la subida desde Compras requiere `administration.purchases.write`, y desde Inventario también admite `catalog.inventory.write` en el nodo de la orden. El cierre de recepción requiere `catalog.inventory.write` en ese nodo. No se confía en ocultar botones ni en un tenant enviado por el navegador.

## Seguridad y límites

Bloqueo público completo, BucketOwnerEnforced, HTTPS, cifrado SSE-S3 AES256, versionado y Retain en eliminación/reemplazo. Sin website/ACL pública. Solo Compras recibe PutObject/GetObject en el prefijo de órdenes y ListBucket condicionado a ese prefijo. No hay DeleteObject, acceso a otros buckets ni permisos de ventas.

PDF/PNG/JPEG, máximo técnico 10 MiB. La firma vincula tamaño, MIME y checksum SHA-256; S3 verifica integridad. PUT exige If-None-Match:*: una repetición de la misma carga no sobrescribe (412). La interfaz conserva el enlace de esa carga para reintentar y considera un 412 como objeto ya almacenado. Una nueva autorización de subida genera un UUID nuevo; no se afirma idempotencia de documentos ni se crean obligaciones financieras.

URLs firmadas son credenciales temporales: no guardarlas en SQL/localStorage, logs, Git ni auditoría. La auditoría operacional registra actor/tenant/empresa/operación/correlación, no URL, tokens, archivo o contenido. Esta primera entrega no analiza malware ni certifica la validez fiscal del archivo; las descargas se fuerzan como adjunto. Retención legal, eliminación funcional y validación documental se definirán después.

CORS S3 desplegado: https://finanzas-dev.uonify.com y http://127.0.0.1:5180 solo DEV; PUT/GET/HEAD y cabeceras de checksum/cifrado/condición. Sin comodines de origen ni credenciales. Para habilitar la pantalla de Inventario también hay que agregar `https://inventario-dev.uonify.com` y `http://127.0.0.1:5182` a la lista permitida. Se preserva el CORS existente del API. Toda transferencia S3 ocurre desde el navegador; la Lambda solo firma y no necesita NAT ni endpoint S3. Su acceso privado existente a identidad/RDS se conserva. No crear red por anticipado.

## Publicación reproducible y recuperación

1. Database: ejecutar el workflow `Apply DEV database model` con `apply_model=true` y `batch=inventory_receipts`. El push valida, pero no aplica el modelo. Este lote revisa y aplica `141_inventory_purchase_receipt_count.sql` y `143_inventory_receipt_close.sql`.
2. Platform: `py scripts/package_parties.py --capabilities compras --dependencies <dependencias-pg8000-existentes> --output <artefactos>`.
3. Infrastructure: `py scripts/deploy_invoice_objects.py prepare --artifact <artefactos>/mastererp-dev-adm-compras.zip --output <plan>`. Verifica cuenta/región/API/propiedad y prepara un change set protegido. Para este ajuste solo admite la ruta de cierre y su permiso, los dos orígenes DEV de Inventario en CORS S3, y cambios de código/configuración de Compras y su integración. No cambiar Clientes, Ventas ni parámetros compartidos; cualquier reemplazo o recurso ajeno se rechaza.
4. Revisar `review.json`, ejecutar `py scripts/deploy_invoice_objects.py execute --output <plan>` y esperar UPDATE_COMPLETE. Luego ejecutar `py scripts/deploy_invoice_objects.py verify --output <plan>` para comprobar IDs físicos, rutas/integraciones/CORS previos, Lambda Active y bucket privado/versionado. El bucket y los objetos de facturas actuales se conservan.
5. La interfaz de Inventario se publica por `.github/workflows/publish-inventory-dev.yml`; la API usa el host administrativo y la sesión Cognito existentes.

Para recuperar: conservar previous-child-template.json y rollback-parameters.json del plan. Restaurar únicamente el código previo de Compras y cerrar las rutas nuevas mediante change set revisado si fuera necesario. Mantener bucket/objetos con Retain; no restaurar el padre completo a ciegas ni borrar datos. No hay rollback SQL. URLs ya emitidas expiran por sí mismas.

## Evidencia del despliegue (30/11/2026)

Change set `invoice-objects-1796064563`: 8 adiciones y 3 modificaciones en sitio, sin Remove/Replace. Verificación de stack, Lambda Active/Successful, bucket privado/versionado e IDs/rutas/integraciones/CORS existentes correcta.

Pruebas reales con invocación IAM de la Lambda en AWS y autorización PostgreSQL vigente del propietario de Tumandaito: lectura de orden 200, sin identidad 401, tenant ajeno 403, autorización de subida 200, PUT S3 200, repetición 412, listado y descarga S3 200, bytes iguales, objeto sin firma 403, path traversal 400. Solo se creó y eliminó la versión del objeto QA-INVOICE-OBJECT-20261130.pdf; sin escrituras en RDS. Esta prueba **no equivale a un JWT real atravesando API Gateway**. Esa comprobación autenticada en navegador debe reportarse por separado.
