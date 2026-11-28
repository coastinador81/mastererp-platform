"""Catálogo cerrado de los casos de medida del motor de montaje (F2, pasos 8 y 9; I1a, I1b-1a, I1b-1b e I1b-2a).
Solo biblioteca estándar.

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
(la afinidad deja el hijo en 2 núcleos), con CI-6 en avc1/High/4.1, porque FilmCraft elige 4.1 a 1080p24. Las
colocaciones salen de _clips(): el inicio acumulado y los fotogramas de cada clip, segundos·num/den, que tiene que
ser entero.
I1b-1b (E2, «4K»; visto de revision-videos a la pregunta 3): CI-6 es puerta dura por lienzo sobre (códec avc1,
perfil High, level), con el level de LEVELS, el más bajo que cabe con el VBV de 30 Mbps de FilmCraft: 4.1 a 720p24
y a 1080p24 y 5.1 a 2160p24. Un lienzo que no está en LEVELS no tiene esperado (KeyError en level() y esperado()):
nadie añade un lienzo sin decidir su level. Si el 4K real sale con otro level o perfil, es un hallazgo para
revision-videos, que lo refija con su visto en LEVELS (una línea), nunca en silencio. K1 son los 3 clips de A2 a
3840×2160 (576±1 fotogramas, cortes 191|192 y 383|384 y control a 0,5, 8,5, 16,5 y 23,5 s), con 600 s de plazo y
768 MiB de salida (LIMITES_4K).
Cada caso de E2 lleva su «frontera» en FRONTERAS (visto con condiciones de revision-videos): lo que vale lo que
mide, un texto sin puerta que criterio.py copia a datos.frontera (al recibo, al resumen y al informe de la
autoprueba de E2). Va aparte de CASOS, que es un catálogo cerrado (tests/test_casos.py fija sus claves); B1 y R2
llevarán la suya. R1, R1n2 y K1: capacidad estructural a 20 Mbps, nunca «apto para entrega»; en K1, además, el 4K
desde fuentes de 1080p o menos es un reescalado (FRONTERA_4K). A1, A2 y C0 no la llevan.
Y R1 y R1n2 llevan en MODELO_COLOR (también aparte de CASOS) el prerregistro de la Decisión B: los (ΔU, ΔV)
predichos de cada clip con los modelos BT.709, BT.709+curva y BT.601, la tolerancia, la regla, la parada antes de B1
y el convenio (un dato sin puerta, que mide criterio.py con modelo_color.py y va al recibo antes de correr). K1 no
lo lleva.
I1b-2a (E2, «18 tintes y prueba previa»; el diseño F2-I1B-2-DISENO-20261127 con el visto de revision-videos,
visto_diseno_i1b_2): clips_18() da los 18 clips de la receta RGB (vectores.RGB, E14): el tinte k de la rueda HSV
con su opacidad (ALFAS), su tono y su nivel. R2c es la prueba previa de B1 y R2 (C3): 18×4 s a 1920×1080 con α 0,8
(ALFA_18, con ALFA_MOTIVO) y solo el vídeo en V1, como A1 (audio «silencio» y AU-6): 1.728±1 fotogramas, 17 cortes
96k−1|96k y 19 puntos de control; es puerta y su frontera, FRONTERA_PROXY. SEPARABILIDAD (aparte de CASOS) lleva el
prerregistro de SEP-1 (SEPARABILIDAD_18, separabilidad.py) en R2c, con PRUEBA_PREVIA, que decide si se lanzan B1 y
R2; LINEA_BASE_AU8, la regla de la línea base de AU-8 de B1 y R2 (I1b-2b). Los literales prerregistrados van con el
texto exacto del diseño, salvo el convenio de SEP-1, que desde la decisión de revision-videos
decision_pa_sep1_extremos_27_11 (C-A1…C-A5) lleva su texto nuevo: la guarda de 1 solo en los 17 cortes. Y
tests/test_casos_tintes.py fija la huella de cada uno.
"""
import math

# El vídeo del montaje en todos los casos (CI-6): el que da FilmCraft con el H.264 de file.exportMedia (C0), con el
# level de su lienzo (LEVELS).
VIDEO_MONTAJE = {'codec': 'h264', 'etiqueta': 'avc1', 'perfil': 'High'}
# El level de CI-6 por lienzo, (ancho, alto, num, den) → level × 10. La regla: el más bajo que cabe con el VBV de
# 30 Mbps de FilmCraft (pick_level, crates/h264enc/src/nal.rs:306). 720p24 y 1080p24 caben en 4.1 (medido en C0, E1
# y E2a); 2160p24 tiene 32.400 macrobloques, que no caben en los 8.192 de 4.x ni en los 22.080 de 5.0, y sí en los
# 36.864 de 5.1. Un lienzo que no está aquí no tiene esperado (KeyError).
LEVELS = {(1280, 720, 24, 1): 41, (1920, 1080, 24, 1): 41, (3840, 2160, 24, 1): 51}
LIMITES_CORTOS = {'plazoSegundos': 120, 'salidaBytes': 256 << 20, 'ficheros': 256, 'hilos': 256}
LIMITES_3X8 = {'plazoSegundos': 300, 'salidaBytes': 256 << 20, 'ficheros': 256, 'hilos': 256}
# K1: el MP4 de 24 s a 4K pesa unos 58 MB a los 20 Mbps de exportMedia, 91 MB en el peor caso (a 30) y 516 MB si el
# bitrate fuera proporcional a los píxeles (los 19.066 kb/s medidos en A2, ×9): FSIZE de 832 MiB. Los tres caben en
# caso.MAX_BAJAR (512 MiB) y se bajan; uno mayor no se baja y K1, que es puerta, FALLA (caso.juzgar, #59).
# Contrato: 600 + 2 × 805/40 + 60 = 700,3 s ≤ 1.770.
LIMITES_4K = {'plazoSegundos': 600, 'salidaBytes': 768 << 20, 'ficheros': 256, 'hilos': 256}
BORDE = 0.5  # segundos de cada borde de un clip que no entran en la medida de su tono (lejos de los cortes)
# Los 3 clips de 8 s de A1 y A2: tinte (color de ffmpeg con su opacidad) y tono (Hz y dBFS de pico).
CLIPS_3X8 = (
    {'nombre': 'clip1', 'segundos': 8, 'tinte': 'red@0.35', 'hz': 440, 'dbfs': -18.0},
    {'nombre': 'clip2', 'segundos': 8, 'tinte': 'lime@0.35', 'hz': 660, 'dbfs': -24.0},
    {'nombre': 'clip3', 'segundos': 8, 'tinte': 'blue@0.35', 'hz': 990, 'dbfs': -30.0},
)
# I1b-2a: los 18 clips de la receta RGB. El clip k: 20·(7·(k−1) mód 18)° en HSV con S = V = 1 (140° entre seguidos).
TINTES_18 = ('0xFF0000', '0x00FF55', '0xAA00FF', '0xFFFF00', '0x00AAFF', '0xFF0055', '0x00FF00', '0x5500FF',
             '0xFFAA00', '0x00FFFF', '0xFF00AA', '0x55FF00', '0x0000FF', '0xFF5500', '0x00FFAA', '0xFF00FF',
             '0xAAFF00', '0x0055FF')
TONOS_18 = (220, 242, 266, 293, 322, 354, 390, 429, 472, 519, 571, 628, 690, 759, 835, 919, 1011, 1112)
NIVELES_18 = (-18.0, -24.0, -30.0)  # dBFS de pico; el clip k lleva el (k−1) mód 3
ALFAS = (0.8, 0.9)  # las opacidades de la receta RGB con visto (C3); otra da ValueError
# R2c: 18 entradas y 22 comandos (el contrato admite 64 y 2.000); 300 + 2 × 536.870.912 / 40e6 + 60 = 386,84 s de
# contrato y FSIZE de 576 MiB.
LIMITES_18X4 = {'plazoSegundos': 300, 'salidaBytes': 512 << 20, 'ficheros': 512, 'hilos': 512}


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


def _a2_en(ancho, alto, nombre, limites, nucleos=None):
    """Los 3 clips de A2 en el lienzo ancho×alto a 24 fps (nombre: el del lienzo en la descripción), con sus límites
    y, si los hay, limites.nucleos. R1 (y R1n2, con nucleos) a 1920×1080, con el plazo y la salida de A2 (el MP4 de
    24 s pesa unos 58 MB a los 20 Mbps de exportMedia y 91 MB en el peor caso, con FSIZE de 320 MiB); K1 a
    3840×2160, con LIMITES_4K."""
    fps = (24, 1)
    sobre = f' y limites.nucleos = {nucleos} (la afinidad deja el hijo en {nucleos} núcleos)' if nucleos else ''
    return {'descripcion': f'3×8 s a {ancho}×{alto} y 24 fps: los clips de A2 a {nombre}, un place por clip en V1 '
                           f'con vídeo y audio{sobre}',
            'ancho': ancho, 'alto': alto, 'fps': fps, 'segundos': 24, 'fija': False,
            'entradas': _clips(CLIPS_3X8, True, fps), 'vectores': CLIPS_3X8, 'tonos': CLIPS_3X8, 'audio': 'tonos',
            'limites': {**limites, **({'nucleos': nucleos} if nucleos else {})}, 'criterio': 'puerta'}


def clips_18(segundos, alfa):
    """Los 18 clips de la receta RGB (I1b-2a), de segundos cada uno: el tinte k de TINTES_18 con la opacidad alfa, su
    tono (TONOS_18) y su nivel (NIVELES_18 en ciclo). ValueError si alfa no está en ALFAS (con visto, C3)."""
    if alfa not in ALFAS:
        raise ValueError(f'α {alfa}: la receta RGB solo admite {ALFAS} (con visto de revision-videos, C3)')
    return tuple({'nombre': f'clip{k}', 'segundos': segundos, 'tinte': f'{TINTES_18[k - 1]}@{alfa}',
                  'hz': TONOS_18[k - 1], 'dbfs': NIVELES_18[(k - 1) % 3], 'receta': 'rgb'} for k in range(1, 19))


def _18_en(ancho, alto, clips, limites, que, audio=True, criterio='puerta'):
    """Los 18 clips en el lienzo ancho×alto a 24 fps, como _a2_en: un place por clip en V1, con vídeo y audio o solo
    con el vídeo (audio False: «silencio», como A1); que, lo que es el caso en su descripción."""
    fps, s = (24, 1), clips[0]['segundos']
    return {'descripcion': f'18×{s} s a {ancho}×{alto} y 24 fps, {que}', 'ancho': ancho, 'alto': alto, 'fps': fps,
            'segundos': 18 * s, 'fija': False, 'entradas': _clips(clips, audio, fps), 'vectores': clips,
            'tonos': clips if audio else (), 'audio': 'tonos' if audio else 'silencio', 'limites': {**limites},
            'criterio': criterio}


CLIPS_18X4 = clips_18(4, 0.8)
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
    'R1': _a2_en(1920, 1080, '1080p', LIMITES_3X8),
    'R1n2': _a2_en(1920, 1080, '1080p', LIMITES_3X8, nucleos=2),
    'K1': _a2_en(3840, 2160, '4K', LIMITES_4K),
    'R2c': _18_en(1920, 1080, CLIPS_18X4, LIMITES_18X4, 'la prueba previa de B1 y R2 (C3): los 18 tintes con α 0,8 y '
                  'solo el vídeo en V1 (como A1)', audio=False),
}
# La frontera de lo que mide cada caso de E2 (visto con condiciones de revision-videos): un dato sin puerta, nunca un
# veredicto de entrega, que criterio.py copia a datos.frontera. Va aparte de CASOS, catálogo cerrado; B1 y R2
# llevarán aquí la suya, y A1, A2 y C0 no la llevan. La de K1 (0,10 bpp = 20 Mbps / (3840 × 2160 × 24)) dice además
# que el 4K desde fuentes de 1080p o menos es un reescalado (Veo no da 4K nativo).
FRONTERA_1080P = ('capacidad estructural a 20 Mbps (exportMedia por defecto); nunca «apto para entrega»: la entrega '
                  'a 1080p exige la fuente de Veo a 1080p (puerta del Consultor); el bitrate y el preset de entrega, '
                  'F3')
FRONTERA_4K = ('capacidad estructural a 20 Mbps (0,10 bpp); nunca apto para entrega; el 4K desde fuentes de 1080p o '
               'menos es un reescalado (Veo no da 4K nativo): su entrega la deciden el dueño y el Consultor; el '
               'bitrate y el preset de entrega, F3')
# R2c (I1b-2a, pregunta 9 del visto): valida el α tras FilmCraft y no sustituye la puerta de B1 ni la de R2.
FRONTERA_PROXY = ('prueba previa de B1 y R2 (C3): valida tras FilmCraft el α de los 18 tintes y no sustituye la '
                  'puerta de B1 ni la de R2 (C2); ' + FRONTERA_1080P)
FRONTERAS = {'R1': FRONTERA_1080P, 'R1n2': FRONTERA_1080P, 'K1': FRONTERA_4K, 'R2c': FRONTERA_PROXY}
# Decisión B (visto con condiciones de revision-videos: delta_uv_modelo_color_e2a y e14_separabilidad_filmcraft C6): el
# (ΔU, ΔV) FIRMADO de cada clip distingue el modelo de color de FilmCraft (RGBA8 sRGB recortado a [0, 255]). Un dato
# sin puerta con regla de PARADA antes de B1, PRERREGISTRADO aquí y en el recibo provisional (E8) antes de correr:
# los tripletes predichos por el CEO (en el orden de los clips: clip1 rojo, clip2 lima y clip3 azul), la tolerancia,
# la regla, la parada y el convenio. criterio.py lo mide con modelo_color.py. Va aparte de CASOS, catálogo cerrado; R1
# y R1n2 (los mismos 3 clips) llevan el mismo, y A1, A2, C0 y K1 no lo llevan.
MODELO_COLOR_R1 = {
    'convenio': '(ΔU, ΔV) de un clip = el centroide (U, V) de los fotogramas de la salida etiquetados con él menos el '
                'centroide de su fuente; los clips en su orden: clip1 rojo, clip2 lima y clip3 azul',
    'modelos': {'BT.709': ((2.9, -11.3), (3.5, 7.4), (-14.5, 1.6)),
                'BT.709+curva': ((1.6, -7.9), (2.3, 7.7), (-10.7, 1.6)),
                'BT.601': ((10.0, -7.4), (-4.3, 0.8), (-11.5, 7.4))},
    'curva': 'BT.709+curva: decodifica con BT.1886 y codifica con la OETF sRGB',
    'tolerancia': 2.5,
    'regla': 'conjuntiva: un modelo casa si sus 3 clips quedan a la tolerancia o menos (≤, distancia euclídea en U y V '
             'entre el medido y el predicho)',
    'paraCon': 'BT.601',
    'parada': 'PARAR antes de B1 si casa BT.601 o si no casa ninguno, y llevarlo a revision-videos; los dos BT.709 '
              'pueden casar a la vez, y eso no para. Doble motivo: (i) la fidelidad de color de F6 saldría mal (una '
              'fuente BT.709 decodificada como BT.601 corre los tonos) y (ii) se anulan los márgenes BT.709 de la '
              'Decisión A, que se re-derivan (C6)',
}
MODELO_COLOR = {'R1': MODELO_COLOR_R1, 'R1n2': MODELO_COLOR_R1}
# I1b-2a: los literales PRERREGISTRADOS del diseño de I1b-2 (texto exacto, partido en líneas de 120 o menos; sus
# huellas, en tests/test_casos_tintes.py). El α de B1 y R2, con el visto de revision-videos a la pregunta 1, opción A
# (F2-e2-i1b-revision-videos.json, visto_diseno_i1b_2, p1_alfa_08, 27-11-2026), que pide conservar el descarte de 0,9.
ALFA_18 = 0.8
ALFA_MOTIVO = ('0,8, con el visto de revision-videos del 27-11-2026 (pregunta 1 del cierre de I1b-2): con 0,9 las '
               'fuentes de la receta RGB ya tienen congelados para el freezedetect de CI-8 (n 0,001), 237 en los 18 '
               'clips a 1080p y 179 a 720p, y B1-ref con 0,9 FALLA en CI-8; con 0,8, ninguno, y B1-ref y R2c-ref '
               'PASAN (ffmpeg 7.1.5 de la herramienta, arm64, 27-11). 0,8 separa menos (fuentes ×6,7 frente a '
               '×11,6-12,6), con el ×2 de sobra; holgura frente a n: ×1,2 a 1080p y ×1,5 a 720p. R2c lo valida tras '
               'FilmCraft antes de B1 (C2 y C3)')
# SEP-1 (pregunta 4: lectura (b) y nombre SEP-1; solo en los casos de SEPARABILIDAD, ni como NO_APLICA en otros). Su
# convenio es el texto escrito desde la decisión de revision-videos decision_pa_sep1_extremos_27_11 (C-A1, C-A2, C-A3
# y C-A5), con su visto (visto_texto_convenio_pa_y_recibos_r1_pb_27_11, F2-e2-i1b-revision-videos.json): la guarda
# de 1 solo en los 17 cortes, por la ambigüedad real de ±1 en su frontera; el fotograma 0 y el último de la salida,
# también el de más de CI-4, se miden (separabilidad.rangos).
SEPARABILIDAD_18 = {
    'id': 'SEP-1',
    'puerta': 'SEP-1 PASA si peor ≤ r/2 (margen = r/peor ≥ 2), sin redondear; FALLA si no, o si no se puede medir',
    'convenio': 'r = dMinFuentes/2, con dMinFuentes la menor distancia (U, V) entre los centroides de las 18 FUENTES '
                '(todos sus fotogramas: el radio de etiquetar()); cada fotograma de la salida va, por su posición y '
                'sin etiquetar(), al clip que el catálogo coloca en su sitio (casos.clips), y se miden todos menos los '
                'dos de cada uno de los 17 cortes (el último de un clip y el primero del siguiente): la guarda de 1 '
                'cubre la ambigüedad real de ±1 en la frontera de un corte. El fotograma 0 es del clip 1, y el último '
                'de la salida, del clip 18, también si es el de más que admite CI-4: su ±1 es del recuento y no exime '
                'de la medida a ningún fotograma que exista. En R2c (18 clips de 96 fotogramas) se miden [0, 95) en el '
                'clip 1, [96(k−1)+1, 96k−1) en el clip k de 2 a 17 y [1633, n) en el 18, con n los fotogramas de la '
                'salida (de 1727 a 1729): 95, 94 y de 94 a 96 (95 con los 1728 del catálogo). Esos son los fotogramas '
                'interiores de un clip. En las fuentes rige la misma regla, en el orden del catálogo: la 1 sin su '
                'último fotograma, de la 2 a la 17 sin el primero ni el último, y la 18 sin el primero. peor = la '
                'mayor distancia de un fotograma interior de la salida al centroide de la fuente de su clip. Es la '
                'lectura (b), la que ve el colapso que vería etiquetar(); dMinSalida, con los centroides de la salida, '
                'es un dato y no decide',
    'muestra': 'UAVG y VAVG de signalstats sobre la muestra de 160×90 de sondas.MUESTRA, la de etiquetar(), con las '
               'fuentes y la salida medidas en la misma máquina',
    'noSePuedeMedir': 'la salida no tiene los fotogramas del catálogo ±1 (CI-4), falta una fuente o un clip se queda '
                      'sin fotogramas interiores: FALLA con su motivo',
    'previo': 'la misma medida sobre las fuentes (sus fotogramas interiores frente a su centroide) en «Entradas del '
              'caso», sin coste, y 0 congelados de CI-8 (freezedetect n=0.001:d=0.08) en cada fuente; en un caso '
              'puerta, sin ×2 o con un congelado, se para antes de pedir las credenciales (E14)',
    'parada': 'un FALLA de SEP-1 es un FALLA del criterio: para la tanda y va a revision-videos con el recibo (E3)',
    'datos': 'sin puerta: dMinSalida, margenCercano, malEtiquetados, porClip (n, Δ firmado salida − fuente y máximo), '
             'peorCortes y margenCortes (los fotogramas de cada corte frente a su clip por el catálogo) y los '
             'congelados a n 0,001, 0,0011, 0,0012, 0,0013, 0,0015 y 0,002 (holgura de CI-8)'}
# Preguntas 2, 3 y 7 del visto: R2c, solo con el vídeo y a 1080p, decide si se lanzan B1 y R2.
PRUEBA_PREVIA = ('B1 y R2 se lanzan solo si R2c acaba ok (completed, cleanupVerified, projectReopened, offlineMedia '
                 'vacío y mp4_check en la Lambda y en el runner) y su criterio PASA en todas sus puertas (CI-1…CI-13, '
                 'AU-6 y SEP-1, con margen ≥ ×2 tras FilmCraft), con sinClip 0 y malEtiquetados 0. Un FALLA es un '
                 'FALLA del criterio: para la tanda y va a revision-videos con el recibo (E3); no hay plan B (regla '
                 '4). Aparte, si el VmHWM del hijo llega a 6.795.000.000 B (los 4 GB de E13 por R1/A2 = ×1,6988, '
                 'medido), se para antes de B1 y el CEO replantea R2 y L1 (E13): no es un FALLA del criterio')
# La línea base de AU-8 de B1 y R2 (pregunta 12; la usan en I1b-2b: separabilidad.linea_base_au8).
LINEA_BASE_AU8 = {
    'tope': 1.5, 'pegada': 1.4,
    'regla': 'lineaBaseAu8 = el mayor salto relativo de AU-8 en los 17 cortes limpios de B1 y de R2, con su corte y su '
             'canal, en recibo.json (datos); si pasa de 1,5, PARAR y consultar a revision-videos sin tocar el umbral '
             'de AU-8 (2×); de 1,40 a 1,5, «pegada»: se anota (T6)'}
# Los casos con SEP-1 (aparte de CASOS, catálogo cerrado): su prerregistro, que va al recibo desde que se crea (E8).
SEPARABILIDAD = {'R2c': {**SEPARABILIDAD_18, 'siguiente': PRUEBA_PREVIA}}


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


def level(caso):
    """El level de CI-6 del lienzo del caso (LEVELS, × 10: 41 es 4.1); KeyError si su lienzo no está en LEVELS."""
    datos = CASOS[caso]
    return LEVELS[(datos['ancho'], datos['alto'], *datos['fps'])]


def esperado(caso):
    """Lo que el criterio espera del MP4 del caso (KeyError si su lienzo no tiene level en LEVELS)."""
    datos = CASOS[caso]
    return {'caso': caso, 'ancho': datos['ancho'], 'alto': datos['alto'], 'fps': '/'.join(map(str, datos['fps'])),
            'fotogramas': fotogramas(caso), 'segundos': fotogramas(caso) / fps(caso), 'cortes': cortes(caso),
            'control': control(caso), 'audio': datos['audio'], 'pistasAudio': 1, 'canales': 2, 'hz': 48000,
            **VIDEO_MONTAJE, 'level': level(caso), 'fija': datos['fija'], 'puerta': datos['criterio'] == 'puerta'}
