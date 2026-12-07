# Proveedores

Objetivo específico: Mantener proveedores vinculados al suministro del catálogo.

Responsabilidad: Proveedores, dentro de Catálogo.
Estado: implementación backend y frontend disponible en DEV; el estado de despliegue debe verificarse con la evidencia vigente de Infrastructure.

Fuente de datos: Catálogo es el maestro compartido por tenant. La identidad y el nombre viven en `catalogo.terceros`; la ficha, estado, contacto y condiciones predeterminadas de suministro viven en `catalogo.proveedores_catalogo`, enlazados por `tercero_id`. Finanzas lee los mismos proveedores por su API administrativa y añade vínculos y condiciones comerciales por empresa; no mantiene una copia del maestro.


## Contrato y estado de esta capa

Código: 2.3.4.5. Nombre/ruta: `2.3.4.5-suppliers`. Objetivo y alcance: los descritos arriba; esta carpeta no amplía las responsabilidades de su módulo padre. Propietario funcional: dominio Ecommerce / Catálogo compartido; responsable nominal pendiente de asignación. Propietario de los datos: módulo que define sus entidades; no copiar datos de otros dominios.

Capa: backend. Dependencias: contexto autenticado, tenant y contratos del padre cuando correspondan; contratos adicionales pendientes de definición. Exclusiones: lógica y recursos de otros módulos; conectores técnicos fuera de Digital Sales. APIs/eventos/MCP: no declarar disponibles por existir esta carpeta; revisar implementación y contrato antes de consumir. Propuestas sin contrato confirmado permanecen pendientes.

El endpoint `/v1/catalog/suppliers` lista y consulta el maestro de Catálogo mediante `catalogo.proveedores_pagina` y `catalogo.proveedores_leer`. Las escrituras usan comandos SQL controlados del mismo modelo. No crear otra tabla de proveedores en Ecommerce o Finanzas.

Validaciones: estructura local mediante scripts/validate_structure.py. Pendientes: contratos específicos, responsable nominal y pruebas funcionales antes de habilitar esta capacidad.
