"""Pruebas de lo que añade I1b-1b al criterio (medida/criterio.py), sin ffmpeg (job pruebas): K1 a 4K con medidas
sintéticas.

- CI-6 por lienzo, puerta dura sobre (códec avc1, perfil High, level) (visto de revision-videos a la pregunta 3):
  K1 con avc1/High/5.1 pasa; con level 4.1 (el defecto de la autoprueba) o 5.2, perfil Main, etiqueta avc3 o HEVC,
  falla solo en CI-6; y R1 y A2 con level 5.1 fallan solo en CI-6 (a 1080p24 y a 720p24, el level sigue en 4.1).
  Su nombre ya no dice «4.1».
- CI-2 a 3840×2160 exactos con SAR 1:1: 1920×1080, el 4K de cine (4096×2160) o un SAR 4:3 fallan solo en CI-2.
- Los datos, sin puerta: los bits por píxel de la salida a 20 Mbps (0,1005) y de la entrada a los 7.785 kb/s del
  manifiesto (0,0391, marcados SUPUESTO), la frontera de 4K y el level medido; K1 no lleva el modelo de color, ni en
  medir() ni en los datos, y medir() pide en K1 la calidad (SSIM y PSNR), como en R1.
"""
import math
import os
import pathlib
import sys
import tempfile
import unittest

from apoyo import AQUI
from test_casos_e2 import FRONTERA_4K
from test_criterio import SondasFalsas, buenas, fallan, probe
from test_criterio_e2 import CALIDAD

if str(AQUI / 'medida') not in sys.path:
    sys.path.insert(0, str(AQUI / 'medida'))
import criterio  # noqa: E402
import sondas  # noqa: E402

LIENZO = {'ancho': 3840, 'alto': 2160, 'fps': '24/1', 'level': '5.1', 'kbps': 7785,
          'origen': 'SUPUESTO: los 865 kb/s de 720p por los píxeles (×9); el Veo de 4K no existe (Veo no da 4K '
                    'nativo)'}


def buenas_k1(**cambios):
    """Medidas buenas de K1: las de A2 con el lienzo de 4K, su level (5.1) y 20 Mbps de vídeo."""
    m = buenas('K1')
    m['probe'] = probe(576, '24.000000', **{'v_width': 3840, 'v_height': 2160, 'v_level': 51,
                                            'v_bit_rate': '20000000', **cambios})
    return m


class Criterio4K(unittest.TestCase):
    def test_buenas_pasan_con_el_level_de_4k(self):
        v = criterio.veredicto('K1', buenas_k1())
        self.assertEqual((v['veredicto'], v['fallan'], v['puerta']), ('PASA', [], True), v['ci'])
        ci6 = next(x for x in v['ci'] if x['id'] == 'CI-6')
        self.assertEqual((ci6['estado'], ci6['medido']),
                         ('PASA', {'codec': 'h264', 'etiqueta': 'avc1', 'perfil': 'High', 'level': 51}))
        self.assertEqual(v['esperado']['level'], 51)

    def test_ci6_es_puerta_dura_por_lienzo(self):
        for cambio in ({'v_level': 41}, {'v_level': 52}, {'v_profile': 'Main'}, {'v_codec_tag_string': 'avc3'},
                       {'v_codec_name': 'hevc', 'v_codec_tag_string': 'hvc1'}):
            with self.subTest(cambio=cambio):
                self.assertEqual(fallan('K1', buenas_k1(**cambio)), ['CI-6'])
        r1 = buenas('R1')
        r1['probe'] = probe(576, '24.000000', v_width=1920, v_height=1080, v_level=51)
        self.assertEqual(fallan('R1', r1), ['CI-6'], 'a 1080p24, el level sigue en 4.1')
        a2 = buenas('A2')
        a2['probe'] = probe(v_level=51)
        self.assertEqual(fallan('A2', a2), ['CI-6'], 'y a 720p24')
        self.assertEqual(criterio.NOMBRES['CI-6'], 'Códec de vídeo del montaje (avc1, High, level del lienzo)')
        self.assertNotIn('4.1', criterio.NOMBRES['CI-6'])

    def test_ci2_a_3840x2160_exactos(self):
        for cambio in ({'v_width': 1920, 'v_height': 1080}, {'v_width': 4096}, {'v_sample_aspect_ratio': '4:3'}):
            with self.subTest(cambio=cambio):
                self.assertEqual(fallan('K1', buenas_k1(**cambio)), ['CI-2'])


class Datos4K(unittest.TestCase):
    def test_bits_por_pixel_frontera_y_level(self):
        m = buenas_k1()
        m['entrada'] = LIENZO
        d = criterio.veredicto('K1', m)['datos']
        self.assertEqual((round(20e6 / (3840 * 2160 * 24), 4), round(7785e3 / (3840 * 2160 * 24), 4)), (0.1005, 0.0391))
        self.assertEqual(d['bitrateSalida'], {'kbps': 20000.0, 'bpp': 0.1005,
                                              'objetivo': 'exportMedia por defecto: 20 Mbps, máximo 30'})
        self.assertEqual(d['bitrateEntrada'], {'kbps': 7785, 'bpp': 0.0391, 'level': '5.1', 'origen': LIENZO['origen'],
                                               'nota': criterio.SUPUESTO_ENTRADA})
        self.assertEqual((d['frontera'], d['level']), (FRONTERA_4K, 51))
        self.assertNotIn('modeloColor', d, 'K1 no lleva el modelo de color')

    def test_medir_pide_la_calidad_y_no_el_modelo_de_color(self):
        class Sondas4K(SondasFalsas):
            def __init__(self):
                super().__init__()
                self.pedidas = []

            def probe(self, mp4):
                return probe(576, '24.000000', v_width=3840, v_height=2160, v_level=51), None

            def calidad(self, mp4, fuentes):
                self.pedidas.append((mp4, tuple(fuentes)))
                return sondas.leer_calidad(CALIDAD)
        with tempfile.TemporaryDirectory() as carpeta:
            mp4 = os.path.join(carpeta, 'final.mp4')
            pathlib.Path(mp4).write_bytes(b'mp4')
            fuentes = [os.path.join(carpeta, f'clip{n}.mp4') for n in (1, 2, 3)]
            for fuente in fuentes:
                pathlib.Path(fuente).write_bytes(fuente.encode())
            criterio.CENTROIDES.clear()
            s = Sondas4K()
            m = criterio.medir('K1', mp4, fuentes, carpeta, s, calidad=True)
        self.assertEqual(s.pedidas, [(mp4, tuple(fuentes))])
        self.assertFalse({'modeloColor', 'deltaCrudo'} & set(m['video']), 'K1 no lleva el modelo de color')
        self.assertEqual(m['video']['desvioCroma'], [round(math.sqrt(2), 2)] * 3, 'las falsas se desvían (1, −1)')
        v = criterio.veredicto('K1', m)
        self.assertEqual((v['veredicto'], v['fallan'], v['datos']['calidad']['ssim']['All']), ('PASA', [], 0.978328))
        self.assertNotIn('modeloColor', v['datos'])


if __name__ == '__main__':
    unittest.main()
