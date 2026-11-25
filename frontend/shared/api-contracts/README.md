Contratos compartidos entre APIs y frontends.

## Catálogo modular

`module-descriptor-v1.schema.json` define el contrato común de un módulo para
catálogo, aprovisionamiento y presentación. El descriptor no es una concesión de
acceso: la habilitación efectiva continúa en `plataforma.tenant_modules` y debe
ser validada por backend.

`mastererp-installation-v1.schema.json` define el manifiesto inmutable y sin
secretos que vincula cada empresa a un `resource set` `STANDARD_SERVERLESS` o
`SCALE_RELATIONAL`. El hash canónico del plan es el objeto que se aprueba; el
manifiesto no contiene credenciales, ubicaciones físicas de datos ni concede
permisos por sí mismo.

No mantener copias independientes del catálogo en los frontends. Uonify, los
lanzadores y las aplicaciones deben consumir en una fase posterior una respuesta
de catálogo efectivo construida desde Plataforma Base. Hasta completar esa
migración, las listas existentes se consideran adaptadores heredados.
