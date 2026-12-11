# Inventario

## Consumo desde Uonify Ecommerce

`/espacio/ecommerce/inventario` y su ficha por producto reutilizan `Inventory.jsx`.
La API sigue siendo la canónica: lectura por nodo y ajuste PUT de stock con
versión, motivo e Idempotency-Key. El espacio aplica permisos de lectura/escritura
y el backend vuelve a validar tenant, empresa y módulo. Los cambios de nodo
cancelan la lectura anterior; Actualizar descarta la caché del consumidor.
Los enlaces de detalle se inyectan desde el shell sin cambiar los contratos de
Inventario ni duplicar su pantalla.

Objetivo específico: Consultar y controlar existencias; reglas de movimientos pendientes de contrato.

Responsabilidad: Inventario, dentro de Inventario.
Estado: UI de existencias conectada a Inventario DEV. Recepciones consulta
órdenes reales y la fase 1 del conteo ciego captura número de factura y
cantidades recibidas por línea; requiere el contrato de Database 141 y las
rutas nuevas en Infrastructure para funcionar una vez desplegado.


## Contrato y estado de esta capa

Código: 2.1.1. Nombre/ruta: `2.1.1-inventory`. Objetivo y alcance: los descritos arriba; esta carpeta no amplía las responsabilidades de su módulo padre. Propietario funcional: dominio Inventario; responsable nominal pendiente de asignación. Propietario de los datos: módulo que define sus entidades; no copiar datos de otros dominios.

Capa: frontend. Dependencias: contexto autenticado, tenant y contratos del padre cuando correspondan; contratos adicionales pendientes de definición. Exclusiones: lógica y recursos de otros módulos; conectores técnicos fuera de Digital Sales. APIs/eventos/MCP: no declarar disponibles por existir esta carpeta; revisar implementación y contrato antes de consumir. Propuestas sin contrato confirmado permanecen pendientes.

Estado verificable: build Vite y sesión runtime del app-shell, sin token embebido.

El conteo ciego muestra producto y SKU, sin cantidad esperada ni costo. Guardar
el conteo no compara cantidades, carga el archivo de factura ni modifica stock.

Validaciones: estructura local mediante scripts/validate_structure.py. Pendientes: contratos específicos, responsable nominal y pruebas funcionales antes de habilitar esta capacidad.

<!-- ux-ui-standard:start -->
## UX/UI común

Aplicar el [estándar UX/UI de MasterERP](../../../../docs/UX_UI_STANDARD.md) antes de crear o modificar esta interfaz; el README conserva el alcance y estado funcional descritos arriba.

- Inter local con fallback sans-serif; fondo #F6F8FC, superficies y menú blancos, texto #4B5563, secundario #667085 y acentos azules.
- Cuando haya tabla: 14 px, peso 400 y #667085 en todas las celdas; encabezados #F4F7FB y separadores #E8EDF3. Códigos y nombres sin negrita ni subrayado permanente.
- Reutilizar tokens y componentes. Títulos grises de peso 500, iconos de línea, espaciado consistente y adaptación a móvil.
- En listados con ficha, preservar enlace accesible en el nombre, teclado/nueva pestaña y selección de texto; hover/foco visibles y controles internos independientes.
- Habilitar búsqueda y acciones solo con comportamiento real y contrato autorizado, conservando tenant, empresa y permisos; mostrar carga, vacío, error y conflicto cuando correspondan.

Esta sección orienta el diseño; no acredita implementación ni añade requisitos funcionales. Ver la guía para composición aplicable, pruebas y variantes justificadas.
<!-- ux-ui-standard:end -->
