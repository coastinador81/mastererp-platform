#!/usr/bin/env bash
# F1.5b: sube la imagen probada a uonify-dev/api y /clips como git-<sha> (etiquetas inmutables) y deja su digest.
# Lo lanza el job imagen de uonify-backend-ci.yml solo en un push a dev de la cuenta uonify, con todo en verde y
# con las credenciales de uonify-dev-gha-build. Entorno: IMAGEN (Id de la imagen probada), REG, GITHUB_SHA,
# GITHUB_OUTPUT y GITHUB_STEP_SUMMARY. Si git-<sha> ya está (un re-run), no se cambia y vale el digest de ECR,
# que subió un run anterior con todo en verde. api y clips tienen que acabar con el mismo digest.
set -euo pipefail
[[ "$IMAGEN" =~ ^sha256:[0-9a-f]{64}$ && "$GITHUB_SHA" =~ ^[0-9a-f]{40}$ ]] || { echo "::error::IMAGEN o GITHUB_SHA no válidos"; exit 1; }
arn=$(aws sts get-caller-identity --query Arn --output text)
[[ "$arn" == arn:aws:sts::277352717693:assumed-role/uonify-dev-gha-build/* ]] || { echo "::error::Identidad inesperada: $arn"; exit 1; }
id_local=$(docker image inspect --format '{{.Id}}' "uonify-ci/api:$GITHUB_SHA")
[ "$id_local" = "$IMAGEN" ] || { echo "::error::uonify-ci/api:$GITHUB_SHA no es la imagen probada ($id_local)"; exit 1; }
etiqueta="git-$GITHUB_SHA" final=""
digest() {  # REPO: digest de git-<sha> en uonify-dev/REPO, o nada si no está
  aws ecr describe-images --repository-name "uonify-dev/$1" --image-ids "imageTag=$etiqueta" \
    --query 'imageDetails[0].imageDigest' --output text 2>/dev/null || true
}
aws ecr get-login-password | docker login --username AWS --password-stdin "$REG" >/dev/null
trap 'docker logout "$REG" >/dev/null 2>&1 || true' EXIT
for repo in api clips; do
  hay=$(digest "$repo")
  if [[ "$hay" =~ ^sha256:[0-9a-f]{64}$ ]]; then
    echo "::warning::uonify-dev/$repo:$etiqueta ya estaba ($hay, de un run anterior en verde): no se cambia"
  else
    docker tag "uonify-ci/api:$GITHUB_SHA" "$REG/uonify-dev/$repo:$etiqueta"
    docker push --quiet "$REG/uonify-dev/$repo:$etiqueta" >/dev/null
    hay=$(digest "$repo")
    [ "$hay" = "$IMAGEN" ] || { echo "::error::ECR da '$hay' en uonify-dev/$repo y la imagen probada es $IMAGEN"; exit 1; }
  fi
  [ -z "$final" ] || [ "$hay" = "$final" ] || { echo "::error::api y clips con digests distintos: $final y $hay"; exit 1; }
  final=$hay
done
echo "digest=$final" >> "$GITHUB_OUTPUT"
printf '### Imagen en ECR (F1.5b)\n\n- uonify-dev/api y /clips, etiqueta `%s`\n- Digest para desplegar: `%s`\n\n' \
  "$etiqueta" "$final" >> "$GITHUB_STEP_SUMMARY"
echo "Digest para desplegar: $final"
