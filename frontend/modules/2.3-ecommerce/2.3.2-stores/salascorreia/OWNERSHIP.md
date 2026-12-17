# Salas Correia — propiedad independiente

Decisión de Andrea (16-12-2026): frontend propio dentro de Platform, sin dependencia visual o de archivos de TuMandaito. Se conserva una copia inicial del storefront móvil y desktop en desarrollo. APIs, tenant, autenticación y reglas de negocio siguen en MasterERP. `src/vendor` es una instantánea local de utilidades existentes, no un vínculo vivo al storefront de TuMandaito.

Workflow: `publish-salascorreia-dev.yml`, únicamente andyvms. Hosting y rol exclusivos pendientes de aplicar en Infrastructure. No cambiar DNS antes de validar el artefacto y aislar el destino. La regla de workflow no restringe escritura al repositorio.
