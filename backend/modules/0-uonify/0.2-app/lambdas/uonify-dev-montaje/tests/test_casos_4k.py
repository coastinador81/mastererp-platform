"""Pruebas del level por lienzo y del caso K1 de E2 en I1b-1b (medida/casos.py), sin red, ffmpeg ni AWS.

- CI-6 por lienzo (visto de revision-videos a la pregunta 3: puerta dura sobre códec avc1, perfil High y level):
  casos.LEVELS, copiado aquí a mano (LEVELS), da 4.1 a 720p24 y a 1080p24 y 5.1 a 2160p24; VIDEO_MONTAJE ya no
  lleva el level y cada caso del catálogo toma el de su lienzo (C0, A1, A2, R1 y R1n2, 41; K1, 51).
- La regla, derivada aquí de la tabla A-1 de H.264 (TABLA_A1: MaxMBPS, MaxFS y MaxBR, que en High es 1,25 veces
  la de Main): el level más bajo que cabe con el VBV de 30 Mbps de FilmCraft da justo LEVELS; y sin VBV, con los
  kb/s de los vectores, el level de vectores.LIENZOS (3.1, 4.0 y 5.1).
- Un lienzo que no está en LEVELS no tiene esperado (KeyError en level() y en esperado()), y cada caso del catálogo
  tiene el suyo: nadie añade un lienzo sin decidir su level (desde I1b-2a, también R2c, a 1080p24: 41).
- K1: los 3 clips de A2 a 3840×2160, con lo esperado de A2 salvo el lienzo y el level (576±1 fotogramas, cortes
  191|192 y 383|384, control a 0,5, 8,5, 16,5 y 23,5 s y los tonos de A2), y su catálogo, el de R1 salvo la
  descripción, el lienzo y los límites. Sus límites (600 s, 768 MiB, 256 ficheros y 256 hilos, sin núcleos) valen
  para contrato.validar, sobre el evento armado con documento.preparar y vectores falsos, y para el guardián (FSIZE
  de 832 MiB y sin afinidad), con 700,27 s de plazo y margen de subida, por debajo de 1.770; el MP4 a 30 Mbps (91
  MB) y con el bitrate proporcional a los píxeles (516 MB: los 19.066 kb/s de A2 ×9, 24 s y el AAC) caben en la
  salida y en caso.MAX_BAJAR, así que se bajan y su criterio corre.
- Su frontera es FRONTERA_4K (copiada a mano en test_casos_e2), con «0,10 bpp» = 20 Mbps / (3840 × 2160 × 24), y
  K1 no lleva el modelo de color (ni casos.MODELO_COLOR ni caso.prerregistro).
"""
import shutil
import sys
import tempfile
import unittest
from unittest import mock

from apoyo import AQUI
from test_casos_e2 import FRONTERA_4K, evento
from test_documento_a import vectores_falsos

import contrato
import exec_guard

if str(AQUI / 'medida') not in sys.path:
    sys.path.insert(0, str(AQUI / 'medida'))
import caso  # noqa: E402
import casos  # noqa: E402
import documento  # noqa: E402
import vectores  # noqa: E402

LEVELS = {(1280, 720, 24, 1): 41, (1920, 1080, 24, 1): 41, (3840, 2160, 24, 1): 51}
# Tabla A-1 de H.264, de 3 a 5.2: level × 10 → (MaxMBPS, MaxFS en macrobloques, MaxBR en kb/s del VCL en Baseline
# y Main; en High, 1,25 veces: cpbBrVclFactor 1.250 frente a 1.000), copiada aquí a mano.
TABLA_A1 = {30: (40500, 1620, 10000), 31: (108000, 3600, 14000), 32: (216000, 5120, 20000),
            40: (245760, 8192, 20000), 41: (245760, 8192, 50000), 42: (522240, 8704, 50000),
            50: (589824, 22080, 135000), 51: (983040, 36864, 240000), 52: (2073600, 36864, 240000)}
VBV_FILMCRAFT = 30000  # kb/s: exportMedia sin preset, 20 Mbps con un máximo de 1,5 veces


def macrobloques(ancho, alto):
    return -(-ancho // 16) * -(-alto // 16)


def level_minimo(ancho, alto, num, den, kbps):
    """El level más bajo de TABLA_A1 en el que caben el cuadro, sus macrobloques por segundo y kbps, en High."""
    cuadro = macrobloques(ancho, alto)
    return min(level for level, (mbps, fs, br) in TABLA_A1.items()
               if cuadro <= fs and cuadro * num / den <= mbps and kbps <= br * 1.25)


class LevelPorLienzo(unittest.TestCase):
    def test_tabla_y_catalogo(self):
        self.assertEqual(casos.LEVELS, LEVELS)
        self.assertEqual(casos.VIDEO_MONTAJE, {'codec': 'h264', 'etiqueta': 'avc1', 'perfil': 'High'}, 'sin level')
        self.assertEqual([casos.level(c) for c in casos.CASOS], [41, 41, 41, 41, 41, 51, 41])
        for nombre in casos.CASOS:  # cada caso del catálogo tiene su level: un lienzo sin decidir no carga
            with self.subTest(caso=nombre):
                e = casos.esperado(nombre)
                self.assertEqual({k: e[k] for k in ('codec', 'etiqueta', 'perfil', 'level')},
                                 {**casos.VIDEO_MONTAJE, 'level': LEVELS[(e['ancho'], e['alto'], 24, 1)]})

    def test_la_regla_sale_de_la_tabla_a1(self):
        self.assertEqual((macrobloques(1280, 720), macrobloques(1920, 1080), macrobloques(3840, 2160)),
                         (3600, 8160, 32400))
        self.assertEqual({lienzo: level_minimo(*lienzo, VBV_FILMCRAFT) for lienzo in LEVELS}, LEVELS,
                         'el más bajo que cabe con el VBV de 30 Mbps de FilmCraft')
        self.assertEqual({lienzo: level_minimo(*lienzo, x['kbps']) for lienzo, x in vectores.LIENZOS.items()},
                         {lienzo: round(float(x['level']) * 10) for lienzo, x in vectores.LIENZOS.items()},
                         'sin VBV, con los kb/s de los vectores: 3.1, 4.0 y 5.1')
        self.assertEqual(level_minimo(3840, 2160, 24, 1, 0), 51, 'el 4K no cabe en 4.x ni en 5.0 por su cuadro')
        self.assertEqual(level_minimo(1920, 1080, 24, 1, 25000), 40, 'a 1080p, 4.0 se queda en 25 Mbps')

    def test_un_lienzo_sin_level_no_tiene_esperado(self):
        for cambio in ({'ancho': 2560, 'alto': 1440}, {'fps': (25, 1)}, {'ancho': 3840, 'alto': 2160, 'fps': (48, 1)}):
            with self.subTest(cambio=cambio), mock.patch.dict(casos.CASOS, {'K1': {**casos.CASOS['K1'], **cambio}}):
                with self.assertRaises(KeyError):
                    casos.level('K1')
                with self.assertRaises(KeyError):
                    casos.esperado('K1')
        self.assertEqual(casos.level('K1'), 51, 'el catálogo, como estaba')


class K1(unittest.TestCase):
    def setUp(self):
        self.carpeta = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.carpeta, True)

    def test_esperado_el_de_a2_con_otro_lienzo_y_otro_level(self):
        e, a2 = casos.esperado('K1'), casos.esperado('A2')
        self.assertEqual((e['ancho'], e['alto'], e['fps'], e['fotogramas'], e['segundos']),
                         (3840, 2160, '24/1', 576, 24.0))
        self.assertEqual((e['cortes'], e['control']), ([(191, 192), (383, 384)], [0.5, 8.5, 16.5, 23.5]))
        self.assertEqual({k: e[k] for k in ('codec', 'etiqueta', 'perfil', 'level')},
                         {'codec': 'h264', 'etiqueta': 'avc1', 'perfil': 'High', 'level': 51})
        self.assertEqual((e['audio'], e['hz'], e['canales'], e['pistasAudio'], e['fija'], e['puerta']),
                         ('tonos', 48000, 2, 1, False, True))
        self.assertEqual(set(e), set(a2))
        self.assertEqual({k for k in e if e[k] != a2[k]}, {'caso', 'ancho', 'alto', 'level'},
                         'solo cambian el lienzo y el level')
        self.assertEqual(casos.tramos_de_audio('K1'), casos.tramos_de_audio('A2'))

    def test_catalogo_el_de_r1_con_otro_lienzo_y_otros_limites(self):
        k1, r1 = casos.CASOS['K1'], casos.CASOS['R1']
        self.assertEqual(set(k1), set(r1))
        self.assertEqual({k for k in k1 if k1[k] != r1[k]}, {'descripcion', 'ancho', 'alto', 'limites'})
        self.assertEqual(k1['descripcion'], '3×8 s a 3840×2160 y 24 fps: los clips de A2 a 4K, un place por clip en V1 '
                                            'con vídeo y audio')
        self.assertEqual(k1['limites'], {'plazoSegundos': 600, 'salidaBytes': 768 << 20, 'ficheros': 256,
                                         'hilos': 256})
        self.assertEqual(k1['limites'], casos.LIMITES_4K)
        self.assertEqual((k1['vectores'], k1['tonos'], k1['criterio']), (casos.CLIPS_3X8, casos.CLIPS_3X8, 'puerta'))

    def test_limites_para_el_contrato_y_el_guardian(self):
        vectores_falsos(self.carpeta, 'K1')
        plan = documento.preparar('K1', self.carpeta)
        self.assertEqual((plan['lienzo'], plan['fotogramas']), ({'ancho': 3840, 'alto': 2160, 'fps': 24.0}, 576))
        nueva, exportar = plan['documento']['commands'][0], plan['documento']['commands'][-1]
        self.assertEqual([(c['params']['width'], c['params']['height']) for c in (nueva, exportar)],
                         [(3840, 2160)] * 2)
        armado = evento('K1', plan)
        self.assertIs(contrato.validar(armado), armado)
        ajustes = exec_guard.ajustes_hijo('/tmp/craft/work', plan['limites'])
        self.assertIsNone(ajustes['nucleos'], 'sin afinidad: todos los núcleos de la función')
        self.assertIn(('RLIMIT_FSIZE', (768 + 64) << 20), ajustes['limites'], 'FSIZE de 832 MiB')
        limites = casos.CASOS['K1']['limites']
        total = limites['plazoSegundos'] + contrato.margen_subida(limites['salidaBytes'])
        self.assertEqual(round(total, 2), 700.27, '600 + 2 × 805.306.368 / 40.000.000 + 60')
        self.assertLessEqual(total, contrato.PLAZO_TOTAL)
        proporcional = round(19066.2e3 * 9 * 24 / 8 + 320e3 * 24 / 8)  # los 19.066 kb/s de A2 ×9 y el AAC
        self.assertLessEqual(proporcional, 516 * 10 ** 6)
        for bytes_, que in ((91 * 10 ** 6, 'el peor caso: 30 Mbps, 24 s'),
                            (516 * 10 ** 6, 'con el bitrate proporcional a los píxeles')):
            self.assertLessEqual(bytes_, limites['salidaBytes'], que)
            self.assertLessEqual(bytes_, caso.MAX_BAJAR, f'{que}: se baja entero y el criterio corre')

    def test_frontera_y_sin_modelo_de_color(self):
        self.assertEqual(casos.FRONTERAS['K1'], FRONTERA_4K)
        self.assertEqual(casos.FRONTERA_4K, FRONTERA_4K)
        self.assertEqual(f'{20e6 / (3840 * 2160 * 24):.2f}'.replace('.', ','), '0,10')
        self.assertIn('(0,10 bpp)', FRONTERA_4K)
        self.assertNotIn('K1', casos.MODELO_COLOR)
        self.assertEqual(caso.prerregistro('K1', {}), {})


if __name__ == '__main__':
    unittest.main()
