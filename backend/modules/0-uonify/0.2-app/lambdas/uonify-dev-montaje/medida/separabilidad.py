"""SEP-1 (F2, I1b-2a): la separabilidad de los 18 tintes tras FilmCraft (C2), con el visto de revision-videos al
diseño de I1b-2 (F2-e2-i1b-revision-videos.json, visto_diseno_i1b_2: pregunta 4, la lectura (b) y el nombre SEP-1,
que no aparece en ningún otro caso, ni como NO_APLICA). Su prerregistro, en casos.SEPARABILIDAD (R2c). Solo
biblioteca estándar y sondas; lo usan criterio.py y vectores.py en la herramienta de medida y veredicto.py (texto)
en el runner.
- Lo que mide: el (UAVG, VAVG) de cada fotograma sobre la muestra de etiquetar() (sondas.estadisticas, MUESTRA).
  Los centroides de las fuentes (todos sus fotogramas) dan el radio de etiquetar(), r = dMinFuentes/2 (radio()).
  Cada fotograma de la salida va, por su posición y sin etiquetar(), al clip que el catálogo coloca en su sitio
  (casos.clips), y se miden todos menos los dos de cada corte (el último de un clip y el primero del siguiente):
  son los fotogramas interiores, y rangos() es la única regla de la guarda. Desde la decisión de revision-videos
  decision_pa_sep1_extremos_27_11 (C-A1 a C-A5), la GUARDA de 1 va solo en los cortes, porque cubre la ambigüedad
  real de ±1 en su frontera; el fotograma 0 es del clip 1, y el último de la salida, del último clip, también si es
  el de más que admite CI-4 (su ±1 es del recuento y no exime de la medida a ningún fotograma que exista). peor, la
  mayor distancia de un fotograma interior al centroide de la fuente de su clip, y margen = r/peor (salida()). PASA
  si peor ≤ r/2 (UMBRAL ×2), sin redondear; FALLA si no, o si no se puede medir (la salida sin los fotogramas del
  catálogo ±1, una fuente que falta o un clip sin fotogramas interiores), con su motivo (juzgar()).
- Los datos, sin puerta: la lectura (a), dMinSalida con los centroides de la salida, y su margen (margenSalida);
  margenCercano (frente al centroide más cercano: ve un colapso de color, no un cambio de sitio); malEtiquetados (los
  fotogramas interiores que etiquetar() da a OTRO clip; los que no da a ninguno van en sinClip); porClip (n, el Δ
  firmado salida − fuente sobre los mismos fotogramas interiores y el máximo); peorCortes y margenCortes (los
  fotogramas de cada corte frente a su clip por el catálogo); y la holgura de CI-8, los congelados a 6 n
  (N_HOLGURA) en una sola pasada de ffmpeg (holgura(); sondas.py y su FREEZEDETECT no cambian).
- fuente(): lo mismo sobre las fuentes (sus fotogramas interiores frente a su centroide), para el previo de
  vectores.py (E14) y las respuestas conocidas de la autoprueba (autoprueba_tintes.py), con la misma regla (C-A3):
  rangos() sobre su concatenación virtual, en el orden del catálogo (rangos_fuentes()): la primera sin su último
  fotograma, las de en medio sin el primero ni el último y la última sin el primero. De esos mismos fotogramas sale
  la referencia del Δ de porClip (centroides_interiores()), que depende de la POSICIÓN de cada fuente en el
  catálogo y no solo de su fichero (por eso criterio.py guarda por fichero sus puntos, no sus interiores).
- linea_base_au8(): la línea base de AU-8 (casos.LINEA_BASE_AU8) en los casos cuyo prerregistro la lleva (B1 y R2,
  I1b-2b); {} en los demás.
- texto() y texto_au8(): las líneas del resumen (veredicto.lineas).
"""
import contextlib
import math
import os
import sys

AQUI = os.path.dirname(os.path.abspath(__file__))
if AQUI not in sys.path:  # con -I, medida/ no está en sys.path
    sys.path.insert(0, AQUI)

import casos  # noqa: E402
import sondas  # noqa: E402

NOMBRES = {'SEP-1': 'Separabilidad de los 18 tintes tras FilmCraft (margen ×2)'}
UMBRAL, GUARDA = 2.0, 1  # GUARDA: un fotograma a cada lado de cada corte, y solo en los cortes (rangos())
N_HOLGURA = (0.001, 0.0011, 0.0012, 0.0013, 0.0015, 0.002)
CIFRAS = 4  # los datos (el recibo, el resumen y el manifiesto) van a 4 decimales; la puerta, sin redondear


def centroide(puntos):
    """El (U, V) medio de [(U, V)] (como criterio.centroide: los mismos números en el mismo orden)."""
    return (sum(u for u, _ in puntos) / len(puntos), sum(v for _, v in puntos) / len(puntos))


def radio(centroides):
    """(r, par): la mitad de la menor distancia entre centroides (el radio de etiquetar()) y sus clips (1, 2…)."""
    d, i, j = min((math.dist(a, b), i, j) for i, a in enumerate(centroides) for j, b in enumerate(centroides) if i < j)
    return d / 2, [i + 1, j + 1]


def rangos(colocaciones, total, guarda=GUARDA):
    """LA regla de la guarda de SEP-1 (decision_pa_sep1_extremos_27_11 de revision-videos, C-A1 a C-A3), la de
    salida(), la de fuente() y la de la referencia del Δ: los fotogramas que se miden de cada clip de colocaciones
    ([(inicio, fotogramas)] del catálogo, en orden) en una salida de total fotogramas medidos. Cada clip mide
    [inicio, inicio + fotogramas) sin guarda fotogramas en cada lado que es un corte con su vecino (inicio +
    fotogramas = inicio del siguiente): la guarda cubre la ambigüedad real de ±1 en la frontera de un corte. El
    primero empieza en su inicio (el fotograma 0 es del clip 1) y el último llega a total: todo fotograma que
    existe, también el de más que admite CI-4, cuyo ±1 es del recuento. Todo, recortado a total. En R2c: [0, 95) en
    el clip 1, [96(k−1)+1, 96k−1) en el k de 2 a 17 y [1633, total) en el 18."""
    salida = []
    for k, (inicio, n) in enumerate(colocaciones):
        corte_antes = k > 0 and colocaciones[k - 1][0] + colocaciones[k - 1][1] == inicio
        corte_despues = k + 1 < len(colocaciones) and inicio + n == colocaciones[k + 1][0]
        fin = total if k + 1 == len(colocaciones) else inicio + n - guarda * corte_despues
        salida.append(range(inicio + guarda * corte_antes, min(fin, total)))
    return salida


def rangos_fuentes(longitudes, guarda=GUARDA):
    """Los índices (desde 0) de los fotogramas interiores de cada fuente (longitudes: los fotogramas de cada una, en
    el orden del catálogo): rangos() sobre su concatenación virtual (C-A3). Dependen de su posición: la primera, sin
    su último fotograma; las de en medio, sin el primero ni el último; y la última, sin el primero."""
    colocaciones, inicio = [], 0
    for n in longitudes:
        colocaciones.append((inicio, n))
        inicio += n
    return [range(r.start - a, r.stop - a) for (a, _), r in zip(colocaciones, rangos(colocaciones, inicio, guarda))]


def centroides_interiores(por_fuente, guarda=GUARDA):
    """La referencia del Δ de porClip: el centroide de los fotogramas interiores de cada fuente (por_fuente: sus
    [(U, V)], en el orden del catálogo), por su posición (rangos_fuentes()), o None en la que no tiene ninguno."""
    dentro = rangos_fuentes([len(p) for p in por_fuente], guarda)
    return [centroide([p[i] for i in x]) if x else None for p, x in zip(por_fuente, dentro)]


def fuente(por_fuente, guarda=GUARDA):
    """SEP-1 sobre las fuentes (por_fuente: los [(U, V)] de cada una, en el orden del catálogo): sus fotogramas
    interiores (rangos_fuentes(), la regla de la salida) frente a su centroide. {'centroides', 'interiores' (la
    referencia del Δ), 'radio', 'dMinFuentes', 'par', 'peor', 'peorEn', 'margen', 'margenCercano', 'cumple'}, sin
    redondear, o {'error', 'cumple': False}."""
    dentro = rangos_fuentes([len(p) for p in por_fuente], guarda)
    if len(por_fuente) < 2 or not all(dentro):
        return {'error': 'falta una fuente o una fuente se queda sin fotogramas interiores', 'cumple': False}
    centroides = [centroide(p) for p in por_fuente]
    r, par = radio(centroides)
    peor, en, cercano = 0.0, None, 0.0
    for k, (p, c, suyos) in enumerate(zip(por_fuente, centroides, dentro), 1):
        for i in suyos:
            d = math.dist(p[i], c)
            if d > peor:
                peor, en = d, {'clip': k, 'fotograma': i}
            cercano = max(cercano, min(math.dist(p[i], x) for x in centroides))
    return {'centroides': centroides, 'interiores': centroides_interiores(por_fuente, guarda),
            'radio': r, 'dMinFuentes': 2 * r, 'par': par, 'peor': peor, 'peorEn': en,
            'margen': r / peor if peor else math.inf, 'margenCercano': r / cercano if cercano else math.inf,
            'cumple': peor <= r / UMBRAL}


def _lectura_a(puntos, medidos):
    """La lectura (a), un dato: (dMinSalida, su par, su margen) con los centroides de la salida por posición (sobre
    los fotogramas interiores de rangos())."""
    propios = [centroide([puntos[i] for i in dentro]) for dentro in medidos]
    r, par = radio(propios)
    peor = max(math.dist(puntos[i], c) for dentro, c in zip(medidos, propios) for i in dentro)
    return 2 * r, par, r / peor if peor else math.inf


def _cortes(puntos, centroides, colocaciones):
    """[peor] de cada corte del catálogo: sus dos fotogramas, cada uno frente a la fuente de su clip."""
    salida = []
    for k, ((a, n), (b, _)) in enumerate(zip(colocaciones, colocaciones[1:])):
        if a + n == b and b < len(puntos):
            salida.append(max(math.dist(puntos[b - 1], centroides[k]), math.dist(puntos[b], centroides[k + 1])))
    return salida


def salida(puntos, centroides, colocaciones, etiquetas=None, interiores=None, guarda=GUARDA):
    """SEP-1 por posición (lectura (b)) sobre los [(U, V)] de la salida, en orden de presentación: el clip k
    (colocaciones: [(inicio, fotogramas)] del catálogo, en orden) toma sus fotogramas interiores (rangos(): sin los
    dos de cada corte, con el 0 en el clip 1 y hasta el último medido en el último), frente al centroide de SU fuente
    (centroides: los de todos sus fotogramas). etiquetas (las de etiquetar(), o None) da malEtiquetados; interiores
    (la referencia de cada fuente, centroides_interiores(), o None), el Δ de porClip. Sin redondear; {'error',
    'cumple': False} si no se puede medir."""
    esperados = max(a + n for a, n in colocaciones)
    if abs(len(puntos) - esperados) > 1:
        return {'error': f'la salida tiene {len(puntos)} fotogramas y el catálogo {esperados} ±1 (CI-4)',
                'cumple': False}
    if len(centroides) != len(colocaciones) or None in centroides:
        return {'error': f'falta una fuente: {len(centroides)} de {len(colocaciones)}', 'cumple': False}
    medidos = rangos(colocaciones, len(puntos), guarda)
    vacio = next((k for k, dentro in enumerate(medidos, 1) if not dentro), None)
    if vacio:
        return {'error': f'el clip {vacio} se queda sin fotogramas interiores', 'cumple': False}
    r, par = radio(centroides)
    peor, en, cercano, mal, por_clip = 0.0, None, 0.0, 0, []
    for k, (dentro, c) in enumerate(zip(medidos, centroides)):
        suyo = 0.0
        for i in dentro:
            d = math.dist(puntos[i], c)
            suyo = max(suyo, d)
            if d > peor:
                peor, en = d, {'clip': k + 1, 'fotograma': i}
            cercano = max(cercano, min(math.dist(puntos[i], x) for x in centroides))
            mal += etiquetas is not None and etiquetas[i] is not None and etiquetas[i] != k
        media, ref = centroide([puntos[i] for i in dentro]), (interiores or [None] * len(medidos))[k]
        por_clip.append({'n': len(dentro), 'delta': None if ref is None else [media[0] - ref[0], media[1] - ref[1]],
                         'max': suyo})
    d_salida, par_salida, margen_salida = _lectura_a(puntos, medidos)
    cortes = _cortes(puntos, centroides, colocaciones)
    return {'radio': r, 'dMinFuentes': 2 * r, 'par': par, 'peor': peor, 'peorEn': en,
            'margen': r / peor if peor else math.inf, 'umbral': UMBRAL, 'guarda': guarda, 'n': len(puntos),
            'esperados': esperados, 'cumple': peor <= r / UMBRAL, 'dMinSalida': d_salida, 'parSalida': par_salida,
            'margenSalida': margen_salida, 'margenCercano': r / cercano if cercano else math.inf,
            'malEtiquetados': None if etiquetas is None else mal, 'porClip': por_clip,
            'peorCortes': max(cortes) if cortes else None,
            'margenCortes': (r / max(cortes) if max(cortes) else math.inf) if cortes else None}


def medir(e, cuadros, centroides, etiquetas, por_fuente=None):
    """{'separabilidad': salida()} con los cuadros de criterio.medir_video (los mismos de etiquetar()), solo en los
    casos de casos.SEPARABILIDAD; {} en los demás. por_fuente (los [(U, V)] de cada fuente, en el orden del catálogo,
    o None) da la referencia del Δ por la posición de cada una (centroides_interiores())."""
    if e['caso'] not in casos.SEPARABILIDAD:
        return {}
    colocaciones = [(x['inicio'], x['fotogramas']) for x in casos.clips(e['caso'])]
    referencia = None if not por_fuente or None in por_fuente else centroides_interiores(por_fuente)
    return {'separabilidad': salida([(c['UAVG'], c['VAVG']) for c in cuadros], centroides, colocaciones, etiquetas,
                                    referencia)}


def redondo(valor, cifras=CIFRAS):
    """valor con los float a cifras decimales y ±inf y nan como texto (el JSON queda estricto)."""
    if isinstance(valor, float):
        return round(valor, cifras) if math.isfinite(valor) else str(valor)
    if isinstance(valor, dict):
        return {k: redondo(v, cifras) for k, v in valor.items()}
    if isinstance(valor, (list, tuple)):
        return [redondo(v, cifras) for v in valor]
    return valor


def juzgar(e, m, pon):
    """SEP-1 con pon (el de criterio.juzgar), solo en los casos de casos.SEPARABILIDAD: en los demás no aparece."""
    if e['caso'] not in casos.SEPARABILIDAD:
        return
    video = m.get('video') or {}
    s = video.get('separabilidad') or {'error': video.get('error') or 'sin medir los fotogramas de la salida'}
    if 'error' in s:
        pon('SEP-1', False, None, f'no se puede medir: {s["error"]}')
        return
    pon('SEP-1', s['cumple'], redondo({k: s[k] for k in ('margen', 'peor', 'peorEn', 'radio')}))


def datos(e, m):
    """Los datos de SEP-1 (separabilidad, a 4 decimales, y holgura), solo en los casos de casos.SEPARABILIDAD."""
    if e['caso'] not in casos.SEPARABILIDAD:
        return {}
    s = (m.get('video') or {}).get('separabilidad')
    return {'separabilidad': redondo(s) if s else None, 'holgura': m.get('holgura')}


def leer_holgura(texto):
    """Los freeze_start de un fichero de metadata=mode=print (el de holgura())."""
    return texto.count('lavfi.freezedetect.freeze_start=')


def holgura(mp4, trabajo, s=sondas):
    """La holgura de CI-8 (un dato): los congelados de freezedetect d=0.08 a cada n de N_HOLGURA, en UNA pasada de
    ffmpeg (split; cada rama escribe sus freeze_start con metadata=mode=print). {'0.001': n, …} o None si no corre."""
    rutas = [os.path.join(trabajo, f'holgura{i}.txt') for i in range(len(N_HOLGURA))]
    for ruta in rutas:  # que no se lea lo de una pasada anterior
        with contextlib.suppress(FileNotFoundError):
            os.remove(ruta)
    grafo = [f'[0:v:0]split={len(N_HOLGURA)}' + ''.join(f'[h{i}]' for i in range(len(N_HOLGURA)))] + [
        f'[h{i}]freezedetect=n={n}:d=0.08,metadata=mode=print:key=lavfi.freezedetect.freeze_start:file={ruta}'
        + ('[o]' if i == 0 else ',nullsink') for i, (n, ruta) in enumerate(zip(N_HOLGURA, rutas))]
    codigo, _, _ = s.correr([*sondas.FFMPEG, '-v', 'error', '-i', mp4, '-filter_complex', ';'.join(grafo),
                             '-map', '[o]', '-f', 'null', '-'])
    if codigo or not all(os.path.exists(r) for r in rutas):
        return None
    salida = {}
    for n, ruta in zip(N_HOLGURA, rutas):
        with open(ruta, encoding='utf-8') as fichero:
            salida[str(n)] = leer_holgura(fichero.read())
    return salida


def linea_base_au8(e, resultados):
    """{'lineaBaseAu8': {'max', 'corte', 'canal', 'pegada', 'pasa'}} en los casos cuyo prerregistro la lleva
    (casos.SEPARABILIDAD[caso]['lineaBaseAu8']: B1 y R2, I1b-2b): el mayor salto relativo de AU-8 en sus cortes, con
    su corte (a|b) y su canal; pegada, de 1,40 a 1,5; pasa, 1,5 o menos con todos los cortes medidos. {} si no."""
    regla = (casos.SEPARABILIDAD.get(e['caso']) or {}).get('lineaBaseAu8')
    if not regla:
        return {}
    medido = next((x['medido'] for x in resultados if x['id'] == 'AU-8'), None) or []
    valores = [(r[c], k, c) for k, r in enumerate(medido) for c in 'LR' if isinstance(r.get(c), (int, float))]
    if not valores:
        return {'lineaBaseAu8': {'max': None, 'corte': None, 'canal': None, 'pegada': None, 'pasa': False}}
    maximo, k, canal = max(valores)
    a, b = e['cortes'][k]
    return {'lineaBaseAu8': {'max': maximo, 'corte': f'{a}|{b}', 'canal': canal,
                             'pegada': regla['pegada'] <= maximo <= regla['tope'],
                             'pasa': len(valores) == 2 * len(e['cortes']) and maximo <= regla['tope']}}


def texto(datos_, fuente_=None):
    """La línea de SEP-1 del resumen: con datos_ (los del criterio) y fuente_ (separabilidadFuente del plan)."""
    s, h = datos_.get('separabilidad') or {}, datos_.get('holgura')
    margen = (fuente_ or {}).get('margen')
    fuentes = f'fuentes ×{margen}' if margen is not None else 'fuentes sin medir'
    if 'error' in s or not s:
        return (f'Separabilidad tras FilmCraft (SEP-1, puerta ×2): no se puede medir ({s.get("error", "sin datos")}); '
                f'{fuentes}; congelados por n (holgura, dato): {h}')
    en = s.get('peorEn') or {}
    return (f'Separabilidad tras FilmCraft (SEP-1, puerta ×2): margen ×{s.get("margen")}, r {s.get("radio")}, peor '
            f'{s.get("peor")} en el clip {en.get("clip")}, fotograma {en.get("fotograma")}; {fuentes}; malEtiquetados '
            f'{s.get("malEtiquetados")}; cortes ×{s.get("margenCortes")}; congelados por n (holgura, dato): {h}')


def texto_au8(linea):
    """La línea de la línea base de AU-8 del resumen (B1 y R2)."""
    pegada = 'sí' if linea.get('pegada') else 'no'
    return (f'Línea base de AU-8 (T6, dato): máximo {linea.get("max")} en el corte {linea.get("corte")} '
            f'({linea.get("canal")}); tope 1,5; pegada {pegada}')
