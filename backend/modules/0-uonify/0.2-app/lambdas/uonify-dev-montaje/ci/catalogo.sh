# Catálogo de FilmCraft en la imagen recién construida (job imagen de uonify-montaje-medida.yml; F2, I1a), sin red y a
# 0 USD: qué comandos tiene (filmcraft-cli commands --json), los formatos y los presets de exportación (exec
# export.formats y export --list-presets), los parámetros de file.exportMedia y de export.queue.add (describe) y las
# herramientas MCP (tools/list por stdio). Los nombres salen del código de la CLI (filmcraft-cli/src/main.rs, en
# artifacts/artcraft-analysis-20261018) y de ART-02 (filmcraft-tools.json). Corre como el arranque: sin red, raíz de
# solo lectura, /tmp en tmpfs, sin capacidades y sin root (10001), con HOME y los datos de FilmCraft en /tmp.
# Es un dato de la ficha: guarda la salida, el error y el código de cada orden, y ci/catalogo.py resume (si hay un
# comando propio de unión o de copia sin recodificar, y cuál) sin frenar nunca la subida a ECR (sale con 0).
# Uso: bash catalogo.sh <imagen> <carpeta de la ficha> (lo lanza el workflow). Sale con 2 si faltan argumentos.
set -uo pipefail
[ $# -eq 2 ] || { echo "uso: bash catalogo.sh <imagen> <carpeta de la ficha>" >&2; exit 2; }
imagen=$1 f=$2 ci=$(dirname "$0")
mkdir -p "$f"
aislado=(--rm --network none --read-only --tmpfs /tmp:rw,exec,nosuid,nodev,size=256m --cap-drop ALL
         --security-opt no-new-privileges -e HOME=/tmp --entrypoint /opt/filmcraft/bin/filmcraft-cli)
correr() {  # correr <nombre> <argumentos de filmcraft-cli>: salida, errores y código, a la carpeta
  local nombre=$1 codigo=0
  shift
  # 60 s por orden: con las 5 y el MCP, 390 s como mucho, dentro de los 10 min del paso (si no, frenaría ECR)
  timeout -k 5 60 docker run "${aislado[@]}" "$imagen" "$@" > "$f/$nombre.json" 2> "$f/$nombre.err" || codigo=$?
  echo "$codigo" > "$f/$nombre.codigo"
}
correr comandos --data-dir /tmp/datos commands --json
correr formatos --data-dir /tmp/datos --compact exec export.formats
correr presets --data-dir /tmp/datos export --list-presets
correr exportMedia --data-dir /tmp/datos describe file.exportMedia
correr colaExport --data-dir /tmp/datos describe export.queue.add
codigo=0
printf '%s\n' \
  '{"jsonrpc":"2.0","id":1,"method":"initialize","params":{"protocolVersion":"2025-03-26","capabilities":{},"clientInfo":{"name":"uonify-catalogo","version":"1"}}}' \
  '{"jsonrpc":"2.0","method":"notifications/initialized","params":{}}' \
  '{"jsonrpc":"2.0","id":2,"method":"tools/list","params":{}}' \
  | timeout -k 5 60 docker run -i "${aislado[@]}" "$imagen" mcp > "$f/mcp.json" 2> "$f/mcp.err" || codigo=$?
echo "$codigo" > "$f/mcp.codigo"
python3 -I "$ci/catalogo.py" "$f" || echo "- Catálogo de FilmCraft: ci/catalogo.py no pudo resumir (ver la ficha)."
exit 0
