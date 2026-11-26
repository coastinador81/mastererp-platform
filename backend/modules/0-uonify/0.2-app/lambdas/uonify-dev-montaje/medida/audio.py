"""Puertas de audio del criterio del montaje (F2, I1a, I1a-bis e I1a-ter). Las usa medida/criterio.py en la
herramienta de medida, sin red; nunca entran en la imagen del motor. Miden el PCM puesto en su sitio por el pts
(sondas.pcm) frente a los cortes del vídeo por el tinte (criterio.medir_video). Umbrales con el visto de
revision-videos (artifacts/montaje-lambda-20261118/veredictos/F2-audio-gates-revision-videos.json; en I1a-ter, sus
«bajas_i1a_ter»). Son de la red sintética de F2, con tonos conocidos: en el cliente (F6) no se portan igual.
Con tonos (A2; C0 sin cortes):
- AU-1 I por encima de −60 LUFS; AU-2 pico verdadero finito; AU-3 el eficaz de cada clip, en cada canal, igual al
  de su tono ±1 LU (lejos de los cortes); AU-5 el orden de los clips por la frecuencia de su tono (±2 %).
- AU-4 sincronía A/V en cada corte: el corte del audio (donde su eficaz cruza la media de los dos tramos) frente al
  del vídeo (donde cambia el tinte), 1 fotograma más 2 ms de resolución como mucho, sobre el valor sin redondear
  (I1a-ter, como AU-9: el dato va a 0,1 ms). No se aprieta más: el piso real es el paquete AAC (1024 muestras,
  unos 21 ms).
- AU-7 sin huecos ni ráfagas, solo por el eficaz (I1a-bis, ronda 3): en cada canal, ventanas de 2 ms cada 1 ms, de
  25 ms antes del primer corte (el del audio o el del vídeo) a 25 ms después del otro. El techo (3 dB sobre el tono
  más fuerte de los dos) vale siempre. El suelo (10 dB bajo el más flojo) se suspende solo dentro de un valle único,
  monótono y cerrado (valle()) con el eficaz bajo el suelo BAJO_SUELO_MS como mucho: el tramo de ventanas bajo el
  suelo, (índice de la última − índice de la primera + 1) × PASO_ENV. «Monótono» se mira sobre los niveles
  recortados al suelo, max(nivel, suelo) (I1a-ter): el orden de las ventanas bajo el suelo, que es el ruido del AAC
  (30-45 dB por debajo), no cuenta. Manda ese tiempo, no el largo de la rampa, que en F2 no se mide; si se hace
  puerta en F5/F6, será con la envolvente de cada tono por mínimos cuadrados sobre portadoras conocidas y un
  oráculo acordado antes, y sus 5 ms serán el tramo entero del fundido, no 5 ms por lado.
- AU-8 sin clics de escalón ni de impulso: en la ventana de AU-7, el mayor salto entre dos muestras seguidas de cada
  canal, como mucho 2 veces el salto propio del tono más fuerte de los dos (A·2π·f/48 000; la referencia da
  1,15-1,19).
- AU-9 deriva A/V: cada clip, a su ritmo (la frecuencia fina de su tono frente a la del catálogo, en L y en R: manda
  el canal que más deriva); lo que deriva en todo el clip (un corte no lo ve) y, al final del fichero, en cada
  canal, el desfase del último corte más lo que deriva ese canal en el último clip, y manda el peor de los dos
  (I1a-ter). Las dos cosas, 1 fotograma exacto como mucho (más MARGEN_DERIVA, que es 0: mide una tasa, no un evento
  cuantizado por el paquete AAC como AU-4), sobre el valor sin redondear. Las ppm, los ms y el final de cada canal
  y la recta del primer corte al último van también a los datos.
Sin tonos, AU-6 (A1, la pista muda de F0.5): I = −70 LUFS y pico de −80 dBFS o menos (el AAC mudo decodifica con
ruido de unos −90 dBFS: exigir −inf daría falsos FALLA).
"""
import math
import os
import sys

AQUI = os.path.dirname(os.path.abspath(__file__))
if AQUI not in sys.path:  # con -I, medida/ no está en sys.path
    sys.path.insert(0, AQUI)

import casos  # noqa: E402
import sondas  # noqa: E402

HZ = 48000
LUFS_MINIMO, NIVEL_LU, RESOLUCION_AV, HZ_RELATIVO = -60.0, 1.0, 0.002, 0.02
VENTANA_ENV, PASO_ENV, RADIO_ENV, HUECO_DB, RAFAGA_DB = 0.002, 0.001, 0.025, 10.0, 3.0  # AU-7
VALLE_DB, MONOTONO_DB = 1.0, 0.5  # AU-7: el valle (a más de 1 dB bajo el tono más flojo) y el rizado de las ventanas
BAJO_SUELO_MS = 5.0  # AU-7: el eficaz bajo el suelo, como mucho, en ms (revision-videos: 5, no 3)
CLIC_RELACION = 2.0  # AU-8
MARGEN_DERIVA = 0.0  # AU-9: segundos sobre 1 fotograma (revision-videos: 1 fotograma exacto, sin los 2 ms de AU-4)
SILENCIO_LUFS, SILENCIO_PICO = -69.95, -80.0  # AU-6
EPSILON = 1e-6  # el borde de cada umbral cuenta como dentro
NOMBRES = {
    'AU-1': 'Sonoridad integrada por encima de −60 LUFS', 'AU-2': 'Pico verdadero finito',
    'AU-3': 'Nivel de cada clip igual al de su tono (±1 LU)',
    'AU-4': 'Sincronía A/V de 1 fotograma y 2 ms o menos (en cada corte)', 'AU-5': 'Orden de los clips por su tono',
    'AU-6': 'Silencio de la pista muda (−70 LUFS y pico de −80 dBFS o menos)',
    'AU-7': f'Sin huecos ni ráfagas en los cortes (bajo el suelo {BAJO_SUELO_MS:g} ms como mucho)',
    'AU-8': 'Sin clics de escalón ni de impulso en los cortes',
    'AU-9': 'Deriva A/V de 1 fotograma o menos (en cada clip y al final)'}


# Funciones puras (tests/test_criterio*.py las prueban con señales hechas en Python).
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


def frecuencia_fina(muestras, desde, hasta, hz=HZ):
    """Hz de muestras[desde:hasta] por sus pasos por cero hacia arriba, interpolados entre dos muestras (AU-9: unas
    décimas de ppm en 7 s); None con menos de dos."""
    cruces = [i + a / (a - b) for i, (a, b) in enumerate(zip(muestras[desde:hasta - 1], muestras[desde + 1:hasta]),
                                                          desde) if a < 0 <= b]
    return round((len(cruces) - 1) * hz / (cruces[-1] - cruces[0]), 4) if len(cruces) > 1 else None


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


def serie(muestras, desde, hasta, hz=HZ):
    """dBFS del eficaz en ventanas de 2 ms, cada 1 ms, de desde a hasta (segundos); None si se sale del audio."""
    n, paso, i0, i1 = round(VENTANA_ENV * hz), round(PASO_ENV * hz), round(desde * hz), round(hasta * hz)
    if i0 < 0 or i1 > len(muestras) or i1 - i0 < n:
        return None
    return [nivel_db(muestras, i, i + n) for i in range(i0, i1 - n + 1, paso)]


def salto(muestras, desde, hasta, hz=HZ):
    """El mayor salto entre dos muestras seguidas de desde a hasta (segundos); None si se sale del audio."""
    i0, i1 = round(desde * hz), round(hasta * hz)
    if i0 < 0 or i1 > len(muestras) or i1 - i0 < 2:
        return None
    tramo = muestras[i0:i1]
    return max(abs(b - a) for a, b in zip(tramo, tramo[1:]))


def salto_tono(pareja, hz=HZ):
    """El salto propio del tono más fuerte de la pareja de tramos: el mayor A·2π·f/hz (A en muestras de 16 bits)."""
    return max(32768 * 10 ** (t[4] / 20) * 2 * math.pi * t[3] / hz for t in pareja)


def valle(niveles, piso, debil):
    """El valle del eficaz de un canal en un corte (AU-7). None si ningún nivel baja del suelo (piso). Si baja, el
    valle que lo contiene (las ventanas seguidas a más de 1 dB por debajo del tono más flojo, debil) con: 'ventanas';
    'bajoMs', el tramo de ventanas bajo el suelo, de la primera a la última: (última − primera + 1) × PASO_ENV, en
    ms; 'unico', si todo lo que baja del suelo cae en ese valle; 'monotono', si baja hasta su fondo y luego sube (0,5
    dB de margen por el rizado de las ventanas), sobre los niveles recortados al suelo, max(nivel, piso): el orden de
    las ventanas bajo el suelo (el ruido del AAC) no cuenta; y 'cerrado', si vuelve a la banda dentro de la ventana
    de AU-7."""
    bajo = [i for i, v in enumerate(niveles) if v < piso - EPSILON]
    if not bajo:
        return None
    a, b = bajo[0], bajo[-1]
    tramo = round((b - a + 1) * PASO_ENV * 1000, 3)
    unico = all(niveles[i] < debil - VALLE_DB for i in range(a, b + 1))
    while a > 0 and niveles[a - 1] < debil - VALLE_DB:
        a -= 1
    while b + 1 < len(niveles) and niveles[b + 1] < debil - VALLE_DB:
        b += 1
    recortados = [max(v, piso) for v in niveles]
    fondo = min(range(a, b + 1), key=recortados.__getitem__)
    monotono = all(recortados[i + 1] <= recortados[i] + MONOTONO_DB for i in range(a, fondo)) and all(
        recortados[i + 1] >= recortados[i] - MONOTONO_DB for i in range(fondo, b))
    return {'ventanas': b - a + 1, 'bajoMs': tramo, 'unico': unico, 'monotono': monotono,
            'cerrado': a > 0 and b + 1 < len(niveles)}


def banda(niveles, esperado):
    """AU-7 en un canal de un corte: (¿bien?, resumen con min, max y valle). El techo vale siempre. El suelo, salvo
    dentro de un valle único, monótono y cerrado con el eficaz bajo el suelo BAJO_SUELO_MS como mucho."""
    if not niveles:
        return False, None
    piso, techo = min(esperado) - HUECO_DB, max(esperado) + RAFAGA_DB
    v = valle(niveles, piso, min(esperado))
    bien = max(niveles) <= techo + EPSILON and (v is None or (
        v['unico'] and v['monotono'] and v['cerrado'] and v['bajoMs'] <= BAJO_SUELO_MS + EPSILON))
    return bien, {'min': round(min(niveles), 2), 'max': round(max(niveles), 2), 'valle': v}


def junto_al_corte(izquierda, derecha, corte, previsto, pareja):
    """La ventana de AU-7 y AU-8 en un corte: de 25 ms antes del corte del audio (si se ve) o del vídeo previsto, el
    primero, a 25 ms después del otro. En cada canal, sus niveles (AU-7) y su mayor salto (AU-8), con el eficaz
    esperado de los dos tonos (pareja) y el salto propio del más fuerte."""
    centro = previsto if corte is None else corte
    desde, hasta = min(centro, previsto) - RADIO_ENV, max(centro, previsto) + RADIO_ENV
    return {'desde': round(desde, 4), 'hasta': round(hasta, 4),
            'esperado': [round(casos.eficaz(t[4]), 2) for t in pareja], 'saltoTono': salto_tono(pareja),
            'niveles': {'L': serie(izquierda, desde, hasta), 'R': serie(derecha, desde, hasta)},
            'saltos': {'L': salto(izquierda, desde, hasta), 'R': salto(derecha, desde, hasta)}}


def medir(caso, e, mp4, s=sondas):
    """Las medidas de audio del MP4: niveles y frecuencias (la de AU-5 y la fina de AU-9, en L y en R) de cada tramo,
    el corte del audio y la ventana de AU-7 y AU-8 en cada corte. None si no hay audio que decodificar."""
    canales = s.pcm(mp4)
    if canales is None:
        return None
    izquierda, derecha = canales
    salida = {'muestras': len(izquierda), 'niveles': [], 'frecuencias': [], 'cortes': [], 'ventanas': []}
    tramos_ = casos.tramos_de_audio(caso)
    for nombre, desde, hasta, hz, dbfs in tramos_:
        a, b = int(desde * HZ), int(hasta * HZ)
        salida['niveles'].append({'nombre': nombre, 'esperado': round(casos.eficaz(dbfs), 2),
                                  'L': round(nivel_db(izquierda, a, b), 2), 'R': round(nivel_db(derecha, a, b), 2)})
        salida['frecuencias'].append({'nombre': nombre, 'esperado': hz, 'L': round(frecuencia(izquierda, a, b), 1),
                                      'fina': {'L': frecuencia_fina(izquierda, a, b),
                                               'R': frecuencia_fina(derecha, a, b)}})
    if e['cortes'] and tramos_:
        ritmo = casos.fps(caso)
        mezcla = [(a + b) // 2 for a, b in zip(izquierda, derecha)]
        for k, (_, primero) in enumerate(e['cortes']):
            corte = corte_audio(mezcla, primero / ritmo)
            salida['cortes'].append(corte)
            if k + 1 < len(tramos_):
                salida['ventanas'].append(junto_al_corte(izquierda, derecha, corte, primero / ritmo, tramos_[k:k + 2]))
    return salida


def deriva_cruda(m, e):
    """AU-9 sin redondear: la puerta compara esto (un valor por debajo de 1 fotograma no falla por el redondeo del
    dato a 0,1 ms). Cada clip, a su ritmo en cada canal: x = Hz de su tono (el del caso más cercano a lo medido: un
    clip cambiado de sitio no es una deriva) / Hz medidos − 1, y lo que deriva en todo el clip, que un corte no ve, en
    ms. En cada clip manda el canal que más deriva (el peor |x|). Al final del fichero, en cada canal (fin), el
    desfase del último corte más lo que deriva ese canal en el último clip, y finMs, el peor de los dos (I1a-ter: si
    L y R derivan en sentidos opuestos, el canal que no manda en el clip puede acabar más lejos); y la recta del
    primer corte al último (rectaMs). None si falta el corte del audio o del vídeo de algún corte, o la frecuencia
    fina de algún clip en algún canal."""
    sonido, video = m.get('audio') or {}, (m.get('video') or {}).get('cortes') or []
    desfases = [None if a is None or v is None else a - v for a, v in zip(sonido.get('cortes') or [], video)]
    tramos_ = casos.tramos_de_audio(e['caso'])
    finas = [f.get('fina') if isinstance(f.get('fina'), dict) else {} for f in sonido.get('frecuencias') or []]
    if not e['cortes'] or len(desfases) != len(e['cortes']) or None in desfases or len(finas) != len(tramos_) \
            or not all(x.get(c) for x in finas for c in 'LR'):
        return None
    canales = {c: [] for c in 'LR'}  # (x, ms) de cada clip
    for fina, (_, desde, hasta, _, _) in zip(finas, tramos_):
        for c in 'LR':
            x = min((t[3] for t in tramos_), key=lambda hz: abs(hz - fina[c])) / fina[c] - 1
            canales[c].append((x, x * (hasta - desde + 2 * casos.BORDE) * 1000))
    manda = [max(par, key=lambda y: abs(y[0])) for par in zip(canales['L'], canales['R'])]
    (t0, d0), (t1, d1) = (video[0], desfases[0]), (video[-1], desfases[-1])
    fin = {c: d1 * 1000 + canales[c][-1][1] for c in 'LR'}
    return {'canales': canales, 'manda': manda, 'fin': fin, 'finMs': max(fin.values(), key=abs),
            'rectaMs': (d1 + (d1 - d0) / (t1 - t0) * (e['segundos'] - t1)) * 1000 if t1 > t0 else None}


def deriva(m, e):
    """AU-9 como dato (ppm enteras y ms a 0,1): las ppm y los ms del canal que manda en cada clip (ppm, clipMs), el
    final del peor canal (finMs), la recta de los cortes (rectaMs, lo que medía AU-9 antes de la ronda 2) y las ppm,
    los ms y el final de cada canal (canales). None si falta algo (deriva_cruda)."""
    d = deriva_cruda(m, e)
    if d is None:
        return None

    def ms(x):
        return None if x is None else round(x, 1) + 0.0  # + 0.0: nunca −0.0

    def clips(pares):
        return {'ppm': [round(x * 1e6) for x, _ in pares], 'clipMs': [ms(y) for _, y in pares]}
    return {**clips(d['manda']), 'finMs': ms(d['finMs']), 'rectaMs': ms(d['rectaMs']),
            'canales': {c: {**clips(d['canales'][c]), 'finMs': ms(d['fin'][c])} for c in 'LR'}}


def juzgar(e, m, pon, integrada, pico, ritmo):
    """AU-1…AU-9 con las medidas m; pon(ident, bien, medido, motivo) apunta cada una (None: NO_APLICA)."""
    audio = m.get('audio') or {}
    con_tonos, falta = e['audio'] in ('tono', 'tonos'), '' if audio else 'sin audio que medir'
    if not con_tonos:
        for ident in ('AU-1', 'AU-2', 'AU-3', 'AU-4', 'AU-5'):
            pon(ident, None, None, 'el caso no lleva tonos')
    else:
        pon('AU-1', isinstance(integrada, float) and integrada > LUFS_MINIMO, integrada)
        pon('AU-2', sondas.finito(pico), pico)
        niveles = audio.get('niveles') or []
        pon('AU-3', bool(niveles) and all(abs(n[c] - n['esperado']) <= NIVEL_LU + EPSILON for n in niveles for c in 'LR'),
            niveles, falta)
        if not e['cortes']:
            pon('AU-4', None, None, 'sin cortes')
        else:
            video = (m.get('video') or {}).get('cortes') or []
            crudos = [None if x is None or y is None else x - y for x, y in zip(audio.get('cortes') or [], video)]
            pon('AU-4', len(crudos) == len(e['cortes']) and all(  # sin redondear; el dato, a 0,1 ms
                d is not None and abs(d) <= 1 / ritmo + RESOLUCION_AV + EPSILON for d in crudos),
                [None if d is None else round(d, 4) for d in crudos])
        frecuencias = audio.get('frecuencias') or []
        pon('AU-5', bool(frecuencias) and all(abs(f['L'] - f['esperado']) <= HZ_RELATIVO * f['esperado'] + EPSILON
                                              for f in frecuencias), frecuencias)
    if e['audio'] == 'silencio':
        pon('AU-6', isinstance(integrada, float) and integrada <= SILENCIO_LUFS and isinstance(pico, float)
            and pico <= SILENCIO_PICO + EPSILON, {'I': integrada, 'pico': pico})
    else:
        pon('AU-6', None, None, 'el caso no espera una pista muda')
    if not con_tonos or not e['cortes']:
        for ident in ('AU-7', 'AU-8', 'AU-9'):
            pon(ident, None, None, 'sin cortes' if con_tonos else 'el caso no lleva tonos')
        return
    juzgar_cortes(e, m, pon, audio, falta, ritmo)


def juzgar_cortes(e, m, pon, audio, falta, ritmo):
    """AU-7, AU-8 y AU-9: lo que pasa en los cortes y la deriva."""
    ventanas = audio.get('ventanas') or []
    todas = len(ventanas) == len(e['cortes'])
    bandas = [{c: banda(x['niveles'][c], x['esperado']) for c in 'LR'} for x in ventanas]
    pon('AU-7', todas and all(b[c][0] for b in bandas for c in 'LR'),
        [{'desde': x['desde'], 'hasta': x['hasta'], 'esperado': x['esperado'], **{c: b[c][1] for c in 'LR'}}
         for x, b in zip(ventanas, bandas)], falta)
    relaciones = [{c: None if x['saltos'][c] is None or not x['saltoTono'] else x['saltos'][c] / x['saltoTono']
                   for c in 'LR'} for x in ventanas]
    pon('AU-8', todas and all(r[c] is not None and r[c] <= CLIC_RELACION + EPSILON for r in relaciones for c in 'LR'),
        [{'desde': x['desde'], 'hasta': x['hasta'], 'saltoTono': round(x['saltoTono'], 1),
          **{c: None if r[c] is None else round(r[c], 2) for c in 'LR'}} for x, r in zip(ventanas, relaciones)], falta)
    crudo, tope = deriva_cruda(m, e), (1 / ritmo + MARGEN_DERIVA) * 1000 + EPSILON
    pon('AU-9', crudo is not None and abs(crudo['finMs']) <= tope and all(abs(y) <= tope for _, y in crudo['manda']),
        deriva(m, e), falta or ('' if crudo else 'sin el desfase de cada corte o sin la frecuencia fina de cada clip'))
