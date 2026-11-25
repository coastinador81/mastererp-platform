# Ensayo del evento «montaje» en la imagen recién construida (job imagen de uonify-montaje-medida.yml; F2, paso 9,
# I3b): ci/ensayo.py entra por stdin y monta 4 s (1280×720, 24 fps) con el FilmCraft de la imagen, con entradas PNG
# y WAV servidas desde ficheros por un cubo local (HTTP por loopback) que solo inyecta ese script. El mismo docker
# que el humo (ci/humo.sh): sin red, sin /dev/shm, raíz de solo lectura, /tmp ejecutable de 1 GB (el caso pide
# entradas + 256 MiB + 512 MiB libres), sin capacidades ni root, 2 CPU, 3.008 MB, 1.024 procesos y el perfil
# seccomp que, como Lambda, da EPERM a quien intente poner otro filtro (vía «red-privada»).
# Es un dato para la ficha: el workflow no frena la subida a ECR por él. Deja ensayo.out, .err, .codigo y el
# perfil en la carpeta, y ci/comprobar_imagen.py ensayo los comprueba con el python3 del runner.
# Uso: bash ensayo.sh <imagen> <carpeta de la ficha> (lo lanza el workflow). Sale con 1 si algo falla.
set -euo pipefail
[ $# -eq 2 ] || { echo "uso: bash ensayo.sh <imagen> <carpeta de la ficha>" >&2; exit 2; }
imagen=$1 f=$2 ci=$(dirname "$0")
mkdir -p "$f"
cat > "$f/seccomp-lambda.json" <<'JSON'
{"defaultAction": "SCMP_ACT_ALLOW",
 "syscalls": [
  {"names": ["seccomp"], "action": "SCMP_ACT_ERRNO", "errnoRet": 1},
  {"names": ["prctl"], "action": "SCMP_ACT_ERRNO", "errnoRet": 1,
   "args": [{"index": 0, "value": 22, "op": "SCMP_CMP_EQ"}]}]}
JSON
codigo=0
docker run --rm -i --network none --ipc none --read-only --tmpfs /tmp:rw,exec,nosuid,nodev,mode=1777,size=1g \
  --cap-drop ALL --security-opt no-new-privileges --security-opt "seccomp=$f/seccomp-lambda.json" \
  --cpus 2 --memory 3008m --memory-swap 3008m --pids-limit 1024 \
  --entrypoint /usr/local/bin/python3 "$imagen" -I -B - \
  < "$ci/ensayo.py" > "$f/ensayo.out" 2> "$f/ensayo.err" || codigo=$?
echo "$codigo" > "$f/ensayo.codigo"
python3 -I "$ci/comprobar_imagen.py" ensayo "$f"
