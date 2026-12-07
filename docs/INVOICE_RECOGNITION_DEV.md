# Reconocimiento de archivos de factura — DEV

## Contrato y límites

Amazon Textract **AnalyzeDocument (FORMS + TABLES)** permite OCR de formularios/tablas en español. No se usa AnalyzeExpense, cuya documentación limita ese modelo a inglés. Referencias: [idiomas](https://docs.aws.amazon.com/textract/latest/dg/supported-languages.html), [límites síncronos](https://docs.aws.amazon.com/textract/latest/dg/limits-document.html), [precios vigentes](https://aws.amazon.com/textract/pricing/).

Se reconoce únicamente un archivo ya subido a una orden autorizada, al pulsar «Reconocer factura». Primera versión: PDF de una página sin contraseña, PNG o JPEG, hasta 10 MiB (sujeto al límite del servicio). No se inicia al subir cada archivo. El procesamiento se factura por uso de Textract Forms/Tables, Lambda y S3; no se crean NAT ni endpoints con coste fijo. No se presume precisión suficiente para contabilizar.

La propuesta incluye etiquetas reconocidas de proveedor, identificación/dirección del proveedor cuando están identificadas explícitamente, número, fechas, moneda, subtotal, impuestos, descuentos, total/pendiente y líneas de producto/cantidad/precio/total. Se conserva el texto y confianza del OCR; no se calculan importes ni se infieren tipos de cambio, porcentajes fiscales, moneda o un tercero del catálogo. Campos ausentes quedan vacíos, importes/fechas conservan su texto original y requieren revisión. Las tablas necesitan encabezados reconocibles; no se inventan líneas cuando no se detectan. Se muestran hasta 200 líneas y se avisa si hay más.

Los datos propuestos son editables en la pantalla. «Ir al formulario para guardar» pasa la revisión a un formulario de factura de proveedor vinculado a la orden, solo en memoria del navegador. Proveedor y moneda se toman de la orden; los datos reconocidos y las líneas se pueden corregir antes de guardar. El OCR por sí solo no crea ni actualiza una factura. El usuario puede guardar explícitamente un borrador mediante la operación existente de Compras; no se aprueba, emite, contabiliza ni actualiza inventario. Los campos no reconocidos permanecen vacíos y requieren revisión. «Descartar revisión» tampoco elimina el original de S3. La confianza mide OCR, no aprobación ni validez fiscal.

## Propiedad y arquitectura

- Código de autorización: Platform `backend/modules/2.2-finance/2.2.1-administration/shared/invoice_objects.py` e `invoice_recognition.py`, empaquetados en la Lambda Compras existente.
- Trabajador: Platform `backend/modules/2.2-finance/2.2.1-administration/2.2.1.2-gestion-compras/2.2.1.2.4-facturas-proveedores/lambdas/mastererp-dev-adm-facturas-ia/handler.py`.
- Recursos exclusivos: Infrastructure, YAML raíz de `2.2.1.2.4-facturas-proveedores`. El bucket común sigue perteneciendo al YAML padre de Administración. No hay YAML por Lambda ni otro API/stack de Administración.
- Stack existente: mastererp-dev-finance → mastererp-dev-administration. API qx8nmypdhi; propietario mastererp-dev-onboarding. Solo DEV, us-west-1.
- Compras valida JWT issuer+sub, usuario/tenant/pertenencia activos, empresa/sucursal, módulo y permiso existentes con mastererp_app en transacción de solo lectura. Genera un manifiesto de trabajo de ámbito exacto, firmado con tamaño y checksum vinculados; el navegador lo sube a S3. No se aceptan rutas S3 arbitrarias ni claves de otro tenant.
- S3 activa el trabajador `mastererp-dev-adm-facturas-ia`, fuera de VPC, Python 3.12, 512 MB, timeout 60 s y logs 14 días. No tiene secretos, acceso a RDS ni VPC. Usa la concurrencia compartida disponible; no se reserva concurrencia por la cuota mínima de esta cuenta. El límite de Textract puede producir error service_busy; no se amplían cuotas automáticamente.
- El trabajador lee el manifiesto/versionado, comprueba su ámbito contra la ruta, fija la versión del original y ejecuta AnalyzeDocument. Escribe una propuesta JSON privada en S3. Se evita repetir trabajos completados ante notificaciones secuenciales duplicadas; eventos concurrentes duplicados todavía podrían repetir una llamada OCR, sin efectos financieros. El resultado final se escribe condicionalmente una sola vez.
- El navegador consulta un enlace S3 temporal y muestra/corrige el resultado. Puede consultar de nuevo el mismo job sin volver a analizar. Cambiar tenant/empresa/orden desmonta la revisión y cancela las solicitudes; no se guardan URLs en localStorage.

## Rutas y seguridad

Base `/v1/administration/compras/ordenes/{id}/archivos-factura/reconocimiento`.

POST `{company_id,object}`: exige JWT/scope vigente y administration.purchases.write además de lectura de la orden. Retorna job_id, manifiesto y URL/cabeceras firmadas de PUT, más enlace temporal de resultado. El contenido del manifiesto no puede modificarse sin invalidar checksum/firma. Una autorización no equivale a ejecución OCR: esta empieza al subir el manifiesto a S3.

GET `?company_id=...&job_id=...`: exige lectura autorizada de la orden, devuelve enlace renovado de ese resultado (120 s), sin iniciar otra ejecución. Tener un UUID no autoriza otro tenant/empresa/orden. Las URLs ya emitidas tienen la ventana temporal vigente hasta su expiración, como las descargas de objetos existentes.

Prefijos privados en el bucket existente:
`invoice-recognition/requests/tenants/<tenant>/companies/<empresa>/orders/<orden>/<job>.json`
`invoice-recognition/results/tenants/<tenant>/companies/<empresa>/orders/<orden>/<job>.json`.

Se configura expiración de un día solo para invoice-recognition/, con versiones no actuales a un día. La eliminación es eventual según S3; no se modifica la retención de los originales en tenants/. No hay permisos DeleteObject en los roles de la aplicación.

Compras solo obtiene PutObject en requests y GetObject en results. El trabajador solo obtiene lectura de requests/originales, lectura/escritura de results y textract:AnalyzeDocument en la región prevista. Esa operación no admite ARN de documento como recurso IAM; se limita a la acción concreta con condición regional. S3 solo puede invocar esa Lambda desde el bucket y cuenta previstos. No existe ruta pública al trabajador ni autorización administrativa universal.

No registrar contenido OCR, archivos, respuestas Textract, tokens o URLs firmadas. Logs y auditoría contienen job/actor/tenant/empresa/resultado o código de error sanitizado. El OCR no ejecuta instrucciones del documento ni herramientas externas.

## Empaquetado y despliegue

Platform:
`py scripts/package_parties.py --capabilities compras --dependencies <dependencias-existentes> --output <artefactos>`
`py scripts/package_invoice_recognition.py <artefactos>/invoice-recognition.zip`

Infrastructure:
`py scripts/deploy_invoice_recognition.py prepare --purchases <artefactos>/mastererp-dev-adm-compras.zip --worker <artefactos>/invoice-recognition.zip --output <plan>`

Revisar review.json padre/hijo: solo adiciones del trabajador/rutas, cambio de código/environment/política de Compras y notificación/ciclo de vida de jobs en el bucket. Sin Remove/Replace, cambios de red, SQL, CORS global o recursos de otros dominios. La primera preparación rechaza notificaciones/ciclo de vida ajenos existentes para evitar sobrescribirlos. Comprueba los parámetros nuevos pasados explícitamente por Finanzas y guarda las plantillas previas.

`py scripts/deploy_invoice_recognition.py execute --output <plan>`
`py scripts/deploy_invoice_recognition.py verify --output <plan>` tras UPDATE_COMPLETE.

Publicación del frontend mediante el pipeline existente de Finanzas. No disparar workflows de Database.

## Recuperación y validación

El primer intento de despliegue fue revertido por AWS: reservar concurrencia habría reducido la cuota no reservada por debajo del mínimo de 10. El candidato corregido utiliza concurrencia compartida, sin ampliar IAM ni cuotas por ese error.

Conservar plantillas y parámetros previos para preparar un cambio de recuperación acotado: desactivar rutas de reconocimiento y la notificación, mantener el bucket/originales y restaurar solo código de Compras si fuera necesario. No eliminar el stack de Finanzas. No hay rollback SQL.

Las pruebas deben distinguir fixtures QA sintéticas de precisión sobre facturas reales, y una invocación IAM de Lambda de un JWT pasando por API Gateway. Casos: imagen QA española; permisos y tenant ajeno; manifiesto alterado rechazado por checksum; trabajo S3 real; resultado renovable y revisable; errores de formato; ausencia de contenido en logs; carga/descarga original sin regresiones. Limpiar solo versiones QA identificadas, nunca datos existentes.

## Evidencia de validación AWS (30/11/2026)

Despliegue revisado `invoice-recognition-1796068215` completado. La corrección de extracción se aplicó con `invoice-recognition-code-1796068709`: solo cambió el artefacto del trabajador; las demás diferencias del plan fueron referencias dinámicas a los mismos ARN. La verificación confirmó los IDs físicos, rutas, integraciones y CORS existentes y ambas Lambdas Active/Successful.

Prueba real mediante invocación IAM de Compras, evento S3 y Textract: imagen QA española con proveedor SUMINISTROS QA, número QA-IA-20261130, fecha 30/11/2026, USD, subtotal 30.00, impuestos 3.00, total general 33.00 y dos líneas. Se corrigió expresamente una confusión inicial del encabezado Total de la tabla con el total general. El extractor excluye encabezados de la tabla de productos de los campos generales; valores contradictorios se dejan vacíos, con alternativas para revisión. No calcula importes ni valida la fiscalidad de estos datos ficticios.

Sin identidad: 401; tenant ajeno: 403; objeto inválido: 400; manifiesto con bytes alterados: 400 por checksum; resultado renovado: 200; acceso al resultado de otro tenant: 403. Solo se limpiaron las versiones de originales/solicitudes/resultados QA creadas en estas pruebas. Los logs revisados no contenían texto de la factura QA ni URLs firmadas. No hubo escrituras ni migraciones SQL.

Build, 37 pruebas frontend existentes, validadores estructurales, siete pruebas de composición/plantilla y git diff --check correctos. El grafo de dependencias CloudFormation no tiene ciclos. Esto no certifica precisión sobre facturas reales ni sustituye una prueba de navegador con JWT; la prueba AWS indicada usa el contexto autorizado existente invocado mediante IAM. La comprobación visual interactiva quedó pendiente porque el control nativo del navegador no expuso geometría de entrada utilizable.

Para actualizar solo el código del trabajador en el futuro:
`py scripts/deploy_invoice_recognition.py prepare-worker-update --worker <worker.zip> --output <plan>`; revisar y ejecutar con la misma fase execute. Mantiene UsePreviousTemplate y solo modifica InvoiceRecognitionArtifactKey. Las modificaciones dinámicas de ARN se admiten únicamente sobre referencias conocidas; cambios de código de otras funciones, políticas directas, eliminaciones o reemplazos se rechazan.

La segunda prueba QA imprimió dos totales contradictorios (33.00 y 35.00): el campo total quedó vacío y marcado ambiguous con sus alternativas. La comprobación pasó en AWS; no se eligió un total ni se sumaron las líneas para sustituir al documento.
