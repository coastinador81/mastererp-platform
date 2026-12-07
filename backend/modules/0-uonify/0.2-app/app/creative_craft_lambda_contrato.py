"""Contrato del evento «montaje» en app/ (F3.1): gemelo exacto de lambdas/uonify-dev-montaje/contrato.py.

Es la copia canónica que el lanzador usa en app/ para CONSTRUIR y VALIDAR el evento «montaje» antes de
invocar la Lambda; creative_craft_lambda_event.py construye el evento y lo pasa por validar(). «La lleva a
app/ sin rehacerla»: el cuerpo es idéntico al de la Lambda (un `diff` lo confirma), solo cambia esta
cabecera. Módulo PURO de biblioteca estándar, inerte: no se importa en el arranque, en settings, en workers
ni en rutas. Solo DEV: CUBO y HOSTS apuntan al bucket de pruebas; parametrizarlos es trabajo posterior.
La forma es la de F0.5 (artifacts/montaje-lambda-20261118/veredictos/F0.5-artcraft.json, línea 18):
- {"evento": "montaje"}, dispatchId y attemptId (UUID canónicos);
- controlDocument, tal cual lo da _control_document() del lanzador (creative_craft_launcher_postgres.py:176):
  schemaVersion 1, jobId, jobBindingSha256, adapterPlanSha256, commands, nativeProjectRelativePath y
  outputRelativePath; y controlSha256, el sha256 de su JSON canónico (el del lanzador), que aquí se recalcula;
- inputs, de 1 a 64: relativePath (un nombre seguro dentro de /work/inputs), expectedSha256, expectedBytes
  (2 GiB como mucho cada una y entre todas, como la autoridad del lanzador), getUrl y assetId, que casa cada
  ruta con su «asset:<uuid>»;
- expectedOutputs: exactamente el .fcproj, el MP4 y recibo.json, cada uno con su putUrl, sin repetir;
- cancelUrl, opcional: la marca de cancelación;
- limites: plazoSegundos (30 a 1.740), salidaBytes (4,5 GiB como mucho), ficheros (256 a 1.024), hilos (1 a
  900) y nucleos (1 a 6, opcional). Además, plazoSegundos + margen no pasa de 1.770 s, con
  margen = salidaBytes / (40 MB/s) × 2 + 60 s: subir con un reintento y cerrar antes del Timeout de 1.800 s.
Rechaza claves de más en todos los niveles. Los comandos son solo los 7 del adaptador (craft_adapter.py,
líneas 122-165), con sus claves y en su orden: file.newSequence; media_import, que importa cada entrada una
vez y nada más; timeline.place (con sourceIn y sourceOut opcionales, enteros ≥ 0 en ticks), clip.audioGain
de clips ya colocados y mixer.setKeyframe; file.saveAs y, al final, file.exportMedia con el mismo lienzo.
Ninguna ruta sale de /work: las de media_import son las de inputs, y saveAs y exportMedia, las fijas del
adaptador. Como mucho, 2.000 comandos.
URL: solo https, el puerto 443 o ninguno, ASCII visible, sin usuario, contraseña, fragmento, @ ni barra
invertida, y el host EXACTO de HOSTS, una lista fija en el código que el evento no cambia. En el host
regional, solo el cubo de pruebas (estilo ruta). La ruta, antes de «?», lleva una clave no vacía y ningún
segmento vacío, «.» ni «..» (tampoco con %2e). Ningún error lleva valores del evento: solo el campo y la
regla, así que nunca copia una URL firmada. Los errores salen sin excepciones encadenadas.
"""
import hashlib
import json
import math
import re

CUBO = 'uonify-dev-montaje-medida-277352717693-eu-west-1'
HOST_CUBO = CUBO + '.s3.eu-west-1.amazonaws.com'
HOST_REGIONAL = 's3.eu-west-1.amazonaws.com'
HOSTS = frozenset((HOST_CUBO, HOST_REGIONAL))
COMANDOS = ('file.newSequence', 'media_import', 'timeline.place', 'clip.audioGain', 'mixer.setKeyframe',
            'file.saveAs', 'file.exportMedia')
# Claves de cada comando, como las escribe craft_adapter.py; timeline.place admite además sourceIn y sourceOut.
CLAVES = {
    'file.newSequence': frozenset(('name', 'width', 'height', 'fps', 'sampleRate', 'video', 'audio')),
    'media_import': frozenset(('paths',)),
    'timeline.place': frozenset(('item', 'track', 'seconds', 'duration', 'video', 'audio')),
    'clip.audioGain': frozenset(('clips', 'mode', 'db')),
    'mixer.setKeyframe': frozenset(('strip', 'lane', 'time', 'value')),
    'file.saveAs': frozenset(('path',)),
    'file.exportMedia': frozenset(('path', 'format', 'width', 'height', 'fps', 'audio', 'hardwareEncoding', 'wait')),
}
OPCIONALES = {'timeline.place': frozenset(('sourceIn', 'sourceOut'))}
# Fases en las que puede ir cada comando y la fase que deja: 0 inicio, 1 secuencia, 2 importar, 3 colocar,
# 4 guardado y 5 exportado (el final).
FASES = {'file.newSequence': ((0,), 1), 'media_import': ((1, 2), 2), 'timeline.place': ((2, 3), 3),
         'clip.audioGain': ((3,), 3), 'mixer.setKeyframe': ((3,), 3), 'file.saveAs': ((3,), 4),
         'file.exportMedia': ((4,), 5)}
EVENTO = frozenset(('evento', 'dispatchId', 'attemptId', 'controlDocument', 'controlSha256', 'inputs',
                    'expectedOutputs', 'limites'))
DOCUMENTO = frozenset(('schemaVersion', 'jobId', 'jobBindingSha256', 'adapterPlanSha256', 'commands',
                       'nativeProjectRelativePath', 'outputRelativePath'))
ENTRADA = frozenset(('relativePath', 'expectedSha256', 'expectedBytes', 'getUrl', 'assetId'))
SALIDA_ESPERADA = frozenset(('relativePath', 'putUrl'))
LIMITES = frozenset(('plazoSegundos', 'salidaBytes', 'ficheros', 'hilos'))
PISTAS = ('V1', 'V2', 'A1', 'A2')
TICKS_POR_SEGUNDO = 254_016_000_000
MAX_SEGUNDOS = 4 * 3600
MAX_TICKS = MAX_SEGUNDOS * TICKS_POR_SEGUNDO
RAIZ_ENTRADAS = '/work/inputs/'
PROYECTO, SALIDA, RECIBO = 'out/filmcraft/timeline.fcproj', 'out/filmcraft/final.mp4', 'recibo.json'
MAX_ENTRADAS, MAX_COMANDOS = 64, 2000
GIB = 1024 ** 3
MAX_BYTES_ENTRADA = MAX_BYTES_ENTRADAS = 2 * GIB
MAX_SALIDA = 9 * GIB // 2
PLAZO_MINIMO, PLAZO_MAXIMO = 30, 1740
PLAZO_TOTAL, MARGEN_FIJO, RITMO_SUBIDA = 1770, 60, 40_000_000
MAX_URL = 8192

UUID = re.compile(r'[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}')
SHA = re.compile(r'[0-9a-f]{64}')
NOMBRE = re.compile(r'[A-Za-z0-9][A-Za-z0-9._-]{0,127}')
VISIBLE = re.compile(r'[\x21-\x7e]+')
PUNTO = re.compile(r'%2[eE]')


class ErrorContrato(ValueError):
    """El evento no cumple el contrato. El texto dice el campo y la regla, nunca un valor del evento."""


def _falla(donde, regla):
    raise ErrorContrato(f'{donde}: {regla}')


def canonico(valor):
    """El JSON canónico del lanzador (_canonical_bytes): claves ordenadas, sin espacios, UTF-8 y sin NaN."""
    return json.dumps(valor, ensure_ascii=False, sort_keys=True, separators=(',', ':'),
                      allow_nan=False).encode('utf-8')


def huella(valor):
    return hashlib.sha256(canonico(valor)).hexdigest()


def margen_subida(salida_bytes):
    """Segundos que se reservan para subir salida_bytes con un reintento y cerrar: bytes / 40 MB/s × 2 + 60."""
    return salida_bytes * 2 / RITMO_SUBIDA + MARGEN_FIJO


def _objeto(valor, donde, claves, opcionales=frozenset()):
    if not isinstance(valor, dict):
        _falla(donde, 'no es un objeto')
    presentes = set(valor)
    if not claves <= presentes:
        _falla(donde, 'faltan claves')
    if not presentes <= claves | opcionales:
        _falla(donde, 'claves de más')
    return valor


def _texto(valor, donde, opciones, regla='valor no admitido'):
    if not isinstance(valor, str) or valor not in opciones:
        _falla(donde, regla)
    return valor


def _entero(valor, donde, minimo, maximo):
    if type(valor) is not int or not minimo <= valor <= maximo:
        _falla(donde, f'no es un entero de {minimo} a {maximo}')
    return valor


def _numero(valor, donde, minimo, maximo):
    if type(valor) is int:
        bien = minimo <= valor <= maximo
    else:
        bien = type(valor) is float and math.isfinite(valor) and minimo <= valor <= maximo
    if not bien:
        _falla(donde, f'no es un número de {minimo} a {maximo}')
    return valor


def _booleano(valor, donde):
    if type(valor) is not bool:
        _falla(donde, 'no es booleano')
    return valor


def _patron(valor, donde, patron, regla):
    if not isinstance(valor, str) or not patron.fullmatch(valor):
        _falla(donde, regla)
    return valor


def _lista(valor, donde, minimo, maximo):
    if not isinstance(valor, list) or not minimo <= len(valor) <= maximo:
        _falla(donde, f'no es una lista de {minimo} a {maximo}')
    return valor


def partes_url(url, donde='url'):
    """(host, ruta con su consulta) de una URL admitida. Si no, ErrorContrato, sin nada de la URL."""
    if not isinstance(url, str) or len(url) > MAX_URL or not VISIBLE.fullmatch(url):
        _falla(donde, 'no es una URL de ASCII visible')
    if not url.startswith('https://'):
        _falla(donde, 'solo https')
    for signo, regla in (('#', 'lleva fragmento'), ('@', 'lleva usuario o @'), ('\\', 'lleva barra invertida')):
        if signo in url:
            _falla(donde, regla)
    autoridad, barra, resto = url[len('https://'):].partition('/')
    host, dos_puntos, puerto = autoridad.partition(':')
    if host not in HOSTS:
        _falla(donde, 'host no admitido')
    if dos_puntos and puerto != '443':
        _falla(donde, 'solo el puerto 443')
    if not barra:
        _falla(donde, 'no tiene ruta')
    ruta = '/' + resto
    segmentos = ruta.partition('?')[0].split('/')[1:]
    if host == HOST_REGIONAL:
        if segmentos[:1] != [CUBO]:
            _falla(donde, 'en el host regional, solo el cubo de pruebas')
        segmentos = segmentos[1:]
    if not ''.join(segmentos):
        _falla(donde, 'sin clave en la ruta')
    if any(PUNTO.sub('.', x) in ('', '.', '..') for x in segmentos):
        _falla(donde, 'segmento vacío, «.» o «..» en la ruta')
    return host, ruta


def _documento(documento):
    _objeto(documento, 'controlDocument', DOCUMENTO)
    _entero(documento['schemaVersion'], 'controlDocument.schemaVersion', 1, 1)
    _patron(documento['jobId'], 'controlDocument.jobId', UUID, 'no es un UUID canónico')
    for clave in ('jobBindingSha256', 'adapterPlanSha256'):
        _patron(documento[clave], f'controlDocument.{clave}', SHA, 'no es un sha256 en hex')
    _texto(documento['nativeProjectRelativePath'], 'controlDocument.nativeProjectRelativePath', (PROYECTO,),
           'no es la ruta del adaptador')
    _texto(documento['outputRelativePath'], 'controlDocument.outputRelativePath', (SALIDA,),
           'no es la ruta del adaptador')


def _entradas(entradas):
    """{assetId: ruta en /work/inputs} de las entradas."""
    _lista(entradas, 'inputs', 1, MAX_ENTRADAS)
    rutas, total = {}, 0
    for indice, entrada in enumerate(entradas):
        donde = f'inputs[{indice}]'
        _objeto(entrada, donde, ENTRADA)
        relativa = _patron(entrada['relativePath'], donde + '.relativePath', NOMBRE,
                           'no es un nombre seguro dentro de /work/inputs')
        _patron(entrada['expectedSha256'], donde + '.expectedSha256', SHA, 'no es un sha256 en hex')
        total += _entero(entrada['expectedBytes'], donde + '.expectedBytes', 1, MAX_BYTES_ENTRADA)
        partes_url(entrada['getUrl'], donde + '.getUrl')
        activo = _patron(entrada['assetId'], donde + '.assetId', UUID, 'no es un UUID canónico')
        ruta = RAIZ_ENTRADAS + relativa
        if activo in rutas or ruta in rutas.values():
            _falla(donde, 'assetId o relativePath repetido')
        rutas[activo] = ruta
    if total > MAX_BYTES_ENTRADAS:
        _falla('inputs', 'pasan de 2 GiB entre todas')
    return rutas


def _item(valor, donde, validos):
    if not isinstance(valor, str) or not valor.startswith('asset:') or valor[len('asset:'):] not in validos:
        _falla(donde, 'no es «asset:<uuid>» de una entrada colocada o declarada')
    return valor[len('asset:'):]


def _lienzo(params, donde):
    return (_entero(params['width'], donde + '.width', 16, 16384),
            _entero(params['height'], donde + '.height', 16, 16384),
            _numero(params['fps'], donde + '.fps', 1, 240))


def _secuencia(params, donde, estado):
    _texto(params['name'], donde + '.name', ('UonifyCraft',))
    estado['lienzo'] = _lienzo(params, donde)
    _entero(params['sampleRate'], donde + '.sampleRate', 48000, 48000)
    _entero(params['video'], donde + '.video', 2, 2)
    _entero(params['audio'], donde + '.audio', 2, 2)


def _importar(params, donde, estado):
    for indice, ruta in enumerate(_lista(params['paths'], donde + '.paths', 1, MAX_ENTRADAS)):
        if not isinstance(ruta, str) or ruta not in estado['disponibles']:
            _falla(f'{donde}.paths[{indice}]', 'no es la ruta de una entrada en /work/inputs')
        if ruta in estado['importadas']:
            _falla(f'{donde}.paths[{indice}]', 'entrada importada dos veces')
        estado['importadas'].add(ruta)


def _colocar(params, donde, estado):
    activo = _item(params['item'], donde + '.item', estado['rutas'])
    _texto(params['track'], donde + '.track', PISTAS)
    _numero(params['seconds'], donde + '.seconds', 0, MAX_SEGUNDOS)
    _entero(params['duration'], donde + '.duration', 1, MAX_TICKS)
    video = _booleano(params['video'], donde + '.video')
    audio = _booleano(params['audio'], donde + '.audio')
    if not (video or audio):
        _falla(donde, 'ni vídeo ni audio')
    for clave in ('sourceIn', 'sourceOut'):
        if clave in params:
            _entero(params[clave], f'{donde}.{clave}', 0, MAX_TICKS)
    if 'sourceIn' in params and 'sourceOut' in params and params['sourceIn'] >= params['sourceOut']:
        _falla(donde, 'sourceIn no es menor que sourceOut')
    estado['colocados'].add(activo)


def _ganancia(params, donde, estado):
    for indice, clip in enumerate(_lista(params['clips'], donde + '.clips', 1, MAX_ENTRADAS)):
        _item(clip, f'{donde}.clips[{indice}]', estado['colocados'])
    _texto(params['mode'], donde + '.mode', ('set',))
    _numero(params['db'], donde + '.db', -60, 24)


def _mezcla(params, donde, estado):
    _texto(params['strip'], donde + '.strip', PISTAS)
    _texto(params['lane'], donde + '.lane', ('volume',))
    _entero(params['time'], donde + '.time', 0, MAX_TICKS)
    _numero(params['value'], donde + '.value', -60, 24)


def _guardar(params, donde, estado):
    _texto(params['path'], donde + '.path', ('/work/' + PROYECTO,), 'ruta fuera de /work/out/filmcraft')


def _exportar(params, donde, estado):
    _texto(params['path'], donde + '.path', ('/work/' + SALIDA,), 'ruta fuera de /work/out/filmcraft')
    _texto(params['format'], donde + '.format', ('h264',))
    _texto(params['hardwareEncoding'], donde + '.hardwareEncoding', ('off',))
    _booleano(params['audio'], donde + '.audio')
    if params['wait'] is not True:
        _falla(donde + '.wait', 'no es true')
    if _lienzo(params, donde) != estado['lienzo']:
        _falla(donde, 'el lienzo no es el de file.newSequence')


COMPROBAR = {'file.newSequence': _secuencia, 'media_import': _importar, 'timeline.place': _colocar,
             'clip.audioGain': _ganancia, 'mixer.setKeyframe': _mezcla, 'file.saveAs': _guardar,
             'file.exportMedia': _exportar}


def _comandos(comandos, rutas):
    _lista(comandos, 'controlDocument.commands', 5, MAX_COMANDOS)
    estado = {'fase': 0, 'lienzo': None, 'rutas': rutas, 'disponibles': set(rutas.values()),
              'importadas': set(), 'colocados': set()}
    for indice, comando in enumerate(comandos):
        donde = f'controlDocument.commands[{indice}]'
        _objeto(comando, donde, frozenset(('id', 'params')))
        ident = _texto(comando['id'], donde + '.id', COMANDOS, 'comando fuera de la lista del adaptador')
        antes, despues = FASES[ident]
        if estado['fase'] not in antes:
            _falla(donde, 'fuera del orden del adaptador')
        params = _objeto(comando['params'], donde + '.params', CLAVES[ident], OPCIONALES.get(ident, frozenset()))
        COMPROBAR[ident](params, donde + '.params', estado)
        estado['fase'] = despues
    if estado['fase'] != 5:
        _falla('controlDocument.commands', 'no acaba en file.saveAs y file.exportMedia')
    if estado['importadas'] != estado['disponibles']:
        _falla('controlDocument.commands', 'media_import no importa todas las entradas')


def _salidas(salidas):
    _lista(salidas, 'expectedOutputs', 3, 3)
    vistas, urls = set(), set()
    for indice, salida in enumerate(salidas):
        donde = f'expectedOutputs[{indice}]'
        _objeto(salida, donde, SALIDA_ESPERADA)
        relativa = _texto(salida['relativePath'], donde + '.relativePath', (PROYECTO, SALIDA, RECIBO),
                          'no es el .fcproj, el MP4 ni recibo.json')
        partes_url(salida['putUrl'], donde + '.putUrl')
        if relativa in vistas or salida['putUrl'] in urls:
            _falla(donde, 'salida o putUrl repetida')
        vistas.add(relativa)
        urls.add(salida['putUrl'])


def _limites(limites):
    _objeto(limites, 'limites', LIMITES, frozenset(('nucleos',)))
    plazo = _entero(limites['plazoSegundos'], 'limites.plazoSegundos', PLAZO_MINIMO, PLAZO_MAXIMO)
    salida = _entero(limites['salidaBytes'], 'limites.salidaBytes', 1, MAX_SALIDA)
    _entero(limites['ficheros'], 'limites.ficheros', 256, 1024)
    _entero(limites['hilos'], 'limites.hilos', 1, 900)
    if 'nucleos' in limites:
        _entero(limites['nucleos'], 'limites.nucleos', 1, 6)
    # plazo + salida / RITMO × 2 + MARGEN_FIJO > PLAZO_TOTAL, en enteros (sin redondeos).
    if (plazo + MARGEN_FIJO - PLAZO_TOTAL) * RITMO_SUBIDA + 2 * salida > 0:
        _falla('limites', f'plazoSegundos + margen de subida pasa de {PLAZO_TOTAL} s')


def validar(evento):
    """Devuelve el evento si cumple el contrato entero; si no, ErrorContrato con el campo y la regla."""
    _objeto(evento, 'evento', EVENTO, frozenset(('cancelUrl',)))
    _texto(evento['evento'], 'evento.evento', ('montaje',))
    for clave in ('dispatchId', 'attemptId'):
        _patron(evento[clave], clave, UUID, 'no es un UUID canónico')
    documento = evento['controlDocument']
    _documento(documento)
    rutas = _entradas(evento['inputs'])
    _comandos(documento['commands'], rutas)
    if _patron(evento['controlSha256'], 'controlSha256', SHA, 'no es un sha256 en hex') != huella(documento):
        _falla('controlSha256', 'no es el sha256 del documento de control')
    _salidas(evento['expectedOutputs'])
    _limites(evento['limites'])
    if 'cancelUrl' in evento:
        partes_url(evento['cancelUrl'], 'cancelUrl')
    return evento
