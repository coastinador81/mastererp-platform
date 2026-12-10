# Login Google unificado con Cognito

Estado 10-12-2026: preparado, desactivado por defecto, sin despliegue ni pruebas
funcionales ejecutadas. No se ha vinculado ningún usuario en AWS.

## Propiedad y garantías

Platform conserva login, cookie y sesión Uonify. Cognito autentica y MasterERP
reautoriza membresías, empresas y cada operación. `app/cognito_login.py` reutiliza
los validadores JWT y el almacén ERP. No hay tablas paralelas de usuarios,
tokens en el navegador, IAM administrativo en runtime ni unión por email.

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
   solo con el commit y las seis líneas reales del paquete que incluya 154. La nueva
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
   ni automatiza `AdminLinkProviderForUser`.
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
npm run test -- src/modules/auth/__tests__/federatedAuthUrl.test.ts src/modules/auth/__tests__/model.test.ts src/modules/auth/__tests__/integrated-identity.test.tsx src/modules/erp/__tests__/ConnectionRecovery.test.tsx src/modules/erp/__tests__/RealData.test.tsx src/modules/ecommerce/OrdersWorkspace.test.tsx
npm run build
```

Pasar además los validadores de estructura de ambos repositorios y `git diff --check`.
Hasta ejecutar esos pasos no se acredita regresión, seguridad funcional ni DEV.

## Reversión

Restablecer `UONIFY_LOGIN_PROVIDER=google` conserva usuarios y login anterior.
Cerrar controladamente las sesiones federadas durante el cambio. No deshacer vínculos
Cognito ni borrar usuarios, conexiones o índice como parte de la reversión de código.
Se mantiene la recuperación transitoria de Ecommerce mientras dure la migración.
