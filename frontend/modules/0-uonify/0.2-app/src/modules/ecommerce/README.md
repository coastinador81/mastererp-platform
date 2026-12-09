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

Catálogo reutiliza Productos, Categorías, Atributos, Marcas y Proveedores.
El puente usa los permisos de Catálogo y la sesión activa. La consulta de
stock sigue asociada a la empresa elegida. Las imágenes usan la carga
temporal del bucket de Ecommerce y requieren su CORS para Uonify.
La entrada por subdominio sigue disponible hasta verificar la paridad completa.

Las pantallas de Ecommerce reutilizan respuestas de lectura durante treinta minutos
al volver a abrirlas. La caché es de memoria y conserva solo el contexto activo
de cuenta, espacio, empresa y permisos. Guardar o pulsar Actualizar descarta
las lecturas anteriores. Recargar la página también descarta la caché en memoria.

Resumen conserva en memoria la última respuesta completa durante treinta minutos
por cuenta, tenant, empresa y permisos del espacio. Actualizar consulta la
API en el momento. Una escritura invalida el resumen. Los primeros pedidos
pueden aparecer mientras terminan de cargar las métricas.
