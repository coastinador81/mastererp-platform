# Humo real del motor en la imagen recién construida (job imagen de uonify-montaje-medida.yml; F2, paso 8): el
# handler monta con el FilmCraft de la imagen 4 s sintéticos, guarda, reabre y exporta ({"evento": "humo"}),
# en un docker lo más parecido a Lambda: sin red (--network none, que no es la VPC: ver abajo), sin /dev/shm
# (--ipc none), raíz de solo lectura y /tmp en tmpfs que admite ejecutar (como el /tmp de Lambda; docker pone
# noexec si no se le dice exec), sin capacidades ni root (10001), 2 CPU, 3.008 MB sin swap, 1.024 procesos y
# un perfil seccomp que, como Lambda (prctl errno 1), da EPERM a quien intente poner otro filtro: el guardián
# tiene que lanzar a FilmCraft por la vía «red-privada». Diferencia que queda: aquí una conexión falla al
# momento (errno 101) y el DNS también; en la VPC el DNS da NXDOMAIN (salvo S3) y el TCP se queda en plazo, así
# que si FilmCraft intentara salir, aquí pasaría y en Lambda esperaría el plazo de cada petición (60 s).
# Es un dato para la ficha: el workflow no frena la subida a ECR por él (el humo que decide es el de Lambda).
# ci/en_imagen.py entra por stdin. Deja humo.out, .err, .codigo y el perfil en la carpeta, y
# ci/comprobar_imagen.py humo los comprueba con el python3 del runner.
# Uso: bash humo.sh <imagen> <carpeta de la ficha> (lo lanza el workflow). Sale con 1 si algo falla.
set -euo pipefail
[ $# -eq 2 ] || { echo "uso: bash humo.sh <imagen> <carpeta de la ficha>" >&2; exit 2; }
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
  --entrypoint /usr/local/bin/python3 "$imagen" -I -B - humo \
  < "$ci/en_imagen.py" > "$f/humo.out" 2> "$f/humo.err" || codigo=$?
echo "$codigo" > "$f/humo.codigo"
python3 -I "$ci/comprobar_imagen.py" humo "$f"
