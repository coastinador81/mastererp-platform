"""Pruebas de driver.py (cliente MCP y montaje del humo) con el filmcraft-cli simulado, en cualquier plataforma.

Aquí el simulado se lanza directamente, sin el guardián (que solo corre en Linux aarch64 y prueban
test_guardia.py y test_humo.py): abrir y cerrar se inyectan, como hace el handler. Sin AWS ni red.
"""
import os
import shutil
import subprocess
import tempfile
import unittest

import filmcraft_falso
from apoyo import AQUI  # noqa: F401  (deja el motor en sys.path)

import driver
import mp4_check


class Driver(unittest.TestCase):
    def setUp(self):
        self.carpeta = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.carpeta, True)
        self.trabajo = os.path.join(self.carpeta, 'craft', 'work')
        for carpeta in ('inputs', 'out'):
            os.makedirs(os.path.join(self.trabajo, carpeta))
        for nombre in ('fondo.png', 'tono.wav'):
            with open(os.path.join(self.trabajo, 'inputs', nombre), 'wb') as fichero:
                fichero.write(b'sintetico')
        self.abiertos = []

    def abrir(self, extra, nombre):
        log = open(os.path.join(self.carpeta, nombre + '.log'), 'wb')  # noqa: SIM115
        self.addCleanup(log.close)
        proceso = subprocess.Popen([str(self.binario), 'mcp', *extra], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                   stderr=log, cwd=self.trabajo, start_new_session=True, bufsize=0)
        self.abiertos.append((nombre, extra))
        return proceso

    @staticmethod
    def cerrar(proceso):
        proceso.stdin.close()
        try:
            codigo = proceso.wait(timeout=3)
        except subprocess.TimeoutExpired:
            proceso.kill()
            codigo = proceso.wait()
        proceso.stdout.close()
        return codigo, True, 'entrada'

    def montar(self, plazo=5, plazo_exportar=5, **config):
        self.binario, _ = filmcraft_falso.escribir(os.path.join(self.carpeta, 'bin'), **config)
        recibo = {}
        try:
            driver.montar(self.abrir, self.cerrar, self.trabajo, recibo, plazo=plazo, plazo_exportar=plazo_exportar)
        except driver.ErrorMcp as error:
            return recibo, str(error)
        return recibo, None

    def test_humo_bien(self):
        recibo, error = self.montar()
        self.assertIsNone(error)
        self.assertEqual(self.abiertos,
                         [('montar', []), ('exportar', ['--project', f'{self.trabajo}/out/humo.fcproj'])])
        self.assertEqual((recibo['completed'], recibo['projectReopened'], recibo['offlineMedia'], recibo['salidas'],
                          recibo['finales']), (True, True, [], [0, 0], ['entrada', 'entrada']))
        self.assertEqual(recibo['secuencia'], {'durationFrames': 96, 'width': 1280, 'height': 720, 'frameRate': '24/1'})
        self.assertEqual(recibo['exportacion']['frames'], 96)
        self.assertEqual(set(recibo['fases']), {'montar', 'reabrir', 'exportar', 'cerrar'})
        self.assertTrue(mp4_check.comprobar(f'{self.trabajo}/out/humo.mp4')['ok'])

    def test_peticion_del_servidor_y_salida_distinta(self):
        recibo, error = self.montar(pide=True, salida=1)
        self.assertIsNone(error, 'el cliente contesta a roots/list y sigue')
        self.assertEqual(recibo['salidas'], [1, 1], 'el código de salida es un dato; lo juzga el handler')

    def test_fallos_del_motor(self):
        casos = {'offline': 'file.exportMedia: offlineMedia no está vacío (1)',
                 'offline_final': "file.exportMedia: offlineMedia no está vacío: ['/work/inputs/tono.wav']",
                 'sin_activa': 'project_inspect tras reabrir no tiene secuencia activa',
                 'error_export': 'acabó con error: encoder failed', 'basura': 'salida que no es JSON-RPC'}
        for clave, texto in casos.items():
            with self.subTest(clave=clave):
                recibo, error = self.montar(**{clave: True})
                self.assertIn(texto, error or '')
                self.assertFalse(recibo['completed'])
                self.assertEqual(len(recibo['salidas']), 1 if clave == 'basura' else 2, 'cada proceso se cierra')
        self.assertFalse(self.montar(sin_activa=True)[0]['projectReopened'])

    def test_exportacion_colgada_se_cancela(self):
        recibo, error = self.montar(plazo_exportar=0.5, colgado=True)
        self.assertIn('se canceló con jobs.cancel', error)
        self.assertTrue(recibo['projectReopened'])
        self.assertFalse(recibo['completed'])

    def test_motor_que_muere_o_no_responde(self):
        recibo, error = self.montar(muere_en='media_import')
        self.assertIn('media_import: filmcraft-cli cerró su salida', error)
        self.assertEqual(recibo['salidas'], [3])
        recibo, error = self.montar(plazo=1, cuelga_en='sequence_inspect')
        self.assertIn('sequence_inspect: filmcraft-cli no respondió en 1 s', error)
        self.assertEqual(len(recibo['salidas']), 1)

    def test_medio_que_falta(self):
        os.remove(os.path.join(self.trabajo, 'inputs', 'tono.wav'))
        recibo, error = self.montar()
        self.assertIn('media_import', error)
        self.assertIn('No such file', error)


if __name__ == '__main__':
    unittest.main()
