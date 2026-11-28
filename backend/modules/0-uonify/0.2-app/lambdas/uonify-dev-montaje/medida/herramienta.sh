# Herramienta de medida del motor de montaje (F2, I1a): ffmpeg y ffprobe de medida/herramienta.Dockerfile. Nunca
# entra en la imagen del motor: se construye en el runner del job que la usa y no se sube a ningún registro.
# Uso: bash herramienta.sh construir <carpeta de la caché>   la carga de <carpeta>/herramienta.tar si su etiqueta
#                                                            es el sha256 del Dockerfile; si no, la construye
#                                                            (3 intentos; si no, para) y la guarda ahí
#      bash herramienta.sh vectores <caso> <carpeta del caso> los clips del caso en <carpeta>/vectores
#      bash herramienta.sh criterio <caso> <carpeta del caso> CI-1…CI-13 sobre <carpeta>/final.mp4 (JSON a stdout)
#      bash herramienta.sh autoprueba <carpeta>               la autoprueba del criterio (informe en <carpeta>)
#      bash herramienta.sh autoprueba-e2 lienzos <carpeta>    la de E2: el bloque de los lienzos (I1b-1a, 1080p)
#      bash herramienta.sh autoprueba-e2 4k <carpeta>         la de E2: el bloque del 4K (I1b-1b, K1)
#      bash herramienta.sh autoprueba-e2 tintes|conocidas <carpeta>  la de E2: los 18 tintes (I1b-2a, R2c)
# Siempre corre igual: sin red (--network none), sin bajar nada (--pull never), raíz de solo lectura, /tmp de 2 GB,
# sin capacidades, sin privilegios nuevos y con el uid del runner; medida/ entra de solo lectura y solo la carpeta
# del caso (de solo lectura para el criterio). construir imprime la ficha en Markdown (la versión de ffmpeg, la
# fecha del snapshot, el digest de la base, el Id de la imagen, si vino de la caché y lo que tardó).
# Sale con 1 si algo falla (el criterio, si da FALLA) y con 2 si los argumentos no valen.
set -euo pipefail
medida=$(cd "$(dirname "$0")" && pwd)
receta=$medida/herramienta.Dockerfile
VERSION='ffmpeg version 7.1.5-0+deb13u1 '
uso() { sed -n '3,11p' "$0" | sed 's/^# //' >&2; exit 2; }
huella() { if command -v sha256sum > /dev/null; then sha256sum "$1"; else shasum -a 256 "$1"; fi | cut -c1-64; }
sha=$(huella "$receta")
imagen=uonify-herramienta:${sha:0:16}
aislado=(--rm --pull never --network none --read-only --tmpfs /tmp:rw,nosuid,nodev,size=2g --cap-drop ALL
         --security-opt no-new-privileges --pids-limit 512 --user "$(id -u):$(id -g)" -e HOME=/tmp -e TMPDIR=/tmp
         -v "$medida:/medida:ro")
etiqueta() { docker image inspect --format '{{ index .Config.Labels "uonify.herramienta.dockerfile" }}' "$imagen" \
  2> /dev/null || true; }
tres() {  # tres <qué> <orden…>: hasta 3 intentos, con 30 y 60 s entre ellos; si no, para
  local que=$1 intento
  shift
  for intento in 1 2 3; do
    "$@" && return 0
    [ "$intento" = 3 ] || { echo "::warning::$que: falló el intento $intento" >&2; sleep $((30 * intento)); }
  done
  echo "::error::$que: falló 3 veces (snapshot.debian.org o Docker Hub). Se para: no hay plan B." >&2
  exit 1
}

crear() {  # el build, sin contexto: el Dockerfile entra por stdin en cada intento
  docker build --provenance=false --sbom=false --label "uonify.herramienta.dockerfile=$sha" -t "$imagen" - < "$receta"
}

construir() {
  local cache=$1 inicio origen='' base
  inicio=$(date +%s)
  mkdir -p "$cache"
  if [ -f "$cache/herramienta.tar" ]; then
    docker load -q -i "$cache/herramienta.tar" > /dev/null || true
    if [ "$(etiqueta)" = "$sha" ]; then origen='caché'; else
      echo "::warning::La caché no es de este herramienta.Dockerfile: se construye de nuevo." >&2
      rm -f "$cache/herramienta.tar"
    fi
  fi
  if [ -z "$origen" ]; then
    base=$(sed -n 's/^FROM \([^ ]*\).*$/\1/p' "$receta")
    [[ "$base" =~ ^docker\.io/library/python:3\.12-slim@sha256:[0-9a-f]{64}$ ]] || { echo "::error::Base no válida" >&2; exit 1; }
    docker image inspect "$base" > /dev/null 2>&1 || tres 'Bajar la base' docker pull --quiet "$base"
    tres 'Construir la herramienta' crear
    docker save -o "$cache/herramienta.tar" "$imagen"
    origen='construida'
  fi
  [ "$(etiqueta)" = "$sha" ] || { echo "::error::La herramienta no lleva la etiqueta de su Dockerfile" >&2; exit 1; }
  linea=$(docker run "${aislado[@]}" "$imagen" ffmpeg -hide_banner -version | head -n 1)
  [[ "$linea" == "$VERSION"* ]] || { echo "::error::ffmpeg no es la versión fijada: $linea" >&2; exit 1; }
  docker run "${aislado[@]}" "$imagen" ffprobe -hide_banner -version | head -n 1 | grep -q "^ffprobe ${VERSION#ffmpeg }" \
    || { echo "::error::ffprobe no es la versión fijada" >&2; exit 1; }
  echo "### Herramienta de medida ($origen en $(( $(date +%s) - inicio )) s)"
  echo "- $linea"
  echo "- Snapshot de Debian $(sed -n 's/.*s=\([0-9T]*Z\);.*/\1/p' "$receta"); base \`$(sed -n 's/^FROM .*@\(sha256:[0-9a-f]*\).*$/\1/p' "$receta")\`"
  echo "- Id \`$(docker image inspect --format '{{.Id}}' "$imagen")\`; herramienta.Dockerfile sha256 \`$sha\`"
}

[ $# -ge 1 ] || uso
accion=$1
shift
case "$accion" in
  construir) [ $# -eq 1 ] || uso; construir "$1" ;;
  vectores)
    [ $# -eq 2 ] || uso
    mkdir -p "$2"
    docker run "${aislado[@]}" -v "$(cd "$2" && pwd):/caso" "$imagen" python3 -I -B /medida/vectores.py "$1" /caso ;;
  criterio)
    [ $# -eq 2 ] || uso
    docker run "${aislado[@]}" -v "$(cd "$2" && pwd):/caso:ro" "$imagen" python3 -I -B /medida/criterio.py "$1" /caso ;;
  autoprueba)
    [ $# -eq 1 ] || uso
    mkdir -p "$1"
    docker run "${aislado[@]}" -v "$(cd "$1" && pwd):/trabajo" "$imagen" python3 -I -B /medida/autoprueba.py /trabajo ;;
  autoprueba-e2)
    [ $# -eq 2 ] || uso
    case "$1" in
      lienzos) modulo=autoprueba_e2.py ;;
      4k) modulo=autoprueba_4k.py ;;
      tintes|conocidas) modulo=autoprueba_tintes.py ;;
      *) uso ;;
    esac
    mkdir -p "$2"
    docker run "${aislado[@]}" -v "$(cd "$2" && pwd):/trabajo" "$imagen" \
      python3 -I -B "/medida/$modulo" "$1" /trabajo ;;
  *) uso ;;
esac
