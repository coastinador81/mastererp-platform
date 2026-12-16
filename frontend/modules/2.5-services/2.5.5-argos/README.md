# Argos

Código funcional: 2.5.5 dentro de 2.5-services. Objetivo: ofrecer una experiencia para consultar y administrar infraestructura empresarial. Propietario funcional: Argos; responsable nominal pendiente de asignación.

## Responsabilidad

Este módulo posee la interfaz Argos. Incluye navegación para dispositivos y sistemas, sedes y zonas, detección automática, conexiones, topología e historial. Uonify enlaza a la misma aplicación en https://argos-dev.uonify.com/. La aplicación se puede compilar y publicar por separado.

## Dependencias y contratos

No se encontraron contratos backend vigentes para Argos. La aplicación no solicita datos de cliente ni simula resultados: las vistas presentan estados vacíos y acciones pendientes. La consulta por chat no envía ni guarda mensajes. El catálogo de redes, servidores Linux/Windows, control de acceso, seguridad y monitoreo es descriptivo, no inventario del cliente.

No hay campos para credenciales. Un flujo de conexión requiere contrato autorizado y almacenamiento seguro fuera del frontend, local storage y logs. Tenant, empresa, autenticación y permisos aún deben integrarse con contratos explícitos; abrir el enlace desde Uonify no concede acceso.

## Recursos y publicación

Infrastructure declara los recursos de hosting en `modules/2.5-services/2.5.5-argos/resources.yml`; su workflow de provisión no se ha ejecutado. Platform contiene el código editable y compila un artefacto; el flujo reusable de Infrastructure publica ese artefacto usando el rol declarado allí. No se ha publicado el sitio ni cambiado DNS.

## Estado

Interfaz inicial y empaquetado estático. La parte superior muestra el aviso «En mantenimiento». Inventario conectado, operaciones de administración, descubrimiento, conexiones, topología, historial, chat y contexto/autorización permanecen pendientes de contratos backend. La definición de schemas, migraciones y pruebas SQL queda fuera de esta entrega.

## UX/UI

Aplicar el [estándar UX/UI de MasterERP](../../../../docs/UX_UI_STANDARD.md): fondo #F6F8FC, superficies blancas, Inter, acentos azules, foco visible y adaptación responsive. La interfaz mantiene áreas vacías sin datos de ejemplo.

## Validación

`npm run build` genera `dist/` desde `index.html` y `src/`; no instala dependencias. Las validaciones ejecutadas y su resultado se registran en la entrega.
