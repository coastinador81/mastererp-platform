# Acceso central con Cognito

## Activo en DEV — 11 de diciembre de 2026

El backend y la migración 156 se publicaron mediante despliegues posteriores que
incluyen `c83920f8`. Se conserva el último despliegue validado `48791217993`, commit
`aa7d086c`, sin volver a una imagen anterior. Imagen API activa:
`sha256:b56d7520d94337770a4678e0984f5f182da379a6d4f36e58571af9c6f256ea1d`.

Se habilitó Google en el cliente existente `56psiha6rtmsu8qklace85k8m0` del pool
DEV, conservando sus otros ajustes y URLs. Se añadieron scope `profile`, lectura y
escritura de `name` y callback `https://ai-dev.uonify.com/api/auth/cognito/callback`.
El proveedor Google conserva el cliente OAuth anterior y el mapeo de email,
email_verified y name; no se copió ni cambió su secreto.

`/uonify/dev/run/login-provider` está en `cognito_google` (SecureString, versión 1).
Se sincronizó con el cargador existente y se reinició solamente la API. El comando
SSM `38909c37-b880-40a7-acaf-4a61eef3f57f` terminó correctamente: salud OK,
proveedores `google,email`, correo en modo redirect, One Tap apagado y las dos
rutas de autorización verificadas con callback central y PKCE S256. Antes de
activar se comprobó la migración 156 aplicada y cero vinculaciones inciertas.
No se modificaron cuentas, empresas, permisos ni las credenciales de Drive.

Falta la prueba interactiva del propietario: cerrar sesión, entrar con Google y
comprobar su espacio; repetir con correo. Estas verificaciones requieren sus
credenciales y no se sustituyen por las comprobaciones de rutas anteriores.

## Historial: validación y parada por copias del 10 de diciembre

Evidencia del 10-12-2026 (Caracas): commit Platform `c83920f8`, migraciones
Database `70edaecd`. Pasaron 78 pruebas locales de autenticación, 2.538 pruebas
del frontend, lint, TypeScript, build y prerender. Las CI web `48695238034` y
backend `48695238260` terminaron correctamente. El frontend se publicó mediante
`48695238238`: ya no contiene la tarjeta «Acceso unificado».

La publicación conjunta `48695238134` se detuvo **antes de cambiar servicios** por
la guarda de copias nocturnas de Infrastructure: no desplegar entre 02:00 y 04:00
UTC. El backend sigue con la imagen anterior y la base con la migración 155.
El paquete 156 está publicado y fijado, pero no aplicado en el host. Cognito
continúa sin Google habilitado en el cliente; el modo global continúa apagado.

Después de las 04:00 UTC del 11-12-2026 (00:00 de Caracas), reintentar el job
fallido conservando su commit y sus comprobaciones:

```sh
gh run rerun 48695238134 --repo eticayservicios/mastererp-platform --failed
```

El digest validado es
`sha256:8dd2fc7953a12672deb8802e758c19dfed6bb3efa41e715081e070f9b51e8943`.
Solo después de desplegarlo: conservar toda la configuración del cliente actual,
añadir Google, scope profile, lectura/escritura de name y el callback central;
activar el fichero privado `login-provider` y reiniciar solo la API. Verificar
configuración, salud y ambos accesos reales. No saltarse la guarda de copias.

## Google y correo

La entrada pública ofrece «Continuar con Google» y «Iniciar con correo». Ambas
usan el mismo cliente Cognito y `/api/auth/cognito/callback`, con state, nonce y
PKCE. La contraseña se introduce en Cognito. Se retiran de la interfaz las tarjetas
de vinculación y los controles para conectar o desconectar MasterERP. Se conserva
la selección de espacio y empresa; cada API sigue autorizando las operaciones.

La migración 156 añade `auth_identities(issuer, subject, user_id)` y conserva los
vínculos existentes. La identidad de acceso sobrevive al cierre de sesión y a la
revocación de credenciales. Google es opcional para las cuentas que entran con
correo; su autorización para Drive o Cloud sigue siendo independiente. Nunca se
fusionan cuentas por correo. Un conflicto de identidad rechaza el acceso.

El paquete 156 está publicado, fijado y aplicado. El fichero privado
`login-provider` con valor `cognito_google` activa ambos métodos para todos los
nuevos accesos. El valor `google` vuelve al acceso Google anterior para una
reversión operativa, pero deshabilita el acceso nativo por correo: no constituye
una reversión transparente para usuarios creados únicamente con correo.

El cierre de sesión elimina sesiones y credenciales, revoca el refresh y pasa por
un puente local de un solo propósito hacia el logout de Cognito. No admite URLs
de retorno proporcionadas por el cliente. No elimina identidades ni empresas.

Las secciones siguientes documentan la implementación histórica de vinculación,
no la experiencia pública objetivo. En modo central sus rutas quedan deshabilitadas.

## Historial de la transición

Estado 10-12-2026: base de login publicada. Vinculación explícita preparada en el
árbol de trabajo, pendiente de pruebas y publicación. No se ha vinculado ningún
usuario en AWS desde esta implementación. No activar el login global.

## Vinculación explícita — incremento actual

La tarjeta «Acceso unificado» solo se muestra a cuentas admitidas por el servidor.
Reutiliza GoogleProvider, sesión Uonify, validadores JWT, conexión ERP, cliente HTTP
y componentes visuales existentes. Se conservan `users.id`, Google subject,
conversaciones y permisos. El destino es el usuario nativo original de Cognito.

1. Un intento de diez minutos queda ligado a la sesión y a una cookie HttpOnly,
   Secure en HTTPS. Google y Cognito tienen state, nonce y PKCE distintos, de un uso.
2. Google debe acreditar la misma identidad Google de Uonify, nunca solo el correo.
3. Se cierra el SSO Hosted UI y se vuelve al acceso nativo. La interfaz clásica no
   garantiza autenticación reciente con `prompt=login` solo. La sesión Uonify sigue
   abierta; el cierre del SSO afecta al navegador de otras aplicaciones del pool.
4. Se validan los tokens y `auth_time`, coincidencia de sujetos y acceso al directorio
   ERP. Una conexión existente debe conservar su sub. Esta prueba también conecta o
   renueva ERP mediante el almacén habitual, en una transacción. Cancelar después la
   vinculación Google no deshace la conexión ERP que se acaba de autorizar.
5. Se muestran las dos cuentas. Solo «Confirmar vinculación» permite consultar y
   ejecutar AdminLinkProviderForUser, fuera de la transacción SQL. El cliente envía
   únicamente el identificador opaco del intento, no subjects ni destino Cognito.
6. Se lee antes de escribir. Un perfil Google separado o un destino incompatible
   se rechazan sin borrar, fusionar ni conceder permisos. Un timeout queda pendiente
   de reconciliación. Un lease evita confirmaciones simultáneas normales; después
   de caducar la prueba solo se permite comprobar un resultado anterior.

Aplicando/pendiente bloquea otro intento y la baja de cuenta hasta conciliar. La
migración nueva 155 guarda pruebas privadas, no contraseñas, códigos OAuth ni tokens
ID/access/refresh. El verificador PKCE se cifra y se limpia al cerrar cada etapa.
El registro se elimina con la baja de cuenta. La 154 publicada no se modifica.

Si se pierde la sesión de origen o caduca una prueba con resultado incierto que
no se puede confirmar por lectura, debe intervenir el operador para reconciliar
el estado real. No borrar el registro ni liberar el bloqueo a ciegas. La recuperación
administrativa de esos casos no tiene una interfaz automatizada en esta entrega.

### Piloto y permisos pendientes de configurar

El piloto está vacío por defecto. Se carga al arrancar desde el fichero privado
`identity-linking-pilot-users.json`, con formato `{"userIds":["UUID válido"]}`,
en el mismo directorio que las otras listas piloto. No subir sus UUID reales a Git.
Esta lista habilita **vinculación**, no el login federado global. Mantener
`UONIFY_LOGIN_PROVIDER=google`. Conciliar pendientes antes de retirar admisiones.

El adaptador se construye al confirmar y usa el socket existente del firmador del
host (`MASTERERP_CONTROL_SOCKET`), no credenciales AWS dentro de Docker. El rol del
host necesita estas acciones limitadas al pool DEV; este fragmento es para revisión:

```json
{
  "Version":"2012-10-17",
  "Statement":[{
    "Effect":"Allow",
    "Action":["cognito-idp:AdminGetUser","cognito-idp:AdminLinkProviderForUser"],
    "Resource":"arn:aws:cognito-idp:us-west-1:277352717693:userpool/us-west-1_oCn3VipDO"
  }]
}
```

Diagnóstico del operador: el rol del host permite AdminGetUser, pero deniega
AdminLinkProviderForUser. La API no tiene credenciales AWS y el salto IMDSv2 está en
1. Se prepara la integración con el firmador existente, manteniendo esos límites.
No ampliar roles CI ni inyectar claves de administrador ni credenciales del host.
El firmador admite solo lectura y vinculación Google en el pool fijo, sin devolver
credenciales ni firmar destinos arbitrarios. También exige admisión en el mismo
fichero piloto privado del host; no se ha habilitado ninguna cuenta.

Las pruebas OAuth, el destino y el consentimiento se verifican en Platform; IAM y
el firmador no acreditan por sí solos el control de las dos cuentas. El socket es
una frontera de transporte/credenciales, no una validación independiente de esas
pruebas frente a una API comprometida. El lease se amplía a 180 segundos para
cubrir las lecturas y la escritura secuenciales por el transporte del host.

Infrastructure prepara cambios en `host/control/owner-access-iam.yaml`, el firmador
existente y la validación de listas piloto del cargador SSM. Pendiente de pruebas,
publicación, change set IAM revisado y actualización del servicio del firmador.
Después se publica la nueva imagen Platform. El despliegue de imagen no actualiza
el servicio systemd del firmador: son pasos distintos. La migración 155 no cambia.

### URLs necesarias antes del piloto

El operador ha comunicado que añadió Google y sus URLs en Google Cloud. Conservar
las anteriores y verificar también en el cliente Cognito del mismo pool:

- CallbackURLs: `https://ai-dev.uonify.com/api/auth/mastererp/callback` y
  `https://ai-dev.uonify.com/api/auth/google/callback`.
- LogoutURLs: `https://ai-dev.uonify.com/` y, **necesaria para la prueba nativa**,
  `https://ai-dev.uonify.com/api/auth/mastererp/link-native`.
- Google Cloud: callback directo de ai-dev y
  `https://mastererp-dev-uonify-277352717693.auth.us-west-1.amazoncognito.com/oauth2/idpresponse`.

La vinculación usa COGNITO. Google puede seguir fuera de los proveedores habilitados
del app client hasta preparar los vínculos. No iniciar un primer login federado
Google antes de vincular al usuario nativo.

### Orden de publicación de este incremento

1. Ejecutar la QA local con migraciones locales hasta 155 y las nuevas pruebas.
2. Publicar Database 155 por su puente y obtener el commit y huellas reales.
3. Actualizar `migrations.lock` de Platform con ese paquete, sin inventar hashes.
   Mientras siga en 154, esta entrega no está lista para CI/publicación de imagen.
4. Publicar Platform con el piloto vacío y Google directo. Revisar IAM y URLs.
5. Admitir una cuenta de prueba: Google, login nativo, confirmación; comprobar que
   siguen iguales el sub nativo, usuario Uonify, chats y conexiones. Probar Google
   distinta, ERP distinto, falta de membresía, replay y timeout.
6. Ensayar el login federado en entorno aislado. Su admisión por usuario y logout
   Hosted UI completo siguen pendientes antes de activarlo en el host compartido.

Las 41 pruebas backend anteriores corresponden a la base publicada. Las nuevas
`test_identity_linking.py`, `test_identity_link_authority.py` y
`IdentityLinkCard.test.tsx` están preparadas, no ejecutadas. El script local y el
harness CI incluyen las nuevas pruebas backend; el SDK se simula, sin AWS real.

Lo siguiente conserva contexto del incremento inicial; el orden anterior sustituye
su antiguo procedimiento manual de vinculación.

## Revisión recibida el 10-12-2026 — sin activar

El incremento inicial está publicado en Platform `a80add7`, incluido en `31d82311`.
La revisión anterior que no encontraba el código no corresponde a ese incremento.
La base pasó 39 pruebas frontend y 33 backend; los ajustes de esta sección son
posteriores y requieren volver a ejecutar las pruebas antes de publicar.

Ajustes preparados: cookies Secure desde `UONIFY_ORIGIN` HTTPS (también al borrar),
renovación serializada por usuario con advisory lock PostgreSQL y relectura de la
credencial después del bloqueo, y conversión de `unique_violation` a conflicto
tipado con rollback. El nginx existente ya añade Secure: el cambio del backend
elimina esa dependencia, no acredita una exposición previa de cookies en DEV.
Solo el flujo federado solicita además `profile`, sin cambiar el Google directo.

Bloqueos de activación que siguen abiertos:

- El flujo servidor de doble prueba está preparado arriba y falta ejecutarlo.
  No activar una Lambda de autovinculación.
- `AdminLinkProviderForUser` debe ocurrir fuera de la transacción local, de forma
  idempotente y antes del primer login federado. Hay que mantener el sujeto del
  usuario ERP nativo; si ya existe un perfil Google separado, detener ese caso.
  El código rechaza sujetos incompatibles y nunca los sobrescribe.
- Los usuarios sin ERP conservan el onboarding de Uonify y no reciben acceso ni
  membresía. El caso necesita prueba real y una decisión explícita de admisión
  antes del piloto compartido; autenticarse no provisiona una empresa.
- El selector sigue siendo global. Falta una admisión piloto por usuario ligada
  a una identidad verificada; no confiar en parámetros del navegador ni activar
  globalmente para ensayar dos cuentas.
- Mantener el app client. Añadir Google, `profile`, lectura de `name` y permisos
  de atributos compatibles con el mapeo, preservando los scopes existentes.
  Añadir los dos callbacks y logout de ai-dev, sin retirar los anteriores.
- Falta completar el logout del navegador a través del endpoint de Cognito y
  probar selector/cambio de cuenta. El borrado de sesiones y la revocación local
  existentes no equivalen al cierre de la sesión Hosted UI. Revisar también
  desconexión ERP, revocación tras baja y cachés de los demás workers.
- Las nuevas sesiones federadas son de doce horas; las heredadas de siete días
  requieren transición controlada. No ampliar refresh a treinta días por defecto.

La migración 154 está publicada y no se edita. `Database.migrate()` ejecuta SQL
en una transacción, donde `CREATE INDEX CONCURRENTLY` no es válido. Antes de aplicar
en DEV, comprobar si el índice ya existe, duplicados y tamaño. Si se necesita
construcción concurrente, preparar una operación aparte fuera de transacción;
no recrear un índice existente ni borrar datos para conseguir unicidad.

## Implementación inicial

Platform conserva login, cookie y sesión Uonify. Cognito autentica y MasterERP
reautoriza membresías, empresas y cada operación. `app/cognito_login.py` reutiliza
los validadores JWT y el almacén ERP. No hay tablas paralelas de usuarios,
tokens en el navegador ni unión por email. El incremento de vinculación requiere
los permisos administrativos de runtime detallados arriba, aún no aplicados.

Se conservan `users.id` y `google_subject`. La identidad Google procede del claim
`identities` firmado por Cognito, con un único vínculo Google inequívoco. Se
validan firma, emisor, destinatario, caducidad, nonce, tipo, scope y coincidencia
del sujeto entre tokens. Los intentos existentes comprueban navegador, state,
PKCE y un solo uso. Cambiar de proveedor durante un intento lo invalida.

Un vínculo ERP incompatible o ya asociado a otra cuenta se rechaza sin reemplazarlo.
Sesión y credencial se guardan en una transacción; el refresh se cifra con la clave
existente. Un usuario nuevo conserva el onboarding y no recibe membresías por entrar.
Una cuenta con eliminación solicitada no puede entrar por este nuevo flujo.

La selección inicial reutiliza `resolve_context`. Las APIs mantienen su autorización.
Los fallos temporales del directorio no se presentan como ausencia de empresas.
Un 401 de esa lectura fuerza una renovación y una sola repetición. Si el token nuevo
también es rechazado, se informa indisponibilidad sin invalidar el refresh.
`invalid_grant` sí exige autorización. No se repiten escrituras automáticamente.

Database 154 añade unicidad e índice por `(issuer,cognito_sub)` en `erp_connections`.
Los bloqueos transaccionales protegen las carreras de login y OAuth manual; el índice
protege también ante otros escritores. Si hay duplicados existentes, la migración
falla sin fusionar ni borrar datos. No cambia permisos de negocio.

## Sesiones y transición

Por defecto continúa `UONIFY_LOGIN_PROVIDER=google`. `cognito_google` activa el flujo
federado en todo el proceso; no hay lista piloto por usuario. No activarlo en el host
compartido sin preparar antes los vínculos de sus usuarios. El botón y contrato público
siguen siendo Google. Las nuevas sesiones federadas duran como máximo doce horas,
por debajo del día de refresh observado en DEV; al cambiar Cognito hay que alinear
esta política. Desplegar no cambia las sesiones heredadas: se requiere cerrarlas
de forma controlada durante la transición.

La credencial ERP es por usuario. En modo federado, logout cierra todas sus sesiones
Uonify, elimina la credencial ERP e intenta revocarla después de confirmar el borrado.
Un fallo de Cognito no reabre el acceso local. No revoca Drive ni Cloud y no cierra
globalmente Google ni otras aplicaciones Cognito.

## Orden de activación por el operador

1. Revisar diffs de ambos repositorios y probar Google directo en entorno desechable.
2. Contar grupos duplicados de `(issuer,cognito_sub)` en la base Uonify. Si existen,
   investigar sin borrarlos. Medir bloqueo y duración del índice en copia desechable.
3. Publicar Database con el puente habitual. Actualizar `migrations.lock` de Platform
   solo con el commit y las seis líneas reales del paquete que incluya 155. La nueva
   prueba de unicidad exige esa migración; no fabricar hashes ni ejecutar pytest en DEV.
4. Preparar el change set del propietario de identidad: Google, proveedores y scopes
   existentes, callbacks `/api/auth/google/callback` y `/api/auth/mastererp/callback`
   del origen real y URLs de salida. Google OAuth debe admitir el `/oauth2/idpresponse`
   del dominio Cognito. Conservar callbacks y consentimientos de Drive y Cloud.
5. Acreditar por cuenta piloto el usuario Uonify, Google subject y usuario Cognito
   original. Revisar la procedencia del vínculo OAuth existente; el email no es prueba.
   Comprobar que Google no haya creado un perfil Cognito separado.
6. Vincular Google al usuario Cognito existente mediante la operación administrativa
   oficial, tras revisar el destino exacto. Si hay perfiles separados, detener ese caso:
   no borrar perfiles ni trasladar permisos automáticamente. Esta entrega no ejecuta
   esa operación en AWS; el incremento actual sí prepara su ejecución tras la
   doble prueba y confirmación explícita, con el piloto desactivado.
7. En entorno piloto aislado, probar ambas empresas, conservación de IDs, chats y
   conexiones, entrada a Ecommerce, permisos, cambio de cuenta, caducidad y logout.
8. Preparar el resto de cuentas antes de cambiar el modo en el host compartido.

No crear otro app client sin alinear API Gateway y validadores: comprueban `client_id`.
No sustituir la plantilla activa con la local sin reconciliar drift. No subir secretos
Google a Git ni al chat. Infrastructure no se ha modificado en esta entrega.

## Validación preparada

Diagnóstico local previo a publicación: `bash tools/auth_qa_local.sh`, desde esta
carpeta, reutiliza las imágenes locales Python/SAM y PostgreSQL y el volumen de
dependencias de la sesión. Ejecuta solo las pruebas de autenticación con el código
y migraciones locales, montados en lectura. Genera credenciales ficticias, crea
una red interna sin puertos publicados y retira sus recursos temporales al salir.
No modifica `migrations.lock`, no ejecuta Git/AWS y no certifica la imagen de release.
El script lo ejecuta el operador; no se ha ejecutado al prepararlo.

Backend: `test_cognito_login.py`, `test_erp_recovery.py`, `test_mastererp_connection.py`
y `test_auth_entrar.py`. Incluyen vínculo incompatible, no unión por correo, unicidad
SQL, claims inválidos, callback de otro navegador, replay, renovación y logout.
Están incorporados a la lista del harness `ci/pruebas_imagen.sh`, que utiliza
PostgreSQL desechable. No ejecutar pytest dentro del contenedor que sirve DEV.

Frontend, desde `frontend/modules/0-uonify/0.2-app`, por el operador:

```bash
npm run typecheck
npm run test -- src/modules/erp/__tests__/IdentityLinkCard.test.tsx src/modules/auth/__tests__/federatedAuthUrl.test.ts src/modules/auth/__tests__/model.test.ts src/modules/auth/__tests__/integrated-identity.test.tsx src/modules/erp/__tests__/ConnectionRecovery.test.tsx src/modules/erp/__tests__/RealData.test.tsx src/modules/ecommerce/OrdersWorkspace.test.tsx
npm run build
```

Pasar además los validadores de estructura de ambos repositorios y `git diff --check`.
Hasta ejecutar esos pasos no se acredita regresión, seguridad funcional ni DEV.

## Reversión

Restablecer `UONIFY_LOGIN_PROVIDER=google` conserva usuarios y login anterior.
Cerrar controladamente las sesiones federadas durante el cambio. No deshacer vínculos
Cognito ni borrar usuarios, conexiones o índice como parte de la reversión de código.
Se mantiene la recuperación transitoria de Ecommerce mientras dure la migración.
