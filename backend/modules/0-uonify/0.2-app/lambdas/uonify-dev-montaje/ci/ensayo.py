"""Ensayo del evento «montaje» DENTRO de la imagen del motor, sin red (job imagen de uonify-montaje-medida.yml; F2,
paso 9, I3b). Lo lanza ci/ensayo.sh:

  docker run -i --network none … --entrypoint /usr/local/bin/python3 <imagen> -I -B - < ci/ensayo.py

No entra en la imagen: llega por stdin. Monta 4 s a 1280×720 y 24 fps con el FilmCraft de la imagen: un PNG
(V1) y un WAV (A1) generados como en el humo (handler.png y handler.wav), con un documento de control con la
forma de _control_document() del lanzador. Las entradas y las salidas van por un «cubo» de ficheros: HTTP por
loopback (127.0.0.1) que sirve ficheros de una carpeta de /tmp y guarda lo que recibe, con un ETag como el de S3.
Solo este script lo inyecta, con el parámetro conectar de montaje.manejar: ni el evento ni el entorno pueden
pedirlo, y la imagen no tiene interruptor. Las URL del evento son las de producción (https al host del cubo de
pruebas, con una firma falsa), y pasan por contrato.py y transporte.py de verdad. Después mira lo que quedó en el
cubo: el MP4 (su sha256 y mp4_check), el .fcproj, recibo.json (igual que la respuesta y de menos de 64 KB) y que
ni la respuesta, ni el log, ni el recibo llevan una URL o la firma. Imprime una sola línea JSON, que comprueba
ci/comprobar_imagen.py ensayo. Las pruebas cargan este fichero como módulo y usan Cubo y evento(), sin la imagen.
Solo biblioteca estándar y lo que lleva la imagen.
"""
import collections
import contextlib
import hashlib
import http.client
import http.server
import io
import json
import os
import shutil
import sys
import tempfile
import threading
import urllib.parse
import uuid

WORKDIR = '/opt/uonify/motor'
HOST = 'uonify-dev-montaje-medida-277352717693-eu-west-1.s3.eu-west-1.amazonaws.com'
TICKS = 254_016_000_000
FIRMA = hashlib.sha256(b'firma falsa del ensayo').hexdigest()
SESION = 'SesionFalsaDelEnsayo' + 'k' * 44
CONSULTA = ('X-Amz-Algorithm=AWS4-HMAC-SHA256&X-Amz-Credential=ENSAYO%2F20261125%2Feu-west-1%2Fs3%2Faws4_request'
            '&X-Amz-Date=20261125T120000Z&X-Amz-Expires=3600&X-Amz-SignedHeaders=host'
            f'&X-Amz-Security-Token={SESION}&X-Amz-Signature={FIRMA}')
PROHIBIDOS = ('https://', 'X-Amz-', FIRMA, SESION, 'ENSAYO%2F', CONSULTA)
PROYECTO, SALIDA, RECIBO = 'out/filmcraft/timeline.fcproj', 'out/filmcraft/final.mp4', 'recibo.json'
LIMITES = {'plazoSegundos': 300, 'salidaBytes': 256 << 20, 'ficheros': 256, 'hilos': 256}


class Cubo:
    """HTTP en 127.0.0.1 sobre la carpeta: GET sirve <carpeta>/<ruta de la URL sin la consulta> (404 si no está) y
    PUT la guarda, con ETag "<md5>". estados[ruta] es una lista de estados que se dan antes (p. ej. [500]: un 5xx
    y después bien); pedidas anota (método, ruta). conectar(host, plazo) es la conexión que se inyecta a transporte:
    HTTP a este puerto, para cualquier host (contrato.py ya lo validó)."""

    def __init__(self, carpeta):
        self.carpeta, self.estados, self.pedidas, cubo = os.path.realpath(carpeta), {}, [], self

        class Manejador(http.server.BaseHTTPRequestHandler):
            def do_GET(self):
                cubo.atender(self)

            do_PUT = do_GET

            def log_message(self, *_):
                pass

        self.http = http.server.ThreadingHTTPServer(('127.0.0.1', 0), Manejador)
        self.http.daemon_threads = True
        self.puerto = self.http.server_port
        threading.Thread(target=self.http.serve_forever, kwargs={'poll_interval': 0.05}, daemon=True).start()

    def conectar(self, host, plazo):
        return http.client.HTTPConnection('127.0.0.1', self.puerto, timeout=plazo)

    def fichero(self, ruta):
        destino = os.path.realpath(os.path.join(self.carpeta, ruta.lstrip('/')))
        return destino if destino.startswith(self.carpeta + os.sep) else None

    def atender(self, m):
        ruta = urllib.parse.unquote(urllib.parse.urlsplit(m.path).path)
        largo = int(m.headers.get('Content-Length') or 0)
        cuerpo = m.rfile.read(largo) if m.command == 'PUT' else b''
        self.pedidas.append((m.command, ruta))
        forzados, destino = self.estados.get(ruta), self.fichero(ruta)
        if forzados:
            estado, datos, cabeceras = forzados.pop(0), b'', {}
        elif destino is None:
            estado, datos, cabeceras = 403, b'', {}
        elif m.command == 'PUT':
            os.makedirs(os.path.dirname(destino), exist_ok=True)
            with open(destino, 'wb') as fichero:
                fichero.write(cuerpo)
            estado, datos, cabeceras = 200, b'', {'ETag': f'"{hashlib.md5(cuerpo).hexdigest()}"'}
        elif os.path.isfile(destino):
            with open(destino, 'rb') as fichero:
                estado, datos, cabeceras = 200, fichero.read(), {}
        else:
            estado, datos, cabeceras = 404, b'', {}
        m.send_response(estado)
        for clave, valor in {**cabeceras, 'Content-Length': str(len(datos))}.items():
            m.send_header(clave, valor)
        m.end_headers()
        m.wfile.write(datos)

    def cerrar(self):
        self.http.shutdown()
        self.http.server_close()


def url(clave):
    return f'https://{HOST}/{clave}?{CONSULTA}'


def huella(datos):
    return hashlib.sha256(datos).hexdigest()


def canonico(valor):
    """El JSON canónico del lanzador (_canonical_bytes): claves ordenadas, sin espacios, UTF-8 y sin NaN."""
    return json.dumps(valor, ensure_ascii=False, sort_keys=True, separators=(',', ':'), allow_nan=False).encode()


def evento(carpeta, png, wav, prefijo='ensayo', limites=None, cancelar=True):
    """El evento «montaje» del ensayo: genera en <carpeta>/<prefijo>/entradas el PNG (png(ruta)) y el WAV (wav(ruta))
    y arma el documento de control con la forma de _control_document(): 4 s a 1280×720 y 24 fps, V1 con la imagen y
    A1 con el audio, una media_import con las dos rutas, file.saveAs y file.exportMedia con wait true."""
    entradas, rutas = [], []
    for nombre, generar, extension in (('imagen', png, 'png'), ('audio', wav, 'wav')):
        activo = str(uuid.uuid5(uuid.NAMESPACE_URL, f'uonify:ensayo:{nombre}'))
        origen = os.path.join(carpeta, prefijo, 'entradas', f'{nombre}.{extension}')
        os.makedirs(os.path.dirname(origen), exist_ok=True)
        generar(origen)
        with open(origen, 'rb') as fichero:
            datos = fichero.read()
        entradas.append({'relativePath': f'{activo}-r1.{extension}', 'expectedSha256': huella(datos),
                         'expectedBytes': len(datos), 'getUrl': url(f'{prefijo}/entradas/{nombre}.{extension}'),
                         'assetId': activo})
        rutas.append('/work/inputs/' + entradas[-1]['relativePath'])
    lienzo = {'width': 1280, 'height': 720, 'fps': 24.0}
    colocar = [{'id': 'timeline.place', 'params': {'item': f'asset:{e["assetId"]}', 'track': pista, 'seconds': 0.0,
                                                   'duration': 4 * TICKS, 'video': video, 'audio': not video}}
               for e, pista, video in ((entradas[0], 'V1', True), (entradas[1], 'A1', False))]
    comandos = [{'id': 'file.newSequence', 'params': {'name': 'UonifyCraft', **lienzo, 'sampleRate': 48000,
                                                      'video': 2, 'audio': 2}},
                {'id': 'media_import', 'params': {'paths': rutas}}, *colocar,
                {'id': 'file.saveAs', 'params': {'path': '/work/' + PROYECTO}},
                {'id': 'file.exportMedia', 'params': {'path': '/work/' + SALIDA, 'format': 'h264', **lienzo,
                                                      'audio': True, 'hardwareEncoding': 'off', 'wait': True}}]
    documento = {'schemaVersion': 1, 'jobId': str(uuid.uuid4()), 'jobBindingSha256': huella(b'binding del ensayo'),
                 'adapterPlanSha256': huella(b'plan del ensayo'), 'commands': comandos,
                 'nativeProjectRelativePath': PROYECTO, 'outputRelativePath': SALIDA}
    resultado = {'evento': 'montaje', 'dispatchId': str(uuid.uuid4()), 'attemptId': str(uuid.uuid4()),
                 'controlDocument': documento, 'controlSha256': huella(canonico(documento)), 'inputs': entradas,
                 'expectedOutputs': [{'relativePath': r, 'putUrl': url(f'{prefijo}/salidas/{r.rsplit("/")[-1]}')}
                                     for r in (SALIDA, PROYECTO, RECIBO)],
                 'limites': dict(limites or LIMITES)}
    if cancelar:
        resultado['cancelUrl'] = url(f'{prefijo}/marcas/cancelar')
    return resultado


def revisar(carpeta, respuesta, log, mp4_check, prefijo='ensayo'):
    """Lo que quedó en el cubo frente a la respuesta: el MP4 (sha256, bytes y mp4_check de 1280×720, 24 fps y 96±1),
    el .fcproj, recibo.json (igual que la respuesta, sin subidaRecibo, y de menos de 64 KB) y ningún texto con una
    URL o la firma."""
    salidas, subidas = os.path.join(carpeta, prefijo, 'salidas'), respuesta.get('subidas') or {}
    datos = {}
    for clave, nombre in (('mp4', 'final.mp4'), ('proyecto', 'timeline.fcproj'), ('recibo', 'recibo.json')):
        try:
            with open(os.path.join(salidas, nombre), 'rb') as fichero:
                datos[clave] = fichero.read()
        except OSError:
            datos[clave] = None
    esperado = (respuesta.get('subidaRecibo') or {}).get('sha256')
    try:
        recibo = json.loads(datos['recibo']) if datos['recibo'] else None
    except ValueError:
        recibo = None
    sin = {k: v for k, v in respuesta.items() if k != 'subidaRecibo'}
    textos = [json.dumps(respuesta, ensure_ascii=False), *log, (datos['recibo'] or b'').decode('utf-8', 'replace')]
    return {
        'mp4': {x: datos[x] is not None and huella(datos[x]) == (subidas.get(x) or {}).get('sha256')
                for x in ('mp4', 'proyecto')},
        'mp4Check': mp4_check.comprobar(os.path.join(salidas, 'final.mp4'), 1280, 720, 24, 96)['ok']
        if datos['mp4'] else False,
        'recibo': {'subido': datos['recibo'] is not None and huella(datos['recibo']) == esperado,
                   'bytes': len(datos['recibo'] or b''), 'igual': recibo == json.loads(json.dumps(sin))},
        'sinUrlNiFirma': not [x for x in PROHIBIDOS for t in textos if x in t],
    }


def main():
    sys.path.insert(0, WORKDIR)  # con -I, ni el WORKDIR ni el directorio actual están en sys.path
    datos, log, carpeta, cubo = {}, io.StringIO(), None, None
    try:
        import handler  # comprueba la huella del binario, como en Lambda
        import montaje
        import mp4_check
        # El cubo, en el /tmp del motor (en la imagen, lo único escribible) y antes del evento: no es un resto suyo.
        carpeta = tempfile.mkdtemp(prefix='cubo-ensayo-', dir=os.path.dirname(os.path.dirname(handler.TRABAJO)))
        cubo = Cubo(carpeta)
        ev = evento(carpeta, handler.png, handler.wav)
        with contextlib.redirect_stdout(log):
            datos['ensayo'] = montaje.manejar(ev, None, handler, montaje.arranque(), conectar=cubo.conectar)
        datos['pedidas'] = dict(collections.Counter(f'{m} {r.rsplit("/", 2)[-2]}' for m, r in cubo.pedidas))
        datos['cubo'] = revisar(carpeta, datos['ensayo'], log.getvalue().splitlines(), mp4_check)
    except Exception as error:  # el texto es el dato
        datos['ensayoError'] = f'{type(error).__name__}: {error}'[:300]
    finally:
        if cubo is not None:
            cubo.cerrar()
        if carpeta is not None:
            shutil.rmtree(carpeta, ignore_errors=True)
    datos['log'] = log.getvalue().splitlines()
    print(json.dumps(datos, ensure_ascii=False))


if __name__ == '__main__':
    main()
