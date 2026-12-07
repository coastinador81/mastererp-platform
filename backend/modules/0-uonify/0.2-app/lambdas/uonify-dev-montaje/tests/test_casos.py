"""Pruebas de medida/casos.py (F2, I1a): el catálogo cerrado de casos, sin red, ffmpeg ni AWS.

Lo esperado sale del catálogo y, en A1 y A2, es lo de F0.7 al pie de la letra (576 fotogramas, cortes 191|192 y
383|384, control a 0,5, 8,5, 16,5 y 23,5 s, 1280×720 y 24/1). A1 coloca como el adaptador (V1 con vídeo y sin
audio); A2, como F2-4 (un place por clip en V1 con vídeo y audio). Los tonos tienen ciclos enteros por clip,
frecuencias que dicen su orden y niveles distintos (≥ 3 dB entre clips seguidos, para ver el corte del audio).
C0 no cambia y su criterio es un dato; el de A1 y A2, una puerta. Desde I1b-1a, el catálogo suma R1 y R1n2 (sus
pruebas, en tests/test_casos_e2.py) y las claves de los límites van de contrato.LIMITES a contrato.LIMITES más
«nucleos» (de 1 a 6); desde I1b-1b, también K1 (sus pruebas y las del level por lienzo, en tests/test_casos_4k.py);
y desde I1b-2a, R2c (sus pruebas y las de los 18 tintes, en tests/test_casos_tintes.py).
"""
import math
import sys
import unittest

from apoyo import AQUI

import contrato

if str(AQUI / 'medida') not in sys.path:
    sys.path.insert(0, str(AQUI / 'medida'))
import casos  # noqa: E402
import documento  # noqa: E402


class Catalogo(unittest.TestCase):
    def test_cerrado_y_compartido(self):
        self.assertEqual(list(casos.CASOS), ['C0', 'A1', 'A2', 'R1', 'R1n2', 'K1', 'R2c'])
        self.assertIs(documento.CASOS, casos.CASOS, 'una sola fuente: documento.py y caso.py leen el catálogo')
        for caso, datos in casos.CASOS.items():
            with self.subTest(caso=caso):
                self.assertEqual(set(datos) - {'vectores'}, {'descripcion', 'ancho', 'alto', 'fps', 'segundos',
                                                             'fija', 'entradas', 'tonos', 'audio', 'limites',
                                                             'criterio'})
                self.assertIn(datos['criterio'], ('puerta', 'dato'))
                self.assertIn(datos['audio'], ('tono', 'silencio', 'tonos'))

    def test_a1_y_a2_son_los_de_f07_al_pie_de_la_letra(self):
        for caso in ('A1', 'A2'):
            with self.subTest(caso=caso):
                e = casos.esperado(caso)
                self.assertEqual((e['ancho'], e['alto'], e['fps'], e['fotogramas'], e['segundos']),
                                 (1280, 720, '24/1', 576, 24.0))
                self.assertEqual(e['cortes'], [(191, 192), (383, 384)])
                self.assertEqual(e['control'], [0.5, 8.5, 16.5, 23.5])
                self.assertEqual((e['codec'], e['hz'], e['canales'], e['pistasAudio'], e['fija'], e['puerta']),
                                 ('h264', 48000, 2, 1, False, True))
        self.assertEqual((casos.esperado('A1')['audio'], casos.esperado('A2')['audio']), ('silencio', 'tonos'))

    def test_c0_no_cambia_y_es_un_dato(self):
        e = casos.esperado('C0')
        self.assertEqual((e['fotogramas'], e['cortes'], e['control'], e['fija'], e['puerta'], e['audio']),
                         (96, [], [0.5, 3.5], True, False, 'tono'))
        self.assertEqual([(c['nombre'], c['extension'], c['pista'], c['video'], c['audio'])
                          for c in casos.CASOS['C0']['entradas']],
                         [('imagen', 'png', 'V1', True, False), ('audio', 'wav', 'A1', False, True)])
        self.assertEqual(casos.CASOS['C0']['limites'], {'plazoSegundos': 120, 'salidaBytes': 256 << 20,
                                                        'ficheros': 256, 'hilos': 256})

    def test_colocaciones_como_el_adaptador_y_como_f2_4(self):
        for caso, audio in (('A1', False), ('A2', True)):
            with self.subTest(caso=caso):
                entradas = casos.CASOS[caso]['entradas']
                self.assertEqual([(c['pista'], c['inicio'], c['fotogramas'], c['video'], c['audio'])
                                  for c in entradas], [('V1', 192 * i, 192, True, audio) for i in range(3)])
                if not audio:  # el adaptador: audio = la pista empieza por A
                    self.assertTrue(all(c['audio'] == c['pista'].startswith('A') for c in entradas))
        self.assertEqual([c['nombre'] for c in casos.clips('A2')], ['clip1', 'clip2', 'clip3'])

    def test_tonos_y_tintes(self):
        clips = casos.CLIPS_3X8
        self.assertEqual(len({c['hz'] for c in clips}), 3)
        self.assertEqual(len({c['tinte'] for c in clips}), 3)
        for c in clips:
            with self.subTest(clip=c['nombre']):
                self.assertEqual(c['hz'] * c['segundos'], int(c['hz'] * c['segundos']), 'ciclos enteros')
                self.assertGreater(c['dbfs'], -50)
                self.assertLess(c['dbfs'], -6)
        for a, b in zip(clips, clips[1:]):
            self.assertGreaterEqual(abs(a['dbfs'] - b['dbfs']), 3, 'el corte del audio se ve por el nivel')
            self.assertGreater(abs(a['hz'] - b['hz']) / a['hz'], 0.1, 'el orden se ve por la frecuencia')
        self.assertEqual(casos.tramos_de_audio('A2'), [('clip1', 0.5, 7.5, 440, -18.0),
                                                       ('clip2', 8.5, 15.5, 660, -24.0),
                                                       ('clip3', 16.5, 23.5, 990, -30.0)])
        self.assertEqual(casos.tramos_de_audio('A1'), [], 'A1 espera silencio')
        self.assertEqual(casos.tramos_de_audio('C0'), [('audio', 0.5, 3.5, 1000, -20.0)])
        self.assertAlmostEqual(casos.eficaz(-18.0), -18.0 + 20 * math.log10(1 / math.sqrt(2)))

    def test_limites_validos_para_el_contrato(self):
        for caso, datos in casos.CASOS.items():
            with self.subTest(caso=caso):
                limites = datos['limites']
                self.assertTrue(contrato.LIMITES <= set(limites) <= contrato.LIMITES | {'nucleos'}, set(limites))
                if 'nucleos' in limites:
                    self.assertIn(limites['nucleos'], range(1, 7))
                self.assertLessEqual(limites['plazoSegundos'] + contrato.margen_subida(limites['salidaBytes']),
                                     contrato.PLAZO_TOTAL)
                self.assertGreaterEqual(limites['plazoSegundos'], contrato.PLAZO_MINIMO)

    def test_cortes_y_control_salen_del_catalogo(self):
        viejo = casos.CASOS['A2']
        try:  # un catálogo de 2×4 s a 25 fps: todo se recalcula sin tocar el código
            casos.CASOS['A2'] = {**viejo, 'fps': (25, 1), 'entradas': tuple(
                {**e, 'inicio': 100 * i, 'fotogramas': 100} for i, e in enumerate(viejo['entradas'][:2]))}
            self.assertEqual((casos.fotogramas('A2'), casos.cortes('A2'), casos.control('A2')),
                             (200, [(99, 100)], [0.5, 4.5, 7.5]))
        finally:
            casos.CASOS['A2'] = viejo


if __name__ == '__main__':
    unittest.main()
