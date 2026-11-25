"""Corre DENTRO de la imagen del motor, sin red, en el job imagen de uonify-montaje-medida.yml (F2, pasos 4 y 8).

  docker run -i --network none … --entrypoint /usr/local/bin/python3 <imagen> -I -B - [humo] < ci/en_imagen.py

No entra en la imagen: llega por stdin. Ensaya lo que hace Lambda al arrancar la función, sin llegar a su
Runtime API: importa awslambdaric y su extensión nativa runtime_client (si no carga, awslambdaric la deja en
None sin avisar y la función no arrancaría en Lambda), mira el enlace /work → /tmp/craft/work y lanza el
evento del handler (ping, o humo si se pide con el argumento; lo usa ci/humo.sh), como lo haría awslambdaric
desde el WORKDIR. Imprime una sola línea JSON, con la respuesta bajo el nombre del evento, que comprueba
ci/comprobar_imagen.py con el python3 del runner. Solo biblioteca estándar y lo que lleva la imagen.
"""
import contextlib
import io
import json
import os
import stat
import sys

WORKDIR = '/opt/uonify/motor'
EVENTO = sys.argv[1] if len(sys.argv) > 1 else 'ping'

datos = {}
try:
    import runtime_client  # noqa: F401  (extensión nativa del cliente del Runtime API de Lambda)
    from awslambdaric import __version__, bootstrap, lambda_runtime_client  # noqa: F401
    datos.update(awslambdaric=__version__, runtimeClient=lambda_runtime_client.runtime_client is not None)
except Exception as error:  # el texto es el dato
    datos['awslambdaricError'] = f'{type(error).__name__}: {error}'[:300]
try:
    enlace = os.lstat('/work')
    es_enlace = stat.S_ISLNK(enlace.st_mode)
    datos['work'] = {'enlace': es_enlace, 'destino': os.readlink('/work') if es_enlace else None,
                     'uid': enlace.st_uid}
except OSError as error:
    datos['work'] = {'error': type(error).__name__}
sys.path.insert(0, WORKDIR)  # con -I, ni el WORKDIR ni el directorio actual están en sys.path
log = io.StringIO()
try:
    with contextlib.redirect_stdout(log):
        import handler
        datos[EVENTO] = handler.manejar({'evento': EVENTO}, None)
except Exception as error:
    datos[EVENTO + 'Error'] = f'{type(error).__name__}: {error}'[:300]
datos['log'] = log.getvalue().splitlines()
print(json.dumps(datos))
