"""Pruebas de los casos de E2 en I1b-1a (R1 y R1n2: los 3 clips de A2 a 1920×1080), sin red, ffmpeg ni AWS.

- R1 y R1n2: lo esperado con la regla de generalización que vio revision-videos (F2-e2-i1b-revision-videos.json,
  punto 1): 1920×1080, 24/1, 576±1 fotogramas, cortes 191|192 y 383|384, control a 0,5, 8,5, 16,5 y 23,5 s, los
  tonos de A2 y CI-6 en avc1/High/4.1 (FilmCraft elige 4.1 a 1080p24; el level por lienzo es de I1b-1b). Sus
  límites (300 s, 256 MiB, 256 ficheros y 256 hilos; R1n2, además, 2 núcleos) valen para contrato.validar, sobre el
  evento armado con documento.preparar y vectores falsos, y para el guardián (exec_guard.ajustes_hijo).
- _clips() generalizada: el inicio acumulado y segundos·num/den fotogramas, que tiene que ser entero.
- La regex de la entrada «caso» del job medida (uonify-montaje-medida.yml) es exactamente el catálogo, y su
  descripción nombra cada caso.
- A1, A2 y C0 no cambian: lo esperado, las colocaciones, los límites, los tramos de audio, el documento de control
  (con los vectores falsos de test_documento_a) y el comando de ffmpeg de cada vector, con las huellas de antes de
  I1b-1a (499491d), fijadas aquí.
- La frontera (visto con condiciones de revision-videos), un dato sin puerta de cada caso de E2, en casos.FRONTERAS
  (aparte del catálogo cerrado): R1 y R1n2 llevan la de 1080p, copiada aquí a mano; A1, A2 y C0 no la llevan, y ni
  su definición ni lo esperado de ningún caso la incluyen (las huellas de arriba no la ven: por eso esta prueba).
"""
import hashlib
import json
import re
import shutil
import sys
import tempfile
import unittest

from apoyo import AQUI
from test_ci import FLUJO
from test_documento_a import URL, vectores_falsos

import contrato
import exec_guard

if str(AQUI / 'medida') not in sys.path:
    sys.path.insert(0, str(AQUI / 'medida'))
import casos  # noqa: E402
import documento  # noqa: E402
import vectores  # noqa: E402

# sha256 del JSON canónico de cada cosa, en 499491d (antes de I1b-1a).
ANTES = {
    'C0': {'esperado': '48e6aeed888ee2b2c53557883fc77ac4ab6e3c3cb4ac89335d8ad4079b536fab',
           'entradas': 'da279d3f65a5e16a99b7b2ace0d3a57529cca08a07e29d7805071aba79699956',
           'limites': '2d7f5346283102d22b8c10ae764e448dde164a028e42dcb33e065642c78ea9dd',
           'tramos': 'd7912ef67a324bdcae50cd3e771ad6e177012e3c748eb5c24b9d08588f59c5aa',
           'controlSha256': '424e1cf3f10a644591c22ff07d5737c709dfb6ddc0349a16636b153fcadc690e'},
    'A1': {'esperado': '12189cfecca2df55ab6962940ee811c027f3618d28176ef80caf697e0862c534',
           'entradas': 'f1830d97d01446600e540a748b0d427f6a6c3723ed21d160c1e01e3d3d6e16e3',
           'limites': '17025ed8cd671b004364b065bfcfb642d267c0a94906acf4c633e2ff8a33764a',
           'tramos': '4f53cda18c2baa0c0354bb5f9a3ecbe5ed12ab4d8e11ba873c2f11161202b945',
           'controlSha256': '7ff26869ebc49652ade15909935f667014c82d7442dd8b08f3cbc14fb35a4cb8'},
    'A2': {'esperado': '7f33063107cb6ff1ec5d6c0a7e82c66706440358c4e04c2a6287a85fb6e9656c',
           'entradas': '94e5a08b32e8e88603497abc7f162b0b41fc9cc4f18b11a67491cf8a30b9941e',
           'limites': '17025ed8cd671b004364b065bfcfb642d267c0a94906acf4c633e2ff8a33764a',
           'tramos': '7baee2731a85f4c77ba0408230742c919b1db835e25fb0e3796f33e26142cb50',
           'controlSha256': '121399407f63d77f9ca6aa2ef507092b481fc4ba3054ebfbf93775ec62d08e65'},
}
ARGV_720P = ['2d64cc6e0acee5b29a1a7a96e621623c04a431021ebecb337beae1a9313aed2d',  # el ffmpeg de cada vector de A1 y A2
             'd5401fb5b3fa5fafdae5f588f1de9b8d134fd1a3e1c4d07f5bddc152c55a95c1',
             'ae79b80dae5f37db5f6407b2c749583ad6d1e781f4a51d290e37078959a7f516']
FRONTERA_1080P = ('capacidad estructural a 20 Mbps (exportMedia por defecto); nunca «apto para entrega»: la entrega '
                  'a 1080p exige la fuente de Veo a 1080p (puerta del Consultor); el bitrate y el preset de entrega, '
                  'F3')


def huella(valor):
    return hashlib.sha256(json.dumps(valor, ensure_ascii=False, sort_keys=True, separators=(',', ':')).encode()).hexdigest()


class CasosE2(unittest.TestCase):
    def setUp(self):
        self.carpeta = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.carpeta, True)

    def test_r1_y_r1n2_esperado(self):
        for caso in ('R1', 'R1n2'):
            with self.subTest(caso=caso):
                e = casos.esperado(caso)
                self.assertEqual((e['ancho'], e['alto'], e['fps'], e['fotogramas'], e['segundos']),
                                 (1920, 1080, '24/1', 576, 24.0))
                self.assertEqual((e['cortes'], e['control']), ([(191, 192), (383, 384)], [0.5, 8.5, 16.5, 23.5]))
                self.assertEqual({k: e[k] for k in ('codec', 'etiqueta', 'perfil', 'level')}, casos.VIDEO_MONTAJE)
                self.assertEqual((e['audio'], e['hz'], e['canales'], e['pistasAudio'], e['fija'], e['puerta']),
                                 ('tonos', 48000, 2, 1, False, True))
                self.assertEqual(casos.tramos_de_audio(caso), casos.tramos_de_audio('A2'))
                self.assertEqual(casos.CASOS[caso]['vectores'], casos.CLIPS_3X8)
                a2 = {k: v for k, v in casos.esperado('A2').items() if k not in ('caso', 'ancho', 'alto')}
                self.assertEqual({k: v for k, v in e.items() if k not in ('caso', 'ancho', 'alto')}, a2,
                                 'solo cambia el lienzo')
        r1, r1n2 = casos.CASOS['R1'], casos.CASOS['R1n2']
        self.assertEqual({k: v for k, v in r1n2.items() if k not in ('descripcion', 'limites')},
                         {k: v for k, v in r1.items() if k not in ('descripcion', 'limites')})
        self.assertEqual(r1['limites'], {'plazoSegundos': 300, 'salidaBytes': 256 << 20, 'ficheros': 256, 'hilos': 256})
        self.assertEqual(r1n2['limites'], {**r1['limites'], 'nucleos': 2})
        self.assertIn('limites.nucleos = 2', r1n2['descripcion'])

    def test_limites_para_el_contrato_y_el_guardian(self):
        for caso in ('R1', 'R1n2'):
            with self.subTest(caso=caso):
                vectores_falsos(self.carpeta, caso)
                plan = documento.preparar(caso, self.carpeta)
                self.assertEqual((plan['lienzo'], plan['fotogramas']), ({'ancho': 1920, 'alto': 1080, 'fps': 24.0}, 576))
                nueva, exportar = plan['documento']['commands'][0], plan['documento']['commands'][-1]
                self.assertEqual([(c['params']['width'], c['params']['height']) for c in (nueva, exportar)],
                                 [(1920, 1080)] * 2)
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
                ajustes = exec_guard.ajustes_hijo('/tmp/craft/work', plan['limites'])
                self.assertEqual(ajustes['nucleos'], plan['limites'].get('nucleos'))
                self.assertIn(('RLIMIT_FSIZE', (256 + 64) << 20), ajustes['limites'], 'FSIZE de 320 MiB')
        self.assertLessEqual(91 * 10 ** 6, casos.CASOS['R1']['limites']['salidaBytes'], 'el peor caso: 30 Mbps, 24 s')

    def test_clips_generalizada(self):
        cortos = ({'nombre': 'a', 'segundos': 2}, {'nombre': 'b', 'segundos': 3}, {'nombre': 'c', 'segundos': 1})
        self.assertEqual([(c['inicio'], c['fotogramas']) for c in casos._clips(cortos, True, (25, 1))],
                         [(0, 50), (50, 75), (125, 25)])
        mil = ({'nombre': 'x', 'segundos': 1001}, {'nombre': 'y', 'segundos': 1001})  # 30.000 fotogramas a 30000/1001
        self.assertEqual([(c['inicio'], c['fotogramas'], c['audio']) for c in casos._clips(mil, False, (30000, 1001))],
                         [(0, 30000, False), (30000, 30000, False)])
        for malo, fps in ((({'nombre': 'x', 'segundos': 8},), (30000, 1001)), (({'nombre': 'x', 'segundos': 8.3},), (24, 1))):
            with self.subTest(fps=fps), self.assertRaisesRegex(ValueError, 'x: .* no son un número entero de fotogramas'):
                casos._clips(malo, True, fps)
        viejo = casos.CASOS['R1']
        try:  # un catálogo de 18 clips cortos: el recuento, los cortes y el control salen solos
            clips = tuple({**casos.CLIPS_3X8[k % 3], 'nombre': f'c{k}', 'segundos': 1} for k in range(18))
            casos.CASOS['R1'] = {**viejo, 'entradas': casos._clips(clips, True, (24, 1))}
            self.assertEqual(casos.fotogramas('R1'), 432)
            self.assertEqual(casos.cortes('R1'), [(24 * k - 1, 24 * k) for k in range(1, 18)])
            self.assertEqual(casos.control('R1'), [k + 0.5 for k in range(18)] + [17.5])
        finally:
            casos.CASOS['R1'] = viejo

    def test_la_regex_del_job_medida_es_el_catalogo(self):
        texto = FLUJO.read_text(encoding='utf-8')
        regex = re.findall(r'\[\[ "\$CASO" =~ \^\(([A-Za-z0-9|]+)\)\$ \]\]', texto)
        self.assertEqual(len(regex), 1)
        self.assertEqual(regex[0].split('|'), list(casos.CASOS), 'una sola fuente: el catálogo')
        descripcion = re.search(r"\n      caso:\n        description: '([^']*)'\n", texto).group(1)
        for caso in casos.CASOS:
            self.assertRegex(descripcion, rf'\b{caso} \(', caso)

    def test_a1_a2_y_c0_no_cambian(self):
        for caso, antes in ANTES.items():
            with self.subTest(caso=caso):
                datos = casos.CASOS[caso]
                ahora = {'esperado': huella(casos.esperado(caso)), 'entradas': huella(datos['entradas']),
                         'limites': huella(datos['limites']), 'tramos': huella(casos.tramos_de_audio(caso))}
                carpeta = tempfile.mkdtemp()
                self.addCleanup(shutil.rmtree, carpeta, True)
                if caso != 'C0':
                    vectores_falsos(carpeta, caso)
                ahora['controlSha256'] = documento.preparar(caso, carpeta)['controlSha256']
                self.assertEqual(ahora, antes)
                if datos.get('vectores'):
                    num, den = datos['fps']
                    self.assertEqual([huella(vectores.comando(c, i, datos['ancho'], datos['alto'], num, den,
                                                              '/caso/vectores/x.mp4'))
                                      for i, c in enumerate(datos['vectores'])], ARGV_720P,
                                     'el ffmpeg de cada vector de 720p, igual: los mismos bytes')

    def test_frontera_solo_en_los_casos_de_e2(self):
        self.assertEqual(casos.FRONTERAS, {'R1': FRONTERA_1080P, 'R1n2': FRONTERA_1080P})
        for caso in ('C0', 'A1', 'A2'):
            self.assertNotIn(caso, casos.FRONTERAS, f'{caso} no la lleva')
        for caso in casos.CASOS:
            self.assertNotIn('frontera', casos.CASOS[caso], 'aparte del catálogo cerrado')
            self.assertNotIn('frontera', casos.esperado(caso), 'un dato, no lo esperado de una puerta')


if __name__ == '__main__':
    unittest.main()
