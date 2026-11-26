"""Autoprueba del criterio (F2, I1a), en la herramienta de medida y sin red: el criterio tiene que dar PASA con una
referencia buena y FALLA justo en sus puertas con cada defecto sintético, sobre vectores reales.

1. Genera los vectores de A2 (vectores.py: los 3 clips de 8 s parecidos a Veo) y los prueba aquí: cada uno como
   dice F0.6 (ffprobe: H.264 High 3.1, 1280×720, 24/1, yuv420p, BT.709 limitado, 192 fotogramas, GOP 48, 2
   B-frames seguidos, 865 kb/s ±15 %, AAC-LC a 48 kHz en estéreo de 8 s y el moov al final) y deterministas (otra
   vez, el mismo sha256).
2. Monta con ffmpeg la referencia de A2, como debería salir de FilmCraft: los 3 clips seguidos, vídeo H.264 High
   4.1 en avc1 (sin B-frames, para que un fotograma repetido salga idéntico al decodificar) y AAC a 48 kHz en
   estéreo; y la de A1: el mismo vídeo con una pista AAC muda.
3. Hace cada defecto (desde los vectores o desde la referencia) y lo pasa por criterio.evaluar. Cada defecto dice
   qué puertas tienen que fallar: el conjunto que falla tiene que ser ESE, ni una más ni una menos. Casi todos
   tocan una sola puerta; los que no pueden (sin audio, control negro, mudo, truncado…) dicen cuáles y por qué.
   Un desfase constante de más de 1 fotograma falla en AU-4 y también en AU-9 (al final sigue ahí); un hueco seco,
   el priming sin quitar y una ráfaga fallan en AU-7 y en AU-8 (sus bordes son escalones).
   Desde I1a-bis (visto de revision-videos), uno por cada puerta nueva o cambiada: el escalón, el impulso y el hueco
   de 1 ms (AU-8), la deriva del 0,25 % (AU-9), un MOV (CI-1), el SAR 4:3 (CI-2), otro perfil y otro level (CI-6),
   s3:// en un tag (CI-12) y el ruido de −70 dBFS en A1 (AU-6; el de −90 pasa). Pasan también un audio 62,5 ms más
   largo (CI-5 es un dato) y «FilmCraft 0.9.0» en un tag, que solo da el aviso de entrega. En ningún caso sale el
   valor de un tag en el veredicto.
   Desde la ronda 2 de I1a-bis, la deriva (AU-9) sale del ritmo de cada clip: fallan la del clip 3 solo y la del
   clip 1 resincronizada en el corte; pasan los desfases de 0 y +22,7 ms sin deriva. Desde la ronda 3, AU-7 va solo
   por el eficaz (el largo de la rampa no se mide en F2): pasan los microfundidos de 3 y 6 ms en total y un fundido
   cruzado equipotente en cada corte (acrossfade qsin); fallan, solo en AU-7, una rampa lineal a cero y dos baches
   bajo el suelo separados. Y AU-9 es de 1 fotograma exacto: una deriva uniforme del 0,177 % (42,5 ms al final, con
   AU-4 en verde) falla solo ahí. La ronda 4 cambia solo pruebas: el fundido cruzado pasa a 20 ms (el AU-7 de la
   ronda 2 lo hacía fallar: distingue el cambio); la rampa, a 30 ms en total (15 + 15; la de 24 ms daba con este
   AAC 6 ms bajo el suelo, una sola ventana sobre el límite: ahora hay margen para el AAC de x64); y falla solo en
   AU-7 un valle no monótono (−5 dB 3 ms, −2 dB 3 ms y un hueco de 4,5 ms), con el motivo mirado en el detalle de
   AU-7, en cada corte y canal (MOTIVOS): solo «monótono». Un valle sin cerrar en los dos cortes no entra: con el
   tono de 660 Hz, el rizado de las ventanas de 2 ms lo hace también no monótono en el corte 1, así que no aísla
   «cerrado», y en el corte 2 quedaba a 0,16 dB del umbral del valle (con −2 dB). «Cerrado» lo fijan las pruebas
   unitarias (test_criterio_puertas: test_tres_bordes_de_banda y test_valles_que_no_valen) y, desde I1a-ter, un
   caso solo en el corte 2.
   I1a-ter (las bajas de I1a-bis con el visto de revision-videos) suma 4 casos; 2 llevan el audio por expresión
   (aevalsrc), como la lente de la señal de la ronda 3. Pasa un hueco seco de 6,06 ms alineado tras cada corte (el
   ruido del AAC bajo el suelo ya no cuenta para «monótono»; con I1a-bis fallaba en el corte 2). Fallan solo en AU-9
   el audio 2101 muestras tarde (43,77 ms: los desfases medidos, de unos 43,6 ms, pasan AU-4 sin redondear, y al
   final pasan de 1 fotograma; con I1a-bis, redondeados, fallaban también en AU-4) y el clip 3 con L a +25 ms y R a
   −25,9 ms y el audio 20 ms tarde (al final manda el peor canal, L, a unos 46 ms; con I1a-bis mandaba R y pasaba).
   Y falla solo en AU-7, con el corte 1 limpio y «cerrado» en el 2 (tolera «monótono», a menos de 0,1 dB de
   su margen ahí: ese filo no decide), un valle sin cerrar solo al empezar el clip 3 (990 Hz, sin aquel rizado): un
   hueco de 3 ms y −3 dB hasta 40 ms (−3 y no −2: margen sobre el umbral del valle).
Deja <carpeta>/autoprueba.json (cada caso: esperado, fallan, aviso, el motivo de AU-7 si se mira, bien y lo que
tardó) e imprime el resumen en Markdown. Sale con 0 si todo casa, 1 si no y 2 si los argumentos no valen.
Uso (en la herramienta): python3 -I -B autoprueba.py <carpeta de trabajo>
"""
import concurrent.futures
import json
import os
import re
import shutil
import subprocess
import sys
import time

AQUI = os.path.dirname(os.path.abspath(__file__))
if AQUI not in sys.path:  # con -I, medida/ no está en sys.path
    sys.path.insert(0, AQUI)

import audio  # noqa: E402
import casos  # noqa: E402
import criterio  # noqa: E402
import sondas  # noqa: E402
import vectores  # noqa: E402

COLOR = 'setparams=range=tv:color_primaries=bt709:color_trc=bt709:colorspace=bt709'
H264 = ['-c:v', 'libx264', '-profile:v', 'high', '-level:v', '4.1', '-preset', 'veryfast', '-crf', '20',
        '-x264-params', 'keyint=48:min-keyint=48:scenecut=0:bframes=0', '-pix_fmt', 'yuv420p', '-color_range', 'tv',
        '-colorspace', 'bt709', '-color_primaries', 'bt709', '-color_trc', 'bt709']
AAC = ['-c:a', 'aac', '-b:a', '192k', '-ar', '48000', '-ac', '2']
FIJO = ['-map_metadata', '-1', '-fflags', '+bitexact', '-flags:v', '+bitexact', '-flags:a', '+bitexact']
NEGRO = "drawbox=x=0:y=0:w=iw:h=ih:color=black:t=fill:enable='eq(n,{})'"
CONGELAR = 'split[f1][f2];[f1][f2]freezeframes=first={}:last={}:replace={}'  # el 2.º flujo da el fotograma
# Al empezar un clip (t es el tiempo de cada muestra y n su número, desde el inicio del clip): silencio en sus
# primeros segundos, +20 dB en sus 2 primeros ms, un impulso de −12 dBFS en su primera muestra o el tono cambiado
# por su coseno (empieza en su pico: un escalón).
HUECO = "aeval=exprs='val(0)*gte(t,{0})|val(1)*gte(t,{0})':c=same"
RAFAGA = "aeval=exprs='val(0)*(1+9*lt(t,0.002))|val(1)*(1+9*lt(t,0.002))':c=same"
IMPULSO = "aeval=exprs='val(0)+0.25*eq(n,0)|val(1)+0.25*eq(n,0)':c=same"
COSENO = "aeval=exprs='{0}*cos(2*PI*{1}*t)|{0}*cos(2*PI*{1}*t)':c=same"
LENTO = 'asetrate=47520,aresample=48000,atrim=end_sample=384000'  # el audio de un clip, un 1 % más lento y a 8 s
ORDEN = tuple(f'CI-{n}' for n in range(1, 14)) + tuple(f'AU-{n}' for n in range(1, 10))
AUDIO_A2 = ('AU-1', 'AU-2', 'AU-3', 'AU-4', 'AU-5', 'AU-7', 'AU-8', 'AU-9')  # las de A2 (AU-6 es la de A1)
TODAS = tuple(x for x in ORDEN if x not in ('CI-5', 'AU-6'))  # CI-5 es un dato
SIN_AUDIO = ('CI-1', 'CI-10', 'CI-11') + AUDIO_A2
MUDO = tuple(x for x in AUDIO_A2 if x != 'AU-8')  # el silencio no tiene clics
AVISO = '«FilmCraft 0.9.0» en los metadatos (solo el aviso de entrega: pasa)'
VALORES = ('gs://uonify-x/y', 's3://uonify-x/y', 'FilmCraft 0.9.0')  # nunca en el veredicto
NO_MONOTONO = 'valle no monótono en cada corte (−5 dB 3 ms, −2 dB 3 ms y hueco de 4,5 ms): solo por «monótono»'
CERRADO = 'valle sin cerrar solo en el corte 2 (al empezar el clip 3: hueco de 3 ms y −3 dB hasta 40 ms)'
# El motivo de AU-7 que tiene que verse en cada corte, en L y en R (motivos_au7): por corte, (requeridos, tolerados);
# en cada canal, todos los requeridos y, aparte, solo tolerados (casan_motivos). NO_MONOTONO, exactamente «monótono»
# en los 2 cortes. CERRADO (revision-videos, I1a-ter): el corte 1 limpio y «cerrado» en el 2, tolerando «monótono»,
# que ahí queda a menos de 0,1 dB de su margen: ese filo no decide si el caso vale.
MOTIVOS = {NO_MONOTONO: (({'monotono'}, set()), ({'monotono'}, set())),
           CERRADO: ((set(), set()), ({'cerrado'}, {'monotono'}))}


def otro_audio(filtro):
    """El remux de la referencia con el vídeo copiado y el audio por filtro y cortado a 24 s (1.152.000 muestras)."""
    return ['-map', '0:v', '-map', '0:a', '-c:v', 'copy', '-af', f'{filtro},atrim=end_sample=1152000', *AAC]


def tarde(muestras):
    return otro_audio(f'adelay=delays={muestras}S:all=1')


def fundidos(segundos, curva='tri', lados='ambos'):
    """Un microfundido antíclic en los dos cortes: rampas de segundos (afade, con su curva: tri es la lineal) de
    salida al final de los clips 1 y 2 y de entrada al principio de los clips 2 y 3 (lados: 'ambos', 'salida' o
    'entrada')."""
    entrada = f'afade=t=in:d={segundos}:curve={curva}'
    salida = f'afade=t=out:st={8 - segundos}:d={segundos}:curve={curva}'
    rampas = {k: ([entrada] if k > 0 and lados != 'salida' else []) + ([salida] if k < 2 and lados != 'entrada' else [])
              for k in range(3)}
    return {k: ','.join(x) for k, x in rampas.items() if x}


def baches(cero=0.003, rampa=0.002, lejos=0.008):
    """Dos baches suaves a cero en cada corte, separados por el tono a su nivel: uno lejos s antes del corte (al final
    de los clips 1 y 2) y otro lejos s después (al principio de los clips 2 y 3); cada uno, una rampa lineal de rampa
    s, cero s a 0 y otra rampa de vuelta."""
    def g(centro):
        return f'clip((abs(t-{centro})-{cero / 2})/{rampa},0,1)'
    ganancias = {0: g(8 - lejos), 1: f'{g(lejos)}*{g(8 - lejos)}', 2: g(lejos)}
    return {k: f"aeval=exprs='val(0)*{x}|val(1)*{x}':c=same" for k, x in ganancias.items()}


def valle_al_empezar(*tramos, clips=(1, 2)):
    """Un valle al empezar cada clip k de clips (por defecto, el 2 y el 3: en cada corte): tramos [(ms, dB)] seguidos
    desde el corte, cada uno hasta el paso por cero del tono del clip más cercano a sus ms (sin escalones) y a esos dB
    (None: a 0, un hueco); detrás, el tono a su nivel."""
    filtros = {}
    for k in clips:
        hz, desde, partes = casos.CLIPS_3X8[k]['hz'], 0.0, []
        for ms, db in tramos:
            hasta = round(ms * 2 * hz / 1000) / (2 * hz)
            if db is not None:
                tramo = (f'gte(t,{desde:.9f})*' if desde else '') + f'lt(t,{hasta:.9f})'
                partes.append(f'{10 ** (db / 20):.6f}*{tramo}')
            desde = hasta
        ganancia = '+'.join(partes + [f'gte(t,{desde:.9f})'])
        filtros[k] = f"aeval=exprs='val(0)*({ganancia})|val(1)*({ganancia})':c=same"
    return filtros


def tonos(factores=(1, 1, 1), tarde=0.0):
    """El audio de A2 por expresión (como adv_r2.base de la lente de la ronda 3): el tono de cada clip con su
    frecuencia por su factor, fase 0 al empezar su clip y cortes secos; todo tarde s (delante sigue el primer tono)."""
    t = f'(t-{tarde})' if tarde else 't'
    partes = [f"{vectores.amplitud(c['dbfs'])}*sin(2*PI*{c['hz'] * f:.6f}*({t}-{8 * k}))"
              for k, (c, f) in enumerate(zip(casos.CLIPS_3X8, factores))]
    return f'{partes[0]}*lt({t},8)+{partes[1]}*gte({t},8)*lt({t},16)+{partes[2]}*gte({t},16)'


def huecos(*tramos):
    """La ganancia por expresión de unos huecos secos [(desde, hasta)] en segundos: 0 dentro y 1 fuera."""
    return '(1' + ''.join(f'+(-1.000000)*gte(t,{a:.9f})*lt(t,{b:.9f})' for a, b in tramos) + ')'


def largo(k, ciclos):
    """El tono del clip k con ciclos de más (enteros: sin clic ni hueco) y sin deriva: retrasa lo que va detrás."""
    clip = casos.CLIPS_3X8[k]
    seno = f"{vectores.amplitud(clip['dbfs'])}*sin(2*PI*{clip['hz']}*t)"
    return f"apad=pad_dur={ciclos / clip['hz']:.6f},aeval=exprs='{seno}|{seno}':c=same"


def coseno(k):
    clip = casos.CLIPS_3X8[k]
    return COSENO.format(vectores.amplitud(clip['dbfs']), clip['hz'])


def h264(viejo, nuevo):
    return [nuevo if x == viejo else x for x in H264]


# (nombre, caso, defecto, puertas que tienen que fallar). El defecto: ('montar', {video, audio, clips, codec,
# ganancia}) desde los vectores; ('remux', [argumentos]) desde la referencia de A2; o una clase de hacer().
CASOS = (
    ('referencia A2', 'A2', ('montar', {}), ()),
    ('sin pista de audio', 'A2', ('remux', ['-map', '0:v', '-c', 'copy']), SIN_AUDIO),
    ('un MOV («qt  »), no un MP4', 'A2', ('remux', ['-map', '0', '-c', 'copy', '-f', 'mov']), ('CI-1',)),
    ('resolución 1024×576', 'A2', ('montar', {'video': 'scale=1024:576'}), ('CI-2',)),
    ('píxel no cuadrado (SAR 4:3)', 'A2', ('montar', {'video': 'setsar=4/3'}), ('CI-2',)),
    ('24000/1001 fps', 'A2', ('ritmo', None), ('CI-3',)),
    ('faltan 2 fotogramas (y su audio)', 'A2',
     ('montar', {'video': 'trim=end_frame=574', 'audio': 'atrim=end_sample=1148000'}), ('CI-4',)),
    ('audio 62,5 ms más largo que el vídeo (CI-5 es un dato: pasa)', 'A2',
     ('remux', ['-map', '0:v', '-map', '0:a', '-c:v', 'copy', '-af', 'apad=pad_len=3000', *AAC]), ()),
    ('vídeo en MPEG-4 Part 2', 'A2', ('montar', {'codec': ['-c:v', 'mpeg4', '-q:v', '2']}), ('CI-6',)),
    ('H.264 Main (no High)', 'A2', ('montar', {'codec': h264('high', 'main')}), ('CI-6',)),
    ('H.264 High 3.1 (no 4.1)', 'A2', ('montar', {'codec': h264('4.1', '3.1')}), ('CI-6',)),
    ('negro a 2 fotogramas del corte (190)', 'A2', ('montar', {'video': NEGRO.format(190)}), ('CI-7',)),
    ('congelado de 4 fotogramas (250-253)', 'A2',
     ('montar', {'video': CONGELAR.format(251, 253, 250)}), ('CI-8',)),
    ('repetido en el corte (192 = 191; 192 es IDR: lo ve el tinte)', 'A2',
     ('montar', {'video': CONGELAR.format(192, 192, 191)}), ('CI-8',)),
    ('repetido en el corte (192 = 191; GOP 50: lo ve también freezedetect)', 'A2',
     ('montar', {'video': CONGELAR.format(192, 192, 191), 'codec': [
         x.replace('keyint=48:min-keyint=48', 'keyint=50:min-keyint=50') for x in H264]}), ('CI-8',)),
    ('control negro a 16,5 s (396)', 'A2', ('montar', {'video': NEGRO.format(396)}), ('CI-7', 'CI-9')),
    ('audio a 44,1 kHz', 'A2',
     ('remux', ['-map', '0:v', '-map', '0:a', '-c:v', 'copy', '-c:a', 'aac', '-b:a', '192k', '-ar', '44100']),
     ('CI-10',)),
    ('audio mudo', 'A2', ('mudo', None), MUDO),
    ('audio 2 fotogramas tarde', 'A2', ('remux', tarde(4000)), ('AU-4', 'AU-9')),
    ('audio 89,5 ms tarde solo por sus marcas (edit list vacío, priming sin quitar), cola recortada', 'A2',
     ('marcas', '0.09'), ('AU-4', 'AU-9')),
    ('audio 46 ms tarde (1 fotograma y 4 ms)', 'A2', ('remux', tarde(2208)), ('AU-4', 'AU-9')),
    ('audio 38 ms tarde (menos de 1 fotograma: pasa)', 'A2', ('remux', tarde(1824)), ()),
    ('audio 2101 muestras tarde (43,77 ms; medido, unos 43,6 ms en cada corte: AU-4 pasa sin redondear)', 'A2',
     ('remux', tarde(2101)), ('AU-9',)),
    ('deriva del audio del 0,3 % (24 ms en el corte 1 y 48 en el 2)', 'A2',
     ('remux', otro_audio('asetrate=47856,aresample=48000')), ('AU-4', 'AU-9')),
    ('deriva del audio del 0,25 % (20 y 40 ms en los cortes; unos 60 al final)', 'A2',
     ('remux', otro_audio('asetrate=47880,aresample=48000')), ('AU-9',)),
    ('deriva del audio del 0,177 % (14 y 28 ms en los cortes; 42,5 al final: 1 fotograma exacto, sin los 2 ms)', 'A2',
     ('remux', otro_audio('asetrate=47915,aresample=48000')), ('AU-9',)),
    ('deriva solo en el clip 3, del 1 % (unos 80 ms al final; los cortes, en su sitio)', 'A2',
     ('montar', {'ganancia': {2: LENTO}}), ('AU-9',)),
    ('deriva solo en el clip 1, del 1 %, resincronizada en el corte (con 3 ms de fundido de salida)', 'A2',
     ('montar', {'ganancia': {0: f'{LENTO},afade=t=out:st=7.997:d=0.003'}}), ('AU-9',)),
    ('el clip 3 con L a +25 ms y R a −25,9 ms y el audio 20 ms tarde (al final, L a unos 46 ms: manda el peor canal)',
     'A2', ('expresion', (tonos((1, 1, 1 / 1.003125), 0.02), tonos((1, 1, 1.00325), 0.02))), ('AU-9',)),
    ('desfases de 0 y +22,7 ms sin deriva (el clip 2 con 15 ciclos de más: pasa)', 'A2',
     ('montar', {'ganancia': {1: largo(1, 15)}, 'audio': 'atrim=end_sample=1152000'}), ()),
    ('audio de los clips 2 y 3 cambiado', 'A2', ('montar', {'clips': (0, 2, 1)}), ('AU-3', 'AU-5')),
    ('clip 2 a −2 dB', 'A2', ('montar', {'ganancia': {1: 'volume=-2dB'}}), ('AU-3',)),
    ('hueco de 21 ms al empezar los clips 2 y 3', 'A2',
     ('montar', {'ganancia': {1: HUECO.format(0.021), 2: HUECO.format(0.021)}}), ('AU-7', 'AU-8')),
    ('priming del AAC sin quitar en cada clip (sin su edit list)', 'A2', ('priming', None), ('AU-7', 'AU-8')),
    ('ráfaga de +20 dB en los 2 primeros ms de los clips 2 y 3', 'A2',
     ('montar', {'ganancia': {1: RAFAGA, 2: RAFAGA}}), ('AU-7', 'AU-8')),
    ('microfundido de 3 ms (1,5 a cada lado: pasa)', 'A2', ('montar', {'ganancia': fundidos(0.0015)}), ()),
    ('microfundido de 6 ms (3 a cada lado: pasa)', 'A2', ('montar', {'ganancia': fundidos(0.003)}), ()),
    ('fundido cruzado equipotente de 20 ms en cada corte (acrossfade qsin: no hace hueco; pasa)', 'A2',
     ('cruzado', 0.020), ()),
    ('hueco seco de 6,06 ms alineado tras cada corte, por expresión (el ruido del AAC bajo el suelo no cuenta: pasa)',
     'A2', ('expresion', (f'({tonos()})*{huecos((8, 8 + 8 / 1320), (16, 16 + 12 / 1980))}',) * 2), ()),
    ('rampa lineal a cero de 30 ms en total en cada corte (15 + 15: más de 5 ms bajo el suelo)', 'A2',
     ('montar', {'ganancia': fundidos(0.015)}), ('AU-7',)),
    ('dos baches bajo el suelo separados en cada corte (8 ms antes y 8 ms después)', 'A2',
     ('montar', {'ganancia': baches()}), ('AU-7',)),
    (NO_MONOTONO, 'A2', ('montar', {'ganancia': valle_al_empezar((3, -5), (6, -2), (10.5, None))}), ('AU-7',)),
    (CERRADO, 'A2', ('montar', {'ganancia': valle_al_empezar((3, None), (40, -3), clips=(2,))}), ('AU-7',)),
    ('escalón: los clips 2 y 3 empiezan en su pico', 'A2', ('montar', {'ganancia': {1: coseno(1), 2: coseno(2)}}),
     ('AU-8',)),
    ('impulso de −12 dBFS en la primera muestra de los clips 2 y 3', 'A2',
     ('montar', {'ganancia': {1: IMPULSO, 2: IMPULSO}}), ('AU-8',)),
    ('hueco de 1 ms al empezar los clips 2 y 3', 'A2',
     ('montar', {'ganancia': {1: HUECO.format(0.001), 2: HUECO.format(0.001)}}), ('AU-8',)),
    ('negro en el último fotograma (575; blackdetect no lo ve)', 'A2', ('montar', {'video': NEGRO.format(575)}),
     ('CI-7',)),
    ('577 fotogramas con el último negro', 'A2', ('montar', {'video': 'tpad=stop=1:color=black'}), ('CI-7',)),
    ('gs:// en los metadatos', 'A2', ('remux', ['-map', '0', '-c', 'copy', '-metadata', f'comment={VALORES[0]}']),
     ('CI-12',)),
    ('s3:// en los metadatos', 'A2', ('remux', ['-map', '0', '-c', 'copy', '-metadata', f'comment={VALORES[1]}']),
     ('CI-12',)),
    (AVISO, 'A2', ('remux', ['-map', '0', '-c', 'copy', '-metadata', f'comment={VALORES[2]}']), ()),
    ('basura al final del fichero', 'A2', ('basura', None), ('CI-13',)),
    ('truncado al 70 %', 'A2', ('truncado', None), TODAS),
    ('referencia A1 (pista muda)', 'A1', ('a1', None), ()),
    ('A1 con ruido blanco de −90 dBFS de pico (el AAC mudo real: pasa)', 'A1', ('a1', '0.0000316'), ()),
    ('A1 con ruido blanco de −70 dBFS de pico', 'A1', ('a1', '0.000316'), ('AU-6',)),
    ('A1 con los tonos', 'A1', ('referencia', None), ('AU-6',)),
    ('A1 sin pista de audio', 'A1', ('remux', ['-map', '0:v', '-c', 'copy']), ('CI-1', 'CI-10', 'CI-11', 'AU-6')),
)


def ffmpeg(*argumentos):
    subprocess.run(['ffmpeg', '-nostdin', '-hide_banner', '-v', 'error', '-y', *argumentos], check=True)


def montar(fuentes, destino, video='', audio='', clips=(0, 1, 2), codec=None, ganancia=None):
    """Los 3 clips seguidos, con un filtro de más en el vídeo o en el audio, el audio en otro orden o un códec."""
    sonidos = ''.join(f'[{i}:a]{(ganancia or {}).get(i, "anull")}[s{i}];' for i in clips)
    grafo = (f'[0:v][1:v][2:v]concat=n=3:v=1:a=0,{video + "," if video else ""}{COLOR}[v];{sonidos}'
             + ''.join(f'[s{i}]' for i in clips) + f'concat=n=3:v=0:a=1{"," + audio if audio else ""}[a]')
    entradas = [x for f in fuentes for x in ('-i', f)]
    ffmpeg(*entradas, '-filter_complex', grafo, '-map', '[v]', '-map', '[a]', *(codec or H264), *AAC, *FIJO, destino)


def hacer(defecto, fuentes, referencia, destino):
    clase, datos = defecto
    if clase == 'montar':
        montar(fuentes, destino, **datos)
    elif clase == 'remux':
        ffmpeg('-i', referencia, *datos, *FIJO, destino)
    elif clase == 'marcas':  # el audio movido solo por sus marcas (copia: un edit list vacío) y cortado a 24 s
        ffmpeg('-i', referencia, '-itsoffset', datos, '-i', referencia, '-map', '0:v', '-map', '1:a', '-c', 'copy',
               '-t', '24', *FIJO, destino)
    elif clase == 'priming':  # cada clip sin su edit list: sus 1024 muestras de retardo delante y cortado a 8 s
        entradas = [x for f in fuentes for x in ('-ignore_editlist', '1', '-i', f)]
        grafo = ''.join(f'[{n}:a]atrim=end_sample=384000,asetpts=N/SR/TB[s{n}];' for n in (1, 2, 3))
        ffmpeg('-i', referencia, *entradas, '-filter_complex', grafo + '[s1][s2][s3]concat=n=3:v=0:a=1[a]',
               '-map', '0:v', '-map', '[a]', '-c:v', 'copy', *AAC, *FIJO, destino)
    elif clase == 'cruzado':  # los audios de los clips unidos por un acrossfade qsin de datos s (se solapan: los
        # cortes del audio se adelantan la mitad, y el segundo además lo del primero) y rellenados hasta 24 s
        entradas = [x for f in fuentes for x in ('-i', f)]
        cruce = f'acrossfade=d={datos}:c1=qsin:c2=qsin'
        grafo = (f'[0:v][1:v][2:v]concat=n=3:v=1:a=0,{COLOR}[v];[0:a][1:a]{cruce}[x];'
                 f'[x][2:a]{cruce},apad,atrim=end_sample=1152000[a]')
        ffmpeg(*entradas, '-filter_complex', grafo, '-map', '[v]', '-map', '[a]', *H264, *AAC, *FIJO, destino)
    elif clase == 'expresion':  # el vídeo de los 3 clips y el audio de una expresión por canal (24 s, un solo AAC)
        entradas = [x for f in fuentes for x in ('-i', f)]
        grafo = (f'[0:v][1:v][2:v]concat=n=3:v=1:a=0,{COLOR}[v];'
                 f"aevalsrc=exprs='{datos[0]}|{datos[1]}':s=48000:d=24[a]")
        ffmpeg(*entradas, '-filter_complex', grafo, '-map', '[v]', '-map', '[a]', *H264, *AAC, *FIJO, destino)
    elif clase == 'referencia':
        shutil.copyfile(referencia, destino)
    elif clase == 'ritmo':  # el mismo H.264 con otro ritmo: 576 fotogramas a 23,976 fps
        crudo = destino + '.h264'
        ffmpeg('-i', referencia, '-map', '0:v', '-c', 'copy', '-bsf:v', 'h264_mp4toannexb', '-f', 'h264', crudo)
        ffmpeg('-r', '24000/1001', '-i', crudo, '-i', referencia, '-map', '0:v', '-map', '1:a', '-c', 'copy', *FIJO,
               destino)
    elif clase in ('mudo', 'a1'):  # la pista muda (en A1, con ruido blanco de esa amplitud de pico si la hay)
        base = referencia if clase == 'mudo' else None
        entradas = ['-i', base] if base else [x for f in fuentes for x in ('-i', f)]
        grafo = [] if base else ['-filter_complex', f'[0:v][1:v][2:v]concat=n=3:v=1:a=0,{COLOR}[v]']
        video = ['-map', '0:v', '-c:v', 'copy'] if base else ['-map', '[v]', *H264]
        sonido = f'anoisesrc=r=48000:a={datos}:c=white:s=7' if datos else 'anullsrc=r=48000:cl=stereo'
        ffmpeg(*entradas, '-f', 'lavfi', '-t', '24', '-i', sonido, *grafo, *video,
               '-map', f'{len(entradas) // 2}:a', *AAC, '-t', '24', *FIJO, destino)
    elif clase in ('basura', 'truncado'):
        with open(referencia, 'rb') as fichero:
            datos_ = fichero.read()
        with open(destino, 'wb') as fichero:
            fichero.write(datos_ + b'\x00\x00\x00\x40junkjunk\x01' if clase == 'basura'
                          else datos_[:len(datos_) * 7 // 10])
    else:
        raise ValueError(f'defecto desconocido: {clase}')


def motivos_au7(resultado):
    """Por qué falla AU-7 en cada corte y canal (L y R), sacado de su detalle en el veredicto como lo juzga
    audio.banda(): 'techo' y, si hay valle, lo que no cumple de 'unico', 'monotono' y 'cerrado', y 'bajoMs' si pasa
    del límite ('niveles' si no se midieron). [] si no hay detalle."""
    salida = []
    for x in next((y['medido'] for y in resultado['ci'] if y['id'] == 'AU-7'), None) or []:
        techo = max(x['esperado']) + audio.RAFAGA_DB + audio.EPSILON
        for c in 'LR':
            y = x.get(c)
            v = (y or {}).get('valle') or {}
            valle = [k for k in ('unico', 'monotono', 'cerrado') if v and not v[k]] + (
                ['bajoMs'] if v and v['bajoMs'] > audio.BAJO_SUELO_MS + audio.EPSILON else [])
            salida.append(['niveles'] if not y else sorted((['techo'] if y['max'] > techo else []) + valle))
    return salida


def por_corte(motivos):
    """Los motivos de AU-7 de cada corte, en L y en R (motivos_au7 los da así, seguidos)."""
    def uno(m):
        return ', '.join(m) or 'ninguno'
    return '; '.join(f'corte {k // 2 + 1}: L {uno(motivos[k])}, R {uno(motivos[k + 1])}'
                     for k in range(0, len(motivos) - 1, 2)) or 'sin detalle'


def casan_motivos(medidos, esperado):
    """Si los motivos de AU-7 medidos (motivos_au7: los de cada corte, en L y en R, seguidos) casan con esperado
    (MOTIVOS: por corte, (requeridos, tolerados)): en cada corte y canal, todos los requeridos y, aparte, solo
    tolerados. Sin detalle o con otro número de cortes, no casan."""
    return bool(medidos) and len(medidos) == 2 * len(esperado) and all(
        requeridos <= set(m) <= requeridos | tolerados
        for m, (requeridos, tolerados) in zip(medidos, [x for x in esperado for _ in 'LR']))


def pedido_motivos(esperado):
    """Lo que pide esperado (MOTIVOS) en cada corte, para el informe: «corte 1: ninguno; corte 2: cerrado (tolera
    monotono)»."""
    return '; '.join(f'corte {k}: {", ".join(sorted(requeridos)) or "ninguno"}'
                     + (f' (tolera {", ".join(sorted(tolerados))})' if tolerados else '')
                     for k, (requeridos, tolerados) in enumerate(esperado, 1))


def probar(caso, ruta, fuentes, esperado, trabajo, aviso=False, motivo=None):
    """El veredicto de un caso frente a lo esperado: las puertas que fallan, el aviso de entrega (solo en AVISO), que
    ningún valor de VALORES salga en el veredicto y, si el caso lo pide (MOTIVOS), el motivo de AU-7 en cada corte,
    en L y en R."""
    inicio = time.monotonic()
    resultado = criterio.evaluar(caso, ruta, fuentes, trabajo)
    fallan = sorted(resultado['fallan'], key=ORDEN.index)
    texto = json.dumps(criterio.json_limpio(resultado), ensure_ascii=False)
    fuga = [x for x in VALORES if x in texto]
    motivos = motivos_au7(resultado) if motivo else None
    casa = motivo is None or casan_motivos(motivos, motivo)
    return {'fallan': fallan, 'esperado': sorted(esperado, key=ORDEN.index), 'veredicto': resultado['veredicto'],
            'aviso': resultado['avisoEntrega'], 'fuga': fuga,
            'motivoAU7': None if motivo is None else {
                'esperado': [{'requeridos': sorted(r), 'tolerados': sorted(t)} for r, t in motivo],
                'pedido': pedido_motivos(motivo), 'medido': motivos},
            'bien': set(fallan) == set(esperado) and bool(resultado['avisoEntrega']) == aviso and not fuga and casa,
            'ms': round((time.monotonic() - inicio) * 1000),
            'datos': {k: resultado['datos'].get(k) for k in ('derivaAV', 'ordenVideo', 'sinClip', 'colaAac')},
            'medido': {x['id']: x['medido'] for x in resultado['ci']
                       if x['id'] in esperado or x['id'] in fallan or x['id'] in ('AU-4', 'AU-6', 'AU-7', 'AU-8', 'AU-9')}}


def comprobar_vector(ruta, clip):
    """Los fallos de un vector frente a F0.6 y casos.py (ffprobe, los tipos de cuadro y las cajas)."""
    datos, error = sondas.probe(ruta)
    if not datos:
        return [f'ffprobe: {error}']
    v = next((x for x in datos['streams'] if x.get('codec_type') == 'video'), {})
    a = next((x for x in datos['streams'] if x.get('codec_type') == 'audio'), {})
    cuadros = sondas.tipos_de_cuadro(ruta) or []
    claves = [i for i, (clave, _) in enumerate(cuadros) if clave]
    seguidas = max((len(x) for x in re.findall('B+', ''.join(t for _, t in cuadros))), default=0)
    pedido = {'codec': (v.get('codec_name'), 'h264'), 'perfil': (v.get('profile'), 'High'), 'level': (v.get('level'), 31),
              'lienzo': ((v.get('width'), v.get('height')), (1280, 720)), 'ritmo': (v.get('r_frame_rate'), '24/1'),
              'cfr': (v.get('avg_frame_rate'), '24/1'), 'pixFmt': (v.get('pix_fmt'), 'yuv420p'),
              'color': ([v.get(k) for k in ('color_range', 'color_space', 'color_transfer', 'color_primaries')],
                        ['tv', 'bt709', 'bt709', 'bt709']), 'fotogramas': (v.get('nb_read_frames'), '192'),
              'gop': (claves, [0, 48, 96, 144]), 'bFrames': (seguidas, 2), 'audio': (
                  (a.get('codec_name'), a.get('profile'), a.get('sample_rate'), a.get('channels'), a.get('duration')),
                  ('aac', 'LC', '48000', 2, f'{clip["segundos"]:.6f}')), 'moov': (sondas.cajas(ruta)['moov'], 'después')}
    fallos = [f'{k}: {medido} en vez de {esperado}' for k, (medido, esperado) in pedido.items() if medido != esperado]
    kbps = int(v.get('bit_rate') or 0) / 1000
    if not 865 * 0.85 <= kbps <= 865 * 1.15:
        fallos.append(f'bitrate: {kbps} kb/s en vez de 865 ±15 %')
    return fallos


def vectores_f06(carpeta, manifiesto, fuentes):
    """Cada vector como dice F0.6 y el mismo fichero si se genera otra vez (deterministas)."""
    otra = vectores.generar('A2', os.path.join(carpeta, 'otra-vez'))
    return {'fallos': {c['nombre']: comprobar_vector(r, c) for r, c in zip(fuentes, manifiesto['clips'])},
            'deterministas': [c['sha256'] for c in otra['clips']] == [c['sha256'] for c in manifiesto['clips']]}


def correr(carpeta, trabajadores=None):
    os.makedirs(carpeta, exist_ok=True)
    inicio = time.monotonic()
    manifiesto = vectores.generar('A2', carpeta)
    fuentes = [os.path.join(carpeta, vectores.CARPETA, c['fichero']) for c in manifiesto['clips']]
    tiempos = {'vectoresMs': round((time.monotonic() - inicio) * 1000)}
    f06 = vectores_f06(carpeta, manifiesto, fuentes)
    referencia = os.path.join(carpeta, 'referencia-A2.mp4')
    inicio = time.monotonic()
    montar(fuentes, referencia)
    hechos = []
    for n, (nombre, caso, defecto, esperado) in enumerate(CASOS):
        ruta = referencia if n == 0 else os.path.join(carpeta, f'defecto-{n:02d}.mp4')
        if n:
            hacer(defecto, fuentes, referencia, ruta)
        hechos.append((nombre, caso, ruta, esperado))
    tiempos['defectosMs'] = round((time.monotonic() - inicio) * 1000)
    inicio = time.monotonic()
    with concurrent.futures.ThreadPoolExecutor(trabajadores or min(4, os.cpu_count() or 1)) as grupo:
        futuros = [grupo.submit(probar, caso, ruta, fuentes, esperado, carpeta, nombre == AVISO, MOTIVOS.get(nombre))
                   for nombre, caso, ruta, esperado in hechos]
        resultados = [{'nombre': h[0], 'caso': h[1], **f.result()} for h, f in zip(hechos, futuros)]
    tiempos['criterioMs'] = round((time.monotonic() - inicio) * 1000)
    bien_f06 = f06['deterministas'] and not any(f06['fallos'].values())
    informe = {'ffmpeg': manifiesto['ffmpeg'], 'vectores': manifiesto['clips'], 'vectoresF06': f06,
               'tiempos': tiempos, 'bien': bien_f06 and all(r['bien'] for r in resultados), 'casos': resultados}
    with open(os.path.join(carpeta, 'autoprueba.json'), 'w', encoding='utf-8') as fichero:
        json.dump(criterio.json_limpio(informe), fichero, ensure_ascii=False, indent=1, allow_nan=False)
    return informe


def resumen(informe):
    lineas = [f'### Autoprueba del criterio: {"todo casa" if informe["bien"] else "ALGO NO CASA"}', '',
              f'- {informe["ffmpeg"]}; tiempos en ms: {informe["tiempos"]}',
              '- Vectores: ' + '; '.join(f'{c["nombre"]} {c["bytes"]} B sha256 {c["sha256"][:16]}… ({c["ms"]} ms)'
                                         for c in informe['vectores']),
              f'- Vectores como F0.6: {informe["vectoresF06"]["fallos"]}; deterministas (otra vez, el mismo '
              f'sha256): {informe["vectoresF06"]["deterministas"]}', '',
              '| Caso | Defecto | Tienen que fallar | Fallan | Aviso de entrega | Casa |', '|---|---|---|---|---|---|']
    for r in informe['casos']:
        aviso = ', '.join(f'{x["tag"]} ({", ".join(x["reglas"])})' for x in r['aviso']) or 'no'
        m = r.get('motivoAU7')
        pedido = f' (AU-7, en L y en R, exactamente: {m["pedido"]})' if m else ''
        visto = f' (AU-7: {por_corte(m["medido"] or [])})' if m else ''
        lineas.append(f'| {r["caso"]} | {r["nombre"]} | {", ".join(r["esperado"]) or "ninguna (PASA)"}{pedido} | '
                      f'{", ".join(r["fallan"]) or "ninguna (PASA)"}{visto} | {aviso} | '
                      f'{"sí" if r["bien"] else "**NO**" + (" (sale el valor de un tag)" if r["fuga"] else "")} |')
    return '\n'.join(lineas) + '\n'


def main(argv):
    if len(argv) != 2:
        print('uso: python3 -I -B autoprueba.py <carpeta de trabajo>', file=sys.stderr)
        return 2
    informe = correr(argv[1])
    print(resumen(informe))
    return 0 if informe['bien'] else 1


if __name__ == '__main__':
    sys.exit(main(sys.argv))
