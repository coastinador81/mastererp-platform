"""Pruebas de medida/autoprueba_e2.py (F2, I1b-1a), sin ffmpeg: lo que corre con ffmpeg de verdad es el job lienzos
de uonify-montaje-herramienta.yml, en x64.

- El bloque «lienzos»: R1-ref tiene que PASAR y cada defecto fallar justo en el conjunto fijado antes de correr (E5 y
  E17): «1920×1088 sin recorte» → {CI-2} y un negro en el fotograma del corte (el 192) → {CI-7, CI-8}; la referencia
  es la de «como debería salir de FilmCraft» (H.264 High 4.1, 20 Mbps, GOP 48 sin B-frames y AAC a 320 kb/s).
- Los sha256 de los vectores de A2 en x64 son los de E1 y solo se comprueban en x64.
- comprobar_vector() da cada fallo con su nombre (también el bitrate justo fuera de 1.946 kb/s ±15 %, a 0,84× y
  1,16×, y ninguno justo dentro, a 0,86× y 1,14×; y claves fuera de [0, 48, 96, 144]); otra_vez() repite el comando
  del clip 1 y es True solo con el mismo sha256 del manifiesto.
- probar() exige el conjunto exacto (ni una puerta más ni una menos) y lleva a sus datos la frontera del caso;
  correr() da «todo casa» solo si casan los vectores, su determinismo, A2 en x64, cada caso y la respuesta conocida,
  y el resumen pone la frontera y la respuesta conocida junto a R1-ref, con la calidad de R1-ref (cada caso da la
  suya: la de 1088, None; la del negro, otra finita).
- La respuesta conocida de la sonda de calidad (visto con condiciones de revision-videos): IDENTIDAD es lo que da
  ffmpeg 7.1.5 con entradas idénticas (la salida grabada de test_criterio_e2); unir() une las fuentes por stream
  copy, sin recodificar; casa solo con la identidad exacta y R1-ref finita (PSNR finito en todo y SSIM All < 1); y
  su dato de R1-ref (SSIM All, PSNR medio y el peor) es el de esa calidad, tal cual.
- La previsión de E6 sale de lo medido y cabe holgada en el plazo del paso del job lienzos.
- No importa la autoprueba de A2 (autoprueba.py), que es de I1a-ter.
"""
import contextlib
import copy
import io
import json
import math
import os
import pathlib
import re
import sys
import tempfile
import unittest
from unittest import mock

from apoyo import AQUI
from test_casos_e2 import FRONTERA_1080P
from test_ci_caso import pasos
from test_criterio_e2 import CALIDAD, IDENTICOS
from test_herramienta import HERRAMIENTA, trabajo

if str(AQUI / 'medida') not in sys.path:
    sys.path.insert(0, str(AQUI / 'medida'))
import autoprueba_e2 as e2  # noqa: E402
import sondas  # noqa: E402

E1 = ('9efa2f2fcb6b139f3b1ca59ca1dd3db2d7ad042a89e88322e3ecc95e2812cdd8',
      '33083ea0bb3122fd149e390353ae2787c52cb931b04e12e289d69ae4b2053d4b',
      '67576d74f66658af2763799f10a7b9e1b08d76348e1acbcb76edbc7c467bbbf2')
REF = sondas.leer_calidad(CALIDAD)  # una salida recodificada frente a sus fuentes: finita
OTRA = {'ssim': dict.fromkeys(('Y', 'U', 'V', 'All'), 0.9),  # otra finita, distinta de REF
        'psnr': dict.fromkeys(('y', 'u', 'v', 'media', 'peor', 'mejor'), 30.0)}
FUENTES = ['/v/clip1.mp4', '/v/clip2.mp4', '/v/clip3.mp4']


def valor(argv, opcion):
    return argv[argv.index(opcion) + 1]


def veredicto(fallan, calidad=REF):
    return {'veredicto': 'FALLA' if fallan else 'PASA', 'fallan': list(fallan),
            'datos': {'level': 41, 'calidad': calidad, 'frontera': FRONTERA_1080P},
            'ci': [{'id': x, 'medido': {}} for x in ('CI-2', 'CI-7', 'CI-8', 'AU-4')]}


class Fijado(unittest.TestCase):
    def test_casos_y_conjuntos_fijados_antes(self):
        self.assertEqual([(caso, video, esperado) for _, caso, video, esperado in e2.LIENZOS], [
            ('R1', '', ()), ('R1', 'pad=1920:1088:0:0', ('CI-2',)),
            ('R1', "drawbox=x=0:y=0:w=iw:h=ih:color=black:t=fill:enable='eq(n,192)'", ('CI-7', 'CI-8'))])
        self.assertEqual(tuple(e2.A2_X64.values()), E1)
        self.assertEqual(list(e2.A2_X64), ['clip1', 'clip2', 'clip3'])
        self.assertEqual(e2.BLOQUES, ('lienzos',))

    def test_identidad_fijada_antes_de_correr(self):
        self.assertEqual(e2.IDENTIDAD, sondas.leer_calidad(IDENTICOS), 'lo que da ffmpeg 7.1.5 con entradas idénticas')
        self.assertEqual(e2.IDENTIDAD, {'ssim': {'Y': 1.0, 'U': 1.0, 'V': 1.0, 'All': 1.0},
                                        'psnr': dict.fromkeys(('y', 'u', 'v', 'media', 'peor', 'mejor'), math.inf)})

    def test_referencia_como_filmcraft(self):
        self.assertEqual({k: valor(e2.H264, k) for k in ('-profile:v', '-level:v', '-b:v', '-x264-params', '-pix_fmt')},
                         {'-profile:v': 'high', '-level:v': '4.1', '-b:v': '20M', '-pix_fmt': 'yuv420p',
                          '-x264-params': 'keyint=48:min-keyint=48:scenecut=0:bframes=0'})
        self.assertEqual({k: valor(e2.AAC, k) for k in ('-c:a', '-profile:a', '-b:a', '-ar', '-ac')},
                         {'-c:a': 'aac', '-profile:a': 'aac_low', '-b:a': '320k', '-ar': '48000', '-ac': '2'})
        self.assertEqual(e2.FIJO[-6:], ['-fflags', '+bitexact', '-flags:v', '+bitexact', '-flags:a', '+bitexact'])
        with mock.patch.object(e2.subprocess, 'run') as correr:
            e2.montar(['/v/1.mp4', '/v/2.mp4', '/v/3.mp4'], '/t/x.mp4', 'pad=1920:1088:0:0')
        argv = correr.call_args.args[0]
        self.assertEqual(valor(argv, '-filter_complex'), '[0:v][1:v][2:v]concat=n=3:v=1:a=0,pad=1920:1088:0:0,'
                         f'{e2.COLOR}[v];[0:a][1:a][2:a]concat=n=3:v=0:a=1[a]')
        self.assertEqual((argv[-1], correr.call_args.kwargs), ('/t/x.mp4', {'check': True}))

    def test_no_importa_la_autoprueba_de_a2(self):
        fuente = (AQUI / 'medida' / 'autoprueba_e2.py').read_text(encoding='utf-8')
        self.assertNotRegex(fuente, r'(?m)^\s*(import|from) autoprueba\b')


class Piezas(unittest.TestCase):
    def test_a2_solo_en_x64(self):
        with mock.patch.object(e2.vectores, 'generar') as generar:
            self.assertEqual(e2.a2_en_x64('/t', 'aarch64')['aplica'], False)
            generar.assert_not_called()
            generar.return_value = {'clips': [{'nombre': f'clip{n + 1}', 'sha256': s} for n, s in enumerate(E1)]}
            self.assertEqual(e2.a2_en_x64('/t', 'x86_64'), {'aplica': True, 'maquina': 'x86_64',
                                                             'medidos': e2.A2_X64, 'iguales': True})
            generar.return_value['clips'][1]['sha256'] = '0' * 64
            self.assertFalse(e2.a2_en_x64('/t', 'x86_64')['iguales'])
            self.assertEqual(generar.call_args.args, ('A2', '/t/a2'))

    def test_vector_como_su_lienzo(self):
        video = {'codec_type': 'video', 'codec_name': 'h264', 'profile': 'High', 'level': 40, 'width': 1920,
                 'height': 1080, 'r_frame_rate': '24/1', 'avg_frame_rate': '24/1', 'pix_fmt': 'yuv420p',
                 'color_range': 'tv', 'color_space': 'bt709', 'color_transfer': 'bt709', 'color_primaries': 'bt709',
                 'nb_read_frames': '192', 'bit_rate': '1950000'}
        sonido = {'codec_type': 'audio', 'codec_name': 'aac', 'profile': 'LC', 'sample_rate': '48000', 'channels': 2,
                  'duration': '8.000000'}

        def cuadros(gop):  # un IDR cada gop fotogramas; entre ellos, P y dos B (los IDR caen donde iría una P)
            return [(i % gop == 0, 'I' if i % gop == 0 else 'PBB'[i % 3]) for i in range(192)]

        def fallos(gop=48, **cambios):
            with mock.patch.object(e2.sondas, 'probe', lambda r: ({'streams': [{**video, **cambios}, sonido]}, None)), \
                    mock.patch.object(e2.sondas, 'tipos_de_cuadro', lambda r: cuadros(gop)), \
                    mock.patch.object(e2.sondas, 'cajas', lambda r: {'moov': 'después'}):
                return e2.comprobar_vector('/v/clip1.mp4', e2.casos.CLIPS_3X8[0], 'R1')
        self.assertEqual(fallos(), [])
        self.assertEqual([x.split(':')[0] for x in fallos(level=31)], ['level'])
        self.assertEqual([x.split(':')[0] for x in fallos(width=1280, height=720)], ['lienzo'])
        self.assertEqual([x.split(':')[0] for x in fallos(bit_rate='865000')], ['bitrate'])
        # Los bordes de 1.946 kb/s ±15 % ([1.654,1; 2.237,9]): justo fuera, 0,84× y 1,16×; justo dentro, 0,86× y
        # 1,14× (así ni ±19 % ni ±10 % pasan).
        for veces, esperado in ((0.84, ['bitrate']), (1.16, ['bitrate']), (0.86, []), (1.14, [])):
            self.assertEqual([x.split(':')[0] for x in fallos(bit_rate=str(round(1946e3 * veces)))], esperado, veces)
        self.assertEqual([x.split(':')[0] for x in fallos(gop=24)], ['gop'], 'claves fuera de [0, 48, 96, 144]')

    def test_otra_vez_el_mismo_comando_y_el_mismo_sha256(self):
        ruta, manifiesto = '/t/otra-vez-R1-clip1.mp4', {'clips': [{'sha256': 'a' * 64}]}
        for sha, igual in (('a' * 64, True), ('b' * 64, False)):
            with self.subTest(sha=sha[0]), mock.patch.object(e2.subprocess, 'run') as correr, \
                    mock.patch.object(e2.vectores, 'resumen', return_value=(3, sha)) as resumen:
                self.assertIs(e2.otra_vez('R1', manifiesto, '/t'), igual)
                self.assertEqual(correr.call_args, mock.call(
                    e2.vectores.comando(e2.casos.CLIPS_3X8[0], 0, 1920, 1080, 24, 1, ruta), check=True))
                resumen.assert_called_once_with(ruta)

    def test_probar_exige_el_conjunto_exacto(self):
        for fallan, esperado, bien in (((), (), True), (('CI-2',), ('CI-2',), True), (('CI-8', 'CI-7'), ('CI-7', 'CI-8'), True),
                                       (('CI-7',), ('CI-7', 'CI-8'), False), (('CI-2', 'AU-4'), ('CI-2',), False)):
            with self.subTest(fallan=fallan), mock.patch.object(e2.criterio, 'evaluar', lambda *a, **k: veredicto(fallan)):
                r = e2.probar('R1', '/x.mp4', [], esperado, '/t')
                self.assertEqual((r['bien'], r['fallan']), (bien, sorted(fallan, key=e2.ORDEN.index)))
                self.assertIn('AU-4', r['medido'])
        vistos = []
        with mock.patch.object(e2.criterio, 'evaluar', lambda *a, **k: (vistos.append((a[4], k)), veredicto(()))[1]):
            r = e2.probar('R1', '/x.mp4', [], (), '/t', {'kbps': 1946})
        self.assertEqual(vistos, [({'kbps': 1946}, {'calidad': True})], 'el lienzo de entrada y SSIM y PSNR')
        self.assertEqual((r['datos']['frontera'], r['datos']['calidad']), (FRONTERA_1080P, REF), 'a los datos')

    def test_unir_por_stream_copy(self):
        with tempfile.TemporaryDirectory() as carpeta, mock.patch.object(e2.subprocess, 'run') as correr:
            destino = os.path.join(carpeta, 'identidad.mp4')
            e2.unir(['/v/clip1.mp4', "/v/l'clip2.mp4", '/v/clip3.mp4'], destino)
            lista = pathlib.Path(destino + '.txt').read_text(encoding='utf-8')
        self.assertEqual(lista, "file '/v/clip1.mp4'\nfile '/v/l'\\''clip2.mp4'\nfile '/v/clip3.mp4'\n")
        argv = correr.call_args.args[0]
        self.assertEqual(argv[argv.index('-f'):], ['-f', 'concat', '-safe', '0', '-i', destino + '.txt',
                                                   '-map', '0:v:0', '-c', 'copy', destino])
        self.assertEqual(correr.call_args.kwargs, {'check': True})
        for recodificar in ('-c:v', '-vf', '-filter_complex', 'libx264', '-b:v'):
            self.assertNotIn(recodificar, argv, 'sin recodificar')

    def test_respuesta_conocida(self):
        identidad_mp4 = os.path.join('/t', 'identidad.mp4')

        def conocida(identidad, referencia):
            with mock.patch.object(e2, 'unir') as unir, \
                    mock.patch.object(e2.sondas, 'calidad', return_value=copy.deepcopy(identidad)) as calidad:
                r = e2.respuesta_conocida(FUENTES, copy.deepcopy(referencia), '/t')
            unir.assert_called_once_with(FUENTES, identidad_mp4)
            calidad.assert_called_once_with(identidad_mp4, FUENTES)
            self.referencia = r['referencia']
            return r['exacta'], r['finita'], r['bien']
        self.assertEqual(conocida(e2.IDENTIDAD, REF), (True, True, True))
        self.assertEqual(self.referencia, {'ssimAll': 0.978328, 'psnrMedia': 40.187118, 'psnrPeor': 39.451657},
                         'el dato de R1-ref, tal cual: SSIM All, PSNR medio y el del fotograma peor (no el mejor)')
        for plano, clave, cifra in (('ssim', 'All', 0.999999), ('ssim', 'U', 0.999), ('psnr', 'peor', 62.1),
                                    ('psnr', 'media', 99.0), ('psnr', 'mejor', 80.0)):
            identidad = copy.deepcopy(e2.IDENTIDAD)
            identidad[plano][clave] = cifra
            with self.subTest(identidad=(plano, clave)):
                self.assertEqual(conocida(identidad, REF), (False, True, False))
        self.assertEqual(conocida(None, REF), (False, True, False), 'la sonda no corrió')
        for nombre, referencia in (('idéntica', e2.IDENTIDAD),
                                   ('SSIM 1', {**REF, 'ssim': {**REF['ssim'], 'All': 1.0}}),
                                   ('un PSNR inf', {**REF, 'psnr': {**REF['psnr'], 'mejor': math.inf}}),
                                   ('sin medir', None), ('vacía', {})):
            with self.subTest(referencia=nombre):
                self.assertEqual(conocida(e2.IDENTIDAD, referencia), (True, False, False))


class Correr(unittest.TestCase):
    def correr(self, a2=None, fallos=(), deterministas=True, fallan=None, identidad=e2.IDENTIDAD, referencia=REF):
        manifiesto = {'ffmpeg': 'ffmpeg version x', 'lienzo': {'level': '4.0'}, 'clips': [
            {'nombre': f'clip{n}', 'fichero': f'clip{n}.mp4', 'bytes': 1, 'sha256': 'a' * 64, 'ms': 1} for n in (1, 2, 3)]}
        hechos = iter(fallan or [x[3] for x in e2.LIENZOS])
        # Una calidad por caso, en el orden de LIENZOS (trabajadores=1): a R1-ref, referencia; al de 1088, None, como
        # da ffmpeg (otro lienzo); y al del negro, OTRA. Así el dato de R1-ref del resumen solo sale de su calidad.
        calidades = iter([referencia, None, OTRA])
        with tempfile.TemporaryDirectory() as carpeta, contextlib.ExitStack() as pila:
            pila.enter_context(mock.patch.object(e2.vectores, 'generar', lambda caso, c: manifiesto))
            pila.enter_context(mock.patch.object(e2, 'comprobar_vector', lambda r, c, caso: list(fallos)))
            pila.enter_context(mock.patch.object(e2, 'otra_vez', lambda *a: deterministas))
            pila.enter_context(mock.patch.object(e2, 'a2_en_x64', lambda c: a2 or {'aplica': False, 'maquina': 'aarch64',
                                                                                    'iguales': None, 'motivo': 'x'}))
            pila.enter_context(mock.patch.object(e2, 'montar', lambda *a: None))
            pila.enter_context(mock.patch.object(e2.criterio, 'evaluar',
                                                 lambda *a, **k: veredicto(next(hechos), next(calidades))))
            pila.enter_context(mock.patch.object(e2, 'unir', lambda fuentes, destino: None))
            pila.enter_context(mock.patch.object(e2.sondas, 'calidad', lambda mp4, fuentes: copy.deepcopy(identidad)))
            informe = e2.correr('lienzos', carpeta, trabajadores=1)
            self.guardado = json.loads(pathlib.Path(carpeta, e2.INFORME).read_text(encoding='utf-8'))
            return informe

    def test_todo_casa_solo_si_casa_todo(self):
        informe = self.correr()
        self.assertTrue(informe['bien'])
        self.assertEqual([r['bien'] for r in informe['casos']], [True] * 3)
        self.assertEqual({k: informe['respuestaConocida'][k] for k in ('exacta', 'finita', 'bien')},
                         {'exacta': True, 'finita': True, 'bien': True})
        self.assertEqual(informe['respuestaConocida']['esperado'], e2.IDENTIDAD, 'lo fijado antes, en el informe')
        self.assertIn('respuestaConocida', informe['tiempos'])
        self.assertEqual(self.guardado['respuestaConocida']['identidad']['psnr']['media'], 'inf', 'el JSON, estricto')
        texto = e2.resumen(informe)
        self.assertIn('### Autoprueba de E2, bloque «lienzos»: todo casa', texto)
        self.assertIn('no aplica en aarch64', texto)
        self.assertIn(f' |\n\n- Frontera de R1-ref (dato sin puerta; no cambia el veredicto): {FRONTERA_1080P}\n',
                      texto, 'tras la tabla, junto a R1-ref')
        self.assertIn('\n- Respuesta conocida de la sonda de calidad (fijada antes de correr): la identidad (las 3 '
                      'fuentes por concat -c copy, sin recodificar) da SSIM All 1.0 y PSNR medio inf, exactos (1 e inf '
                      'en todo); R1-ref, SSIM All 0.978328 y PSNR medio 40.187118, finita\n', texto)
        for cambio in ({'a2': {'aplica': True, 'maquina': 'x86_64', 'iguales': False, 'medidos': {}}},
                       {'fallos': ['level: 31 en vez de 40']}, {'deterministas': False},
                       {'fallan': [(), ('CI-2',), ('CI-7',)]}, {'identidad': REF}, {'identidad': None},
                       {'referencia': e2.IDENTIDAD}, {'referencia': None}):
            with self.subTest(cambio=cambio):
                informe = self.correr(**cambio)
                self.assertFalse(informe['bien'])
                self.assertIn('ALGO NO CASA', e2.resumen(informe))
                if 'identidad' in cambio or 'referencia' in cambio:
                    self.assertFalse(informe['respuestaConocida']['bien'])
                    self.assertIn('**NO**', e2.resumen(informe).split('- Respuesta conocida')[1])
        # Lo que se lee en un fallo: lo medido de la identidad y de R1-ref, cada etiqueta por lo suyo.
        self.assertIn('da SSIM All 0.978328 y PSNR medio 40.187118, **NO** exactos; R1-ref, SSIM All 0.978328 y PSNR '
                      'medio 40.187118, finita\n', e2.resumen(self.correr(identidad=REF)))
        self.assertIn('da SSIM All 1.0 y PSNR medio inf, exactos (1 e inf en todo); R1-ref, SSIM All 1.0 y PSNR medio '
                      'inf, **NO** finita\n', e2.resumen(self.correr(referencia=e2.IDENTIDAD)))

    def test_argumentos(self):
        with contextlib.redirect_stderr(io.StringIO()):
            for malos in ([], ['x'], ['x', 'clips', '/t'], ['x', 'lienzos']):
                self.assertEqual(e2.main(malos), 2, malos)
        with self.assertRaisesRegex(ValueError, 'bloque desconocido'):
            e2.correr('clips', '/t')


class Prevision(unittest.TestCase):
    def test_de_lo_medido_y_dentro_del_plazo_del_paso(self):
        p = e2.prevision()
        por_evaluacion = 576 * 0.05 * (1 - 0.21 + 0.21 * 2.25) * 1.2
        self.assertEqual(p['porEvaluacion'], round(por_evaluacion))
        self.assertEqual(p['criterio'], round(3 * por_evaluacion))
        self.assertEqual(p['vectores'], round(3 * 4.7 * 2.25))
        self.assertEqual(p['respuestaConocida'], round(576 * 0.05 * (1 - 0.21 + 0.21 * 2.25) * 0.2) + 1,
                         'una pasada de SSIM y PSNR a 1080p y 1 s de unir')
        self.assertEqual(e2.prevision('A2', 1)['porEvaluacion'], round(576 * 0.05 * 1.2), '720p: lo del job medida')
        paso = [x for x in pasos(trabajo(HERRAMIENTA.read_text(encoding='utf-8'), 'lienzos'))
                if 'autoprueba-e2 lienzos' in x][0]
        plazo = int(re.search(r'\n        timeout-minutes: ([0-9]+)\n', paso).group(1))
        total = sum(v for k, v in p.items() if k != 'porEvaluacion')
        self.assertLessEqual(plazo, 30, 'E6: un paso de más de 30 min se parte')
        self.assertLess(3 * total, plazo * 60, 'con margen ×3 sobre la previsión')


if __name__ == '__main__':
    unittest.main()
