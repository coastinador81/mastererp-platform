"""Criterio interno del MP4 del montaje (F2, I1a): CI-1…CI-13 de revision-videos (F0.7) al pie de la letra para
3×8 s, y las puertas de audio de los casos con audio. Corre en la herramienta de medida, sin red: tras bajar el
MP4 (job medida, por medida/herramienta.sh criterio) y en la autoprueba (medida/autoprueba.py). Nunca en la
imagen del motor.

Lo esperado sale del catálogo (casos.esperado): en A1 y A2, 576±1 fotogramas, cortes 191|192 y 383|384 y control
a 0,5, 8,5, 16,5 y 23,5 s. Umbrales de F0.7, sin aflojar: CI-4 por recuento (nb_read_frames ±1); CI-5 con
format.duration frente a nb_read_frames/24, ±1 fotograma (la cola del AAC va aparte, como dato); CI-6 el códec
que fija el contrato (format h264 de file.exportMedia; el perfil es un dato); CI-7 blackdetect d=0.04 pic_th=0.98
sin ninguna detección y, como blackdetect no ve un negro en el último fotograma, ningún fotograma negro uno a uno
(blackframe con el mismo umbral); CI-8 freezedetect n=0.001 d=0.08 sin congelados y el framemd5 distinto a cada
lado de cada corte y, más estricto que F0.7 (la autoprueba lo destapó: con GOP 48 el fotograma 192 es un IDR y
un repetido no sale idéntico al decodificar, así que framemd5 no lo ve), cada lado del corte con el tinte de su
clip (191 del clip 1 y 192 del 2…); CI-9 cada fotograma de control se extrae y no es negro (blackframe: el 98 %
de los píxeles por debajo del 10 % del rango); CI-10 AAC, 48 kHz, 2 canales y la duración ±0,1 s; CI-11 la
medida de ebur128 corre y da I y pico (sin objetivo de sonoridad: es del dueño); CI-12 ningún tag de formato ni
de pista con gs://, hex largo, ids de proyecto o de modelo, prompt, USD, @, SKILL_VERSION ni SOURCE_SHA256; CI-13
ffmpeg -v error decodifica sin errores y las cajas de primer nivel van de punta a punta (moov presente y nada
truncado).
Audio (decisión del CEO; el audio es puerta en los casos con audio, para que un montaje mudo no pase), sobre el
PCM puesto en su sitio por el pts (sondas.pcm: un desfase hecho con marcas de tiempo también se ve):
AU-1 I por encima de −60 LUFS; AU-2 pico verdadero finito; AU-3 el eficaz de cada clip, en cada canal, igual al
de su tono ±1 LU (lejos de los cortes); AU-4 sincronía A/V en cada corte: el corte del audio (donde su eficaz
cruza la media de los dos tramos) frente al del vídeo (donde cambia el tinte de los fotogramas), 1 fotograma o
menos más 2 ms de resolución de la medida; AU-5 el orden de los clips por la frecuencia de su tono (±2 %); AU-7
(F2-4: «sin clics en los cortes») sin huecos ni ráfagas: en cada canal, el eficaz en ventanas de 2 ms, cada 1 ms,
desde 25 ms antes del corte del audio o del vídeo (el primero) hasta 25 ms después del otro, ni 10 dB por debajo
del tono más flojo de los dos ni 3 dB por encima del más fuerte.
En A1 (pista muda que espera F0.5): AU-6 I = −70 LUFS y pico −inf.
Datos sin puerta: perfil, level, GOP, B-frames, bitrate, pix_fmt, color, SAR, posición del moov, tags de udta,
cola del AAC, clics (salto de muestra en ±5 ms de cada corte), deriva A/V (ppm entre el primer corte y el último
y, a ese ritmo, el desfase estimado al final del vídeo) y orden de los clips en el vídeo.
Uso (en la herramienta): python3 -I -B criterio.py <caso> <carpeta del caso> [mp4]: lee plan.json para las
fuentes, imprime el veredicto en JSON y sale con 0 (PASA), 1 (FALLA) o 2 (argumentos).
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

import casos  # noqa: E402
import sondas  # noqa: E402

HZ = 48000
CENTROIDES = {}  # (ruta, bytes) de cada fuente: su tinte medio, que no cambia entre evaluaciones
NOMBRES = {
    'CI-1': 'Contenedor y pistas', 'CI-2': 'Resolución', 'CI-3': 'Frame rate', 'CI-4': 'Recuento de fotogramas',
    'CI-5': 'Duración', 'CI-6': 'Códec de vídeo del montaje', 'CI-7': 'Cortes secos sin fotogramas negros',
    'CI-8': 'Cortes sin fotogramas repetidos ni congelados', 'CI-9': 'Fotogramas de control',
    'CI-10': 'Audio', 'CI-11': 'Sonoridad medida', 'CI-12': 'Metadatos que no deben salir',
    'CI-13': 'Integridad del fichero', 'AU-1': 'Sonoridad integrada por encima de −60 LUFS',
    'AU-2': 'Pico verdadero finito', 'AU-3': 'Nivel de cada clip igual al de su tono (±1 LU)',
    'AU-4': 'Sincronía A/V de 1 fotograma o menos en cada corte', 'AU-5': 'Orden de los clips por su tono',
    'AU-6': 'Silencio de la pista muda (−70 LUFS y pico −inf)', 'AU-7': 'Sin huecos ni ráfagas en los cortes'}
LUFS_MINIMO, NIVEL_LU, RESOLUCION_AV, HZ_RELATIVO = -60.0, 1.0, 0.002, 0.02
VENTANA_ENV, PASO_ENV, RADIO_ENV, HUECO_DB, RAFAGA_DB = 0.002, 0.001, 0.025, 10.0, 3.0  # AU-7
EPSILON = 1e-6  # el borde de cada umbral cuenta como dentro (±0,1 s incluye 0,1 s)
SILENCIO_LUFS = -69.95
PROHIBIDO = re.compile(r'gs://|[0-9a-fA-F]{32,}|projects/|project[_ -]?id|\b\d{12}\b|veo-|gemini|imagen-[0-9]'
                       r'|lyria|chirp|models/|publishers/|prompt|\bUSD\b|\$|@|SKILL_VERSION|SOURCE_SHA256', re.I)


# Audio y vídeo: funciones puras (tests/test_criterio.py las prueba con señales hechas en Python).
def nivel_db(muestras, desde, hasta):
    """dBFS del valor eficaz de muestras[desde:hasta] (16 bits); −inf si no hay señal."""
    tramo = muestras[max(0, desde):hasta]
    if not tramo:
        return float('-inf')
    cuadrado = sum(v * v for v in tramo) / len(tramo)
    return 20 * math.log10(math.sqrt(cuadrado) / 32768) if cuadrado else float('-inf')


def frecuencia(muestras, desde, hasta, hz=HZ):
    """Hz por cruces por cero de muestras[desde:hasta]."""
    tramo = muestras[max(0, desde):hasta]
    cruces = sum(1 for a, b in zip(tramo, tramo[1:]) if (a < 0) != (b < 0))
    return cruces / 2 / (len(tramo) / hz) if len(tramo) > 1 else 0.0


def corte_audio(muestras, segundos, hz=HZ, ventana=480, radio=0.5):
    """Segundos del corte de audio cerca de segundos: donde el cuadrado medio en ventanas de 10 ms (cada 1 ms)
    cruza la media de los dos tramos (sin sesgo para un escalón ideal). None si los tramos no se distinguen."""
    i0, i1, borde = int((segundos - radio) * hz), int((segundos + radio) * hz), int(0.1 * hz)
    tramo = muestras[max(0, i0):i1]
    if len(tramo) < 2 * ventana or i0 < 0:
        return None
    acumulado = [0]
    for v in tramo:
        acumulado.append(acumulado[-1] + v * v)
    mitad = len(tramo) // 2

    def media(a, b):
        return (acumulado[b] - acumulado[a]) / (b - a)
    antes, despues = media(0, mitad - borde), media(mitad + borde, len(tramo))
    if min(antes, despues) <= 0 or abs(10 * math.log10(antes / despues)) < 3:
        return None
    objetivo, signo, previo = (antes + despues) / 2, antes > (antes + despues) / 2, None
    for inicio in range(0, len(tramo) - ventana, hz // 1000):
        valor = media(inicio, inicio + ventana) - objetivo
        if (valor > 0) != signo:
            centro = inicio + ventana / 2
            if previo is not None and previo != valor:
                centro -= (hz // 1000) * valor / (valor - previo)
            return (i0 + centro) / hz
        previo = valor
    return None


def clic(muestras, segundos, hz_tono, dbfs, hz=HZ, radio=0.005):
    """Dato: el mayor salto entre muestras en ±5 ms del corte frente al de su tono (A·2π·f/hz). Los huecos y las
    ráfagas los mira AU-7 con la envolvente."""
    i0, i1 = int((segundos - radio) * hz), int((segundos + radio) * hz)
    tramo = muestras[max(0, i0):i1]
    salto = max((abs(b - a) for a, b in zip(tramo, tramo[1:])), default=0)
    esperado = 32768 * 10 ** (dbfs / 20) * 2 * math.pi * hz_tono / hz
    return {'corte': round(segundos, 4), 'saltoMax': salto, 'saltoTono': round(esperado, 1),
            'relacion': round(salto / esperado, 2) if esperado else None}


def envolvente(muestras, desde, hasta, hz=HZ):
    """[mínimo, máximo] en dBFS del eficaz en ventanas de 2 ms, cada 1 ms, de desde a hasta (segundos); None si el
    tramo se sale del audio."""
    n, paso, i0, i1 = round(VENTANA_ENV * hz), round(PASO_ENV * hz), round(desde * hz), round(hasta * hz)
    if i0 < 0 or i1 > len(muestras) or i1 - i0 < n:
        return None
    niveles = [nivel_db(muestras, i, i + n) for i in range(i0, i1 - n + 1, paso)]
    return [round(min(niveles), 2), round(max(niveles), 2)]


def junto_al_corte(izquierda, derecha, corte, previsto, pareja):
    """AU-7 en un corte: la envolvente de cada canal desde 25 ms antes del corte del audio (si se ve) o del vídeo
    previsto, el primero, hasta 25 ms después del otro, con el eficaz esperado de los dos tonos (pareja)."""
    centro = previsto if corte is None else corte
    desde, hasta = min(centro, previsto) - RADIO_ENV, max(centro, previsto) + RADIO_ENV
    return {'desde': round(desde, 4), 'hasta': round(hasta, 4),
            'esperado': [round(casos.eficaz(t[4]), 2) for t in pareja],
            'L': envolvente(izquierda, desde, hasta), 'R': envolvente(derecha, desde, hasta)}


def sin_hueco_ni_rafaga(x):
    """AU-7: ningún canal baja 10 dB del tono más flojo ni sube 3 dB del más fuerte (el borde cuenta como dentro)."""
    piso, techo = min(x['esperado']) - HUECO_DB, max(x['esperado']) + RAFAGA_DB
    return all(x[c] is not None and x[c][0] >= piso - EPSILON and x[c][1] <= techo + EPSILON for c in 'LR')


def centroide(cuadros):
    return (sum(c['UAVG'] for c in cuadros) / len(cuadros), sum(c['VAVG'] for c in cuadros) / len(cuadros))


def etiquetar(cuadros, centroides):
    """El clip de cada fotograma por su tinte (U y V medios): el centroide más cercano si está a menos de la mitad
    de la menor distancia entre centroides; si no, None (negro, mezcla o dañado)."""
    umbral = min(math.dist(a, b) for i, a in enumerate(centroides) for b in centroides[i + 1:]) / 2
    salida = []
    for c in cuadros:
        distancias = [math.dist((c['UAVG'], c['VAVG']), x) for x in centroides]
        mejor = min(range(len(centroides)), key=distancias.__getitem__)
        salida.append(mejor if distancias[mejor] < umbral else None)
    return salida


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


def medir(caso, mp4, fuentes, trabajo, s=sondas):
    """Todas las medidas del MP4 (en la herramienta). fuentes: las rutas de los clips de vídeo, en su orden."""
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
    m['audio'] = medir_audio(caso, e, mp4, m.get('video'), s)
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
    centroides = []
    for n, fuente in enumerate(fuentes):
        clave = (fuente, os.path.getsize(fuente))
        if clave not in CENTROIDES:
            cuadros = s.estadisticas(fuente, trabajo, f'fuente{n}')
            if not cuadros:
                return {'error': f'no se pueden medir los fotogramas de la fuente {n + 1}'}
            CENTROIDES[clave] = centroide(cuadros)
        centroides.append(CENTROIDES[clave])
    cuadros = s.estadisticas(mp4, trabajo)
    if not cuadros:
        return {'error': 'no se pueden medir los fotogramas del MP4'}
    etiquetas, ritmo = etiquetar(cuadros, centroides), casos.fps(e['caso'])

    def clip(i):  # 1, 2, 3… o None
        return None if i >= len(etiquetas) or etiquetas[i] is None else etiquetas[i] + 1
    return {'centroides': [[round(u, 1), round(v, 1)] for u, v in centroides],
            'cortes': [instante(cuadros, corte_video(etiquetas, k, b), ritmo) for k, (_, b) in enumerate(e['cortes'])],
            'fronteras': [[clip(a), clip(b)] for a, b in e['cortes']],
            'tramos': tramos(etiquetas), 'sinClip': sum(1 for x in etiquetas if x is None)}


def medir_audio(caso, e, mp4, video, s):
    canales = s.pcm(mp4)
    if canales is None:
        return None
    izquierda, derecha = canales
    salida = {'muestras': len(izquierda), 'niveles': [], 'frecuencias': [], 'cortes': [], 'clics': [],
              'envolventes': []}
    tramos_ = casos.tramos_de_audio(caso)
    for nombre, desde, hasta, hz, dbfs in tramos_:
        a, b = int(desde * HZ), int(hasta * HZ)
        salida['niveles'].append({'nombre': nombre, 'esperado': round(casos.eficaz(dbfs), 2),
                                  'L': round(nivel_db(izquierda, a, b), 2), 'R': round(nivel_db(derecha, a, b), 2)})
        salida['frecuencias'].append({'nombre': nombre, 'esperado': hz, 'L': round(frecuencia(izquierda, a, b), 1)})
    if e['cortes'] and tramos_:
        ritmo = casos.fps(caso)
        mezcla = [(a + b) // 2 for a, b in zip(izquierda, derecha)]
        for k, (_, primero) in enumerate(e['cortes']):
            corte = corte_audio(mezcla, primero / ritmo)
            salida['cortes'].append(corte)
            if k + 1 < len(tramos_):
                pareja = tramos_[k:k + 2]
                if corte is not None:
                    salida['clics'].append(clic(mezcla, corte, *max(pareja, key=lambda t: t[4])[3:5]))
                salida['envolventes'].append(junto_al_corte(izquierda, derecha, corte, primero / ritmo, pareja))
    return salida


def juzgar(e, m):
    """Cada puerta de e (casos.esperado) con las medidas m: [{'id', 'que', 'estado', 'medido', 'motivo'}]."""
    r = []

    def pon(ident, bien, medido=None, motivo=''):
        estado = 'NO_APLICA' if bien is None else ('PASA' if bien else 'FALLA')
        r.append({'id': ident, 'que': NOMBRES[ident], 'estado': estado, 'medido': medido, 'motivo': motivo})
    p = m.get('probe') or {}
    pistas = p.get('streams') or []
    v = next((x for x in pistas if x.get('codec_type') == 'video'), {})
    a = next((x for x in pistas if x.get('codec_type') == 'audio'), {})
    formato, ritmo = p.get('format') or {}, casos.fps(e['caso'])
    sin = f'ffprobe no lee el fichero: {m.get("probeError")}' if not p else ''
    tipos = [x.get('codec_type') for x in pistas]
    pon('CI-1', bool(p) and 'mp4' in formato.get('format_name', '') and tipos.count('video') == 1
        and tipos.count('audio') == e['pistasAudio'] and len(tipos) == 1 + e['pistasAudio'],
        {'formato': formato.get('format_name'), 'marca': (formato.get('tags') or {}).get('major_brand'),
         'pistas': tipos}, sin)
    pon('CI-2', (v.get('width'), v.get('height')) == (e['ancho'], e['alto']), [v.get('width'), v.get('height')], sin)
    pon('CI-3', v.get('r_frame_rate') == e['fps'] and v.get('avg_frame_rate') == e['fps'],
        [v.get('r_frame_rate'), v.get('avg_frame_rate')], sin)
    leidos = int(v['nb_read_frames']) if str(v.get('nb_read_frames', '')).isdigit() else None
    pon('CI-4', leidos is not None and abs(leidos - e['fotogramas']) <= 1, leidos, sin)
    try:
        duracion = float(formato['duration'])
    except (KeyError, TypeError, ValueError):
        duracion = None
    pon('CI-5', duracion is not None and leidos is not None and abs(duracion - leidos / ritmo) <= 1 / ritmo + EPSILON,
        {'formato': duracion, 'porFotogramas': None if leidos is None else round(leidos / ritmo, 6)}, sin)
    pon('CI-6', v.get('codec_name') == e['codec'], v.get('codec_name'), sin)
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
    tags = [formato.get('tags') or {}] + [x.get('tags') or {} for x in pistas]
    vistos = sorted({f'{k}={valor}'[:80] for t in tags for k, valor in t.items() if PROHIBIDO.search(f'{k}={valor}')})
    pon('CI-12', bool(p) and not vistos, vistos, sin)
    integra, cajas = m.get('integridad') or {}, m.get('cajas') or {}
    nombres = [x[0] for x in cajas.get('lista') or []]
    pon('CI-13', integra.get('codigo') == 0 and not integra.get('errores') and cajas.get('completo') is True
        and nombres[:1] == ['ftyp'] and 'moov' in nombres and 'mdat' in nombres,
        {'errores': integra.get('errores'), 'cajas': nombres, 'completo': cajas.get('completo')})
    juzgar_audio(e, m, pon, integrada, pico, ritmo)
    return r


def juzgar_cortes(e, m, pon):
    if e['fija']:
        pon('CI-8', None, None, 'imagen fija: sin cortes y quieta por diseño')
        return
    huellas = (m.get('md5') or {}).get('cortes') or {}
    distintos = {f'{a}|{b}': huellas.get(str(a)) is not None and huellas.get(str(a)) != huellas.get(str(b))
                 for a, b in e['cortes']}
    fronteras = (m.get('video') or {}).get('fronteras')
    tinte = fronteras is not None and fronteras == [[k + 1, k + 2] for k in range(len(e['cortes']))]
    pon('CI-8', m.get('congelados') == [] and m.get('md5') is not None and all(distintos.values()) and tinte,
        {'congelados': m.get('congelados'), 'distintos': distintos, 'fronteras': fronteras},
        '' if fronteras is not None else (m.get('video') or {}).get('error', 'sin medir el tinte de los fotogramas'))


def juzgar_audio(e, m, pon, integrada, pico, ritmo):
    audio = m.get('audio') or {}
    con_tonos = e['audio'] in ('tono', 'tonos')
    if not con_tonos:
        for ident in ('AU-1', 'AU-2', 'AU-3', 'AU-4', 'AU-5'):
            pon(ident, None, None, 'el caso no lleva tonos')
    else:
        pon('AU-1', isinstance(integrada, float) and integrada > LUFS_MINIMO, integrada)
        pon('AU-2', sondas.finito(pico), pico)
        niveles = audio.get('niveles') or []
        pon('AU-3', bool(niveles) and all(abs(n[c] - n['esperado']) <= NIVEL_LU + EPSILON for n in niveles for c in 'LR'),
            niveles, '' if audio else 'sin audio que medir')
        if not e['cortes']:
            pon('AU-4', None, None, 'sin cortes')
        else:
            video = (m.get('video') or {}).get('cortes') or []
            pares = list(zip(audio.get('cortes') or [], video))
            desfases = [None if x is None or y is None else round(x - y, 4) for x, y in pares]
            pon('AU-4', len(desfases) == len(e['cortes']) and all(
                d is not None and abs(d) <= 1 / ritmo + RESOLUCION_AV + EPSILON for d in desfases), desfases)
        frecuencias = audio.get('frecuencias') or []
        pon('AU-5', bool(frecuencias) and all(abs(f['L'] - f['esperado']) <= HZ_RELATIVO * f['esperado'] + EPSILON
                                              for f in frecuencias), frecuencias)
    if e['audio'] == 'silencio':
        pon('AU-6', isinstance(integrada, float) and integrada <= SILENCIO_LUFS and pico == float('-inf'),
            {'I': integrada, 'pico': pico})
    else:
        pon('AU-6', None, None, 'el caso no espera una pista muda')
    if not con_tonos or not e['cortes']:
        pon('AU-7', None, None, 'sin cortes' if con_tonos else 'el caso no lleva tonos')
    else:
        junto = audio.get('envolventes') or []
        pon('AU-7', len(junto) == len(e['cortes']) and all(sin_hueco_ni_rafaga(x) for x in junto), junto,
            '' if audio else 'sin audio que medir')


def deriva(m, e):
    """Dato: cuánto cambia el desfase A/V por segundo entre el primer corte y el último (ppm) y, a ese ritmo, el
    desfase estimado al final del vídeo (ms). None con menos de dos cortes medidos."""
    pares = [(v, a - v) for a, v in zip((m.get('audio') or {}).get('cortes') or [],
                                        (m.get('video') or {}).get('cortes') or []) if a is not None and v is not None]
    if len(pares) < 2 or pares[-1][0] <= pares[0][0]:
        return None
    (t0, d0), (t1, d1) = pares[0], pares[-1]
    pendiente = (d1 - d0) / (t1 - t0)
    return {'ppm': round(pendiente * 1e6), 'finMs': round((d1 + pendiente * (e['segundos'] - t1)) * 1000, 1)}


def datos(m, e):
    """Lo que no es puerta: se anota para revision-videos (F5)."""
    pistas = (m.get('probe') or {}).get('streams') or []
    v = next((x for x in pistas if x.get('codec_type') == 'video'), {})
    a = next((x for x in pistas if x.get('codec_type') == 'audio'), {})
    cuadros = m.get('cuadros') or []
    claves = [i for i, (clave, _) in enumerate(cuadros) if clave]
    try:
        cola = round(float(a['duration']) - float(v['duration']), 6)
    except (KeyError, TypeError, ValueError):
        cola = None
    return {'perfil': v.get('profile'), 'level': v.get('level'), 'pixFmt': v.get('pix_fmt'),
            'color': {k: v.get(k) for k in ('color_range', 'color_space', 'color_transfer', 'color_primaries')},
            'sar': v.get('sample_aspect_ratio'), 'bitrate': {'video': v.get('bit_rate'), 'audio': a.get('bit_rate')},
            'gop': sorted({b - a for a, b in zip(claves, claves[1:])}), 'bFrames': sum(1 for _, t in cuadros if t == 'B'),
            'moov': (m.get('cajas') or {}).get('moov'), 'udta': ((m.get('probe') or {}).get('format') or {}).get('tags'),
            'colaAac': cola, 'clics': (m.get('audio') or {}).get('clics'), 'derivaAV': deriva(m, e),
            'ordenVideo': [x[0] + 1 for x in ((m.get('video') or {}).get('tramos') or [])],
            'sinClip': (m.get('video') or {}).get('sinClip'), 'mp4': m.get('fichero')}


def veredicto(caso, m):
    e = casos.esperado(caso)
    resultados = juzgar(e, m)
    fallan = [x['id'] for x in resultados if x['estado'] == 'FALLA']
    return {'caso': caso, 'veredicto': 'FALLA' if fallan else 'PASA', 'puerta': e['puerta'], 'fallan': fallan,
            'ci': resultados, 'datos': datos(m, e), 'esperado': e}


def evaluar(caso, mp4, fuentes, trabajo=None):
    with tempfile.TemporaryDirectory(dir=trabajo) as carpeta:
        resultado = veredicto(caso, medir(caso, mp4, fuentes, carpeta))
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


def main(argv):
    if len(argv) not in (3, 4) or argv[1] not in casos.CASOS:
        print(f'uso: python3 -I -B criterio.py <caso> <carpeta> [mp4] (casos: {", ".join(casos.CASOS)})',
              file=sys.stderr)
        return 2
    mp4 = argv[3] if len(argv) == 4 else os.path.join(argv[2], 'final.mp4')
    resultado = evaluar(argv[1], mp4, fuentes_del_plan(argv[1], argv[2]), os.environ.get('TMPDIR'))
    print(json.dumps(json_limpio(resultado), ensure_ascii=False, allow_nan=False))
    return 0 if resultado['veredicto'] == 'PASA' else 1


if __name__ == '__main__':
    sys.exit(main(sys.argv))
