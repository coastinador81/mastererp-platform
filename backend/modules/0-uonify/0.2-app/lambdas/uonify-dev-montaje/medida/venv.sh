# El entorno de medida/ (F2): boto3 y su cierre, fijados por hash en requirements.txt, en un venv aparte. Solo
# ruedas (pip no ejecuta nada al instalar), sin dependencias por su cuenta, pip check y que boto3 y botocore se
# importan (así test_firma no se salta). Lo usan el job pruebas (test_firma, en arm64) y el job medida (antes de
# pedir las credenciales) de uonify-montaje-medida.yml.
# Uso: bash venv.sh <carpeta del venv>
set -euo pipefail
[ "$#" -eq 1 ] || { echo "uso: bash venv.sh <carpeta del venv>" >&2; exit 2; }
aqui=$(cd "$(dirname "$0")" && pwd)
python3 -m venv "$1"
"$1/bin/pip" install --disable-pip-version-check --no-cache-dir --require-hashes --only-binary=:all: --no-deps \
  -r "$aqui/requirements.txt"
"$1/bin/pip" check
"$1/bin/python" -I -c 'import boto3, botocore; print("boto3", boto3.__version__, "botocore", botocore.__version__)'
