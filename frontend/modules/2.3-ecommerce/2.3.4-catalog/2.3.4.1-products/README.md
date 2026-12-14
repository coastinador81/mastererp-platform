# Productos

La interfaz React integrada reutiliza el patrón administrativo de
[Catálogo](../README.md#rediseño-administrativo-de-catálogo--noviembre-2026).
Consultar allí contratos reales, simulaciones explícitas y validaciones.
El entrypoint standalone histórico no cambia en esta entrega.

Objetivo específico: Gestionar identidad y ficha maestra de productos.

Responsabilidad: Productos, dentro de Catálogo.
Estado: componente funcional integrado al código fuente del app-shell Uonify y
aplicación independiente compilable. Incluye listado/filtros, alta y edición
manual de ficha maestra. No muestra ni modifica stock.


## Contrato y estado de esta capa

Código: 2.3.4.1. Nombre/ruta: `2.3.4.1-products`. Objetivo y alcance: los descritos arriba; esta carpeta no amplía las responsabilidades de su módulo padre. Propietario funcional: dominio Ecommerce / Catálogo compartido; responsable nominal pendiente de asignación. Propietario de los datos: módulo que define sus entidades; no copiar datos de otros dominios.

Capa: frontend. Dependencias: contexto autenticado, tenant y contratos del padre cuando correspondan; contratos adicionales pendientes de definición. Exclusiones: lógica y recursos de otros módulos; conectores técnicos fuera de Digital Sales. APIs/eventos/MCP: no declarar disponibles por existir esta carpeta; revisar implementación y contrato antes de consumir. Propuestas sin contrato confirmado permanecen pendientes.

Estado verificable: build Vite correcto. La autenticación se obtiene del
proveedor de sesión del app-shell en runtime; no se materializan tokens.

Validaciones: build independiente y build Uonify correctos. Pendiente:
publicación DEV y pruebas E2E de navegador con identidad autorizada.

<!-- ux-ui-standard:start -->
## UX/UI común

Aplicar el [estándar UX/UI de MasterERP](../../../../../docs/UX_UI_STANDARD.md) antes de crear o modificar esta interfaz; el README conserva el alcance y estado funcional descritos arriba.

- Arimo local con fallback sans-serif; fondo #F6F8FC, superficies y menú blancos, texto #4B5563, secundario #667085 y acentos azules.
- Cuando haya tabla: 14 px, peso 400 y #667085 en todas las celdas; encabezados #F4F7FB y separadores #E8EDF3. Códigos y nombres sin negrita ni subrayado permanente.
- Reutilizar tokens y componentes. Títulos grises de peso 500, iconos de línea, espaciado consistente y adaptación a móvil.
- En listados con ficha, preservar enlace accesible en el nombre, teclado/nueva pestaña y selección de texto; hover/foco visibles y controles internos independientes.
- Habilitar búsqueda y acciones solo con comportamiento real y contrato autorizado, conservando tenant, empresa y permisos; mostrar carga, vacío, error y conflicto cuando correspondan.

Esta sección orienta el diseño; no acredita implementación ni añade requisitos funcionales. Ver la guía para composición aplicable, pruebas y variantes justificadas.
<!-- ux-ui-standard:end -->

## Información pública ampliada del producto

Productos conserva referencia/SKU, barcode/EAN, marca, categoría y embalaje/factor existentes. Campos opcionales nuevos en `attributes.product_information`: `itf` (14 dígitos), `details`, `logistics`, `ingredients`, `allergens`, `nutrition` (texto con unidades/base), `technical_sheet_url` (HTTPS sin credenciales). Los textos admiten hasta 4000 caracteres; URL hasta 2048. El bloque vacío borra la información. No se interpretan HTML ni valores nutricionales ni se descarga el documento en el servidor. Los campos son públicos: no incluir información interna.

El formulario escribe por POST/PATCH existentes, con permisos, contexto tenant, versión y persistencia JSONB canónicos; no necesita nueva columna ni migración. La API valida el bloque antes de llamar al repositorio. El ITF se conserva como cadena para no perder ceros iniciales. Unidades por caja reutiliza unidad de embalaje y factor existente, sin segunda fuente. Caducidad disponible sigue siendo responsabilidad del stock/lote en Inventario: no existe un campo de catálogo que garantice caducidad del lote a entregar.

La ficha técnica se referencia mediante URL ya publicada; subida de PDF no incluida. La vista Smart Product Sheet sigue limitada a Salas; la edición de datos es compartida. Se añadieron pruebas de contrato y rechazo de datos inválidos; ejecución pendiente del propietario, junto con typecheck/lint/build.
