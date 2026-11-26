"""Pruebas de medida/modelo_color.py (F2, I1b-1a, Decisión B), sin ffmpeg: el (ΔU, ΔV) firmado de cada clip y con qué
modelo de color de FilmCraft casa, con el prerregistro de casos.MODELO_COLOR (el de R1) y fotogramas sintéticos.

- Convenio: Δ = el centroide de la SALIDA etiquetada con el clip menos el de SU fuente, en el orden de los clips: un
  vector con las predicciones exactas de un modelo da ese Δ (con su signo) y casa justo con él.
- Cada modelo exacto casa solo; los dos BT.709 pueden casar a la vez (no para); BT.601 PARA («casa con BT.601») y
  ninguno también («no casa con ninguno»).
- Regla conjuntiva: dos clips en su sitio y uno fuera no casan.
- El borde, en crudo: a 2,5 justos casa (también con el 2,5000000000000004 de math.dist) y a 2,504 no (redondeado
  al dato, 2,50, casaría).
- La dispersión es frente al centroide de la SALIDA de cada clip (rms y máximo), no frente al de la fuente.
- Un clip sin fotogramas etiquetados da Δ None: ningún modelo casa y se para; con menos clips que predicciones,
  tampoco casa ninguno.
- texto(): la línea a la vista (PARAR con su motivo o «sigue a B1», casan, y el Δ y la dispersión de cada clip).
"""
import math
import sys
import unittest

from apoyo import AQUI

if str(AQUI / 'medida') not in sys.path:
    sys.path.insert(0, str(AQUI / 'medida'))
import casos  # noqa: E402
import modelo_color  # noqa: E402

PRE = casos.MODELO_COLOR['R1']
MODELOS = PRE['modelos']
FUENTES = [(95.8, 218.6), (66.1, 49.7), (218.9, 111.7)]  # los centroides de las fuentes de R1 (a 1 decimal)
CRUZ = ((1, 0), (-1, 0), (0, 1), (0, -1))  # cuatro fotogramas a 1 del centroide de su clip


def fotogramas(deltas, alrededor=CRUZ):
    """Cuadros y etiquetas: por clip, un fotograma en su fuente + Δ + cada desplazamiento de alrededor (que suman 0:
    el centroide de la salida es fuente + Δ); un Δ None deja el clip sin fotogramas etiquetados."""
    cuadros, etiquetas = [], []
    for k, (fuente, delta) in enumerate(zip(FUENTES, deltas)):
        for du, dv in (() if delta is None else alrededor):
            cuadros.append({'UAVG': fuente[0] + delta[0] + du, 'VAVG': fuente[1] + delta[1] + dv})
            etiquetas.append(k)
    return cuadros, etiquetas


def medir(deltas, alrededor=CRUZ):
    return modelo_color.medir(*fotogramas(deltas, alrededor), FUENTES, PRE)


def mover(predichos, du, dv):
    return [(p[0] + du, p[1] + dv) for p in predichos]


class Convenio(unittest.TestCase):
    def test_bt709_exacto_con_su_signo_y_en_su_orden(self):
        crudos, dato = medir(MODELOS['BT.709'])
        self.assertEqual([c['delta'] for c in dato['clips']], [[2.9, -11.3], [3.5, 7.4], [-14.5, 1.6]],
                         'salida − fuente, clip1 rojo, clip2 lima y clip3 azul')
        for crudo, predicho in zip(crudos, MODELOS['BT.709']):
            self.assertAlmostEqual(math.dist(crudo, predicho), 0.0, places=9)
        self.assertEqual([(c['n'], c['dispersion']) for c in dato['clips']], [(4, {'rms': 1.0, 'max': 1.0})] * 3)
        self.assertEqual((dato['casan'], dato['pararAntesDeB1'], dato['motivo'], dato['tolerancia']),
                         (['BT.709'], False, '', 2.5))
        self.assertEqual(list(dato['modelos']), ['BT.709', 'BT.709+curva', 'BT.601'])
        self.assertEqual(dato['modelos']['BT.709'], {'distancias': [0.0, 0.0, 0.0], 'casa': True})
        self.assertEqual(dato['modelos']['BT.709+curva'], {'distancias': [3.64, 1.24, 3.8], 'casa': False})
        self.assertEqual(dato['modelos']['BT.601'], {'distancias': [8.1, 10.22, 6.53], 'casa': False})

    def test_cada_modelo_exacto_casa_solo_y_su_parada(self):
        for modelo, parar, motivo in (('BT.709', False, ''), ('BT.709+curva', False, ''),
                                      ('BT.601', True, 'casa con BT.601')):
            with self.subTest(modelo=modelo):
                dato = medir(MODELOS[modelo])[1]
                self.assertEqual((dato['casan'], dato['pararAntesDeB1'], dato['motivo']), ([modelo], parar, motivo))
                self.assertEqual([c['delta'] for c in dato['clips']], [list(p) for p in MODELOS[modelo]])

    def test_los_dos_bt709_a_la_vez_no_paran(self):
        medio = [((a[0] + b[0]) / 2, (a[1] + b[1]) / 2) for a, b in zip(MODELOS['BT.709'], MODELOS['BT.709+curva'])]
        dato = medir(medio)[1]
        self.assertEqual((dato['casan'], dato['pararAntesDeB1'], dato['motivo']),
                         (['BT.709', 'BT.709+curva'], False, ''))
        self.assertEqual(dato['modelos']['BT.709']['distancias'], [1.82, 0.62, 1.9])

    def test_ninguno_para(self):
        dato = medir([(0, 0)] * 3)[1]
        self.assertEqual((dato['casan'], dato['pararAntesDeB1'], dato['motivo']), ([], True, 'no casa con ninguno'))
        self.assertFalse(any(x['casa'] for x in dato['modelos'].values()))

    def test_regla_conjuntiva(self):
        """Dos clips en su sitio no bastan: con el tercero en (0, 0) no casa ningún modelo (con «basta un clip»
        casarían los dos BT.709: BT.709+curva, por el clip 2)."""
        dato = medir([*MODELOS['BT.709'][:2], (0, 0)])[1]
        self.assertEqual(dato['modelos']['BT.709']['distancias'][:2], [0.0, 0.0])
        self.assertEqual((dato['casan'], dato['pararAntesDeB1'], dato['motivo']), ([], True, 'no casa con ninguno'))
        dato = medir([MODELOS['BT.709'][0], MODELOS['BT.601'][1], MODELOS['BT.709'][2]])[1]
        self.assertEqual((dato['casan'], dato['motivo']), ([], 'no casa con ninguno'),
                         'tampoco con un clip de otro modelo')


class Borde(unittest.TestCase):
    def test_dentro_en_crudo(self):
        self.assertEqual(math.dist((2.9 + 1.5, -11.3 + 2.0), (2.9, -11.3)), 2.5000000000000004, 'la coma flotante')
        for distancia, casa in ((2.5, True), (2.5000000000000004, True), (2.4999999999999996, True), (0.0, True),
                                (2.504, False), (2.5039999999999996, False), (2.5000001, False), (None, False)):
            with self.subTest(distancia=distancia):
                self.assertIs(modelo_color.dentro(distancia, 2.5), casa)

    def test_a_2_5_justos_casa_y_a_2_504_no(self):
        for modelo in MODELOS:
            with self.subTest(modelo=modelo):
                justo = modelo_color.casar(mover(MODELOS[modelo], 1.5, 2.0), PRE)
                self.assertEqual(justo['modelos'][modelo]['distancias'], [2.5] * 3)
                self.assertTrue(justo['modelos'][modelo]['casa'], 'a 2,5 justos casa')
                fuera = modelo_color.casar(mover(MODELOS[modelo], 1.5 * 1.0016, 2.0 * 1.0016), PRE)
                self.assertEqual(fuera['modelos'][modelo]['distancias'], [2.5] * 3, 'el dato, a 2 decimales')
                self.assertFalse(fuera['modelos'][modelo]['casa'], 'a 2,504 no: se compara en crudo')
        justo = modelo_color.casar(mover(MODELOS['BT.709'], 1.5, 2.0), PRE)
        self.assertEqual((justo['casan'], justo['pararAntesDeB1']), (['BT.709'], False))
        fuera = modelo_color.casar(mover(MODELOS['BT.709'], 1.5 * 1.0016, 2.0 * 1.0016), PRE)
        self.assertEqual((fuera['casan'], fuera['pararAntesDeB1'], fuera['motivo']), ([], True, 'no casa con ninguno'))

    def test_el_borde_desde_los_fotogramas(self):
        dato = medir(mover(MODELOS['BT.601'], 1.5, 2.0))[1]
        self.assertEqual((dato['casan'], dato['motivo']), (['BT.601'], 'casa con BT.601'))
        dato = medir(mover(MODELOS['BT.601'], 1.5 * 1.0016, 2.0 * 1.0016))[1]
        self.assertEqual((dato['casan'], dato['motivo']), ([], 'no casa con ninguno'))


class Dispersion(unittest.TestCase):
    def test_frente_al_centroide_de_la_salida(self):
        dato = medir(MODELOS['BT.709'], alrededor=((0, 0), (0, 0)))[1]
        self.assertEqual([c['dispersion'] for c in dato['clips']], [{'rms': 0.0, 'max': 0.0}] * 3,
                         'fotogramas iguales: dispersión 0, aunque disten |Δ| (hasta 14,6) de su fuente')
        dato = medir(MODELOS['BT.709'], alrededor=((3, 4), (-3, -4), (0, 0), (0, 0)))[1]
        self.assertEqual([c['dispersion'] for c in dato['clips']], [{'rms': round(math.sqrt(12.5), 2), 'max': 5.0}] * 3)
        self.assertEqual([c['n'] for c in dato['clips']], [4] * 3)


class SinFotogramas(unittest.TestCase):
    def test_un_clip_sin_fotogramas_da_none_y_para(self):
        crudos, dato = medir([MODELOS['BT.709'][0], None, MODELOS['BT.709'][2]])
        self.assertIsNone(crudos[1])
        self.assertEqual(dato['clips'][1], {'delta': None, 'n': 0, 'dispersion': None})
        for modelo, x in dato['modelos'].items():
            self.assertEqual((x['distancias'][1], x['casa']), (None, False), modelo)
        self.assertEqual((dato['casan'], dato['pararAntesDeB1'], dato['motivo']), ([], True, 'no casa con ninguno'))

    def test_menos_clips_que_predicciones_no_casa(self):
        dato = modelo_color.casar(list(MODELOS['BT.709'][:2]), PRE)
        self.assertEqual((dato['casan'], dato['pararAntesDeB1']), ([], True))


class Texto(unittest.TestCase):
    def test_a_la_vista(self):
        self.assertEqual(modelo_color.texto(medir(MODELOS['BT.601'])[1]),
                         '**PARAR antes de B1** (casa con BT.601); casan: BT.601; (ΔU, ΔV) y dispersión rms/máx de '
                         'cada clip: clip1 (+10.00, -7.40) 1.00/1.00 (n 4); clip2 (-4.30, +0.80) 1.00/1.00 (n 4); '
                         'clip3 (-11.50, +7.40) 1.00/1.00 (n 4)')
        medio = [((a[0] + b[0]) / 2, (a[1] + b[1]) / 2) for a, b in zip(MODELOS['BT.709'], MODELOS['BT.709+curva'])]
        self.assertTrue(modelo_color.texto(medir(medio)[1]).startswith('**sigue a B1**; casan: BT.709, BT.709+curva; '))
        sin = modelo_color.texto(medir([(0, 0), None, (0, 0)])[1])
        self.assertTrue(sin.startswith('**PARAR antes de B1** (no casa con ninguno); casan: ninguno; '), sin)
        self.assertIn('; clip2 sin fotogramas etiquetados; clip3 (+0.00, +0.00) 1.00/1.00 (n 4)', sin)
        self.assertEqual(modelo_color.texto(None), 'sin medir: **PARAR antes de B1** (sin el dato no se decide)')


if __name__ == '__main__':
    unittest.main()
