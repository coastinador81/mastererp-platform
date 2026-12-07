"""Pruebas de medida/vectores.py (F2, I1a) sin ffmpeg: el comando de cada clip lleva los parámetros de F0.6 y lo que
se fija aquí para que salgan iguales en cada run, y generar() deja su manifiesto con bytes y sha256. Que los
ficheros de verdad cumplan F0.6 (ffprobe) y salgan iguales dos veces lo prueba la autoprueba, en la herramienta.
Desde I1b-1a, el level y el bitrate van por lienzo (720p como antes; 1080p con 4.0 y 1.946 kb/s; otro lienzo, sin
vectores) y el manifiesto lleva los del lienzo, con sus parámetros (generar() de A2 y de R1: el de R1, el de 1080p,
con el texto entero de su vídeo literal, no el de 720p); que A1 y A2 no cambian lo fija además
tests/test_casos_e2.py. Desde I1b-1b, el de 4K: 5.1 y 7.785 kb/s (los 865 kb/s de 720p por 9, un SUPUESTO), con el
argv, el texto de su vídeo y generar() de K1.
"""
import contextlib
import hashlib
import io
import json
import pathlib
import shutil
import sys
import tempfile
import unittest
from unittest import mock

from apoyo import AQUI

if str(AQUI / 'medida') not in sys.path:
    sys.path.insert(0, str(AQUI / 'medida'))
import casos  # noqa: E402
import vectores  # noqa: E402


def valor(argv, opcion):
    return argv[argv.index(opcion) + 1]


class Comando(unittest.TestCase):
    def test_parametros_de_f06(self):
        argv = vectores.comando(casos.CLIPS_3X8[1], 1, 1280, 720, 24, 1, '/caso/vectores/clip2.mp4')
        pedido = {'-c:v': 'libx264', '-profile:v': 'high', '-level:v': '3.1', '-b:v': '865k', '-pix_fmt': 'yuv420p',
                  '-color_range': 'tv', '-colorspace': 'bt709', '-color_primaries': 'bt709', '-color_trc': 'bt709',
                  '-fps_mode': 'cfr', '-c:a': 'aac', '-profile:a': 'aac_low', '-ar': '48000', '-ac': '2',
                  '-x264-params': 'keyint=48:min-keyint=48:scenecut=0:bframes=2:b-adapt=0', '-threads:v': '4',
                  '-filter_threads': '1', '-map_metadata': '-1', '-fflags': '+bitexact', '-flags:v': '+bitexact',
                  '-flags:a': '+bitexact'}
        for opcion, esperado in pedido.items():
            self.assertEqual(valor(argv, opcion), esperado, opcion)
        for sin in ('-maxrate', '-bufsize', '-movflags'):
            self.assertNotIn(sin, argv, 'sin VBV (no determinista con hilos) y el moov al final')
        imagen = argv[argv.index('-i') + 1]
        self.assertTrue(imagen.startswith('testsrc2=size=1280x720:rate=24/1:duration=8,'), imagen)
        self.assertIn('drawbox=x=0:y=0:w=iw:h=ih:color=lime@0.35:t=fill', imagen)
        self.assertIn('noise=alls=6:allf=t:all_seed=1001', imagen)
        self.assertIn('setparams=range=tv:color_primaries=bt709:color_trc=bt709:colorspace=bt709', imagen)
        sonido = argv[len(argv) - argv[::-1].index('-i')]
        seno = f'{vectores.amplitud(-24.0)}*sin(2*PI*660*t)'
        self.assertEqual(sonido, f'aevalsrc=exprs={seno}|{seno}:s=48000:d=8')
        self.assertAlmostEqual(vectores.amplitud(-24.0), 10 ** (-24 / 20), places=6)
        self.assertEqual(argv[-1], '/caso/vectores/clip2.mp4')

    def test_ciclos_enteros(self):
        with self.assertRaisesRegex(ValueError, 'número entero de ciclos'):
            vectores.comando({**casos.CLIPS_3X8[0], 'hz': 440.1}, 0, 1280, 720, 24, 1, '/x.mp4')

    def test_level_y_bitrate_por_lienzo(self):
        argv = vectores.comando(casos.CLIPS_3X8[2], 2, 1920, 1080, 24, 1, '/caso/vectores/clip3.mp4')
        self.assertEqual((valor(argv, '-level:v'), valor(argv, '-b:v'), valor(argv, '-threads:v')), ('4.0', '1946k', '4'))
        self.assertTrue(argv[argv.index('-i') + 1].startswith('testsrc2=size=1920x1080:rate=24/1:duration=8,'))
        self.assertEqual(vectores.LIENZOS[(1920, 1080, 24, 1)]['kbps'], round(865 * 1920 * 1080 / (1280 * 720)))
        self.assertTrue(vectores.LIENZOS[(1920, 1080, 24, 1)]['origen'].startswith('SUPUESTO'))
        self.assertEqual(vectores.PARAMETROS['video'], 'H.264 High 3.1, 24/1 CFR, yuv420p, BT.709 limitado, 865 kb/s de '
                                                       'media sin VBV, GOP 48 cerrado, 2 B-frames, 4 hilos de x264')
        self.assertIn('H.264 High 4.0, 24/1 CFR', vectores.parametros(1920, 1080, 24, 1)['video'])
        for lienzo in ((2560, 1440, 24, 1), (1280, 720, 25, 1)):  # sin decidir su level y su bitrate, sin vectores
            with self.subTest(lienzo=lienzo), self.assertRaises(KeyError):
                vectores.comando(casos.CLIPS_3X8[0], 0, *lienzo, '/x.mp4')

    def test_el_lienzo_de_4k(self):
        argv = vectores.comando(casos.CLIPS_3X8[0], 0, 3840, 2160, 24, 1, '/caso/vectores/clip1.mp4')
        self.assertEqual((valor(argv, '-level:v'), valor(argv, '-b:v'), valor(argv, '-threads:v')),
                         ('5.1', '7785k', '4'))
        self.assertTrue(argv[argv.index('-i') + 1].startswith('testsrc2=size=3840x2160:rate=24/1:duration=8,'))
        de_720p = vectores.comando(casos.CLIPS_3X8[0], 0, 1280, 720, 24, 1, '/caso/vectores/clip1.mp4')
        distintos = [i for i, (a, b) in enumerate(zip(argv, de_720p)) if a != b]
        self.assertEqual((len(argv), [argv[i - 1] for i in distintos]), (len(de_720p), ['-i', '-level:v', '-b:v']),
                         'frente a 720p, solo cambian la imagen, el level y los kb/s')
        self.assertEqual(argv[distintos[0]], de_720p[distintos[0]].replace('size=1280x720:', 'size=3840x2160:'),
                         'la imagen, solo en su tamaño')
        lienzo = vectores.LIENZOS[(3840, 2160, 24, 1)]
        self.assertEqual((lienzo['level'], lienzo['kbps']), ('5.1', round(865 * 9)))
        self.assertEqual(lienzo['kbps'], round(865 * 3840 * 2160 / (1280 * 720)),
                         'los 865 kb/s de 720p por los píxeles')
        self.assertEqual(lienzo['origen'], 'SUPUESTO: los 865 kb/s de 720p por los píxeles (×9); el Veo de 4K no '
                                           'existe (Veo no da 4K nativo)')
        self.assertEqual(vectores.parametros(3840, 2160, 24, 1)['video'],
                         'H.264 High 5.1, 24/1 CFR, yuv420p, BT.709 limitado, 7785 kb/s de media sin VBV, GOP 48 '
                         'cerrado, 2 B-frames, 4 hilos de x264')


class Generar(unittest.TestCase):
    def setUp(self):
        self.carpeta = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.carpeta, True)

    def generar(self, caso):
        """generar(caso) con un ffmpeg falso (cada clip, su ruta tres veces): (el argv de cada clip, el manifiesto
        guardado, que es el que devuelve)."""
        hechos = []

        def correr(argv, check):
            hechos.append(argv)
            pathlib.Path(argv[-1]).write_bytes(argv[-1].encode() * 3)
        with mock.patch.object(vectores, 'version', return_value='ffmpeg version 7.1.5-0+deb13u1 x'):
            manifiesto = vectores.generar(caso, self.carpeta, correr)
        guardado = json.loads(pathlib.Path(self.carpeta, 'vectores', 'manifiesto.json').read_text(encoding='utf-8'))
        self.assertEqual(guardado, json.loads(json.dumps(manifiesto)))
        return hechos, guardado

    def test_manifiesto_con_bytes_y_sha256(self):
        hechos, guardado = self.generar('A2')
        self.assertEqual(len(hechos), 3)
        self.assertEqual((guardado['caso'], guardado['ffmpeg'], guardado['parametros']),
                         ('A2', 'ffmpeg version 7.1.5-0+deb13u1 x', vectores.PARAMETROS))
        self.assertEqual(guardado['lienzo'], {'ancho': 1280, 'alto': 720, 'fps': '24/1', 'level': '3.1', 'kbps': 865,
                                              'origen': 'F0.6: lo que registró del Veo de 720p'})
        for clip, pedido in zip(guardado['clips'], casos.CLIPS_3X8):
            datos = pathlib.Path(self.carpeta, 'vectores', clip['fichero']).read_bytes()
            self.assertEqual((clip['bytes'], clip['sha256']), (len(datos), hashlib.sha256(datos).hexdigest()))
            self.assertEqual({k: clip[k] for k in ('nombre', 'tinte', 'hz', 'dbfs', 'segundos')},
                             {k: pedido[k] for k in ('nombre', 'tinte', 'hz', 'dbfs', 'segundos')})
            self.assertEqual(clip['fotogramas'], 192)

    def test_r1_con_el_lienzo_y_los_parametros_de_1080p(self):
        hechos, guardado = self.generar('R1')
        self.assertEqual([(valor(argv, '-level:v'), valor(argv, '-b:v')) for argv in hechos], [('4.0', '1946k')] * 3)
        self.assertEqual(guardado['lienzo'], {'ancho': 1920, 'alto': 1080, 'fps': '24/1', 'level': '4.0', 'kbps': 1946,
                                              'origen': 'SUPUESTO: los 865 kb/s de 720p por los píxeles (×2,25); el '
                                                        'Veo de 1080p no está medido'})
        self.assertEqual(guardado['parametros']['video'],
                         'H.264 High 4.0, 24/1 CFR, yuv420p, BT.709 limitado, 1946 kb/s de media sin VBV, GOP 48 '
                         'cerrado, 2 B-frames, 4 hilos de x264', 'el texto entero de 1080p, literal: ni el de 720p ni '
                         'sus kb/s')

    def test_k1_con_el_lienzo_y_los_parametros_de_4k(self):
        hechos, guardado = self.generar('K1')
        self.assertEqual([(valor(argv, '-level:v'), valor(argv, '-b:v')) for argv in hechos], [('5.1', '7785k')] * 3)
        self.assertEqual([argv[argv.index('-i') + 1].split(',')[0] for argv in hechos],
                         ['testsrc2=size=3840x2160:rate=24/1:duration=8'] * 3)
        self.assertEqual(guardado['lienzo'], {'ancho': 3840, 'alto': 2160, 'fps': '24/1', 'level': '5.1', 'kbps': 7785,
                                              'origen': 'SUPUESTO: los 865 kb/s de 720p por los píxeles (×9); el Veo '
                                                        'de 4K no existe (Veo no da 4K nativo)'})
        self.assertEqual(guardado['parametros'], vectores.parametros(3840, 2160, 24, 1))
        self.assertEqual([c['fotogramas'] for c in guardado['clips']], [192] * 3)

    def test_c0_no_lleva_vectores_y_argumentos(self):
        with self.assertRaisesRegex(ValueError, 'no lleva vectores'):
            vectores.generar('C0', self.carpeta)
        salida = io.StringIO()
        with contextlib.redirect_stdout(salida):
            self.assertEqual(vectores.main(['vectores.py', 'C0', self.carpeta]), 0)
        self.assertEqual(json.loads(salida.getvalue()), {'caso': 'C0', 'vectores': 'no lleva'})
        with contextlib.redirect_stderr(io.StringIO()):
            self.assertEqual(vectores.main(['vectores.py', 'C9', self.carpeta]), 2)
            self.assertEqual(vectores.main(['vectores.py']), 2)


if __name__ == '__main__':
    unittest.main()
