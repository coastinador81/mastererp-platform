"""Autoprueba del criterio (F2, I1a), en la herramienta de medida y sin red: el criterio tiene que dar PASA con una
referencia buena y FALLA justo en sus puertas con cada defecto sintético, sobre vectores reales.

1. Genera los vectores de A2 (vectores.py: los 3 clips de 8 s parecidos a Veo) y los prueba aquí: cada uno como
   dice F0.6 (ffprobe: H.264 High 3.1, 1280×720, 24/1, yuv420p, BT.709 limitado, 192 fotogramas, GOP 48, 2
   B-frames seguidos, 865 kb/s ±15 %, AAC-LC a 48 kHz en estéreo de 8 s y el moov al final) y deterministas (otra
   vez, el mismo sha256).
2. Monta con ffmpeg la referencia de A2, como debería salir de FilmCraft: los 3 clips seguidos, vídeo H.264 High
   (sin B-frames, para que un fotograma repetido salga idéntico al decodificar) y AAC a 48 kHz en estéreo; y la de
   A1: el mismo vídeo con una pista AAC muda.
3. Hace cada defecto (desde los vectores o desde la referencia) y lo pasa por criterio.evaluar. Cada defecto dice
   qué puertas tienen que fallar: el conjunto que falla tiene que ser ESE, ni una más ni una menos. Casi todos
   tocan una sola puerta; los que no pueden (sin audio, control negro, mudo, truncado…) dicen cuáles y por qué.
   Desde la revisión de I1a, también los que antes pasaban: el audio tarde solo por sus marcas de tiempo, 46 ms
   tarde (38 ms pasa), la deriva, un hueco, el priming sin quitar y una ráfaga en los cortes (AU-7) y el negro
   en el último fotograma.
Deja <carpeta>/autoprueba.json (cada caso: esperado, fallan, bien y lo que tardó) e imprime el resumen en
Markdown. Sale con 0 si todo casa, 1 si no y 2 si los argumentos no valen.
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

import criterio  # noqa: E402
import sondas  # noqa: E402
import vectores  # noqa: E402

COLOR = 'setparams=range=tv:color_primaries=bt709:color_trc=bt709:colorspace=bt709'
H264 = ['-c:v', 'libx264', '-profile:v', 'high', '-preset', 'veryfast', '-crf', '20', '-x264-params',
        'keyint=48:min-keyint=48:scenecut=0:bframes=0', '-pix_fmt', 'yuv420p', '-color_range', 'tv',
        '-colorspace', 'bt709', '-color_primaries', 'bt709', '-color_trc', 'bt709']
AAC = ['-c:a', 'aac', '-b:a', '192k', '-ar', '48000', '-ac', '2']
FIJO = ['-map_metadata', '-1', '-fflags', '+bitexact', '-flags:v', '+bitexact', '-flags:a', '+bitexact']
NEGRO = "drawbox=x=0:y=0:w=iw:h=ih:color=black:t=fill:enable='eq(n,{})'"
CONGELAR = 'split[f1][f2];[f1][f2]freezeframes=first={}:last={}:replace={}'  # el 2.º flujo da el fotograma
# En los 21 primeros ms de un clip (t es el tiempo de cada muestra, desde el inicio del clip): silencio o +20 dB
# durante 2 ms.
HUECO = "aeval=exprs='val(0)*gte(t,0.021)|val(1)*gte(t,0.021)':c=same"
RAFAGA = "aeval=exprs='val(0)*(1+9*lt(t,0.002))|val(1)*(1+9*lt(t,0.002))':c=same"
ORDEN = tuple(f'CI-{n}' for n in range(1, 14)) + tuple(f'AU-{n}' for n in range(1, 8))
AUDIO_A2 = ('AU-1', 'AU-2', 'AU-3', 'AU-4', 'AU-5', 'AU-7')  # las puertas de audio de A2 (AU-6 es la de A1)
TODAS = tuple(x for x in ORDEN if x != 'AU-6')
SIN_AUDIO = ('CI-1', 'CI-10', 'CI-11') + AUDIO_A2
MUDO = AUDIO_A2


def otro_audio(filtro):
    """El remux de la referencia con el vídeo copiado y el audio por filtro y cortado a 24 s (1.152.000 muestras)."""
    return ['-map', '0:v', '-map', '0:a', '-c:v', 'copy', '-af', f'{filtro},atrim=end_sample=1152000', *AAC]


def tarde(muestras):
    return otro_audio(f'adelay=delays={muestras}S:all=1')


# (nombre, caso, defecto, puertas que tienen que fallar). El defecto: ('montar', {video, audio, clips, codec,
# ganancia}) desde los vectores; ('remux', [argumentos]) desde la referencia de A2; o una clase de hacer().
CASOS = (
    ('referencia A2', 'A2', ('montar', {}), ()),
    ('sin pista de audio', 'A2', ('remux', ['-map', '0:v', '-c', 'copy']), SIN_AUDIO),
    ('resolución 1024×576', 'A2', ('montar', {'video': 'scale=1024:576'}), ('CI-2',)),
    ('24000/1001 fps', 'A2', ('ritmo', None), ('CI-3',)),
    ('faltan 2 fotogramas (y su audio)', 'A2',
     ('montar', {'video': 'trim=end_frame=574', 'audio': 'atrim=end_sample=1148000'}), ('CI-4',)),
    ('audio 62,5 ms más largo que el vídeo', 'A2',
     ('remux', ['-map', '0:v', '-map', '0:a', '-c:v', 'copy', '-af', 'apad=pad_len=3000', *AAC]), ('CI-5',)),
    ('vídeo en MPEG-4 Part 2', 'A2', ('montar', {'codec': ['-c:v', 'mpeg4', '-q:v', '2']}), ('CI-6',)),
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
    ('audio 2 fotogramas tarde', 'A2', ('remux', tarde(4000)), ('AU-4',)),
    ('audio 89,5 ms tarde solo por sus marcas (edit list vacío, priming sin quitar), cola recortada', 'A2',
     ('marcas', '0.09'), ('AU-4',)),
    ('audio 46 ms tarde (1 fotograma y 4 ms)', 'A2', ('remux', tarde(2208)), ('AU-4',)),
    ('audio 38 ms tarde (menos de 1 fotograma: pasa)', 'A2', ('remux', tarde(1824)), ()),
    ('deriva del audio del 0,3 % (24 ms en el corte 1 y 48 en el 2)', 'A2',
     ('remux', otro_audio('asetrate=47856,aresample=48000')), ('AU-4',)),
    ('audio de los clips 2 y 3 cambiado', 'A2', ('montar', {'clips': (0, 2, 1)}), ('AU-3', 'AU-5')),
    ('clip 2 a −2 dB', 'A2', ('montar', {'ganancia': {1: 'volume=-2dB'}}), ('AU-3',)),
    ('hueco de 21 ms al empezar los clips 2 y 3', 'A2', ('montar', {'ganancia': {1: HUECO, 2: HUECO}}), ('AU-7',)),
    ('priming del AAC sin quitar en cada clip (sin su edit list)', 'A2', ('priming', None), ('AU-7',)),
    ('ráfaga de +20 dB en los 2 primeros ms de los clips 2 y 3', 'A2',
     ('montar', {'ganancia': {1: RAFAGA, 2: RAFAGA}}), ('AU-7',)),
    ('negro en el último fotograma (575; blackdetect no lo ve)', 'A2', ('montar', {'video': NEGRO.format(575)}),
     ('CI-7',)),
    ('577 fotogramas con el último negro', 'A2', ('montar', {'video': 'tpad=stop=1:color=black'}), ('CI-7',)),
    ('gs:// en los metadatos', 'A2', ('remux', ['-map', '0', '-c', 'copy', '-metadata', 'comment=gs://uonify-x/y']),
     ('CI-12',)),
    ('basura al final del fichero', 'A2', ('basura', None), ('CI-13',)),
    ('truncado al 70 %', 'A2', ('truncado', None), TODAS),
    ('referencia A1 (pista muda)', 'A1', ('a1', None), ()),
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
    elif clase == 'referencia':
        shutil.copyfile(referencia, destino)
    elif clase == 'ritmo':  # el mismo H.264 con otro ritmo: 576 fotogramas a 23,976 fps
        crudo = destino + '.h264'
        ffmpeg('-i', referencia, '-map', '0:v', '-c', 'copy', '-bsf:v', 'h264_mp4toannexb', '-f', 'h264', crudo)
        ffmpeg('-r', '24000/1001', '-i', crudo, '-i', referencia, '-map', '0:v', '-map', '1:a', '-c', 'copy', *FIJO,
               destino)
    elif clase in ('mudo', 'a1'):
        base = referencia if clase == 'mudo' else None
        entradas = ['-i', base] if base else [x for f in fuentes for x in ('-i', f)]
        grafo = [] if base else ['-filter_complex', f'[0:v][1:v][2:v]concat=n=3:v=1:a=0,{COLOR}[v]']
        video = ['-map', '0:v', '-c:v', 'copy'] if base else ['-map', '[v]', *H264]
        ffmpeg(*entradas, '-f', 'lavfi', '-t', '24', '-i', 'anullsrc=r=48000:cl=stereo', *grafo, *video,
               '-map', f'{len(entradas) // 2}:a', *AAC, '-t', '24', *FIJO, destino)
    elif clase in ('basura', 'truncado'):
        with open(referencia, 'rb') as fichero:
            datos_ = fichero.read()
        with open(destino, 'wb') as fichero:
            fichero.write(datos_ + b'\x00\x00\x00\x40junkjunk\x01' if clase == 'basura'
                          else datos_[:len(datos_) * 7 // 10])
    else:
        raise ValueError(f'defecto desconocido: {clase}')


def probar(caso, ruta, fuentes, esperado, trabajo):
    inicio = time.monotonic()
    resultado = criterio.evaluar(caso, ruta, fuentes, trabajo)
    fallan = sorted(resultado['fallan'], key=ORDEN.index)
    return {'fallan': fallan, 'esperado': sorted(esperado, key=ORDEN.index), 'veredicto': resultado['veredicto'],
            'bien': set(fallan) == set(esperado), 'ms': round((time.monotonic() - inicio) * 1000),
            'datos': {k: resultado['datos'].get(k) for k in ('clics', 'derivaAV', 'ordenVideo', 'sinClip', 'colaAac')},
            'medido': {x['id']: x['medido'] for x in resultado['ci']
                       if x['id'] in esperado or x['id'] in fallan or x['id'] in ('AU-4', 'AU-7')}}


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
        futuros = [grupo.submit(probar, caso, ruta, fuentes, esperado, carpeta) for _, caso, ruta, esperado in hechos]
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
              '| Caso | Defecto | Tienen que fallar | Fallan | Casa |', '|---|---|---|---|---|']
    for r in informe['casos']:
        lineas.append(f'| {r["caso"]} | {r["nombre"]} | {", ".join(r["esperado"]) or "ninguna (PASA)"} | '
                      f'{", ".join(r["fallan"]) or "ninguna (PASA)"} | {"sí" if r["bien"] else "**NO**"} |')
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
