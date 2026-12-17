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
- Pagos distingue proveedores de métodos: Portugal ofrece Stripe y PayPal; Venezuela
  ofrece PayPal. Mercantil Banco, Banesco e InstaPago quedan documentados como opciones
  futuras, sin mostrarse como conexiones operativas hasta implementar y certificar sus
  adaptadores. Tarjetas, Pago Móvil C2P, Klarna, MB WAY o Payshop son capacidades que se
  configuran después mediante un proveedor compatible, no conexiones independientes.
- Stripe retorna a la raíz de NEXUS sin tokens Uonify en la URL. La SPA limpia `state` y el código OAuth, recupera la sesión y completa la verificación mediante la API autenticada; muestra estados verificando, conectado, acción requerida y error sin simular éxito.
- El retorno y la renovación de Stripe son flujos distintos: una renovación
  regenera el enlace alojado y vuelve automáticamente a Stripe. NEXUS consulta
  la proyección segura de la conexión para conservar el estado tras recargar.
- “Ya tengo una cuenta Stripe” usa el `connect_client_id` de la plataforma
  Uonify guardado en Secrets Manager; nunca se inventa ni se expone al
  navegador. En DEV, OAuth está habilitado para cuentas con Dashboard y el
  retorno registrado es `https://nexus-dev.uonify.com/`.
- “Continuar verificación” reutiliza exclusivamente la cuenta creada por NEXUS
  y solicita un nuevo Account Link. La regresión que trataba la URL como un
  objeto fue corregida en `01a55e5` y tiene una prueba específica.
- El catálogo consulta `payment-provider-eligibility-v1` por empresa y muestra solo los
  proveedores elegibles. El backend repite la validación antes de crear cualquier intento.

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


## Revisión de paridad PayPal/Stripe (cambios locales)

La elegibilidad de alta se consulta por país legal de empresa. La moneda base empresarial
no equivale a la moneda de cada tienda o pedido: Stripe comprueba la moneda del pedido mediante Country Specs y exige que el país de la
cuenta conectada coincida con el país legal de la empresa. PayPal valida las monedas REST
y las restricciones nacionales de BRL/CNY/MYR. Los importes respetan los decimales de cada proveedor. PayPal muestra este contexto, la capacidad de cobro y los métodos
verificados, y no promete disputas, devoluciones ni automatización Uony sin implementación.
La lista de métodos de Stripe procede de payment_method_configurations; PayPal publica su
método únicamente tras comprobar permisos y capacidad mediante merchant-integrations.

La vista integrada LiveNexus todavía no tiene un transporte autenticado de onboarding de
pagos: Stripe tenía un botón sin onStart y PayPal un panel genérico. Ambos acceden ahora al
flujo existente de NEXUS mediante enlace explícito, sin tokens ni contexto autorizado por URL.
Esto es compatibilidad temporal, no una afirmación de integración completa dentro del shell.
No se ha publicado ni desplegado este cambio; la página desplegada puede conservar el texto anterior.

## Gestión integrada y retornos de compatibilidad

El diálogo canónico `ConnectorDialog` admite presentación embebida en Uonify: alta, estado, continuación y desconexión no tienen una segunda implementación. La entrada histórica conserva los retornos registrados de Stripe/PayPal y deriva únicamente estado/código y contexto de proveedor a `https://ai-dev.uonify.com/espacio/nexus`; no traslada tokens de sesión ni considera los parámetros PayPal como verificación. El backend sigue comprobando el resultado. Publicar también esta web para activar la compatibilidad de retornos. Los transportistas del catálogo no acreditan adaptadores operativos.
