# Ecommerce en Espacios

Uonify monta Resumen, Pedidos, Preparación, Rutas y Nodos con los componentes
que usa Ecommerce. El espacio resuelve el tenant y la empresa desde la sesión
y entrega a cada pantalla los permisos del contexto de MasterERP.

Las consultas y las acciones pasan por el backend de Uonify. El adaptador
reenvía un conjunto explícito de operaciones a la API canónica con la
credencial de MasterERP de la sesión activa. La API canónica aplica los permisos
de cada acción y valida versiones, idempotencia y reglas de negocio.

La simulación requiere un servidor Vite de desarrollo y las opciones locales
de vista de prueba. La publicación usa las APIs reales.

Tiendas, Entrega, Pagos y Catálogo requieren migración y pruebas propias.
La entrada por subdominio sigue disponible hasta verificar la paridad completa.
