"""Pruebas de los casos de E2 en I1b-1a (R1 y R1n2: los 3 clips de A2 a 1920×1080), sin red, ffmpeg ni AWS.

- R1 y R1n2: lo esperado con la regla de generalización que vio revision-videos (F2-e2-i1b-revision-videos.json,
  punto 1): 1920×1080, 24/1, 576±1 fotogramas, cortes 191|192 y 383|384, control a 0,5, 8,5, 16,5 y 23,5 s, los
  tonos de A2 y CI-6 en avc1/High/4.1 (FilmCraft elige 4.1 a 1080p24; desde I1b-1b, el level es el de su lienzo en
  casos.LEVELS, y sus pruebas y las de K1 van en tests/test_casos_4k.py). Sus límites (300 s, 256 MiB, 256 ficheros
  y 256 hilos; R1n2, además, 2 núcleos) valen para contrato.validar, sobre el evento armado con documento.preparar y
  vectores falsos (evento()), y para el guardián (exec_guard.ajustes_hijo).
- _clips() generalizada: el inicio acumulado y segundos·num/den fotogramas, que tiene que ser entero.
- La regex de la entrada «caso» del job medida (uonify-montaje-medida.yml) es exactamente el catálogo; su
  descripción nombra cada caso (R1 y K1, con el lienzo del catálogo), y su mensaje de error, todos.
- A1, A2 y C0 no cambian: lo esperado, las colocaciones, los límites, los tramos de audio, el documento de control
  (con los vectores falsos de test_documento_a) y el comando de ffmpeg de cada vector, con las huellas de antes de
  I1b-1a (499491d), fijadas aquí.
- La frontera (visto con condiciones de revision-videos), un dato sin puerta de cada caso de E2, en casos.FRONTERAS
  (aparte del catálogo cerrado): R1 y R1n2 llevan la de 1080p, K1 la de 4K y, desde I1b-2a, R2c la de la prueba
  previa (FRONTERA_PROXY), copiadas aquí a mano; A1, A2 y C0 no la llevan, y ni su definición ni lo esperado de
  ningún caso la incluyen (las huellas de arriba no la ven: por eso esta prueba).
- El prerregistro de la Decisión B (casos.MODELO_COLOR, también aparte del catálogo): R1 y R1n2 llevan el mismo, con
  los tripletes (ΔU, ΔV) del CEO copiados aquí a mano (PREDICHOS, en el orden clip1 rojo, clip2 lima y clip3 azul), la
  tolerancia 2,5, la regla conjuntiva, la parada (BT.601 o ninguno; se lleva a revision-videos, con su doble motivo:
  F6 y los márgenes de la Decisión A, C6) y el convenio (salida − fuente); A1, A2 y C0 no.
  La propiedad que valida la tolerancia: en cada clip, BT.601 dista más de 2 × 2,5 de los dos BT.709 (ningún punto
  casa a la vez con 601 y con un 709), y los dos BT.709, menos (pueden casar los dos). Las huellas de R1 y R1n2 de
  47a91fd (catálogo, esperado, tramos y el ffmpeg de cada vector) no cambian.
"""
import hashlib
import json
import math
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
# La de K1 (enmienda E16 y frontera_entrega del visto de revision-videos: el 4K y el bitrate), a mano.
FRONTERA_4K = ('capacidad estructural a 20 Mbps (0,10 bpp); nunca apto para entrega; el 4K desde fuentes de 1080p o '
               'menos es un reescalado (Veo no da 4K nativo): su entrega la deciden el dueño y el Consultor; el '
               'bitrate y el preset de entrega, F3')
# sha256 de R1 y R1n2 en 47a91fd (antes de la Decisión B): catálogo, esperado, tramos y el ffmpeg de cada vector.
ANTES_1080P = {'R1': {'catalogo': 'e5d12d977974b639d2dfe1a61eb81324b8abf73d22c839a93a53b50981bd1f7b',
                      'esperado': 'f92df48a37e4d17e676adb5d8a1a55e9e62c81d4f80dd234b46c61ec21cbec27',
                      'tramos': '7baee2731a85f4c77ba0408230742c919b1db835e25fb0e3796f33e26142cb50'},
               'R1n2': {'catalogo': '781b57e50c4e9c43cc90f8cf0d24f5ab47351013c1bd94f8c29357c9a28cd187',
                        'esperado': 'f36a98f8bb681c26810a203a370ac0d3f45e7aa9940ba63466bb6e90ab7ebb68',
                        'tramos': '7baee2731a85f4c77ba0408230742c919b1db835e25fb0e3796f33e26142cb50'}}
ARGV_1080P = ['d63707e55912ba6676a639ede776ecd540291399c64f77fdfc526578d136cd58',
              '98168a089e8a86dad9ec51a9193a9c7f67eafdcf0ec51299c96caa6c4ea3c5ac',
              'ad51364eab263a980b16a9011b13a109fd6b658360fe56a3b932c2e954628408']
# La de R2c (I1b-2a; pregunta 9 del visto de revision-videos al diseño de I1b-2), a mano: su huella, en
# test_casos_tintes.
FRONTERA_PROXY = ('prueba previa de B1 y R2 (C3): valida tras FilmCraft el α de los 18 tintes y no sustituye la '
                  'puerta de B1 ni la de R2 (C2); ' + FRONTERA_1080P)
# Los tripletes (ΔU, ΔV) predichos por el CEO (F2-e2-i1b-revision-videos.json, delta_uv_modelo_color_e2a), a mano.
PREDICHOS = {'BT.709': ((2.9, -11.3), (3.5, 7.4), (-14.5, 1.6)),
             'BT.709+curva': ((1.6, -7.9), (2.3, 7.7), (-10.7, 1.6)),
             'BT.601': ((10.0, -7.4), (-4.3, 0.8), (-11.5, 7.4))}


def huella(valor):
    return hashlib.sha256(json.dumps(valor, ensure_ascii=False, sort_keys=True, separators=(',', ':')).encode()).hexdigest()


def evento(caso, plan):
    """El evento «montaje» del caso con su plan (documento.preparar) y URL falsas, como lo arma caso.py."""
    return {'evento': 'montaje', 'dispatchId': documento.ident(caso, 'd'), 'attemptId': documento.ident(caso, 'a'),
            'controlDocument': plan['documento'], 'controlSha256': plan['controlSha256'],
            'inputs': [{'relativePath': e['relativePath'], 'expectedSha256': e['sha256'], 'expectedBytes': e['bytes'],
                        'getUrl': URL.format('entradas/' + e['relativePath']), 'assetId': e['assetId']}
                       for e in plan['entradas']],
            'expectedOutputs': [{'relativePath': r, 'putUrl': URL.format('salidas/' + r.rsplit('/')[-1])}
                                for r in (contrato.SALIDA, contrato.PROYECTO, contrato.RECIBO)],
            'cancelUrl': URL.format('marcas/cancelar'), 'limites': plan['limites']}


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
                self.assertEqual({k: e[k] for k in ('codec', 'etiqueta', 'perfil', 'level')},
                                 {**casos.VIDEO_MONTAJE, 'level': 41}, 'avc1/High/4.1 a 1080p24')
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
                armado = evento(caso, plan)
                self.assertIs(contrato.validar(armado), armado)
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
        for caso in ('R1', 'K1'):  # los de E2 con los clips de A2: su lienzo, el del catálogo
            datos = casos.CASOS[caso]
            self.assertIn(f"{caso} (A2 a {datos['ancho']}×{datos['alto']})", descripcion, caso)
        self.assertIn(' o R2c (18×4 s a 1920×1080, solo vídeo: la prueba previa de B1 y R2)', descripcion)
        mensaje = re.findall(r'::error::caso: ([^"]+), sin digest"', texto)
        nombres = list(casos.CASOS)
        self.assertEqual(mensaje, [', '.join(nombres[:-1]) + ' o ' + nombres[-1]], 'el error nombra cada caso')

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
        self.assertEqual(casos.FRONTERAS, {'R1': FRONTERA_1080P, 'R1n2': FRONTERA_1080P, 'K1': FRONTERA_4K,
                                           'R2c': FRONTERA_PROXY})
        for caso in ('C0', 'A1', 'A2'):
            self.assertNotIn(caso, casos.FRONTERAS, f'{caso} no la lleva')
        for caso in casos.CASOS:
            self.assertNotIn('frontera', casos.CASOS[caso], 'aparte del catálogo cerrado')
            self.assertNotIn('frontera', casos.esperado(caso), 'un dato, no lo esperado de una puerta')


class ModeloColor(unittest.TestCase):
    """El prerregistro de la Decisión B, en git antes de correr."""

    def test_prerregistro_solo_en_r1_y_r1n2(self):
        self.assertEqual(list(casos.MODELO_COLOR), ['R1', 'R1n2'])
        for caso in ('C0', 'A1', 'A2'):
            self.assertNotIn(caso, casos.MODELO_COLOR, f'{caso} no lo lleva')
        r1 = casos.MODELO_COLOR['R1']
        self.assertEqual(casos.MODELO_COLOR['R1n2'], r1, 'los mismos 3 clips, las mismas predicciones')
        self.assertEqual(r1['modelos'], PREDICHOS)
        self.assertEqual(list(r1['modelos']), ['BT.709', 'BT.709+curva', 'BT.601'])
        self.assertEqual(set(r1), {'convenio', 'modelos', 'curva', 'tolerancia', 'regla', 'paraCon', 'parada'})
        self.assertEqual((r1['tolerancia'], r1['paraCon']), (2.5, 'BT.601'))
        for clave, frase in (('convenio', 'de la salida etiquetados con él menos el centroide de su fuente'),
                             ('convenio', 'clip1 rojo, clip2 lima y clip3 azul'), ('regla', 'conjuntiva'),
                             ('regla', 'sus 3 clips quedan a la tolerancia o menos (≤'), ('curva', 'BT.1886'),
                             ('curva', 'OETF sRGB'),
                             ('parada', 'PARAR antes de B1 si casa BT.601 o si no casa ninguno'),
                             ('parada', 'los dos BT.709 pueden casar a la vez, y eso no para'),
                             ('parada', 'ninguno, y llevarlo a revision-videos;'),
                             ('parada', 'Doble motivo: (i) la fidelidad de color de F6 saldría mal'),
                             ('parada', '(una fuente BT.709 decodificada como BT.601 corre los tonos)'),
                             ('parada', 'y (ii) se anulan los márgenes BT.709 de la Decisión A'),
                             ('parada', 'que se re-derivan (C6)')):
            self.assertIn(frase, r1[clave], clave)
        self.assertEqual([c['tinte'] for c in casos.CASOS['R1']['vectores']], ['red@0.35', 'lime@0.35', 'blue@0.35'],
                         'el orden de los tripletes es el de los clips')
        for caso in casos.CASOS:
            self.assertFalse({'modelos', 'tolerancia', 'prerregistroColor'} & (set(casos.CASOS[caso])
                                                                              | set(casos.esperado(caso))), caso)

    def test_la_tolerancia_separa_bt601_de_los_dos_bt709(self):
        modelos, tolerancia = casos.MODELO_COLOR['R1']['modelos'], casos.MODELO_COLOR['R1']['tolerancia']
        self.assertEqual([[round(math.dist(modelos['BT.601'][k], modelos[x][k]), 1) for x in ('BT.709', 'BT.709+curva')]
                          for k in range(3)], [[8.1, 8.4], [10.2, 9.5], [6.5, 5.9]], 'rojo, lima y azul')
        for k in range(3):
            for x in ('BT.709', 'BT.709+curva'):
                self.assertGreater(math.dist(modelos['BT.601'][k], modelos[x][k]), 2 * tolerancia,
                                   'ningún punto casa a la vez con BT.601 y con un BT.709')
            self.assertLess(math.dist(modelos['BT.709'][k], modelos['BT.709+curva'][k]), 2 * tolerancia,
                            'los dos BT.709 pueden casar a la vez')

    def test_r1_y_r1n2_no_cambian(self):
        for caso, antes in ANTES_1080P.items():
            with self.subTest(caso=caso):
                datos = casos.CASOS[caso]
                num, den = datos['fps']
                self.assertEqual({'catalogo': huella(datos), 'esperado': huella(casos.esperado(caso)),
                                  'tramos': huella(casos.tramos_de_audio(caso))}, antes)
                self.assertEqual([huella(vectores.comando(c, i, datos['ancho'], datos['alto'], num, den,
                                                          '/caso/vectores/x.mp4'))
                                  for i, c in enumerate(datos['vectores'])], ARGV_1080P)


if __name__ == '__main__':
    unittest.main()
