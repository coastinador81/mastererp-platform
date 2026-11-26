"""Catálogo cerrado de los casos de medida del motor de montaje (F2, pasos 8 y 9; I1a e I1b-1a). Solo biblioteca
estándar.

Lo leen documento.py (las entradas y el documento de control), vectores.py y criterio.py (en la herramienta de
medida) y caso.py. Cada caso dice:
- su lienzo (ancho, alto y fps) y sus entradas: qué se coloca, en qué pista, desde qué fotograma, cuántos
  fotogramas y si entra su vídeo, su audio o los dos;
- el audio que se espera en la salida: «tono» (el WAV de C0), «silencio» (A1, la pista muda que espera F0.5) o
  «tonos» (A2, el tono de cada clip);
- sus límites del evento (plazoSegundos y salidaBytes, la salida máxima; nucleos, opcional, de 1 a 6) y si el
  criterio es puerta o dato.
De ahí salen, sin escribirlos a mano, los esperados del criterio: fotogramas (el final de la última colocación),
cortes (k−1|k en cada frontera entre clips de vídeo) y puntos de control (0,5 s después del inicio de cada clip y
0,5 s antes del final). En A1 y A2 (3×8 s a 1280×720 y 24 fps) dan los de F0.7 al pie de la letra: 576
fotogramas, cortes 191|192 y 383|384 y control a 0,5, 8,5, 16,5 y 23,5 s (tests/test_casos.py lo comprueba).
Los vectores de A1 y A2 son los mismos 3 clips de 8 s parecidos a Veo (F0.6): un tinte de color y un tono por
clip. Cada tono tiene un número entero de ciclos en su clip (empieza y acaba en 0: sin clic en los cortes), una
frecuencia que dice su orden y un nivel distinto (dBFS de pico; el eficaz de un seno es 3,01 dB menos).
El formato (16:9, 1280×720, 24 fps y cortes secos) es PROVISIONAL hasta el sí del dueño (F0.7): si cambia, cambian
el 576, los cortes y los puntos de control, y aquí solo cambia el catálogo.
I1b-1a (E2, «1080p»; regla de generalización con el visto de revision-videos, F2-e2-i1b-revision-videos.json:
recuento = suma de las colocaciones ±1, un corte k−1|k en cada frontera, control a +0,5 s del inicio de cada clip y
a −0,5 s del final y audio = la duración del caso ±0,1 s): R1 son los 3 clips de A2 a 1920×1080 (576±1
fotogramas, cortes 191|192 y 383|384 y control a 0,5, 8,5, 16,5 y 23,5 s) y R1n2, R1 con limites.nucleos = 2
(la afinidad deja el hijo en 2 núcleos). CI-6 sigue en avc1/High/4.1, porque FilmCraft elige 4.1 a 1080p24; el
level por lienzo y el 4K son de I1b-1b. Las colocaciones salen de _clips(): el inicio acumulado y los fotogramas
de cada clip, segundos·num/den, que tiene que ser entero.
Cada caso de E2 lleva su «frontera» en FRONTERAS (visto con condiciones de revision-videos): lo que vale lo que
mide, un texto sin puerta que criterio.py copia a datos.frontera (al recibo, al resumen y al informe de la
autoprueba de E2). Va aparte de CASOS, que es un catálogo cerrado (tests/test_casos.py fija sus claves); K1, B1 y R2
llevarán la suya. R1 y R1n2: capacidad estructural a 20 Mbps, nunca «apto para entrega». A1, A2 y C0 no la llevan.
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


def _clips(clips, audio, fps):
    """Las colocaciones de clips: un timeline.place por clip en V1, uno detrás de otro (inicio acumulado), con
    segundos·num/den fotogramas cada uno. ValueError si no es un número entero de fotogramas (un clip no acaba a
    mitad de un fotograma; es el assert del diseño, que -O no quita)."""
    num, den = fps
    colocaciones, inicio = [], 0
    for c in clips:
        fotogramas, resto = divmod(c['segundos'] * num, den)
        if resto:
            raise ValueError(f'{c["nombre"]}: {c["segundos"]} s no son un número entero de fotogramas a {num}/{den}')
        colocaciones.append({'nombre': c['nombre'], 'extension': 'mp4', 'fuente': 'vector', 'pista': 'V1',
                             'inicio': inicio, 'fotogramas': int(fotogramas), 'video': True, 'audio': audio})
        inicio += int(fotogramas)
    return tuple(colocaciones)


def _r1(nucleos=None):
    """R1 (y R1n2 con nucleos): los 3 clips de A2 a 1920×1080, con el plazo y la salida de A2 (el MP4 de 24 s pesa
    unos 58 MB a los 20 Mbps de exportMedia y 91 MB en el peor caso, con FSIZE de 320 MiB)."""
    fps = (24, 1)
    sobre = f' y limites.nucleos = {nucleos} (la afinidad deja el hijo en {nucleos} núcleos)' if nucleos else ''
    return {'descripcion': f'3×8 s a 1920×1080 y 24 fps: los clips de A2 a 1080p, un place por clip en V1 con vídeo '
                           f'y audio{sobre}',
            'ancho': 1920, 'alto': 1080, 'fps': fps, 'segundos': 24, 'fija': False,
            'entradas': _clips(CLIPS_3X8, True, fps), 'vectores': CLIPS_3X8, 'tonos': CLIPS_3X8, 'audio': 'tonos',
            'limites': {**LIMITES_3X8, **({'nucleos': nucleos} if nucleos else {})}, 'criterio': 'puerta'}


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
           'entradas': _clips(CLIPS_3X8, False, (24, 1)), 'vectores': CLIPS_3X8, 'tonos': (),
           'audio': 'silencio', 'limites': LIMITES_3X8, 'criterio': 'puerta'},
    'A2': {'descripcion': '3×8 s a 1280×720 y 24 fps como F2-4: un place por clip en V1 con vídeo y audio (AAC a '
                          '48 kHz)',
           'ancho': 1280, 'alto': 720, 'fps': (24, 1), 'segundos': 24, 'fija': False,
           'entradas': _clips(CLIPS_3X8, True, (24, 1)), 'vectores': CLIPS_3X8, 'tonos': CLIPS_3X8,
           'audio': 'tonos', 'limites': LIMITES_3X8, 'criterio': 'puerta'},
    'R1': _r1(),
    'R1n2': _r1(nucleos=2),
}
# La frontera de lo que mide cada caso de E2 (visto con condiciones de revision-videos): un dato sin puerta, nunca un
# veredicto de entrega, que criterio.py copia a datos.frontera. Va aparte de CASOS, catálogo cerrado; K1, B1 y R2
# llevarán aquí la suya, y A1, A2 y C0 no la llevan.
FRONTERA_1080P = ('capacidad estructural a 20 Mbps (exportMedia por defecto); nunca «apto para entrega»: la entrega '
                  'a 1080p exige la fuente de Veo a 1080p (puerta del Consultor); el bitrate y el preset de entrega, '
                  'F3')
FRONTERAS = {'R1': FRONTERA_1080P, 'R1n2': FRONTERA_1080P}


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
