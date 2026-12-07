"""Pruebas de medida/documento.py para A1 y A2 (F2, I1a), sin red, ffmpeg ni AWS.

Los vectores son ficheros de prueba con un manifiesto como el de vectores.py (lo de verdad lo prueba la autoprueba
en la herramienta). El documento tiene la forma de _control_document() (las claves de contrato.DOCUMENTO) y los
comandos de _canonical_film_plan() (sus claves, las de contrato.CLAVES): una media_import con las 3 rutas y un
timeline.place por clip en V1, a 0, 8 y 16 s y de 8 s en ticks; en A1, vídeo sin audio, como el adaptador; en
A2, vídeo y audio, como F2-4. El evento con unas URL de ejemplo cumple el contrato, la secuencia da 576 fotogramas
y plan.json no lleva URL. preparar() no usa un vector que no case con su manifiesto o con el catálogo. El plan de
C0 no cambia con I1a (su controlSha256, fijado aquí). Desde I1b-2a, vectores_falsos() da los vectores de cualquier caso
(los de 3 clips, con los mismos bytes que antes) y, en los de casos.SEPARABILIDAD, el previo de sus fuentes (PREVIO);
sus pruebas con R2c, en tests/test_casos_tintes.py.
"""
import hashlib
import json
import os
import pathlib
import shutil
import sys
import tempfile
import unittest

from apoyo import AQUI

import contrato
import driver

if str(AQUI / 'medida') not in sys.path:
    sys.path.insert(0, str(AQUI / 'medida'))
import casos  # noqa: E402
import documento  # noqa: E402

URL = f'https://{contrato.HOST_CUBO}/ejecuciones/1-1/A2/' + '{}?X-Amz-Signature=' + 'b' * 64
C0_CONTROL = '424e1cf3f10a644591c22ff07d5737c709dfb6ddc0349a16636b153fcadc690e'
# El previo de las fuentes de un caso de casos.SEPARABILIDAD (vectores.previo), de ejemplo: cumple y sin congelados.
PREVIO = {'dMinFuentes': 29.8442, 'par': [2, 15], 'radio': 14.9221, 'peor': 2.2207,
          'peorEn': {'clip': 5, 'fotograma': 84}, 'margen': 6.7196, 'cumple': True,
          'congelados': dict.fromkeys(('0.001', '0.0011', '0.0012', '0.0013', '0.0015', '0.002'), 0),
          'congeladosPorClip': []}


def vectores_falsos(carpeta, caso, cambiar=None, previo=PREVIO):
    """Los «MP4» de prueba de los vectores del caso y su manifiesto, como los deja vectores.py (en los casos de
    casos.SEPARABILIDAD, con previo como separabilidadFuente, si no es None); cambiar(clip) toca la entrada del
    manifiesto. En los casos de 3 clips, los mismos bytes y el mismo manifiesto que antes de I1b-2a."""
    destino = os.path.join(carpeta, 'vectores')
    os.makedirs(destino, exist_ok=True)
    clips = []
    for n, clip in enumerate(casos.CASOS[caso]['vectores']):
        datos = f'vector {caso} {clip["nombre"]} '.encode() * (100 + n)
        pathlib.Path(destino, clip['nombre'] + '.mp4').write_bytes(datos)
        entrada = {'nombre': clip['nombre'], 'fichero': clip['nombre'] + '.mp4', 'bytes': len(datos),
                   'sha256': hashlib.sha256(datos).hexdigest(), 'segundos': clip['segundos'],
                   'fotogramas': clip['segundos'] * 24, 'tinte': clip['tinte'], 'hz': clip['hz'], 'dbfs': clip['dbfs'],
                   **({'receta': clip['receta']} if 'receta' in clip else {}), 'ms': 1}
        clips.append(cambiar(entrada) if cambiar else entrada)
    manifiesto = {'caso': caso, 'ffmpeg': 'ffmpeg version x', 'parametros': {}, 'clips': clips}
    if caso in casos.SEPARABILIDAD and previo is not None:
        manifiesto['separabilidadFuente'] = previo
    pathlib.Path(destino, 'manifiesto.json').write_text(json.dumps(manifiesto), encoding='utf-8')


class DocumentoA(unittest.TestCase):
    def setUp(self):
        self.carpeta = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.carpeta, True)

    def preparar(self, caso):
        vectores_falsos(self.carpeta, caso)
        return documento.preparar(caso, self.carpeta)

    def test_forma_de_control_document_y_comandos_del_adaptador(self):
        for caso, audio in (('A1', False), ('A2', True)):
            with self.subTest(caso=caso):
                plan = self.preparar(caso)
                control = plan['documento']
                self.assertEqual(set(control), contrato.DOCUMENTO)
                self.assertEqual((control['schemaVersion'], control['nativeProjectRelativePath'],
                                  control['outputRelativePath']), (1, contrato.PROYECTO, contrato.SALIDA))
                ids = [c['id'] for c in control['commands']]
                self.assertEqual(ids, ['file.newSequence', 'media_import'] + ['timeline.place'] * 3
                                 + ['file.saveAs', 'file.exportMedia'])
                for comando in control['commands']:
                    self.assertEqual(set(comando['params']), contrato.CLAVES[comando['id']], comando['id'])
                colocar = [c['params'] for c in control['commands'] if c['id'] == 'timeline.place']
                self.assertEqual([(p['track'], p['seconds'], type(p['seconds']), p['duration'], p['video'], p['audio'])
                                  for p in colocar],
                                 [('V1', 8.0 * i, float, 8 * documento.TICKS, True, audio) for i in range(3)])
                self.assertEqual([p['item'] for p in colocar], [f'asset:{e["assetId"]}' for e in plan['entradas']])
                self.assertEqual(control['commands'][1]['params']['paths'], [e['path'] for e in plan['entradas']])
                nueva = control['commands'][0]['params']
                self.assertEqual(driver.fotogramas(control['commands'], nueva['fps']), 576)
                self.assertEqual((plan['fotogramas'], plan['lienzo'], plan['limites']),
                                 (576, {'ancho': 1280, 'alto': 720, 'fps': 24.0}, casos.LIMITES_3X8))
                self.assertEqual(plan['controlSha256'], contrato.huella(control))
                self.assertEqual([e['relativePath'].rsplit('.', 1)[1] for e in plan['entradas']], ['mp4'] * 3)
                texto = pathlib.Path(self.carpeta, documento.PLAN).read_text(encoding='utf-8')
                self.assertNotIn('https://', texto)

    def test_a1_y_a2_solo_cambian_el_audio_de_cada_place(self):
        a1 = self.preparar('A1')['documento']['commands']
        otra = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, otra, True)
        vectores_falsos(otra, 'A2')
        a2 = documento.preparar('A2', otra)['documento']['commands']
        quitar = ('item', 'audio', 'paths')
        self.assertEqual([{k: v for k, v in c['params'].items() if k not in quitar} for c in a1],
                         [{k: v for k, v in c['params'].items() if k not in quitar} for c in a2])

    def test_el_evento_cumple_el_contrato(self):
        for caso in ('A1', 'A2'):
            with self.subTest(caso=caso):
                plan = self.preparar(caso)
                evento = {'evento': 'montaje', 'dispatchId': documento.ident(caso, 'd'),
                          'attemptId': documento.ident(caso, 'a'), 'controlDocument': plan['documento'],
                          'controlSha256': plan['controlSha256'],
                          'inputs': [{'relativePath': e['relativePath'], 'expectedSha256': e['sha256'],
                                      'expectedBytes': e['bytes'], 'getUrl': URL.format('entradas/' + e['relativePath']),
                                      'assetId': e['assetId']} for e in plan['entradas']],
                          'expectedOutputs': [{'relativePath': r, 'putUrl': URL.format('salidas/' + r.rsplit('/')[-1])}
                                              for r in (contrato.SALIDA, contrato.PROYECTO, contrato.RECIBO)],
                          'cancelUrl': URL.format('marcas/cancelar'), 'limites': plan['limites']}
                self.assertIs(contrato.validar(evento), evento)

    def test_igual_en_cada_run_y_cargar_lo_comprueba(self):
        primero = self.preparar('A2')
        self.assertEqual(documento.preparar('A2', self.carpeta), primero, 'uuid5 y los mismos vectores')
        self.assertEqual(documento.cargar('A2', self.carpeta), json.loads(json.dumps(primero)))
        with open(os.path.join(self.carpeta, 'entradas', primero['entradas'][2]['relativePath']), 'ab') as fichero:
            fichero.write(b'x')
        with self.assertRaisesRegex(ValueError, 'la entrada clip3 cambió'):
            documento.cargar('A2', self.carpeta)

    def test_vectores_que_no_valen(self):
        with self.assertRaisesRegex(ValueError, 'faltan los vectores de A2'):
            documento.preparar('A2', self.carpeta)
        vectores_falsos(self.carpeta, 'A1')
        with self.assertRaisesRegex(ValueError, 'los vectores son de otro caso'):
            documento.preparar('A2', self.carpeta)
        vectores_falsos(self.carpeta, 'A2', lambda c: {**c, 'hz': c['hz'] + 1} if c['nombre'] == 'clip2' else c)
        with self.assertRaisesRegex(ValueError, 'el vector clip2 no es el del catálogo'):
            documento.preparar('A2', self.carpeta)
        vectores_falsos(self.carpeta, 'A2', lambda c: {**c, 'sha256': '0' * 64} if c['nombre'] == 'clip1' else c)
        with self.assertRaisesRegex(ValueError, 'el vector clip1 no es el de su manifiesto'):
            documento.preparar('A2', self.carpeta)

    def test_c0_no_cambia(self):
        plan = documento.preparar('C0', self.carpeta)
        self.assertEqual(plan['controlSha256'], C0_CONTROL, 'el documento de C0 es el mismo que antes de I1a')
        self.assertFalse(os.path.exists(os.path.join(self.carpeta, 'vectores')), 'C0 no necesita vectores')


if __name__ == '__main__':
    unittest.main()
