"""Autoprueba de E2 (F2, I1b-1a «1080p»), en la herramienta de medida y sin red: el bloque «lienzos» (job lienzos de
uonify-montaje-herramienta.yml, en x64). No repite lo que ya prueba la autoprueba de A2 (autoprueba.py), que no
depende del lienzo; prueba lo que cambia con él. Lleva sus propias funciones: no importa autoprueba.py. El bloque
del 4K (I1b-1b, K1) va aparte, en autoprueba_4k.py, con estas piezas.
1. Los vectores de R1 (vectores.py: los 3 clips de A2 a 1920×1080), cada uno como su lienzo (ffprobe: H.264 High
   4.0, 1920×1080, 24/1, yuv420p, BT.709 limitado, 192 fotogramas, GOP [0, 48, 96, 144], 2 B-frames seguidos, 1.946
   kb/s ±15 %, AAC-LC a 48 kHz en estéreo de 8 s y el moov al final) y deterministas (el clip 1 otra vez, el mismo
   sha256).
2. Solo en x64: los vectores de A2 con los sha256 de E1 (A2_X64), para que E2 siga siendo comparable con E1. En
   arm64, x264 y el AAC dan otros bytes: allí no aplica, y el informe lo dice. Desde I1b-2a (pregunta 8 del visto:
   C1 de R1 por sha256 en x64, sin repetir R1 en la Lambda), también los de R1 con los de los logs de preparar de
   E2a (R1_X64), sobre los vectores que el bloque ya genera, sin tiempo de más (en_x64).
3. R1-ref, como debería salir de FilmCraft a 1080p: los 3 clips seguidos en H.264 High 4.1, 20 Mbps de media y GOP
   48 sin B-frames (un fotograma repetido sale idéntico al decodificar), AAC-LC a 320 kb/s, 48 kHz y estéreo, con
   -bitexact. Tiene que PASAR, evaluada como R1, y da lo que tarda el criterio a 1080p (el ensayo del job medida)
   y los datos nuevos: bitrate y bits por píxel, desvío de croma, margen del tinte, SSIM y PSNR, y su frontera
   (casos.FRONTERAS: capacidad estructural a 20 Mbps, nunca «apto para entrega»; un dato sin puerta, que el informe
   y el resumen ponen junto a R1-ref), y su modelo de color (Decisión B; un dato sin puerta, también junto a R1-ref).
4. La respuesta conocida de la sonda de calidad (sondas.calidad; condición del visto de revision-videos), fijada
   antes de correr: la identidad, las 3 fuentes unidas por stream copy (el demuxer concat y -c copy, sin
   recodificar: los mismos fotogramas decodificados), da SSIM 1 y PSNR inf exactos (IDENTIDAD); y R1-ref, con la
   misma sonda en su evaluación, PSNR finito y SSIM All < 1 (su valor, un dato). Así la sonda, que no es puerta,
   tiene una respuesta conocida en cada corrida.
5. La respuesta conocida del modelo de color (Decisión B; condición del visto de revision-videos), fijada antes de
   correr y medida por el camino del criterio (criterio.medir_video, como R1): la identidad da Δ = (0, 0) EXACTO en
   los 3 clips; cada fuente con su croma corrido en un (a, b) entero conocido (lutyuv, sin pérdida) da ese (a, b),
   casa justo con su modelo y sigue o PARA como dice el prerregistro (CORRIMIENTOS: prueba el signo y el orden de
   los clips de punta a punta); antes, ningún corrimiento recorta en 0 o 255 (los extremos de U y V de las
   fuentes); y R1-ref (no pasa por FilmCraft) no casa con ninguno y PARA, lo esperado.
6. Cada defecto FALLA justo en su conjunto, fijado antes de correr nada (E5): «1920×1088 sin recorte» → {CI-2}, el
   riesgo propio de 1080p (macrobloques de 16); y un fotograma negro justo en el corte (el 192, el primero del clip
   2) → {CI-7, CI-8} (E17: las dos puertas disparan juntas y ninguna se come la señal de la otra).
7. Lo que tarda cada fase, con su previsión en el runner x64 (E6: prevision()).
Deja <carpeta>/autoprueba-e2.json e imprime el resumen en Markdown. Sale con 0 si todo casa, 1 si no y 2 si los
argumentos no valen.
Uso (en la herramienta): python3 -I -B autoprueba_e2.py lienzos <carpeta de trabajo>
"""
import concurrent.futures
import json
import math
import os
import platform
import re
import subprocess
import sys
import tempfile
import time

AQUI = os.path.dirname(os.path.abspath(__file__))
if AQUI not in sys.path:  # con -I, medida/ no está en sys.path
    sys.path.insert(0, AQUI)

import casos  # noqa: E402
import criterio  # noqa: E402
import modelo_color  # noqa: E402
import sondas  # noqa: E402
import vectores  # noqa: E402

BLOQUES = ('lienzos',)  # los de I1b-2, aparte: autoprueba_tintes.py (y, en I1b-2b, autoprueba_clips.py)
INFORME = 'autoprueba-e2.json'
COLOR = 'setparams=range=tv:color_primaries=bt709:color_trc=bt709:colorspace=bt709'
H264 = ['-c:v', 'libx264', '-profile:v', 'high', '-level:v', '4.1', '-preset', 'veryfast', '-b:v', '20M',
        '-x264-params', 'keyint=48:min-keyint=48:scenecut=0:bframes=0', '-pix_fmt', 'yuv420p', '-color_range', 'tv',
        '-colorspace', 'bt709', '-color_primaries', 'bt709', '-color_trc', 'bt709']
AAC = ['-c:a', 'aac', '-profile:a', 'aac_low', '-b:a', '320k', '-ar', '48000', '-ac', '2']
FIJO = ['-map_metadata', '-1', '-fflags', '+bitexact', '-flags:v', '+bitexact', '-flags:a', '+bitexact']
NEGRO = "drawbox=x=0:y=0:w=iw:h=ih:color=black:t=fill:enable='eq(n,{})'"
ORDEN = tuple(f'CI-{n}' for n in range(1, 14)) + tuple(f'AU-{n}' for n in range(1, 10))
# Los vectores de A2 en x64: autoprueba x64 45750061323 (I1a) y los runs de A1 y A2 en Lambda de E1.
A2_X64 = {'clip1': '9efa2f2fcb6b139f3b1ca59ca1dd3db2d7ad042a89e88322e3ecc95e2812cdd8',
          'clip2': '33083ea0bb3122fd149e390353ae2787c52cb931b04e12e289d69ae4b2053d4b',
          'clip3': '67576d74f66658af2763799f10a7b9e1b08d76348e1acbcb76edbc7c467bbbf2'}
# Los vectores de R1 en x64: los logs de preparar de R1 y R1n2 en E2a (runs 45891873036 y 45892278719).
R1_X64 = {'clip1': 'ede688b5227ebc9b4aea482294a4eea629aa8aa38516b3c19361981d32293c27',
          'clip2': '287797963df890598d44789351f0b073b7b9e8f1d0837bb51e6f6622a584a7fc',
          'clip3': '65ffbada4ac1a38472caf30045900c1d9b4fad2aaecb672339f9e469160091a3'}
# (nombre, caso, filtro de más en el vídeo de la referencia, puertas que tienen que fallar: fijadas antes, E5).
LIENZOS = (
    ('R1-ref: los 3 clips a 1080p como debería salir de FilmCraft', 'R1', '', ()),
    ('1920×1088 sin recorte (8 líneas de relleno abajo y el level a 4.1)', 'R1', 'pad=1920:1088:0:0', ('CI-2',)),
    ('negro justo en el corte: el 192, el primero del clip 2 (E17)', 'R1', NEGRO.format(192), ('CI-7', 'CI-8')),
)
# La respuesta conocida de sondas.calidad, fijada antes de correr: frente a la identidad (unir()), SSIM 1 y PSNR inf
# exactos en cada plano, en la media y en el peor y el mejor fotograma (lo que da ffmpeg con entradas idénticas).
IDENTIDAD = {'ssim': dict.fromkeys(('Y', 'U', 'V', 'All'), 1.0),
             'psnr': dict.fromkeys(('y', 'u', 'v', 'media', 'peor', 'mejor'), math.inf)}
IDENTIDAD_MP4 = 'identidad.mp4'
# La respuesta conocida del modelo de color (Decisión B), fijada antes de correr: por modelo, el (a, b) de cada clip,
# el entero más cercano a su predicción (casos.MODELO_COLOR; en un empate, el par, como round()), y lo que tienen que
# dar casan y el motivo de la parada. El Δ medido de cada clip tiene que ser su (a, b) a EXACTITUD o menos: es sin
# pérdida (x264 -qp 0); lutyuv suma un entero sin recortar (recortan() lo comprueba antes), la escala a 160×90 de
# sondas.estadisticas es lineal (la muestra escalada sale corrida en el mismo entero; en x64, solo con el redondeo
# exacto de sondas.MUESTRA: sin él, la CI de #55 dio hasta 0,22) y signalstats imprime 6 cifras.
# La identidad (unir()), Δ = (0, 0) exacto; R1-ref, que no pasa por FilmCraft, REFERENCIA_COLOR.
CORRIMIENTOS = (('BT.709', ((3, -11), (4, 7), (-14, 2)), ['BT.709'], ''),
                ('BT.709+curva', ((2, -8), (2, 8), (-11, 2)), ['BT.709+curva'], ''),
                ('BT.601', ((10, -7), (-4, 1), (-12, 7)), ['BT.601'], 'casa con BT.601'))
EXACTITUD = 0.01
REFERENCIA_COLOR = {'casan': [], 'pararAntesDeB1': True, 'motivo': 'no casa con ninguno'}
SIN_PERDIDA = ['-c:v', 'libx264', '-qp', '0', '-preset', 'ultrafast', '-pix_fmt', 'yuv420p']
# E6: la previsión en el runner x64 de 2 vCPU, de lo medido. El criterio: 0,05 s por fotograma de 720p a 20 Mbps en
# cada evaluación (A2 en el job medida de E1), con solo su parte de los píxeles (PARTE_PIXELES) escalada: a 20 Mbps
# el resto (CABAC, audio, arranques) no cambia con el lienzo; más la pasada nueva de SSIM y PSNR (SSIM_PSNR, una
# fracción de la evaluación), y las evaluaciones una detrás de otra (2 vCPU). Los vectores: 4,7 s por clip de 720p
# en x64 (E1), por los píxeles; comprobarlos, un clip más (el determinismo) y unos 5 s de ffprobe. Montar:
# MONTAR_X64 s por MP4 de 1080p. SUPUESTOS medidos el 26-11 en el Mac con 2 CPU, donde la evaluación de 720p tarda
# 29,8 s (en el job medida, 28,8): PARTE_PIXELES (0,21), SSIM_PSNR (0,15 a 720p y 0,20 a 1080p) y MONTAR_X64 (11,8 s
# en el Mac, por el ×2 de x64 frente al Mac en los vectores de A2). La respuesta conocida: una pasada sola de SSIM y
# PSNR (SSIM_PSNR de una evaluación sin ella) y UNIR_X64 s de unir las fuentes por stream copy. El modelo de color
# (medido el 26-11 en el Mac con 2 CPU: 34,4 s en total): EXTREMOS_X64 s de los extremos de U y V de las 3 fuentes
# (3,0), MEDIR_COLOR_X64 s por medida (la identidad, 1,6; cada salida desplazada, 2,8-2,9) y DESPLAZAR_X64 s por
# salida sin pérdida (7,0-7,1 en el Mac: el x264, por el ×2 de x64).
SEGUNDOS_FOTOGRAMA, PARTE_PIXELES, SSIM_PSNR = 0.05, 0.21, 0.2
CLIP_720P, MONTAR_X64, UNIR_X64 = 4.7, 24, 1
EXTREMOS_X64, MEDIR_COLOR_X64, DESPLAZAR_X64 = 3, 3, 14


def prevision(caso='R1', evaluaciones=len(LIENZOS)):
    """Segundos previstos de cada fase en el runner x64 (E6), para compararlos con lo medido."""
    d = casos.CASOS[caso]
    escala, fotogramas = d['ancho'] * d['alto'] / (1280 * 720), casos.fotogramas(caso)
    medir = fotogramas * SEGUNDOS_FOTOGRAMA * (1 - PARTE_PIXELES + PARTE_PIXELES * escala)
    evaluacion = medir * (1 + SSIM_PSNR)
    clip, clips = CLIP_720P * escala, len(d['vectores'])
    return {'vectores': round(clips * clip), 'comprobarVectores': round(clip + 5), 'a2X64': round(3 * CLIP_720P),
            'montar': len(LIENZOS) * MONTAR_X64, 'criterio': round(evaluaciones * evaluacion),
            'respuestaConocida': round(medir * SSIM_PSNR) + UNIR_X64,
            'modeloColor': (EXTREMOS_X64 + (1 + len(CORRIMIENTOS)) * MEDIR_COLOR_X64
                            + len(CORRIMIENTOS) * DESPLAZAR_X64), 'porEvaluacion': round(evaluacion)}


def ffmpeg(*argumentos):
    subprocess.run(['ffmpeg', '-nostdin', '-hide_banner', '-v', 'error', '-y', *argumentos], check=True)


def montar(fuentes, destino, video='', h264=H264):
    """Los clips seguidos, como debería salir de FilmCraft (el vídeo con h264, por defecto H264, y el audio con AAC),
    con un filtro de más en el vídeo."""
    n = len(fuentes)
    grafo = (''.join(f'[{i}:v]' for i in range(n)) + f'concat=n={n}:v=1:a=0,{video + "," if video else ""}{COLOR}[v];'
             + ''.join(f'[{i}:a]' for i in range(n)) + f'concat=n={n}:v=0:a=1[a]')
    ffmpeg(*[x for f in fuentes for x in ('-i', f)], '-filter_complex', grafo, '-map', '[v]', '-map', '[a]', *h264,
           *AAC, *FIJO, destino)


def comprobar_vector(ruta, clip, caso):
    """Los fallos de un vector frente a su lienzo (vectores.LIENZOS) y casos.py (ffprobe, tipos de cuadro y cajas)."""
    d = casos.CASOS[caso]
    num, den = d['fps']
    lienzo = vectores.LIENZOS[(d['ancho'], d['alto'], num, den)]
    datos, error = sondas.probe(ruta)
    if not datos:
        return [f'ffprobe: {error}']
    v = next((x for x in datos['streams'] if x.get('codec_type') == 'video'), {})
    a = next((x for x in datos['streams'] if x.get('codec_type') == 'audio'), {})
    cuadros = sondas.tipos_de_cuadro(ruta) or []
    claves = [i for i, (clave, _) in enumerate(cuadros) if clave]
    seguidas = max((len(x) for x in re.findall('B+', ''.join(t for _, t in cuadros))), default=0)
    fotogramas, ritmo = clip['segundos'] * num // den, f'{num}/{den}'
    pedido = {'codec': (v.get('codec_name'), 'h264'), 'perfil': (v.get('profile'), 'High'),
              'level': (v.get('level'), round(float(lienzo['level']) * 10)),
              'lienzo': ((v.get('width'), v.get('height')), (d['ancho'], d['alto'])),
              'ritmo': (v.get('r_frame_rate'), ritmo), 'cfr': (v.get('avg_frame_rate'), ritmo),
              'pixFmt': (v.get('pix_fmt'), 'yuv420p'),
              'color': ([v.get(k) for k in ('color_range', 'color_space', 'color_transfer', 'color_primaries')],
                        ['tv', 'bt709', 'bt709', 'bt709']), 'fotogramas': (v.get('nb_read_frames'), str(fotogramas)),
              'gop': (claves, list(range(0, fotogramas, 48))), 'bFrames': (seguidas, 2), 'audio': (
                  (a.get('codec_name'), a.get('profile'), a.get('sample_rate'), a.get('channels'), a.get('duration')),
                  ('aac', 'LC', '48000', 2, f'{clip["segundos"]:.6f}')), 'moov': (sondas.cajas(ruta)['moov'], 'después')}
    fallos = [f'{k}: {medido} en vez de {esperado}' for k, (medido, esperado) in pedido.items() if medido != esperado]
    kbps = int(v.get('bit_rate') or 0) / 1000
    if not lienzo['kbps'] * 0.85 <= kbps <= lienzo['kbps'] * 1.15:
        fallos.append(f'bitrate: {kbps} kb/s en vez de {lienzo["kbps"]} ±15 %')
    return fallos


def otra_vez(caso, manifiesto, carpeta):
    """El clip 1 del caso, generado otra vez con el mismo comando: ¿el mismo sha256? (determinista)."""
    d = casos.CASOS[caso]
    ruta = os.path.join(carpeta, f'otra-vez-{caso}-clip1.mp4')
    subprocess.run(vectores.comando(d['vectores'][0], 0, d['ancho'], d['alto'], *d['fps'], ruta), check=True)
    return vectores.resumen(ruta)[1] == manifiesto['clips'][0]['sha256']


def a2_en_x64(carpeta, maquina=None):
    """Solo en x64: los vectores de A2 con los sha256 de E1 (A2_X64). En otra arquitectura no aplica."""
    maquina = maquina or platform.machine()
    if maquina not in ('x86_64', 'AMD64'):
        return {'aplica': False, 'maquina': maquina, 'iguales': None,
                'motivo': 'fuera de x64, x264 y el AAC dan otros bytes: la comprobación es del job lienzos (x64)'}
    medidos = {c['nombre']: c['sha256'] for c in vectores.generar('A2', os.path.join(carpeta, 'a2'))['clips']}
    return {'aplica': True, 'maquina': maquina, 'medidos': medidos, 'iguales': medidos == A2_X64}


def en_x64(manifiesto, fijados, job, maquina=None):
    """Solo en x64: los sha256 de los vectores del manifiesto (los que el bloque ya hizo) frente a los fijados (R1_X64
    y K1_X64, pregunta 8 del visto). En otra arquitectura no aplica."""
    maquina = maquina or platform.machine()
    if maquina not in ('x86_64', 'AMD64'):
        return {'aplica': False, 'maquina': maquina, 'iguales': None,
                'motivo': f'fuera de x64, x264 y el AAC dan otros bytes: la comprobación es del job {job} (x64)'}
    medidos = {c['nombre']: c['sha256'] for c in manifiesto['clips']}
    return {'aplica': True, 'maquina': maquina, 'medidos': medidos, 'iguales': medidos == fijados}


def linea_x64(que, x):
    """La línea del resumen de una comprobación de en_x64() o a2_en_x64()."""
    return f'- {que} (x64): ' + (('sí' if x['iguales'] else f'**NO** ({x["medidos"]})') if x['aplica'] else
                                 f'no aplica en {x["maquina"]} ({x["motivo"]})')


def probar(caso, ruta, fuentes, esperado, trabajo, entrada=None):
    """El veredicto de un caso frente a lo esperado (las puertas que fallan, ni una más ni una menos) y sus datos, los
    que da el criterio y tal cual (None: no se pudo medir); los que no da, no aplican y no van (el modelo de color en
    K1, que no lleva prerregistro)."""
    inicio = time.monotonic()
    resultado = criterio.evaluar(caso, ruta, fuentes, trabajo, entrada, calidad=True)
    fallan, d = sorted(resultado['fallan'], key=ORDEN.index), resultado['datos']
    return {'fallan': fallan, 'esperado': sorted(esperado, key=ORDEN.index), 'veredicto': resultado['veredicto'],
            'bien': set(fallan) == set(esperado), 'ms': round((time.monotonic() - inicio) * 1000),
            'datos': {k: d[k] for k in ('bitrateSalida', 'bitrateEntrada', 'desvioCroma', 'radioTinte', 'margenTinte',
                                        'calidad', 'sinClip', 'ordenVideo', 'level', 'frontera', 'modeloColor')
                      if k in d},
            'medido': {x['id']: x['medido'] for x in resultado['ci'] if x['id'] in esperado or x['id'] in fallan
                       or x['id'] in ('CI-2', 'CI-6', 'CI-7', 'CI-8', 'AU-4')}}


def unir(fuentes, destino):
    """Las fuentes seguidas por stream copy (el demuxer concat y -c copy, sin recodificar): una salida con los mismos
    fotogramas decodificados que ellas."""
    lista = destino + '.txt'
    with open(lista, 'w', encoding='utf-8') as fichero:
        fichero.writelines("file '{}'\n".format(ruta.replace("'", "'\\''")) for ruta in fuentes)
    ffmpeg('-f', 'concat', '-safe', '0', '-i', lista, '-map', '0:v:0', '-c', 'copy', destino)


def finita(calidad):
    """Si la calidad de una salida recodificada (sondas.calidad) se midió y es finita: PSNR finito en todo y SSIM All
    < 1. La usan R1-ref aquí y K1-ref en autoprueba_4k.py."""
    ssim, psnr = ((calidad or {}).get(k) or {} for k in ('ssim', 'psnr'))
    return (bool(psnr) and all(sondas.finito(x) for x in psnr.values()) and sondas.finito(ssim.get('All'))
            and ssim['All'] < 1)


def respuesta_conocida(fuentes, referencia, carpeta):
    """La sonda de calidad con su respuesta conocida: frente a la identidad (unir()), exactamente IDENTIDAD; y la de
    R1-ref (referencia: la calidad de su evaluación), finita (finita(); su valor, un dato)."""
    ruta = os.path.join(carpeta, IDENTIDAD_MP4)
    unir(fuentes, ruta)
    identidad = sondas.calidad(ruta, fuentes)
    ssim, psnr = ((referencia or {}).get(k) or {} for k in ('ssim', 'psnr'))
    finita_ = finita(referencia)
    return {'identidad': identidad, 'esperado': IDENTIDAD, 'exacta': identidad == IDENTIDAD,
            'referencia': {'ssimAll': ssim.get('All'), 'psnrMedia': psnr.get('media'), 'psnrPeor': psnr.get('peor')},
            'finita': finita_, 'bien': identidad == IDENTIDAD and finita_}


def extremos(fuentes, carpeta):
    """[{'U': [mínimo, máximo], 'V': [mínimo, máximo]}] de cada fuente, a su tamaño (signalstats en cada fotograma)."""
    salida = []
    for n, fuente in enumerate(fuentes):
        ruta = os.path.join(carpeta, f'extremos{n}.txt')
        ffmpeg('-i', fuente, '-map', '0:v:0', '-vf', f'signalstats,metadata=mode=print:file={ruta}', '-f', 'null', '-')
        with open(ruta, encoding='utf-8') as fichero:
            cuadros = sondas.leer_metadatos(fichero.read(), ('UMIN', 'UMAX', 'VMIN', 'VMAX'))
        salida.append({p: [int(min(c[f'{p}MIN'] for c in cuadros)), int(max(c[f'{p}MAX'] for c in cuadros))]
                       for p in 'UV'})
    return salida


def recortan(limites, corrimientos=CORRIMIENTOS):
    """[(modelo, clip)] cuyo corrimiento sacaría de [0, 255] algún valor de U o V de su fuente (limites: extremos()):
    lutyuv lo recortaría y el Δ ya no sería (a, b)."""
    return [(modelo, k + 1) for modelo, pares, _, _ in corrimientos for k, ((a, b), x) in enumerate(zip(pares, limites))
            if x['U'][0] + a < 0 or x['U'][1] + a > 255 or x['V'][0] + b < 0 or x['V'][1] + b > 255]


def desplazar(fuentes, pares, destino):
    """Las fuentes seguidas, cada una con su croma corrido en su (a, b) (lutyuv u=val+a:v=val+b), en H.264 sin pérdida
    y sin audio, con el color de las demás (COLOR)."""
    n = len(fuentes)
    grafo = (''.join(f"[{i}:v]lutyuv=u='val{a:+d}':v='val{b:+d}'[c{i}];" for i, (a, b) in enumerate(pares))
             + ''.join(f'[c{i}]' for i in range(n)) + f'concat=n={n}:v=1:a=0,{COLOR}[v]')
    ffmpeg(*[x for f in fuentes for x in ('-i', f)], '-filter_complex', grafo, '-map', '[v]', *SIN_PERDIDA, *FIJO,
           destino)


def color(ruta, fuentes, carpeta):
    """El modelo de color de ruta por el camino del criterio (criterio.medir_video como R1, en una carpeta suya):
    {'dato': el de datos.modeloColor, 'crudo': los (ΔU, ΔV) de cada clip sin redondear}."""
    with tempfile.TemporaryDirectory(dir=carpeta) as trabajo:
        video = criterio.medir_video(casos.esperado('R1'), ruta, fuentes, trabajo, sondas)
    return {'dato': video.get('modeloColor'), 'crudo': video.get('deltaCrudo')}


def color_conocido(fuentes, referencia, carpeta):
    """La respuesta conocida del modelo de color, fijada antes (CORRIMIENTOS, EXACTITUD y REFERENCIA_COLOR): ningún
    corrimiento recorta; la identidad (IDENTIDAD_MP4, de respuesta_conocida()) da Δ = (0, 0) exacto en crudo; cada
    salida desplazada, medida en SU fichero, su (a, b) a EXACTITUD o menos, casan justo su modelo y su parada; y R1-ref
    (referencia: el modelo de color de SU evaluación), REFERENCIA_COLOR. Cada salida se borra tras medirla."""
    t, tiempos = time.monotonic(), {}
    limites = extremos(fuentes, carpeta)
    malos = recortan(limites)
    tiempos['extremos'], t = segundos(t), time.monotonic()
    identidad = color(os.path.join(carpeta, IDENTIDAD_MP4), fuentes, carpeta)
    identidad['bien'] = identidad['crudo'] == [[0.0, 0.0]] * len(fuentes)
    tiempos['identidad'], t = segundos(t), time.monotonic()
    salidas = []
    for n, (modelo, pares, casan, motivo) in enumerate(CORRIMIENTOS):
        ruta = os.path.join(carpeta, f'color-{n}.mp4')
        desplazar(fuentes, pares, ruta)
        hecho, bytes_, t = segundos(t), os.path.getsize(ruta), time.monotonic()
        medido = color(ruta, fuentes, carpeta)
        os.remove(ruta)  # solo hace falta su medida (y así el disco no suma las tres)
        dato, crudo = medido['dato'] or {}, medido['crudo'] or []
        cerca = len(crudo) == len(pares) and all(d is not None and math.dist(d, p) <= EXACTITUD
                                                 for d, p in zip(crudo, pares))
        salidas.append({'modelo': modelo, 'pares': pares, 'casanEsperado': casan, 'motivoEsperado': motivo,
                        'bytes': bytes_, **medido, 'segundos': [hecho, segundos(t)],
                        'bien': cerca and dato.get('casan') == casan and dato.get('motivo') == motivo
                        and dato.get('pararAntesDeB1') is bool(motivo)})
        t = time.monotonic()
    ref = {k: (referencia or {}).get(k) for k in REFERENCIA_COLOR}
    # Un dato, sin puerta: el centroide (U, V) de cada fuente en esta máquina (el de criterio.medir_video, por ruta y
    # bytes), para comparar las fuentes de x64 y arm64 (los vectores de 1080p no son los mismos bytes en las dos).
    centros = [criterio.CENTROIDES.get((f, os.path.getsize(f))) if os.path.exists(f) else None for f in fuentes]
    return {'centroidesFuente': [None if c is None else [round(x, 4) for x in c] for c in centros],
            'extremos': limites, 'recortan': malos, 'exactitud': EXACTITUD, 'identidad': identidad,
            'salidas': salidas, 'referencia': {**ref, 'esperado': REFERENCIA_COLOR, 'bien': ref == REFERENCIA_COLOR},
            'tiempos': tiempos, 'bien': (not malos and identidad['bien'] and all(s['bien'] for s in salidas)
                                         and ref == REFERENCIA_COLOR)}


def segundos(desde):
    return round(time.monotonic() - desde, 1)


def correr(bloque, carpeta, trabajadores=None):
    if bloque not in BLOQUES:
        raise ValueError(f'bloque desconocido: {bloque}')
    os.makedirs(carpeta, exist_ok=True)
    tiempos, t = {}, time.monotonic()
    manifiesto = vectores.generar('R1', carpeta)
    fuentes = [os.path.join(carpeta, vectores.CARPETA, c['fichero']) for c in manifiesto['clips']]
    tiempos['vectores'], t = segundos(t), time.monotonic()
    lienzo = {'fallos': {c['nombre']: comprobar_vector(r, c, 'R1') for r, c in zip(fuentes, manifiesto['clips'])},
              'deterministas': otra_vez('R1', manifiesto, carpeta)}
    r1 = en_x64(manifiesto, R1_X64, 'lienzos')
    tiempos['comprobarVectores'], t = segundos(t), time.monotonic()
    a2 = a2_en_x64(carpeta)
    tiempos['a2X64'], t = segundos(t), time.monotonic()
    hechos = []
    for n, (nombre, caso, video, esperado) in enumerate(LIENZOS):
        ruta = os.path.join(carpeta, f'lienzos-{n}.mp4')
        montar(fuentes, ruta, video)
        hechos.append((nombre, caso, ruta, esperado))
    tiempos['montar'], t = segundos(t), time.monotonic()
    with concurrent.futures.ThreadPoolExecutor(trabajadores or min(len(hechos), os.cpu_count() or 1)) as grupo:
        futuros = [grupo.submit(probar, caso, ruta, fuentes, esperado, carpeta, manifiesto['lienzo'])
                   for _, caso, ruta, esperado in hechos]
        resultados = [{'nombre': h[0], 'caso': h[1], **f.result()} for h, f in zip(hechos, futuros)]
    tiempos['criterio'], t = segundos(t), time.monotonic()
    conocida = respuesta_conocida(fuentes, resultados[0]['datos'].get('calidad'), carpeta)  # LIENZOS[0]: R1-ref
    tiempos['respuestaConocida'], t = segundos(t), time.monotonic()
    color_ = color_conocido(fuentes, resultados[0]['datos'].get('modeloColor'), carpeta)  # LIENZOS[0]: R1-ref
    tiempos['modeloColor'] = segundos(t)
    bien = (not any(lienzo['fallos'].values()) and lienzo['deterministas'] and a2['iguales'] is not False
            and r1['iguales'] is not False and all(r['bien'] for r in resultados) and conocida['bien']
            and color_['bien'])
    informe = {'bloque': bloque, 'ffmpeg': manifiesto['ffmpeg'], 'maquina': platform.machine(),
               'nucleos': os.cpu_count(), 'lienzo': manifiesto['lienzo'], 'vectores': manifiesto['clips'],
               'vectoresLienzo': lienzo, 'a2X64': a2, 'r1X64': r1, 'tiempos': tiempos, 'prevision': prevision(),
               'bien': bien, 'casos': resultados, 'respuestaConocida': conocida, 'modeloColor': color_}
    with open(os.path.join(carpeta, INFORME), 'w', encoding='utf-8') as fichero:
        json.dump(criterio.json_limpio(informe), fichero, ensure_ascii=False, indent=1, allow_nan=False)
    return informe


def resumen(informe):
    lineas = [f'### Autoprueba de E2, bloque «{informe["bloque"]}»: {"todo casa" if informe["bien"] else "ALGO NO CASA"}',
              '', f'- {informe["ffmpeg"]}; {informe["maquina"]} con {informe["nucleos"]} núcleos',
              f'- Tiempos en s: {informe["tiempos"]}; previstos en el runner x64 (E6): {informe["prevision"]}',
              f'- Lienzo: {informe["lienzo"]}',
              '- Vectores: ' + '; '.join(f'{c["nombre"]} {c["bytes"]} B sha256 {c["sha256"][:16]}… ({c["ms"]} ms)'
                                         for c in informe['vectores']),
              f'- Vectores como su lienzo: {informe["vectoresLienzo"]["fallos"]}; deterministas (el clip 1 otra vez, el '
              f'mismo sha256): {informe["vectoresLienzo"]["deterministas"]}',
              linea_x64('Vectores de A2 con los sha256 de E1', informe['a2X64']),
              linea_x64('Vectores de R1 con los sha256 de E2a', informe['r1X64']), '',
              '| Caso | Defecto | Tienen que fallar | Fallan | Casa | s | bpp | SSIM All | PSNR medio | Desvío de croma '
              '| Margen del tinte |', '|---|---|---|---|---|---|---|---|---|---|---|']
    for r in informe['casos']:
        d, calidad = r['datos'], r['datos'].get('calidad') or {}
        lineas.append(f'| {r["caso"]} | {r["nombre"]} | {", ".join(r["esperado"]) or "ninguna (PASA)"} | '
                      f'{", ".join(r["fallan"]) or "ninguna (PASA)"} | {"sí" if r["bien"] else "**NO**"} | '
                      f'{r["ms"] / 1000:.1f} | {(d.get("bitrateSalida") or {}).get("bpp")} | '
                      f'{(calidad.get("ssim") or {}).get("All")} | {(calidad.get("psnr") or {}).get("media")} | '
                      f'{d.get("desvioCroma")} | {d.get("margenTinte")} |')
    ref, c = informe['casos'][0], informe['respuestaConocida']  # LIENZOS[0]: R1-ref
    identidad, referencia = c['identidad'] or {}, c['referencia']
    lineas += ['', f'- Frontera de R1-ref (dato sin puerta; no cambia el veredicto): {ref["datos"].get("frontera")}',
               '- Respuesta conocida de la sonda de calidad (fijada antes de correr): la identidad (las 3 fuentes por '
               f'concat -c copy, sin recodificar) da SSIM All {(identidad.get("ssim") or {}).get("All")} y PSNR medio '
               f'{(identidad.get("psnr") or {}).get("media")}, '
               f'{"exactos (1 e inf en todo)" if c["exacta"] else "**NO** exactos"}; R1-ref, SSIM All '
               f'{referencia["ssimAll"]} y PSNR medio {referencia["psnrMedia"]}, '
               f'{"finita" if c["finita"] else "**NO** finita"}']
    return '\n'.join(lineas + lineas_color(informe)) + '\n'


def lineas_color(informe):
    """El modelo de color en el resumen: el de R1-ref (un dato, junto a ella) y la tabla de su respuesta conocida."""
    ref, c = informe['casos'][0]['datos'].get('modeloColor'), informe['modeloColor']  # LIENZOS[0]: R1-ref

    def celdas(x):
        dato = x['dato'] or {}
        deltas = '; '.join('sin fotogramas' if d is None else f'({d[0]:+.4f}, {d[1]:+.4f})' for d in x['crudo'] or [])
        decision = ((f'PARAR ({dato["motivo"]})' if dato.get('pararAntesDeB1') else 'sigue a B1') if dato
                    else 'sin medir')
        return (f'{deltas or "sin medir"} | {", ".join(dato.get("casan") or []) or "ninguno"} | {decision} | '
                f'{"sí" if x["bien"] else "**NO**"} |')
    lineas = ['- Modelo de color de R1-ref (Decisión B; dato sin puerta, no cambia el veredicto; no pasa por '
              f'FilmCraft, así que lo esperado es no casar con ninguno y PARAR): {modelo_color.texto(ref)}',
              '- Respuesta conocida del modelo de color (fijada antes de correr; por el camino del criterio, '
              f'criterio.medir_video): extremos de U y V de las fuentes {c["extremos"]}, recortan '
              f'{c["recortan"] or "ninguno"}; exactitud {c["exactitud"]} (sin pérdida); R1-ref, casan ninguno y PARAR: '
              f'{"sí" if c["referencia"]["bien"] else "**NO**"}',
              f'- Centroides (U, V) de las fuentes en esta máquina (dato sin puerta): {c.get("centroidesFuente")}', '',
              '| Salida | (a, b) de cada clip | (ΔU, ΔV) medidos, en crudo | Casan | Decisión | Casa |',
              '|---|---|---|---|---|---|', f'| identidad (concat -c copy) | (0, 0), exacto | {celdas(c["identidad"])}']
    lineas += [f'| {s["modelo"]} (lutyuv, x264 -qp 0) | {"; ".join(f"({a:+d}, {b:+d})" for a, b in s["pares"])} | '
               f'{celdas(s)}' for s in c['salidas']]
    return lineas


def main(argv):
    if len(argv) != 3 or argv[1] not in BLOQUES:
        print(f'uso: python3 -I -B autoprueba_e2.py <bloque: {", ".join(BLOQUES)}> <carpeta de trabajo>',
              file=sys.stderr)
        return 2
    informe = correr(argv[1], argv[2])
    print(resumen(informe))
    return 0 if informe['bien'] else 1


if __name__ == '__main__':
    sys.exit(main(sys.argv))
