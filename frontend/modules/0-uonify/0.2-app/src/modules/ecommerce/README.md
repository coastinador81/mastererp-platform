# Ecommerce en Espacios

Uonify compone las rutas y la sesión de `/espacio/ecommerce/pedidos`.
Ecommerce es propietario del listado y la ficha de Pedidos. El piloto monta
su componente existente en modo de solo lectura y usa la conexión de
MasterERP del usuario a través del backend de Uonify.

La certificación en DEV queda pendiente. El acceso de compatibilidad sigue
en el lanzador y el piloto se abre por ruta directa.

Espacios es el destino definitivo de Ecommerce. El menú agrupa Operaciones,
Tiendas y Catálogo y comparte las entradas con el Ecommerce actual. Pedidos
ya usa la ruta interna; las demás entradas identifican las pantallas pendientes
de migrar. La entrada por subdominio se retira cuando se valide la migración
completa y el acceso por rol en Espacios.
