# Ecommerce en Espacios

Uonify monta Resumen, Pedidos, Preparación, Rutas, Nodos, Configuración de tienda
y Entrega por tienda con los componentes que usa Ecommerce. El espacio resuelve el tenant y la empresa desde la sesión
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

Catálogo requiere migración y pruebas propias.
La entrada por subdominio sigue disponible hasta verificar la paridad completa.
