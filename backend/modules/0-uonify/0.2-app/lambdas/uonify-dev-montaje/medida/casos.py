"""Catálogo cerrado de los casos de medida del motor de montaje (F2, pasos 8 y 9; I1a). Solo biblioteca estándar.

Lo leen documento.py (las entradas y el documento de control), vectores.py y criterio.py (en la herramienta de
medida) y caso.py. Cada caso dice:
- su lienzo (ancho, alto y fps) y sus entradas: qué se coloca, en qué pista, desde qué fotograma, cuántos
  fotogramas y si entra su vídeo, su audio o los dos;
- el audio que se espera en la salida: «tono» (el WAV de C0), «silencio» (A1, la pista muda que espera F0.5) o
  «tonos» (A2, el tono de cada clip);
- sus límites del evento (plazoSegundos y salidaBytes, la salida máxima) y si el criterio es puerta o dato.
De ahí salen, sin escribirlos a mano, los esperados del criterio: fotogramas (el final de la última colocación),
cortes (k−1|k en cada frontera entre clips de vídeo) y puntos de control (0,5 s después del inicio de cada clip y
0,5 s antes del final). En A1 y A2 (3×8 s a 1280×720 y 24 fps) dan los de F0.7 al pie de la letra: 576
fotogramas, cortes 191|192 y 383|384 y control a 0,5, 8,5, 16,5 y 23,5 s (tests/test_casos.py lo comprueba).
Los vectores de A1 y A2 son los mismos 3 clips de 8 s parecidos a Veo (F0.6): un tinte de color y un tono por
clip. Cada tono tiene un número entero de ciclos en su clip (empieza y acaba en 0: sin clic en los cortes), una
frecuencia que dice su orden y un nivel distinto (dBFS de pico; el eficaz de un seno es 3,01 dB menos).
El formato (16:9, 1280×720, 24 fps y cortes secos) es PROVISIONAL hasta el sí del dueño (F0.7): si cambia, cambian
el 576, los cortes y los puntos de control, y aquí solo cambia el catálogo.
"""
import math

# El vídeo del montaje en todos los casos (CI-6): el que da FilmCraft con el H.264 de file.exportMedia (C0).
VIDEO_MONTAJE = {'codec': 'h264', 'etiqueta': 'avc1', 'perfil': 'High', 'level': 41}
LIMITES_CORTOS = {'plazoSegundos': 120, 'salidaBytes': 256 << 20, 'ficheros': 256, 'hilos': 256}
LIMITES_3X8 = {'plazoSegundos': 300, 'salidaBytes': 256 << 20, 'ficheros': 256, 'hilos': 256}
BORDE = 0.5  # segundos de cada borde de un clip que no entran en la medida de su tono (lejos de los cortes)
# Los 3 clips de 8 s de A1 y A2: tinte (color de ffmpeg con su opacidad) y tono (Hz y dBFS de pico).
CLIPS_3X8 = (
    {'nombre': 'clip1', 'segundos': 8, 'tinte': 'red@0.35', 'hz': 440, 'dbfs': -18.0},
    {'nombre': 'clip2', 'segundos': 8, 'tinte': 'lime@0.35', 'hz': 660, 'dbfs': -24.0},
    {'nombre': 'clip3', 'segundos': 8, 'tinte': 'blue@0.35', 'hz': 990, 'dbfs': -30.0},
)


def _clips(audio):
    """Las 3 colocaciones de A1 y A2: un timeline.place por clip en V1, uno detrás de otro."""
    return tuple({'nombre': c['nombre'], 'extension': 'mp4', 'fuente': 'vector', 'pista': 'V1', 'inicio': 192 * i,
                  'fotogramas': 192, 'video': True, 'audio': audio} for i, c in enumerate(CLIPS_3X8))


CASOS = {
    'C0': {'descripcion': '4 s a 1280×720 y 24 fps: una imagen PNG en V1 y un WAV en A1',
           'ancho': 1280, 'alto': 720, 'fps': (24, 1), 'segundos': 4, 'fija': True,
           'entradas': ({'nombre': 'imagen', 'extension': 'png', 'fuente': 'png', 'pista': 'V1', 'inicio': 0,
                         'fotogramas': 96, 'video': True, 'audio': False},
                        {'nombre': 'audio', 'extension': 'wav', 'fuente': 'wav', 'pista': 'A1', 'inicio': 0,
                         'fotogramas': 96, 'video': False, 'audio': True}),
           'tonos': ({'nombre': 'audio', 'hz': 1000, 'dbfs': -20.0},),
           'audio': 'tono', 'limites': LIMITES_CORTOS, 'criterio': 'dato'},
    'A1': {'descripcion': '3×8 s a 1280×720 y 24 fps como el adaptador: V1 sin audio y exportMedia con audio '
                          '(pista muda)',
           'ancho': 1280, 'alto': 720, 'fps': (24, 1), 'segundos': 24, 'fija': False,
           'entradas': _clips(False), 'vectores': CLIPS_3X8, 'tonos': (),
           'audio': 'silencio', 'limites': LIMITES_3X8, 'criterio': 'puerta'},
    'A2': {'descripcion': '3×8 s a 1280×720 y 24 fps como F2-4: un place por clip en V1 con vídeo y audio (AAC a '
                          '48 kHz)',
           'ancho': 1280, 'alto': 720, 'fps': (24, 1), 'segundos': 24, 'fija': False,
           'entradas': _clips(True), 'vectores': CLIPS_3X8, 'tonos': CLIPS_3X8,
           'audio': 'tonos', 'limites': LIMITES_3X8, 'criterio': 'puerta'},
}


def fps(caso):
    num, den = CASOS[caso]['fps']
    return num / den


def fotogramas(caso):
    """Los fotogramas de la secuencia: el final de la última colocación (como driver.fotogramas)."""
    return max(e['inicio'] + e['fotogramas'] for e in CASOS[caso]['entradas'])


def clips(caso):
    """Las colocaciones con vídeo, en orden de inicio."""
    return sorted((e for e in CASOS[caso]['entradas'] if e['video']), key=lambda e: e['inicio'])


def cortes(caso):
    """[(último fotograma de un clip, primero del siguiente)] en cada frontera entre clips de vídeo."""
    lista = clips(caso)
    return [(a['inicio'] + a['fotogramas'] - 1, b['inicio']) for a, b in zip(lista, lista[1:])
            if a['inicio'] + a['fotogramas'] == b['inicio']]


def control(caso):
    """Segundos de los fotogramas de control: 0,5 s después del inicio de cada clip y 0,5 s antes del final."""
    ritmo = fps(caso)
    return [round(e['inicio'] / ritmo + 0.5, 6) for e in clips(caso)] + [round(fotogramas(caso) / ritmo - 0.5, 6)]


def tramos_de_audio(caso):
    """[(nombre, desde, hasta, Hz, dBFS)] del tono de cada colocación con audio: su ventana sin los BORDE segundos de
    cada borde (lejos de los cortes), en segundos de la salida."""
    ritmo, tonos = fps(caso), {t['nombre']: t for t in CASOS[caso]['tonos']}
    salida = []
    for e in sorted(CASOS[caso]['entradas'], key=lambda e: e['inicio']):
        if e['audio'] and e['nombre'] in tonos:
            desde, hasta = e['inicio'] / ritmo, (e['inicio'] + e['fotogramas']) / ritmo
            salida.append((e['nombre'], desde + BORDE, hasta - BORDE, tonos[e['nombre']]['hz'],
                           tonos[e['nombre']]['dbfs']))
    return salida


def eficaz(dbfs):
    """dB del valor eficaz de un seno con ese pico: 20·log10(1/√2) ≈ −3,01 dB."""
    return dbfs + 20 * math.log10(1 / math.sqrt(2))


def esperado(caso):
    """Lo que el criterio espera del MP4 del caso."""
    datos = CASOS[caso]
    return {'caso': caso, 'ancho': datos['ancho'], 'alto': datos['alto'], 'fps': '/'.join(map(str, datos['fps'])),
            'fotogramas': fotogramas(caso), 'segundos': fotogramas(caso) / fps(caso), 'cortes': cortes(caso),
            'control': control(caso), 'audio': datos['audio'], 'pistasAudio': 1, 'canales': 2, 'hz': 48000,
            **VIDEO_MONTAJE, 'fija': datos['fija'], 'puerta': datos['criterio'] == 'puerta'}
