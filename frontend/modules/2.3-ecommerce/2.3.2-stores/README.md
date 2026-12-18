# eCommerce

Objetivo específico: Gestionar venta online; catálogo y finanzas conservan sus datos propietarios.

Responsabilidad: eCommerce, dentro de Ecommerce.
Estado: interfaz administrativa integrada al código fuente del app-shell;
promoción del nuevo panel a DEV pendiente.

Permite editar tiendas, activarlas, definir marca y declarar módulos opcionales.
El panel conecta Pedidos, Productos, Inventario y Preparación según permisos.
Usa el token runtime de Uonify; no almacena tokens en variables de build.


## Contrato y estado de esta capa

Código: 2.3.2. Nombre/ruta: `2.3.2-stores`. Objetivo y alcance: los descritos arriba; esta carpeta no amplía las responsabilidades de su módulo padre. Propietario funcional: dominio Ecommerce; responsable nominal pendiente de asignación. Propietario de los datos: módulo que define sus entidades; no copiar datos de otros dominios.

Capa: frontend. Dependencias: contexto autenticado, tenant y contratos del padre cuando correspondan; contratos adicionales pendientes de definición. Exclusiones: lógica y recursos de otros módulos; conectores técnicos fuera de Digital Sales. APIs/eventos/MCP: no declarar disponibles por existir esta carpeta; revisar implementación y contrato antes de consumir. Propuestas sin contrato confirmado permanecen pendientes.

Estado verificable: build Vite local y composición Uonify aprobados. Smoke del
nuevo panel en DEV pendiente.

Validaciones: estructura local mediante scripts/validate_structure.py. Pendientes: contratos específicos, responsable nominal y pruebas funcionales antes de habilitar esta capacidad.

## Storefront público (comprador)

- **Código:** `storefront/` (Expo Web; migrado desde `frontend/storefront-web`).
- **DEV:** https://tienda-dev.uonify.com
- **Build:** `cd storefront && npm ci && npm run build` (ver `.env.dev`).
- **CI:** `.github/workflows/publish-storefront-dev.yml`

## Métodos de pago del Admin

- Consulta las tiendas reales de la empresa mediante `GET /v1/companies/{company}/stores` y guarda únicamente la tienda seleccionada mediante `PATCH /v1/companies/{company}/stores/{store}`.
- La edición exige el permiso `digital_sales.ecommerce.write`; ocultar o deshabilitar controles en la interfaz no sustituye la autorización del backend.
- Cada `PATCH` envía la `version` recibida para control de concurrencia. La respuesta guardada reemplaza la versión local antes de permitir otra edición.
- Al guardar se conserva la configuración completa de la tienda y se actualizan solo `configuration.payments` y `configuration.paymentDetails`; también se preservan claves de pago no administradas por el formulario.
- La pantalla diferencia carga, error, ausencia de tiendas y selección activa. Cambiar de tienda actualiza el panel sin recargar la página y solicita confirmación si hay cambios sin guardar.
- Admite efectivo al recibir, punto de venta al entregar o retirar, pago móvil, transferencia y métodos propios. Las referencias del comprador quedan pendientes de verificación; la interfaz no acredita el pago.

<!-- ux-ui-standard:start -->
## UX/UI común

Aplicar el [estándar UX/UI de MasterERP](../../../../docs/UX_UI_STANDARD.md) antes de crear o modificar esta interfaz; el README conserva el alcance y estado funcional descritos arriba.

- Arimo local, centralizada en `../../src/typography.css`, con fallback sans-serif; fondo #F6F8FC, superficies y menú blancos, texto #4B5563, secundario #667085 y acentos azules.
- Cuando haya tabla: 14 px, peso 400 y #667085 en todas las celdas; encabezados #F4F7FB y separadores #E8EDF3. Códigos y nombres sin negrita ni subrayado permanente.
- Reutilizar tokens y componentes. Títulos grises de peso 500, iconos de línea, espaciado consistente y adaptación a móvil.
- En listados con ficha, preservar enlace accesible en el nombre, teclado/nueva pestaña y selección de texto; hover/foco visibles y controles internos independientes.
- Habilitar búsqueda y acciones solo con comportamiento real y contrato autorizado, conservando tenant, empresa y permisos; mostrar carga, vacío, error y conflicto cuando correspondan.

Esta sección orienta el diseño; no acredita implementación ni añade requisitos funcionales. Ver la guía para composición aplicable, pruebas y variantes justificadas.
<!-- ux-ui-standard:end -->


## Configuración de idiomas de tienda (14-12-2026)

La configuración JSON existente incorpora `localization` con `baseLocale`,
`enabledLocales` y `messages` opcional (personalizaciones por idioma/ID).
Actualmente admite es-ES, es-VE y pt-PT; el idioma base debe estar habilitado.
La API valida POST y PATCH antes de persistir y conserva autorización/versionado.
No requiere migración SQL, otra tabla ni endpoint. La configuración no selecciona
país ni moneda. Los textos compartidos pertenecen a Platform/Ecommerce, no se
duplican en cada tienda. Límite de personalizaciones: 500 entradas por idioma,
4000 caracteres por entrada y 256 KiB total.

El editor se integra en Configuración de tienda y permite comparar original con
destino, personalizar, buscar pendientes y manejar lotes JSON. La traducción
completa de administración y la propagación del idioma del alta siguen pendientes;
esta primera integración no habilita una administración enteramente portuguesa.
Ver `storefront/README.md` en frontend para comandos y pruebas pendientes.

## Traducciones por tienda

La página Tiendas → Traducciones (`/espacio/ecommerce/traducciones`) aparece
debajo de Entrega por tienda. Reutiliza el catálogo canónico, la selección de
tienda y el PATCH versionado con permisos Ecommerce; solo modifica localization,
conservando pagos, marca y entrega. La configuración general ya no incluye el
editor ni sobrescribe los idiomas al guardar. El alta conserva la elección inicial.
Los controles usan las clases y tokens administrativos compartidos.

La transferencia bancaria actual conserva el contrato venezolano (documento
V/E/J/G, código de cuatro dígitos y cuenta numérica); no admite IBAN portugués.
El formulario valida ese contrato antes del PATCH. No introducir datos ficticios
para sortearlo; los cobros al recoger pueden habilitarse sin transferencia.

Los métodos manuales se crean con nombre e instrucciones propios y hasta cinco
campos del comprador (texto/teléfono internacional, opcionales u obligatorios).
La referencia continúa siendo obligatoria; los nuevos métodos admiten letras y
números y los antiguos conservan formato numérico. Pago Móvil solo aparece como
configuración heredada cuando la tienda ya la tiene, con nombre visible editable.
No se migra ni elimina su identidad interna. La tarjeta del método personalizado
explica la revisión manual y permanece separada de los proveedores automáticos.
Requiere Database 192 y la API antes de publicar el frontend.

## Origen de traducciones y datos bancarios

La página Traducciones mantiene español como origen y portugués como destino
inicial para Salas; el idioma base publicado de la tienda sigue siendo pt-PT.
La barra de importación/exportación usa controles compactos, sin el input de
archivo nativo extendido. Transferencia bancaria admite el formulario
internacional dentro del método existente. Una configuración bancaria heredada
se conserva hasta pulsar Actualizar datos bancarios al formato internacional.
El plazo automático de reserva no se publica como opción: aún no existe un
proceso automático que cancele pedidos por vencimiento.

### Favicon por tienda

Configuración ofrece Favicon de la tienda separado del Logo de la empresa. Guarda branding.faviconUrl en la tienda y no modifica el perfil fiscal. Acepta PNG/WEBP hasta 2 MB; recomienda imagen cuadrada de 32 o 64 px. Reutiliza la subida firmada existente con purpose=favicon y una clave tenant/empresa/tienda/favicon independiente. Salas y el storefront compartido actualizan el link icon del navegador al cargar el catálogo; solo se admiten URLs HTTPS. Requiere publicar Ecommerce y ambos frontends; guardar fuente no acredita despliegue.
