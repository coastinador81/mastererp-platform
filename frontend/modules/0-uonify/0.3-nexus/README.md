# Nexus (0.3)

Objetivo: centro transversal de integraciones y proveedores (WhatsApp, correo, voz, SMS, sistemas externos). El Centro de Agentes consume conexiones gestionadas aquí; Nexus no sustituye permisos ni credenciales de cada aplicación.

## Superficie canónica

La única interfaz operativa de NEXUS vive en Uonify, ruta `/espacio/nexus`, actualmente compuesta en `frontend/modules/0-uonify/0.2-app`. Esta carpeta `0.3-nexus` conserva el ownership funcional, documentación y, progresivamente, contratos/adaptadores extraíbles; no mantiene una segunda aplicación.

Infrastructure (`mastererp-infrastructure/modules/0-uonify/0.3-nexus`) conserva temporalmente DNS, certificado y CloudFront para compatibilidad. `https://nexus-dev.uonify.com/` redirige a `https://dev.uonify.com/espacio/nexus`; no publica HTML, CSS o JS propios.

## Estado actual (DEV)

- Interfaz canónica: `https://dev.uonify.com/espacio/nexus`.
- Entrada histórica: `https://nexus-dev.uonify.com/`, redirección sin tokens ni parámetros sensibles.
- Los conectores reales o parciales existentes se conservan en Uonify; cada proveedor debe documentar por separado si está implementado, probado localmente, probado en DEV o pendiente.

## Publicación DEV

NEXUS se publica con el build de Uonify. El workflow histórico `.github/workflows/publish-nexus-uonify.yml` quedó reducido a una comprobación manual sin credenciales ni escritura; ya no publica una aplicación independiente.

Stacks AWS (Infrastructure):

- `mastererp-dev-nexus-frontend-certificate` (us-east-1)
- `mastererp-dev-nexus-frontend` (us-west-1)

Scripts de despliegue/verificación en Infrastructure: `scripts/deploy_nexus_frontend.py`, `scripts/verify_nexus_frontend.py`.

<!-- ux-ui-standard:start -->
## UX/UI común

Aplicar el [estándar UX/UI de MasterERP](../../../docs/UX_UI_STANDARD.md): Inter local, fondo `#F6F8FC`, superficies blancas, texto `#4B5563`, secundario `#667085`, acentos azules.
<!-- ux-ui-standard:end -->
