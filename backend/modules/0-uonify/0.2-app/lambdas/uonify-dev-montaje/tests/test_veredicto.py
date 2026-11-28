"""Pruebas de medida/veredicto.py y del paso 8 de medida/caso.py (F2, I1a), sin docker, red ni AWS.

veredicto.criterio llama a herramienta.sh sin ninguna credencial AWS_* en su entorno y lee su JSON; pistas lee el
.fcproj de FilmCraft (formato filmcraft.project) y dice en qué pista cae cada clip, también el audio enlazado de
A2; lineas lo pone en el resumen. caso.juzgar baja el .fcproj, pasa el criterio con el MP4 bajado y lo hace puerta
donde el catálogo lo dice (A1 y A2) y dato en C0; sin el MP4 bajado (pesa más de MAX_BAJAR) el criterio no corre, y
en un caso puerta eso es un fallo (#59). caso.main da el criterio de verdad a correr. Desde I1b-1a, la
frontera de un caso de E2 (datos.frontera) llega al recibo (compacto) y al resumen en una línea propia, bajo la del
veredicto, que no cambia; sin frontera (A2), ninguna línea la nombra. Y el modelo de color de la Decisión B
(datos.modeloColor) llega al recibo y al resumen en su línea, bajo la de la Frontera: «PARAR antes de B1 (motivo)» o
«sigue a B1», casan y el (ΔU, ΔV) y la dispersión de cada clip; el veredicto, los fallos y lo demás, iguales.
"""
import contextlib
import hashlib
import io
import json
import os
import shutil
import sys
import tempfile
import types
import unittest
from unittest import mock

from apoyo import AQUI
from test_casos_e2 import FRONTERA_1080P

if str(AQUI / 'medida') not in sys.path:
    sys.path.insert(0, str(AQUI / 'medida'))
import caso  # noqa: E402
import veredicto  # noqa: E402

TICKS = veredicto.TICKS
SIN_BAJAR = 'el criterio no corrió: el MP4 pasa de 512 MiB y no se baja (en {} el criterio es puerta)'
NO_BAJADO = 'el criterio no corrió: el MP4 no se bajó (en {} el criterio es puerta)'
LINEA_FRONTERA = f'  - Frontera (dato sin puerta; no cambia el veredicto): {FRONTERA_1080P}'
# Un modelo de color que PARA por BT.601 (los números son de ejemplo; la forma, la de modelo_color.medir) y su línea.
COLOR = {'clips': [{'delta': [10.02, -7.38], 'n': 192, 'dispersion': {'rms': 1.7, 'max': 4.1}},
                   {'delta': [-4.25, 0.81], 'n': 192, 'dispersion': {'rms': 1.81, 'max': 4.4}},
                   {'delta': [-11.49, 7.41], 'n': 191, 'dispersion': {'rms': 1.86, 'max': 4.52}}],
         'tolerancia': 2.5, 'modelos': {'BT.709': {'distancias': [8.13, 10.25, 6.52], 'casa': False},
                                        'BT.709+curva': {'distancias': [8.43, 9.54, 5.87], 'casa': False},
                                        'BT.601': {'distancias': [0.03, 0.05, 0.02], 'casa': True}},
         'casan': ['BT.601'], 'pararAntesDeB1': True, 'motivo': 'casa con BT.601'}
LINEA_COLOR = ('  - Modelo de color (Decisión B; dato sin puerta, no cambia el veredicto): **PARAR antes de B1** (casa '
               'con BT.601); casan: BT.601; (ΔU, ΔV) y dispersión rms/máx de cada clip: clip1 (+10.02, -7.38) '
               '1.70/4.10 (n 192); clip2 (-4.25, +0.81) 1.81/4.40 (n 192); clip3 (-11.49, +7.41) 1.86/4.52 (n 191)')


def fcproj(enlazado=True):
    """Un .fcproj como el de FilmCraft 0.9.0 (ART-02): A2 con un place por clip en V1 y su audio enlazado."""
    video, audio = [], []
    for n in range(3):
        nombre = f'id{n + 1}-r1.mp4'
        video.append({'id': 10 + n, 'item': 5 + n, 'name': nombre, 'start': 8 * n * TICKS, 'duration': 8 * TICKS,
                      'link': 20 + n if enlazado else None})
        audio.append({'id': 20 + n, 'item': 5 + n, 'name': nombre, 'start': 8 * n * TICKS, 'duration': 8 * TICKS,
                      'link': 10 + n})
    secuencia = {'settings': {'width': 1280}, 'video_tracks': [{'name': 'Video 1', 'kind': 'Video', 'items': video},
                                                               {'name': 'Video 2', 'kind': 'Video', 'items': []}],
                 'audio_tracks': [{'name': 'Audio 1', 'kind': 'Audio', 'items': audio if enlazado else []},
                                  {'name': 'Audio 2', 'kind': 'Audio', 'items': []}]}
    return json.dumps({'format': 'filmcraft.project', 'project': {'items': {
        '4': {'id': 4, 'kind': {'Sequence': secuencia}}, '5': {'id': 5, 'kind': {'Media': {}}}}}})


VEREDICTO = {'caso': 'A2', 'veredicto': 'FALLA', 'puerta': True, 'fallan': ['CI-4'], 'herramienta': 'ffmpeg 7.1.5',
             'datos': {'perfil': 'High', 'level': 41, 'gop': [48], 'moov': 'después', 'ordenVideo': [1, 2, 3],
                       'derivaAV': {'ppm': 3000, 'finMs': 72.0}},
             'ci': [{'id': 'CI-1', 'que': 'x', 'estado': 'PASA', 'medido': {'pistas': ['video', 'audio']}, 'motivo': ''},
                    {'id': 'CI-4', 'que': 'y', 'estado': 'FALLA', 'medido': 574, 'motivo': ''},
                    {'id': 'AU-6', 'que': 'z', 'estado': 'NO_APLICA', 'medido': None, 'motivo': 'no es A1'}]}


class Runner(unittest.TestCase):
    def test_criterio_sin_credenciales_en_el_entorno(self):
        vistos = {}

        def correr(argv, **opciones):
            vistos.update(argv=argv, **opciones)
            return types.SimpleNamespace(returncode=1, stdout=json.dumps(VEREDICTO), stderr='')
        with mock.patch.dict(os.environ, {'AWS_ACCESS_KEY_ID': 'AKIAEJEMPLO', 'AWS_SESSION_TOKEN': 'x',
                                          'DOCKER_HOST': 'unix:///d.sock', 'PATH': '/usr/bin'}):
            self.assertEqual(veredicto.criterio('A2', '/caso', correr), VEREDICTO)
        self.assertEqual(vistos['argv'], ['bash', veredicto.HERRAMIENTA, 'criterio', 'A2', '/caso'])
        self.assertFalse([k for k in vistos['env'] if k.startswith('AWS_')], 'ninguna credencial')
        self.assertEqual(vistos['env']['DOCKER_HOST'], 'unix:///d.sock')
        malo = veredicto.criterio('A2', '/caso', lambda *a, **k: types.SimpleNamespace(
            returncode=125, stdout='', stderr='Unable to find image'))
        self.assertEqual(malo, {'error': 'la herramienta salió con 125: Unable to find image'})

        def roto(*a, **k):
            raise OSError('sin bash')
        self.assertEqual(veredicto.criterio('A2', '/caso', roto), {'error': 'OSError: sin bash'})

    def test_compacto_y_lineas(self):
        compacto = veredicto.compacto(VEREDICTO)
        self.assertEqual(set(compacto), {'veredicto', 'puerta', 'fallan', 'avisoEntrega', 'herramienta', 'datos', 'ci'})
        self.assertEqual(compacto['avisoEntrega'], [], 'sin aviso de entrega, una lista vacía')
        self.assertEqual(compacto['ci']['AU-6'], {'estado': 'NO_APLICA', 'medido': None, 'motivo': 'no es A1'})
        self.assertEqual(veredicto.compacto({'error': 'x'}), {'error': 'x'})
        lineas = veredicto.lineas({'criterio': compacto, 'pistas': veredicto.pistas(fcproj(), {
            'id1-r1.mp4': 'clip1', 'id2-r1.mp4': 'clip2', 'id3-r1.mp4': 'clip3'})})
        self.assertEqual(lineas[0], '- Criterio CI-1…CI-13 y audio (herramienta, sin red; puerta): **FALLA** en CI-4')
        self.assertIn('  - CI-4: FALLA · 574', lineas)
        self.assertIn('  - AU-6: NO_APLICA · no es A1 · null', lineas)
        self.assertTrue(lineas[-2].startswith('  - Datos sin puerta: perfil High, level 41, GOP [48]'))
        self.assertIn(", deriva A/V {'ppm': 3000, 'finMs': 72.0}, orden del vídeo [1, 2, 3]", lineas[-2])
        self.assertEqual(lineas[-1], '- Pistas del .fcproj (dato): Video 1: clip1 (0+192, enlace 20), clip2 (192+192, '
                                     'enlace 21), clip3 (384+192, enlace 22); Video 2: vacía; Audio 1: clip1 (0+192, '
                                     'enlace 10), clip2 (192+192, enlace 11), clip3 (384+192, enlace 12); Audio 2: vacía')
        self.assertEqual(veredicto.lineas({'criterio': {'error': 'sin imagen'}}), ['- Criterio: no corrió (sin imagen)'])
        aviso = veredicto.compacto({**VEREDICTO, 'avisoEntrega': [{'tag': 'formato:encoder', 'reglas': ['motor']}]})
        self.assertEqual(veredicto.lineas({'criterio': aviso})[1], '  - Aviso de entrega (D-PROTECCIÓN, para F5/F6; '
                                                                    'no cambia el veredicto): formato:encoder (motor)')
        self.assertFalse([x for x in lineas if 'Frontera' in x], 'A2 no lleva frontera')

    def test_frontera_en_el_recibo_y_en_su_linea(self):
        for v in ({**VEREDICTO, 'caso': 'R1'}, {**VEREDICTO, 'caso': 'R1', 'veredicto': 'PASA', 'fallan': []}):
            with self.subTest(veredicto=v['veredicto']):
                compacto = veredicto.compacto({**v, 'datos': {**v['datos'], 'frontera': FRONTERA_1080P}})
                self.assertEqual(compacto['datos']['frontera'], FRONTERA_1080P, 'el recibo la lleva')
                self.assertEqual((compacto['veredicto'], compacto['fallan']), (v['veredicto'], v['fallan']))
                sin = veredicto.lineas({'criterio': veredicto.compacto(v)})
                self.assertEqual(veredicto.lineas({'criterio': compacto}), [sin[0], LINEA_FRONTERA, *sin[1:]],
                                 'una línea propia bajo la del veredicto, y lo demás igual que sin ella')

    def test_modelo_color_en_el_recibo_y_en_su_linea(self):
        sigue = {**COLOR, 'casan': ['BT.709', 'BT.709+curva'], 'pararAntesDeB1': False, 'motivo': ''}
        pasa = {**VEREDICTO, 'veredicto': 'PASA', 'fallan': []}
        for dato, decision in ((COLOR, '**PARAR antes de B1** (casa con BT.601); casan: BT.601; '),
                               (sigue, '**sigue a B1**; casan: BT.709, BT.709+curva; '),
                               (None, 'sin medir: **PARAR antes de B1** (sin el dato no se decide)')):
            for v in (VEREDICTO, pasa):
                with self.subTest(decision=decision, veredicto=v['veredicto']):
                    datos = {**v['datos'], 'frontera': FRONTERA_1080P}
                    compacto = veredicto.compacto({**v, 'caso': 'R1', 'datos': {**datos, 'modeloColor': dato}})
                    self.assertEqual((compacto['veredicto'], compacto['fallan'], compacto['datos']['modeloColor']),
                                     (v['veredicto'], v['fallan'], dato), 'en el recibo, sin cambiar el veredicto')
                    sin = veredicto.lineas({'criterio': veredicto.compacto({**v, 'caso': 'R1', 'datos': datos})})
                    con = veredicto.lineas({'criterio': compacto})
                    self.assertEqual((con[:2], con[3:]), ([sin[0], LINEA_FRONTERA], sin[2:]),
                                     'una línea propia bajo la de la Frontera, y lo demás igual que sin ella')
                    self.assertTrue(con[2].startswith('  - Modelo de color (Decisión B; dato sin puerta, no cambia el '
                                                      'veredicto): ' + decision), con[2])
        compacto = veredicto.compacto({**VEREDICTO, 'caso': 'R1',
                                       'datos': {**VEREDICTO['datos'], 'modeloColor': COLOR}})
        self.assertEqual(veredicto.lineas({'criterio': compacto})[1], LINEA_COLOR, 'sin frontera, bajo el veredicto')

    def test_pistas(self):
        pistas = veredicto.pistas(fcproj(enlazado=False), {}, 24.0)['pistas']
        self.assertEqual([(p['pista'], len(p['clips'])) for p in pistas],
                         [('Video 1', 3), ('Video 2', 0), ('Audio 1', 0), ('Audio 2', 0)])
        self.assertEqual(pistas[0]['clips'][1], {'id': 11, 'nombre': 'id2-r1.mp4', 'inicio': 192, 'duracion': 192,
                                                 'enlace': None})
        for malo in ('no es json', '{"project": 3}', '[]', '{"project": {"items": {"1": 5}}}'):
            with self.subTest(malo=malo):
                resultado = veredicto.pistas(malo)
                self.assertTrue(resultado == {'error': 'no es un .fcproj de FilmCraft'} or resultado == {'pistas': []})


class S3:
    def __init__(self, datos):
        self.datos, self.pedidas = datos, []

    def get_object(self, Bucket, Key):
        self.pedidas.append(Key)
        return {'Body': io.BytesIO(self.datos)}


class Juzgar(unittest.TestCase):
    def setUp(self):
        self.carpeta = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.carpeta, True)
        self.datos = fcproj().encode()
        self.plan = {'entradas': [{'relativePath': f'id{n}-r1.mp4', 'nombre': f'clip{n}'} for n in (1, 2, 3)],
                     'lienzo': {'fps': 24.0}}
        self.montaje = {'estado': 'completed', 'subidas': {'proyecto': {'sha256': hashlib.sha256(self.datos).hexdigest()}}}

    def juzgar(self, nombre_caso, resultado=None, bajado=True):
        llamadas = []
        recibo = {'fallos': [], 'avisos': [], 'mp4Runner': {'bajado': bajado}}
        c = {'s3': S3(self.datos)}
        if resultado is not None:
            c['criterio'] = lambda caso_, carpeta: (llamadas.append((caso_, carpeta)), resultado)[1]
        caso.juzgar(c, nombre_caso, self.plan, 'ejecuciones/1-1/A2/', self.montaje, self.carpeta, recibo)
        return recibo, llamadas, c['s3'].pedidas

    def test_puerta_en_a2_y_dato_en_c0(self):
        recibo, llamadas, pedidas = self.juzgar('A2', VEREDICTO)
        self.assertEqual(llamadas, [('A2', self.carpeta)])
        self.assertEqual(pedidas, ['ejecuciones/1-1/A2/salidas/timeline.fcproj'])
        self.assertEqual(recibo['fallos'], ['el criterio falla en CI-4'])
        self.assertEqual(recibo['criterio']['veredicto'], 'FALLA')
        self.assertTrue(recibo['pistas']['sha256Igual'])
        self.assertEqual([c['nombre'] for c in recibo['pistas']['pistas'][2]['clips']], ['clip1', 'clip2', 'clip3'],
                         'el audio enlazado del place en V1 cae en Audio 1')
        recibo, _, _ = self.juzgar('C0', {**VEREDICTO, 'caso': 'C0', 'puerta': False})
        self.assertEqual((recibo['fallos'], recibo['avisos']),
                         ([], ['el criterio falla en CI-4 (en C0 es un dato, no una puerta)']))
        recibo, _, _ = self.juzgar('A1', {'error': 'la herramienta salió con 125'})
        self.assertEqual(recibo['fallos'], ['el criterio no corrió: la herramienta salió con 125'])
        recibo, _, _ = self.juzgar('A2', {**VEREDICTO, 'veredicto': 'PASA', 'fallan': []})
        self.assertEqual((recibo['fallos'], recibo['avisos']), ([], []))

    def test_sin_criterio_o_sin_mp4_no_se_juzga(self):
        recibo, _, pedidas = self.juzgar('A2')
        self.assertNotIn('criterio', recibo)
        self.assertEqual(len(pedidas), 1, 'las pistas sí, como dato')
        # (#59) Sin el MP4 bajado (pesa más de MAX_BAJAR), el criterio no corre: en un caso puerta, un fallo; en C0,
        # que es un dato, nada (el aviso lo pone comprobar_mp4).
        for nombre in ('A2', 'K1', 'R2c'):  # R2c (I1b-2a), que es puerta, lo hereda
            recibo, llamadas, _ = self.juzgar(nombre, VEREDICTO, bajado=False)
            self.assertEqual((llamadas, recibo['fallos']), ([], [SIN_BAJAR.format(nombre)]), nombre)
            # Sin el MP4 en el recibo (mp4Runner sin bajado: comprobar_mp4 volvió antes), tampoco hay veredicto.
            recibo, llamadas, _ = self.juzgar(nombre, VEREDICTO, bajado=None)
            self.assertEqual((llamadas, recibo['fallos']), ([], [NO_BAJADO.format(nombre)]), nombre)
        for bajado in (False, None):
            recibo, llamadas, _ = self.juzgar('C0', VEREDICTO, bajado=bajado)
            self.assertEqual((llamadas, recibo['fallos'], recibo['avisos']), ([], [], []), bajado)
        self.montaje['estado'] = 'failed'
        recibo, _, pedidas = self.juzgar('A2', VEREDICTO, bajado=False)
        self.assertEqual((pedidas, 'pistas' in recibo, recibo['fallos']), ([], False, []),
                         'un montaje que no acabó ya falla por su estado')

    def test_el_resumen_lleva_el_criterio_y_las_pistas(self):
        recibo, _, _ = self.juzgar('A2', VEREDICTO)
        recibo.update(caso='A2', descripcion='x', estado='completed', montaje={})
        texto = caso.resumen(recibo)
        self.assertIn('- Criterio CI-1…CI-13 y audio (herramienta, sin red; puerta): **FALLA** en CI-4', texto)
        self.assertIn('- Pistas del .fcproj (dato): Video 1: clip1 (0+192, enlace 20)', texto)
        self.assertNotIn('Frontera', texto)
        con = {**VEREDICTO, 'caso': 'R1', 'datos': {**VEREDICTO['datos'], 'frontera': FRONTERA_1080P}}
        recibo, _, _ = self.juzgar('R1', con)
        self.assertEqual((recibo['criterio']['datos']['frontera'], recibo['fallos']),
                         (FRONTERA_1080P, ['el criterio falla en CI-4']), 'en el recibo y sin cambiar el veredicto')
        recibo.update(caso='R1', descripcion='x', estado='completed', montaje={})
        self.assertIn('**FALLA** en CI-4\n' + LINEA_FRONTERA + '\n', caso.resumen(recibo))

    def test_el_modelo_de_color_no_cambia_los_fallos(self):
        pasa = {**VEREDICTO, 'caso': 'R1', 'veredicto': 'PASA', 'fallan': [], 'datos': {**VEREDICTO['datos'],
                                                                                         'modeloColor': COLOR}}
        recibo, _, _ = self.juzgar('R1', pasa)
        self.assertEqual((recibo['fallos'], recibo['avisos'], recibo['criterio']['datos']['modeloColor']),
                         ([], [], COLOR), 'PARAR antes de B1 es un dato: ni fallo ni aviso')
        recibo.update(caso='R1', descripcion='x', estado='completed', montaje={})
        self.assertIn('**PASA**\n' + LINEA_COLOR + '\n', caso.resumen(recibo))
        recibo, _, _ = self.juzgar('R1', {**pasa, 'veredicto': 'FALLA', 'fallan': ['CI-4']})
        self.assertEqual((recibo['fallos'], recibo['avisos']), (['el criterio falla en CI-4'], []))

    def test_main_da_el_criterio_de_verdad(self):
        vistos = {}

        def correr(caso_, carpeta, c, estado, pila):
            vistos.update(c)
            return {'accion': 'caso', 'caso': caso_, 'ok': True, 'estado': 'completed', 'fallos': [], 'avisos': []}
        falsos = {'lam': None, 's3': None, 'logs': None, 'marca': None}
        with mock.patch.object(caso, 'correr', correr), mock.patch.object(caso.cubo, 'clientes', lambda: dict(falsos)), \
                mock.patch.object(caso.signal, 'signal'), contextlib.redirect_stdout(io.StringIO()), \
                mock.patch.dict(os.environ, {'GITHUB_RUN_ID': '1', 'GITHUB_RUN_ATTEMPT': '1'}):
            os.environ.pop('RECIBO', None)
            os.environ.pop('GITHUB_STEP_SUMMARY', None)
            self.assertEqual(caso.main(['caso.py', 'correr', 'A2', self.carpeta]), 0)
        self.assertIs(vistos['criterio'], veredicto.criterio)
        self.assertIn('casos: C0, A1, A2', caso.USO)


if __name__ == '__main__':
    unittest.main()
