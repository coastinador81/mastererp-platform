# Argos backend

Código funcional: 2.5.5, dentro de Servicios. Propietario funcional: Argos; responsable nominal pendiente de asignación.

Estado: sin implementación backend. No se encontraron contratos vigentes de inventario, ubicaciones, descubrimiento, conexiones, topología, historial o chat. No hay rutas de API declaradas para Argos.

Las futuras operaciones deben definir identidad, tenant, empresa, permisos, entradas, resultados, errores y auditoría antes de integrarse. Los secretos de conexión requieren un contrato y almacenamiento seguros; no se reciben ni persisten desde el navegador. No crear API Gateway: se utilizará el gateway compartido solo cuando haya contrato autorizado.

Database conserva la propiedad de schemas, migraciones y pruebas SQL. Infrastructure declara recursos AWS. Este README no acredita funcionalidad ni habilita endpoints.
