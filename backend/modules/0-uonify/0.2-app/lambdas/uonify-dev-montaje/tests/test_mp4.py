"""Pruebas de mp4_check.py con MP4 sintéticos (mp4_sintetico.py, la estructura de FilmCraft), sin ffmpeg ni red.

Además de las medidas, que las muestras de vídeo existen: los tres casos que encontró el revisor (un mdat vacío
con un stsz grande, 96 muestras de 0 bytes y un vídeo sin stco) tienen que fallar.
"""
import contextlib
import io
import json
import os
import shutil
import struct
import tempfile
import unittest

import mp4_sintetico
from apoyo import AQUI  # noqa: F401  (deja el motor en sys.path)

import mp4_check


class Mp4(unittest.TestCase):
    def setUp(self):
        self.carpeta = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.carpeta, True)

    def fichero(self, datos, nombre='humo.mp4'):
        ruta = os.path.join(self.carpeta, nombre)
        with open(ruta, 'wb') as salida:
            salida.write(datos)
        return ruta

    def comprobar(self, datos, **esperado):
        return mp4_check.comprobar(self.fichero(datos), **esperado)

    def test_bien(self):
        recibo = self.comprobar(mp4_sintetico.construir())
        self.assertTrue(recibo['ok'], recibo['fallos'])
        self.assertEqual(recibo['cajas'], ['ftyp', 'free', 'mdat', 'moov'])
        self.assertEqual({k: recibo['video'][k] for k in ('codec', 'ancho', 'alto', 'muestras', 'segundos', 'fps',
                                                          'bytesMuestras', 'trozos')},
                         {'codec': 'avc1', 'ancho': 1280, 'alto': 720, 'muestras': 96, 'segundos': 4.0, 'fps': 24.0,
                          'bytesMuestras': 9600, 'trozos': 4})
        self.assertEqual({k: recibo['audio'][k] for k in ('codec', 'hz', 'canales')},
                         {'codec': 'mp4a', 'hz': 48000, 'canales': 2})
        self.assertEqual(recibo['mdatBytes'], 9600 + recibo['audio']['bytesMuestras'], 'el mdat lleva justo las muestras')

    def test_co64_y_varias_entradas_de_stsc(self):  # 100 muestras: 4 trozos de 24 y uno de 4
        for tabla in (b'stco', b'co64'):
            with self.subTest(tabla=tabla):
                recibo = self.comprobar(mp4_sintetico.construir(fps=25, muestras=100, tabla=tabla), fps=25, muestras=100)
                self.assertTrue(recibo['ok'], recibo['fallos'])
                self.assertEqual((recibo['video']['trozos'], recibo['video']['bytesMuestras']), (5, 10_000))

    def test_sin_muestras_de_verdad(self):  # los tres casos del revisor, que antes daban ok
        casos = {'mdat vacío con stsz grande': (mp4_sintetico.construir(mdat=b''), (
                     '4 de 4 trozos de vídeo caen fuera de los mdat de primer nivel',
                     'las muestras de vídeo suman 9600 bytes y los mdat solo 0')),
                 '96 muestras de 0 bytes': (mp4_sintetico.construir(tam=0), (
                     'las muestras de vídeo suman 0 bytes (stsz)',)),
                 'sin stco': (mp4_sintetico.construir(tabla=None), (
                     'la pista de vídeo no tiene stco ni co64: no se sabe dónde están sus muestras',))}
        for caso, (datos, textos) in casos.items():
            with self.subTest(caso=caso):
                recibo = self.comprobar(datos)
                self.assertFalse(recibo['ok'])
                self.assertEqual(recibo['fallos'], list(textos))

    def test_trozos_que_no_reparten_las_muestras(self):
        stsc = struct.pack('>II', 0, 1) + struct.pack('>3I', 1, 24, 1)
        stco = struct.pack('>II', 0, 2) + struct.pack('>2I', 100, 2500)
        self.assertEqual(mp4_check.trozos(stsc, stco, 4, [100] * 48), [(100, 2400), (2500, 2400)])
        with self.assertRaisesRegex(ValueError, 'reparten 48 muestras y stsz tiene 96'):
            mp4_check.trozos(stsc, stco, 4, [100] * 96)
        with self.assertRaisesRegex(ValueError, 'más de'):  # un stsz roto no pide una lista enorme
            mp4_check.tamanos(struct.pack('>III', 0, 1, mp4_check.MUESTRAS_MAXIMAS + 1))

    def test_version_1_sin_audio_y_otras_medidas(self):
        recibo = self.comprobar(mp4_sintetico.construir(1920, 1080, 25, 200, audio=False, version=1),
                                ancho=1920, alto=1080, fps=25, muestras=200)
        self.assertTrue(recibo['ok'], recibo['fallos'])
        self.assertIsNone(recibo['audio'])

    def test_tolerancia_de_un_fotograma(self):
        for muestras in (95, 97):
            with self.subTest(muestras=muestras):
                self.assertTrue(self.comprobar(mp4_sintetico.construir(muestras=muestras))['ok'])

    def test_cada_fallo(self):
        casos = {'el vídeo es hvc1 y se espera avc1': mp4_sintetico.construir(codec=b'hvc1'),
                 'el vídeo es de 1920×1080': mp4_sintetico.construir(1920, 1080),
                 'el vídeo tiene 90 muestras': mp4_sintetico.construir(muestras=90),
                 'el vídeo va a 25.0 fps': mp4_sintetico.construir(fps=25, muestras=100),
                 'MP4 fragmentado': mp4_sintetico.construir(fragmentado=True)}
        for texto, datos in casos.items():
            with self.subTest(texto=texto):
                recibo = self.comprobar(datos)
                self.assertFalse(recibo['ok'])
                self.assertTrue(any(texto in x for x in recibo['fallos']), recibo['fallos'])
        self.assertTrue(any('dura 3.75 s' in x for x in self.comprobar(mp4_sintetico.construir(muestras=90))['fallos']))

    def test_ficheros_rotos(self):
        bueno = mp4_sintetico.construir()
        sin_moov = bueno[:bueno.index(b'moov') - 4]
        casos = {'no se puede leer el MP4': bueno[:-7], 'faltan las cajas moov': sin_moov,
                 'no tiene pista de vídeo': sin_moov + mp4_sintetico.caja(b'moov', b''),
                 'se sale de su sitio': b'\x00\x00\x10\x00ftyp' + bytes(8)}
        for texto, datos in casos.items():
            with self.subTest(texto=texto):
                recibo = self.comprobar(datos)
                self.assertFalse(recibo['ok'])
                self.assertTrue(any(texto in x for x in recibo['fallos']), recibo['fallos'])
        recibo = mp4_check.comprobar(os.path.join(self.carpeta, 'no-existe.mp4'))
        self.assertIn('FileNotFoundError', recibo['fallos'][0])

    def test_main(self):
        ruta = self.fichero(mp4_sintetico.construir())
        with contextlib.redirect_stdout(io.StringIO()) as salida:
            self.assertEqual(mp4_check.main(['mp4_check.py', ruta]), 0)
        self.assertTrue(json.loads(salida.getvalue())['ok'])
        with contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(mp4_check.main(['mp4_check.py', ruta, '1920', '1080', '24', '96']), 1)
        with contextlib.redirect_stderr(io.StringIO()):
            for argv in ([], [ruta, '1280'], [ruta, 'a', 'b', 'c', 'd']):
                self.assertEqual(mp4_check.main(['mp4_check.py', *argv]), 2, argv)


if __name__ == '__main__':
    unittest.main()
