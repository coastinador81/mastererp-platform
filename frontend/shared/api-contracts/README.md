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

## Proveedores de comercio

`commerce-provider-binding-v1.schema.json` separa las tres autoridades del flujo
de proveedores externos, sin incluir claves, tokens ni credenciales:

```text
NEXUS: CONNECTED
  → Transporte/Finance: OPERATIONAL
    → E-commerce por tienda: PUBLISHED
```

Una conexión no se vuelve operativa automáticamente y una habilitación operativa
no se publica automáticamente. Si NEXUS queda desconectado o requiere nueva
autorización, el contrato exige suspender/bajar la operación y dejar todas las
publicaciones como `UNPUBLISHED`. Para `SHIPPING` la autoridad operativa es
Transporte; para `PAYMENTS`, Finance. Retiro en tienda y entrega propia no usan
este contrato porque son capacidades internas de Transporte, no proveedores
externos.

`payment-provider-onboarding-v1.schema.json` inicia una conexión de pago por
empresa sin transportar secretos ni aceptar URLs de retorno indicadas por el
cliente. Distingue `CONNECT_EXISTING` de `CREATE_NEW`; el backend genera cualquier
redirección corta y HTTPS. Completar el alta solo permite que NEXUS acredite la
conexión: Finance y E-commerce conservan las decisiones posteriores definidas en
`commerce-provider-binding-v1`.
