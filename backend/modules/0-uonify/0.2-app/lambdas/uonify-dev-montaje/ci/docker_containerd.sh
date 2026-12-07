# Motor de Docker y almacén containerd del runner (job imagen de uonify-montaje-medida.yml), como la CI del
# backend: con el almacén containerd, el Id de la imagen es el sha256 de su manifiesto (Id = Digest). Usa sudo;
# el workflow solo corre en runners alojados por GitHub (su guarda). Lee DOCKER_ESPERADO, BUILDKIT_ESPERADO y
# DOCKERD_SHA256_ESPERADO del workflow: si el motor del runner cambia, avisa y construye igual.
# Uso: bash docker_containerd.sh (lo lanza el workflow; deja la cabecera del resumen en GITHUB_STEP_SUMMARY).
set -euo pipefail
servidor=$(docker version --format '{{.Server.Version}}')
inspeccion=$(docker buildx inspect default)
driver=$(sed -nE 's/^Driver:[[:space:]]*//p' <<< "$inspeccion" | head -n 1)
buildkit=$(sed -nE 's/^BuildKit version:[[:space:]]*//p' <<< "$inspeccion" | head -n 1)
dockerd=$(sha256sum "$(command -v dockerd)" | cut -d' ' -f1)
[ "$driver" = docker ] || { echo "::error::El builder default no usa el driver docker: $driver"; exit 1; }
if [ "$servidor" != "$DOCKER_ESPERADO" ] || [ "$buildkit" != "$BUILDKIT_ESPERADO" ] || [ "$dockerd" != "$DOCKERD_SHA256_ESPERADO" ]; then
  echo "::warning::El motor del runner ha cambiado: Docker $servidor (probado $DOCKER_ESPERADO), BuildKit $buildkit (probado $BUILDKIT_ESPERADO), dockerd $dockerd. Se construye igual."
fi
# Con el almacén containerd, el Id es el sha256 del manifiesto. Va antes de cualquier pull o build.
sudo python3 -I -c '
import json, os
p = "/etc/docker/daemon.json"
cfg = json.load(open(p)) if os.path.exists(p) else {}
cfg.setdefault("features", {})["containerd-snapshotter"] = True
os.makedirs(os.path.dirname(p), exist_ok=True)
json.dump(cfg, open(p, "w"), indent=2)
'
sudo systemctl restart docker || { sudo journalctl -u docker --no-pager -n 60; exit 1; }
for _ in $(seq 1 30); do docker info >/dev/null 2>&1 && break; sleep 1; done
almacen=$(docker info --format '{{json .DriverStatus}}')
[[ "$almacen" == *io.containerd.snapshotter.v1* ]] || { echo "::error::El almacén no es containerd: $almacen"; exit 1; }
printf '### Motor de montaje · imagen arm64\n\n- Docker %s, BuildKit %s, almacén containerd\n' "$servidor" "$buildkit" >> "$GITHUB_STEP_SUMMARY"
