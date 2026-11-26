"""Pruebas de lo que añade I1b-1a al criterio (medida/criterio.py y medida/sondas.py), sin ffmpeg (job pruebas).

- El criterio a 1080p (R1) con medidas sintéticas: unas buenas pasan; CI-2 toma el lienzo del caso (1920×1088 o
  1280×720 fallan solo ahí); un negro justo en el corte (el 192) falla en CI-7 y CI-8 y en nada más, tampoco AU-4,
  aunque el corte del vídeo por el tinte salga medio fotograma tarde.
- Los datos nuevos, sin puerta: bitrateSalida (kb/s y bits por píxel, con el objetivo de exportMedia; los bits por
  píxel, con el lienzo medido), bitrateEntrada (el lienzo del manifiesto de los vectores, marcado SUPUESTO, y sus
  bits por píxel con el lienzo del caso, aunque el MP4 mida otro; None sin manifiesto), desvioCroma, radioTinte y
  margenTinte (con fotogramas sintéticos de desvío conocido; los sin clip no cuentan; el margen, frente al
  centroide de la fuente, también si la salida de un clip no está centrada en él) y calidad (SSIM y PSNR con su
  asterisco). Ninguno cambia el veredicto.
- sondas.calidad: el grafo de una sola pasada (las fuentes seguidas, yuv420p, desde su primer fotograma) y
  leer_calidad con salidas grabadas de ffmpeg 7.1.5 (también inf, si son idénticos). medir() solo la pide con
  calidad (criterio.main, el job medida, sí; la autoprueba de A2, no) y criterio.main toma el lienzo de
  vectores/manifiesto.json.
- La frontera (visto con condiciones de revision-videos): criterio la copia tal cual de casos.FRONTERAS a
  datos.frontera (R1 y R1n2, la de 1080p; otro caso de E2, su propio texto) y A1, A2 y C0 no la llevan. El
  veredicto, las que fallan, cada puerta y el resto de datos son los mismos con ella y sin ella, en PASA y en FALLA.
- El modelo de color (Decisión B): medir_video lo da en R1 y R1n2, con los mismos cuadros, etiquetas y centroides que
  desvioCroma (salida − fuente, con su signo; el módulo del Δ en crudo, redondeado, ES el desvioCroma de cada clip) y
  datos() lo copia (None si no se midió; el Δ en crudo, deltaCrudo, no sale); A1, A2 y C0 no lo llevan. El
  veredicto, las que fallan, cada puerta y el resto de datos son los mismos con él y sin él, PARE o siga, en PASA y
  en FALLA.
"""
import copy
import json
import math
import os
import pathlib
import sys
import tempfile
import unittest
from unittest import mock

from apoyo import AQUI
from test_casos_e2 import FRONTERA_1080P
from test_criterio import SondasFalsas, buenas, fallan, probe
from test_modelo_color import FUENTES, MODELOS, fotogramas

if str(AQUI / 'medida') not in sys.path:
    sys.path.insert(0, str(AQUI / 'medida'))
import casos  # noqa: E402
import criterio  # noqa: E402
import modelo_color  # noqa: E402
import sondas  # noqa: E402

# Grabado de ffmpeg 7.1.5 en la herramienta (26-11): dos clips montados frente a sus fuentes, y un clip frente a sí.
CALIDAD = ('[Parsed_psnr_8 @ 0xffff7000b420] PSNR y:39.153905 u:44.870208 v:42.512038 average:40.187118 min:39.451657 '
           'max:41.514648\n[Parsed_ssim_7 @ 0xffff7000b1d0] SSIM Y:0.978205 (16.616522) U:0.979142 (16.807198) '
           'V:0.978007 (16.577196) All:0.978328 (16.641099)\n')
IDENTICOS = ('[Parsed_psnr_8 @ 0xffff54008b80] PSNR y:inf u:inf v:inf average:inf min:inf max:inf\n'
             '[Parsed_ssim_7 @ 0xffff54008930] SSIM Y:1.000000 (inf) U:1.000000 (inf) V:1.000000 (inf) All:1.000000 (inf)\n')
LIENZO = {'ancho': 1920, 'alto': 1080, 'fps': '24/1', 'level': '4.0', 'kbps': 1946,
          'origen': 'SUPUESTO: los 865 kb/s de 720p por los píxeles (×2,25); el Veo de 1080p no está medido'}


def buenas_r1(**cambios):
    """Medidas buenas de R1: las de A2 con el lienzo de 1080p y 20 Mbps de vídeo."""
    m = buenas('R1')
    m['probe'] = probe(576, '24.000000', **{'v_width': 1920, 'v_height': 1080, 'v_bit_rate': '20000000', **cambios})
    return m


class Criterio1080p(unittest.TestCase):
    def test_buenas_pasan_y_el_lienzo_es_el_del_caso(self):
        for caso in ('R1', 'R1n2'):
            v = criterio.veredicto(caso, buenas_r1())
            self.assertEqual((v['veredicto'], v['fallan'], v['puerta']), ('PASA', [], True), v['ci'])
        for cambio in ({'v_height': 1088}, {'v_width': 1280, 'v_height': 720}, {'v_sample_aspect_ratio': '4:3'}):
            with self.subTest(cambio=cambio):
                self.assertEqual(fallan('R1', buenas_r1(**cambio)), ['CI-2'])
        self.assertEqual(fallan('A2', buenas('A2')), [], 'A2 sigue en 1280×720')

    def test_negro_en_el_corte_falla_en_ci7_y_ci8_y_en_nada_mas(self):
        m = buenas_r1()
        m.update(negros=[[8.0, 8.041667, 0.0416667]], cuadrosNegros=[192])
        m['video'].update(fronteras=[[1, None], [2, 3]], cortes=[192.5 / 24, 384 / 24], sinClip=1)
        v = criterio.veredicto('R1', m)
        self.assertEqual(v['fallan'], ['CI-7', 'CI-8'])
        ci = {x['id']: x for x in v['ci']}
        self.assertEqual(ci['CI-8']['medido']['tinte']['192'], None, 'el 192 no es de ningún clip')
        self.assertAlmostEqual(ci['AU-4']['medido'][0], -0.0208, places=4)
        self.assertEqual(ci['AU-4']['estado'], 'PASA', 'medio fotograma: dentro de 1 fotograma y 2 ms')
        solo_negro = buenas_r1()
        solo_negro.update(cuadrosNegros=[192])
        self.assertEqual(fallan('R1', solo_negro), ['CI-7'], 'cada una con su señal')


class Datos(unittest.TestCase):
    def test_bitrate_y_bits_por_pixel(self):
        m = buenas_r1()
        m['entrada'] = LIENZO
        d = criterio.veredicto('R1', m)['datos']
        self.assertEqual(d['bitrateSalida'], {'kbps': 20000.0, 'bpp': round(20e6 / (1920 * 1080 * 24), 4),
                                              'objetivo': 'exportMedia por defecto: 20 Mbps, máximo 30'})
        self.assertEqual(d['bitrateEntrada'], {'kbps': 1946, 'bpp': round(1946e3 / (1920 * 1080 * 24), 4),
                                               'level': '4.0', 'origen': LIENZO['origen'],
                                               'nota': criterio.SUPUESTO_ENTRADA})
        self.assertTrue(criterio.SUPUESTO_ENTRADA.startswith('SUPUESTO'))
        alto = buenas_r1(v_height=1088)
        alto['entrada'] = LIENZO
        d = criterio.veredicto('R1', alto)['datos']
        self.assertEqual(d['bitrateSalida']['bpp'], round(20e6 / (1920 * 1088 * 24), 4), 'con el lienzo medido')
        self.assertEqual(d['bitrateEntrada']['bpp'], round(1946e3 / (1920 * 1080 * 24), 4), 'con el lienzo del caso')
        sin = criterio.veredicto('R1', buenas_r1(v_bit_rate=None))['datos']
        self.assertEqual((sin['bitrateSalida']['kbps'], sin['bitrateSalida']['bpp'], sin['bitrateEntrada']),
                         (None, None, None))
        for malo in ({'kbps': 'x'}, 'no', None):
            m = buenas_r1()
            m['entrada'] = malo
            self.assertIsNone(criterio.veredicto('R1', m)['datos']['bitrateEntrada'], malo)

    def test_tinte_desvio_y_margen(self):
        fuentes = SondasFalsas.TINTES
        radio = min(math.dist(a, b) for i, a in enumerate(fuentes) for b in fuentes[i + 1:]) / 2
        self.assertAlmostEqual(criterio.radio_tinte(fuentes), radio)
        cuadros = ([{'UAVG': 95.7 + 1, 'VAVG': 218.5 - 1}] * 4 + [{'UAVG': 66.0 + 3, 'VAVG': 49.7 + 4}]
                   + [{'UAVG': 66.0 - 3, 'VAVG': 49.7 - 4}] + [{'UAVG': 128, 'VAVG': 128}])
        etiquetas = criterio.etiquetar(cuadros, fuentes)
        self.assertEqual(etiquetas, [0, 0, 0, 0, 1, 1, None])
        datos = criterio.tinte(cuadros, etiquetas, fuentes)
        self.assertEqual(datos, {'desvioCroma': [round(math.sqrt(2), 2), 0.0, None], 'radioTinte': round(radio, 2),
                                 'margenTinte': round(radio - 5.0, 2)})
        self.assertEqual(criterio.tinte(cuadros[-1:], [None], fuentes)['margenTinte'], None, 'sin ningún etiquetado')
        # El peor, de un clip cuya salida no está centrada en su fuente: 4 en (+1, −1) y 1 en (+6, −6) llevan su
        # centroide a (+2, −2). El margen mide cada fotograma frente a la FUENTE: √72, no √32 (frente a la salida).
        movidos = [{'UAVG': 95.7 + 1, 'VAVG': 218.5 - 1}] * 4 + [{'UAVG': 95.7 + 6, 'VAVG': 218.5 - 6}] + cuadros[4:]
        etiquetas_movidos = criterio.etiquetar(movidos, fuentes)
        self.assertEqual(etiquetas_movidos, [0, 0, 0, 0, 0, 1, 1, None])
        self.assertEqual(criterio.tinte(movidos, etiquetas_movidos, fuentes),
                         {'desvioCroma': [round(math.sqrt(8), 2), 0.0, None], 'radioTinte': round(radio, 2),
                          'margenTinte': round(radio - math.sqrt(72), 2)})
        m = buenas_r1()
        m['video'].update(criterio.tinte(cuadros, etiquetas, fuentes))
        d = criterio.veredicto('R1', m)['datos']
        self.assertEqual((d['desvioCroma'], d['margenTinte']), (datos['desvioCroma'], datos['margenTinte']))

    def test_calidad_es_un_dato_con_asterisco(self):
        m = buenas_r1()
        m['calidad'] = sondas.leer_calidad(CALIDAD)
        v = criterio.veredicto('R1', m)
        self.assertEqual(v['fallan'], [])
        self.assertEqual(v['datos']['calidad']['ssim']['All'], 0.978328)
        self.assertEqual(v['datos']['calidad']['nota'], criterio.ASTERISCO)
        self.assertIn('pesimista', criterio.ASTERISCO)
        self.assertIsNone(criterio.veredicto('R1', buenas_r1())['datos']['calidad'])
        m['calidad'] = sondas.leer_calidad(IDENTICOS)
        texto = json.dumps(criterio.json_limpio(criterio.veredicto('R1', m)), allow_nan=False)
        self.assertIn('"media": "inf"', texto, 'el JSON queda estricto')


class Frontera(unittest.TestCase):
    def test_r1_y_r1n2_la_llevan_a_los_datos_y_los_demas_no(self):
        for caso in ('R1', 'R1n2'):
            self.assertEqual(criterio.veredicto(caso, buenas_r1())['datos']['frontera'], FRONTERA_1080P, caso)
        for caso in ('C0', 'A1', 'A2'):
            self.assertNotIn('frontera', criterio.veredicto(caso, buenas(caso))['datos'], caso)

    def test_cada_caso_de_e2_con_su_texto(self):
        """El mecanismo de K1, B1 y R2: criterio copia el texto que el caso tenga en casos.FRONTERAS, sea el que sea."""
        otra = 'otra frontera, la de otro caso'
        with mock.patch.dict(casos.FRONTERAS, {'R1': otra}):
            self.assertEqual(criterio.veredicto('R1', buenas_r1())['datos']['frontera'], otra)

    def test_no_cambia_el_veredicto(self):
        for m, esperado in ((buenas_r1(), ('PASA', [])), (buenas_r1(v_height=1088), ('FALLA', ['CI-2']))):
            with self.subTest(esperado=esperado):
                con_ella = criterio.veredicto('R1', copy.deepcopy(m))
                with mock.patch.dict(casos.FRONTERAS, clear=True):
                    sin_ella = criterio.veredicto('R1', copy.deepcopy(m))
                self.assertEqual((con_ella['veredicto'], con_ella['fallan'], con_ella['datos']['frontera']),
                                 (*esperado, FRONTERA_1080P))
                self.assertNotIn('frontera', sin_ella['datos'])
                self.assertEqual({k: v for k, v in con_ella.items() if k != 'datos'},
                                 {k: v for k, v in sin_ella.items() if k != 'datos'})
                self.assertEqual({k: v for k, v in con_ella['datos'].items() if k != 'frontera'}, sin_ella['datos'])


class SondasR1(SondasFalsas):
    """Las falsas de A2 (las fuentes en TINTES y la salida a (+1, −1) de ellas) con el lienzo de R1."""

    def probe(self, mp4):
        return probe(576, '24.000000', v_width=1920, v_height=1080), None

    def calidad(self, mp4, fuentes):
        return None


def medir_con(caso, s):
    with tempfile.TemporaryDirectory() as carpeta:
        mp4 = os.path.join(carpeta, 'final.mp4')
        pathlib.Path(mp4).write_bytes(b'mp4')
        fuentes = [os.path.join(carpeta, f'clip{n}.mp4') for n in (1, 2, 3)]
        for fuente in fuentes:
            pathlib.Path(fuente).write_bytes(fuente.encode())
        criterio.CENTROIDES.clear()
        return criterio.medir(caso, mp4, fuentes, carpeta, s)


class ModeloColor(unittest.TestCase):
    def test_r1_y_r1n2_lo_llevan_y_a2_no(self):
        predichos = casos.MODELO_COLOR['R1']['modelos']
        for caso in ('R1', 'R1n2'):
            with self.subTest(caso=caso):
                m = medir_con(caso, SondasR1())
                color = m['video']['modeloColor']
                self.assertEqual(color['clips'], [{'delta': [1.0, -1.0], 'n': 192,
                                                   'dispersion': {'rms': 0.0, 'max': 0.0}}] * 3, 'salida − fuente')
                self.assertEqual({k: x['distancias'] for k, x in color['modelos'].items()},
                                 {k: [round(math.dist((1, -1), p), 2) for p in v] for k, v in predichos.items()})
                self.assertEqual((color['casan'], color['pararAntesDeB1'], color['motivo']),
                                 ([], True, 'no casa con ninguno'))
                v = criterio.veredicto(caso, m)
                self.assertEqual((v['veredicto'], v['fallan'], v['datos']['modeloColor']), ('PASA', [], color))
                self.assertNotIn('deltaCrudo', v['datos'], 'el Δ en crudo no sale del criterio')
        m = medir_con('A2', SondasFalsas())
        self.assertFalse({'modeloColor', 'deltaCrudo'} & set(m['video']), 'A2 no lo lleva')
        self.assertNotIn('modeloColor', criterio.veredicto('A2', m)['datos'])
        self.assertIsNone(criterio.veredicto('R1', buenas_r1())['datos']['modeloColor'], 'sin medir: None')

    def test_su_modulo_es_el_desvio_de_croma(self):
        class Varias(SondasR1):
            def estadisticas(self, ruta, trabajo, nombre='croma'):
                if nombre.startswith('fuente'):
                    return super().estadisticas(ruta, trabajo, nombre)
                return [{'pts': i / 24, 'UAVG': self.TINTES[i // 192][0] + 1.37 + 0.011 * (i % 7),
                         'VAVG': self.TINTES[i // 192][1] - 2.11 * (i // 192 + 1) + 0.013 * (i % 5)}
                        for i in range(576)]
        video = medir_con('R1', Varias())['video']
        self.assertEqual(len(set(video['desvioCroma'])), 3, 'un desvío distinto en cada clip')
        for k in range(3):
            self.assertEqual(round(math.hypot(*video['deltaCrudo'][k]), 2), video['desvioCroma'][k], k)
            self.assertLessEqual(abs(math.hypot(*video['modeloColor']['clips'][k]['delta']) - video['desvioCroma'][k]),
                                 0.01, k)
            self.assertGreater(video['modeloColor']['clips'][k]['dispersion']['max'], 0, k)

    def test_no_cambia_el_veredicto(self):
        def dato(deltas):
            return modelo_color.medir(*fotogramas(deltas), FUENTES, casos.MODELO_COLOR['R1'])[1]
        colores = (dato(MODELOS['BT.601']), dato([(0, 0)] * 3), dato(MODELOS['BT.709']))
        self.assertEqual([(c['pararAntesDeB1'], c['motivo']) for c in colores],
                         [(True, 'casa con BT.601'), (True, 'no casa con ninguno'), (False, '')])
        for m, esperado in ((buenas_r1(), ('PASA', [])), (buenas_r1(v_height=1088), ('FALLA', ['CI-2']))):
            sin = criterio.veredicto('R1', copy.deepcopy(m))
            self.assertIsNone(sin['datos']['modeloColor'])
            for color in colores:
                with self.subTest(esperado=esperado, motivo=color['motivo']):
                    con = copy.deepcopy(m)
                    con['video']['modeloColor'] = color
                    con = criterio.veredicto('R1', con)
                    self.assertEqual((con['veredicto'], con['fallan']), esperado)
                    self.assertEqual({k: v for k, v in con.items() if k != 'datos'},
                                     {k: v for k, v in sin.items() if k != 'datos'})
                    self.assertEqual(con['datos'], {**sin['datos'], 'modeloColor': color})


class Sonda(unittest.TestCase):
    def test_leer_calidad(self):
        self.assertEqual(sondas.leer_calidad(CALIDAD), {
            'ssim': {'Y': 0.978205, 'U': 0.979142, 'V': 0.978007, 'All': 0.978328},
            'psnr': {'y': 39.153905, 'u': 44.870208, 'v': 42.512038, 'media': 40.187118, 'peor': 39.451657,
                     'mejor': 41.514648}})
        identicos = sondas.leer_calidad(IDENTICOS)
        self.assertEqual((identicos['ssim']['All'], identicos['psnr']['peor']), (1.0, float('inf')))
        for malo in ('', CALIDAD.split('\n')[0], CALIDAD.split('\n')[1], 'Error: Width and height of input videos'):
            self.assertIsNone(sondas.leer_calidad(malo))

    def test_calidad_en_una_pasada(self):
        vistos = []

        def correr(argv, binario=False, plazo=sondas.PLAZO):
            vistos.append(argv)
            return (0, '', CALIDAD) if len(vistos) == 1 else (1, '', 'Inputs must be of same size')
        with mock.patch.object(sondas, 'correr', correr):
            self.assertEqual(sondas.calidad('/c/final.mp4', ['/c/1.mp4', '/c/2.mp4', '/c/3.mp4']),
                             sondas.leer_calidad(CALIDAD))
            self.assertIsNone(sondas.calidad('/c/final.mp4', ['/c/1.mp4', '/c/2.mp4', '/c/3.mp4']))
        argv = vistos[0]
        self.assertEqual(argv[argv.index('-filter_complex') - 8:argv.index('-filter_complex')],
                         ['-i', '/c/final.mp4', '-i', '/c/1.mp4', '-i', '/c/2.mp4', '-i', '/c/3.mp4'])
        self.assertEqual(argv[argv.index('-filter_complex') + 1],
                         '[1:v:0][2:v:0][3:v:0]concat=n=3:v=1:a=0,format=yuv420p,setpts=PTS-STARTPTS,split[r1][r2];'
                         '[0:v:0]format=yuv420p,setpts=PTS-STARTPTS,split[s1][s2];[s1][r1]ssim[a];[s2][r2]psnr[b]')
        self.assertEqual(argv[-7:], ['-map', '[a]', '-map', '[b]', '-f', 'null', '-'])
        self.assertEqual(argv[:4], ['ffmpeg', '-nostdin', '-hide_banner', '-nostats'])

    def test_medir_mide_la_calidad_si_se_pide_y_con_cortes(self):
        class Sondas(SondasFalsas):
            def __init__(self):
                super().__init__()
                self.pedidas = []

            def probe(self, mp4):
                return probe(576, '24.000000', v_width=1920, v_height=1080), None

            def calidad(self, mp4, fuentes):
                self.pedidas.append((mp4, tuple(fuentes)))
                return sondas.leer_calidad(CALIDAD)
        with tempfile.TemporaryDirectory() as carpeta:
            mp4 = os.path.join(carpeta, 'final.mp4')
            pathlib.Path(mp4).write_bytes(b'mp4')
            fuentes = [os.path.join(carpeta, f'clip{n}.mp4') for n in (1, 2, 3)]
            for fuente in fuentes:
                pathlib.Path(fuente).write_bytes(fuente.encode())
            criterio.CENTROIDES.clear()
            s = Sondas()
            m = criterio.medir('R1', mp4, fuentes, carpeta, s, calidad=True)
            self.assertEqual((s.pedidas, m['calidad']['ssim']['All']), ([(mp4, tuple(fuentes))], 0.978328))
            self.assertEqual(m['video']['desvioCroma'], [round(math.sqrt(2), 2)] * 3, 'las falsas se desvían (1, −1)')
            self.assertEqual(criterio.veredicto('R1', m)['fallan'], [])
            s = Sondas()
            self.assertIsNone(criterio.medir('R1', mp4, fuentes, carpeta, s)['calidad'], 'sin pedirla (la de A2)')
            self.assertIsNone(criterio.medir('C0', mp4, fuentes[:1], carpeta, s, calidad=True)['calidad'])
            self.assertEqual(s.pedidas, [], 'sin pedirla o sin cortes, no se mide')

    def test_main_toma_el_lienzo_del_manifiesto(self):
        with tempfile.TemporaryDirectory() as carpeta:
            self.assertIsNone(criterio.lienzo_de_los_vectores(carpeta))
            os.makedirs(os.path.join(carpeta, 'vectores'))
            ruta = pathlib.Path(carpeta, 'vectores', 'manifiesto.json')
            ruta.write_text(json.dumps({'caso': 'R1', 'lienzo': LIENZO}), encoding='utf-8')
            self.assertEqual(criterio.lienzo_de_los_vectores(carpeta), LIENZO)
            for malo in ('no es json', '[]', '{"lienzo": 3}'):
                ruta.write_text(malo, encoding='utf-8')
                self.assertIsNone(criterio.lienzo_de_los_vectores(carpeta), malo)
            vistos = {}
            ruta.write_text(json.dumps({'lienzo': LIENZO}), encoding='utf-8')
            entradas = [{'nombre': f'clip{n}', 'relativePath': f'id{n}-r1.mp4'} for n in (1, 2, 3)]
            pathlib.Path(carpeta, 'plan.json').write_text(json.dumps({'entradas': entradas}), encoding='utf-8')

            def evaluar(caso, mp4, fuentes, trabajo=None, entrada=None, calidad=False):
                vistos.update(caso=caso, entrada=entrada, calidad=calidad)
                return {'veredicto': 'PASA', 'fallan': []}
            with mock.patch.object(criterio, 'evaluar', evaluar), mock.patch('builtins.print'):
                self.assertEqual(criterio.main(['criterio.py', 'R1', carpeta]), 0)
            self.assertEqual(vistos, {'caso': 'R1', 'entrada': LIENZO, 'calidad': True})

    def test_evaluar_pasa_la_entrada_a_los_datos(self):
        vistos = []

        def medir(caso, mp4, fuentes, trabajo, calidad=False):
            vistos.append(calidad)
            return copy.deepcopy(buenas_r1())
        with mock.patch.object(criterio, 'medir', medir), \
                mock.patch.object(criterio.sondas, 'version', lambda: 'ffmpeg version x'):
            resultado = criterio.evaluar('R1', '/x.mp4', [], None, LIENZO)
            criterio.evaluar('R1', '/x.mp4', [], None, LIENZO, calidad=True)
        self.assertEqual(vistos, [False, True])
        self.assertEqual((resultado['veredicto'], resultado['datos']['bitrateEntrada']['kbps'], resultado['herramienta']),
                         ('PASA', 1946, 'ffmpeg version x'))
        self.assertEqual(casos.esperado('R1')['level'], 41, 'CI-6 sigue en 4.1 a 1080p24')


if __name__ == '__main__':
    unittest.main()
