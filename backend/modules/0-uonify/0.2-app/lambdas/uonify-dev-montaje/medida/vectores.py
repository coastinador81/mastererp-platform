"""Vectores de los casos A1, A2, R1, R1n2, K1 y R2c (F2, I1a, I1b-1a, I1b-1b e I1b-2a): clips parecidos a los de Veo
(F0.6), hechos con ffmpeg DENTRO de la herramienta de medida (medida/herramienta.sh vectores), sin red y antes de
pedir credenciales.
Nunca se suben a git (el job los genera en cada run) y nunca entran en la imagen del motor.

Cada clip de casos.CLIPS_3X8 (8 s):
- imagen: testsrc2 al tamaño del lienzo y 24 fps (con movimiento), un tinte de su color sobre todo el cuadro
  (drawbox con opacidad: el tono de color que lo distingue) y grano temporal ligero (noise con semilla fija);
- vídeo como lo registró F0.6: H.264 High, 24/1 CFR, yuv420p, BT.709 de rango limitado y unos 865 kbps a 720p; lo
  que F0.6 no registró se fija aquí y se anota (no es «de Veo»): level 3.1 a 720p, GOP cerrado de 48 (keyint 48
  sin scenecut), 2 B-frames fijos (b-adapt 0) y el moov al final, como deja ffmpeg sin +faststart;
- audio AAC-LC a 48 kHz en estéreo (128 kb/s, elección propia): un seno igual en los dos canales, con un número
  entero de ciclos en el clip (empieza y acaba en 0) y su nivel;
- -bitexact en el formato y en los códecs, sin metadatos de la entrada; y deterministas: el bitrate de media sin
  VBV (maxrate y bufsize con hilos hacen que x264 dé otro fichero en cada run), 4 hilos fijos de x264 (el
  fichero depende del número de hilos, no de los núcleos del runner) y un solo hilo en los filtros. Son
  deterministas por arquitectura: en x64, el mismo sha256 en cada run; arm64 da otros bytes.
El level y el bitrate van por lienzo (LIENZOS; I1b-1a): 720p como en I1a (3.1 y 865 kb/s: los mismos bytes) y
1080p con 4.0 y 1.946 kb/s, los 865 kb/s escalados por los píxeles (SUPUESTO del plan: el Veo de 1080p no está
medido; con 3.1, x264 escribiría un level en el que no cabe); desde I1b-1b, 4K con 5.1 y 7.785 kb/s, los 865 kb/s
por los píxeles (×9), otro SUPUESTO: el Veo de 4K no existe (Veo no da 4K nativo). Un lienzo que no está en
LIENZOS no tiene vectores (KeyError).
Deja <carpeta>/vectores/<clip>.mp4 y manifiesto.json: la versión de ffmpeg, los parámetros, los del lienzo (level,
kb/s y de dónde salen), y de cada clip sus bytes, sha256, tinte, tono y lo que tardó. documento.preparar lo
comprueba antes de usarlos y el criterio toma de ahí el bitrate de entrada (un dato).
Desde I1b-2a, la receta RGB (E14, con visto): un clip con receta «rgb» (casos.clips_18) pone su tinte con drawbox
sobre rgb24 y vuelve a BT.709 de rango tv (RGB), dentro de gama; sin receta, el argv de antes (los mismos bytes), y
con otra, ValueError. generar() exige que su α esté en casos.ALFAS y el manifiesto lleva la receta solo si el clip
la tiene. En los casos de casos.SEPARABILIDAD (R2c), previo() mide además las fuentes (E14, pregunta 6 del visto):
SEP-1 sobre sus fotogramas interiores (separabilidad.fuente, con la regla de la salida en el orden del catálogo: la
1 sin su último fotograma, de la 2 a la 17 sin el primero ni el último y la 18 sin el primero, por la decisión
decision_pa_sep1_extremos_27_11 de revision-videos) y los congelados a 6 n (separabilidad.holgura), y los deja en
manifiesto.separabilidadFuente; en un caso puerta, sin ×2 o con un congelado de CI-8, main() sale con 1 y se para
antes de pedir las credenciales.
Uso (en la herramienta): python3 -I -B vectores.py <caso> <carpeta>. Sale con 2 si los argumentos no valen.
"""
import hashlib
import json
import os
import subprocess
import sys
import tempfile
import time

AQUI = os.path.dirname(os.path.abspath(__file__))
if AQUI not in sys.path:  # con -I, medida/ no está en sys.path
    sys.path.insert(0, AQUI)

import casos  # noqa: E402
import separabilidad  # noqa: E402
import sondas  # noqa: E402

CARPETA, MANIFIESTO = 'vectores', 'manifiesto.json'
X264 = 'keyint=48:min-keyint=48:scenecut=0:bframes=2:b-adapt=0'
# La receta RGB (E14, con visto): el tinte (la caja) sobre rgb24, dentro de gama, y vuelta a BT.709 de rango tv.
RGB = ('format=rgb24,{caja},scale=out_color_matrix=bt709:out_range=tv:flags=bicubic+accurate_rnd+full_chroma_int,'
       'format=yuv420p')
PARAR = ('{}: las fuentes no separan los 18 tintes con margen ×2 o tienen congelados de CI-8 (E14): PARAR antes de '
         'pedir las credenciales')
# (ancho, alto, num, den) → el level y los kb/s de x264, y de dónde salen.
LIENZOS = {
    (1280, 720, 24, 1): {'level': '3.1', 'kbps': 865, 'origen': 'F0.6: lo que registró del Veo de 720p'},
    (1920, 1080, 24, 1): {'level': '4.0', 'kbps': 1946,
                          'origen': 'SUPUESTO: los 865 kb/s de 720p por los píxeles (×2,25); el Veo de 1080p no está '
                                    'medido'},
    (3840, 2160, 24, 1): {'level': '5.1', 'kbps': 7785,
                          'origen': 'SUPUESTO: los 865 kb/s de 720p por los píxeles (×9); el Veo de 4K no existe (Veo '
                                    'no da 4K nativo)'},
}


def parametros(ancho, alto, num, den):
    """Los parámetros que van al manifiesto, con el level y los kb/s del lienzo (KeyError si no está en LIENZOS)."""
    lienzo = LIENZOS[(ancho, alto, num, den)]
    return {'video': f'H.264 High {lienzo["level"]}, {num}/{den} CFR, yuv420p, BT.709 limitado, {lienzo["kbps"]} kb/s '
                     'de media sin VBV, GOP 48 cerrado, 2 B-frames, 4 hilos de x264',
            'audio': 'AAC-LC, 48 kHz, estéreo, 128 kb/s, seno de ciclos enteros por clip',
            'imagen': 'testsrc2 con movimiento, tinte de color por clip y grano temporal (noise alls=6, allf=t)',
            'x264': X264, 'moov': 'al final (sin +faststart)', 'bitexact': True}


PARAMETROS = parametros(1280, 720, 24, 1)  # los de A1 y A2, como en I1a


def amplitud(dbfs):
    return round(10 ** (dbfs / 20), 6)


def comando(clip, indice, ancho, alto, num, den, destino):
    """El argv de ffmpeg de un clip (KeyError si el lienzo no está en LIENZOS). Con receta «rgb», la caja del tinte va
    dentro de RGB; sin receta, el argv de antes; con otra, ValueError."""
    segundos, a, hz = clip['segundos'], amplitud(clip['dbfs']), clip['hz']
    lienzo = LIENZOS[(ancho, alto, num, den)]
    if (hz * segundos) != int(hz * segundos):
        raise ValueError(f'{clip["nombre"]}: el tono no tiene un número entero de ciclos en el clip')
    if clip.get('receta') not in (None, 'rgb'):
        raise ValueError(f'{clip["nombre"]}: receta desconocida ({clip["receta"]}): solo «rgb» (E14)')
    caja = f'drawbox=x=0:y=0:w=iw:h=ih:color={clip["tinte"]}:t=fill'
    imagen = (f'testsrc2=size={ancho}x{alto}:rate={num}/{den}:duration={segundos},'
              f'{RGB.format(caja=caja) if clip.get("receta") else caja},'
              f'noise=alls=6:allf=t:all_seed={1000 + indice},format=yuv420p,'
              'setparams=range=tv:color_primaries=bt709:color_trc=bt709:colorspace=bt709')
    seno = f'{a}*sin(2*PI*{hz}*t)'
    sonido = f'aevalsrc=exprs={seno}|{seno}:s=48000:d={segundos}'
    return ['ffmpeg', '-nostdin', '-hide_banner', '-v', 'error', '-y', '-filter_threads', '1', '-f', 'lavfi', '-i',
            imagen, '-f', 'lavfi', '-i', sonido, '-map', '0:v', '-map', '1:a', '-c:v', 'libx264', '-profile:v', 'high',
            '-level:v', lienzo['level'], '-preset', 'medium', '-b:v', f'{lienzo["kbps"]}k', '-threads:v', '4',
            '-x264-params', X264,
            '-pix_fmt', 'yuv420p', '-color_range', 'tv', '-colorspace', 'bt709', '-color_primaries', 'bt709',
            '-color_trc', 'bt709', '-fps_mode', 'cfr', '-c:a', 'aac', '-profile:a', 'aac_low', '-b:a', '128k',
            '-ar', '48000', '-ac', '2', '-map_metadata', '-1', '-fflags', '+bitexact', '-flags:v', '+bitexact',
            '-flags:a', '+bitexact', destino]


def resumen(ruta):
    with open(ruta, 'rb') as fichero:
        datos = fichero.read()
    return len(datos), hashlib.sha256(datos).hexdigest()


def version():
    hecho = subprocess.run(['ffmpeg', '-hide_banner', '-version'], capture_output=True, text=True, check=True)
    return hecho.stdout.split('\n', 1)[0]


def generar(caso, carpeta, correr=subprocess.run):
    """Los vectores del caso en <carpeta>/vectores y su manifiesto. Devuelve el manifiesto."""
    datos = casos.CASOS[caso]
    if not datos.get('vectores'):
        raise ValueError(f'el caso {caso} no lleva vectores')
    num, den = datos['fps']
    destino = os.path.join(carpeta, CARPETA)
    os.makedirs(destino, exist_ok=True)
    lista = []
    for indice, clip in enumerate(datos['vectores']):
        if clip.get('receta') and float(clip['tinte'].rsplit('@', 1)[1]) not in casos.ALFAS:
            raise ValueError(f'{clip["nombre"]}: el α de {clip["tinte"]} no está en {casos.ALFAS} (C3)')
        ruta = os.path.join(destino, clip['nombre'] + '.mp4')
        inicio = time.monotonic()
        correr(comando(clip, indice, datos['ancho'], datos['alto'], num, den, ruta), check=True)
        bytes_, sha = resumen(ruta)
        lista.append({'nombre': clip['nombre'], 'fichero': clip['nombre'] + '.mp4', 'bytes': bytes_, 'sha256': sha,
                      'segundos': clip['segundos'], 'fotogramas': round(clip['segundos'] * num / den),
                      'tinte': clip['tinte'], 'hz': clip['hz'], 'dbfs': clip['dbfs'],
                      **({'receta': clip['receta']} if clip.get('receta') else {}),
                      'ms': round((time.monotonic() - inicio) * 1000)})
    lienzo = {'ancho': datos['ancho'], 'alto': datos['alto'], 'fps': f'{num}/{den}',
              **LIENZOS[(datos['ancho'], datos['alto'], num, den)]}
    manifiesto = {'caso': caso, 'ffmpeg': version(), 'parametros': parametros(datos['ancho'], datos['alto'], num, den),
                  'lienzo': lienzo, 'clips': lista}
    with open(os.path.join(destino, MANIFIESTO), 'w', encoding='utf-8') as fichero:
        json.dump(manifiesto, fichero, ensure_ascii=False, indent=1)
    return manifiesto


def previo(caso, manifiesto, carpeta, s=sondas):
    """E14 (pregunta 6 del visto), solo en los casos de casos.SEPARABILIDAD: SEP-1 sobre las fuentes
    (separabilidad.fuente, con la muestra de sondas.estadisticas) y sus congelados a 6 n (separabilidad.holgura),
    en manifiesto.separabilidadFuente (y en su fichero), a 4 decimales. Lo devuelve; None en los demás casos."""
    if caso not in casos.SEPARABILIDAD:
        return None
    rutas = [os.path.join(carpeta, CARPETA, c['fichero']) for c in manifiesto['clips']]
    with tempfile.TemporaryDirectory() as trabajo:
        cuadros = [s.estadisticas(ruta, trabajo, f'previo{n}') for n, ruta in enumerate(rutas)]
        por_clip = [separabilidad.holgura(ruta, trabajo, s) for ruta in rutas]
    medida = separabilidad.fuente([[(c['UAVG'], c['VAVG']) for c in x or []] for x in cuadros])
    claves = ('error', 'dMinFuentes', 'par', 'radio', 'peor', 'peorEn', 'margen', 'cumple')
    fuente = {**separabilidad.redondo({k: medida[k] for k in claves if k in medida}),
              'congelados': None if None in por_clip or not por_clip else {
                  n: sum(x[n] for x in por_clip) for n in por_clip[0]},
              'congeladosPorClip': por_clip}
    manifiesto['separabilidadFuente'] = fuente
    with open(os.path.join(carpeta, CARPETA, MANIFIESTO), 'w', encoding='utf-8') as fichero:
        json.dump(manifiesto, fichero, ensure_ascii=False, indent=1)
    return fuente


def parar(caso, fuente):
    """Si un caso puerta para antes de las credenciales (E14): sus fuentes sin ×2 o con un congelado de CI-8."""
    return bool(fuente) and casos.CASOS[caso]['criterio'] == 'puerta' and (
        fuente.get('cumple') is not True or (fuente.get('congelados') or {}).get('0.001') != 0)


def main(argv):
    if len(argv) != 3 or argv[1] not in casos.CASOS:
        print(f'uso: python3 -I -B vectores.py <caso> <carpeta> (casos: {", ".join(casos.CASOS)})', file=sys.stderr)
        return 2
    if not casos.CASOS[argv[1]].get('vectores'):
        print(json.dumps({'caso': argv[1], 'vectores': 'no lleva'}, ensure_ascii=False))
        return 0
    manifiesto = generar(argv[1], argv[2])
    fuente = previo(argv[1], manifiesto, argv[2])
    print(json.dumps({'caso': argv[1], 'ffmpeg': manifiesto['ffmpeg'], 'clips': [
        {k: c[k] for k in ('nombre', 'bytes', 'sha256', 'ms')} for c in manifiesto['clips']],
        **({'separabilidadFuente': fuente} if fuente else {})}, ensure_ascii=False))
    if parar(argv[1], fuente):
        print('::error::' + PARAR.format(argv[1]))
        return 1
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv))
