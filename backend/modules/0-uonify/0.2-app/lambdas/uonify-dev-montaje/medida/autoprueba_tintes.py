"""Autoprueba de E2 (F2, I1b-2a «18 tintes y prueba previa»), en la herramienta de medida y sin red: los bloques
«tintes» y «conocidas», los dos pasos del job tintes de uonify-montaje-herramienta.yml (x64), con la misma carpeta.
Diseño F2-I1B-2-DISENO-20261127 con el visto de revision-videos (visto_diseno_i1b_2). No importa autoprueba.py; de
autoprueba_e2.py reutiliza H264, AAC, FIJO, COLOR, ffmpeg, comprobar_vector, otra_vez, unir y segundos. Lleva su
ORDEN (el de E2 más SEP-1), su probar() (los datos de SEP-1: separabilidad, holgura y lineaBaseAu8; la calidad, solo
en las referencias) y su montar() (solo el vídeo en V1 y la pista muda de FilmCraft, como R2c y A1). Los fotogramas
interiores de SEP-1, en la salida y en las fuentes, son los de separabilidad.rangos(): sin los dos de cada uno de los
17 cortes, con el 0 en el clip 1 y el último en el 18 (decision_pa_sep1_extremos_27_11 de revision-videos).
«tintes»:
1. La receta conocida (C4, por la matriz): rojo y azul puros (α 1) a 1080p por vectores.comando() con la receta
   «rgb» dan el (U, V) medio de BT.709 limitado en códigos enteros, (102, 240) y (240, 118), a ±0,3 (RECETA; BT.601
   daría (90, 240) y (240, 110), a 8 códigos o más).
2. Los 18 vectores de R2c, cada uno como su lienzo (level 4.0, 1.946 kb/s ±15 %, GOP [0, 48], 96 fotogramas, 2
   B-frames y AAC de 4,000000 s) y deterministas (el clip 1 otra vez, el mismo sha256).
3. El previo de las fuentes (vectores.previo, E14): ×2 y 0 congelados de CI-8 (n 0,001) en cada una.
4. R2c-ref, como saldría de FilmCraft: el vídeo de los 18 clips seguido (e2.H264: High 4.1, 20 Mbps, GOP 48 sin
   B-frames) y la pista muda de 72 s; evaluada como R2c y con calidad, PASA, con SEP-1 ≥ ×2, sinClip 0,
   malEtiquetados 0 y congelados [].
«conocidas» (sobre los vectores de «tintes»: antes, sus sha256 contra su manifiesto), fijadas antes de correr (E5):
5. Identidad: las 18 fuentes por concat -c copy (solo el vídeo), por el camino del criterio (criterio.medir_video):
   SEP-1, el de las fuentes a EXACTA (1e-6) o menos; Δ = (0, 0) exacto en cada clip, también en el 1 y el 18 (la
   referencia sale de los mismos fotogramas de cada fuente por su posición); malEtiquetados 0.
6. Los clips 9 y 10 cambiados de sitio (stream copy), solo SEP-1: el margen, el que se predice desde las fuentes, y
   margenCercano, el de las fuentes, a EXACTA o menos; malEtiquetados = 2 × 94 = 188.
7. Un corrimiento de ±3 de U y V hacia 128 en cada clip (lutyuv, x264 a 20 Mbps y la pista muda), el criterio
   entero: PASA, margen = el previsto ±0,05, Δ por clip = el corrimiento ±0,05 y sinClip 0.
8. Y de ±7: fallan exactamente {SEP-1}, margen = el previsto ±0,05 y sinClip 0 (su Δ va como dato).
En cada evaluación entera (R2c-ref, ±3 y ±7), la holgura a n 0,001 es la cuenta de congelados de CI-8. Deja lo que
tarda cada fase y su previsión en el runner x64 (E6: prevision()) en <carpeta>/autoprueba-<bloque>.json e imprime el
resumen en Markdown. Sale con 0 si todo casa, 1 si no y 2 si los argumentos no valen.
Uso (en la herramienta): python3 -I -B autoprueba_tintes.py tintes|conocidas <carpeta de trabajo>
"""
import json
import math
import os
import platform
import sys
import tempfile
import time

AQUI = os.path.dirname(os.path.abspath(__file__))
if AQUI not in sys.path:  # con -I, medida/ no está en sys.path
    sys.path.insert(0, AQUI)

import autoprueba_e2 as e2  # noqa: E402
import casos  # noqa: E402
import criterio  # noqa: E402
import separabilidad  # noqa: E402
import sondas  # noqa: E402
import vectores  # noqa: E402

BLOQUES, CASO = ('tintes', 'conocidas'), 'R2c'
ORDEN = e2.ORDEN + ('SEP-1',)
DATOS = ('bitrateSalida', 'calidad', 'sinClip', 'ordenVideo', 'level', 'frontera', 'separabilidad', 'holgura',
         'lineaBaseAu8')
MUDA = 'anullsrc=r=48000:cl=stereo'  # la pista muda que FilmCraft exporta sin audio colocado (A1)
# Lo fijado antes de correr (E5). La receta: (nombre, tinte a α 1, códigos de BT.709 limitado, los de BT.601).
RECETA = (('rojo', '0xFF0000@1', (102, 240), (90, 240)), ('azul', '0x0000FF@1', (240, 118), (240, 110)))
TOLERANCIA_RECETA, EXACTA, TOLERANCIA_CORRIMIENTO = 0.3, 1e-6, 0.05
CAMBIO, MAL_CAMBIO = (8, 9), 2 * 94  # los clips 9 y 10 (desde 0), y sus fotogramas interiores
# (paso hacia 128 en U y V, puertas que tienen que fallar, si el Δ de cada clip tiene que ser el corrimiento ±0,05)
CORRIMIENTOS = ((3, (), True), (7, ('SEP-1',), False))
# E6: la previsión en el runner x64 de 2 vCPU, de lo medido (no de los 0,05 s por fotograma): de Mac a x64, ×1,26
# (MAC_A_X64, 58,7 / 46,7: la evaluación de 1080p, autoprueba_4k.X64_1080P frente al Mac), y un vector de 4 s a 1080p
# con la receta RGB, 7,7 s en x64 (VECTOR_X64), los dos del diseño. Lo del Mac (MAC), medido con este código en la
# herramienta de arm64 con docker --cpus 2 el 27-11 (los dos bloques, todo casa): la receta, 2,3 s; las sondas de
# comprobar un vector, 0,45; el previo de una fuente (estadísticas y holgura), 0,88; las estadísticas de una fuente,
# 0,24; una medida de SEP-1 por el camino del criterio (unir y medir), 4,4; montar R2c-ref o un corrimiento, 34,1; y
# evaluar R2c, 145,7 s con calidad y 117,0 sin ella. El diseño traía 137,0 y 33,4 (el criterio de 3efd9b7: sin la
# pasada de la holgura, unos 9 s). Montar con x264 puede escalar algo más que ×1,26 (×1,42 en X64_1080P): lo cubre el
# margen ×3 del plazo.
MAC_A_X64, VECTOR_X64 = 58.7 / 46.7, 7.7
MAC = {'montar': 34.1, 'evaluarCalidad': 145.7, 'receta': 2.3, 'sondasVector': 0.45, 'previoFuente': 0.88,
       'fuente': 0.24, 'medirSep': 4.4, 'evaluar': 117.0}


def prevision(bloque):
    """Segundos previstos de cada fase del bloque en el runner x64 (E6), para compararlos con lo medido."""
    x, n = {k: v * MAC_A_X64 for k, v in MAC.items()}, len(casos.CASOS[CASO]['vectores'])
    if bloque == 'tintes':
        return {'receta': round(x['receta']), 'vectores': round(n * VECTOR_X64),
                'comprobarVectores': round(n * x['sondasVector'] + VECTOR_X64), 'previo': round(n * x['previoFuente']),
                'montar': round(x['montar']), 'criterio': round(x['evaluarCalidad'])}
    return {'fuentes': round(n * x['fuente']), 'identidad': round(x['medirSep']), 'cambio': round(x['medirSep']),
            'corrimientos': round(len(CORRIMIENTOS) * (x['montar'] + x['evaluar']))}


def montar(fuentes, destino, filtros=None):
    """Como saldría de FilmCraft con R2c (solo el vídeo en V1): el vídeo de las fuentes seguido, con un filtro por clip
    si se pide, en e2.H264, y la pista muda (MUDA) de la duración del caso en e2.AAC."""
    n = len(fuentes)
    grafo = (''.join(f'[{i}:v]{f}[v{i}];' for i, f in enumerate(filtros or ()))
             + ''.join(f'[v{i}]' if filtros else f'[{i}:v]' for i in range(n)) + f'concat=n={n}:v=1:a=0,{e2.COLOR}[v]')
    e2.ffmpeg(*[x for f in fuentes for x in ('-i', f)], '-f', 'lavfi', '-t', str(casos.CASOS[CASO]['segundos']),
              '-i', MUDA, '-filter_complex', grafo, '-map', '[v]', '-map', f'{n}:a', *e2.H264, *e2.AAC, *e2.FIJO,
              destino)


def probar(ruta, fuentes, esperado, trabajo, entrada=None, calidad=False):
    """El veredicto de R2c frente a lo esperado (las puertas que fallan, ni una más ni una menos), sus datos (DATOS, los
    que da el criterio, tal cual) y la holgura frente a CI-8 (holgura a n 0,001 = sus congelados)."""
    inicio = time.monotonic()
    resultado = criterio.evaluar(CASO, ruta, fuentes, trabajo, entrada, calidad=calidad)
    fallan, d = sorted(resultado['fallan'], key=ORDEN.index), resultado['datos']
    ci = {x['id']: x for x in resultado['ci']}
    congelados = (ci.get('CI-8', {}).get('medido') or {}).get('congelados')
    return {'fallan': fallan, 'esperado': sorted(esperado, key=ORDEN.index), 'veredicto': resultado['veredicto'],
            'bien': set(fallan) == set(esperado), 'ms': round((time.monotonic() - inicio) * 1000),
            'datos': {k: d[k] for k in DATOS if k in d}, 'medido': {k: ci[k]['medido'] for k in ('SEP-1',) if k in ci},
            'congelados': congelados, 'holguraCasa': congelados is not None
            and (d.get('holgura') or {}).get('0.001') == len(congelados)}


def receta(carpeta):
    """La respuesta conocida de la receta (RECETA): el (U, V) medio de cada color puro por vectores.comando()."""
    salida = {}
    for nombre, tinte, enteros, bt601 in RECETA:
        clip = {'nombre': nombre, 'segundos': 1, 'tinte': tinte, 'hz': 220, 'dbfs': -18.0, 'receta': 'rgb'}
        ruta = os.path.join(carpeta, f'receta-{nombre}.mp4')
        e2.subprocess.run(vectores.comando(clip, 0, 1920, 1080, 24, 1, ruta), check=True)
        cuadros = sondas.estadisticas(ruta, carpeta, f'receta-{nombre}') or []
        medido = separabilidad.centroide([(c['UAVG'], c['VAVG']) for c in cuadros]) if cuadros else None
        error = None if medido is None else max(abs(a - b) for a, b in zip(medido, enteros))
        salida[nombre] = {'medido': medido and [round(x, 3) for x in medido], 'esperado': enteros, 'bt601': bt601,
                          'error': error and round(error, 3), 'aBt601': medido and round(math.dist(medido, bt601), 2),
                          'bien': error is not None and error <= TOLERANCIA_RECETA}
    return salida


def tintes(carpeta, tiempos):
    """El bloque «tintes» (docstring del módulo, 1 a 4). Devuelve el informe sin la cabecera."""
    t = time.monotonic()
    conocida = receta(carpeta)
    tiempos['receta'], t = e2.segundos(t), time.monotonic()
    manifiesto = vectores.generar(CASO, carpeta)
    fuentes = [os.path.join(carpeta, vectores.CARPETA, c['fichero']) for c in manifiesto['clips']]
    tiempos['vectores'], t = e2.segundos(t), time.monotonic()
    lienzo = {'fallos': {c['nombre']: e2.comprobar_vector(r, c, CASO) for r, c in zip(fuentes, manifiesto['clips'])},
              'deterministas': e2.otra_vez(CASO, manifiesto, carpeta)}
    tiempos['comprobarVectores'], t = e2.segundos(t), time.monotonic()
    fuente = vectores.previo(CASO, manifiesto, carpeta)
    tiempos['previo'], t = e2.segundos(t), time.monotonic()
    ruta = os.path.join(carpeta, 'r2c-ref.mp4')
    montar(fuentes, ruta)
    tiempos['montar'], t = e2.segundos(t), time.monotonic()
    ref = probar(ruta, fuentes, (), carpeta, manifiesto['lienzo'], calidad=True)
    tiempos['criterio'] = e2.segundos(t)
    s = ref['datos'].get('separabilidad') or {}
    ref['casa'] = (ref['bien'] and ref['holguraCasa'] and ref['congelados'] == [] and ref['datos'].get('sinClip') == 0
                   and s.get('malEtiquetados') == 0 and isinstance(s.get('margen'), float) and s['margen'] >= 2)
    bien = (all(x['bien'] for x in conocida.values()) and not any(lienzo['fallos'].values()) and lienzo['deterministas']
            and not vectores.parar(CASO, fuente) and ref['casa'])
    return {'lienzo': manifiesto['lienzo'], 'vectores': manifiesto['clips'], 'receta': conocida,
            'vectoresLienzo': lienzo, 'previo': fuente, 'referencia': ref, 'bien': bien}


def vectores_de_tintes(carpeta):
    """El manifiesto de «tintes» y las rutas de sus vectores, con sus bytes y su sha256 comprobados (o el fallo)."""
    try:
        with open(os.path.join(carpeta, vectores.CARPETA, vectores.MANIFIESTO), encoding='utf-8') as fichero:
            manifiesto = json.load(fichero)
        fuentes = [os.path.join(carpeta, vectores.CARPETA, c['fichero']) for c in manifiesto['clips']]
        malos = [c['nombre'] for r, c in zip(fuentes, manifiesto['clips'])
                 if not os.path.isfile(r) or vectores.resumen(r) != (c['bytes'], c['sha256'])]
    except (OSError, ValueError, KeyError, TypeError) as error:  # «tintes» no llegó a dejarlos
        return {}, [], [f'sin el manifiesto de los vectores de «tintes»: {type(error).__name__}']
    if manifiesto.get('caso') != CASO or len(fuentes) != len(casos.CASOS[CASO]['vectores']):
        malos.append(f'el manifiesto no es el de {CASO}')
    return manifiesto, fuentes, malos


def medir_fuentes(fuentes, carpeta):
    """Los [(U, V)] de cada fuente (sondas.estadisticas, una vez), con los que se llenan también las cachés del criterio
    por fichero (CENTROIDES y PUNTOS: lo mismo que mediría criterio.medir_video con esos cuadros). Sus interiores, la
    referencia del Δ, dependen de su posición (decision_pa_sep1_extremos_27_11): los saca medir_video cada vez."""
    por_fuente = []
    for n, ruta in enumerate(fuentes):
        cuadros = sondas.estadisticas(ruta, carpeta, f'fuente{n}') or []
        puntos, clave = [(c['UAVG'], c['VAVG']) for c in cuadros], (ruta, os.path.getsize(ruta))
        if cuadros:
            criterio.CENTROIDES[clave], criterio.PUNTOS[clave] = criterio.centroide(cuadros), list(puntos)
        por_fuente.append(puntos)
    return por_fuente


def medir_sep(ruta, fuentes, carpeta):
    """SEP-1 de ruta por el camino del criterio (criterio.medir_video como R2c, en una carpeta suya), sin redondear."""
    with tempfile.TemporaryDirectory(dir=carpeta) as trabajo:
        video = criterio.medir_video(casos.esperado(CASO), ruta, fuentes, trabajo, sondas)
    return video.get('separabilidad') or {'error': video.get('error') or 'sin medir'}


def cerca(a, b, tolerancia):
    return isinstance(a, float) and isinstance(b, float) and abs(a - b) <= tolerancia


def conocidas(carpeta, tiempos):
    """El bloque «conocidas» (docstring del módulo, 5 a 8). Devuelve el informe sin la cabecera."""
    t = time.monotonic()
    manifiesto, fuentes, malos = vectores_de_tintes(carpeta)
    if malos:
        return {'vectoresMalos': malos, 'bien': False}
    por_fuente = medir_fuentes(fuentes, carpeta)
    fuente = separabilidad.fuente(por_fuente)
    if 'error' in fuente:
        return {'vectoresMalos': [f'las fuentes no se pueden medir: {fuente["error"]}'], 'bien': False}
    colocaciones = [(x['inicio'], x['fotogramas']) for x in casos.clips(CASO)]
    tiempos['fuentes'], t = e2.segundos(t), time.monotonic()
    ruta = os.path.join(carpeta, 'identidad.mp4')
    e2.unir(fuentes, ruta)
    medido = medir_sep(ruta, fuentes, carpeta)
    por_clip = medido.get('porClip') or []
    identidad = {'medido': separabilidad.redondo(medido, 6), 'esperado': separabilidad.redondo(fuente.get('margen'), 6),
                 'bien': cerca(medido.get('margen'), fuente.get('margen'), EXACTA) and medido.get('malEtiquetados') == 0
                 and len(por_clip) == len(fuentes) and all(x['delta'] == [0.0, 0.0] for x in por_clip)}
    tiempos['identidad'], t = e2.segundos(t), time.monotonic()
    orden = [*range(CAMBIO[0]), CAMBIO[1], CAMBIO[0], *range(CAMBIO[1] + 1, len(fuentes))]
    ruta = os.path.join(carpeta, 'cambio.mp4')
    e2.unir([fuentes[i] for i in orden], ruta)
    medido = medir_sep(ruta, fuentes, carpeta)
    previsto = separabilidad.salida([p for i in orden for p in por_fuente[i]], fuente.get('centroides') or [],
                                    colocaciones).get('margen')
    cambio = {'medido': separabilidad.redondo(medido, 6), 'previsto': separabilidad.redondo(previsto, 6),
              'margenCercanoFuente': separabilidad.redondo(fuente.get('margenCercano'), 6),
              'bien': cerca(medido.get('margen'), previsto, EXACTA)
              and cerca(medido.get('margenCercano'), fuente.get('margenCercano'), EXACTA)
              and medido.get('malEtiquetados') == MAL_CAMBIO}
    tiempos['cambio'], t = e2.segundos(t), time.monotonic()
    corridos = [corrimiento(paso, esperado, delta, fuentes, por_fuente, fuente, colocaciones, manifiesto['lienzo'],
                            carpeta) for paso, esperado, delta in CORRIMIENTOS]
    tiempos['corrimientos'] = e2.segundos(t)
    return {'lienzo': manifiesto['lienzo'], 'fuente': separabilidad.redondo(
        {k: v for k, v in fuente.items() if k not in ('centroides', 'interiores')}, 6), 'identidad': identidad,
            'cambio': cambio, 'corrimientos': corridos,
            'bien': identidad['bien'] and cambio['bien'] and all(x['casa'] for x in corridos)}


def corrimiento(paso, esperado, delta, fuentes, por_fuente, fuente, colocaciones, lienzo, carpeta):
    """El corrimiento de paso en U y V hacia 128 en cada clip (lutyuv), con el criterio entero y su previsión; con
    delta, el Δ de cada clip tiene que ser el corrimiento (si no, es un dato)."""
    signos = [tuple(-paso if x > 128 else paso for x in c) for c in fuente['centroides']]
    ruta = os.path.join(carpeta, f'corrido{paso}.mp4')
    montar(fuentes, ruta, [f"lutyuv=u='val{du:+d}':v='val{dv:+d}'" for du, dv in signos])
    previsto = separabilidad.salida([(u + du, v + dv) for p, (du, dv) in zip(por_fuente, signos) for u, v in p],
                                    fuente['centroides'], colocaciones)['margen']
    r = probar(ruta, fuentes, esperado, carpeta, lienzo)
    os.remove(ruta)  # solo hace falta su medida
    s = r['datos'].get('separabilidad') or {}
    deltas = [x.get('delta') for x in s.get('porClip') or []]
    desvio = max((abs(d[i] - g[i]) for d, g in zip(deltas, signos) if d for i in (0, 1)), default=None)
    casa = (r['bien'] and r['holguraCasa'] and r['datos'].get('sinClip') == 0
            and cerca(s.get('margen'), previsto, TOLERANCIA_CORRIMIENTO) and (not delta or (
                len(deltas) == len(signos) and None not in deltas and desvio is not None
                and desvio <= TOLERANCIA_CORRIMIENTO)))
    return {'paso': paso, **r, 'previsto': round(previsto, 4), 'signos': signos,
            'desvioDelta': None if desvio is None else round(desvio, 4), 'casa': casa}


def correr(bloque, carpeta):
    if bloque not in BLOQUES:
        raise ValueError(f'bloque desconocido: {bloque}')
    os.makedirs(carpeta, exist_ok=True)
    tiempos = {}
    hecho = (tintes if bloque == 'tintes' else conocidas)(carpeta, tiempos)
    informe = {'bloque': bloque, 'ffmpeg': sondas.version(), 'maquina': platform.machine(), 'nucleos': os.cpu_count(),
               'tiempos': tiempos, 'prevision': prevision(bloque), **hecho}
    with open(os.path.join(carpeta, f'autoprueba-{bloque}.json'), 'w', encoding='utf-8') as fichero:
        json.dump(criterio.json_limpio(informe), fichero, ensure_ascii=False, indent=1, allow_nan=False)
    return informe


def si(valor):
    return 'sí' if valor else '**NO**'


def resumen(informe):
    casa = 'todo casa' if informe['bien'] else 'ALGO NO CASA'
    lineas = [f'### Autoprueba de E2, bloque «{informe["bloque"]}» (R2c): {casa}',
              '', f'- {informe["ffmpeg"]}; {informe["maquina"]} con {informe["nucleos"]} núcleos',
              f'- Tiempos en s: {informe["tiempos"]}; previstos en el runner x64 (E6): {informe["prevision"]}']
    if informe.get('vectoresMalos'):
        lineas.append(f'- Lo de «tintes» no vale: {informe["vectoresMalos"]}')
        return '\n'.join(lineas) + '\n'
    if informe['bloque'] == 'tintes':
        ref, lienzo = informe['referencia'], informe['vectoresLienzo']
        lineas += [f'- Receta conocida (α 1, BT.709 en códigos enteros ±{TOLERANCIA_RECETA}): ' + '; '.join(
                       f'{k} {x["medido"]} frente a {x["esperado"]} (error {x["error"]}; a {x["aBt601"]} de BT.601): '
                       f'{si(x["bien"])}' for k, x in informe['receta'].items()),
                   f'- Vectores: {len(informe["vectores"])}, como su lienzo: {si(not any(lienzo["fallos"].values()))} '
                   f'({lienzo["fallos"]}); deterministas: {si(lienzo["deterministas"])}',
                   f'- Previo de las fuentes (E14): {informe["previo"]}; para antes de las credenciales: '
                   f'{vectores.parar(CASO, informe["previo"])}',
                   f'- R2c-ref (con calidad): fallan {", ".join(ref["fallan"]) or "ninguna (PASA)"}; congelados '
                   f'{ref["congelados"]}; sinClip {ref["datos"].get("sinClip")}; holgura {si(ref["holguraCasa"])}; '
                   f'casa: {si(ref["casa"])}',
                   '- ' + separabilidad.texto(ref['datos'], informe['previo']),
                   f'- Calidad de R2c-ref (dato con asterisco): {ref["datos"].get("calidad")}']
        return '\n'.join(lineas) + '\n'
    identidad, cambio = informe['identidad'], informe['cambio']
    lineas += [f'- Fuentes: margen ×{informe["fuente"].get("margen")}, margenCercano '
               f'×{informe["fuente"].get("margenCercano")}',
               f'- Identidad (concat -c copy): margen ×{identidad["medido"].get("margen")} frente a ×'
               f'{identidad["esperado"]}, malEtiquetados {identidad["medido"].get("malEtiquetados")}, Δ exacto: '
               f'{si(identidad["bien"])}',
               f'- Clips 9 y 10 cambiados: margen ×{cambio["medido"].get("margen")} frente al previsto '
               f'×{cambio["previsto"]}, margenCercano ×{cambio["medido"].get("margenCercano")}, malEtiquetados '
               f'{cambio["medido"].get("malEtiquetados")}: {si(cambio["bien"])}', '',
               '| Corrimiento | Tienen que fallar | Fallan | Margen | Previsto | Δ ±máx | sinClip | Holgura | Casa |',
               '|---|---|---|---|---|---|---|---|---|']
    for c in informe['corrimientos']:
        s = c['datos'].get('separabilidad') or {}
        lineas.append(f'| ±{c["paso"]} | {", ".join(c["esperado"]) or "ninguna (PASA)"} | '
                      f'{", ".join(c["fallan"]) or "ninguna (PASA)"} | {s.get("margen")} | {c["previsto"]} | '
                      f'{c["desvioDelta"]} | {c["datos"].get("sinClip")} | {si(c["holguraCasa"])} | {si(c["casa"])} |')
    return '\n'.join(lineas) + '\n'


def main(argv):
    if len(argv) != 3 or argv[1] not in BLOQUES:
        print(f'uso: python3 -I -B autoprueba_tintes.py <bloque: {", ".join(BLOQUES)}> <carpeta de trabajo>',
              file=sys.stderr)
        return 2
    informe = correr(argv[1], argv[2])
    print(resumen(informe))
    return 0 if informe['bien'] else 1


if __name__ == '__main__':
    sys.exit(main(sys.argv))
