"""Documentos de control de los casos de medida (F2, paso 9, I4). Corre en el runner (job medida), nunca en la imagen.

Cada caso da sus entradas y su documento de control con la forma de _control_document() del lanzador
(app/creative_craft_launcher_postgres.py:176): schemaVersion 1, jobId, jobBindingSha256, adapterPlanSha256,
commands, nativeProjectRelativePath y outputRelativePath. Los comandos son los de _canonical_film_plan() de
app/craft_adapter.py, con sus claves: file.newSequence (fps como float, num/den), una media_import con todas
las rutas, un timeline.place por colocación (video = la pista no es A; audio = sí lo es; seconds en segundos y
duration en ticks), file.saveAs y file.exportMedia con el mismo lienzo y wait true. Las rutas son las del
producto: /work/inputs/<assetId>-r1.<ext>, como el nombre de montaje del lanzador. Los ids son uuid5 fijos.
En este PR, solo C0: 4 s a 1280×720 y 24 fps, una imagen PNG en V1 y un WAV en A1, generados en Python como el
humo (las mismas png() y wav() que handler.py; test_caso lo compara), sin ffmpeg.
preparar() escribe las entradas y plan.json (sin ninguna URL) antes de pedir las credenciales; cargar() lo lee
en el paso del caso y exige los mismos bytes y sha256 en cada entrada y el sha256 del documento. Solo
biblioteca estándar.
"""
import array
import hashlib
import json
import math
import os
import struct
import sys
import uuid
import wave
import zlib

TICKS = 254_016_000_000
PROYECTO, SALIDA = 'out/filmcraft/timeline.fcproj', 'out/filmcraft/final.mp4'
PLAN = 'plan.json'
# Los casos de este PR. limites: los del evento (contrato.py); plazo corto y una salida de 256 MiB como mucho.
CASOS = {
    'C0': {'descripcion': '4 s a 1280×720 y 24 fps: una imagen PNG en V1 y un WAV en A1',
           'ancho': 1280, 'alto': 720, 'fps': (24, 1), 'segundos': 4,
           'colocar': (('imagen', 'png', 'V1'), ('audio', 'wav', 'A1')),
           'limites': {'plazoSegundos': 120, 'salidaBytes': 256 << 20, 'ficheros': 256, 'hilos': 256}},
}


def png(ruta, ancho=1280, alto=720):
    """PNG RGB de 8 barras verticales de color, comprimido con zlib (ancho múltiplo de 8). Como handler.png."""
    barras = (b'\xeb\xeb\xeb', b'\xeb\xeb\x10', b'\x10\xeb\xeb', b'\x10\xeb\x10',
              b'\xeb\x10\xeb', b'\xeb\x10\x10', b'\x10\x10\xeb', b'\x10\x10\x10')
    fila = b'\x00' + b''.join(color * (ancho // len(barras)) for color in barras)

    def trozo(tipo, datos):
        return struct.pack('>I', len(datos)) + tipo + datos + struct.pack('>I', zlib.crc32(tipo + datos))
    with open(ruta, 'wb') as fichero:
        fichero.write(b'\x89PNG\r\n\x1a\n' + trozo(b'IHDR', struct.pack('>IIBBBBB', ancho, alto, 8, 2, 0, 0, 0))
                      + trozo(b'IDAT', zlib.compress(fila * alto)) + trozo(b'IEND', b''))


def wav(ruta, segundos=4):
    """WAV mono de 16 bits a 48 kHz con un tono de 1 kHz a −20 dBFS (48 muestras por periodo). Como handler.wav."""
    periodo = array.array('h', (round(3277 * math.sin(2 * math.pi * n / 48)) for n in range(48)))
    if sys.byteorder != 'little':
        periodo.byteswap()
    with wave.open(ruta, 'wb') as salida:
        salida.setnchannels(1)
        salida.setsampwidth(2)
        salida.setframerate(48000)
        salida.writeframes(periodo.tobytes() * (segundos * 1000))


def canonico(valor):
    """El JSON canónico del lanzador (_canonical_bytes): claves ordenadas, sin espacios, UTF-8 y sin NaN."""
    return json.dumps(valor, ensure_ascii=False, sort_keys=True, separators=(',', ':'), allow_nan=False).encode()


def huella(datos):
    return hashlib.sha256(datos).hexdigest()


def ident(caso, nombre):
    return str(uuid.uuid5(uuid.NAMESPACE_URL, f'uonify:medida:{caso}:{nombre}'))


def segundos(fotograma, fps):
    """_seconds() del adaptador: fotograma × den / num."""
    return fotograma * fps[1] / fps[0]


def fotogramas(caso):
    datos = CASOS[caso]
    return round(datos['segundos'] * datos['fps'][0] / datos['fps'][1])


def comandos(caso, entradas):
    """Los comandos de _canonical_film_plan() para el caso: entradas es [{'assetId', 'path', 'pista'}]; cada una
    se coloca desde el fotograma 0 y dura el caso entero."""
    datos = CASOS[caso]
    lienzo = {'width': datos['ancho'], 'height': datos['alto'], 'fps': datos['fps'][0] / datos['fps'][1]}
    lista = [{'id': 'file.newSequence', 'params': {'name': 'UonifyCraft', **lienzo, 'sampleRate': 48000,
                                                   'video': 2, 'audio': 2}},
             {'id': 'media_import', 'params': {'paths': [e['path'] for e in entradas]}}]
    for entrada in entradas:
        audio = entrada['pista'].startswith('A')
        lista.append({'id': 'timeline.place', 'params': {
            'item': f'asset:{entrada["assetId"]}', 'track': entrada['pista'], 'seconds': segundos(0, datos['fps']),
            'duration': round(segundos(fotogramas(caso), datos['fps']) * TICKS), 'video': not audio, 'audio': audio}})
    lista += [{'id': 'file.saveAs', 'params': {'path': '/work/' + PROYECTO}},
              {'id': 'file.exportMedia', 'params': {'path': '/work/' + SALIDA, 'format': 'h264', **lienzo,
                                                    'audio': True, 'hardwareEncoding': 'off', 'wait': True}}]
    return lista


def documento(caso, entradas):
    """El documento de control con la forma de _control_document(); adapterPlanSha256 es el sha256 canónico de
    la carga de _adapter() (sin el motor ni el manifiesto, que aquí no existen) y jobBindingSha256, el de las
    entradas."""
    trabajo = ident(caso, 'job')
    lista = comandos(caso, entradas)
    filas = [{'assetId': e['assetId'], 'path': e['path'], 'expectedSha256': e['sha256']} for e in entradas]
    plan = {'schemaVersion': 1, 'jobId': trabajo, 'inputs': filas, 'commands': lista,
            'nativeProjectRelativePath': PROYECTO, 'outputRelativePath': SALIDA}
    return {'schemaVersion': 1, 'jobId': trabajo,
            'jobBindingSha256': huella(canonico({'jobId': trabajo, 'inputs': filas})),
            'adapterPlanSha256': huella(canonico(plan)), 'commands': lista,
            'nativeProjectRelativePath': PROYECTO, 'outputRelativePath': SALIDA}


def preparar(caso, carpeta):
    """Genera las entradas del caso en <carpeta>/entradas y escribe <carpeta>/plan.json (sin URL). El plan."""
    datos = CASOS[caso]
    os.makedirs(os.path.join(carpeta, 'entradas'), exist_ok=True)
    entradas = []
    for nombre, extension, pista in datos['colocar']:
        activo = ident(caso, nombre)
        relativa = f'{activo}-r1.{extension}'
        ruta = os.path.join(carpeta, 'entradas', relativa)
        if extension == 'png':
            png(ruta, datos['ancho'], datos['alto'])
        else:
            wav(ruta, datos['segundos'])
        with open(ruta, 'rb') as fichero:
            contenido = fichero.read()
        entradas.append({'nombre': nombre, 'relativePath': relativa, 'assetId': activo, 'pista': pista,
                         'path': '/work/inputs/' + relativa, 'bytes': len(contenido), 'sha256': huella(contenido)})
    control = documento(caso, entradas)
    plan = {'caso': caso, 'entradas': entradas, 'documento': control, 'controlSha256': huella(canonico(control)),
            'limites': dict(datos['limites']), 'lienzo': {'ancho': datos['ancho'], 'alto': datos['alto'],
                                                          'fps': datos['fps'][0] / datos['fps'][1]},
            'fotogramas': fotogramas(caso)}
    with open(os.path.join(carpeta, PLAN), 'w', encoding='utf-8') as fichero:
        json.dump(plan, fichero, ensure_ascii=False, indent=1)
    return plan


def cargar(caso, carpeta):
    """plan.json del caso, con cada entrada igual que al prepararla (bytes y sha256) y el sha256 del documento.
    ValueError si algo no casa."""
    with open(os.path.join(carpeta, PLAN), encoding='utf-8') as fichero:
        plan = json.load(fichero)
    if plan.get('caso') != caso:
        raise ValueError(f'plan.json es de otro caso, no de {caso}')
    if plan.get('controlSha256') != huella(canonico(plan.get('documento'))):
        raise ValueError('plan.json: el sha256 no es el del documento de control')
    for entrada in plan['entradas']:
        with open(os.path.join(carpeta, 'entradas', os.path.basename(entrada['relativePath'])), 'rb') as fichero:
            contenido = fichero.read()
        if (len(contenido), huella(contenido)) != (entrada['bytes'], entrada['sha256']):
            raise ValueError(f'la entrada {entrada["nombre"]} cambió desde que se preparó')
    return plan
