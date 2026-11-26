"""Sondas del criterio del montaje (F2, I1a): ffprobe y ffmpeg con los comandos de F0.7 y la lectura de lo que
dicen. Corren en la herramienta de medida (sin red); los lectores (leer_*) pasan texto a datos y se prueban sin
ffmpeg (tests/test_criterio.py). Comandos de F0.7 (artifacts/montaje-lambda-20261118/veredictos/
F0.7-revision-videos.json, medicion_codebuild.comandos):
- contenedor y pistas: ffprobe -v error -print_format json -show_format -show_streams -count_frames;
- sonoridad: ffmpeg -nostats -i in.mp4 -filter_complex ebur128=peak=true -f null - (el resumen: I y Peak);
- negros: ffmpeg -i in.mp4 -vf blackdetect=d=0.04:pic_th=0.98 -f null -; y, como blackdetect cierra al final el
  tramo negro con el pts del último fotograma (dura 0 s y no sale), también blackframe en cada fotograma, con el
  mismo umbral (el 98 % de los píxeles por debajo del 10 % del rango): «0 fotogramas negros en todo el MP4»;
- congelados: ffmpeg -i in.mp4 -vf freezedetect=n=0.001:d=0.08 -f null - y framemd5 de los fotogramas;
- control: ffmpeg -ss T -i in.mp4 -frames:v 1 ctrl_T.png (aquí, con blackframe para decir si es negro);
- integridad: ffmpeg -v error -i in.mp4 -f null - y las cajas de primer nivel (moov presente, sin truncar).
Además, para el audio y los cortes: el PCM de 16 bits a 48 kHz en estéreo, cada muestra en su sitio según el pts
(aresample rellena con silencio un audio que empieza tarde o tiene un salto de marcas, y quita lo que va antes del
0; sin eso, un desfase hecho con un edit list vacío no se ve) y, de cada fotograma (160×90, MUESTRA), la media
de Y, U y V y el percentil 90 de Y (signalstats). Desde I1b-1a, un dato sin puerta (visto de revision-videos a la
pregunta 9 de E2): SSIM y PSNR del vídeo frente a sus fuentes seguidas, en una pasada más (calidad). Contra fuentes
sintéticas salen pesimistas: es un dato con asterisco, y el juicio perceptual es de F6.
"""
import array
import json
import math
import os
import re
import struct
import subprocess
import sys

BLACKDETECT = 'blackdetect=d=0.04:pic_th=0.98'
FREEZEDETECT = 'freezedetect=n=0.001:d=0.08'
EBUR128 = 'ebur128=peak=true'
# Un píxel es negro por debajo del 10 % del rango limitado (16 + 0,10 × 219, como pix_th de blackdetect) y un
# fotograma, con el 98 % de sus píxeles así (pic_th 0,98).
NEGRO_PIXEL, NEGRO_CUADRO = 38, 98.0
NEGRO_POR_CUADRO = f'blackframe=amount={int(NEGRO_CUADRO)}:threshold={NEGRO_PIXEL}'
# El PCM por el pts, como un reproductor: compensa solo el inicio de la pista (first_pts=0) y toma el resto de
# muestras seguidas (min_hard_comp alto), así un hueco o un desfase tapado con las marcas a mitad del audio se ve.
PCM_POR_PTS = 'aresample=async=1:min_hard_comp=1000:first_pts=0'
# La muestra de cada fotograma para las medias (estadisticas): 160×90 en bicubic, como antes, con redondeo exacto.
# Sin accurate_rnd ni bitexact, el swscale de ffmpeg 7.1 en x64 escala en vertical con yuv2yuvX (pmulhw: trunca
# cada producto) y un croma corrido en un entero no sale corrido en ese entero: en la CI de #55 (26-11), hasta 0,22
# de error en el (ΔU, ΔV) del modelo de color. En arm64 (NEON) ya era exacto. Son los flags de las pruebas FATE.
MUESTRA = 'scale=160:90:flags=bicubic+accurate_rnd+bitexact'
FFMPEG = ['ffmpeg', '-nostdin', '-hide_banner']
PLAZO = 900
NUMERO = r'(-?[0-9]+(?:\.[0-9]+)?|-inf|inf|nan)'


def correr(argv, binario=False, plazo=PLAZO):
    """(código, salida, errores) de argv; nunca lanza por un código distinto de 0."""
    hecho = subprocess.run(argv, capture_output=True, timeout=plazo)
    salida = hecho.stdout if binario else hecho.stdout.decode('utf-8', 'replace')
    return hecho.returncode, salida, hecho.stderr.decode('utf-8', 'replace')


def numero(texto):
    return float('-inf') if texto == '-inf' else float(texto)


def leer_ebur128(texto):
    """{'I': LUFS, 'pico': dBFS} del último resumen de ebur128 (Summary), o None si no hay."""
    resumen = texto.rsplit('Summary:', 1)
    if len(resumen) != 2:
        return None
    integrada = re.search(rf'^\s*I:\s+{NUMERO} LUFS', resumen[1], re.M)
    pico = re.search(rf'^\s*Peak:\s+{NUMERO} dBFS', resumen[1], re.M)
    if not integrada:
        return None
    return {'I': numero(integrada.group(1)), 'pico': numero(pico.group(1)) if pico else None}


def leer_negros(texto):
    return [[float(x) for x in m] for m in re.findall(
        r'black_start:\s*([0-9.]+)\s+black_end:\s*([0-9.]+)\s+black_duration:\s*([0-9.]+)', texto)]


def leer_congelados(texto):
    return [float(x) for x in re.findall(r'lavfi\.freezedetect\.freeze_start:\s*([0-9.]+)', texto)]


def leer_framemd5(texto):
    """Los md5 de los fotogramas del flujo 0, en orden de presentación."""
    salida = []
    for linea in texto.splitlines():
        partes = [x.strip() for x in linea.split(',')]
        if len(partes) == 6 and partes[0] == '0' and not linea.startswith('#'):
            salida.append(partes[5])
    return salida


def leer_metadatos(texto, claves=('YAVG', 'UAVG', 'VAVG', 'YHIGH')):
    """[{clave: valor, 'pts': segundos}] por fotograma de «metadata=print» de signalstats."""
    cuadros, actual = [], None
    for linea in texto.splitlines():
        if linea.startswith('frame:'):
            tiempo = re.search(r'pts_time:(-?[0-9.]+)', linea)
            actual = {'pts': float(tiempo.group(1)) if tiempo else None}
            cuadros.append(actual)
        elif actual is not None and linea.startswith('lavfi.signalstats.'):
            clave, _, valor = linea[len('lavfi.signalstats.'):].partition('=')
            if clave in claves:
                actual[clave] = float(valor)
    return cuadros


def leer_pblack(texto):
    """El pblack de blackframe (porcentaje de píxeles negros) del último fotograma, o None."""
    valores = re.findall(r'pblack:\s*([0-9.]+)', texto)
    return float(valores[-1]) if valores else None


def leer_cuadros_negros(texto):
    """Los fotogramas (su número, desde 0) que blackframe da por negros."""
    return [int(x) for x in re.findall(r'\bframe:\s*([0-9]+)\s+pblack:', texto)]


def leer_calidad(texto):
    """{'ssim': {'Y', 'U', 'V', 'All'}, 'psnr': {'y', 'u', 'v', 'media', 'peor', 'mejor'}} del resumen de los
    filtros ssim y psnr de ffmpeg (el PSNR del fotograma peor es su «min»; inf si es idéntico), o None si falta."""
    ssim = re.search(rf'SSIM Y:{NUMERO} \([^)]*\) U:{NUMERO} \([^)]*\) V:{NUMERO} \([^)]*\) All:{NUMERO}', texto)
    psnr = re.search(rf'PSNR y:{NUMERO} u:{NUMERO} v:{NUMERO} average:{NUMERO} min:{NUMERO} max:{NUMERO}', texto)
    if not ssim or not psnr:
        return None
    return {'ssim': dict(zip(('Y', 'U', 'V', 'All'), map(numero, ssim.groups()))),
            'psnr': dict(zip(('y', 'u', 'v', 'media', 'peor', 'mejor'), map(numero, psnr.groups())))}


def cajas(ruta):
    """Las cajas de primer nivel del MP4: {'lista': [[tipo, bytes]], 'completo', 'moov'}; completo si van de punta
    a punta del fichero sin pasarse; moov «antes» o «después» del mdat (o None)."""
    tamano, lista, posicion = os.path.getsize(ruta), [], 0
    with open(ruta, 'rb') as fichero:
        while posicion + 8 <= tamano:
            fichero.seek(posicion)
            largo, tipo = struct.unpack('>I4s', fichero.read(8))
            if largo == 1:
                largo = struct.unpack('>Q', fichero.read(8))[0]
            elif largo == 0:
                largo = tamano - posicion
            nombre = tipo.decode('latin-1')
            if largo < 8 or not re.fullmatch(r'[ -~]{4}', nombre):
                break
            lista.append([nombre, largo])
            posicion += largo
    tipos = [x[0] for x in lista]
    moov = None
    if 'moov' in tipos and 'mdat' in tipos:
        moov = 'antes' if tipos.index('moov') < tipos.index('mdat') else 'después'
    return {'lista': lista[:20], 'completo': posicion == tamano, 'moov': moov}


def probe(mp4):
    codigo, salida, errores = correr(['ffprobe', '-v', 'error', '-print_format', 'json', '-show_format',
                                      '-show_streams', '-count_frames', mp4])
    try:
        datos = json.loads(salida) if codigo == 0 else None
    except ValueError:
        datos = None
    return datos, (None if datos else (errores.strip() or f'ffprobe salió con {codigo}')[:500])


def tipos_de_cuadro(mp4):
    """[(clave, tipo)] de cada fotograma de vídeo: si es clave y su tipo (I, P o B)."""
    codigo, salida, _ = correr(['ffprobe', '-v', 'error', '-select_streams', 'v:0', '-show_entries',
                                'frame=key_frame,pict_type', '-of', 'csv=p=0', mp4])
    if codigo:
        return None
    return [(x.split(',')[0] == '1', x.split(',')[1]) for x in salida.split() if ',' in x]


def ebur128(mp4, desde=None, hasta=None):
    filtro = EBUR128 if desde is None else f'atrim=start={desde}:end={hasta},{EBUR128}'
    _, _, errores = correr([*FFMPEG, '-nostats', '-i', mp4, '-filter_complex', filtro, '-f', 'null', '-'])
    return leer_ebur128(errores)


def negros(mp4):
    codigo, _, errores = correr([*FFMPEG, '-i', mp4, '-vf', BLACKDETECT, '-f', 'null', '-'])
    return None if codigo else leer_negros(errores)


def cuadros_negros(mp4):
    """Los fotogramas negros, uno a uno (blackframe con el umbral de blackdetect), o None si no corre."""
    codigo, _, errores = correr([*FFMPEG, '-i', mp4, '-map', '0:v:0', '-vf', NEGRO_POR_CUADRO, '-f', 'null', '-'])
    return None if codigo else leer_cuadros_negros(errores)


def congelados(mp4):
    codigo, _, errores = correr([*FFMPEG, '-i', mp4, '-vf', FREEZEDETECT, '-f', 'null', '-'])
    return None if codigo else leer_congelados(errores)


def md5s(mp4):
    codigo, salida, _ = correr([*FFMPEG, '-v', 'error', '-i', mp4, '-map', '0:v:0', '-f', 'framemd5', '-'])
    return None if codigo else leer_framemd5(salida)


def estadisticas(mp4, trabajo, nombre='croma'):
    """[{'YAVG', 'UAVG', 'VAVG', 'YHIGH'}] por fotograma de vídeo (reducido a 160×90: MUESTRA)."""
    ruta = os.path.join(trabajo, nombre + '.txt')
    codigo, _, _ = correr([*FFMPEG, '-v', 'error', '-i', mp4, '-map', '0:v:0', '-vf',
                           f'{MUESTRA},signalstats,metadata=mode=print:file={ruta}', '-f', 'null', '-'])
    if codigo or not os.path.exists(ruta):
        return None
    with open(ruta, encoding='utf-8') as fichero:
        return leer_metadatos(fichero.read())


def calidad(mp4, fuentes):
    """SSIM y PSNR (leer_calidad) del vídeo del MP4 frente a sus fuentes seguidas (concat), los dos en yuv420p y
    desde su primer fotograma, en una sola pasada; None si no corre (otro lienzo, una fuente que no se lee…)."""
    entradas = [x for ruta in (mp4, *fuentes) for x in ('-i', ruta)]
    grafo = (''.join(f'[{n}:v:0]' for n in range(1, len(fuentes) + 1)) + f'concat=n={len(fuentes)}:v=1:a=0,'
             'format=yuv420p,setpts=PTS-STARTPTS,split[r1][r2];[0:v:0]format=yuv420p,setpts=PTS-STARTPTS,split[s1][s2];'
             '[s1][r1]ssim[a];[s2][r2]psnr[b]')
    codigo, _, errores = correr([*FFMPEG, '-nostats', *entradas, '-filter_complex', grafo, '-map', '[a]', '-map', '[b]',
                                 '-f', 'null', '-'])
    return None if codigo else leer_calidad(errores)


def control(mp4, segundos, trabajo):
    """El fotograma de control en segundos (ffmpeg -ss T -frames:v 1, a PNG) y su pblack."""
    ruta = os.path.join(trabajo, f'ctrl_{segundos}.png')
    codigo, _, errores = correr([*FFMPEG, '-y', '-ss', str(segundos), '-i', mp4, '-frames:v', '1', '-vf',
                                 f'blackframe=amount=0:threshold={NEGRO_PIXEL}', ruta])
    extraido = codigo == 0 and os.path.exists(ruta) and os.path.getsize(ruta) > 0
    pblack = leer_pblack(errores) if extraido else None
    return {'segundos': segundos, 'extraido': extraido, 'pblack': pblack,
            'negro': None if pblack is None else pblack >= NEGRO_CUADRO}


def integridad(mp4):
    codigo, _, errores = correr([*FFMPEG, '-v', 'error', '-i', mp4, '-f', 'null', '-'])
    return {'codigo': codigo, 'errores': errores.strip()[:1000]}


def pcm(mp4):
    """(izquierda, derecha): las muestras de 16 bits a 48 kHz del primer audio, en su sitio según el pts y desde el
    0 del fichero (el mismo 0 que el pts de los fotogramas), o None."""
    codigo, salida, _ = correr([*FFMPEG, '-v', 'error', '-i', mp4, '-map', '0:a:0', '-af', PCM_POR_PTS, '-ac', '2',
                                '-ar', '48000', '-f', 's16le', '-'], binario=True)
    if codigo or not salida:
        return None
    muestras = array.array('h')
    muestras.frombytes(salida[:len(salida) // 4 * 4])
    if sys.byteorder != 'little':
        muestras.byteswap()
    return muestras[0::2], muestras[1::2]


def version():
    _, salida, _ = correr(['ffmpeg', '-hide_banner', '-version'])
    return salida.split('\n', 1)[0]


def finito(valor):
    return isinstance(valor, (int, float)) and math.isfinite(valor)
