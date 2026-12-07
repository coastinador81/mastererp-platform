"""Pruebas de medida/documento.py (F2, paso 9, I4): el caso C0, sin red ni AWS.

Las entradas son las del humo (los mismos bytes que handler.png y handler.wav), el documento tiene la forma de
_control_document() y los comandos de _canonical_film_plan() (sus claves, las de contrato.py), el evento con unas
URL de ejemplo cumple el contrato, la secuencia da 96 fotogramas, todo es igual en cada run (uuid5) y cargar()
no deja pasar una entrada cambiada ni un documento tocado. plan.json no lleva ninguna URL.
"""
import json
import os
import pathlib
import shutil
import sys
import tempfile
import unittest

from apoyo import AQUI, cargar, simulado

import contrato
import driver

if str(AQUI / 'medida') not in sys.path:
    sys.path.insert(0, str(AQUI / 'medida'))
import documento  # noqa: E402

URL = f'https://{contrato.HOST_CUBO}/ejecuciones/1-1/C0/' + '{}?X-Amz-Signature=' + 'a' * 64


class Documento(unittest.TestCase):
    def setUp(self):
        self.carpeta = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.carpeta, True)

    def test_c0(self):
        plan = documento.preparar('C0', self.carpeta)
        self.assertEqual([(e['nombre'], e['pista'], e['relativePath'].rsplit('.', 1)[1]) for e in plan['entradas']],
                         [('imagen', 'V1', 'png'), ('audio', 'A1', 'wav')])
        control = plan['documento']
        self.assertEqual(set(control), contrato.DOCUMENTO)
        self.assertEqual((control['nativeProjectRelativePath'], control['outputRelativePath']),
                         (contrato.PROYECTO, contrato.SALIDA))
        ids = [c['id'] for c in control['commands']]
        self.assertEqual(ids, ['file.newSequence', 'media_import', 'timeline.place', 'timeline.place', 'file.saveAs',
                               'file.exportMedia'])
        for comando in control['commands']:
            self.assertEqual(set(comando['params']), contrato.CLAVES[comando['id']], comando['id'])
        nueva, colocar = control['commands'][0]['params'], control['commands'][2:4]
        self.assertEqual((nueva['width'], nueva['height'], nueva['fps'], type(nueva['fps'])), (1280, 720, 24.0, float))
        self.assertEqual([(p['params']['track'], p['params']['video'], p['params']['audio'], p['params']['seconds'],
                           p['params']['duration']) for p in colocar],
                         [('V1', True, False, 0.0, 4 * documento.TICKS), ('A1', False, True, 0.0, 4 * documento.TICKS)])
        self.assertEqual(control['commands'][1]['params']['paths'], [e['path'] for e in plan['entradas']])
        self.assertEqual(driver.fotogramas(control['commands'], nueva['fps']), plan['fotogramas'])
        self.assertEqual((plan['fotogramas'], plan['lienzo']), (96, {'ancho': 1280, 'alto': 720, 'fps': 24.0}))
        self.assertEqual(plan['controlSha256'], contrato.huella(control))
        texto = pathlib.Path(self.carpeta, documento.PLAN).read_text(encoding='utf-8')
        self.assertNotIn('https://', texto)
        self.assertNotIn('X-Amz-', texto)

    def test_el_evento_con_sus_url_cumple_el_contrato(self):
        plan = documento.preparar('C0', self.carpeta)
        evento = {'evento': 'montaje', 'dispatchId': documento.ident('C0', 'd'),
                  'attemptId': documento.ident('C0', 'a'),
                  'controlDocument': plan['documento'], 'controlSha256': plan['controlSha256'],
                  'inputs': [{'relativePath': e['relativePath'], 'expectedSha256': e['sha256'],
                              'expectedBytes': e['bytes'], 'getUrl': URL.format('entradas/' + e['relativePath']),
                              'assetId': e['assetId']} for e in plan['entradas']],
                  'expectedOutputs': [{'relativePath': r, 'putUrl': URL.format('salidas/' + r.rsplit('/')[-1])}
                                      for r in (contrato.SALIDA, contrato.PROYECTO, contrato.RECIBO)],
                  'cancelUrl': URL.format('marcas/cancelar'), 'limites': plan['limites']}
        self.assertIs(contrato.validar(evento), evento)
        self.assertLessEqual(plan['limites']['plazoSegundos'] + contrato.margen_subida(plan['limites']['salidaBytes']),
                             contrato.PLAZO_TOTAL)

    def test_las_entradas_son_las_del_humo(self):
        plan = documento.preparar('C0', self.carpeta)
        binario, sha = simulado(os.path.join(self.carpeta, 'bin'))
        handler = cargar(self.carpeta, binario, sha)
        for entrada, generar in zip(plan['entradas'], (handler.png, handler.wav)):
            ruta = os.path.join(self.carpeta, 'humo-' + entrada['nombre'])
            generar(ruta)
            with open(ruta, 'rb') as humo, open(os.path.join(self.carpeta, 'entradas', entrada['relativePath']),
                                                'rb') as caso:
                self.assertEqual(caso.read(), humo.read(), entrada['nombre'])
        self.assertEqual([e['bytes'] for e in plan['entradas']][1], 4 * 48000 * 2 + 44, 'WAV de 4 s mono a 16 bits')

    def test_igual_en_cada_run_y_cargar_lo_comprueba(self):
        primero = documento.preparar('C0', self.carpeta)
        otra = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, otra, True)
        self.assertEqual(documento.preparar('C0', otra), primero, 'uuid5 y bytes fijos')
        self.assertEqual(documento.cargar('C0', self.carpeta), json.loads(json.dumps(primero)))
        with open(os.path.join(self.carpeta, 'entradas', primero['entradas'][1]['relativePath']), 'r+b') as fichero:
            fichero.seek(100)
            fichero.write(b'\x01')
        with self.assertRaisesRegex(ValueError, 'la entrada audio cambió'):
            documento.cargar('C0', self.carpeta)
        ruta = os.path.join(otra, documento.PLAN)
        plan = json.loads(pathlib.Path(ruta).read_text(encoding='utf-8'))
        plan['documento']['commands'][0]['params']['fps'] = 25.0
        pathlib.Path(ruta).write_text(json.dumps(plan), encoding='utf-8')
        with self.assertRaisesRegex(ValueError, 'el sha256 no es el del documento'):
            documento.cargar('C0', otra)
        with self.assertRaisesRegex(ValueError, 'es de otro caso'):
            documento.cargar('C9', self.carpeta)


if __name__ == '__main__':
    unittest.main()
