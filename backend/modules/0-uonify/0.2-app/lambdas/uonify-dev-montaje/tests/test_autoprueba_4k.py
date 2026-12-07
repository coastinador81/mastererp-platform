"""Pruebas de medida/autoprueba_4k.py (F2, I1b-1b), sin ffmpeg: lo que corre con ffmpeg de verdad es el job
lienzos4k de uonify-montaje-herramienta.yml, en x64.

- Lo fijado antes de correr (E5): el bloque «4k», K1, K1-ref en PASA y «K1 con level 4.1» → {CI-6}; el level de la
  referencia, «5.1», el de CI-6 de K1 (casos.LEVELS), y su H.264, el de R1-ref (autoprueba_e2.H264: High, 20 Mbps,
  GOP 48 sin B-frames) con solo el level cambiado; montar() lo usa con h264 y, sin él, sigue con el de 1080p.
- cambiar_level() pone el level en la SPS con h264_metadata, por stream copy (sin recodificar), como el level_idc
  entero de level_idc() (41, no «4.1»: h264_metadata lee «5.0» como 5).
- Las piezas de autoprueba_e2 con K1: comprobar_vector() con el lienzo de 4K (level 51, 3840×2160 y los bordes de
  7.785 kb/s ±15 %: fuera a 0,84× y 1,16×, dentro a 0,86× y 1,14×), otra_vez() con el comando de 4K y probar() con
  solo los datos que da el criterio (None incluido; sin modeloColor, que en K1 no aplica).
- finita(): SSIM y PSNR medidos y finitos (los de una salida recodificada); ni la identidad ni sin medir.
- correr() hace, comprueba y repite los vectores con K1 (y no con otro caso) y da «todo casa» solo si casan los 3
  vectores (basta uno fuera de su lienzo para que no case) y su determinismo, cada caso su conjunto exacto (ni el
  defecto en {CI-6, CI-13} ni K1-ref en CI-6), el level medido del defecto es el pedido (levelDefectos) y K1-ref
  tiene SSIM y PSNR finitos; monta una vez K1-ref con su H.264, copia el defecto de ella y evalúa los dos uno detrás
  de otro (el falso cuenta cuántas evaluaciones corren a la vez: nunca dos), con el lienzo del manifiesto y la
  calidad; su informe no lleva modeloColor; y el resumen pone la frontera de 4K y SSIM y PSNR de K1-ref tras la tabla.
- La previsión de E6 sale de lo medido (162, 72, 55 y 235 s; 117 por evaluación) y cabe con margen ×3 en el plazo del
  paso del job lienzos4k (3 × 524 = 1.572 s, menos de 30 min).
- Desde I1b-2a (pregunta 8 del visto), K1_X64 (los sha256 x64 del primer run de lienzos4k, 45914834733, a mano), con
  autoprueba_e2.en_x64() sobre los vectores que ya hace el bloque: correr() no casa si en x64 no son iguales, y el
  resumen lo dice. La previsión de 524 s no cambia.
- No importa la autoprueba de A2 (autoprueba.py).
"""
import contextlib
import io
import json
import os
import pathlib
import re
import sys
import tempfile
import threading
import time
import unittest
from unittest import mock

from apoyo import AQUI
from test_autoprueba_e2 import OTRA, REF, valor
from test_casos_e2 import FRONTERA_4K
from test_ci_caso import pasos
from test_herramienta import HERRAMIENTA, trabajo

if str(AQUI / 'medida') not in sys.path:
    sys.path.insert(0, str(AQUI / 'medida'))
import autoprueba_4k as a4k  # noqa: E402
import autoprueba_e2 as e2  # noqa: E402
import casos  # noqa: E402

FUENTES = ['/v/clip1.mp4', '/v/clip2.mp4', '/v/clip3.mp4']
K1_X64 = {'clip1': '15cef5020cd255490819a778927b3d675483894628582cea96c12928b2bbe5c4',  # run 45914834733, a mano
          'clip2': '876455cb6191d3b38f8c25e7c21aba302a70b96d3bcfe6e31a5e5714e0cfa1b9',
          'clip3': 'c3d6f35243ab754e24a74849348bc50cd260e009ef70ff0dedbc889a6b151fb8'}
NO_X64 = {'aplica': False, 'maquina': 'aarch64', 'iguales': None, 'motivo': 'x'}


def veredicto(fallan, calidad=REF):
    return {'veredicto': 'FALLA' if fallan else 'PASA', 'fallan': list(fallan),
            'datos': {'level': 41 if 'CI-6' in fallan else 51, 'calidad': calidad, 'frontera': FRONTERA_4K,
                      'bitrateSalida': {'kbps': 20000.0, 'bpp': 0.1005}},
            'ci': [{'id': x, 'medido': {}} for x in ('CI-2', 'CI-6', 'CI-7', 'CI-8', 'AU-4')]}


class Fijado(unittest.TestCase):
    def test_bloque_caso_y_conjuntos_fijados_antes(self):
        self.assertEqual((a4k.BLOQUES, a4k.INFORME, a4k.CASO), (('4k',), 'autoprueba-4k.json', 'K1'))
        self.assertEqual([(level, esperado) for _, level, esperado in a4k.DEFECTOS], [(None, ()), ('4.1', ('CI-6',))])
        self.assertEqual([nombre for nombre, _, _ in a4k.DEFECTOS],
                         ['K1-ref: los 3 clips a 4K como debería salir de FilmCraft',
                          'K1 con level 4.1 en vez de 5.1 (h264_metadata, sin recodificar)'])
        self.assertEqual(a4k.LEVEL_4K, '5.1', 'el de CI-6 de K1 (casos.LEVELS), como lo pide x264')
        self.assertEqual(a4k.K1_X64, K1_X64)

    def test_la_referencia_es_la_de_1080p_con_el_level_de_4k(self):
        self.assertEqual((valor(a4k.H264_4K, '-level:v'), valor(e2.H264, '-level:v')), ('5.1', '4.1'))
        self.assertEqual([i for i, (a, b) in enumerate(zip(a4k.H264_4K, e2.H264)) if a != b],
                         [e2.H264.index('-level:v') + 1], 'solo cambia el level')
        self.assertEqual(len(a4k.H264_4K), len(e2.H264))
        self.assertEqual({k: valor(a4k.H264_4K, k) for k in ('-profile:v', '-b:v', '-x264-params', '-pix_fmt')},
                         {'-profile:v': 'high', '-b:v': '20M', '-pix_fmt': 'yuv420p',
                          '-x264-params': 'keyint=48:min-keyint=48:scenecut=0:bframes=0'})
        with mock.patch.object(e2.subprocess, 'run') as correr:
            e2.montar(FUENTES, '/t/k1-ref.mp4', h264=a4k.H264_4K)
            e2.montar(FUENTES, '/t/r1-ref.mp4')
        con_4k, por_defecto = (c.args[0] for c in correr.call_args_list)
        i = con_4k.index('-c:v')
        self.assertEqual((con_4k[i:i + len(a4k.H264_4K)], por_defecto[i:i + len(e2.H264)]), (a4k.H264_4K, e2.H264),
                         'con h264, el suyo; sin él, el de 1080p, como antes')
        self.assertEqual(con_4k[i + len(a4k.H264_4K):i + len(a4k.H264_4K) + len(e2.AAC)], e2.AAC)
        self.assertEqual(valor(con_4k, '-filter_complex'), '[0:v][1:v][2:v]concat=n=3:v=1:a=0,'
                         f'{e2.COLOR}[v];[0:a][1:a][2:a]concat=n=3:v=0:a=1[a]', 'sin filtro de más')
        self.assertEqual(con_4k[-1], '/t/k1-ref.mp4')

    def test_no_importa_la_autoprueba_de_a2(self):
        fuente = (AQUI / 'medida' / 'autoprueba_4k.py').read_text(encoding='utf-8')
        self.assertNotRegex(fuente, r'(?m)^\s*(import|from) autoprueba\b')


class Piezas(unittest.TestCase):
    def test_cambiar_level_sin_recodificar(self):
        with mock.patch.object(e2.subprocess, 'run') as correr:
            a4k.cambiar_level('/t/k1-ref.mp4', '/t/k1-1.mp4', '4.1')
        argv = correr.call_args.args[0]
        self.assertEqual(argv, ['ffmpeg', '-nostdin', '-hide_banner', '-v', 'error', '-y', '-i', '/t/k1-ref.mp4',
                                '-map', '0', '-c', 'copy', '-bsf:v', 'h264_metadata=level=41', '-map_metadata', '-1',
                                '-fflags', '+bitexact', '/t/k1-1.mp4'])
        self.assertEqual([a4k.level_idc(x) for x in ('3.1', '4.1', '5.0', '5.1', '5.2')], [31, 41, 50, 51, 52])
        self.assertEqual(correr.call_args.kwargs, {'check': True})
        for recodificar in ('-c:v', '-vf', '-filter_complex', 'libx264', '-b:v'):
            self.assertNotIn(recodificar, argv, 'sin recodificar')

    def test_vector_como_su_lienzo_de_4k(self):
        video = {'codec_type': 'video', 'codec_name': 'h264', 'profile': 'High', 'level': 51, 'width': 3840,
                 'height': 2160, 'r_frame_rate': '24/1', 'avg_frame_rate': '24/1', 'pix_fmt': 'yuv420p',
                 'color_range': 'tv', 'color_space': 'bt709', 'color_transfer': 'bt709', 'color_primaries': 'bt709',
                 'nb_read_frames': '192', 'bit_rate': '7800000'}
        sonido = {'codec_type': 'audio', 'codec_name': 'aac', 'profile': 'LC', 'sample_rate': '48000', 'channels': 2,
                  'duration': '8.000000'}
        cuadros = [(i % 48 == 0, 'I' if i % 48 == 0 else 'PBB'[i % 3]) for i in range(192)]

        def fallos(**cambios):
            with mock.patch.object(e2.sondas, 'probe', lambda r: ({'streams': [{**video, **cambios}, sonido]}, None)), \
                    mock.patch.object(e2.sondas, 'tipos_de_cuadro', lambda r: cuadros), \
                    mock.patch.object(e2.sondas, 'cajas', lambda r: {'moov': 'después'}):
                return [x.split(':')[0] for x in e2.comprobar_vector('/v/clip1.mp4', casos.CLIPS_3X8[0], 'K1')]
        self.assertEqual(fallos(), [])
        self.assertEqual(fallos(level=41), ['level'])
        self.assertEqual(fallos(width=1920, height=1080), ['lienzo'])
        # Los bordes de 7.785 kb/s ±15 % ([6.617,25; 8.952,75]): justo fuera, 0,84× y 1,16×; justo dentro, 0,86× y
        # 1,14×.
        for veces, esperado in ((0.84, ['bitrate']), (1.16, ['bitrate']), (0.86, []), (1.14, [])):
            self.assertEqual(fallos(bit_rate=str(round(7785e3 * veces))), esperado, veces)

    def test_otra_vez_con_el_comando_de_4k(self):
        ruta, manifiesto = '/t/otra-vez-K1-clip1.mp4', {'clips': [{'sha256': 'a' * 64}]}
        with mock.patch.object(e2.subprocess, 'run') as correr, \
                mock.patch.object(e2.vectores, 'resumen', return_value=(3, 'a' * 64)):
            self.assertIs(e2.otra_vez('K1', manifiesto, '/t'), True)
        self.assertEqual(correr.call_args, mock.call(
            e2.vectores.comando(casos.CLIPS_3X8[0], 0, 3840, 2160, 24, 1, ruta), check=True))
        self.assertEqual((valor(correr.call_args.args[0], '-level:v'), valor(correr.call_args.args[0], '-b:v')),
                         ('5.1', '7785k'))

    def test_probar_lleva_solo_los_datos_que_da_el_criterio(self):
        datos = {**veredicto(())['datos'], 'calidad': None, 'gop': [48]}  # como en K1: sin modeloColor
        with mock.patch.object(e2.criterio, 'evaluar', lambda *a, **k: {**veredicto(()), 'datos': datos}):
            r = e2.probar('K1', '/x.mp4', [], (), '/t')
        self.assertEqual(r['datos'], {k: v for k, v in datos.items() if k != 'gop'},
                         'tal cual (None: no se pudo medir), sin modeloColor (en K1 no aplica) ni lo que no copia')

    def test_finita(self):
        self.assertTrue(e2.finita(REF))
        self.assertTrue(e2.finita(OTRA))
        for nombre, calidad in (('la identidad', e2.IDENTIDAD), ('sin medir', None), ('vacía', {}),
                                ('SSIM 1', {**REF, 'ssim': {**REF['ssim'], 'All': 1.0}}),
                                ('un PSNR inf', {**REF, 'psnr': {**REF['psnr'], 'peor': float('inf')}}),
                                ('sin SSIM', {'psnr': REF['psnr']}), ('sin PSNR', {'ssim': REF['ssim']})):
            with self.subTest(calidad=nombre):
                self.assertFalse(e2.finita(calidad))


class Correr(unittest.TestCase):
    MANIFIESTO = {'ffmpeg': 'ffmpeg version x', 'lienzo': {'level': '5.1', 'kbps': 7785}, 'clips': [
        {'nombre': f'clip{n}', 'fichero': f'clip{n}.mp4', 'bytes': 1, 'sha256': 'a' * 64, 'ms': 1} for n in (1, 2, 3)]}

    def correr(self, fallos=(), deterministas=True, fallan=None, calidad=REF, solo=None, levels=(None, None),
               k1=NO_X64):
        """correr() con ffmpeg falso; fallos, los de cada vector (con solo, los de ese clip, y los otros, ninguno);
        levels, el que mide cada evaluación (None: el del veredicto, 51, o 41 si falla CI-6)."""
        hechos = iter(fallan or [x[2] for x in a4k.DEFECTOS])
        calidades = iter([calidad, OTRA])  # la de K1-ref y la del defecto (otra, para ver que el dato es el suyo)
        medidos = iter(levels)
        self.montados, self.cambiados, self.evaluados, self.casos = [], [], [], []
        self.a_la_vez, self.pico, cerrojo = 0, 0, threading.Lock()

        def evaluar(caso, ruta, fuentes, trabajo, entrada, calidad=False):
            with cerrojo:
                self.a_la_vez += 1
                self.pico = max(self.pico, self.a_la_vez)
            time.sleep(0.02)  # dos evaluaciones a la vez (en paralelo) se solaparían aquí
            self.evaluados.append((caso, os.path.basename(ruta), len(fuentes), entrada, calidad))
            hecho, medido = veredicto(next(hechos), next(calidades)), next(medidos)
            if medido is not None:
                hecho['datos']['level'] = medido
            with cerrojo:
                self.a_la_vez -= 1
            return hecho

        def montar(fuentes, destino, video='', h264=e2.H264):
            self.montados.append((os.path.basename(destino), video, h264))

        def generar(caso, c):  # los falsos de los vectores anotan el caso con el que se los llama
            self.casos.append(('generar', caso))
            return self.MANIFIESTO

        def comprobar_vector(r, c, caso):
            self.casos.append(('comprobar_vector', caso))
            return list(fallos) if solo in (None, c['nombre']) else []

        def otra_vez(caso, m, c):
            self.casos.append(('otra_vez', caso))
            return deterministas
        with tempfile.TemporaryDirectory() as carpeta, contextlib.ExitStack() as pila:
            pila.enter_context(mock.patch.object(a4k.vectores, 'generar', generar))
            pila.enter_context(mock.patch.object(e2, 'comprobar_vector', comprobar_vector))
            pila.enter_context(mock.patch.object(e2, 'otra_vez', otra_vez))
            pila.enter_context(mock.patch.object(e2, 'en_x64', lambda m, f, j: (self.casos.append(('en_x64', j)), k1)[1]
                                                 if m is self.MANIFIESTO and f is a4k.K1_X64 else None))
            pila.enter_context(mock.patch.object(e2, 'montar', montar))
            pila.enter_context(mock.patch.object(a4k, 'cambiar_level', lambda o, d, level: self.cambiados.append(
                (os.path.basename(o), os.path.basename(d), level))))
            pila.enter_context(mock.patch.object(e2.criterio, 'evaluar', evaluar))
            informe = a4k.correr('4k', carpeta)
            self.guardado = json.loads(pathlib.Path(carpeta, a4k.INFORME).read_text(encoding='utf-8'))
        return informe

    def test_todo_casa_solo_si_casa_todo(self):
        informe = self.correr()
        self.assertTrue(informe['bien'])
        self.assertEqual(([r['bien'] for r in informe['casos']], informe['calidadFinita']), ([True, True], True))
        self.assertEqual(self.casos, [('generar', 'K1'), *[('comprobar_vector', 'K1')] * 3, ('otra_vez', 'K1'),
                                      ('en_x64', 'lienzos4k')],
                         'los vectores son los de K1: se hacen, se comprueban, se repiten y se miran sus sha256 x64')
        self.assertEqual(self.montados, [('k1-ref.mp4', '', a4k.H264_4K)], 'K1-ref, una vez, con su H.264')
        self.assertEqual(self.cambiados, [('k1-ref.mp4', 'k1-1.mp4', '4.1')], 'el defecto, copiado de K1-ref')
        self.assertEqual(self.evaluados, [('K1', 'k1-ref.mp4', 3, self.MANIFIESTO['lienzo'], True),
                                          ('K1', 'k1-1.mp4', 3, self.MANIFIESTO['lienzo'], True)])
        self.assertEqual(self.pico, 1, 'una evaluación detrás de otra, nunca dos a la vez')
        self.assertEqual(informe['levelDefectos'], {a4k.DEFECTOS[1][0]: {'pedido': 41, 'medido': 41}})
        self.assertEqual(list(informe['tiempos']), ['vectores', 'comprobarVectores', 'montar', 'criterio'])
        self.assertEqual((informe['prevision'], self.guardado['bien']), (a4k.prevision(), True))
        self.assertEqual([r['datos']['calidad'] for r in informe['casos']], [REF, OTRA], 'cada caso, la suya')
        self.assertEqual([sorted(r['datos']) for r in self.guardado['casos']],
                         [['bitrateSalida', 'calidad', 'frontera', 'level']] * 2, 'sin modeloColor: en K1 no aplica')
        texto = a4k.resumen(informe)
        self.assertIn('### Autoprueba de E2, bloque «4k»: todo casa', texto)
        self.assertIn('\n- Vectores de K1 con los sha256 del primer run de lienzos4k (x64): no aplica en aarch64 (x)\n'
                      '- Level de cada defecto (pedido → medido; tienen que casar): K1 con level 4.1 en vez de 5.1 '
                      '(h264_metadata, sin recodificar): 41 → 41\n', texto)
        self.assertIn('\n| K1 | K1-ref: los 3 clips a 4K como debería salir de FilmCraft | ninguna (PASA) | '
                      'ninguna (PASA) | sí | ', texto)
        self.assertIn('\n| K1 | K1 con level 4.1 en vez de 5.1 (h264_metadata, sin recodificar) | CI-6 | CI-6 | sí | ',
                      texto)
        self.assertIn(' | 51 | 0.1005 | 0.978328 | 40.187118 |\n', texto)
        self.assertIn(' | 41 | 0.1005 | 0.9 | 30.0 |\n', texto)
        self.assertTrue(texto.endswith(
            f' |\n\n- Frontera de K1-ref (dato sin puerta; no cambia el veredicto): {FRONTERA_4K}\n- SSIM y PSNR de '
            'K1-ref (dato con asterisco): SSIM All 0.978328 y PSNR medio 40.187118, medidos y finitos\n'), texto[-400:])
        # Un solo vector fuera de su lienzo (el 2) basta: no casa.
        for cambio in ({'fallos': ['level: 41 en vez de 51']}, {'fallos': ['bitrate: 9000.0 kb/s'], 'solo': 'clip2'},
                       {'deterministas': False}, {'fallan': [(), ('CI-6', 'CI-13')]},
                       {'fallan': [('CI-6',), ('CI-6',)]}, {'fallan': [(), ()]}, {'calidad': None},
                       {'calidad': e2.IDENTIDAD}, {'levels': (None, 5)},  # el defecto, con otro level: no es el suyo
                       {'k1': {'aplica': True, 'maquina': 'x86_64', 'iguales': False, 'medidos': {}}}):
            with self.subTest(cambio=cambio):
                informe = self.correr(**cambio)
                self.assertFalse(informe['bien'])
                self.assertIn('ALGO NO CASA', a4k.resumen(informe))
                if 'solo' in cambio:
                    self.assertEqual(informe['vectoresLienzo']['fallos'],
                                     {'clip1': [], 'clip2': ['bitrate: 9000.0 kb/s'], 'clip3': []})
                if 'calidad' in cambio:
                    self.assertFalse(informe['calidadFinita'])
                    self.assertTrue(a4k.resumen(informe).endswith(', **NO** medidos y finitos\n'))
                if 'levels' in cambio:
                    self.assertIn(': 41 → 5 **NO**\n', a4k.resumen(informe), 'el resumen dice por qué no casa')

    def test_argumentos_y_salida(self):
        with contextlib.redirect_stderr(io.StringIO()):
            for malos in ([], ['x'], ['x', 'lienzos', '/t'], ['x', '4k'], ['x', '4K', '/t']):
                self.assertEqual(a4k.main(malos), 2, malos)
        with self.assertRaisesRegex(ValueError, 'bloque desconocido'):
            a4k.correr('lienzos', '/t')
        for cambio, salida in (({}, 0), ({'deterministas': False}, 1)):
            informe = self.correr(**cambio)
            with self.subTest(salida=salida), mock.patch.object(a4k, 'correr', return_value=informe) as correr, \
                    contextlib.redirect_stdout(io.StringIO()) as impreso:
                self.assertEqual(a4k.main(['autoprueba_4k.py', '4k', '/t']), salida)
            correr.assert_called_once_with('4k', '/t')
            self.assertEqual(impreso.getvalue(), a4k.resumen(informe) + '\n')


class Prevision(unittest.TestCase):
    def test_de_lo_medido_y_dentro_del_plazo_del_paso(self):
        p = a4k.prevision()
        self.assertEqual(p, {'vectores': 162, 'comprobarVectores': 72, 'montar': 55, 'criterio': 235,
                             'porEvaluacion': 117})
        self.assertEqual((p['vectores'], p['criterio']), (round(3 * 13.2 * 4.1), round(2 * 58.7 * 2.0)),
                         'lo del job lienzos en x64 por la escala de 1080p a 4K medida en el Mac')
        paso = [x for x in pasos(trabajo(HERRAMIENTA.read_text(encoding='utf-8'), 'lienzos4k'))
                if 'autoprueba-e2 4k' in x][0]
        plazo = int(re.search(r'\n        timeout-minutes: ([0-9]+)\n', paso).group(1))
        total = sum(v for k, v in p.items() if k != 'porEvaluacion')
        self.assertEqual(total, 524)
        self.assertLessEqual(plazo, 30, 'E6: un paso de más de 30 min se parte')
        self.assertLess(3 * total, plazo * 60, 'con margen ×3 sobre la previsión: 1.572 s frente a 1.800')


if __name__ == '__main__':
    unittest.main()
