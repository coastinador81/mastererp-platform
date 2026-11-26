"""Pruebas de medida/vectores.py (F2, I1a) sin ffmpeg: el comando de cada clip lleva los parámetros de F0.6 y lo que
se fija aquí para que salgan iguales en cada run, y generar() deja su manifiesto con bytes y sha256. Que los
ficheros de verdad cumplan F0.6 (ffprobe) y salgan iguales dos veces lo prueba la autoprueba, en la herramienta.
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


class Generar(unittest.TestCase):
    def setUp(self):
        self.carpeta = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.carpeta, True)

    def test_manifiesto_con_bytes_y_sha256(self):
        hechos = []

        def correr(argv, check):
            hechos.append(argv)
            pathlib.Path(argv[-1]).write_bytes(argv[-1].encode() * 3)
        with mock.patch.object(vectores, 'version', return_value='ffmpeg version 7.1.5-0+deb13u1 x'):
            manifiesto = vectores.generar('A2', self.carpeta, correr)
        self.assertEqual(len(hechos), 3)
        guardado = json.loads(pathlib.Path(self.carpeta, 'vectores', 'manifiesto.json').read_text(encoding='utf-8'))
        self.assertEqual(guardado, json.loads(json.dumps(manifiesto)))
        self.assertEqual((guardado['caso'], guardado['ffmpeg'], guardado['parametros']),
                         ('A2', 'ffmpeg version 7.1.5-0+deb13u1 x', vectores.PARAMETROS))
        for clip, pedido in zip(guardado['clips'], casos.CLIPS_3X8):
            datos = pathlib.Path(self.carpeta, 'vectores', clip['fichero']).read_bytes()
            self.assertEqual((clip['bytes'], clip['sha256']), (len(datos), hashlib.sha256(datos).hexdigest()))
            self.assertEqual({k: clip[k] for k in ('nombre', 'tinte', 'hz', 'dbfs', 'segundos')},
                             {k: pedido[k] for k in ('nombre', 'tinte', 'hz', 'dbfs', 'segundos')})
            self.assertEqual(clip['fotogramas'], 192)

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
