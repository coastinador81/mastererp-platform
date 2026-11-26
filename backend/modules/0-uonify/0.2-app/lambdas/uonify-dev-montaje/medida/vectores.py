"""Vectores de los casos A1 y A2 (F2, I1a): clips parecidos a los de Veo (F0.6), hechos con ffmpeg DENTRO de la
herramienta de medida (medida/herramienta.sh vectores), sin red y antes de pedir credenciales. Nunca se suben a
git (el job los genera en cada run) y nunca entran en la imagen del motor.

Cada clip de casos.CLIPS_3X8 (8 s):
- imagen: testsrc2 a 1280×720 y 24 fps (con movimiento), un tinte de su color sobre todo el cuadro (drawbox con
  opacidad: el tono de color que lo distingue) y grano temporal ligero (noise con semilla fija);
- vídeo como lo registró F0.6: H.264 High, 24/1 CFR, yuv420p, BT.709 de rango limitado y unos 865 kbps; lo que
  F0.6 no registró se fija aquí y se anota (no es «de Veo»): level 3.1, GOP cerrado de 48 (keyint 48 sin
  scenecut), 2 B-frames fijos (b-adapt 0) y el moov al final, como deja ffmpeg sin +faststart;
- audio AAC-LC a 48 kHz en estéreo (128 kb/s, elección propia): un seno igual en los dos canales, con un número
  entero de ciclos en el clip (empieza y acaba en 0) y su nivel;
- -bitexact en el formato y en los códecs, sin metadatos de la entrada; y deterministas: 865 kb/s de media sin
  VBV (maxrate y bufsize con hilos hacen que x264 dé otro fichero en cada run), 4 hilos fijos de x264 (el
  fichero depende del número de hilos, no de los núcleos del runner) y un solo hilo en los filtros.
Deja <carpeta>/vectores/<clip>.mp4 y manifiesto.json: la versión de ffmpeg, los parámetros, y de cada clip sus
bytes, sha256, tinte, tono y lo que tardó. documento.preparar lo comprueba antes de usarlos.
Uso (en la herramienta): python3 -I -B vectores.py <caso> <carpeta>. Sale con 2 si los argumentos no valen.
"""
import hashlib
import json
import os
import subprocess
import sys
import time

AQUI = os.path.dirname(os.path.abspath(__file__))
if AQUI not in sys.path:  # con -I, medida/ no está en sys.path
    sys.path.insert(0, AQUI)

import casos  # noqa: E402

CARPETA, MANIFIESTO = 'vectores', 'manifiesto.json'
X264 = 'keyint=48:min-keyint=48:scenecut=0:bframes=2:b-adapt=0'
PARAMETROS = {'video': 'H.264 High 3.1, 24/1 CFR, yuv420p, BT.709 limitado, 865 kb/s de media sin VBV, GOP 48 '
                       'cerrado, 2 B-frames, 4 hilos de x264',
              'audio': 'AAC-LC, 48 kHz, estéreo, 128 kb/s, seno de ciclos enteros por clip',
              'imagen': 'testsrc2 con movimiento, tinte de color por clip y grano temporal (noise alls=6, allf=t)',
              'x264': X264, 'moov': 'al final (sin +faststart)', 'bitexact': True}


def amplitud(dbfs):
    return round(10 ** (dbfs / 20), 6)


def comando(clip, indice, ancho, alto, num, den, destino):
    """El argv de ffmpeg de un clip."""
    segundos, a, hz = clip['segundos'], amplitud(clip['dbfs']), clip['hz']
    if (hz * segundos) != int(hz * segundos):
        raise ValueError(f'{clip["nombre"]}: el tono no tiene un número entero de ciclos en el clip')
    imagen = (f'testsrc2=size={ancho}x{alto}:rate={num}/{den}:duration={segundos},'
              f'drawbox=x=0:y=0:w=iw:h=ih:color={clip["tinte"]}:t=fill,'
              f'noise=alls=6:allf=t:all_seed={1000 + indice},format=yuv420p,'
              'setparams=range=tv:color_primaries=bt709:color_trc=bt709:colorspace=bt709')
    seno = f'{a}*sin(2*PI*{hz}*t)'
    sonido = f'aevalsrc=exprs={seno}|{seno}:s=48000:d={segundos}'
    return ['ffmpeg', '-nostdin', '-hide_banner', '-v', 'error', '-y', '-filter_threads', '1', '-f', 'lavfi', '-i',
            imagen, '-f', 'lavfi', '-i', sonido, '-map', '0:v', '-map', '1:a', '-c:v', 'libx264', '-profile:v', 'high', '-level:v', '3.1',
            '-preset', 'medium', '-b:v', '865k', '-threads:v', '4', '-x264-params', X264,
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
        ruta = os.path.join(destino, clip['nombre'] + '.mp4')
        inicio = time.monotonic()
        correr(comando(clip, indice, datos['ancho'], datos['alto'], num, den, ruta), check=True)
        bytes_, sha = resumen(ruta)
        lista.append({'nombre': clip['nombre'], 'fichero': clip['nombre'] + '.mp4', 'bytes': bytes_, 'sha256': sha,
                      'segundos': clip['segundos'], 'fotogramas': round(clip['segundos'] * num / den),
                      'tinte': clip['tinte'], 'hz': clip['hz'], 'dbfs': clip['dbfs'],
                      'ms': round((time.monotonic() - inicio) * 1000)})
    manifiesto = {'caso': caso, 'ffmpeg': version(), 'parametros': PARAMETROS, 'clips': lista}
    with open(os.path.join(destino, MANIFIESTO), 'w', encoding='utf-8') as fichero:
        json.dump(manifiesto, fichero, ensure_ascii=False, indent=1)
    return manifiesto


def main(argv):
    if len(argv) != 3 or argv[1] not in casos.CASOS:
        print(f'uso: python3 -I -B vectores.py <caso> <carpeta> (casos: {", ".join(casos.CASOS)})', file=sys.stderr)
        return 2
    if not casos.CASOS[argv[1]].get('vectores'):
        print(json.dumps({'caso': argv[1], 'vectores': 'no lleva'}, ensure_ascii=False))
        return 0
    manifiesto = generar(argv[1], argv[2])
    print(json.dumps({'caso': argv[1], 'ffmpeg': manifiesto['ffmpeg'], 'clips': [
        {k: c[k] for k in ('nombre', 'bytes', 'sha256', 'ms')} for c in manifiesto['clips']]}, ensure_ascii=False))
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv))
