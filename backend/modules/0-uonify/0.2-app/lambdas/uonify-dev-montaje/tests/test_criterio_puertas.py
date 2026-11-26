"""Pruebas de I1a-bis (F2) sobre medida/criterio.py y medida/audio.py, sin ffmpeg: las puertas nuevas o cambiadas con
el visto de revision-videos (artifacts/montaje-lambda-20261118/veredictos/F2-audio-gates-revision-videos.json).
- AU-7, solo por el eficaz (ronda 3: el largo de la rampa no se mide en F2). El techo vale siempre; el suelo se
  suspende solo en un valle único, monótono y cerrado con el eficaz bajo el suelo 5 ms como mucho (el tramo de
  ventanas bajo el suelo, de la primera a la última). Pasan microfundidos lineales de 6 y 12 ms en total, un hueco
  seco de 4 ms y un fundido cruzado equipotente de 15 ms; fallan una rampa lineal a cero de 24 ms en total entre dos
  tonos del mismo nivel (7 ms bajo el suelo), un hueco seco de 8 ms, dos baches separados, un valle no monótono, uno
  sin cerrar y una ráfaga. Entre los tonos de A2, 6 dB aparte, esa rampa de 24 ms se queda en 5 ms justos: en el
  borde, pasa (con el AAC de la herramienta da 6 y falla por una sola ventana; la autoprueba usa una de 30 ms, con
  margen). Y en banda() (ronda 4), tres bordes: el techo vale también con un valle válido; «único» se mide por el
  valle y no por el suelo (un rizado de 0,3 dB en el suelo pasa); y «cerrado», por el valle extendido.
- AU-8: clics de escalón, de impulso y un hueco de 1 ms, con un salto de más de 2 veces el del tono más fuerte.
- AU-9: la deriva A/V (ronda 2: antes era la recta de los dos cortes), 1 fotograma exacto como mucho (ronda 3, sin
  los 2 ms de AU-4 y sin redondear) en cada clip, por la frecuencia de su tono en L y en R (manda el canal que más
  deriva; los dos, a los datos), y al final; dos desfases distintos sin deriva pasan.
- CI-1 (la familia MP4; un MOV no), CI-6 (avc1, High, 4.1) y CI-8 (el tinte esperado a cada lado del corte).
- CI-12: la lista nueva, y el veredicto, el recibo y el resumen con la clave del tag y la regla, nunca su valor; el
  motor y su versión, en el aviso de entrega, que no cambia el veredicto.
Cada defecto falla justo en su puerta. La autoprueba (medida/autoprueba.py) hace lo mismo con ffmpeg de verdad.
"""
import array
import json
import math
import sys
import unittest
from unittest import mock

from apoyo import AQUI

if str(AQUI / 'medida') not in sys.path:
    sys.path.insert(0, str(AQUI / 'medida'))
import audio  # noqa: E402
import casos  # noqa: E402
import criterio  # noqa: E402
import veredicto  # noqa: E402
from test_criterio import SondasFalsas, buenas, fallan, tono  # noqa: E402
from test_criterio_cortes import medir  # noqa: E402


def coseno(hz, dbfs, segundos):
    amplitud = 32768 * 10 ** (dbfs / 20)
    return array.array('h', (round(amplitud * math.cos(2 * math.pi * hz * n / 48000))
                             for n in range(int(segundos * 48000))))


class Sondas(SondasFalsas):
    """Un montaje de A2 con el audio de cada clip cambiado por cambiar(k, muestras)."""

    def __init__(self, cambiar):
        super().__init__()
        sonido = array.array('h')
        for k, clip in enumerate(casos.CLIPS_3X8):
            sonido += cambiar(k, tono(clip['hz'], clip['dbfs'], 8))
        self.sonido = sonido


def fundido(ms):
    """Rampas lineales de ms en los dos cortes: de salida al final de los clips 1 y 2 y de entrada al principio de
    los 2 y 3 (un microfundido de 2·ms en total)."""
    n = round(ms * 48)

    def cambiar(k, muestras):
        muestras = array.array('h', muestras)
        for i in range(n):
            if k > 0:
                muestras[i] = round(muestras[i] * i / n)
            if k < 2:
                muestras[-1 - i] = round(muestras[-1 - i] * i / n)
        return muestras
    return cambiar


def bache(muestras, centro, cero=96, rampa=48):
    """Un bache suave a cero alrededor de la muestra centro: rampa lineal de rampa muestras, cero muestras a 0 y otra
    rampa de vuelta."""
    muestras = array.array('h', muestras)
    for i in range(max(0, centro - cero // 2 - rampa), min(len(muestras), centro + cero // 2 + rampa + 1)):
        muestras[i] = round(muestras[i] * min(1.0, max(0.0, (abs(i - centro) - cero / 2) / rampa)))
    return muestras


def baches(k, muestras):
    """Un bache 10 ms antes de cada corte y otro 10 ms después: separados por el tono, a su nivel."""
    if k > 0:
        muestras = bache(muestras, 480)
    return bache(muestras, len(muestras) - 480) if k < 2 else muestras


def corte(cambiar=None, hueco=0, niveles=(-18.0, -24.0)):
    """Medio segundo de 440 Hz y medio de 660 Hz (los del corte 1 de A2, con los dBFS de niveles; ciclos enteros: un
    corte limpio en 0,5 s), con las rampas de cambiar (la de salida en el 1 y la de entrada en el 2) y hueco muestras
    de silencio en medio."""
    a, b = tono(440, niveles[0], 0.5), tono(660, niveles[1], 0.5)
    return (cambiar(0, a) if cambiar else a) + array.array('h', [0] * hueco) + (cambiar(2, b) if cambiar else b)


def cruzado(ms):
    """Un fundido cruzado equipotente de ms centrado en 0,5 s: 440 Hz a −18 dBFS por cos y 660 Hz a −24 por sin."""
    a, b, mitad = 32768 * 10 ** (-18 / 20), 32768 * 10 ** (-24 / 20), ms / 2000
    salida = array.array('h')
    for n in range(48000):
        t = n / 48000
        x = min(1.0, max(0.0, (t - 0.5 + mitad) / (2 * mitad)))
        salida.append(round(a * math.sin(2 * math.pi * 440 * t) * math.cos(math.pi / 2 * x)
                            + b * math.sin(2 * math.pi * 660 * t) * math.sin(math.pi / 2 * x)))
    return salida


def au7(senal, niveles=(-18.0, -24.0)):
    """AU-7 de un canal en el corte de 0,5 s (de 25 ms antes a 25 ms después): (¿bien?, resumen), como banda()."""
    return audio.banda(audio.serie(senal, 0.475, 0.525), [round(casos.eficaz(x), 2) for x in niveles])


def al_empezar(nuevo):
    """Los clips 2 y 3 con su principio cambiado por nuevo(k, muestras)."""
    return lambda k, muestras: muestras if k == 0 else nuevo(k, muestras)


def medido(v, ident):
    return next(x for x in v['ci'] if x['id'] == ident)['medido']


class BajoElSuelo(unittest.TestCase):
    def test_el_tramo_exacto_de_un_hueco_seco(self):
        # Un hueco de n muestras en el corte: caen enteras en él n/48 − 1 ventanas de 96 muestras (cada 48); las que
        # lo pisan a medias llevan 48 muestras de tono y quedan muy por encima del suelo. bajoMs: última − primera + 1
        # (en ms).
        for muestras, ms, pasa in ((192, 3.0, True), (288, 5.0, True), (336, 6.0, False), (384, 7.0, False)):
            for senal in (corte(hueco=muestras), array.array('h', (-v for v in corte(hueco=muestras)))):
                bien, resumen = au7(senal)
                self.assertEqual((resumen['valle']['bajoMs'], bien), (ms, pasa), ('un hueco seco', muestras))
        x = audio.valle([-27.0] * 10 + [-50.0] * 4 + [-27.0] * 10, -37.01, -27.01)
        self.assertEqual((x['ventanas'], x['bajoMs']), (4, 4.0), '4 ventanas bajo el suelo: 4 ms')

    def test_rampas_y_fundidos(self):
        for cambiar, ms, motivo in ((fundido(3), 1.0, 'lineal de 6 ms en total (3 + 3)'),
                                    (fundido(6), 2.0, 'lineal de 12 ms en total (6 + 6)')):
            bien, resumen = au7(corte(cambiar))
            self.assertEqual((bien, resumen['valle']['bajoMs']), (True, ms), motivo)
        iguales = (-24.0, -24.0)
        bien, resumen = au7(corte(fundido(12), niveles=iguales), iguales)
        self.assertEqual((bien, resumen['valle']['bajoMs']), (False, 7.0),
                         'rampa lineal a cero de 24 ms en total (12 + 12) entre dos tonos del mismo nivel')
        bien, resumen = au7(corte(fundido(12)))
        self.assertEqual((bien, resumen['valle']['bajoMs']), (True, 5.0),
                         'la misma rampa entre los tonos de A2, 6 dB aparte: 5 ms justos, en el borde')
        bien, resumen = au7(cruzado(15))
        self.assertEqual((bien, resumen['valle'], resumen['min'] > -30), (True, None, True),
                         'un fundido cruzado equipotente de 15 ms no hace hueco')

    def test_valles_que_no_valen(self):
        a, b = tono(440, -18.0, 0.5), tono(660, -24.0, 0.5)
        bien, resumen = au7(baches(0, a) + baches(2, b))
        self.assertEqual((bien, resumen['valle']['unico']), (False, False), 'dos baches bajo el suelo separados')
        bien, resumen = au7(baches(0, a) + b)
        self.assertEqual((bien, resumen['valle']['bajoMs']), (True, 1.0), 'uno solo, corto, pasa')
        esperado = [-21.01, -27.01]
        # Con los márgenes de hoy, un valle partido en dos tampoco es monótono o su tramo pasa de 5 ms; «único» se
        # exige aparte: con un margen de monótono de 30 dB, lo para él solo.
        partido = [-27.0] * 10 + [-50.0, -27.0, -50.0] + [-27.0] * 10
        with mock.patch.object(audio, 'MONOTONO_DB', 30.0):
            bien, resumen = audio.banda(partido, esperado)
        self.assertEqual((bien, resumen['valle']), (False, {'ventanas': 3, 'bajoMs': 3.0, 'unico': False,
                                                            'monotono': True, 'cerrado': True}))
        for niveles, clave, motivo in (([-27.0] * 5 + [-50.0, -35.0, -50.0] + [-27.0] * 5, 'monotono', 'baja y sube'),
                                       ([-50.0] + [-27.0] * 5, 'cerrado', 'no se ve volver a la banda')):
            bien, resumen = audio.banda(niveles, esperado)
            self.assertEqual((bien, resumen['valle'][clave], resumen['valle']['bajoMs'] <= 5), (False, False, True),
                             motivo)
            if clave == 'monotono':  # y solo por «monótono»: único, cerrado y 3 ms bajo el suelo
                self.assertEqual(resumen['valle'], {'ventanas': 3, 'bajoMs': 3.0, 'unico': True, 'monotono': False,
                                                    'cerrado': True}, motivo)
        rafaga = corte()
        rafaga[24000:24096] = array.array('h', (v * 10 for v in rafaga[24000:24096]))
        self.assertFalse(au7(rafaga)[0], 'una ráfaga de +20 dB en 2 ms, sobre el techo')
        techo = max(esperado) + audio.RAFAGA_DB
        self.assertTrue(audio.banda([-27.0] * 5 + [techo] + [-27.0] * 5, esperado)[0], 'el borde del techo, dentro')
        self.assertFalse(audio.banda([-27.0] * 5 + [techo + 0.01] + [-27.0] * 5, esperado)[0])

    def test_au7_en_el_criterio(self):
        for cambiar, motivo in ((fundido(3), '6 ms en total'), (fundido(6), '12 ms en total')):
            v = criterio.veredicto('A2', medir(Sondas(cambiar)))
            self.assertEqual(v['fallan'], [], motivo)
            self.assertTrue(all(sorted(x[c]) == ['max', 'min', 'valle'] and (
                x[c]['valle'] is None or x[c]['valle']['bajoMs'] <= 5)
                for x in medido(v, 'AU-7') for c in 'LR'), motivo)
        for cambiar, motivo in ((fundido(16), 'rampa lineal de 32 ms entre los tonos de A2: 7 u 8 ms bajo el suelo'),
                                (baches, 'dos baches separados en cada corte')):
            v = criterio.veredicto('A2', medir(Sondas(cambiar)))
            self.assertEqual(v['fallan'], ['AU-7'], motivo)
            self.assertTrue(all(x['L'] <= 1.5 for x in medido(v, 'AU-8')), 'una rampa no es un clic')

    def test_el_valle(self):
        piso, debil = -37.01, -27.01
        self.assertIsNone(audio.valle([-27.0] * 10 + [-30.0, -36.0] + [-27.0] * 10, piso, debil), 'sin bajar del suelo')
        x = audio.valle([-21.0] * 10 + [-25.0, -32.0, -45.0, -60.0, -40.0, -30.0] + [-27.0] * 10, piso, debil)
        self.assertEqual(x, {'ventanas': 5, 'bajoMs': 3.0, 'unico': True, 'monotono': True, 'cerrado': True},
                         'el valle, hasta 1 dB bajo el más flojo (−32 a −30); bajo el suelo, de −45 a −40')
        self.assertFalse(audio.valle([-27.0] * 5 + [-50.0] + [-27.0] * 5 + [-50.0] + [-27.0] * 5, piso, debil)['unico'])
        # Dos huecos unidos por una rampa suave que pasa por encima del tono más flojo: monótono y cerrado, pero no es
        # un valle único (y su tramo bajo el suelo, de un hueco al otro, pasa de 5 ms).
        rampa = [-27.0] * 5 + [float('-inf'), -21.0] + [-21.5 - 0.5 * i for i in range(33)] + [-27.0] * 10
        x = audio.valle(rampa, piso, debil)
        self.assertEqual((x['unico'], x['monotono'], x['cerrado'], x['bajoMs']), (False, True, True, 35.0))
        self.assertFalse(audio.banda(rampa, [-21.01, -27.01])[0])
        self.assertFalse(audio.valle([-27.0] * 5 + [-50.0, -35.0, -50.0] + [-27.0] * 5, piso, debil)['monotono'])
        self.assertEqual(audio.valle([-27.0] * 5 + [-50.0, -35.0, -50.0] + [-27.0] * 5, piso, debil),
                         {'ventanas': 3, 'bajoMs': 3.0, 'unico': True, 'monotono': False, 'cerrado': True},
                         'baja y sube: solo «monótono» (único, cerrado y 3 ms bajo el suelo)')
        self.assertFalse(audio.valle([-50.0] + [-27.0] * 5, piso, debil)['cerrado'])

    def test_tres_bordes_de_banda(self):
        # Ronda 4: cada uno mata un mutante que vivía en la ronda 3 (lente de código): el techo solo fuera de un valle
        # (techo-fuera-valle), «único» medido con el suelo (unico-suelo) y «cerrado» con el tramo bajo el suelo, sin
        # extender el valle (cerrado-pre).
        esperado = [-21.01, -27.01]
        techo = max(esperado) + audio.RAFAGA_DB
        for niveles, pasa, motivo in (
                ([-27.0] * 5 + [-50.0] + [-27.0] * 3 + [techo + 1] + [-27.0] * 5, False,
                 'el techo vale también con un valle válido (1 ventana bajo el suelo)'),
                ([-27.0] * 5 + [-37.2, -36.9, -37.3, -45.0, -37.5] + [-27.0] * 5, True,
                 'bajoMs 5 y único, con un rizado de 0,3 dB en el suelo (la ventana de −36,9 no baja de él)'),
                ([-30.0, -50.0] + [-27.0] * 5, False, 'el valle ya empieza en la primera ventana: no está cerrado')):
            with self.subTest(motivo):
                self.assertEqual(audio.banda(niveles, esperado)[0], pasa, motivo)


class Clics(unittest.TestCase):
    def test_escalon_impulso_y_hueco_de_1_ms(self):
        impulso = al_empezar(lambda k, m: array.array('h', [m[0] + 8192]) + m[1:])  # −12 dBFS en la primera muestra
        escalon = al_empezar(lambda k, m: coseno(casos.CLIPS_3X8[k]['hz'], casos.CLIPS_3X8[k]['dbfs'], 8))
        hueco = al_empezar(lambda k, m: array.array('h', [0] * 48) + m[48:])
        tarde = al_empezar(lambda k, m: m[:720] + array.array('h', [m[720] + 8192]) + m[721:])  # a 15 ms del corte
        for cambiar, minimo, motivo in ((escalon, 4, 'escalón: empiezan en su pico'), (impulso, 20, 'impulso'),
                                        (hueco, 5, 'hueco de 1 ms'), (tarde, 20, 'toda la ventana de AU-7')):
            v = criterio.veredicto('A2', medir(Sondas(cambiar)))
            self.assertEqual(v['fallan'], ['AU-8'], motivo)
            self.assertGreater(max(x['L'] for x in medido(v, 'AU-8')), minimo, motivo)
        v = criterio.veredicto('A2', medir(Sondas(lambda k, m: m)))
        self.assertEqual(([(x['L'], x['R']) for x in medido(v, 'AU-8')], v['fallan']), ([(1.0, 1.0)] * 2, []))

    def test_el_borde_de_2_veces_y_un_solo_canal(self):
        for relacion, pasa in ((2.0, True), (2.01, False)):
            m = buenas('A2')
            x = m['audio']['ventanas'][1]
            x['saltos']['R'] = relacion * x['saltoTono']
            self.assertEqual(fallan('A2', m), [] if pasa else ['AU-8'], relacion)
        for cambiar in (lambda m: m['audio']['ventanas'][0]['saltos'].update(L=None), lambda m: m.update(audio=None)):
            m = buenas('A2')
            cambiar(m)
            self.assertIn('AU-8', fallan('A2', m))


def con(cortes, lentos=(1, 1, 1), derecha=None):
    """Medidas buenas de A2 con el corte del audio en cortes y el audio de cada clip lentos veces más lento (su tono,
    más grave) en L y, si se da, derecha veces en R."""
    m = buenas('A2')
    m['audio']['cortes'] = cortes
    for f, lento, otro in zip(m['audio']['frecuencias'], lentos, derecha or lentos):
        f['fina'] = {'L': f['esperado'] / lento, 'R': f['esperado'] / otro}
    return m


class Deriva(unittest.TestCase):
    def test_la_de_cada_clip_y_la_del_final(self):
        for cortes, lentos, esperado, motivo in (
                ([8.0, 16.0227], (1, 1, 1), [], '0 y +22,7 ms sin deriva: al final quedan 22,7 (la recta daba 45,4)'),
                ([8.0205, 15.9795], (1, 1, 1), [], '+20,5 y −20,5 ms sin deriva (la recta daba −61,5)'),
                ([8.0, 16.0], (1, 1, 1.01), ['AU-9'], 'el clip 3, un 1 % más lento: 80 ms al final'),
                ([8.0, 16.0], (1.01, 1, 1), ['AU-9'], 'el clip 1, un 1 % más lento y resincronizado en el corte'),
                ([8.0, 16.0], (1 / 1.01, 1, 1), ['AU-9'], 'el clip 1, un 1 % más rápido: −79 ms, deriva negativa'),
                ([8.0, 16.03], (1, 1, 1 + 0.0136 / 8), ['AU-9'], '30 ms en el corte 2 y 13,6 en el clip 3: 43,6 ms'),
                ([8.0, 16.0], (1, 1 + 0.0436 / 8, 1), ['AU-9'], '43,6 ms dentro del clip 2'),
                ([8.0436, 16.0436], (1, 1, 1), ['AU-9'], 'el mismo desfase en los dos cortes: AU-4 lo admite, AU-9 no'),
                ([8.0438, 16.0438], (1, 1, 1), ['AU-4', 'AU-9'], 'y 0,2 ms más')):
            self.assertEqual(fallan('A2', con(cortes, lentos)), esperado, motivo)
        m = con([8.0, 16.0])
        for f, hz in zip(m['audio']['frecuencias'], (440.0, 990.0, 660.0)):
            f.update(L=hz, fina=dict.fromkeys('LR', hz))
        self.assertEqual(fallan('A2', m), ['AU-5'], 'un clip cambiado de sitio no es una deriva')
        for fina in (None, {'L': None, 'R': 660.0}, {'L': 660.0, 'R': None}):
            m = con([8.0, 16.0])
            m['audio']['frecuencias'][1]['fina'] = fina
            au9 = next(x for x in criterio.veredicto('A2', m)['ci'] if x['id'] == 'AU-9')
            self.assertEqual((au9['estado'], au9['medido']), ('FALLA', None),
                             ('sin la frecuencia fina de un clip en un canal', fina))
        for hz in (438.684, 658.0259, 987.0389):  # el 0,3 %: la de AU-5 (cruces, de 0,1 en 0,1 Hz) no basta
            self.assertAlmostEqual(audio.frecuencia_fina(tono(hz, -24.0, 2), 0, 96000), hz, delta=0.002, msg=hz)
        self.assertIsNone(audio.frecuencia_fina(array.array('h', [0] * 4800), 0, 4800), 'sin pasos por cero')

    def test_un_fotograma_exacto_sin_redondear(self):
        # 1/24 s son 41,667 ms. Con 41,66 y con 41,67 el dato dice 41,7: la puerta mira el valor sin redondear.
        for cortes, lentos, esperado, motivo in (
                ([8.0, 16.04166], (1, 1, 1), [], '41,66 ms al final: por debajo de 1 fotograma'),
                ([8.0, 16.04167], (1, 1, 1), ['AU-9'], '41,67 ms al final: por encima'),
                ([8.0, 16.0], (1, 1 + 0.04166 / 8, 1), [], '41,66 ms dentro del clip 2'),
                ([8.0, 16.0], (1, 1 + 0.04167 / 8, 1), ['AU-9'], '41,67 ms dentro del clip 2')):
            v = criterio.veredicto('A2', con(cortes, lentos))
            d = v['datos']['derivaAV']
            self.assertEqual((v['fallan'], max(d['finMs'], *d['clipMs'])), (esperado, 41.7), motivo)
        v = criterio.veredicto('A2', con([8.01416, 16.02832], (1.00177,) * 3))
        d = v['datos']['derivaAV']
        self.assertEqual((v['fallan'], d['clipMs'], d['finMs']), (['AU-9'], [14.2] * 3, 42.5),
                         'deriva uniforme del 0,177 %: 14,2 y 28,3 ms en los cortes (AU-4 pasa) y 42,5 al final')

    def test_manda_el_canal_que_mas_deriva(self):
        for lentos, derecha, canal in (((1, 1, 1), (1, 1, 1.01), 'R'), ((1, 1, 1.01), (1, 1, 1), 'L')):
            v = criterio.veredicto('A2', con([8.0, 16.0], lentos, derecha))
            d = v['datos']['derivaAV']
            self.assertEqual(v['fallan'], ['AU-9'], ('el clip 3, un 1 % más lento solo en', canal))
            self.assertEqual((d['ppm'], d['clipMs'], d['finMs']), ([0, 0, 10000], [0.0, 0.0, 80.0], 80.0), canal)
            self.assertEqual(d['canales'][canal], {'ppm': [0, 0, 10000], 'clipMs': [0.0, 0.0, 80.0], 'finMs': 80.0})
            self.assertEqual(d['canales']['L' if canal == 'R' else 'R'],
                             {'ppm': [0, 0, 0], 'clipMs': [0.0] * 3, 'finMs': 0.0})
        v = criterio.veredicto('A2', con([8.0, 16.0], (1.004, 1, 1), (0.994, 1, 1)))
        self.assertEqual((v['fallan'], v['datos']['derivaAV']['ppm'][0], v['datos']['derivaAV']['clipMs'][0]),
                         (['AU-9'], -6000, -48.0), 'el clip 1: L, +32 ms (pasaría); R, −48: manda R, el peor |ppm|')

    def test_medir_ve_la_deriva_dentro_de_un_clip(self):
        def fundido_final(muestras):  # 3 ms de fundido de salida: el clip acaba en 0, sin clic
            for i in range(144):
                muestras[-1 - i] = round(muestras[-1 - i] * i / 144)
            return muestras
        for k, cambiar, ms in ((2, lambda k, m: tono(990 / 1.01, -30.0, 8) if k == 2 else m, 80.0),
                               (0, lambda k, m: fundido_final(tono(440 / 1.01, -18.0, 8)) if k == 0 else m, 80.0),
                               (0, lambda k, m: fundido_final(tono(440 * 1.01, -18.0, 8)) if k == 0 else m, -79.2)):
            v = criterio.veredicto('A2', medir(Sondas(cambiar)))
            d = v['datos']['derivaAV']
            self.assertEqual(v['fallan'], ['AU-9'], d)
            self.assertAlmostEqual(d['clipMs'][k], ms, delta=0.5, msg='el 1 % de 8 s, más lento o más rápido')
            self.assertEqual(d['canales']['L'], d['canales']['R'])
            self.assertLess(abs(d['rectaMs']), 5, 'la recta de los cortes no lo ve: los cortes van en su sitio')
        izquierda = Sondas(lambda k, m: m).sonido
        derecha = Sondas(lambda k, m: tono(990 / 1.01, -30.0, 8) if k == 2 else m).sonido

        class SoloDerecha(SondasFalsas):
            def pcm(self, mp4):
                return izquierda, derecha
        v = criterio.veredicto('A2', medir(SoloDerecha()))
        d = v['datos']['derivaAV']
        self.assertEqual(v['fallan'], ['AU-9'], 'el clip 3, un 1 % más lento solo en R')
        self.assertEqual(d['canales']['L']['ppm'], [0, 0, 0])
        self.assertAlmostEqual(d['canales']['R']['ppm'][2], 10000, delta=5)
        self.assertEqual((d['ppm'][2], d['clipMs'][2]), (d['canales']['R']['ppm'][2], d['canales']['R']['clipMs'][2]),
                         'manda el canal que más deriva')
        sondas_ = Sondas(lambda k, m: tono(660, -24.0, 8 + 15 / 660) if k == 1 else m)  # 15 ciclos de más
        sondas_.sonido = sondas_.sonido[:1152000]
        v = criterio.veredicto('A2', medir(sondas_))
        self.assertEqual(v['fallan'], [], 'desfases de 0 y +22,7 ms sin deriva')
        self.assertAlmostEqual(v['datos']['derivaAV']['finMs'], 22.7, delta=0.5)
        self.assertGreater(v['datos']['derivaAV']['rectaMs'], 43.7, 'la recta daba más de 1 fotograma y 2 ms')


class Contenedor(unittest.TestCase):
    def test_ci1_ci2_y_ci6(self):
        m = buenas('A2')
        m['probe']['format']['tags']['major_brand'] = 'qt  '
        ci1 = next(x for x in criterio.veredicto('A2', m)['ci'] if x['id'] == 'CI-1')
        self.assertEqual((ci1['estado'], ci1['medido']['marca'], ci1['motivo']),
                         ('FALLA', 'qt  ', 'un MOV («qt  »): la entrega es MP4'))
        for marca in criterio.MARCAS_MP4:
            m['probe']['format']['tags']['major_brand'] = marca
            self.assertEqual(fallan('A2', m), [], marca)
        m['probe']['format']['tags']['major_brand'] = 'gs://x'
        self.assertEqual(medido(criterio.veredicto('A2', m), 'CI-1')['marca'], '(oculto)', 'nunca un valor prohibido')
        v = criterio.veredicto('A2', buenas('A2'))
        self.assertEqual(medido(v, 'CI-2'), {'lienzo': [1280, 720], 'sar': '1:1'})
        self.assertEqual(medido(v, 'CI-6'), {'codec': 'h264', 'etiqueta': 'avc1', 'perfil': 'High', 'level': 41})

    def test_ci8_el_tinte_esperado_a_cada_lado(self):
        v = criterio.veredicto('A2', buenas('A2'))
        ci8 = medido(v, 'CI-8')
        self.assertEqual(ci8['tinte'], {'191': 1, '192': 2, '383': 2, '384': 3})
        self.assertEqual(ci8['tinte'], ci8['tinteEsperado'])
        for fronteras in ([[1, 1], [2, 3]], [[1, 2], [3, 3]], [[1, 3], [3, 2]], [[1, None], [2, 3]]):
            m = buenas('A2')
            m['video']['fronteras'] = fronteras
            self.assertEqual(fallan('A2', m), ['CI-8'], fronteras)


class Metadatos(unittest.TestCase):
    def test_la_lista_nueva_de_ci12(self):
        for texto, regla in (('s3://uonify-dev/x', 'almacen'), ('https://storage.googleapis.com/b/x', 'almacen'),
                             ('https://b.s3.eu-west-1.amazonaws.com/x', 'almacen'), ('veo 3', 'modelo'),
                             ('Veo 3.1 Fast', 'modelo'), ('veo3', 'modelo'), ('imagen 4', 'modelo'),
                             ('0.82 EUR', 'importe'), ('0,82 €', 'importe'), ('sellerify', 'proyecto'),
                             ('uonify-757ec8c3ab3245ffa45d', 'proyecto'), ('project-0123abcd-4567-89ab-cde', 'proyecto'),
                             ('497232418558', 'cuenta'), ('gen-lang-client-0123456789', 'proyecto')):
            self.assertIn(regla, criterio.reglas(texto), texto)
        self.assertEqual(criterio.reglas('0.9.0'), [], 'la versión del motor es aviso, no puerta')
        self.assertEqual(criterio.reglas('0.9.0', criterio.AVISOS), ['motor'])

    def test_solo_la_clave_y_la_regla_nunca_el_valor(self):
        m = buenas('A2')
        m['probe']['format']['tags'].update(comment='s3://uonify-dev/ruta-interna', title='Veo 3 de sellerify')
        m['probe']['streams'][1]['tags']['gs://raro'] = 'x'
        v = criterio.veredicto('A2', m)
        self.assertEqual(v['fallan'], ['CI-12'])
        self.assertEqual(medido(v, 'CI-12'), [{'tag': 'formato:comment', 'reglas': ['almacen']},
                                              {'tag': 'formato:title', 'reglas': ['proyecto', 'modelo']},
                                              {'tag': 'pista1:(oculto)', 'reglas': ['almacen']}])
        recibo = {'criterio': veredicto.compacto(criterio.json_limpio(v))}
        textos = [json.dumps(criterio.json_limpio(v), ensure_ascii=False), json.dumps(recibo, ensure_ascii=False),
                  '\n'.join(veredicto.lineas(recibo))]
        for texto in textos:
            for valor in ('s3://uonify-dev', 'ruta-interna', 'Veo 3', 'sellerify', 'gs://raro', 'FilmCraft', '0.9.0'):
                self.assertNotIn(valor, texto)

    def test_el_motor_va_al_aviso_de_entrega_y_no_cambia_el_veredicto(self):
        v = criterio.veredicto('C0', buenas('C0'))  # el udta de C0: encoder = FilmCraft 0.9.0
        self.assertEqual((v['veredicto'], v['fallan']), ('PASA', []))
        self.assertEqual(v['avisoEntrega'], [{'tag': 'formato:encoder', 'reglas': ['motor']}])
        recibo = {'criterio': veredicto.compacto(v)}
        self.assertEqual(recibo['criterio']['avisoEntrega'], v['avisoEntrega'])
        self.assertIn('  - Aviso de entrega (D-PROTECCIÓN, para F5/F6; no cambia el veredicto): formato:encoder '
                      '(motor)', veredicto.lineas(recibo))
        m = buenas('A2')
        del m['probe']['format']['tags']['encoder']
        v = criterio.veredicto('A2', m)
        self.assertEqual((v['avisoEntrega'], v['fallan']), ([], []))
        self.assertFalse([x for x in veredicto.lineas({'criterio': veredicto.compacto(v)}) if 'Aviso' in x])


if __name__ == '__main__':
    unittest.main()
