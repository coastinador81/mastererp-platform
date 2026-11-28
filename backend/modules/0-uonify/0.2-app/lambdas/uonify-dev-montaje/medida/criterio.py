"""Criterio interno del MP4 del montaje (F2, I1a e I1a-bis): CI-1…CI-13 de revision-videos (F0.7) para 3×8 s, con
los cambios que revision-videos dio en F2 (artifacts/montaje-lambda-20261118/veredictos/F2-audio-gates-revision-
videos.json), y las puertas de audio de medida/audio.py (AU-1…AU-9). Corre en la herramienta de medida, sin red:
tras bajar el MP4 (job medida, por medida/herramienta.sh criterio) y en la autoprueba (medida/autoprueba.py). Nunca
en la imagen del motor.

Lo esperado sale del catálogo (casos.esperado): en A1, A2, R1, R1n2 y K1, 576±1 fotogramas, cortes 191|192 y
383|384 y control a 0,5, 8,5, 16,5 y 23,5 s. Puertas, sin aflojar F0.7:
- CI-1 contenedor MP4: major_brand de la familia MP4 (isom, mp41, mp42 o iso2; un MOV, «qt  », no pasa), un vídeo
  y las pistas de audio del caso. CI-2 el lienzo del caso exacto (1280×720 en C0, A1 y A2; 1920×1080 en R1, R1n2 y
  R2c; 3840×2160 en K1) y píxel cuadrado (SAR 1:1). CI-3 24/1 de ritmo y de media.
- CI-4 la longitud, por recuento (nb_read_frames ±1). CI-5 es un dato, no una puerta: format.duration frente a
  nb_read_frames/24 (±1 fotograma), como la cola del AAC.
- CI-6 el vídeo como lo da FilmCraft (C0): avc1, H.264 High y el level de su lienzo (casos.LEVELS, desde I1b-1b:
  4.1 a 720p24 y a 1080p24 y 5.1 a 2160p24).
- CI-7 blackdetect d=0.04 pic_th=0.98 sin ninguna detección y ningún fotograma negro uno a uno (blackframe con el
  mismo umbral: blackdetect no ve un negro en el último fotograma).
- CI-8 freezedetect n=0.001 d=0.08 sin congelados, el framemd5 distinto a cada lado de cada corte y, como aserción
  positiva, el tinte de su clip a cada lado (191 del clip 1, 192 del 2, 383 del 2 y 384 del 3). Con GOP 48 un
  repetido en un IDR no sale idéntico al decodificar, y framemd5 no lo ve.
- CI-9 cada fotograma de control se extrae y no es negro (blackframe). CI-10 AAC, 48 kHz, 2 canales y la duración
  ±0,1 s. CI-11 ebur128 corre y da I y pico (sin objetivo de sonoridad: es del dueño).
- CI-12 ningún tag de formato ni de pista con almacenes (gs://, s3://, storage.googleapis.com…), hex largo, ids de
  proyecto o de cuenta (projects/, project id, uonify-<hex>, project-<uuid>, sellerify, 12 cifras), modelos (veo
  3, imagen 4, gemini…), prompt, importes (USD, $, EUR, €), @, SKILL_VERSION ni SOURCE_SHA256. El veredicto, el
  recibo y el resumen llevan solo la clave del tag y la regla que salta, nunca su valor. El motor y su versión
  (FilmCraft, 0.9.0) van aparte, en avisoEntrega (D-PROTECCIÓN, para F5/F6): en F2 no cambian el veredicto.
- CI-13 ffmpeg -v error decodifica sin errores y las cajas de primer nivel van de punta a punta (ftyp delante, moov
  presente y nada truncado).
Datos, sin puerta propia: CI-5, GOP, B-frames, bitrate, pix_fmt, color, posición del moov, las claves (nunca los
valores) de los tags del formato, cola del AAC, deriva A/V (ppm y ms de cada clip, al final y por la recta de los
cortes; la puerta es AU-9), orden de los clips en el vídeo y, repetidos para el resumen, el perfil, el level y el SAR.
Desde I1b-1a (E2: R1 y R1n2 a 1080p, y K1 a 4K desde I1b-1b; CI-2 toma el lienzo del caso), más datos sin puerta:
- bitrateSalida: los kb/s y los bits por píxel (bitrate / (ancho·alto·fps)) del vídeo, con su objetivo
  («exportMedia por defecto: 20 Mbps, máximo 30», E4); y bitrateEntrada: los de los vectores, del manifiesto, que
  es un SUPUESTO (el Veo de 1080p no está medido y el de 4K no existe);
- desvioCroma: por clip, la distancia (U, V) entre el centroide de los fotogramas de la salida etiquetados con ese
  clip y el de su fuente (si FilmCraft mueve el color; en E2a decide si B1 puede ir con 18 tintes); y margenTinte:
  el radio de etiquetar() (la mitad de la menor distancia entre centroides) menos el mayor desvío de un fotograma
  etiquetado frente al centroide de su fuente (los que no se etiquetan cuentan en sinClip);
- calidad: SSIM y PSNR frente a las fuentes seguidas (sondas.calidad; visto de revision-videos a la pregunta 9),
  en el job medida (main) y en la autoprueba de E2; la de A2 no la pide. Contra fuentes sintéticas salen
  pesimistas: un dato con asterisco; el juicio perceptual es de F6;
- frontera: lo que vale lo que mide el caso, copiada tal cual de casos.FRONTERAS (solo los casos de E2: en R1, R1n2
  y K1, capacidad estructural a 20 Mbps, nunca «apto para entrega», y en K1, además, el 4K desde fuentes de 1080p
  o menos es un reescalado; A1, A2 y C0 no la llevan). No cambia el veredicto;
- modeloColor (Decisión B, solo los casos con prerregistro en casos.MODELO_COLOR: R1 y R1n2): con los mismos cuadros,
  etiquetas y centroides que desvioCroma, el (ΔU, ΔV) firmado de cada clip (salida − fuente; su módulo es su
  desvioCroma), n y su dispersión, la distancia de cada clip a cada modelo y si casa, casan y pararAntesDeB1 con su
  motivo (modelo_color.py). Sin puerta: no cambia el veredicto (None si no se pudo medir).
Desde I1b-2a, en los casos de casos.SEPARABILIDAD (R2c) y solo en ellos, SEP-1 (separabilidad.py): la puerta de la
separabilidad de los 18 tintes tras FilmCraft (margen ×2, por posición, con los mismos cuadros que etiquetar(), y
sin los dos fotogramas de cada corte; el 0 y el último sí: decision_pa_sep1_extremos_27_11 de revision-videos); y
como datos, separabilidad (lo demás de SEP-1) y holgura (los congelados a 6 n en una pasada); lineaBaseAu8, en los
que la lleva su prerregistro (B1 y R2, I1b-2b). Ningún otro caso ve SEP-1, la holgura ni esos datos; FREEZEDETECT,
congelados() y el texto del veredicto no cambian.
Uso (en la herramienta): python3 -I -B criterio.py <caso> <carpeta del caso> [mp4]: lee plan.json para las
fuentes y vectores/manifiesto.json, si está, para el bitrate de entrada; imprime el veredicto en JSON y sale con 0
(PASA), 1 (FALLA) o 2 (argumentos).
"""
import hashlib
import json
import math
import os
import re
import sys
import tempfile

AQUI = os.path.dirname(os.path.abspath(__file__))
if AQUI not in sys.path:  # con -I, medida/ no está en sys.path
    sys.path.insert(0, AQUI)

import audio  # noqa: E402
import casos  # noqa: E402
import modelo_color  # noqa: E402
import separabilidad  # noqa: E402
import sondas  # noqa: E402

CENTROIDES = {}  # (ruta, bytes) de cada fuente: su tinte medio, que no cambia entre evaluaciones
# (ruta, bytes) de cada fuente: sus (U, V) por fotograma, que tampoco cambian. Sus interiores (la referencia del Δ de
# SEP-1) dependen además de su POSICIÓN en el catálogo (separabilidad.centroides_interiores, por la decisión
# decision_pa_sep1_extremos_27_11 de revision-videos): no se guardan, se sacan de aquí en cada evaluación.
PUNTOS = {}
NOMBRES = {
    'CI-1': 'Contenedor MP4 y pistas', 'CI-2': 'Resolución y píxel cuadrado', 'CI-3': 'Frame rate',
    'CI-4': 'Recuento de fotogramas', 'CI-5': 'Duración del formato (dato)',
    'CI-6': 'Códec de vídeo del montaje (avc1, High, level del lienzo)', 'CI-7': 'Cortes secos sin fotogramas negros',
    'CI-8': 'Cortes sin fotogramas repetidos ni congelados', 'CI-9': 'Fotogramas de control',
    'CI-10': 'Audio', 'CI-11': 'Sonoridad medida', 'CI-12': 'Metadatos que no deben salir',
    'CI-13': 'Integridad del fichero', **audio.NOMBRES, **separabilidad.NOMBRES}
EPSILON = audio.EPSILON
MARCAS_MP4 = ('isom', 'mp41', 'mp42', 'iso2')  # CI-1: la familia MP4 («qt  », un MOV, no)
REGLAS = tuple((nombre, re.compile(patron, re.I)) for nombre, patron in (  # CI-12: puerta
    ('almacen', r'gs://|s3://|storage\.googleapis\.com|storage\.cloud\.google\.com|amazonaws\.com'),
    ('hex', r'[0-9a-f]{32,}'),
    ('proyecto', r'projects/|project[_ -]?id|\buonify-[0-9a-f]{20,}|\bproject-[0-9a-f]{8}-[0-9a-f]{4}'
                 r'|gen-lang-client|sellerify'),
    ('cuenta', r'\b\d{12}\b'),
    ('modelo', r'veo-|veo[ _]?[0-9]|gemini|imagen-[0-9]|imagen[ _]?[0-9]|lyria|chirp|models/|publishers/'),
    ('prompt', r'prompt'), ('importe', r'\bUSD\b|\$|\bEUR\b|€'), ('correo', r'@'),
    ('version', r'SKILL_VERSION|SOURCE_SHA256')))
AVISOS = (('motor', re.compile(r'filmcraft|\b0\.9\.0\b', re.I)),)  # aviso de entrega: no cambia el veredicto
OBJETIVO_SALIDA = 'exportMedia por defecto: 20 Mbps, máximo 30'  # E4: FilmCraft sin preset, en cualquier lienzo
SUPUESTO_ENTRADA = 'SUPUESTO: el bitrate de los vectores (manifiesto), no el de un Veo real medido'
ASTERISCO = ('frente a las fuentes sintéticas (testsrc2 y grano): sale pesimista; dato con asterisco, el juicio '
             'perceptual es de F6')


def reglas(texto, lista=REGLAS):
    """Los nombres de las reglas de lista que saltan en texto."""
    return [nombre for nombre, patron in lista if patron.search(texto)]


def visible(texto):
    """texto si no salta ninguna regla (ni de puerta ni de aviso); si salta, «(oculto)»: nunca sale."""
    return '(oculto)' if texto is not None and (reglas(str(texto)) or reglas(str(texto), AVISOS)) else texto


def tags_con(probe, lista):
    """[{'tag', 'reglas'}] de cada tag de formato o de pista donde salta alguna regla de lista: solo dónde está y
    su clave (oculta si ella misma salta) y el nombre de las reglas; nunca su valor."""
    fuentes = [('formato', (probe.get('format') or {}).get('tags') or {})] + [
        (f'pista{i}', x.get('tags') or {}) for i, x in enumerate(probe.get('streams') or [])]
    return [{'tag': f'{donde}:{str(visible(str(clave)))[:40]}', 'reglas': saltan}
            for donde, tags in fuentes for clave, valor in tags.items()
            for saltan in [reglas(f'{clave}={valor}', lista)] if saltan]


def centroide(cuadros):
    return (sum(c['UAVG'] for c in cuadros) / len(cuadros), sum(c['VAVG'] for c in cuadros) / len(cuadros))


def radio_tinte(centroides):
    """La mitad de la menor distancia entre centroides: dentro de ese radio, etiquetar() da el fotograma a un clip."""
    return min(math.dist(a, b) for i, a in enumerate(centroides) for b in centroides[i + 1:]) / 2


def etiquetar(cuadros, centroides):
    """El clip de cada fotograma por su tinte (U y V medios): el centroide más cercano si está a menos de la mitad
    de la menor distancia entre centroides; si no, None (negro, mezcla o dañado)."""
    umbral = radio_tinte(centroides)
    salida = []
    for c in cuadros:
        distancias = [math.dist((c['UAVG'], c['VAVG']), x) for x in centroides]
        mejor = min(range(len(centroides)), key=distancias.__getitem__)
        salida.append(mejor if distancias[mejor] < umbral else None)
    return salida


def tinte(cuadros, etiquetas, centroides):
    """Datos del color, sin puerta: desvioCroma (por clip, la distancia del centroide de sus fotogramas etiquetados
    al de su fuente; None si no tiene ninguno), radioTinte (el de etiquetar) y margenTinte (el radio menos el mayor
    desvío de un fotograma etiquetado frente al centroide de su fuente; None si no hay ninguno)."""
    desvios, peor = [], None
    for k, fuente in enumerate(centroides):
        suyos = [c for c, x in zip(cuadros, etiquetas) if x == k]
        desvios.append(round(math.dist(centroide(suyos), fuente), 2) if suyos else None)
        for c in suyos:
            peor = max(peor or 0.0, math.dist((c['UAVG'], c['VAVG']), fuente))
    umbral = radio_tinte(centroides)
    return {'desvioCroma': desvios, 'radioTinte': round(umbral, 2),
            'margenTinte': None if peor is None else round(umbral - peor, 2)}


def color(caso, cuadros, etiquetas, centroides):
    """Decisión B, solo en los casos con prerregistro (casos.MODELO_COLOR), con lo mismo que tinte(): {'modeloColor':
    el dato de modelo_color.medir, 'deltaCrudo': los (ΔU, ΔV) sin redondear (para la exactitud de la respuesta
    conocida de la autoprueba de E2; datos() no lo copia)}. En los demás casos, {}."""
    prerregistro = casos.MODELO_COLOR.get(caso)
    if not prerregistro:
        return {}
    crudos, dato = modelo_color.medir(cuadros, etiquetas, centroides, prerregistro)
    return {'modeloColor': dato, 'deltaCrudo': [None if d is None else list(d) for d in crudos]}


def corte_video(etiquetas, k, cerca, radio=24):
    """El fotograma frontera entre el clip k y el k+1 cerca de cerca (el primero del k+1; con fotogramas sin
    clip en medio, el punto medio). None si no se ve el paso de k a k+1."""
    ultimo = None
    for i in range(max(0, cerca - radio), min(len(etiquetas), cerca + radio)):
        if etiquetas[i] == k:
            ultimo = i
        elif etiquetas[i] == k + 1 and ultimo is not None:
            return (ultimo + 1 + i) / 2
    return None


def tramos(etiquetas):
    """[(clip, primer fotograma, fotogramas)] seguidos, sin los fotogramas sin clip."""
    salida = []
    for i, e in enumerate(etiquetas):
        if e is None:
            continue
        if salida and salida[-1][0] == e:
            salida[-1][2] += 1
        else:
            salida.append([e, i, 1])
    return salida


def medir(caso, mp4, fuentes, trabajo, s=sondas, calidad=False):
    """Todas las medidas del MP4 (en la herramienta). fuentes: las rutas de los clips de vídeo, en su orden. Con
    calidad, también SSIM y PSNR frente a ellas (una pasada más: el job medida y la autoprueba de E2 la piden; la de
    A2 no la necesita y no se alarga)."""
    e = casos.esperado(caso)
    with open(mp4, 'rb') as fichero:
        datos = fichero.read()
    m = {'fichero': {'bytes': len(datos), 'sha256': hashlib.sha256(datos).hexdigest()}}
    m['probe'], m['probeError'] = s.probe(mp4)
    m['cuadros'] = s.tipos_de_cuadro(mp4)
    m['ebur128'], m['negros'], m['congelados'] = s.ebur128(mp4), s.negros(mp4), s.congelados(mp4)
    m['cuadrosNegros'] = s.cuadros_negros(mp4)
    huellas = s.md5s(mp4)
    m['md5'] = None if huellas is None else {'n': len(huellas), 'cortes': {
        str(i): huellas[i] if i < len(huellas) else None for a, b in e['cortes'] for i in (a, b)}}
    m['control'] = [s.control(mp4, t, trabajo) for t in e['control']]
    m['integridad'], m['cajas'] = s.integridad(mp4), s.cajas(mp4)
    m['video'] = medir_video(e, mp4, fuentes, trabajo, s) if e['cortes'] else None
    m['calidad'] = s.calidad(mp4, fuentes) if calidad and e['cortes'] and len(fuentes) > 1 else None
    m['audio'] = audio.medir(caso, e, mp4, s)
    if caso in casos.SEPARABILIDAD:  # la holgura de CI-8, un dato de SEP-1
        m['holgura'] = separabilidad.holgura(mp4, trabajo, s)
    return m


def instante(cuadros, frontera, ritmo):
    """Segundos de la frontera (un índice de fotograma, entero o .5) por el pts de sus fotogramas."""
    if frontera is None:
        return None
    i = int(frontera)
    tiempo = cuadros[i]['pts'] if i < len(cuadros) and cuadros[i].get('pts') is not None else i / ritmo
    if frontera != i:
        siguiente = cuadros[i + 1]['pts'] if i + 1 < len(cuadros) and cuadros[i + 1].get('pts') is not None \
            else tiempo + 1 / ritmo
        tiempo = (tiempo + siguiente) / 2
    return round(tiempo, 6)


def medir_video(e, mp4, fuentes, trabajo, s):
    if len(fuentes) < 2:
        return {'error': 'sin las fuentes de los clips'}
    centroides, por_fuente = [], []
    for n, fuente in enumerate(fuentes):
        clave = (fuente, os.path.getsize(fuente))
        if clave not in CENTROIDES or clave not in PUNTOS:
            cuadros = s.estadisticas(fuente, trabajo, f'fuente{n}')
            if not cuadros:
                return {'error': f'no se pueden medir los fotogramas de la fuente {n + 1}'}
            CENTROIDES[clave], PUNTOS[clave] = centroide(cuadros), [(c['UAVG'], c['VAVG']) for c in cuadros]
        centroides.append(CENTROIDES[clave])
        por_fuente.append(PUNTOS[clave])
    cuadros = s.estadisticas(mp4, trabajo)
    if not cuadros:
        return {'error': 'no se pueden medir los fotogramas del MP4'}
    etiquetas, ritmo = etiquetar(cuadros, centroides), casos.fps(e['caso'])

    def clip(i):  # 1, 2, 3… o None
        return None if i >= len(etiquetas) or etiquetas[i] is None else etiquetas[i] + 1
    return {'centroides': [[round(u, 1), round(v, 1)] for u, v in centroides],
            'cortes': [instante(cuadros, corte_video(etiquetas, k, b), ritmo) for k, (_, b) in enumerate(e['cortes'])],
            'fronteras': [[clip(a), clip(b)] for a, b in e['cortes']],
            'tramos': tramos(etiquetas), 'sinClip': sum(1 for x in etiquetas if x is None),
            **tinte(cuadros, etiquetas, centroides), **color(e['caso'], cuadros, etiquetas, centroides),
            **separabilidad.medir(e, cuadros, centroides, etiquetas, por_fuente)}


def juzgar(e, m):
    """Cada puerta de e (casos.esperado) con las medidas m: [{'id', 'que', 'estado', 'medido', 'motivo'}]. Estado
    PASA, FALLA, NO_APLICA o DATO (CI-5: se anota y nunca falla)."""
    r = []

    def pon(ident, bien, medido=None, motivo='', dato=False):
        estado = 'DATO' if dato else 'NO_APLICA' if bien is None else ('PASA' if bien else 'FALLA')
        r.append({'id': ident, 'que': NOMBRES[ident], 'estado': estado, 'medido': medido, 'motivo': motivo})
    p = m.get('probe') or {}
    pistas = p.get('streams') or []
    v = next((x for x in pistas if x.get('codec_type') == 'video'), {})
    a = next((x for x in pistas if x.get('codec_type') == 'audio'), {})
    formato, ritmo = p.get('format') or {}, casos.fps(e['caso'])
    sin = f'ffprobe no lee el fichero: {m.get("probeError")}' if not p else ''
    tipos = [x.get('codec_type') for x in pistas]
    marca = (formato.get('tags') or {}).get('major_brand')
    pon('CI-1', bool(p) and 'mp4' in formato.get('format_name', '') and marca in MARCAS_MP4
        and tipos.count('video') == 1 and tipos.count('audio') == e['pistasAudio'] and len(tipos) == 1 + e['pistasAudio'],
        {'formato': formato.get('format_name'), 'marca': visible(marca), 'pistas': tipos},
        sin or ('un MOV («qt  »): la entrega es MP4' if marca == 'qt  ' else ''))
    pon('CI-2', (v.get('width'), v.get('height')) == (e['ancho'], e['alto']) and v.get('sample_aspect_ratio') == '1:1',
        {'lienzo': [v.get('width'), v.get('height')], 'sar': v.get('sample_aspect_ratio')}, sin)
    pon('CI-3', v.get('r_frame_rate') == e['fps'] and v.get('avg_frame_rate') == e['fps'],
        [v.get('r_frame_rate'), v.get('avg_frame_rate')], sin)
    leidos = int(v['nb_read_frames']) if str(v.get('nb_read_frames', '')).isdigit() else None
    pon('CI-4', leidos is not None and abs(leidos - e['fotogramas']) <= 1, leidos, sin)
    try:
        duracion = float(formato['duration'])
    except (KeyError, TypeError, ValueError):
        duracion = None
    pon('CI-5', None, {'formato': duracion, 'porFotogramas': None if leidos is None else round(leidos / ritmo, 6),
                       'dentro': duracion is not None and leidos is not None
                       and abs(duracion - leidos / ritmo) <= 1 / ritmo + EPSILON},
        'dato: la puerta de la longitud es CI-4 (revision-videos, F2)', dato=True)
    video = {'codec': v.get('codec_name'), 'etiqueta': v.get('codec_tag_string'), 'perfil': v.get('profile'),
             'level': v.get('level')}
    pon('CI-6', video == {k: e[k] for k in ('codec', 'etiqueta', 'perfil', 'level')}, video, sin)
    negros, uno_a_uno = m.get('negros'), m.get('cuadrosNegros')
    pon('CI-7', negros == [] and uno_a_uno == [], {'blackdetect': negros, 'cuadrosNegros': uno_a_uno},
        '' if negros is not None and uno_a_uno is not None else 'blackdetect o blackframe no corrió')
    juzgar_cortes(e, m, pon)
    pon('CI-9', bool(m.get('control')) and all(c['extraido'] and c['negro'] is False for c in m['control']),
        m.get('control'))
    try:
        segundos_audio = float(a['duration'])
    except (KeyError, TypeError, ValueError):
        segundos_audio = None
    pon('CI-10', a.get('codec_name') == 'aac' and a.get('sample_rate') == str(e['hz'])
        and a.get('channels') == e['canales'] and segundos_audio is not None
        and abs(segundos_audio - e['segundos']) <= 0.1 + EPSILON,
        {'codec': a.get('codec_name'), 'hz': a.get('sample_rate'), 'canales': a.get('channels'),
         'segundos': segundos_audio}, sin)
    medida = m.get('ebur128') or {}
    integrada, pico = medida.get('I'), medida.get('pico')
    pon('CI-11', isinstance(integrada, float) and -70.0 <= integrada <= 0.0 and isinstance(pico, float)
        and (math.isfinite(pico) or pico == float('-inf')), {'I': integrada, 'pico': pico},
        '' if medida else 'ebur128 no dio su resumen')
    vistos = tags_con(p, REGLAS) if p else []
    pon('CI-12', bool(p) and not vistos, vistos, sin)
    integra, cajas = m.get('integridad') or {}, m.get('cajas') or {}
    nombres = [x[0] for x in cajas.get('lista') or []]
    pon('CI-13', integra.get('codigo') == 0 and not integra.get('errores') and cajas.get('completo') is True
        and nombres[:1] == ['ftyp'] and 'moov' in nombres and 'mdat' in nombres,
        {'errores': integra.get('errores'), 'cajas': nombres, 'completo': cajas.get('completo')})
    audio.juzgar(e, m, pon, integrada, pico, ritmo)
    separabilidad.juzgar(e, m, pon)  # SEP-1, solo en los casos de casos.SEPARABILIDAD
    return r


def juzgar_cortes(e, m, pon):
    if e['fija']:
        pon('CI-8', None, None, 'imagen fija: sin cortes y quieta por diseño')
        return
    huellas = (m.get('md5') or {}).get('cortes') or {}
    distintos = {f'{a}|{b}': huellas.get(str(a)) is not None and huellas.get(str(a)) != huellas.get(str(b))
                 for a, b in e['cortes']}
    fronteras = (m.get('video') or {}).get('fronteras')
    tinte = {str(i): clip for (a, b), par in zip(e['cortes'], fronteras or []) for i, clip in zip((a, b), par)}
    esperado = {str(i): k + 1 + j for k, (a, b) in enumerate(e['cortes']) for j, i in enumerate((a, b))}
    pon('CI-8', m.get('congelados') == [] and m.get('md5') is not None and all(distintos.values())
        and fronteras is not None and tinte == esperado,
        {'congelados': m.get('congelados'), 'distintos': distintos, 'tinte': tinte, 'tinteEsperado': esperado},
        '' if fronteras is not None else (m.get('video') or {}).get('error', 'sin medir el tinte de los fotogramas'))


def bitrates(v, e, entrada):
    """(salida, entrada) de E4, sin puerta: los kb/s y los bits por píxel del vídeo del MP4, con el objetivo de
    exportMedia, y los de los vectores (entrada: el lienzo de su manifiesto; SUPUESTO), o None sin manifiesto."""
    def bpp(bps, ancho, alto):
        return round(bps / (ancho * alto * casos.fps(e['caso'])), 4)
    ancho, alto = (v.get(k) if isinstance(v.get(k), int) and v.get(k) > 0 else e[x]
                   for k, x in (('width', 'ancho'), ('height', 'alto')))
    try:
        bps = int(v['bit_rate'])
    except (KeyError, TypeError, ValueError):
        bps = None
    salida = {'kbps': None if bps is None else round(bps / 1000, 1),
              'bpp': None if bps is None else bpp(bps, ancho, alto), 'objetivo': OBJETIVO_SALIDA}
    if not isinstance(entrada, dict) or not isinstance(entrada.get('kbps'), (int, float)):
        return salida, None
    return salida, {'kbps': entrada['kbps'], 'bpp': bpp(entrada['kbps'] * 1000, e['ancho'], e['alto']),
                    'level': entrada.get('level'), 'origen': entrada.get('origen'), 'nota': SUPUESTO_ENTRADA}


def datos(m, e):
    """Lo que no es puerta: se anota para revision-videos (F5). De los tags del formato, solo sus claves; en los casos
    de E2, también su frontera (casos.FRONTERAS), tal cual, y en los que tienen prerregistro (casos.MODELO_COLOR), el
    modelo de color (None si no se midió)."""
    p = m.get('probe') or {}
    pistas = p.get('streams') or []
    v = next((x for x in pistas if x.get('codec_type') == 'video'), {})
    a = next((x for x in pistas if x.get('codec_type') == 'audio'), {})
    cuadros = m.get('cuadros') or []
    claves = [i for i, (clave, _) in enumerate(cuadros) if clave]
    try:
        cola = round(float(a['duration']) - float(v['duration']), 6)
    except (KeyError, TypeError, ValueError):
        cola = None
    video, (salida, entrada) = m.get('video') or {}, bitrates(v, e, m.get('entrada'))
    frontera = casos.FRONTERAS.get(e['caso'])  # E2: lo que vale lo que mide; solo un dato
    return {'perfil': v.get('profile'), 'level': v.get('level'), 'pixFmt': v.get('pix_fmt'),
            'color': {k: v.get(k) for k in ('color_range', 'color_space', 'color_transfer', 'color_primaries')},
            'sar': v.get('sample_aspect_ratio'), 'bitrate': {'video': v.get('bit_rate'), 'audio': a.get('bit_rate')},
            'gop': sorted({b - a for a, b in zip(claves, claves[1:])}), 'bFrames': sum(1 for _, t in cuadros if t == 'B'),
            'moov': (m.get('cajas') or {}).get('moov'),
            'udta': sorted(str(visible(str(k))) for k in ((p.get('format') or {}).get('tags') or {})),
            'colaAac': cola, 'derivaAV': audio.deriva(m, e),
            'ordenVideo': [x[0] + 1 for x in (video.get('tramos') or [])],
            'sinClip': video.get('sinClip'), 'mp4': m.get('fichero'),
            'bitrateSalida': salida, 'bitrateEntrada': entrada,
            **{k: video.get(k) for k in ('desvioCroma', 'radioTinte', 'margenTinte')},
            'calidad': {**m['calidad'], 'nota': ASTERISCO} if m.get('calidad') else None,
            **({'modeloColor': video.get('modeloColor')} if e['caso'] in casos.MODELO_COLOR else {}),
            **({'frontera': frontera} if frontera else {}), **separabilidad.datos(e, m)}


def veredicto(caso, m):
    """El veredicto del caso. avisoEntrega: los tags con el motor o su versión (D-PROTECCIÓN, para F5/F6); en F2 no
    cambia PASA ni FALLA."""
    e = casos.esperado(caso)
    resultados = juzgar(e, m)
    fallan = [x['id'] for x in resultados if x['estado'] == 'FALLA']
    return {'caso': caso, 'veredicto': 'FALLA' if fallan else 'PASA', 'puerta': e['puerta'], 'fallan': fallan,
            'avisoEntrega': tags_con(m['probe'], AVISOS) if m.get('probe') else [], 'ci': resultados,
            'datos': {**datos(m, e), **separabilidad.linea_base_au8(e, resultados)}, 'esperado': e}


def evaluar(caso, mp4, fuentes, trabajo=None, entrada=None, calidad=False):
    """El veredicto del MP4 del caso; entrada: el lienzo del manifiesto de los vectores (el bitrate de entrada);
    calidad: con SSIM y PSNR (medir)."""
    with tempfile.TemporaryDirectory(dir=trabajo) as carpeta:
        m = medir(caso, mp4, fuentes, carpeta, calidad=calidad)
        m['entrada'] = entrada
        resultado = veredicto(caso, m)
    resultado['herramienta'] = sondas.version()
    return resultado


def json_limpio(valor):
    """Lo mismo con ±inf y nan como texto («-inf»): el JSON queda estricto."""
    if isinstance(valor, float) and not math.isfinite(valor):
        return str(valor)
    if isinstance(valor, dict):
        return {k: json_limpio(v) for k, v in valor.items()}
    if isinstance(valor, (list, tuple)):
        return [json_limpio(v) for v in valor]
    return valor


def fuentes_del_plan(caso, carpeta):
    """Las rutas de los clips de vídeo del caso, en su orden, desde plan.json y entradas/."""
    with open(os.path.join(carpeta, 'plan.json'), encoding='utf-8') as fichero:
        plan = json.load(fichero)
    por_nombre = {x['nombre']: x['relativePath'] for x in plan['entradas']}
    return [os.path.join(carpeta, 'entradas', os.path.basename(por_nombre[c['nombre']])) for c in casos.clips(caso)]


def lienzo_de_los_vectores(carpeta):
    """El lienzo del manifiesto de los vectores del caso (vectores/manifiesto.json: level, kb/s y de dónde salen), o
    None si no está (C0) o no se lee: es un dato."""
    try:
        with open(os.path.join(carpeta, 'vectores', 'manifiesto.json'), encoding='utf-8') as fichero:
            lienzo = json.load(fichero).get('lienzo')
    except (OSError, ValueError, AttributeError):
        return None
    return lienzo if isinstance(lienzo, dict) else None


def main(argv):
    if len(argv) not in (3, 4) or argv[1] not in casos.CASOS:
        print(f'uso: python3 -I -B criterio.py <caso> <carpeta> [mp4] (casos: {", ".join(casos.CASOS)})',
              file=sys.stderr)
        return 2
    mp4 = argv[3] if len(argv) == 4 else os.path.join(argv[2], 'final.mp4')
    resultado = evaluar(argv[1], mp4, fuentes_del_plan(argv[1], argv[2]), os.environ.get('TMPDIR'),
                        lienzo_de_los_vectores(argv[2]), calidad=True)
    print(json.dumps(json_limpio(resultado), ensure_ascii=False, allow_nan=False))
    return 0 if resultado['veredicto'] == 'PASA' else 1


if __name__ == '__main__':
    sys.exit(main(sys.argv))
