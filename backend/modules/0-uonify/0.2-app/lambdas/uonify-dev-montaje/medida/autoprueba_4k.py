"""Autoprueba de E2 (F2, I1b-1b «4K»), en la herramienta de medida y sin red: el bloque «4k» (job lienzos4k de
uonify-montaje-herramienta.yml, en x64 y en paralelo con el job lienzos). Prueba solo lo que cambia con el 4K: lo
demás ya lo prueban la autoprueba de A2 (autoprueba.py) y el bloque «lienzos» (autoprueba_e2.py: los sha256 de los
vectores de A2 en x64, la respuesta conocida de la sonda de calidad y la del modelo de color, que K1 no lleva).
Reutiliza las piezas de autoprueba_e2.py (montar, comprobar_vector, otra_vez, probar y finita) y no importa
autoprueba.py.
1. Los vectores de K1 (vectores.py: los 3 clips de A2 a 3840×2160), cada uno como su lienzo (ffprobe: H.264 High
   5.1, 3840×2160, 24/1, yuv420p, BT.709 limitado, 192 fotogramas, GOP [0, 48, 96, 144], 2 B-frames seguidos,
   7.785 kb/s ±15 %, AAC-LC a 48 kHz en estéreo de 8 s y el moov al final) y deterministas (el clip 1 otra vez, el
   mismo sha256). Desde I1b-2a (pregunta 8 del visto), solo en x64, con los sha256 del primer run de lienzos4k
   (K1_X64, run 45914834733), sin tiempo de más (autoprueba_e2.en_x64).
2. K1-ref, como debería salir de FilmCraft a 4K: los 3 clips seguidos en H.264 High 5.1 (el level de CI-6 de K1,
   casos.LEVELS: una sola fuente, que las pruebas fijan a mano; si revision-videos lo refija, cambia una línea), 20
   Mbps de media y GOP 48 sin B-frames, AAC-LC a 320 kb/s, 48 kHz y estéreo, con -bitexact. Tiene que PASAR,
   evaluada como K1, con SSIM y PSNR medidos y finitos (la sonda de calidad corre a 4K dentro de su plazo), y da lo
   que tarda el criterio a 4K (el ensayo del job medida) y sus datos: bitrate y bits por píxel, desvío de croma,
   margen del tinte, SSIM y PSNR (con asterisco) y su frontera (casos.FRONTERAS), un dato sin puerta que el resumen
   pone junto a ella.
3. El defecto, con su conjunto fijado antes de correr (E5): «K1 con level 4.1 en vez de 5.1», K1-ref con
   h264_metadata=level=41 (el level_idc entero: h264_metadata lee «5.0» como 5) y sin recodificar (los mismos
   fotogramas y el mismo audio) → {CI-6}, y su level medido tiene que ser el pedido (#59). La copia cambia solo
   21 bytes del moov (medido el 26 y el 27-11): el level del avcC y de la SPS, el compressorname del avc1 («Lavc
   libx264», que se vacía) y el maxBitrate del audio. Hoy no los mira ninguna otra puerta; si CI-12 llegara a mirar
   el codificador, K1-ref saltaría y el defecto no, y habría que revisar este conjunto.
4. Lo que tarda cada fase, con su previsión en el runner x64 (E6: prevision()). Las 2 evaluaciones van una detrás de
   otra: en 2 vCPU no se gana nada en paralelo, y así cada fuente se mide una sola vez.
Deja <carpeta>/autoprueba-4k.json e imprime el resumen en Markdown. Sale con 0 si todo casa, 1 si no y 2 si los
argumentos no valen.
Uso (en la herramienta): python3 -I -B autoprueba_4k.py 4k <carpeta de trabajo>
"""
import json
import os
import platform
import sys
import time

AQUI = os.path.dirname(os.path.abspath(__file__))
if AQUI not in sys.path:  # con -I, medida/ no está en sys.path
    sys.path.insert(0, AQUI)

import autoprueba_e2 as e2  # noqa: E402
import casos  # noqa: E402
import criterio  # noqa: E402
import vectores  # noqa: E402

BLOQUES = ('4k',)
INFORME = 'autoprueba-4k.json'
CASO = 'K1'
LEVEL_4K = '{}.{}'.format(*divmod(casos.level(CASO), 10))  # el de CI-6 de K1: 51 → «5.1»
_LEVEL = e2.H264.index('-level:v') + 1
H264_4K = [*e2.H264[:_LEVEL], LEVEL_4K, *e2.H264[_LEVEL + 1:]]  # el H264 de la referencia con el level de 4K
# (nombre, level que se pone en la SPS sin recodificar o None, puertas que tienen que fallar: fijadas antes, E5).
DEFECTOS = (
    ('K1-ref: los 3 clips a 4K como debería salir de FilmCraft', None, ()),
    ('K1 con level 4.1 en vez de 5.1 (h264_metadata, sin recodificar)', '4.1', ('CI-6',)),
)
# Los vectores de K1 en x64: los del job lienzos4k del run 45914834733 (pregunta 8 del visto, como R1_X64).
K1_X64 = {'clip1': '15cef5020cd255490819a778927b3d675483894628582cea96c12928b2bbe5c4',
          'clip2': '876455cb6191d3b38f8c25e7c21aba302a70b96d3bcfe6e31a5e5714e0cfa1b9',
          'clip3': 'c3d6f35243ab754e24a74849348bc50cd260e009ef70ff0dedbc889a6b151fb8'}
# E6: la previsión en el runner x64 de 2 vCPU, de lo medido. Cada fase, la del job lienzos en x64 con R1 a 1080p
# (X64_1080P, de los runs de b8fe257 y adf36b6 del 26-11: un vector, 13,2 s; las sondas de comprobarlo, 1,5 s; montar
# un MP4, 15,8 s; y una evaluación con SSIM y PSNR, la que corrió sola, de 57 a 60,5 s), por su escala de 1080p a 4K
# (ESCALA_4K, a una cifra decimal), medida el 26-11 en el Mac con 2 CPU (docker --cpus 2), con este código y esta
# herramienta: un vector, 21,8 s frente a 5,4 (×4,07; otra vez, ×4,16); comprobarlo, ×3,92; montar, 37,8 s frente a
# 11,1 (×3,40); y una evaluación con SSIM y PSNR, 92,2 s frente a 46,7 (×1,98: la primera, que mide además las
# fuentes) y 85,1 frente a 45,2 (×1,88). A 20 Mbps fijos, lo que no va con los píxeles (CABAC, audio, arranques) no
# crece con el lienzo (E6). Cambiar el level es una copia (0,3 s en el Mac): COPIA_X64.
# Las escalas cambian con el montaje de las 2 CPU (medidas otra vez el 26 y el 27-11, con --cpus 2 y con 2 CPU
# visibles): montar, de ×2,7 a ×3,4 (hasta un 20 % por debajo de ESCALA_4K), y las sondas de comprobar, de ×3,9 a
# ×4,3 (hasta un 10 % por encima); el vector (×4,0 a ×4,2) y la evaluación (×1,8 a ×2,0), menos. Y la evaluación de
# 1080p que corrió sola ya tenía en caché los centroides de sus fuentes, que la primera de 4K mide (de 3,5 a 7 s en
# el Mac). El neto es pequeño y del lado seguro (de 500 a 525 s frente a los 524 de prevision()). El primer run de
# lienzos4k en x64 (45914834733, 27-11) midió 412,5 s: 122,0 + 56,7 + 36,2 + 197,6, con 103,3 y 94,2 s por
# evaluación; un 21 % por debajo, del lado seguro. Con un solo run no se recalibra: la previsión se queda.
X64_1080P = {'vector': 13.2, 'sondasVector': 1.5, 'montar': 15.8, 'evaluacion': 58.7}
ESCALA_4K = {'vector': 4.1, 'sondasVector': 3.9, 'montar': 3.4, 'evaluacion': 2.0}
COPIA_X64 = 1


def prevision():
    """Segundos previstos de cada fase en el runner x64 (E6), para compararlos con lo medido."""
    x, k = X64_1080P, ESCALA_4K
    vector, evaluacion = x['vector'] * k['vector'], x['evaluacion'] * k['evaluacion']
    sondas_vectores = 3 * x['sondasVector'] * k['sondasVector']
    return {'vectores': round(3 * vector), 'comprobarVectores': round(vector + sondas_vectores),
            'montar': round(x['montar'] * k['montar']) + COPIA_X64,
            'criterio': round(len(DEFECTOS) * evaluacion), 'porEvaluacion': round(evaluacion)}


def level_idc(level):
    """«4.1» → 41: el level_idc de la SPS, el que mide ffprobe."""
    return round(float(level) * 10)


def cambiar_level(origen, destino, level):
    """origen con otro level en la SPS (h264_metadata, con el level_idc entero: sus constantes no tienen «X.0» y lee
    «5.0» como 5), sin recodificar: los mismos fotogramas y el mismo audio."""
    e2.ffmpeg('-i', origen, '-map', '0', '-c', 'copy', '-bsf:v', f'h264_metadata=level={level_idc(level)}',
              '-map_metadata', '-1', '-fflags', '+bitexact', destino)


def correr(bloque, carpeta):
    if bloque not in BLOQUES:
        raise ValueError(f'bloque desconocido: {bloque}')
    os.makedirs(carpeta, exist_ok=True)
    tiempos, t = {}, time.monotonic()
    manifiesto = vectores.generar(CASO, carpeta)
    fuentes = [os.path.join(carpeta, vectores.CARPETA, c['fichero']) for c in manifiesto['clips']]
    tiempos['vectores'], t = e2.segundos(t), time.monotonic()
    lienzo = {'fallos': {c['nombre']: e2.comprobar_vector(r, c, CASO) for r, c in zip(fuentes, manifiesto['clips'])},
              'deterministas': e2.otra_vez(CASO, manifiesto, carpeta)}
    k1 = e2.en_x64(manifiesto, K1_X64, 'lienzos4k')
    tiempos['comprobarVectores'], t = e2.segundos(t), time.monotonic()
    referencia, hechos = os.path.join(carpeta, 'k1-ref.mp4'), []
    e2.montar(fuentes, referencia, h264=H264_4K)
    for n, (nombre, level, esperado) in enumerate(DEFECTOS):
        ruta = referencia if level is None else os.path.join(carpeta, f'k1-{n}.mp4')
        if level is not None:
            cambiar_level(referencia, ruta, level)
        hechos.append((nombre, ruta, esperado))
    tiempos['montar'], t = e2.segundos(t), time.monotonic()
    resultados = [{'nombre': nombre, 'caso': CASO,
                   **e2.probar(CASO, ruta, fuentes, esperado, carpeta, manifiesto['lienzo'])}
                  for nombre, ruta, esperado in hechos]
    tiempos['criterio'] = e2.segundos(t)
    calidad = e2.finita(resultados[0]['datos'].get('calidad'))  # DEFECTOS[0]: K1-ref
    # (#59) Cada defecto es el que dice su nombre: su level medido es el que se le puso.
    levels = {nombre: {'pedido': level_idc(level), 'medido': r['datos'].get('level')}
              for (nombre, level, _), r in zip(DEFECTOS, resultados) if level is not None}
    bien = (not any(lienzo['fallos'].values()) and lienzo['deterministas'] and k1['iguales'] is not False
            and all(r['bien'] for r in resultados) and calidad
            and all(x['medido'] == x['pedido'] for x in levels.values()))
    informe = {'bloque': bloque, 'ffmpeg': manifiesto['ffmpeg'], 'maquina': platform.machine(),
               'nucleos': os.cpu_count(), 'lienzo': manifiesto['lienzo'], 'vectores': manifiesto['clips'],
               'vectoresLienzo': lienzo, 'k1X64': k1, 'tiempos': tiempos, 'prevision': prevision(), 'bien': bien,
               'casos': resultados, 'calidadFinita': calidad, 'levelDefectos': levels}
    with open(os.path.join(carpeta, INFORME), 'w', encoding='utf-8') as fichero:
        json.dump(criterio.json_limpio(informe), fichero, ensure_ascii=False, indent=1, allow_nan=False)
    return informe


def resumen(informe):
    ref = informe['casos'][0]  # DEFECTOS[0]: K1-ref
    calidad = ref['datos'].get('calidad') or {}
    casa = 'todo casa' if informe['bien'] else 'ALGO NO CASA'
    lineas = [f'### Autoprueba de E2, bloque «{informe["bloque"]}»: {casa}',
              '', f'- {informe["ffmpeg"]}; {informe["maquina"]} con {informe["nucleos"]} núcleos',
              f'- Tiempos en s: {informe["tiempos"]}; previstos en el runner x64 (E6): {informe["prevision"]}',
              f'- Lienzo: {informe["lienzo"]}',
              '- Vectores: ' + '; '.join(f'{c["nombre"]} {c["bytes"]} B sha256 {c["sha256"][:16]}… ({c["ms"]} ms)'
                                         for c in informe['vectores']),
              f'- Vectores como su lienzo: {informe["vectoresLienzo"]["fallos"]}; deterministas (el clip 1 otra vez, '
              f'el mismo sha256): {informe["vectoresLienzo"]["deterministas"]}',
              e2.linea_x64('Vectores de K1 con los sha256 del primer run de lienzos4k', informe['k1X64']),
              '- Level de cada defecto (pedido → medido; tienen que casar): ' + '; '.join(
                  f'{nombre}: {x["pedido"]} → {x["medido"]}{"" if x["medido"] == x["pedido"] else " **NO**"}'
                  for nombre, x in informe.get('levelDefectos', {}).items()), '',
              '| Caso | Defecto | Tienen que fallar | Fallan | Casa | s | Level | bpp | SSIM All | PSNR medio |',
              '|---|---|---|---|---|---|---|---|---|---|']
    for r in informe['casos']:
        d, c = r['datos'], r['datos'].get('calidad') or {}
        lineas.append(f'| {r["caso"]} | {r["nombre"]} | {", ".join(r["esperado"]) or "ninguna (PASA)"} | '
                      f'{", ".join(r["fallan"]) or "ninguna (PASA)"} | {"sí" if r["bien"] else "**NO**"} | '
                      f'{r["ms"] / 1000:.1f} | {d.get("level")} | {(d.get("bitrateSalida") or {}).get("bpp")} | '
                      f'{(c.get("ssim") or {}).get("All")} | {(c.get("psnr") or {}).get("media")} |')
    lineas += ['', f'- Frontera de K1-ref (dato sin puerta; no cambia el veredicto): {ref["datos"].get("frontera")}',
               f'- SSIM y PSNR de K1-ref (dato con asterisco): SSIM All {(calidad.get("ssim") or {}).get("All")} y '
               f'PSNR medio {(calidad.get("psnr") or {}).get("media")}, '
               f'{"medidos y finitos" if informe["calidadFinita"] else "**NO** medidos y finitos"}']
    return '\n'.join(lineas) + '\n'


def main(argv):
    if len(argv) != 3 or argv[1] not in BLOQUES:
        print(f'uso: python3 -I -B autoprueba_4k.py <bloque: {", ".join(BLOQUES)}> <carpeta de trabajo>',
              file=sys.stderr)
        return 2
    informe = correr(argv[1], argv[2])
    print(resumen(informe))
    return 0 if informe['bien'] else 1


if __name__ == '__main__':
    sys.exit(main(sys.argv))
