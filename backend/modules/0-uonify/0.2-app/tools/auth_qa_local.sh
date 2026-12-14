#!/usr/bin/env bash
# Targeted local diagnostics, not a release image or replacement for the CI harness.
# Uses cached Python/SAM and PostgreSQL images, current source read-only, fake
# credentials and an internal network. Does not read AWS profiles or run Git.
set -euo pipefail

backend_dir=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd -P)
platform_dir=$(cd -- "$backend_dir/../../../.." && pwd -P)
migrations_dir=$(cd -- "$platform_dir/../mastererp-database/modules/0-uonify/0.2-app/migrations" && pwd -P)
dependency_volume=uonify-auth-qa-deps-20261210
python_image=12dfc98ae7a1
postgres_image=8bb11c4aae58

docker image inspect "$python_image" >/dev/null
docker image inspect "$postgres_image" >/dev/null
docker volume inspect "$dependency_volume" >/dev/null
test -f "$migrations_dir/001_identity.sql"
test -f "$migrations_dir/156_cognito_auth_identities.sql"
for test_file in test_auth_entrar.py test_mastererp_connection.py test_mastererp_api.py test_mastererp_localization.py test_cognito_login.py test_cognito_email.py test_erp_recovery.py test_security_cookies.py test_identity_link_history.py test_ecommerce_routes.py test_erp_routes.py; do
  test -f "$backend_dir/tests/$test_file"
done

qa_run="$(date +%Y%m%d%H%M%S)-$$"
qa_network="uonify-auth-qa-$qa_run"
qa_database="uonify-auth-qa-db-$qa_run"
qa_runner="uonify-auth-qa-tests-$qa_run"
qa_secrets="uonify-auth-qa-secrets-$qa_run"
network_created=0
secrets_created=0

cleanup() {
  local result=$? name label
  trap - EXIT
  set +e
  for name in "$qa_runner" "$qa_database"; do
    label=$(docker container inspect --format '{{index .Config.Labels "uonify.auth-qa.run"}}' "$name" 2>/dev/null)
    if [ "$label" = "$qa_run" ]; then
      docker rm -f "$name" >/dev/null 2>&1
    fi
  done
  if [ "$network_created" = 1 ]; then docker network rm "$qa_network" >/dev/null 2>&1; fi
  if [ "$secrets_created" = 1 ]; then docker volume rm "$qa_secrets" >/dev/null 2>&1; fi
  echo "QA finalizada (código $result). Recursos temporales retirados; dependencias conservadas."
  exit "$result"
}
trap cleanup EXIT
trap 'exit 130' INT
trap 'exit 143' TERM

docker network create --internal --label "uonify.auth-qa.run=$qa_run" "$qa_network" >/dev/null
network_created=1
docker volume create --label "uonify.auth-qa.run=$qa_run" "$qa_secrets" >/dev/null
secrets_created=1

# Generate only fake local credentials. No host secrets or environment files.
docker run --rm -i --pull=never --platform linux/amd64 --network none --read-only \
  --cap-drop ALL --security-opt no-new-privileges:true \
  --mount "type=volume,source=$qa_secrets,target=/qa-secrets" \
  --entrypoint python3.12 "$python_image" - <<'PY'
import base64
import json
import os
import secrets
from pathlib import Path
directory = Path('/qa-secrets')
values = {
    'encryption-key': base64.urlsafe_b64encode(os.urandom(32)).decode(),
    'postgres-password': secrets.token_urlsafe(32),
    'google-oauth.json': json.dumps({'web': {
        'client_id': 'qa-fake.apps.googleusercontent.com', 'client_secret': 'qa-fake',
    }}),
}
for name, value in values.items():
    path = directory / name
    path.write_text(value + '\n')
    path.chmod(0o444)
PY

docker run -d --pull=never --name "$qa_database" --label "uonify.auth-qa.run=$qa_run" \
  --network "$qa_network" --network-alias db --read-only \
  --tmpfs /var/lib/postgresql/data:size=4g --tmpfs /var/run/postgresql:size=1m \
  --tmpfs /tmp:size=64m --shm-size 128m \
  --mount "type=volume,source=$qa_secrets,target=/run/uonify,readonly" \
  -e POSTGRES_USER=uonify -e POSTGRES_DB=uonify \
  -e POSTGRES_PASSWORD_FILE=/run/uonify/postgres-password \
  "$postgres_image" postgres -c max_wal_size=128MB -c min_wal_size=32MB \
  -c checkpoint_timeout=30s -c log_min_error_statement=panic >/dev/null

ready=0
for ((attempt=0; attempt<60; attempt++)); do
  if docker exec "$qa_database" pg_isready -q -h 127.0.0.1 -U uonify -d uonify; then
    ready=1
    break
  fi
  sleep 1
done
if [ "$ready" != 1 ]; then
  docker logs --tail 30 "$qa_database"
  echo 'PostgreSQL de pruebas no arrancó.' >&2
  exit 1
fi

echo 'Pruebas de autenticación sobre PostgreSQL desechable; migración local 156 incluida.'
docker run --rm --pull=never --platform linux/amd64 \
  --name "$qa_runner" --label "uonify.auth-qa.run=$qa_run" \
  --network "$qa_network" --user 1000:1000 --read-only \
  --cap-drop ALL --security-opt no-new-privileges:true --tmpfs /tmp:size=512m \
  --mount "type=volume,source=$dependency_volume,target=/qa-deps,readonly" \
  --mount "type=volume,source=$qa_secrets,target=/run/uonify,readonly" \
  --mount "type=bind,source=$backend_dir/app,target=/workspace/app,readonly" \
  --mount "type=bind,source=$backend_dir/tests,target=/workspace/tests,readonly" \
  --mount "type=bind,source=$migrations_dir,target=/workspace/migrations,readonly" \
  --workdir /workspace \
  -e PYTHONPATH=/qa-deps:/workspace -e PYTHONDONTWRITEBYTECODE=1 \
  -e UONIFY_ORIGIN=http://127.0.0.1:5173 -e UONIFY_SECRETS_DIR=/run/uonify \
  -e UONIFY_LOGIN_PROVIDER=google -e PGHOST=db -e AWS_EC2_METADATA_DISABLED=true \
  --entrypoint python3.12 "$python_image" \
  -m pytest -p no:cacheprovider -q --tb=short \
  tests/test_auth_entrar.py tests/test_mastererp_connection.py tests/test_mastererp_api.py tests/test_mastererp_localization.py \
  tests/test_cognito_login.py tests/test_erp_recovery.py tests/test_security_cookies.py \
  tests/test_identity_link_history.py tests/test_cognito_email.py tests/test_ecommerce_routes.py tests/test_erp_routes.py
