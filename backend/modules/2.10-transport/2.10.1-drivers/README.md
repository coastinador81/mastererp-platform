# Repartidores

Objetivo específico: Mantener repartidores y su disponibilidad autorizada.

Responsabilidad: Repartidores, dentro de Transporte.
Estado: candidato funcional implementado, pendiente de despliegue e integración.


## Contrato y estado de esta capa

Código: 2.10.1. Nombre/ruta: `2.10.1-drivers`. Objetivo y alcance: los descritos arriba; esta carpeta no amplía las responsabilidades de su módulo padre. Propietario funcional: dominio Transporte; responsable nominal pendiente de asignación. Propietario de los datos: módulo que define sus entidades; no copiar datos de otros dominios.

Capa: backend. Dependencias: contexto autenticado, tenant y contratos del padre cuando correspondan; contratos adicionales pendientes de definición. Exclusiones: lógica y recursos de otros módulos; conectores técnicos fuera de Digital Sales. APIs/eventos/MCP: no declarar disponibles por existir esta carpeta; revisar implementación y contrato antes de consumir. Propuestas sin contrato confirmado permanecen pendientes.

Estado verificable: API Python, repositorio SQL, Lambda empaquetable y pruebas unitarias. Expone lectura, creación idempotente, actualización optimista y asignación a nodos; Cognito no se aprovisiona desde esta Lambda.

Validaciones: estructura local, pruebas unitarias y paquete Lambda. Pendientes: despliegue DEV, smoke con identidad real e integración al app-shell.

### Persistencia Standard

Standard usa el repositorio DynamoDB con ámbito tenant/empresa, versiones y comandos idempotentes; Scale conserva SQL. Los usuarios vinculados se verifican en identidad canónica mediante users/user_tenants, sin copiar credenciales a DynamoDB. El empaquetado incluye almacenamiento y seguridad compartidos. La publicación requiere comprobar el hash desplegado y el vínculo operativo antes del corte.
