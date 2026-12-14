#!/usr/bin/env bash
# Uonify · paso F1.5a del plan F1 · pruebas de la imagen de la API sin salida a internet (job imagen de
# uonify-backend-ci.yml): dependencias nativas, entradas de los procesos que corren este digest, cadena
# 001→N dos veces con el Database.migrate() de la propia imagen, humo de python -m app.run, humo del worker
# de conversación (python -m app.run_conversation_worker, con el perfil de su servicio) y una prueba
# negativa del guardia de migrate().
# Uso: IMAGEN=<Id> IMAGEN_PG=<postgres de DEV por digest> LOCK=<migrations.lock> \
#      MANIFIESTO=<manifiesto de migraciones.py> SONDA=<sonda_humo.py> TRABAJO=<carpeta nueva de resultados> \
#      SECRETOS=<carpeta nueva, fuera de TRABAJO> bash pruebas_imagen.sh
# Nada usa secretos reales: los tres ficheros que exige load_settings() (app/settings.py:97 y :177-178)
# se generan aquí, con valores aleatorios o falsos, y no se imprimen. Contenedores con el perfil del
# x-backend del compose de DEV (infrastructure host/runtime/compose.yaml:103-117: uid 1000, raíz de solo
# lectura, sin capacidades, no-new-privileges, /tmp en memoria y /run/uonify de solo lectura) y el entorno
# de su api (x-env-session y FORWARDED_ALLOW_IPS, :119-132 y :239), salvo secretos reales, listas piloto,
# Stripe y mailpit; la red es interna (sin ruta ni DNS hacia fuera) y PostgreSQL es el servicio db de
# DEV, fijado por digest. No hay redis: la caché de sesión es un espejo opcional que no conecta al crear
# el cliente y falla en blando (app/uony_session_cache.py:37-62), así que con su URL el arranque recorre
# el mismo import que en DEV.
set -euo pipefail

: "${IMAGEN:?}" "${IMAGEN_PG:?}" "${LOCK:?}" "${MANIFIESTO:?}" "${SONDA:?}" "${TRABAJO:?}" "${SECRETOS:?}"
fallo() { echo "::error::Pruebas de la imagen: $*" >&2; exit 1; }
[[ $IMAGEN =~ ^sha256:[0-9a-f]{64}$ ]] || fallo "IMAGEN no es un Id"
[[ $IMAGEN_PG =~ ^docker\.io/library/postgres:17-alpine@sha256:[0-9a-f]{64}$ ]] || fallo "IMAGEN_PG no va por digest"
huella=$(sed -n 's/^huella=//p' "$LOCK")
[[ $huella =~ ^[0-9a-f]{64}$ ]] || fallo "migrations.lock sin huella"
primera=$(head -n 1 "$MANIFIESTO" | cut -d' ' -f3)
[[ $primera =~ ^[0-9]{3}_[a-z0-9_]+\.sql$ ]] || fallo "manifiesto sin primera migración"
case "$SECRETOS/" in "$TRABAJO"/*) fallo "los secretos de prueba no pueden ir dentro de los resultados (van a la ficha)" ;; esac
mkdir "$TRABAJO"
# Carpeta nueva (si ya existe, para aquí, antes de la trampa que la borra al salir).
secretos=$SECRETOS
mkdir -m 0711 "$secretos"
RED=uonify-ci-interna DB=uonify-ci-db API=uonify-ci-api CONV=uonify-ci-conv DBT=uonify-ci-db-pytest

limpiar() {
  local codigo=$?
  if [ "$codigo" -ne 0 ]; then
    for c in "$DB" "$DBT" "$API" "$CONV"; do
      docker container inspect "$c" >/dev/null 2>&1 || continue
      echo "--- últimas líneas de $c (solo datos de prueba)"
      docker logs --tail 80 "$c" 2>&1 || true
    done
  fi
  docker rm -f "$CONV" "$API" "$DB" "$DBT" >/dev/null 2>&1 || true
  docker network rm "$RED" >/dev/null 2>&1 || true
  rm -rf "$secretos"
}
trap limpiar EXIT

# 1. Secretos falsos: carpeta 0711 (se entra, no se lista) y ficheros 0444, como el 1000:1000 0400 de
#    DEV visto desde otro uid. La clave de cifrado tiene que ser una clave Fernet válida: create_app()
#    la usa al arrancar (app/product_materials.py:49 y otras).
python3 -I - "$secretos" <<'PY'
import base64, json, os, secrets, sys
carpeta = sys.argv[1]
def escribir(nombre, datos):
    ruta = os.path.join(carpeta, nombre)
    with os.fdopen(os.open(ruta, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), 'wb') as fichero:
        fichero.write(datos + b'\n')
    os.chmod(ruta, 0o444)
escribir('encryption-key', base64.urlsafe_b64encode(os.urandom(32)))
escribir('postgres-password', secrets.token_hex(24).encode())
escribir('google-oauth.json', json.dumps({'web': {'client_id': 'ci-falso.apps.googleusercontent.com',
                                                  'client_secret': 'ci-falso'}}).encode())
PY

# 2. Red interna y PostgreSQL 17 como el servicio db del compose de DEV (mismo digest, mismas banderas),
#    con los datos en memoria. Se espera por TCP: en la primera inicialización solo escucha el socket.
docker network create --internal "$RED" >/dev/null
docker run -d --name "$DB" --network "$RED" --network-alias db --read-only \
  --cap-drop ALL --cap-add CHOWN --cap-add DAC_OVERRIDE --cap-add FOWNER --cap-add SETGID --cap-add SETUID \
  --security-opt no-new-privileges:true --shm-size 128m \
  --tmpfs /var/lib/postgresql/data:size=1g --tmpfs /var/run/postgresql:size=1m --tmpfs /tmp:size=64m \
  -v "$secretos/postgres-password:/run/secrets/postgres-password:ro" \
  -e POSTGRES_USER=uonify -e POSTGRES_DB=uonify -e POSTGRES_PASSWORD_FILE=/run/secrets/postgres-password \
  "$IMAGEN_PG" postgres -c log_error_verbosity=terse -c log_min_error_statement=panic >/dev/null
listo=0
for _ in $(seq 1 90); do
  if docker exec "$DB" pg_isready -q -h 127.0.0.1 -U uonify -d uonify; then listo=1; break; fi
  sleep 1
done
[ "$listo" = 1 ] || fallo "PostgreSQL no está listo tras 90 s"

sql() { docker exec "$DB" psql -X -q -v ON_ERROR_STOP=1 -At -U uonify -d uonify -c "$1"; }
filas() { printf '%s\n' "$(sql "SELECT checksum || '  ' || name FROM schema_migrations ORDER BY name COLLATE \"C\"")"; }
# Huella del catálogo fuera de los esquemas del sistema (no vale pg_dump: su clave \restrict es aleatoria).
CATALOGO=$(cat <<'SQL'
SELECT md5(string_agg(x, E'\n' ORDER BY x COLLATE "C")) FROM (
  SELECT 'rel ' || c.oid::regclass::text || ' ' || c.relkind::text || ' ' || coalesce(c.relacl::text, '')
    FROM pg_class c JOIN pg_namespace n ON n.oid = c.relnamespace
   WHERE n.nspname NOT IN ('pg_catalog', 'information_schema') AND n.nspname NOT LIKE 'pg\_toast%'
  UNION ALL
  SELECT 'col ' || a.attrelid::regclass::text || ' ' || a.attname || ' ' || format_type(a.atttypid, a.atttypmod)
    FROM pg_attribute a JOIN pg_class c ON c.oid = a.attrelid JOIN pg_namespace n ON n.oid = c.relnamespace
   WHERE a.attnum > 0 AND NOT a.attisdropped
     AND n.nspname NOT IN ('pg_catalog', 'information_schema') AND n.nspname NOT LIKE 'pg\_toast%'
  UNION ALL
  SELECT 'fun ' || p.oid::regprocedure::text || ' ' || md5(coalesce(p.prosrc, '')) || ' ' || coalesce(p.proacl::text, '')
    FROM pg_proc p JOIN pg_namespace n ON n.oid = p.pronamespace
   WHERE n.nspname NOT IN ('pg_catalog', 'information_schema')
  UNION ALL SELECT 'trg ' || tgrelid::regclass::text || ' ' || tgname FROM pg_trigger WHERE NOT tgisinternal
  UNION ALL SELECT 'pol ' || polrelid::regclass::text || ' ' || polname FROM pg_policy
  UNION ALL SELECT 'rol ' || rolname || ' ' || rolcanlogin::text FROM pg_roles
) s(x)
SQL
)
backend=(--network "$RED" --user 1000:1000 --read-only --cap-drop ALL --security-opt no-new-privileges:true
  --tmpfs /tmp:size=256m -v "$secretos:/run/uonify:ro"
  -e UONIFY_ORIGIN=https://dev.uonify.com -e UONIFY_TEST_DAILY_REQUEST_LIMIT=50 -e UONIFY_TEST_PROJECT_IDS=
  -e UONIFY_CREATIVE_OUTPUT_BUCKETS= -e UONIFY_CREATIVE_OUTPUT_LOCATION= -e UONIFY_CONVERSATION_ACTIVE_LIMIT=256
  -e UONIFY_SESSION_REDIS_URL=redis://redis:6379/0)
ms() { echo $(( ($(date +%s%N) - $1) / 1000000 )); }

# 3. Dependencias nativas que el arranque no importa (libcairo2, OCR y PDF): un import o un idioma que
#    falte es un fallo de la imagen. pip check solo se anota: si cambia requirements.lock, se revisa pip-check.txt.
DEPENDENCIAS='import subprocess, sys
import cairocffi, cairosvg, PIL.Image, pdfplumber, psycopg, pypdfium2, redis, redis.backoff, redis.retry, zxingcpp
salida = subprocess.run(["tesseract", "--list-langs"], capture_output=True, text=True, check=True)
idiomas = set((salida.stdout + salida.stderr).split())
faltan = sorted({"eng", "spa", "fra", "deu", "ita", "por"} - idiomas)
gs = subprocess.run(["gs", "--version"], capture_output=True, text=True, check=True).stdout.strip()
version = sys.version.split()[0]
print("python " + version + "; ghostscript " + gs + "; idiomas de tesseract que faltan: " + (", ".join(faltan) or "ninguno"))
sys.exit(1 if faltan or version != "3.12.15" else 0)'
docker run --rm "${backend[@]}" "$IMAGEN" python -c "$DEPENDENCIAS" > "$TRABAJO/dependencias.txt" 2>&1 \
  || { cat "$TRABAJO/dependencias.txt"; fallo "faltan dependencias nativas, idiomas de tesseract o Python 3.12.15"; }
cat "$TRABAJO/dependencias.txt"
pip_check=limpio
docker run --rm "${backend[@]}" "$IMAGEN" python -m pip check > "$TRABAJO/pip-check.txt" 2>&1 || {
  pip_check=con-avisos; echo "::warning::pip check no sale limpio (detalle en la ficha, pip-check.txt)"; }
# Las entradas de los procesos que el compose corre con este digest (api, materials-worker y billing-worker),
# de clips (F1.9) y de conversation-worker (uonify-dev/conv), en un contenedor nuevo: un import roto en un
# worker para aquí y no en DEV. Ninguna hace E/S al importarse (su main() va bajo __main__:
# app/run_material_worker.py:61, app/billing_worker.py:73, app/run_clips_only_worker.py:81 y
# app/run_conversation_worker.py:62).
ENTRADAS='import importlib
for modulo in ("app.main", "app.run_material_worker", "app.billing_worker", "app.run_clips_only_worker",
               "app.run_conversation_worker"):
    importlib.import_module(modulo)
    print("importa " + modulo)'
docker run --rm "${backend[@]}" "$IMAGEN" python -c "$ENTRADAS" > "$TRABAJO/entradas.txt" 2>&1 \
  || { cat "$TRABAJO/entradas.txt"; fallo "un proceso del compose no importa con esta imagen"; }
cat "$TRABAJO/entradas.txt"

# 4. Cadena dos veces, cada pasada en un contenedor nuevo, como cada arranque, por el mismo camino que la
#    API: load_settings(), PGHOST=db, el fichero de contraseña y /app/migrations de la imagen. Tras la
#    1.ª, schema_migrations es el manifiesto del puente y su sha256 es la huella de migrations.lock;
#    tras la 2.ª, ni schema_migrations ni el catálogo cambian.
[ "$(sql "SELECT to_regclass('public.schema_migrations') IS NULL")" = t ] || fallo "la base no está vacía"
PASADA='from app.settings import load_settings
from app.database import Database
Database(load_settings().database).migrate()'
tiempo=()
for n in 1 2; do
  t0=$(date +%s%N)
  docker run --rm "${backend[@]}" "$IMAGEN" python -c "$PASADA" || fallo "migrate() falló en la pasada $n"
  tiempo[n]=$(ms "$t0")
  filas > "$TRABAJO/schema_migrations.$n"
  sql "$CATALOGO" > "$TRABAJO/catalogo.$n"
done
if ! cmp -s "$TRABAJO/schema_migrations.1" "$MANIFIESTO"; then
  diff "$MANIFIESTO" "$TRABAJO/schema_migrations.1" | head -n 20 || true
  fallo "tras la 1.ª pasada, schema_migrations no es el manifiesto del puente"
fi
[ "$(sha256sum < "$TRABAJO/schema_migrations.1" | cut -d' ' -f1)" = "$huella" ] || fallo "schema_migrations no da la huella del lock"
cmp -s "$TRABAJO/schema_migrations.1" "$TRABAJO/schema_migrations.2" || fallo "la 2.ª pasada cambió schema_migrations"
cmp -s "$TRABAJO/catalogo.1" "$TRABAJO/catalogo.2" || fallo "la 2.ª pasada cambió el catálogo"
migraciones=$(wc -l < "$MANIFIESTO" | tr -d ' ')
echo "Cadena: $migraciones migraciones en la 1.ª pasada (${tiempo[1]} ms); la 2.ª no cambia nada (${tiempo[2]} ms)"

# 5. Humo: el CMD de la imagen (python -m app.run) sobre la base migrada; su lifespan hace la 3.ª pasada.
#    Se espera como el healthcheck del compose (start_period 180 s), parando si el proceso muere: un 1 es
#    settings, Fernet o PostgreSQL en create_app(); un 3, el lifespan o migrate().
t0=$(date +%s%N)
docker run -d --name "$API" --network-alias api "${backend[@]}" -e FORWARDED_ALLOW_IPS=172.29.10.0/28 "$IMAGEN" >/dev/null
arriba=0
while [ "$(( ($(date +%s%N) - t0) / 1000000000 ))" -lt 180 ]; do
  estado=$(docker inspect -f '{{.State.Status}}' "$API")
  [ "$estado" = running ] || fallo "la API se paró ($estado, código $(docker inspect -f '{{.State.ExitCode}}' "$API"))"
  if docker exec "$API" python -c "import urllib.request as u; u.urlopen('http://127.0.0.1:8000/api/health', timeout=3)" \
       >/dev/null 2>&1; then arriba=1; break; fi
  sleep 1
done
[ "$arriba" = 1 ] || fallo "/api/health no respondió en 180 s"
arranque=$(ms "$t0")
if ! docker exec -i "$API" python - --sin-red < "$SONDA" > "$TRABAJO/humo.json"; then
  cat "$TRABAJO/humo.json"
  fallo "alguna comprobación del humo no pasa"
fi
filas > "$TRABAJO/schema_migrations.3"
cmp -s "$TRABAJO/schema_migrations.3" "$MANIFIESTO" || fallo "el arranque de la API cambió schema_migrations"
docker stop -t 30 "$API" >/dev/null
parada=$(docker inspect -f '{{.State.ExitCode}}' "$API")
docker logs "$API" > "$TRABAJO/api.log" 2>&1
if grep -q 'Traceback (most recent call last)' "$TRABAJO/api.log"; then
  cat "$TRABAJO/api.log"
  fallo "traza de error en el log de la API"
fi
# 0, o 143 si uvicorn vuelve a lanzar SIGTERM tras cerrar; 137 sería que no paró en 30 s.
case "$parada" in 0|143) ;; *) fallo "la API no paró limpia (código $parada)" ;; esac
echo "Humo: en verde; arranque en $arranque ms; parada con código $parada"

# 6. Humo del worker de conversación: esta imagen con el perfil de conversation-worker en el compose de DEV
#    (infrastructure host/runtime/compose.yaml:278-300: su command, --init, /tmp de 256m, /var/tmp de 16m,
#    /run/lock de 1m y 2g de memoria) y su entorno (el de la API sin FORWARDED_ALLOW_IPS), sobre la base que dejó
#    la API. Al arrancar aplica migrate() (app/run_conversation_worker.py:27), aquí sin nada que aplicar, y deja su
#    latido en uony_conversation_workers (app/uony_queue_health.py:79), que renueva cada 10 s con una ronda de
#    alertas de la cola (:84-90; app/uony_queue_state.py:48). Su bucle atrapa cada error, lo anota y sigue
#    (app/run_conversation_worker.py:56-58): no basta con que siga en marcha, también se mira el log. Con SIGTERM
#    acaba la vuelta, deja su fila en 'stopped' y sale con 0 (:36 y :41; app/uony_queue_health.py:99-103).
desde=$(sql "SELECT extract(epoch FROM now())")
[[ $desde =~ ^[0-9]+(\.[0-9]+)?$ ]] || fallo "la base no da su hora"
t0=$(date +%s%N)
docker run -d --name "$CONV" "${backend[@]}" --init --tmpfs /var/tmp:size=16m --tmpfs /run/lock:size=1m \
  --memory 2g "$IMAGEN" python -m app.run_conversation_worker >/dev/null
vivo() {
  local estado
  estado=$(docker inspect -f '{{.State.Status}}' "$CONV")
  [ "$estado" = running ] \
    || fallo "el worker de conversación se paró ($estado, código $(docker inspect -f '{{.State.ExitCode}}' "$CONV"))"
}
id_conv=""
while [ -z "$id_conv" ] && [ "$(( ($(date +%s%N) - t0) / 1000000000 ))" -lt 180 ]; do
  vivo
  id_conv=$(sql "SELECT worker_id FROM uony_conversation_workers WHERE started_at >= to_timestamp($desde)")
  [ -n "$id_conv" ] || sleep 1
done
[ -n "$id_conv" ] || fallo "el worker de conversación no dejó su latido en 180 s"
[[ $id_conv =~ ^conversation-[0-9a-f]{32}$ ]] || fallo "latido inesperado en uony_conversation_workers"
latido=$(ms "$t0")
renovado=0
for _ in $(seq 1 30); do
  sleep 1
  vivo
  if [ "$(sql "SELECT count(*) FROM uony_conversation_workers WHERE worker_id = '$id_conv'
               AND status = 'idle' AND heartbeat_at > started_at")" = 1 ]; then renovado=$(ms "$t0"); break; fi
done
[ "$renovado" != 0 ] || fallo "el worker de conversación no renovó su latido en 30 s"
sleep 3  # la ronda de alertas que sigue al latido renovado (app/uony_queue_health.py:87-90)
vivo
docker stop -t 30 "$CONV" >/dev/null
parada_conv=$(docker inspect -f '{{.State.ExitCode}}' "$CONV")
docker logs "$CONV" > "$TRABAJO/conversacion.log" 2>&1
if grep -Eq 'Traceback \(most recent call last\)|Conversation (worker failure|monitor (shutdown )?unavailable)' \
     "$TRABAJO/conversacion.log"; then
  cat "$TRABAJO/conversacion.log"
  fallo "error en el log del worker de conversación"
fi
[ "$parada_conv" = 0 ] || fallo "el worker de conversación no paró limpio con SIGTERM (código $parada_conv)"
final_conv=$(sql "SELECT status || ' ' || (stopped_at IS NOT NULL)::text FROM uony_conversation_workers
                  WHERE worker_id = '$id_conv'")
[ "$final_conv" = 'stopped true' ] || fallo "el worker de conversación no dejó su fila en 'stopped' ($final_conv)"
filas > "$TRABAJO/schema_migrations.4"
cmp -s "$TRABAJO/schema_migrations.4" "$MANIFIESTO" || fallo "el worker de conversación cambió schema_migrations"
echo "Humo del worker de conversación: en verde; latido a los $latido ms, renovado a los $renovado ms;" \
  "parada con código $parada_conv"

# 6b. Pruebas pytest de una lista explícita (primera pieza de F1.10; tests/ entero aún no es puerta), en
#     un contenedor nuevo de esta imagen y contra esta base desechable: tests/conftest.py crea y borra un
#     esquema test_<uuid> por prueba, así que no toca public. Sin caché de pytest (raíz de solo lectura).
#     Amazon Vendor (AMZ-11), la regresión de Seller, el borrado de cuenta y el acceso con Google (web y app).
# Los que no estén en la imagen se omiten (por ejemplo, en un commit anterior a Vendor); se anota cuáles corren.
mapfile -t PYTEST_LISTA < <(docker run --rm --entrypoint sh "$IMAGEN" -c 'ls tests/test_amazon_vendor_oauth.py \
  tests/test_amazon_vendor_read.py tests/test_amazon_vendor_listing.py tests/test_amazon_vendor_operations.py tests/test_amazon_vendor_aplus.py tests/test_amazon_vendor_logistics.py tests/test_amazon_vendor_edi.py tests/test_amazon_oauth.py tests/test_amazon_provider.py tests/test_amazon_catalog.py \
  tests/test_amazon_chat.py tests/test_account_deletion*.py tests/test_access.py tests/test_auth_entrar.py tests/test_auth_one_tap.py \
  tests/test_mastererp_connection.py tests/test_mastererp_api.py tests/test_mastererp_localization.py tests/test_cognito_login.py tests/test_erp_recovery.py \
  tests/test_security_cookies.py tests/test_model_catalog.py tests/test_model_watch.py tests/test_model_tiers.py tests/test_drive_revoked.py tests/test_uony_relay.py tests/test_uony_listing_text.py tests/test_uony_model_choice.py tests/test_uony_admission_budget.py tests/test_drive_read_document.py tests/test_uony_photo_parts.py tests/test_creative_estudio_models.py \
  tests/test_identity_link_history.py tests/test_cognito_email.py tests/test_ecommerce_routes.py 2>/dev/null')
[ "${#PYTEST_LISTA[@]}" -gt 0 ] || fallo "ningún fichero de la lista de pytest está en la imagen"
echo "Pytest de la lista: ${PYTEST_LISTA[*]}"
# Base propia para pytest (alias dbpytest): cada prueba aplica la cadena entera en su esquema y el WAL no cabe
# en el 1 GB de la base del humo («No space left on device»). Más espacio y WAL corto; datos desechables.
docker run -d --name "$DBT" --network "$RED" --network-alias dbpytest --read-only \
  --cap-drop ALL --cap-add CHOWN --cap-add DAC_OVERRIDE --cap-add FOWNER --cap-add SETGID --cap-add SETUID \
  --security-opt no-new-privileges:true --shm-size 128m \
  --tmpfs /var/lib/postgresql/data:size=4g --tmpfs /var/run/postgresql:size=1m --tmpfs /tmp:size=64m \
  -v "$secretos/postgres-password:/run/secrets/postgres-password:ro" \
  -e POSTGRES_USER=uonify -e POSTGRES_DB=uonify -e POSTGRES_PASSWORD_FILE=/run/secrets/postgres-password \
  "$IMAGEN_PG" postgres -c fsync=off -c full_page_writes=off -c synchronous_commit=off -c max_wal_size=128MB \
  -c min_wal_size=32MB -c checkpoint_timeout=30s -c log_min_error_statement=panic >/dev/null
listo=0
for _ in $(seq 1 90); do
  if docker exec "$DBT" pg_isready -q -h 127.0.0.1 -U uonify -d uonify; then listo=1; break; fi
  sleep 1
done
[ "$listo" = 1 ] || fallo "el PostgreSQL de pytest no está listo tras 90 s"
inicio=$(date +%s%N)
# Las pruebas usan el origen por defecto: con dev.uonify.com el Host no está en TrustedHostMiddleware
# (app/main.py:100) y cada petición da 400 antes de la ruta. Docker se queda con el último -e repetido.
docker run --rm "${backend[@]}" -e PGHOST=dbpytest -e UONIFY_ORIGIN=http://127.0.0.1:5173 "$IMAGEN" timeout 720 python -m pytest -p no:cacheprovider -vv -o addopts= --tb=short -rfE \
  "${PYTEST_LISTA[@]}" > "$TRABAJO/pytest.txt" 2>&1 || {
  pytest_codigo=$?
  # Con pipefail, un grep sin líneas (pytest cortado por timeout o caído al importar) pararía aquí sin
  # llamar a fallo: entonces se enseña el final de la salida.
  grep -E '^(E |/app/|FAILED|ERROR|.*[0-9]+ (passed|failed))' "$TRABAJO/pytest.txt" | tail -n 400 ||
    tail -n 80 "$TRABAJO/pytest.txt" || true
  if [ "$pytest_codigo" = 124 ]; then
    fallo "pytest superó los 720 s"
  fi
  fallo "pytest de la lista no pasa (código $pytest_codigo)"
}
echo "Pytest de la lista (${#PYTEST_LISTA[@]} ficheros) en verde en $(ms "$inicio") ms: $(tail -n 1 "$TRABAJO/pytest.txt")"

# 7. Prueba negativa: con un checksum aplicado distinto, migrate() tiene que negarse a arrancar
#    (app/database.py:23-24). Solo toca esta base desechable.
sql "UPDATE schema_migrations SET checksum = repeat('0', 64) WHERE name = '$primera'" >/dev/null
if docker run --rm "${backend[@]}" "$IMAGEN" python -c "$PASADA" > "$TRABAJO/negativa.txt" 2>&1; then
  fallo "migrate() aceptó una migración aplicada con otro checksum"
fi
grep -qF 'Una migración aplicada ha cambiado' "$TRABAJO/negativa.txt" \
  || { cat "$TRABAJO/negativa.txt"; fallo "migrate() falló, pero no por el checksum"; }
echo "Prueba negativa: migrate() se niega con un checksum cambiado ($primera)"

python3 -I - "$TRABAJO/pruebas.json" "$pip_check" "$migraciones" "$huella" "${tiempo[1]}" "${tiempo[2]}" \
  "$arranque" "$parada" "$latido" "$renovado" "$parada_conv" <<'PY'
import json, sys
(destino, pip_check, migraciones, huella, pasada1, pasada2, arranque, parada, latido, renovado,
 parada_conv) = sys.argv[1:]
with open(destino, 'w', encoding='utf-8') as fichero:
    json.dump({'dependencias_nativas': 'ok', 'pip_check': pip_check,
               'entradas': 'importan app.main, app.run_material_worker, app.billing_worker, app.run_clips_only_worker '
                           'y app.run_conversation_worker',
               'cadena': {'migraciones': int(migraciones), 'huella': huella, 'pasada1_ms': int(pasada1),
                          'pasada2_ms': int(pasada2), 'segunda_pasada': 'sin cambios en schema_migrations ni en el catálogo'},
               'humo': {'arranque_ms': int(arranque), 'codigo_de_parada': int(parada), 'red': 'interna, sin salida'},
               'humo_conversacion': {'latido_ms': int(latido), 'renovado_ms': int(renovado),
                                     'codigo_de_parada': int(parada_conv), 'fila_al_parar': 'stopped',
                                     'perfil': 'conversation-worker del compose: --init, /tmp 256m, /var/tmp 16m, '
                                               '/run/lock 1m y 2g', 'red': 'interna, sin salida'},
               'negativa': 'migrate() se niega con un checksum cambiado'}, fichero, indent=1, ensure_ascii=False)
PY
