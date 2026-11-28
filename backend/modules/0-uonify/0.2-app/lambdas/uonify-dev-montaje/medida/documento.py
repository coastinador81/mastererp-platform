"""Documentos de control de los casos de medida (F2, paso 9: I4 e I1a). Corre en el runner (job medida), nunca en
la imagen.

Cada caso del catálogo (casos.py: C0, A1, A2, R1, R1n2, K1 y R2c) da sus entradas y su documento de control con la
forma de _control_document() del lanzador (app/creative_craft_launcher_postgres.py:176): schemaVersion 1, jobId,
jobBindingSha256, adapterPlanSha256, commands, nativeProjectRelativePath y outputRelativePath. Los comandos son
los de _canonical_film_plan() de app/craft_adapter.py, con sus claves: file.newSequence (fps como float, num/den),
una media_import con todas las rutas, un timeline.place por colocación (seconds = fotograma de inicio en segundos,
como _seconds(), y duration en ticks), file.saveAs y file.exportMedia con el mismo lienzo y wait true. video y
audio de cada timeline.place son los de su colocación en el catálogo: como el adaptador (video = la pista no es A;
audio = sí lo es) en C0 y A1, y vídeo y audio en V1 en A2, R1, R1n2 y K1, como F2-4. Las rutas son las del
producto: /work/inputs/<assetId>-r1.<ext>, como el nombre de montaje del lanzador. Los ids son uuid5 fijos.
- C0: 4 s a 1280×720 y 24 fps, una imagen PNG en V1 y un WAV en A1, hechos en Python como el humo (las mismas
  png() y wav() que handler.py; test_documento lo compara), sin ffmpeg. Su plan no cambia con I1a.
- A1, A2, R1, R1n2 y K1: los 3 clips de 8 s de vectores.py (a 1920×1080 en R1 y R1n2 y a 3840×2160 en K1), que la
  herramienta deja en <carpeta>/vectores con su manifiesto. preparar exige que el manifiesto sea de ese caso, que
  cada clip tenga el tinte y el tono del catálogo y sus bytes y su sha256, y lo copia a entradas/ con su nombre de
  producto.
- R2c (I1b-2a): los 18 clips de 4 s de la receta RGB a 1920×1080, un place por clip en V1 solo con el vídeo (como
  A1). vector() exige además la receta del catálogo, y preparar(), en los casos de casos.SEPARABILIDAD, el previo de
  las fuentes (manifiesto.separabilidadFuente, de vectores.previo; en un caso puerta, con cumple y 0 congelados de
  CI-8 a n 0,001, como vectores.parar), que copia a plan.json.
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

AQUI = os.path.dirname(os.path.abspath(__file__))
if AQUI not in sys.path:  # con -I, medida/ no está en sys.path
    sys.path.insert(0, AQUI)

import casos  # noqa: E402

TICKS = 254_016_000_000
PROYECTO, SALIDA = 'out/filmcraft/timeline.fcproj', 'out/filmcraft/final.mp4'
PLAN = 'plan.json'
CASOS = casos.CASOS
VECTORES, MANIFIESTO = 'vectores', 'manifiesto.json'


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
    return casos.fotogramas(caso)


def comandos(caso, entradas):
    """Los comandos de _canonical_film_plan() para el caso: entradas es [{'nombre', 'assetId', 'path'}]; cada una
    se coloca como diga su colocación del catálogo (pista, inicio, fotogramas, vídeo y audio)."""
    datos = CASOS[caso]
    lienzo = {'width': datos['ancho'], 'height': datos['alto'], 'fps': datos['fps'][0] / datos['fps'][1]}
    colocar = {c['nombre']: c for c in datos['entradas']}
    lista = [{'id': 'file.newSequence', 'params': {'name': 'UonifyCraft', **lienzo, 'sampleRate': 48000,
                                                   'video': 2, 'audio': 2}},
             {'id': 'media_import', 'params': {'paths': [e['path'] for e in entradas]}}]
    for entrada in entradas:
        c = colocar[entrada['nombre']]
        lista.append({'id': 'timeline.place', 'params': {
            'item': f'asset:{entrada["assetId"]}', 'track': c['pista'], 'seconds': segundos(c['inicio'], datos['fps']),
            'duration': round(segundos(c['fotogramas'], datos['fps']) * TICKS), 'video': c['video'],
            'audio': c['audio']}})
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


def vector(caso, carpeta, nombre, destino):
    """Copia el clip nombre de <carpeta>/vectores a destino si casa con su manifiesto y con el catálogo."""
    ruta = os.path.join(carpeta, VECTORES, MANIFIESTO)
    if not os.path.isfile(ruta):
        raise ValueError(f'faltan los vectores de {caso}: antes, bash medida/herramienta.sh vectores {caso} <carpeta>')
    with open(ruta, encoding='utf-8') as fichero:
        manifiesto = json.load(fichero)
    if manifiesto.get('caso') != caso:
        raise ValueError(f'los vectores son de otro caso, no de {caso}')
    clip = next((c for c in manifiesto.get('clips') or [] if c.get('nombre') == nombre), None)
    pedido = next(c for c in CASOS[caso]['vectores'] if c['nombre'] == nombre)
    if clip is None or any(clip.get(k) != pedido[k] for k in ('tinte', 'hz', 'dbfs', 'segundos')) \
            or clip.get('receta') != pedido.get('receta'):
        raise ValueError(f'el vector {nombre} no es el del catálogo')
    with open(os.path.join(carpeta, VECTORES, os.path.basename(clip['fichero'])), 'rb') as fichero:
        contenido = fichero.read()
    if (len(contenido), huella(contenido)) != (clip['bytes'], clip['sha256']):
        raise ValueError(f'el vector {nombre} no es el de su manifiesto')
    with open(destino, 'wb') as fichero:
        fichero.write(contenido)


def separabilidad_fuente(caso, carpeta):
    """El previo de las fuentes (E14) de un caso de casos.SEPARABILIDAD: manifiesto.separabilidadFuente, que va a
    plan.json. ValueError si falta o si, en un caso puerta, no cumple (las fuentes sin margen ×2) o tiene un congelado
    de CI-8 a n 0,001 (o no se contaron): la segunda capa de vectores.parar, la misma condición
    (casos.SEPARABILIDAD_18['previo']) con los datos que escribe vectores.previo. Como vectores.parar, solo lee los
    congelados en un caso puerta (AL1 de la ronda de arreglos de la relectura): en uno dato no los mira y copia el
    previo tal cual, y en uno puerta, unos congelados que no son un dict dan el ValueError de E14 (no se contaron),
    no un AttributeError."""
    with open(os.path.join(carpeta, VECTORES, MANIFIESTO), encoding='utf-8') as fichero:
        fuente = json.load(fichero).get('separabilidadFuente')
    if not isinstance(fuente, dict):
        raise ValueError(f'faltan las medidas de las fuentes de {caso} (separabilidadFuente, de vectores.previo)')
    if CASOS[caso]['criterio'] == 'puerta':
        if fuente.get('cumple') is not True:
            raise ValueError(f'las fuentes de {caso} no separan los 18 tintes con margen ×2 (E14): no se prepara')
        congelados = fuente.get('congelados')
        congelados = congelados.get('0.001') if isinstance(congelados, dict) else None
        if congelados != 0:
            raise ValueError(f'las fuentes de {caso} tienen congelados de CI-8 o no se contaron (a n 0,001: '
                             f'{congelados}) (E14): no se prepara')
    return fuente


def preparar(caso, carpeta):
    """Genera (o copia, en A1, A2, R1, R1n2, K1 y R2c) las entradas del caso en <carpeta>/entradas y escribe
    <carpeta>/plan.json (sin URL), con el previo de las fuentes en los casos de casos.SEPARABILIDAD. El plan."""
    datos = CASOS[caso]
    os.makedirs(os.path.join(carpeta, 'entradas'), exist_ok=True)
    entradas = []
    for colocacion in datos['entradas']:
        nombre = colocacion['nombre']
        activo = ident(caso, nombre)
        relativa = f'{activo}-r1.{colocacion["extension"]}'
        ruta = os.path.join(carpeta, 'entradas', relativa)
        if colocacion['fuente'] == 'png':
            png(ruta, datos['ancho'], datos['alto'])
        elif colocacion['fuente'] == 'wav':
            wav(ruta, datos['segundos'])
        else:
            vector(caso, carpeta, nombre, ruta)
        with open(ruta, 'rb') as fichero:
            contenido = fichero.read()
        entradas.append({'nombre': nombre, 'relativePath': relativa, 'assetId': activo, 'pista': colocacion['pista'],
                         'path': '/work/inputs/' + relativa, 'bytes': len(contenido), 'sha256': huella(contenido)})
    control = documento(caso, entradas)
    fuente = separabilidad_fuente(caso, carpeta) if caso in casos.SEPARABILIDAD else None
    plan = {'caso': caso, 'entradas': entradas, 'documento': control, 'controlSha256': huella(canonico(control)),
            'limites': dict(datos['limites']), 'lienzo': {'ancho': datos['ancho'], 'alto': datos['alto'],
                                                          'fps': datos['fps'][0] / datos['fps'][1]},
            'fotogramas': fotogramas(caso), **({'separabilidadFuente': fuente} if fuente else {})}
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
