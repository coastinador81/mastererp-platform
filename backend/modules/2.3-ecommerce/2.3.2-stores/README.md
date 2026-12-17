# eCommerce

### Consulta Standard de proveedores publicables

La ruta administrativa GET `payment-providers` selecciona el directorio DynamoDB
cuando la empresa tiene un binding Standard activo. Lee la última conexión por
proveedor dentro de la partición autorizada y conserva la proyección
`commerce-provider-publication-v1`, sin referencias privadas de cuenta. La lectura
no habilita métodos ni certifica una conexión live. La escritura de configuración
valida los métodos detectados y la conexión del entorno `NEXUS_STRIPE_MODE`, igual
que NEXUS. Guarda condiciones optimistas sobre la conexión y su índice más reciente
en la misma transacción del cambio de tienda. PayPal Standard y cambios de moneda
con proveedores activos requieren otro contrato y permanecen bloqueados.

Perfil Storefront internacional: `phonenumbers==9.0.45` comprueba el país y el
número (nacional o internacional) y guarda E.164. `phoneCountry` es opcional para
clientes anteriores con número internacional; el nuevo selector envía ambos
campos. No se cambia la identidad ni se acredita posesión del teléfono.
Requiere Database 189 y 190 antes de publicar API/frontend. El catálogo compartido
`catalogo.paises_telefono` se consulta solo con `phone_countries=1` en el GET de
perfil, tras resolver la cuenta/tienda por las guardas existentes. Se cachea solo
esa referencia durante 24 horas; nunca se cachean perfiles. El empaquetador incluye
la dependencia y falla explícitamente si falta. Las reglas bancarias no cambian.
Pruebas preparadas en `test_ecommerce_api.py` y `test_phone.py`; las ejecuta el
propietario junto con los SQL rollback-only. No se acredita despliegue con el código.

Objetivo específico: Gestionar venta online; catálogo y finanzas conservan sus datos propietarios.

Responsabilidad: eCommerce, dentro de Ecommerce.
Estado: catálogo/configuración desplegados; identidad Storefront candidata.

Administra tiendas multi-tenant, dominio, nodo de inventario, marca,
configuración y módulos opcionales. Expone configuración administrativa con JWT
y catálogo público de solo lectura limitado a una tienda `ACTIVE` cuyo dominio y
tenant coinciden. Catálogo e Inventario conservan sus datos propietarios.

El descubrimiento del catálogo es configuración versionada por tienda dentro de
`configuration.discovery`. El perfil comercial solo aporta vocabulario de
búsqueda y una plantilla de portada; nunca crea productos ni comparte
recomendaciones entre tenants. Una tienda sin configuración usa `GENERAL` y la
portada neutral. La experiencia de supermercado requiere explícitamente
`GROCERY` junto con `GROCERY_QUICK_SHOPPING`.

Para proveedores externos, E-commerce solo es autoridad de publicación por
tienda. Consume `commerce-provider-binding-v1` y no conecta proveedores ni los
declara operativos: NEXUS acredita la conexión y Transporte o Finance aprueban
la operación. Publicar nunca es un efecto automático de conectar o habilitar.

La tasa USD/VES es canónica y persistida: el backend recibe exclusivamente la
captura validada del recolector AWS programado, la guarda mediante
`catalogo.tasa_cambio_guardar` y publica la lectura autenticada
`GET /v1/exchange-rates/current`. El catálogo público incorpora esa misma tasa
para Storefront y checkout la vuelve a leer del servidor antes de congelarla en
el pedido. Ningún navegador consulta directamente al proveedor BCV ni puede
declarar la tasa usada para calcular un pago.

La transición de clientes usa invitaciones administrativas de un solo uso. El
token se almacena únicamente como SHA-256 y la reclamación exige un ID token
validado por API Gateway para el cliente Cognito exclusivo del Storefront. El
enlace es `issuer + sub`; el correo es solo perfil y no otorga membresía del
tenant.

Una invitación puede reemplazar el cliente provisional `WEB-*` creado por el
autorregistro únicamente si sigue vacío. El contrato rechaza la reclamación si
ese cliente tiene pedidos, direcciones, métodos de pago, perfil modificado o
referencias administrativas; la auditoría conserva el cliente anterior y el
histórico reclamado.


## Contrato y estado de esta capa

Código: 2.3.2. Nombre/ruta: `2.3.2-stores`. Objetivo y alcance: los descritos arriba; esta carpeta no amplía las responsabilidades de su módulo padre. Propietario funcional: dominio Ecommerce; responsable nominal pendiente de asignación. Propietario de los datos: módulo que define sus entidades; no copiar datos de otros dominios.

Capa: backend. Dependencias: contexto autenticado, tenant y contratos del padre cuando correspondan; contratos adicionales pendientes de definición. Exclusiones: lógica y recursos de otros módulos; conectores técnicos fuera de Digital Sales. APIs/eventos/MCP: no declarar disponibles por existir esta carpeta; revisar implementación y contrato antes de consumir. Propuestas sin contrato confirmado permanecen pendientes.

Estado verificable: siete pruebas unitarias, paquete Lambda y recorrido SQL integrado aprobados. Despliegue de identidad y smoke DEV pendientes.

Validaciones: estructura local mediante scripts/validate_structure.py. Pendientes: contratos específicos, responsable nominal y pruebas funcionales antes de habilitar esta capacidad.


La referencia de indicativos del nuevo frontend vive en
`frontend/shared/phone/phone-countries.mjs` y se incluye en su bundle. El GET
con `phone_countries=1` y su lectura de Database permanecen exclusivamente para
compatibilidad con clientes anteriores; el nuevo storefront no los solicita.
La validación y persistencia internacional del teléfono siguen en backend.


Atención al cliente de tienda: `configuration.customerSupport.whatsapp` guarda
un número internacional normalizado o null para desactivar la acción de ayuda.
El PATCH existente valida con phonenumbers y rechaza URLs o números inválidos
con invalid_store_contact. La configuración pública ya proyectada por catálogo
alimenta el botón del detalle de pedido. No cambia permisos ni añade SQL.


## Configuración de idiomas de tienda (14-12-2026)

La configuración JSON existente incorpora `localization` con `baseLocale`,
`enabledLocales` y `messages` opcional (personalizaciones por idioma/ID).
Actualmente admite es-ES, es-VE y pt-PT; el idioma base debe estar habilitado.
La API valida POST y PATCH antes de persistir y conserva autorización/versionado.
No requiere migración SQL, otra tabla ni endpoint. La configuración no selecciona
país ni moneda. Los textos compartidos pertenecen a Platform/Ecommerce, no se
duplican en cada tienda. Límite de personalizaciones: 500 entradas por idioma,
4000 caracteres por entrada y 256 KiB total.

El editor se integra en Configuración de tienda y permite comparar original con
destino, personalizar, buscar pendientes y manejar lotes JSON. La traducción
completa de administración y la propagación del idioma del alta siguen pendientes;
esta primera integración no habilita una administración enteramente portuguesa.
Ver `storefront/README.md` en frontend para comandos y pruebas pendientes.

## Métodos manuales personalizados

Se amplía `paymentDetails.customMethods`, no se crea otro proveedor. Cada método
admite `referenceFormat` (`numeric` por compatibilidad, `text` para referencias
alfanuméricas de 4–40 caracteres) y hasta cinco `fields` con ID estable, etiqueta,
tipo `text`/`tel` y obligatoriedad. El checkout recibe `payment_fields` y SQL valida
los valores contra la configuración autorizada de la tienda; no acepta campos
adicionales. Los teléfonos declarados usan formato internacional. El snapshot
conserva las etiquetas y valores para revisión; siempre PENDING_VERIFICATION.
No guarda métodos personalizados en la libreta bancaria ni interpreta una
referencia como confirmación. Los `mobile`/`transfer` existentes mantienen reglas,
tasa de cambio y referencias numéricas. Requiere Database 192 antes del despliegue.

## Transferencia bancaria internacional

`bankTransfer.schemaVersion=2` reutiliza el método transfer con titular, datos
bancarios (IBAN/BIC u otros formatos), dirección e instrucciones. No exige RIF,
código de banco venezolano, datos del pagador ni tasa BCV. La referencia no es
obligatoria al crear el pedido; permanece PENDING_VERIFICATION. La API deriva el
formato desde la tienda publicada y SQL lo comprueba de nuevo. La confirmación
recibe las instrucciones del snapshot del servidor. Las configuraciones
venezolanas previas conservan sus validaciones hasta actualizarse explícitamente.
Requiere Database 193. No incorpora caducidad automática de reservas.

## Registro posterior de referencia por el comprador

Candidato: `PATCH /v1/storefront/orders/{order_id}?domain=...`, JWT y tenant
existentes, `Idempotency-Key`, cuerpo `{version,reference,bank?}`. Referencia de
1–80 caracteres y banco libre opcional de hasta 120; sin códigos nacionales ni
campos de liquidación aceptados. Identidad verificada y dominio resuelven el
cliente; Database 196 valida propiedad, estado pendiente, versión y unicidad.
El resultado es el pedido actualizado, todavía PENDING/PENDING_VERIFICATION.
Reintentos idénticos no duplican cambios. Una declaración registrada no se
sobrescribe; no confirma ingreso ni realiza asientos. Requiere migración 196 y
ruta JWT en Infrastructure antes del frontend. No desplegado por este cambio.

## Adaptadores STANDARD_SERVERLESS candidatos

`dynamo_public.py` y `dynamo_customer.py` conservan proyecciones de catálogo,
entrega y portal, con dependencia interna en backend/shared/standard-serverless.
Aún no participan en lambda_handler: no cambian la base de la tienda. El actor
se resuelve desde claims verificados por el control plane, jamás por un user_id
del navegador. Datos privados siguen filtrados por cliente. Referencia manual no
liquida pago; escrituras exigen binding activo dentro de la transacción. Routing,
checkout y administración/proveedores todavía pendientes de conformidad.

### Storefront con almacenamiento Standard

La migración 197 de Database registra la consulta de dominio del plano de control.
La Lambda resuelve el dominio activo bajo el tenant de la petición y comprueba el
vínculo de empresa, la región, la tabla del despliegue y el estado del runtime.
El catálogo, los métodos de entrega y las cotizaciones usan esa selección. El
checkout y el portal del comprador requieren además la identidad verificada. El
alta conserva el usuario en Uonify y crea en DynamoDB el tercero, sus perfiles y
su vínculo con el comprador mediante una transacción. Un reintento recupera el
cliente existente. Los países para teléfonos proceden del catálogo de referencia.

La publicación requiere aplicar 197 antes de la Lambda. La configuración del
destino y la activación del tráfico son pasos posteriores. La recuperación por
invitación, las operaciones de administración de tienda y los proveedores de
pago tienen sus propias rutas y requieren validación antes del corte.

### Administración Standard en desarrollo

El directorio Standard lee el perfil fiscal operativo desde la proyección
organizacion.companies del almacenamiento vinculado. El guardado fiscal y de
tienda se confirma en una transacción DynamoDB. La coordinación con las demás
lecturas de empresa del plano de control sigue siendo una condición de corte.

Los dominios de tiendas existentes usan la reserva global de la migración 198,
bajo permiso y vínculo Standard activo. La reserva se confirma antes del cambio
operativo. Una reserva puede quedar pendiente tras un conflicto DynamoDB y admite
reintentos del mismo propietario. La solicitud modifica solo tiendas DRAFT,
con versión explícita, y comienza el aprovisionamiento en DNS_PENDING. La
integración del reconciliador de DNS/certificados/hosting con esta proyección
continúa pendiente de certificación antes de activar nuevos dominios.


### Fuente fiscal acordada

El perfil fiscal oficial permanece en Uonify. El adaptador Standard consulta
company_fiscal_profile_read y utiliza company_fiscal_profile_update para editarlo.
La proyección de empresa importada en DynamoDB conserva sus campos originales.
La identidad y la auditoría fiscal se validan mediante el servicio canónico.

El guardado de tienda conserva un recibo de petición en DynamoDB para reconocer
reintentos de la misma versión y contenido. Un reintento que detecta un cambio
fiscal o una versión posterior exige refrescar antes de volver a guardar.
Las transacciones PostgreSQL y DynamoDB tienen confirmaciones independientes.
Una interrupción en la confirmación SQL después del guardado DynamoDB exige
refrescar y volver a enviar los datos fiscales. La interfaz debe validar este
caso durante la aceptación desplegada.
