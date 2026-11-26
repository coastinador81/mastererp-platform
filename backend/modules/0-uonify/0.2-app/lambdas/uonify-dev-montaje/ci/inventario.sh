# Inventario de dpkg y pip de la imagen, sin red (job imagen de uonify-montaje-medida.yml): dpkg-query -W y pip list
# dentro de la imagen, como en Lambda (sin red, raíz de solo lectura, sin capacidades), y ci/comprobar_imagen.py
# inventario con el python3 del runner. Era el run del paso; sale al script en I1a para que el workflow no pase de
# 480 líneas, sin cambiar lo que hace.
# Uso: bash inventario.sh <imagen> <carpeta de la ficha>. Sale con 1 si algo falla.
set -euo pipefail
[ $# -eq 2 ] || { echo "uso: bash inventario.sh <imagen> <carpeta de la ficha>" >&2; exit 2; }
imagen=$1 f=$2 ci=$(dirname "$0")
mkdir -p "$f"
aislado=(--rm --network none --read-only --tmpfs /tmp:rw,nosuid,nodev,size=64m --cap-drop ALL --security-opt no-new-privileges)
docker run "${aislado[@]}" --entrypoint /usr/bin/dpkg-query "$imagen" -W > "$f/dpkg.txt"
docker run "${aislado[@]}" --entrypoint /usr/local/bin/python3 "$imagen" -I -B -m pip --no-cache-dir \
  --disable-pip-version-check list --format=freeze > "$f/pip.txt"
python3 -I "$ci/comprobar_imagen.py" inventario "$f/dpkg.txt" "$f/pip.txt"
