# Acceso central con Cognito

## Estado activo en DEV — 11 de diciembre de 2026

El backend incluye el acceso central desde Platform `c83920f8`. La migración 156
está aplicada. Se conservó el despliegue posterior validado `48791217993`, commit
`aa7d086c`, sin volver a una imagen anterior. Imagen API comprobada al activar:
`sha256:b56d7520d94337770a4678e0984f5f182da379a6d4f36e58571af9c6f256ea1d`.

El cliente Cognito existente `56psiha6rtmsu8qklace85k8m0` admite Google y COGNITO,
scope profile, lectura/escritura de name y el callback central
`https://ai-dev.uonify.com/api/auth/cognito/callback`. Se conservaron sus demás
ajustes y URLs. Google conserva el cliente OAuth anterior y el mapeo de email,
email_verified y name; no se copió ni cambió su secreto.

`/uonify/dev/run/login-provider` contiene `cognito_google` (SecureString, versión 1).
Se sincronizó con el cargador existente y se reinició solamente la API. SSM
`38909c37-b880-40a7-acaf-4a61eef3f57f` confirmó salud OK, proveedores google/email,
correo en modo redirect, One Tap apagado y ambas rutas con callback central y
PKCE S256. La comprobación posterior `733e204a-a837-4d4a-8087-fcaec8248b09`
confirmó la configuración persistente y cero vinculaciones inciertas.

Cognito aceptó ambas autorizaciones: Google respondió 302 hacia accounts.google.com
y COGNITO hacia su formulario /login, sin redirect_mismatch. La prueba interactiva
con las credenciales del propietario sigue siendo distinta de estas comprobaciones:
cerrar sesión, entrar con Google, comprobar Ecommerce y repetir con correo.

## Responsabilidades y seguridad

La entrada ofrece «Continuar con Google» e «Iniciar con correo». Ambas usan el
mismo cliente Cognito. La contraseña se introduce en Cognito. El backend valida
state, cookie de navegador, nonce, PKCE, firma, emisor, audiencia y sujetos. Los
tokens permanecen en el servidor; la web recibe una cookie de sesión HttpOnly y
Secure en HTTPS. La API sigue autorizando cada operación y contexto.

`auth_identities(issuer, subject, user_id)` identifica al usuario y sobrevive al
cierre de sesión y a la revocación de credenciales ERP. Nunca se fusionan cuentas
por correo. La identidad Google opcional procede de claims firmados; una cuenta
nativa puede autorizar su primera cuenta Google para Drive o Cloud sin sustituir
su identidad de acceso. Un vínculo incompatible rechaza el acceso.

El snapshot de espacio y empresa no concede permisos. Se conserva su selección
en la interfaz y el servidor revalida el contexto mediante las APIs del ERP.

## Rutas vigentes

- `GET /api/auth/config`: métodos disponibles, emailMode y One Tap. Desde el 12-12-2026, por
  decisión del propietario, solo publica `google`: la ventana de acceso ya no ofrece el correo.
- `POST /api/auth/google/start` y `GET /api/auth/google/entrar`: Google por Cognito
  en modo central; se mantienen las comprobaciones de origen y navegación.
- `GET /api/auth/email/entrar`: formulario nativo de Cognito.
- `GET /api/auth/cognito/callback`: intercambio y validación de ambos métodos.
- `GET /api/auth/session`: identidad y estado de la sesión.
- `POST /api/auth/logout`: cuerpo `{"scope":"this"|"all"}` (la web pregunta). «this» cierra solo
  este navegador; «all», todos. Las credenciales ERP se borran y el refresh se revoca
  cuando no queda ninguna sesión abierta. Sin cuerpo: solo este navegador.
- `GET /api/auth/cognito/logout`: puente de retorno fijo, protegido por cookie
  cifrada de corta duración. Sin prueba válida vuelve al origen, sin redirección
  arbitraria.
- `GET /api/connections/erp` y `POST /api/connections/erp/selection`: estado y
  selección de contexto. Los controles manuales start/delete rechazan el modo
  central y se conservan para compatibilidad del modo anterior.

## Limpieza del piloto — validada localmente

Se retiran las rutas, el callback, la admisión y los cuatro módulos de ejecución
de la vinculación explícita anterior. Se retiran sus dos suites de pruebas y las
funciones frontend de conectar/desconectar ERP sin consumidores. La tarjeta de
vinculación y su prueba ya se habían eliminado al publicar la entrada central.

Se conservan las migraciones 154, 155 y 156 y sus datos. El registro
`erp_identity_link_attempts` sigue siendo historial privado y se elimina con la
baja de su usuario. Los estados applying/uncertain siguen bloqueando la baja:
una limpieza de código no resuelve ni borra resultados administrativos inciertos.
Antes de desplegar esta retirada en otro entorno, comprobar que no quedan estados
applying/uncertain. Si los hay, reconciliarlos con el procedimiento anterior antes
de retirar su ejecutor; no cambiar el estado ni borrar el historial a ciegas.
`test_identity_link_history.py` conserva esta cobertura y comprueba que las rutas
retiradas responden 404 sin modificar el historial.

Esta limpieza local no modifica por sí misma AWS, el firmador del host ni sus
pruebas de Infrastructure. Esos componentes siguen desplegados y mantienen
operaciones administrativas distintas del login.

## Configuración y reversión

El fichero privado `login-provider` acepta google o cognito_google. Un
`UONIFY_LOGIN_PROVIDER` explícito tiene precedencia. La sesión de Uonify es
deslizante en ambos modos (11-12-2026, petición del propietario): caduca tras 30
días sin volver y, como tope, al año de iniciarse; cada `GET /api/auth/session`
la renueva sin cambiar el valor de la cookie. Ya no se recorta a doce horas: la
credencial del ERP sigue su propio ciclo de refresh en `mastererp_store`.

El valor google recupera la entrada Google anterior para una reversión operativa,
pero deshabilita el acceso nativo por correo: no es transparente para usuarios
creados solo con correo. No restaura el flujo de vinculación retirado. No borrar
identidades, usuarios, permisos ni migraciones como parte de una reversión.

No crear otro pool o app client para esta transición. Los validadores y API Gateway
dependen del client_id actual. No sustituir la plantilla de identidad por una copia
antigua sin reconciliar su configuración real. Los secretos Google siguen en el
mecanismo privado existente; nunca se publican en Git ni en la documentación.

## Validación

La limpieza pasó 52 pruebas de autenticación e historial contra PostgreSQL
desechable y 17 pruebas de recuperación/contexto/Ecommerce del frontend.
TypeScript, lint, límite de líneas, contrato de acciones y git diff --check
terminaron correctamente. El validador general de estructura mantiene avisos
locales anteriores de node_modules y carpetas de módulos; esta limpieza no
modifica esas rutas.

Antes de esta limpieza pasaron 78 pruebas locales de autenticación y 2.538 del
frontend, además de lint, TypeScript y build. Las CI originales de acceso central
fueron `48695238034` (web) y `48695238260` (backend). La primera publicación conjunta
se paró por la guarda de copias 02:00–04:00 UTC; los despliegues posteriores ya
aplicaron el código y la migración.

Para validar la retirada del piloto, desde la raíz de Platform:

```sh
bash backend/modules/0-uonify/0.2-app/tools/auth_qa_local.sh
git diff --check
```

El script usa PostgreSQL desechable, migraciones locales y proveedores ficticios.
Monta el código en lectura y retira sus recursos temporales; no modifica DEV.

Desde `frontend/modules/0-uonify/0.2-app`:

```sh
npm run typecheck
npm run lint
npm run test -- src/modules/erp/__tests__/ConnectionRecovery.test.tsx src/modules/erp/__tests__/RealData.test.tsx src/modules/ecommerce/OrdersWorkspace.test.tsx
```

El harness de imagen mantiene la lista explícita de pruebas de autenticación,
incluyendo el historial de vinculación. Nunca ejecutar pytest dentro de la API
que sirve DEV. Las pruebas de software no sustituyen la entrada interactiva real.
