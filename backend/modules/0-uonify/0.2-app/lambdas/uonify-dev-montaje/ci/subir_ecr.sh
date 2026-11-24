# Sube git-<sha> a uonify-dev-montaje/motor con el digest probado (job imagen de uonify-montaje-medida.yml):
# solo en un push a dev de la cuenta uonify, con todo en verde y las credenciales de uonify-dev-gha-montaje.
# Etiquetas inmutables: si git-<sha> ya está (un re-run), no se cambia y vale el digest de ECR, que subió un
# run anterior con todo en verde. Si se sube, ECR tiene que dar el mismo digest que la imagen probada.
# Lee IMAGEN, REG, REPO, GITHUB_SHA, GITHUB_OUTPUT y GITHUB_STEP_SUMMARY. Uso: bash subir_ecr.sh (lo lanza el
# workflow, que deja la salida digest= para su resumen).
set -euo pipefail
[[ "$IMAGEN" =~ ^sha256:[0-9a-f]{64}$ && "$GITHUB_SHA" =~ ^[0-9a-f]{40}$ ]] || { echo "::error::IMAGEN o GITHUB_SHA no válidos"; exit 1; }
arn=$(aws sts get-caller-identity --query Arn --output text)
[[ "$arn" == arn:aws:sts::277352717693:assumed-role/uonify-dev-gha-montaje/* ]] || { echo "::error::Identidad inesperada: $arn"; exit 1; }
etiqueta="git-$GITHUB_SHA"
digest() {
  aws ecr describe-images --repository-name "$REPO" --image-ids "imageTag=$etiqueta" \
    --query 'imageDetails[0].imageDigest' --output text 2>/dev/null || true
}
hay=$(digest)
if [[ "$hay" =~ ^sha256:[0-9a-f]{64}$ ]]; then
  echo "::warning::$REPO:$etiqueta ya estaba ($hay, de un run anterior en verde): no se cambia"
else
  aws ecr get-login-password | docker login --username AWS --password-stdin "$REG" >/dev/null
  trap 'docker logout "$REG" >/dev/null 2>&1 || true' EXIT
  docker tag "uonify-ci/motor:$GITHUB_SHA" "$REG/$REPO:$etiqueta"
  docker push --quiet "$REG/$REPO:$etiqueta" >/dev/null
  hay=$(digest)
  [ "$hay" = "$IMAGEN" ] || { echo "::error::ECR da '$hay' y la imagen probada es $IMAGEN"; exit 1; }
fi
echo "digest=$hay" >> "$GITHUB_OUTPUT"
printf -- '- ECR: `%s:%s` = `%s`. Se pone en la función de pruebas con el disparo a mano «configurar».\n' \
  "$REPO" "$etiqueta" "$hay" >> "$GITHUB_STEP_SUMMARY"
echo "Digest para la función de pruebas: $hay"
