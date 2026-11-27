# Nexus (0.3)

Objetivo: aplicación transversal de integraciones y proveedores (mensajería, productividad, IA, pagos, envíos y sistemas externos). Los módulos consumen conexiones gestionadas aquí; NEXUS no sustituye sus permisos ni sus reglas de negocio.

## Superficie canónica

El código canónico de NEXUS vive en esta carpeta. `https://nexus-dev.uonify.com` es su aplicación directa DEV y `/espacio/nexus` conserva durante la transición una vista integrada que importa el mismo catálogo desde `0.3-nexus`; no existe un segundo catálogo.

Infrastructure (`mastererp-infrastructure/modules/0-uonify/0.3-nexus`) conserva DNS, certificado, bucket, CloudFront y rol de publicación. La retirada de la redirección actual requiere change set revisado y publicación del artefacto antes de habilitar la entrada directa.

## Estado actual (DEV)

- Implementado y desplegado en DEV: aplicación independiente, contexto tenant/empresa, catálogo y vista de detalle; catálogo compartido con `/espacio/nexus`.
- Evidencia DEV (26-11-2026): workflow `45891570324`, bundle `assets/index-CHYlqlqU.js`, `https://nexus-dev.uonify.com` y `/auth/callback` con HTTP 200. El proxy de Identity responde 401 sin token. Callback/logout del subdominio comprobados en Cognito.
- Pendiente de smoke autenticado: login, selección tenant/empresa y visibilidad según `uonify.connections.manage` desde el subdominio.
- Los conectores Google Cloud, Drive, Blender y Amazon continúan operando en la vista integrada durante la extracción. El resto del catálogo no acredita adaptadores, credenciales ni transacciones reales.
- Pagos distingue proveedores de métodos: el catálogo muestra proveedores conectables (actualmente Stripe y PayPal); tarjetas, Klarna, MB WAY o Payshop son capacidades que deberán detectarse y configurarse después de conectar un proveedor compatible, no conexiones independientes por defecto.
- Stripe retorna a la raíz de NEXUS sin tokens Uonify en la URL. La SPA limpia `state` y el código OAuth, recupera la sesión y completa la verificación mediante la API autenticada; muestra estados verificando, conectado, acción requerida y error sin simular éxito.
- El catálogo consulta `payment-provider-eligibility-v1` por empresa. Un proveedor no elegible permanece visible para explicar la restricción regional, pero no ofrece acciones de alta; el backend repite la validación antes de crear cualquier intento.

## Publicación DEV

NEXUS tiene build y publicación independientes, como E-commerce y Transporte. La aplicación reutiliza sesión, contexto, lanzador y componentes compartidos de Platform; sus APIs conservan autorización backend.

Stacks AWS (Infrastructure):

- `mastererp-dev-nexus-frontend-certificate` (us-east-1)
- `mastererp-dev-nexus-frontend` (us-west-1)

Scripts de despliegue/verificación en Infrastructure: `scripts/deploy_nexus_frontend.py`, `scripts/verify_nexus_frontend.py`.

<!-- ux-ui-standard:start -->
## UX/UI común

Aplicar el [estándar UX/UI de MasterERP](../../../docs/UX_UI_STANDARD.md): Inter local, fondo `#F6F8FC`, superficies blancas, texto `#4B5563`, secundario `#667085`, acentos azules.
<!-- ux-ui-standard:end -->
