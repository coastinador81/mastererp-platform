# Aplicación Uonify

Antes de trabajar aquí, leer el [README de 0-uonify](../README.md): sus Reglas comunes y sus reglas de backend valen para esta carpeta y aquí no se repiten.

Objetivo específico: el backend de la app de Uonify que se sirve en https://dev.uonify.com (API y workers).

Responsabilidad: Uony (chat y voz), Estudio y postproducción ArtCraft, producto (ficha, materiales y GPSR), conexiones (Drive, Google Cloud y Amazon), cuenta y cobro, alta y consola de administración.
Estado: `app/` es el de la api que corre en DEV (`erp-20261110c`: la copia de `7608ad5`, PR #7 del 08-11-2026, más los 19 ficheros del ERP que esa imagen recibió el 10-11), sin `.pyc`; `tests/` es el de `devorigin-20261107` más 5 pruebas del ERP que ninguna imagen lleva. REA lo coteja fichero a fichero en F1.7. Desde F1.5a, la CI (`uonify-backend-ci.yml`) construye y prueba la imagen desde git en cada PR y cada push a `dev`; desde F1.5b, en cada push a `dev` con todo en verde la sube a ECR como `git-<sha>`. Desplegarla es F1.8. Falta la línea CONV.

## Contrato y estado de esta capa

Código: 0.2. Nombre/ruta: `0-uonify/0.2-app`. Propietario funcional: Uonify, cuyas decisiones toma el dueño (Product Owner). Propietario de los datos: Uonify, en su PostgreSQL propio de DEV (D6).

Capa: backend. Gemelas: `frontend/modules/0-uonify/0.2-app` (web), infrastructure `modules/0-uonify/0.2-app` (host, compose y borde de DEV) y database `modules/0-uonify/0.2-app/migrations` (D4).

Dependencias: PostgreSQL 17 y Redis 7.4 propios; Google (inicio de sesión OIDC, Drive, Google Cloud y Vertex AI); Stripe en modo de pruebas; Amazon SP-API (sin credenciales en DEV); Mailpit, que retiene el correo de DEV; y ERP · Finanzas de MasterERP en solo lectura, por su API y con el token Cognito del usuario (desde `5c4aaca`, 10-11-2026). Exclusiones: `backend/shared`, la RDS del equipo y cualquier otro recurso del equipo.

APIs/eventos/MCP: HTTP bajo `https://dev.uonify.com/api/*` y voz por WebSocket en `/api/uony/live`, detrás de CloudFront y del nginx de la EC2. Sin OpenAPI público (`app/main.py:72`), eventos ni MCP.

Estado verificable (08-11-2026, histórico): `app/` (455 ficheros .py), `tests/` (251), `tools/` (2) y `requirements.lock` (73 dependencias) coincidían fichero a fichero con el `/app` de la imagen de ECR `uonify-dev/api@sha256:7e3743d0cbc9…` (etiqueta `devorigin-20261107`; en local, `uonify-dev-api:devorigin-20261107`), sin cachés de Python; `uonify-dev/clips` lleva el mismo `/app`. Hoy (21-11-2026, `741e221`): `app/` 466, `tests/` 256, `tools/` 2 y 73 dependencias; respecto a `7608ad5`, 11 módulos nuevos y 8 cambiados en `app/` y 5 pruebas nuevas, todo del ERP.

Validaciones: ver «Comprobaciones de esta carpeta».

## Qué hay

- `app/`: API FastAPI y workers, en módulos planos, sin subcarpetas.
- `tests/`: pruebas pytest. `tools/`: dos sondas de QA (carga de la cola de conversación y recuperación de materiales) sobre un esquema desechable. `qa04_product_recovery_probe.py` no comprueba el destino: solo contra un PostgreSQL desechable.
- `requirements.lock`: las versiones fijadas de la imagen.
- `Dockerfile` y `.dockerignore`: la imagen de la API y los workers (sección «CI del backend»).
- `migrations.lock`: el paquete de migraciones del puente de database que lleva la imagen.
- `ci/`: los scripts y las pruebas de la CI del backend; no entran en la imagen.
- `lambdas/uonify-dev-montaje/`: el motor de montaje FilmCraft para Lambda (F2), con su propia imagen y su propia CI; no entra en la imagen de la API (sección «Motor de montaje»).
- Sin `migrations/`: viven en database (D4) y la imagen las toma del puente, fijadas en `migrations.lock`.
- La copia sale del `/app` de la imagen, nunca de un árbol local; los 272 `.pyc` que trae la imagen no se versionan.

## Áreas (orientativo: manda el código)

Hasta que su código se separe en 0.2.1, 0.2.2… (ver Reglas comunes, sección 2), cada área es un grupo de prefijos de `app/`.

| Área | Ficheros de `app/` | Rutas |
| --- | --- | --- |
| Uony: cerebro y voz | `uony_*` (93; la voz, `uony_live_*`), `conversation_forms.py`, `connection_tools.py`, `run_conversation_worker.py` | `/api/uony`; voz en `/api/uony/live` |
| Estudio y postproducción ArtCraft | `creative_*` (192), `craft_*`, `run_clips_only_worker.py`, `recover_clip_from_staging_cli.py`, `requeue_failed_internal_step_cli.py` | `/api/uony/threads/{thread_id}/creative-*` y `…/estudio`; `/api/uony/estudio` |
| Producto: ficha, materiales y GPSR | `product_*` (63), `products.py`, `brands.py`, `brand_gpsr_store.py`, `gpsr_capture.py`, `drive_*` (lectores de materiales), `native_blend_reader.py`, `run_material_worker.py` | `/api/products`, `/api/brands`, `/api/uony/product-intakes` |
| Conexiones: Drive, Google Cloud y Amazon | `google_*` (18), `amazon_*` (16), `incident_*`, `blender_*`, `cloud_popup.py`, `run_amazon_gateway.py` | `/api/connections/*`, `/api/product-incidents`, `/api/blender-agent` |
| Cuenta y cobro | `account_*`, `billing_*`, `subscription.py`, `stripe_provider.py`, `access.py` | `/api/billing`, `/api/account/deletion` |
| Alta | `onboarding*`, `auth.py`, `google.py` | `/api/onboarding`, `/api/auth` |
| Consola de administración | `admin_*` | `/api/admin/auth` |
| Común | `main.py`, `run.py`, `settings.py`, `database.py`, `security.py` | `/api/health` |

## Cómo corre hoy en DEV

Docker Compose en la EC2 arm64 de eu-west-1 (stack `uonify-dev-backend`), definido en infrastructure `modules/0-uonify/0.2-app/host/runtime/compose.yaml`. nginx recibe de CloudFront `/api/*` y la voz y los pasa a `api:8000`.

| Servicio | Imagen ECR, fijada por digest | Comando |
| --- | --- | --- |
| `api` | `uonify-dev/api` | `python -m app.run` (uvicorn en el puerto interno 8000) |
| `materials-worker` | `uonify-dev/api` | `python -m app.run_material_worker` |
| `billing-worker` | `uonify-dev/api` | `python -m app.billing_worker` |
| `clips-worker` | `uonify-dev/clips`, con el mismo `/app` | `python -m app.run_clips_only_worker` (perfil `armed`) |
| `conversation-worker` | `uonify-dev/conv`, la línea CONV (ver Pendientes) | `python -m app.run_conversation_worker` |

Junto a ellos corren `db` (PostgreSQL 17), `redis` (7.4.7), `mailpit` y `nginx`. api y workers usan el usuario 1000, raíz de solo lectura y ninguna capacidad: el código solo puede escribir en sus tmpfs, como `/tmp`. Sus logs van a CloudWatch (`/uonify/dev/api` y `/uonify/dev/workers`).

Configuración no secreta por variables de entorno (`UONIFY_ORIGIN`, `UONIFY_SESSION_REDIS_URL`, `UONIFY_TEST_*`, `UONIFY_CREATIVE_OUTPUT_*`…; `PGHOST` vale `db` por defecto). Secretos solo como ficheros de `UONIFY_SECRETS_DIR` (por defecto `/run/uonify`, `app/settings.py:96`), leídos al arrancar; en DEV los escribe `uonify-secrets-sync` desde Parameter Store. Sin `google-oauth.json`, `postgres-password` y `encryption-key` no arranca ningún proceso (`app/settings.py:97` y `:177-178`).

## Versiones fijadas (imagen API)

| Pieza | Versión |
| --- | --- |
| Python | 3.12.15, en Debian 13 «trixie» arm64 (imagen base) |
| FastAPI / Starlette / Uvicorn | 0.141.1 / 1.7.0 / 0.54.0 |
| Pydantic | 2.13.5 |
| google-adk | 2.12.0 |
| google-genai / google-auth | 2.31.0 / 2.61.0 |
| Driver de PostgreSQL | psycopg 3.3.6, con psycopg-binary |
| redis / websockets / httpx | 6.4.0 / 15.0.1 / 0.28.1 |
| pytest | 9.1.1 |
| Paquetes del sistema | tesseract-ocr (eng, spa, fra, deu, ita y por), ghostscript, libcairo2, libseccomp2 y fonts-dejavu-core; en la imagen de la CI, los de snapshot.debian.org a `20261014T212506Z`, la hora de la capa apt de la imagen de DEV |
| Imagen base | `python:3.12-slim@sha256:a6e34c598f24…`, la de las imágenes de DEV |

Las 73 versiones están en `requirements.lock`, un fichero de bloqueo generado: no cuenta para las 500 líneas y no se edita a mano (`docs/DEVELOPMENT_STANDARD.md:5-7`). Subir google-adk o google-genai pasa antes por la revisión técnica Google AI.

## Migraciones (base propia)

- Viven en database `modules/0-uonify/0.2-app/migrations` (D4): 140 ficheros, de `001_identity.sql` a `143_erp_connections.sql`. El puente de database las valida y las publica, y la CI del backend las aplica dos veces en un PostgreSQL desechable; ninguna CI las aplica en DEV y nunca van a la RDS compartida.
- Las aplica nuestro código al arrancar: la API en su `lifespan` (`app/main.py:69`) y cada worker al empezar (por ejemplo, `app/run_conversation_worker.py:27`). `Database.migrate()` (`app/database.py:14-27`) toma un bloqueo consultivo, recorre en orden `migrations/*.sql` junto a `app/` (línea 18) y guarda el sha256 de cada fichero en `schema_migrations`.
- ⚠ Una migración aplicada no se edita nunca: si cambia su sha256, el proceso no arranca («Una migración aplicada ha cambiado», `app/database.py:23-24`). Cada corrección es una migración nueva.
- La siguiente es la 144. Su PR en database se fusiona el mismo día que el PR del código que la usa, y ese PR de platform sube `migrations.lock` al commit de fusión del de database cuando su `publicar` ya está en verde (sección «CI del backend»).
- ⚠ `PGHOST` solo apunta a la base propia (`db` en el compose; `app/settings.py:176`). Contra otra base, el arranque crearía allí todas nuestras tablas, también las de conversaciones, que la base del equipo no admite (database `documentation/onboarding-data-model.md:9`).

## Reglas de esta carpeta

- Fuente única: este repo. Lo que solo existe fuera de git (un árbol local, copias de trabajo) entra por partes, cada una en un PR pequeño y probado por la UI, nunca como base. El `Dockerfile` (F1.5a) entra con la prueba de la CI; su prueba por la UI llega con el primer despliegue de una imagen de la CI (F1.8).
- Hasta que una imagen construida por la CI desde este repo corra en DEV (F1.8 del plan F1), no se fusiona en `dev` ningún cambio de `app/`, `tests/`, `tools/` ni `requirements.lock`, ni migraciones nuevas en database: no se podrían probar por la UI real y git dejaría de ser igual que DEV. El job `comprobaciones` de la CI pone en rojo cualquier cambio así desde su ancla (`741e221`, fijada en el workflow: también lo que entre en `dev` sin un run en verde) y un `migrations.lock` que no fije las 140 migraciones de DEV. Única excepción: quitar la dirección real de `app/admin_set_password.py:6` (Pendientes), que no cambia el comportamiento; la CI solo la admite si el cambio es esa línea y queda exactamente como el ejemplo de `app/admin_setup.py:7`.
- Despliegue solo por digest: DEV corre imágenes de ECR fijadas por `sha256` en `/etc/uonify/compose.env` de la EC2, nunca por etiqueta ni construidas en el host. Tras desplegar, se comprueba el sha256 de los ficheros dentro del contenedor contra el commit.
- ⚠ No se recrea ni se reinicia `api` ni `clips-worker` con un clip de pago en curso. Antes, comprobar en la base que no hay filas `running` en `creative_execution_attempts` ni `reserved` en `creative_generation_attempts`.
- El motor de clips se queda armado (`app/creative_google_dispatch_gate.py:26`): el dinero lo protege la doble puerta, ese interruptor más la confirmación explícita del cliente en cada clip, no apagarlo (dueño, 31-10-2026).
- Gasto en piloto: ADK, voz Live y Estudio se abren por listas de usuarios en `/run/uonify` (`app/settings.py:160-169`), y el Estudio no cotiza ni gasta sin una tarifa vigente de menos de 24 h (`creative-clips-only-rate-snapshots.json`; ver `app/creative_clips_only_rate_snapshots.py`). Listas y tarifa las decide el dueño.
- Revisión técnica Google AI (ver Reglas comunes, sección 9) antes de tocar `uony_adk_*`, `uony_live_*`, `creative_google_*`, `google_*`, `drive_read_tools.py` o las versiones de google-adk y google-genai.
- Contrato de voz con la web: cada valor de `Action` (`app/uony_semantic_decision.py`), salvo `conversation`, que nunca llega como aviso, tiene que estar en `LIVE_WORK_INTENTS` de `frontend/modules/0-uonify/0.2-app/src/modules/workspace/api/liveTransport.ts`. Si falta, el navegador toma el aviso por un error y corta la voz. Por eso, un cambio de `Action` lleva en el mismo PR el cambio de la web y `npm run check:contract` en verde (ver el README de la web). ⚠ Hoy ese check no encuentra el backend en este repo: `scripts/check-live-contract.mjs:8` de la web lo busca en `../../backend/app/`, la ruta del árbol local. Hasta que la web lo corrija, las dos listas se comparan a mano.
- Origen: la API solo arranca con `UONIFY_ORIGIN` igual a `https://dev.uonify.com` o al local `http://127.0.0.1:5173` (`app/settings.py:101-102`). No se añaden orígenes sin decisión del dueño.
- El acceso simple de administración (`UONIFY_ADMIN_DEV_SIMPLE_LOGIN`) solo funciona con origen local (`app/settings.py:202-204`); en DEV no se activa.
- Lo que el backend manda a la interfaz (respuestas de Uony, mensajes y tarjetas) también es «lo que se ve»: cambiarlo necesita la aprobación visual del dueño.
- Uony primero (dueño, 18-10-2026): la conversación con Uony es la vía principal para iniciar, completar y revisar cualquier operación, sobre este mismo backend; un flujo no está terminado sin probar su recorrido conversacional por la UI real.

## Comprobaciones de esta carpeta

Además de la sección 10 de Reglas comunes:

1. La CI del backend en verde (sección «CI del backend»): reglas comunes, congelación, `/app` igual a git, cadena dos veces y humo. Nada se construye ni se prueba en un Mac. Las pruebas de `tests/` aún no son puerta: están desfasadas (Pendientes) y su lista explícita llega en F1.10, para correr en la imagen de la CI.
   - ⚠ Nunca con `docker compose exec` o `run` en la EC2: allí `PGHOST` vale `db`, que es la base de DEV, y `/run/uonify` tiene los secretos reales.
   - Las que usan el fixture `environment` necesitan un PostgreSQL desechable en `PGHOST`, con base y usuario `uonify`, y ficheros de secretos falsos en `UONIFY_SECRETS_DIR`, como el contenedor de pruebas de la CI (`ci/pruebas_imagen.sh`): `tests/conftest.py` crea y borra un esquema `test_<uuid>` por prueba. Nunca contra la base de DEV.
2. Escaneo de secretos: estas coincidencias ya se revisaron el 08-11 y no son secretos: prefijos de tipo de clave en `app/billing_diagnostics.py:40` y `app/stripe_provider.py:57`, y valores falsos en `tests/test_checkout_diagnostics.py` y `tests/test_google_setup_diagnostics.py`. La CI las admite por su lista cerrada, `ci/excepciones-secretos.lst` (fichero, línea y sha256 del texto de la línea). Cualquier otra coincidencia detiene el PR. Correos: `app/admin_set_password.py:6` lleva en su ejemplo de uso una dirección real de una persona (ver Pendientes). Cualquier otra que no sea genérica o de `example.test` detiene el PR.
3. Tras desplegar: digest y sha256 dentro del contenedor, `/api/health` correcto y prueba por la UI real con evidencia.
4. Motor de montaje: «Uonify · motor de montaje» (`uonify-montaje-medida.yml`) en verde (sección «Motor de montaje»).

## CI del backend (`uonify-backend-ci.yml`, F1.5a y F1.5b)

`.github/workflows/uonify-backend-ci.yml` (plan F1, decidido por el dueño y aprobado por Miguel el 20-11-2026) corre con cada PR a `dev` y cada push a `dev` que tocan esta carpeta (salvo este README) o el propio workflow; un PR desde un fork no corre. ⚠ Su nombre forma parte de la confianza de los roles `uonify-dev-gha-lectura` y `uonify-dev-gha-build`: no se renombra. Nada de esta CI corre en local ni despliega (eso es F1.8); en un push a `dev` con todo en verde sube la imagen a ECR (F1.5b, job `imagen`). Primeros runs en verde: PR el 21-11 (44957774437) y push a `dev` el 22-11 (45019541529).

- `comprobaciones` (x64, sin AWS): `ci/comprobaciones.py` aplica las secciones 8 y 10 de Reglas comunes al árbol de HEAD y a cada commit desde la base y desde el ancla del workflow (lo que nunca se sube, binarios, modos que no son 100644, `diff --check`, 500 líneas salvo los `*.lock`, patrones de secreto con la lista cerrada de la sección anterior, correos y mensajes; el cuerpo del PR lo lee del evento, para que no quede impreso en el log), con los atributos de git del árbol vacío (un `.gitattributes` del cambio no lo ciega); la regla de congelación desde el ancla, también para `migrations.lock`; el sha256 de `app/database.py` (el de la réplica de `migrate()` del puente: si cambia uno, el otro cambia el mismo día); y en el workflow, que las expresiones de GitHub solo vayan en valores de `env:`, `if`, `group`, `cancel-in-progress`, `role-session-name`, `path` o `base` y nunca en un `run:`, `permissions: {}` arriba, `id-token` solo en los jobs `migraciones` e `imagen`, ninguna otra escritura y ningún disparador que no sea PR o push a `dev`. Avisa, sin parar, de cada excepción nueva de `ci/excepciones-secretos.lst`, que revisa ciberseguridad antes de fusionar. Después, `ci/probar.py` (con `ci/probar_comprobaciones.py`) prueba todos los scripts de `ci/` con datos sintéticos. Por último, solo la cuenta `uonify` (actor 201381683, también quien relanza): con otra, el run queda en rojo aquí, en un job sin `id-token`.
- `migraciones` (x64, el único job con `id-token`): solo arranca con `comprobaciones` en verde y, como `publicar` en el puente, con la cuenta `uonify`, este repo y un push a `dev` o un PR de este repo. No corre ningún script del repo: lee `commit` y `tarball_sha256` de `migrations.lock` con una regex de bash sobre sus 6 líneas, asume `uonify-dev-gha-lectura` (15 min), exige el ARN `assumed-role/uonify-dev-gha-lectura/*`, lee `migraciones/<commit>.tar.gz` del bucket de artefactos con `--expected-bucket-owner` y `--checksum-mode ENABLED` y exige el sha256 del lock. Sin `s3:ListBucket`, una clave que no existe da 403, como un permiso que falta. Si el rol no se asume, vuelca las claims del token sin imprimirlo. Pasa el paquete al job `imagen` como artefacto de 7 días: un «Re-run failed jobs» repite solo `imagen`, que lo vuelve a bajar; pasado ese plazo, se relanza con «Re-run all jobs».
- `imagen` (arm64): vuelve a comprobar el paquete entero contra el lock de su propio checkout (el artefacto solo transporta) y anota sus 5 líneas recalculadas; monta el contexto desde los objetos de git (`git archive` de `app/`, `tests/`, `tools/` y `requirements.lock`, con `tar.umask` 0022) más las migraciones comprobadas y este `.dockerignore`, y toma el `Dockerfile` también de git, solo en su carpeta. Avisa, sin parar, si cambian la versión de Docker, la de BuildKit o el sha256 de `dockerd` (el runner rota cada 1-2 semanas), y para si el driver no es `docker`; activa el almacén containerd, baja la base y el PostgreSQL de las pruebas por digest con 3 intentos y construye con `docker buildx build --platform linux/arm64 --provenance=false --sbom=false --no-cache`, sin push, con el log del build en la ficha. Después, con `ctr` y el `python3` del runner, nunca con herramientas de la imagen: `ci/imagen.py` exige Id = Digest = sha256 de los bytes del manifiesto, un manifiesto y no un índice, 12 capas con las 4 de la base de DEV delante y la config de arranque de DEV (las 8 `Env`, `Cmd` `python -m app.run`, sin `Entrypoint`, `User` uonify y `WorkingDir` /app); `docker create` (sin arrancar) y `docker export` dan el FsManifiesto de `/app` (`ci/lector_tar.py`), que tiene que ser idéntico al AppManifiesto calculado desde git y el tarball (`ci/esperado_app.py`), y el manifiesto completo de ficheros (`ci/lector_todo.py`); el inventario exige los paquetes del sistema, en site-packages exactamente las 73 distribuciones del lock con su versión, más el pip de la base, y ningún `.pth`, `sitecustomize` ni `usercustomize` fuera de un `RECORD`, y avisa de cada fichero que no cuadra con su `RECORD`. Cada comprobación corre aunque falle la anterior, pero nada de la imagen se ejecuta si `/app` no es git (`ci/pruebas_imagen.sh`): dependencias nativas (con `redis`), los imports de `app.main`, `app.run_material_worker`, `app.billing_worker` y `app.run_clips_only_worker` (los procesos que corren este digest y clips), cadena 001→N dos veces con su propio `Database.migrate()` (tras la 1.ª, `schema_migrations` es el manifiesto del puente y da la huella del lock; tras la 2.ª, ni la tabla ni el catálogo cambian), humo de `python -m app.run` (`ci/sonda_humo.py`) y una prueba negativa del guardia de `migrate()`. Con el perfil de seguridad del `x-backend` del compose de DEV (uid 1000, raíz de solo lectura, sin capacidades, `no-new-privileges`) y el entorno de su `api` (con `UONIFY_SESSION_REDIS_URL` y `FORWARDED_ALLOW_IPS`), salvo secretos reales, listas piloto, Stripe, mailpit y el servidor redis (la caché de sesión no conecta al crearse y falla en blando); secretos falsos generados en el run y el PostgreSQL de DEV por digest, en una red interna sin salida a internet.
- Forma canónica de `/app` (condición 3.b de REA): una línea por entrada, ordenadas por ruta y sin mtime: tipo, modo, `uid:gid`, tamaño, sha256 (o destino de un enlace) y ruta. Ficheros 0644 y carpetas 0755 de `0:0`, sin `.pyc` ni `__pycache__`. El manifiesto completo (`fs-todo.txt`) usa la misma forma para todo el sistema de ficheros, con cada byte raro de una ruta como `%XX`. REA fija por sha256 `ci/lector_tar.py`, `ci/lector_todo.py`, `ci/esperado_app.py` y `ci/imagen.py` y corre sus propias copias, nunca las del commit que sella, contra la imagen que descarga.
- Ficha: el artefacto `uonify-backend-ficha` de cada run (90 días; se baja con el ID del run, `gh run download <run> -n uonify-backend-ficha`) lleva el origen (con el número, autor, head y base del PR y los árboles de git de `0.2-app`, `app/`, `tests/` y `tools/`, que no cambian con el commit de fusión de prueba), las versiones del motor y el sha256 de `dockerd`, el log del build, el manifiesto y la config en bruto, el FsManifiesto y el AppManifiesto con su diff, `fs-todo.txt`, `dpkg.txt`, `pip.txt` (con el sha256 de cada `RECORD` y la etiqueta de cada rueda), el lock, el manifiesto y las migraciones nuevas, los resultados y tiempos de las pruebas y los commits que cambian la CI, con los nombres que cada uno pone en git. Esos nombres no prueban nada: la cuenta de cada cambio de la CI la establece REA con GitHub (quién abrió y fusionó el PR, el actor del push y la firma verificada del commit). Es una copia de conveniencia, nunca autoridad: REA recalcula desde git y desde la imagen exportada (condición 1).

### `migrations.lock`

Exactamente 6 líneas: `commit=` (el commit de database cuyo `migraciones/<commit>.tar.gz` subió el puente) y las 5 que imprime `ci/empaquetar.py` del puente para ese commit (`ficheros`, `ultima`, `huella`, `tar_sha256` y `tarball_sha256`). El primero apunta a `bfd234d` (la fusión del puente, PR #16 de database): 140 migraciones, huella `d0d768cec2a4…`. Un PR de platform que use migraciones nuevas sube el lock al commit de fusión de su PR de database, cuando su `publicar` ya está en verde, y los dos se fusionan el mismo día; REA revisa el texto de las nuevas (la ficha las trae en `migraciones-nuevas/`). Hasta F1.8, la CI solo admite un lock con las 140 de DEV (`ficheros`, `ultima` y `huella` fijos): cambiarlo a otro commit con el mismo conjunto es un aviso; con migraciones nuevas, un error.

### Decisiones y desviaciones de F1.5a

- BuildKit: el v0.20.2 que lleva dentro el `dockerd` del motor de Docker 28.0.4 del runner, que fija GitHub; con él, la sonda F1.0 probó Id = Digest = sha256 del manifiesto. El diseño pedía BuildKit fijado por digest: si el runner trae otra versión de Docker o de BuildKit, el job para, y aceptarla es cambiar `DOCKER_ESPERADO` y `BUILDKIT_ESPERADO` en el workflow, en un PR revisado por REA y ciberseguridad. El binario se fija igual: `DOCKERD_SHA256_ESPERADO` va vacío hasta que REA revise el sha256 de `dockerd` del primer run (`motor.txt` de la ficha; mientras, un aviso). containerd se anota y no se fija: guarda el contenido, que se comprueba por digest.
- Paquetes de Debian: los de snapshot.debian.org a la hora de la capa apt de la imagen de DEV (`20261014T212506Z`), en vez de los de deb.debian.org del día del build. La foto puede no ser exactamente lo que sirvió deb.debian.org a las 21:2x (la importación de la tarde pudo llegar a snapshot después): la CI no lo compara; lo hace REA con `dpkg.txt` frente al ancla y, si difiere, se cambia la foto o se fijan versiones en un PR propio. Pasar a otra foto (por ejemplo, para recibir parches de seguridad) es también un cambio propio, con su PR y la diferencia de `dpkg.txt` explicada por REA.
- Ruedas de pip: mismas versiones que el ancla, sin hashes hasta F1.10. La CI no compensa M9 (el diff de site-packages contra lo que corre hoy): compara versiones con el lock y cada fichero con su `RECORD`; el contenido frente a DEV lo compara REA con `pip.txt` y `fs-todo.txt`.
- La imagen no es reproducible bit a bit: dos builds del mismo commit dan otro Id (fechas de `git archive` y de las migraciones, `created`, history, logs y cachés de apt y pip). Lo que se fija es `/app` (FsManifiesto), la base, la config de arranque y las versiones. En F1.5b, al final del job y solo en un push a `dev` de la cuenta `uonify` con todo en verde, `ci/subir_ecr.sh` sube la imagen probada con el rol `uonify-dev-gha-build` a `uonify-dev/api` y `/clips` como `git-<sha>` y exige que ECR dé el mismo digest, que sale en el resumen del run para desplegar. Un re-run vuelve a construir (otro Id), pero si `git-<sha>` ya está en ECR no la cambia: vale el digest de ECR, que subió un run anterior con todo en verde.
- Diferencias esperadas con la API de DEV, que explica REA en F1.7: sin los 272 `.pyc` de `/app` (cada proceso compila en memoria al arrancar); modos 0644/0755 de `0:0` y otras fechas; las 5 pruebas del ERP que la imagen viva no lleva; capas desde la quinta, history, fecha y digest distintos; un manifiesto Docker v2 suelto en vez de un índice OCI con attestations (la api viva, `erp-20261110c`, es el índice `6025f112…`: REA compara la config de su manifiesto `linux/arm64`, no la del índice); sin las etiquetas de docker compose; 12 capas en vez de 91; fuera de `/app`, los ficheros con fecha (logs de apt y dpkg, cachés de debconf y fontconfig, `/etc/shadow` y los `.pyc` de site-packages); y, si las hubiera, las diferencias de `dpkg.txt` y de los `RECORD` de `pip.txt`. clips usará este mismo manifiesto con el `command` del compose (F1.9).
- Planes B, con 2 intentos como máximo y sin bucle: si Docker Hub ya no sirve el índice de la base, el manifiesto arm64 de su comentario; si snapshot.debian.org falla dos veces (apt ya reintenta 10 veces en cada intento), se para y se pregunta (la alternativa es deb.debian.org del día, con su diferencia de dpkg explicada); si la red interna de Docker no deja hablar con PostgreSQL, se para y se mira antes de cambiar nada.

## Motor de montaje (`lambdas/uonify-dev-montaje/`, F2)

El motor de montaje FilmCraft para Lambda vive aquí por decisión del dueño (D-MONTAJE-F2-ARRANQUE-20261124). Hoy solo sirve a la función de pruebas `uonify-dev-montaje-medida` de F2, que es red interna: nada de la api, la base ni el producto la llama, y la imagen de la API no lleva nada de esta carpeta (su contexto es `app/`, `tests/`, `tools/` y `requirements.lock`).

- `Dockerfile`, en dos etapas. La primera baja la release oficial de FilmCraft 0.9.0 con `descargar_filmcraft.py`, que exige 66.847.500 bytes, el sha256 `ee0a54c2…` del paquete y el `fbcc344b…` de `filmcraft-cli`; si no casan, para con «HUELLA DISTINTA», y si la release ya no está (un 4xx), con «RELEASE NO DISPONIBLE». En los dos casos no se reintenta y se pregunta al dueño (decisión 4). Extrae solo el binario y los 5 textos de licencia. La final parte de la misma base por digest que la API y lleva `awslambdaric` 2.0.12 y `simplejson` fijados por hash (`requirements.txt`), el binario en `/opt/filmcraft/bin` (0555), las licencias, un `NOTICE` propio (MIT o Apache, OFL y la MPL de Symphonia), `handler.py` y `/work`, un enlace de root a `/tmp/craft/work` para los pasos 7 y 8. Lambda ignora `USER` y arranca con su propio usuario sin privilegios, así que todo es legible por cualquier uid.
- `handler.py`: al arrancar exige el sha256 del binario. Solo admite `{"evento": "ping"}`; cualquier otro evento es un error de esquema que no lanza nada. El ping devuelve la huella, el «CPU part», la memoria, `/tmp`, `/dev/shm`, glibc, Python, el uid y, como datos, la versión de `filmcraft-cli` (con el entorno vacío, un plazo de 10 s y sin red: un filtro seccomp solo le deja sockets AF_UNIX). `ok` solo depende del esquema y de la huella: en Lambda, la versión y el filtro del hijo no lo deciden, porque son las incógnitas de los pasos 7 y 8; la prueba con docker del job `imagen` sí los exige. El guardián completo del proceso hijo llega en el paso 7.
- `medida/`: corre en el runner, nunca en la imagen. `funcion.py` hace «configurar» y «ping» sobre la función de pruebas con boto3 (keepalive TCP real, `read_timeout` de 1.900 s y un solo intento). El ping sale bien con la huella `fbcc344b…`; el CPU part, la memoria, la versión y el filtro quedan como datos. `requirements.txt` fija boto3 y su cierre por hash.
- `ci/`: lo que lanza el workflow, que así queda como orquestación: `reglas.py` (500 líneas y disciplina del workflow), `docker_containerd.sh`, `comprobar_imagen.py` (manifiesto, arranque e inventario), `arranque.sh`, `en_imagen.py` (entra por stdin en la imagen), `binario.py` (readelf y objdump) y `subir_ecr.sh`. No entra en la imagen, cuyo contexto son los 5 ficheros que copia el `Dockerfile`.
- `tests/`: biblioteca estándar, un `filmcraft-cli` simulado, un servidor HTTP local, un cliente de Lambda falso y `readelf`, `objdump`, `docker` y `aws` falsos, sin AWS ni red. Las del filtro seccomp en el kernel solo corren en Linux aarch64. Corren en el job `pruebas`: `python3 -I -B -m unittest discover -s "$MOTOR/tests" -t "$MOTOR/tests" -v`.

CI: `.github/workflows/uonify-montaje-medida.yml` («Uonify · motor de montaje»). ⚠ Su nombre forma parte de la confianza del rol `uonify-dev-gha-montaje`: no se renombra.

- En cada PR a `dev` y cada push a `dev` que tocan esta carpeta, el `Dockerfile` de la API (su base es la del motor), `ci/comprobaciones.py` o el workflow: `pruebas` (arm64, sin AWS; además, `ci/reglas.py` aplica al propio workflow las 500 líneas y la disciplina de `ci/comprobaciones.py`, que solo admite su disparo a mano y el permiso OIDC del job `medida`) e `imagen` (arm64 y almacén containerd, como la CI del backend, con build sin caché). Las comprobaciones automáticas del job `imagen` sustituyen a la radiografía y el sello de REA, que quedan como consulta opcional:
  - un solo manifiesto arm64 con Id = Digest, de menos de 25.400 bytes, y la config de arranque;
  - con `docker --network none`, raíz de solo lectura, sin capacidades y sin root: `filmcraft-cli --version` y `--help`, el `--version` con `LD_DEBUG=libs`, `awslambdaric` con su `runtime_client` nativo (lo que importa Lambda al arrancar), el enlace `/work` y el ping del handler, que aquí sí exige el hijo sin red;
  - el binario fuera de la imagen: `readelf -d`, `objdump -T` (GLIBC_ más alto y `getauxval`) y `objdump -d` (instrucciones SVE, i8mm y bf16, con un aviso que no frena: deciden el CPU part y el humo en Lambda);
  - el inventario de dpkg y pip.

  Todo queda en la ficha `uonify-montaje-ficha` (90 días), con el log del build.
- Solo en un push a `dev` de la cuenta `uonify` y con todo en verde, sube `git-<sha>` a `uonify-dev-montaje/motor` con el rol `uonify-dev-gha-montaje` y deja el digest en el resumen; si la etiqueta ya está, no la cambia. Ese push también registra el workflow, que el disparo a mano necesita porque el fichero no está en `main`. Si fusiona otra cuenta, el run queda en verde sin subir nada, y el workflow se registra igual.
- A mano, solo la cuenta `uonify` y en `dev`, de uno en uno: `gh workflow run uonify-montaje-medida.yml --ref dev -f accion=configurar -f digest=sha256:<…> -f memoria=10240` pone ese digest, un Timeout de 1.800 s, `/tmp` de 10.240 MB y la memoria pedida; si la cuenta no la admite, apunta el error y deja 3.008. Con `-f accion=ping`, la invoca y deja en el resumen la respuesta y la línea REPORT. El recibo de cada acción, con esa línea, queda en el artefacto `uonify-montaje-medida-recibo` (90 días).
- El primer «configurar» prueba también si Lambda acepta la imagen con los permisos de la CI. Según images-create.html, si el repo no le da lectura, Lambda intenta añadir su sentencia, y la CI no tiene `ecr:SetRepositoryPolicy`. Tras el paso 5, el dueño mira `aws ecr get-repository-policy` para saber si Lambda añadió su sentencia al crear la función; qué hace entonces el stack con la política del repo lo fija la cabecera de `resources.yml` en infrastructure. Si «configurar» falla por esa lectura, el recibo lo anota, y el arreglo es una sentencia del repo para `lambda.amazonaws.com`, sin Resource, en un PR de infrastructure.
- Como esta carpeta está dentro de 0.2-app, cada cambio lanza también «Uonify · CI del backend»: sus `comprobaciones` revisan aquí modos 100644, binarios, patrones de credenciales y 500 líneas, y su job `imagen` vuelve a construir la imagen de la API (sin cambios en `/app`) y, en un push a `dev`, la sube como `git-<sha>`.
- Pendiente de Legal antes de clientes (no frena F2, que es red interna): el NOTICE de FilmCraft cita además las fuentes Inter, Noto Serif y JetBrains Mono (OFL-1.1), cuyos textos no vienen en el paquete.
- Estado (24-11-2026): escrito; aún sin run en la CI. Necesita antes las piezas de infrastructure (repo ECR y rol `uonify-dev-gha-montaje`) y, para «configurar» y «ping», la función de pruebas (pasos 3 y 5 del plan).

## Lista cerrada de excepción de 500 líneas (D3)

Ficheros que ya corrían en DEV y llegaron como copia exacta; líneas contadas con `awk 'END{print NR}'` y sha256 abreviado. La lista no crece: quien toque uno lo parte en ese mismo cambio y lo quita de aquí.

| Fichero | Líneas | sha256 |
| --- | ---: | --- |
| `app/creative_craft_launcher_postgres.py` | 1258 | `1f5563b439fe` |
| `app/creative_craft_physical_receipt_verifier.py` | 1135 | `82f9f73f231f` |
| `app/creative_execution_coordinator.py` | 1030 | `a55641cc67c4` |
| `app/creative_craft_input_authority.py` | 985 | `389885d34ab1` |
| `app/creative_craft_materializer.py` | 984 | `f22f30ee66ea` |
| `app/creative_craft_launcher.py` | 827 | `02d470755699` |
| `app/creative_project_state_projection.py` | 671 | `a2b2960ece59` |
| `app/creative_craft_output_adoption_worker.py` | 648 | `167b75e9d1ae` |
| `app/creative_craft_materialization_orchestrator.py` | 626 | `5f20981c88aa` |
| `app/creative_google_transport.py` | 589 | `ae5e4415df38` |
| `app/creative_video_contracts.py` | 574 | `8c42509b1900` |
| `app/creative_craft_physical_receipt_contract.py` | 542 | `ad57c846ec80` |
| `app/uony_live_router.py` | 534 | `203c992ebd26` |
| `tests/test_uony_adk_agent.py` | 754 | `a58a5a832929` |
| `tests/test_creative_execution_admission.py`, solo en la línea CONV (aún no está aquí) | 507 | `0434ac5f11ad` |

Las 7 migraciones de más de 500 líneas están en la lista de database.

## Pendientes

- Sustituir la dirección real del ejemplo de uso de `app/admin_set_password.py:6` por `persona@uonify.com`, como en `app/admin_setup.py:7`, en un cambio propio. Ese fichero dejará de coincidir con la imagen hasta la siguiente. El historial de git conserva la dirección.
- Sello de REA (F1.7) y despliegue (F1.8, tras K, con el sí del dueño): mientras, un cambio en `app/` no llega a DEV ni se puede probar por la UI, y sigue la regla de congelación. Al levantarla, un PR propio mueve el ancla de `comprobaciones` y quita la regla del lock.
- Fijar `DOCKERD_SHA256_ESPERADO` con el sha256 de `dockerd` del primer run, revisado por REA (PR revisado por REA y ciberseguridad).
- `--require-hashes` en `requirements.lock` y la lista explícita de pruebas de `tests/` (F1.10).
- Línea CONV: `conversation-worker` corre `uonify-dev/conv`, cuyo `/app` difiere de esta copia en 260 ficheros: 58 con distinto contenido (41 de `app/` y 17 de `tests/`), 179 que solo tiene la API (148 módulos y 31 migraciones) y 23 pruebas que solo tiene la CONV (comparado el 08-11, sin cachés). Unificarla es un paso propio, con prueba del chat y de la voz por la UI real; mientras, sigue corriendo por digest.
- Pruebas desfasadas: en la imagen, lo más reciente de `tests/` es del 18-10 y 286 módulos de `app/` son posteriores (fechas de los ficheros); `tests/test_uony_live_adk_probe.py` importa `app.uony_live_adk_probe`, que no existe. Se reconcilian en un cambio propio antes de usarlas como comprobación.
- Import roto (visto el 21-11 al preparar F1.5a; no lo ve el humo): `app/products.py:35` importa `.product_variants`, que no existe ni ha existido en git, así que guardar una ficha con `variants` daría un error 500. Lo decide el dueño cuando se levante la congelación.
