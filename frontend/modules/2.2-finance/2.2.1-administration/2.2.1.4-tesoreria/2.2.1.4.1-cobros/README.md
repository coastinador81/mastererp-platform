# Cobros

Responsabilidad general: Organizar el registro y seguimiento de cobros.

Estado: bandeja real de validación de pagos implementada; publicación y prueba autenticada DEV pendientes.

Propietario funcional: Finanzas → Administración; responsable nominal pendiente de asignación.
Dependencias: contexto autorizado de tenant y contratos del padre; reglas y criterios de aceptación se definirán con el Product Owner al priorizar la tarea.

La pantalla muestra cobros electrónicos pendientes y revisados, recientes primero. Finanzas registra motivo y evidencia para validar o rechazar; las decisiones cerradas permanecen como historial de solo lectura y no existen datos de respaldo simulados.

Si el pedido usa una moneda distinta de la moneda base empresarial, la validación solicita tasa, fecha efectiva y fuente. Rechazar continúa disponible sin esos campos.

<!-- ux-ui-standard:start -->
## UX/UI común

Aplicar el [estándar UX/UI de MasterERP](../../../../../../docs/UX_UI_STANDARD.md) antes de crear o modificar esta interfaz; el README conserva el alcance y estado funcional descritos arriba.

- Inter local con fallback sans-serif; fondo #F6F8FC, superficies y menú blancos, texto #4B5563, secundario #667085 y acentos azules.
- Cuando haya tabla: 14 px, peso 400 y #667085 en todas las celdas; encabezados #F4F7FB y separadores #E8EDF3. Códigos y nombres sin negrita ni subrayado permanente.
- Reutilizar tokens y componentes. Títulos grises de peso 500, iconos de línea, espaciado consistente y adaptación a móvil.
- En listados con ficha, preservar enlace accesible en el nombre, teclado/nueva pestaña y selección de texto; hover/foco visibles y controles internos independientes.
- Habilitar búsqueda y acciones solo con comportamiento real y contrato autorizado, conservando tenant, empresa y permisos; mostrar carga, vacío, error y conflicto cuando correspondan.

Esta sección orienta el diseño; no acredita implementación ni añade requisitos funcionales. Ver la guía para composición aplicable, pruebas y variantes justificadas.
<!-- ux-ui-standard:end -->

Los métodos manuales personalizados conservan su nombre y los datos declarados por el comprador en Cobros. La migración 194 amplía la lista existente de métodos revisables; no sustituye la revisión, permisos, cambio de moneda ni contabilización de Finanzas.
