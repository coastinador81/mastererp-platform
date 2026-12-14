# Ecommerce en Espacios

Uonify monta Resumen, Pedidos, Preparación, Rutas, Nodos, Configuración de tienda
y Entrega por tienda, además de Inventario, con los componentes canónicos de cada
dominio. El espacio resuelve el tenant y la empresa desde la sesión
y entrega a cada pantalla los permisos del contexto de MasterERP.

Las consultas y las acciones pasan por el backend de Uonify. El adaptador
reenvía un conjunto explícito de operaciones a la API canónica con la
credencial de MasterERP de la sesión activa. La API canónica aplica los permisos
de cada acción y valida versiones, idempotencia y reglas de negocio.

La simulación requiere un servidor Vite de desarrollo y las opciones locales
de vista de prueba. La publicación usa las APIs reales.

Configuración y Entrega consultan las tiendas y la selección de la empresa
activa. Quien tiene permiso de edición puede persistir la selección. La
consulta con un rol de solo lectura puede cambiar de tienda durante la sesión
de la pantalla. Los métodos de Transporte y los proveedores de pago se
consultan por las APIs existentes. La carga de logo usa la autorización
temporal de la API de tiendas y el CORS del bucket de Ecommerce.

Catálogo reutiliza Productos, Categorías, Atributos, Marcas y Proveedores.
El puente usa los permisos de Catálogo y la sesión activa. La consulta de
stock sigue asociada a la empresa elegida. Las imágenes usan la carga
temporal del bucket de Ecommerce y requieren su CORS para Uonify.
Inventario permite consultar existencias por nodo y ajustar el stock físico con
permiso de escritura, versión, motivo e idempotencia. Reutiliza la pantalla de
Inventario; cancelar o cambiar de nodo descarta las lecturas pendientes. Actualizar
invalida la caché antes de consultar. La API vuelve a comprobar empresa y permisos.

`2.3-ecommerce/src/navigation.mjs` contiene el mapa compartido de las trece
secciones y sus rutas de detalle. Los enlaces de pedidos, preparación, nodos e inventario
abren rutas del espacio, también en otra pestaña. El contexto de navegación conserva
los enlaces históricos para consumidores que todavía no usan el shell de Uonify.

La tasa BCV se muestra únicamente con metadatos canónicos VE/VES. Consulta la API
existente sin reutilizar la caché general de treinta minutos. Salas Correia PT/EUR
no solicita esa tasa.

La versión nueva de `ecom-dev.uonify.com` es una entrada de compatibilidad que
redirige a este espacio. Conserva secciones y fichas conocidas; descarta parámetros
OAuth, tokens y selección de tenant. Su publicación espera a que el mismo commit
termine de publicarse en Uonify. La tienda pública conserva su aplicación propia.

Las pantallas de Ecommerce reutilizan respuestas de lectura durante treinta minutos
al volver a abrirlas. La caché es de memoria y conserva solo el contexto activo
de cuenta, espacio, empresa y permisos. Guardar o pulsar Actualizar descarta
las lecturas anteriores. Recargar la página también descarta la caché en memoria.

Resumen conserva en memoria la última respuesta completa durante treinta minutos
por cuenta, tenant, empresa y permisos del espacio. Actualizar consulta la
API en el momento. Una escritura invalida el resumen. Los primeros pedidos
pueden aparecer mientras terminan de cargar las métricas.


## Apariencia clara y oscura

La entrada `/espacio/ecommerce` abre el resumen dentro de Uonify. El botón de
sol/luna de la cabecera común cambia el tema del espacio, incluido Ecommerce;
la elección se recuerda en el navegador. `appearance.css` adapta el menú,
el contenido y los tokens de las pantallas canónicas sin duplicarlas ni
modificar sus datos, permisos o contratos. Esta adaptación está limitada a
`.ecommerce-workbench`: no cambia el hosting independiente `ecom-dev`.
La presencia del cambio en Git no acredita su publicación en `ai-dev`.


El menú y el selector de contexto usan el locale de `shared/i18n`, derivado del
contexto autorizado y la preferencia individual. El runtime comunica `locale`
a las pantallas canónicas sin cambiar APIs ni rutas. Las pantallas internas de
Ecommerce con textos literales aún requieren migración: tener el locale en el
runtime no traduce esos literales automáticamente.
