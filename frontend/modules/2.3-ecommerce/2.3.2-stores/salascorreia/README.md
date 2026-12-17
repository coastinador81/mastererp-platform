# Salas Correia Storefront

Frontend independiente de Salas Correia dentro de mastererp-platform. Propietaria: Andrea (`andyvms`). Móvil conservado desde la base actual; desktop específico en desarrollo. Sin importaciones a archivos o componentes de TuMandaito. Las utilidades iniciales residen bajo src/vendor y los cambios de traducción pertenecen a esta tienda. Las APIs y datos siguen en MasterERP, sin duplicar backend ni base de datos.

Instalar con `npm ci`; validar con `npm run typecheck`, `npm run lint`, `npm test`, `npm run build:dev`. Para preview local: `npm run dev:configured`. Variables públicas de DEV en .env.dev; no contiene claves privadas. El build debe apuntar únicamente a salascorreia.pt.

Publicación: .github/workflows/publish-salascorreia-dev.yml, actor y relanzamiento exclusivos de andyvms. Requiere environment salascorreia-dev y variables SALASCORREIA_BUCKET/SALASCORREIA_DISTRIBUTION_ID. Hosting: Infrastructure modules/2.3-ecommerce/2.3.2-stores/salascorreia. No publicar contra el bucket compartido anterior.

Estado: extracción preparada, pendiente instalación, QA móvil/desktop y aplicación de infraestructura/cambio DNS por Andrea. La tienda en producción sigue con el artefacto anterior hasta el corte explícito. Ver OWNERSHIP.md y MIGRATION_BASELINE.md para procedencia y funcionalidades previas; esta extracción es la nueva excepción aprobada a la UI compartida.

## QA desktop en curso

Cuenta y subpantallas conservan sus operaciones y añaden navegación lateral solo a partir de 1024px. Carrito usa dos columnas con resumen lateral; catálogo conserva filtros/paginación y presenta tres columnas con compra rápida; checkout conserva etapas, validaciones y pagos con un ancho contenido. La ficha sigue siendo modal con cabecera/compra fijas y scroll interno: no se ensancha sin revisar la galería. Móvil no monta la navegación desktop y sus estilos originales permanecen por debajo del breakpoint.

Pruebas locales de lógica: 32 archivos pasan. Lint acotado pasa. Pendientes typecheck completo, build y pruebas visuales/teclado en 375, 440, 1024, 1280 y 1440px; iniciar sesión desde checkout, direcciones, retorno del pedido, cantidades, pago pendiente y scroll del modal. No afirmar ausencia de regresiones sin esta QA.

## Referencia posterior al pedido

Confirmación y detalle de Mis compras comparten CustomerPaymentReport en móvil y
desktop. Solo ofrece registrar en pedidos PENDING con método manual, pago aún
pendiente y sin referencia. Referencia textual y banco opcional global; al guardar
muestra pago comunicado pendiente de revisión. Nunca muestra pagado por declarar.
Checkout internacional conserva referencia opcional; con referencia su botón
indica que la registra al confirmar el pedido. Publicar Database 196, API y ruta
JWT antes de este frontend; no habilitar solo la interfaz con backend antiguo.

Carga inicial: StorefrontSkeleton elige mediante el mismo breakpoint de Salas
(1024px, web) una variante desktop de cabecera, hero y cuadrícula de tres columnas.
El skeleton móvil se conserva; no depende de que el catálogo ya esté disponible.
