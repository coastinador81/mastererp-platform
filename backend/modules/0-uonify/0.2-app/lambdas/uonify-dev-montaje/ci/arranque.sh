# Arranque de la imagen del motor sin red (job imagen de uonify-montaje-medida.yml; F2, paso 4): filmcraft-cli
# --version y --help, el --version con LD_DEBUG=libs y ci/en_imagen.py, que entra por stdin (awslambdaric con
# su runtime_client nativo, el enlace /work y el ping del handler). Como en Lambda: sin red, raíz de solo
# lectura, sin capacidades y sin root (la imagen corre como 10001). Cada run deja <nombre>.out, .err y .codigo
# en la carpeta, y ci/comprobar_imagen.py los comprueba con el python3 del runner e imprime el resumen.
# Uso: bash arranque.sh <imagen> <carpeta de la ficha> (lo lanza el workflow). Sale con 1 si algo falla.
set -euo pipefail
[ $# -eq 2 ] || { echo "uso: bash arranque.sh <imagen> <carpeta de la ficha>" >&2; exit 2; }
imagen=$1 f=$2 ci=$(dirname "$0")
mkdir -p "$f"
# /tmp con exec, como el de Lambda (docker pone noexec si no se le dice): la CI no es más estricta que Lambda.
aislado=(--rm --network none --read-only --tmpfs /tmp:rw,exec,nosuid,nodev,size=256m --cap-drop ALL --security-opt no-new-privileges)
correr() {  # correr <nombre> <opciones, imagen y argumentos>: salida, errores y código, a la carpeta
  local nombre=$1 codigo=0
  shift
  docker run "${aislado[@]}" "$@" > "$f/$nombre.out" 2> "$f/$nombre.err" || codigo=$?
  echo "$codigo" > "$f/$nombre.codigo"
}
cli=(--entrypoint /opt/filmcraft/bin/filmcraft-cli "$imagen")
correr version "${cli[@]}" --version
correr ayuda "${cli[@]}" --help
correr ld_debug -e LD_DEBUG=libs "${cli[@]}" --version
correr en_imagen -i --entrypoint /usr/local/bin/python3 "$imagen" -I -B - < "$ci/en_imagen.py"
python3 -I "$ci/comprobar_imagen.py" arranque "$f"
