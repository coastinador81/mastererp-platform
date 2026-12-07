# Binario fuera de la imagen (job imagen de uonify-montaje-medida.yml; F0.4, A1): sin arrancar nada, docker cp saca
# filmcraft-cli de la imagen y ci/binario.py lo lee con readelf y objdump del runner. Era el run del paso; sale al
# script en I1a para que el workflow no pase de 480 líneas, sin cambiar lo que hace.
# Uso: bash binario.sh <imagen> <carpeta del binario> <carpeta de la ficha>. Sale con 1 si algo falla.
set -euo pipefail
[ $# -eq 3 ] || { echo "uso: bash binario.sh <imagen> <carpeta del binario> <carpeta de la ficha>" >&2; exit 2; }
imagen=$1 destino=$2 ficha=$3 ci=$(dirname "$0")
mkdir -p "$destino"
cid=$(docker create --network none "$imagen")
docker cp "$cid:/opt/filmcraft/bin/filmcraft-cli" "$destino/filmcraft-cli"
docker rm "$cid" > /dev/null
python3 -I "$ci/binario.py" "$destino/filmcraft-cli" "$ficha"
