"""Pruebas de medida/separabilidad.py (F2, I1b-2a: SEP-1) sin ffmpeg, con fotogramas sintéticos: 18 fuentes en una
rueda alrededor de (128, 128), en el orden de la receta y con dMinFuentes ≈ 29,8 como R2c, y su grano a √2 del
centroide (en enteros: las cuentas salen exactas).
- radio() da el radio de etiquetar() (criterio.radio_tinte) y el par de clips; el borde exacto: peor = r/2 PASA y
  r/2 + 1e-6 FALLA, sin redondear, en salida(), en el estado que da juzgar() (P-F de la relectura de 6d6f985: los
  dos van al recibo como ×2,0) y en fuente() (la puerta del previo, con su propia comparación), y el peor de fuente()
  cae en un fotograma interior, con la regla de la salida (la guarda solo en los cortes, desde la decisión
  decision_pa_sep1_extremos_27_11 de revision-videos): la primera sin su último, las de en medio sin el primero ni
  el último y la última sin el primero. Lo que ve en los extremos, en tests/test_separabilidad_guarda.py.
- Por posición (lectura (b)) frente a etiquetar() y frente a la lectura (a), con sus mutantes: los clips 9 y 10
  cambiados FALLAN, aunque asignar por etiquetar() o mirar los centroides de la salida (margenSalida, un dato) los
  dejarían pasar; malEtiquetados = 2 × 94; margenCercano, el de las fuentes. Un corrimiento de ±3 hacia 128 PASA y
  uno de ±7 FALLA, con el umbral ×2 (×1 dejaría pasar el ±7 y ×4 haría fallar el ±3), y el Δ firmado de cada clip es
  su corrimiento, con su signo y en su orden.
- La guarda: un repetido en el corte no es de SEP-1 (lo ve CI-8); sin la guarda, SEP-1 fallaría. peorCortes lo ve.
  Cada clip mide sus fotogramas interiores (porClip n = 95, 94 × 16 y 95) y su Δ, frente a la referencia de su
  fuente por su posición, es (0, 0) exacto en la identidad, también en el 1 y el 18.
- El ±1 de CI-4, la salida con fotogramas de menos o de más, una fuente que falta y un clip sin fotogramas interiores
  (el 1 con uno solo o uno de en medio con dos): no se puede medir y SEP-1 FALLA con su motivo; y solo en los casos
  de casos.SEPARABILIDAD (en A2 no aparece).
- holgura() lee un metadata grabado (ffmpeg 7.1.5 de la herramienta), en una pasada con split en 6 freezedetect, y
  no lee lo de una pasada anterior; FREEZEDETECT no cambia, criterio.medir llama a congelados(mp4) con un argumento
  y mide la holgura sobre el MP4 evaluado.
- vectores.previo() deja separabilidadFuente en el manifiesto, con sus 9 claves; con unas fuentes sin ×2, cumple
  False, parar() para y documento no prepara; y vectores.main() sale con 1 y su mensaje en un caso puerta sin ×2 o
  con un congelado, y no en uno dato ni sin SEPARABILIDAD. Desde la relectura de 6d6f985: unas fuentes con fotogramas
  en el centroide de otra paran por el de SU fuente, no por el más cercano (R1); con un congelado de CI-8, documento
  tampoco prepara (P-B: la segunda capa, como la del ×2); y si una sonda falla en una fuente (sus estadísticas o su
  holgura), el previo falla cerrado (P-E). Y mide con la regla de la salida (LM1 de 2ebc3fb): un fotograma lejos en
  un corte no cuenta, y en el 0 de la 1, en el último de la 18 o junto a un corte, sí.
- linea_base_au8() (B1 y R2, I1b-2b) y las 2 líneas del resumen (veredicto.lineas).
"""
import contextlib
import io
import json
import math
import os
import pathlib
import re
import shutil
import sys
import tempfile
import unittest
from unittest import mock

from apoyo import AQUI

if str(AQUI / 'medida') not in sys.path:
    sys.path.insert(0, str(AQUI / 'medida'))
import casos  # noqa: E402
import criterio  # noqa: E402
import documento  # noqa: E402
import separabilidad as sep  # noqa: E402
import sondas  # noqa: E402
import vectores  # noqa: E402
import veredicto  # noqa: E402

# Lo que dejó metadata=mode=print de freezedetect en la herramienta (ffmpeg 7.1.5, arm64, 27-11) con un congelado.
GRABADO = 'frame:11   pts:5632    pts_time:0.458333\nlavfi.freezedetect.freeze_start=0.375\n'
RAMA = re.compile(r'freezedetect=n=([0-9.]+):d=0\.08,metadata=mode=print:key=lavfi\.freezedetect\.freeze_start:'
                  r'file=([^\[;,]+)')  # cada rama del grafo de holgura(): su n y su fichero
RIZO = ((1, 1), (-1, -1), (1, -1), (-1, 1))  # el grano: a √2 del centroide, que es su media exacta
N, FOTOGRAMAS = 18, 96


def rueda(n=N, radio=86):
    """Centroides enteros alrededor de (128, 128) en el orden de la receta (20·(7·(k−1) mód 18)°)."""
    return [(128 + round(radio * math.cos(math.radians(20 * (7 * k % 18)))),
             128 + round(radio * math.sin(math.radians(20 * (7 * k % 18))))) for k in range(n)]


def fuente(c, n=FOTOGRAMAS, corrimiento=(0, 0), grano=1):
    return [(c[0] + grano * du + corrimiento[0], c[1] + grano * dv + corrimiento[1])
            for du, dv in (RIZO[i % 4] for i in range(n))]


CENTROIDES = rueda()
COLOCACIONES = [(FOTOGRAMAS * k, FOTOGRAMAS) for k in range(N)]
POR_FUENTE = [fuente(c) for c in CENTROIDES]
# La guarda solo en los 17 cortes (decision_pa_sep1_extremos_27_11), a mano: los fotogramas interiores de R2c
# ([0, 95), [96(k−1)+1, 96k−1) de 2 a 17 y [1633, 1728)) y la referencia del Δ, por la posición de cada fuente (la 1
# sin su último fotograma, las de en medio sin el primero ni el último y la 18 sin el primero).
RANGOS = [range(0, 95), *(range(96 * k + 1, 96 * k + 95) for k in range(1, N - 1)), range(1633, 1728)]
INTERIORES = ([sep.centroide(POR_FUENTE[0][:-1])] + [sep.centroide(p[1:-1]) for p in POR_FUENTE[1:-1]]
              + [sep.centroide(POR_FUENTE[-1][1:])])


def salida(orden=range(N), corrimientos=None):
    """Los puntos de una salida: las fuentes en orden, cada una con su corrimiento (o ninguno)."""
    return [p for k in orden for p in fuente(CENTROIDES[k], corrimiento=(corrimientos or {}).get(k, (0, 0)))]


def etiquetas(puntos):
    return criterio.etiquetar([{'UAVG': u, 'VAVG': v} for u, v in puntos], CENTROIDES)


def hacia_128(paso):
    return {k: tuple(-paso if x > 128 else paso for x in c) for k, c in enumerate(CENTROIDES)}


def por_etiqueta(puntos):
    """El mutante: cada fotograma interior (RANGOS) al clip que le da etiquetar(), no al de su sitio. Su margen."""
    r, dadas = sep.radio(CENTROIDES)[0], etiquetas(puntos)
    peor = max(math.dist(puntos[i], CENTROIDES[dadas[i]]) for dentro in RANGOS for i in dentro if dadas[i] is not None)
    return r / peor


class Medida(unittest.TestCase):
    def test_radio_par_y_fuentes(self):
        self.assertEqual(sep.radio([(0, 0), (3, 4), (10, 0)]), (2.5, [1, 2]))
        r, par = sep.radio(CENTROIDES)
        self.assertEqual(r, criterio.radio_tinte(CENTROIDES), 'el radio de etiquetar()')
        self.assertAlmostEqual(2 * r, 29.8, delta=0.5, msg='como R2c')
        f = sep.fuente(POR_FUENTE)
        self.assertEqual((f['radio'], f['par'], f['peor'], f['margen'], f['cumple']), (r, par, math.sqrt(2),
                                                                                       r / math.sqrt(2), True))
        self.assertEqual((f['centroides'], f['interiores']), ([tuple(map(float, c)) for c in CENTROIDES], INTERIORES))
        self.assertEqual(sep.fuente(POR_FUENTE[:1])['cumple'], False, 'una sola fuente: no se mide')
        # Sin fotogramas interiores (la guarda solo en los cortes): la 18 con 1 (sin su primero, ninguno) o una de en
        # medio con 2 no se miden; la 1 o la 18 con 2 sí tienen uno (con la guarda de antes, no).
        for por_fuente, sin in (([*POR_FUENTE[:17], POR_FUENTE[17][:1]], True),
                                ([POR_FUENTE[0], POR_FUENTE[1][:2], *POR_FUENTE[2:]], True),
                                ([*POR_FUENTE[:17], POR_FUENTE[17][:2]], False),
                                ([POR_FUENTE[0][:2], *POR_FUENTE[1:]], False)):
            self.assertEqual('error' in sep.fuente(por_fuente), sin, [len(p) for p in por_fuente])

    def test_borde_exacto_sin_redondear(self):
        centros, colocaciones = [(0.0, 0.0), (10.0, 0.0)], [(0, 4), (4, 4)]
        for desvio, pasa in ((2.5, True), (2.5 + 1e-6, False), (2.4999999, True)):
            puntos = [(0.0, 0.0), (desvio, 0.0), (0.0, 0.0), (0.0, 0.0)] + [(10.0, 0.0)] * 4
            s = sep.salida(puntos, centros, colocaciones)
            self.assertEqual((s['cumple'], s['peorEn']), (pasa, {'clip': 1, 'fotograma': 1}), desvio)
            self.assertEqual(s['radio'], 5.0)
        self.assertEqual(sep.salida([(0.0, 0.0)] * 4 + [(10.0, 0.0)] * 4, centros, colocaciones)['margen'], math.inf)

    def test_juzgar_da_el_estado_sin_redondear(self):
        """(P-F de la relectura de 6d6f985) El estado de SEP-1 sale de cumple, sin redondear: con r = 5, peor = 2,5
        PASA y 2,5 + 1e-6 (×1,9999992) FALLA, aunque los dos van al recibo como ×2,0 (mutantes: decidir con el margen
        redondeado, o con margen > 2)."""
        e = casos.esperado('R2c')
        for desvio, pasa in ((2.5, True), (2.5 + 1e-6, False)):
            puntos = [(0.0, 0.0), (desvio, 0.0), (0.0, 0.0), (0.0, 0.0)] + [(10.0, 0.0)] * 4
            s, puestos = sep.salida(puntos, [(0.0, 0.0), (10.0, 0.0)], [(0, 4), (4, 4)]), []
            sep.juzgar(e, {'video': {'separabilidad': s}}, lambda *a: puestos.append(a))
            self.assertEqual([(x[0], x[1], x[2]['margen']) for x in puestos], [('SEP-1', pasa, 2.0)], desvio)

    def test_fuente_borde_exacto_y_guarda(self):
        """fuente(), la puerta del previo (E14), decide con su propia comparación: peor = r/2 cumple y r/2 + 1e-6 no,
        sin redondear (mutantes: cumple siempre, umbral ×1 o el margen redondeado); y su peor cae en un fotograma
        interior con la regla de la salida (decision_pa_sep1_extremos_27_11): la primera fuente desde su 0 y sin su
        último, que es de corte, y la última sin su primero y hasta su último (mutantes: con la guarda de antes, a los
        dos lados, no se ven el 3,0 del 0 de la primera ni el 4,0 del último de la segunda; sin la guarda, salen el 4,0
        del último de la primera y el 5,0 del 0 de la segunda)."""
        otra = [(10.0, 0.0)] * 4  # r = 5: su centroide, a 10 del de la primera, que es (0, 0) exacto
        for desvio, cumple in ((2.5, True), (2.5 + 1e-6, False), (2.4999999, True)):
            f = sep.fuente([[(0.0, 0.0), (desvio, 0.0), (-desvio, 0.0), (0.0, 0.0)], otra])
            self.assertEqual((f['radio'], f['peor'], f['peorEn'], f['cumple']),
                             (5.0, desvio, {'clip': 1, 'fotograma': 1}, cumple), desvio)
        f = sep.fuente([[(3.0, 0.0), (1.0, 0.0), (-1.0, 0.0), (-3.0, 0.0)], otra])
        self.assertEqual((f['peor'], f['peorEn']), (3.0, {'clip': 1, 'fotograma': 0}), 'la primera, desde su 0')
        f = sep.fuente([[(1.0, 0.0), (2.0, 0.0), (1.0, 0.0), (-4.0, 0.0)], otra])
        self.assertEqual((f['peor'], f['peorEn']), (2.0, {'clip': 1, 'fotograma': 1}), 'sin su último, de corte')
        f = sep.fuente([[(0.0, 0.0)] * 4, [(15.0, 0.0), (10.0, 0.0), (9.0, 0.0), (6.0, 0.0)]])
        self.assertEqual((f['radio'], f['peor'], f['peorEn']), (5.0, 4.0, {'clip': 2, 'fotograma': 3}),
                         'la última, sin su primero (de corte) y hasta su último')

    def test_identidad_y_datos(self):
        puntos = salida()
        s = sep.salida(puntos, CENTROIDES, COLOCACIONES, etiquetas(puntos), INTERIORES)
        f = sep.fuente(POR_FUENTE)
        self.assertEqual((s['margen'], s['margenCercano'], s['malEtiquetados']), (f['margen'], f['margenCercano'], 0))
        self.assertAlmostEqual(s['dMinSalida'], f['dMinFuentes'], delta=0.1,
                               msg='la lectura (a), con los centroides interiores de la salida: un dato, casi igual')
        self.assertEqual([x['delta'] for x in s['porClip']], [[0.0, 0.0]] * N,
                         'Δ = (0, 0) exacto, también en el 1 y el 18')
        self.assertEqual([x['n'] for x in s['porClip']], [len(x) for x in RANGOS])
        self.assertEqual([x['n'] for x in s['porClip']], [95] + [94] * 16 + [95], 'la guarda solo en los cortes')
        self.assertEqual((s['peorCortes'], s['margenCortes']), (math.sqrt(2), s['radio'] / math.sqrt(2)))
        self.assertEqual((s['n'], s['esperados'], s['umbral'], s['guarda']), (1728, 1728, 2.0, 1))
        self.assertIsNone(sep.salida(puntos, CENTROIDES, COLOCACIONES)['malEtiquetados'], 'sin etiquetas, None')
        self.assertEqual([x['delta'] for x in sep.salida(puntos, CENTROIDES, COLOCACIONES)['porClip']], [None] * N)

    def test_por_posicion_frente_a_etiquetar_y_a_la_lectura_a(self):
        orden = [*range(8), 9, 8, *range(10, N)]
        puntos = salida(orden)
        s = sep.salida(puntos, CENTROIDES, COLOCACIONES, etiquetas(puntos), INTERIORES)
        previsto = sep.salida([p for k in orden for p in POR_FUENTE[k]], CENTROIDES, COLOCACIONES)
        self.assertEqual((s['cumple'], s['margen'], s['malEtiquetados']), (False, previsto['margen'], 2 * 94))
        self.assertLess(s['margen'], 1, 'el cambio de sitio se ve por posición')
        self.assertEqual(s['margenCercano'], sep.fuente(POR_FUENTE)['margenCercano'], 'sin colapso de color')
        self.assertGreaterEqual(por_etiqueta(puntos), sep.UMBRAL, 'mutante: por etiquetar() pasaría')
        self.assertGreaterEqual(s['margenSalida'], sep.UMBRAL, 'mutante: la lectura (a) pasaría (es un dato)')
        self.assertEqual(s['peorEn']['clip'], 9)

    def test_corrimientos_hacia_128_y_el_umbral(self):
        margenes = {}
        for paso, pasa in ((3, True), (7, False)):
            signos = hacia_128(paso)
            puntos = salida(corrimientos=signos)
            s = sep.salida(puntos, CENTROIDES, COLOCACIONES, etiquetas(puntos), INTERIORES)
            self.assertEqual(s['cumple'], pasa, paso)
            for k, x in enumerate(s['porClip']):  # el Δ firmado (salida − fuente): el corrimiento, con su signo y orden
                for medido, pedido in zip(x['delta'], signos[k]):
                    self.assertAlmostEqual(medido, pedido, places=9, msg=(paso, k))
            self.assertEqual(len({tuple(x) for x in signos.values()}), 4, 'los 4 signos: un signo o un orden mal se ve')
            self.assertEqual(s['malEtiquetados'], 0)
            self.assertGreaterEqual(s['margenSalida'], sep.UMBRAL, 'la lectura (a) no lo ve')
            margenes[paso] = s['margen']
        self.assertTrue(1 <= margenes[7] < 2 <= margenes[3] < 4, 'mutantes: el umbral ×1 dejaría pasar el ±7 y el ×4 '
                        f'haría fallar el ±3 ({margenes})')

    def test_la_guarda(self):
        puntos = salida()
        puntos[FOTOGRAMAS] = puntos[FOTOGRAMAS - 1]  # el 96, primero del clip 2, repite el 95 (del clip 1)
        s = sep.salida(puntos, CENTROIDES, COLOCACIONES, etiquetas(puntos), INTERIORES)
        self.assertTrue(s['cumple'], 'un repetido en el corte es de CI-8, no de SEP-1')
        self.assertGreater(s['peorCortes'], s['radio'], 'peorCortes, un dato, lo ve')
        self.assertFalse(sep.salida(puntos, CENTROIDES, COLOCACIONES, guarda=0)['cumple'], 'mutante: sin la guarda')

    def test_no_se_puede_medir(self):
        puntos = salida()
        for n, bien in ((1727, True), (1729, True), (1726, False), (1730, False)):
            hecho = sep.salida((puntos + [puntos[-1]] * 2)[:n], CENTROIDES, COLOCACIONES)
            self.assertEqual('error' not in hecho, bien, n)
        self.assertIn('(CI-4)', sep.salida(puntos[:1726], CENTROIDES, COLOCACIONES)['error'])
        self.assertIn('falta una fuente', sep.salida(puntos, CENTROIDES[:17], COLOCACIONES)['error'])
        # Sin fotogramas interiores (la guarda solo en los cortes): el clip 1 con 1 fotograma o uno de en medio con 2;
        # el primero y el último con 2 sí tienen uno (con la guarda de antes, no).
        self.assertIn('el clip 1 se queda sin fotogramas interiores',
                      sep.salida(puntos[:4], CENTROIDES[:2], [(0, 1), (1, 3)])['error'])
        self.assertIn('el clip 2 se queda sin fotogramas interiores',
                      sep.salida(puntos[:6], CENTROIDES[:3], [(0, 2), (2, 2), (4, 2)])['error'])
        self.assertNotIn('error', sep.salida(puntos[:4], CENTROIDES[:2], [(0, 2), (2, 2)]))
        e = casos.esperado('R2c')
        for m, motivo in (({'video': {'error': 'sin las fuentes de los clips'}}, 'sin las fuentes de los clips'),
                          ({'video': {'separabilidad': {'error': 'x (CI-4)', 'cumple': False}}}, 'x (CI-4)'),
                          ({'video': None}, 'sin medir')):
            puestos = []
            sep.juzgar(e, m, lambda *a: puestos.append(a))
            self.assertEqual([(x[0], x[1], x[2]) for x in puestos], [('SEP-1', False, None)])
            self.assertIn(motivo, puestos[0][3])
        puestos = []
        sep.juzgar(casos.esperado('A2'), {'video': {'error': 'x'}}, lambda *a: puestos.append(a))
        self.assertEqual(puestos, [], 'en A2, SEP-1 no aparece (ni como NO_APLICA)')
        self.assertEqual((sep.medir(casos.esperado('A2'), [], CENTROIDES, []), sep.datos(casos.esperado('K1'), {})),
                         ({}, {}))


class Holgura(unittest.TestCase):
    def setUp(self):
        self.carpeta = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.carpeta, True)

    def falso(self, codigo=0, contenido=GRABADO):
        """Un sondas falso: su correr escribe cada file= del grafo con contenido y anota el argv."""
        vistos = []

        def correr(argv, binario=False, plazo=sondas.PLAZO):
            vistos.append(argv)
            for ruta in re.findall(r'file=([^\[;,]+)', argv[argv.index('-filter_complex') + 1]):
                if codigo == 0:
                    pathlib.Path(ruta).write_text(contenido, encoding='utf-8')
            return codigo, '', ''
        return mock.Mock(correr=correr), vistos

    def test_un_metadata_grabado_en_una_pasada(self):
        self.assertEqual(sep.leer_holgura(GRABADO), 1)
        self.assertEqual(sep.leer_holgura(GRABADO * 3 + 'frame:9 pts:9\n'), 3)
        falso, vistos = self.falso()
        self.assertEqual(sep.holgura('/x.mp4', self.carpeta, falso), dict.fromkeys(
            ('0.001', '0.0011', '0.0012', '0.0013', '0.0015', '0.002'), 1))
        argv = vistos[0]
        self.assertEqual((argv[:3], argv[argv.index('-i') + 1], argv[-4:]),
                         (sondas.FFMPEG, '/x.mp4', ['[o]', '-f', 'null', '-']))
        grafo = argv[argv.index('-filter_complex') + 1]
        self.assertTrue(grafo.startswith('[0:v:0]split=6[h0][h1][h2][h3][h4][h5];'))
        self.assertEqual(re.findall(r'freezedetect=n=([0-9.]+):d=0\.08', grafo), [str(n) for n in sep.N_HOLGURA])
        self.assertEqual((grafo.count('[o]'), grafo.count(',nullsink')), (1, 5))

    def test_no_lee_lo_de_antes_y_sin_ffmpeg_none(self):
        falso, _ = self.falso()
        sep.holgura('/x.mp4', self.carpeta, falso)
        self.assertIsNone(sep.holgura('/x.mp4', self.carpeta, self.falso(codigo=1)[0]))
        self.assertFalse(os.listdir(self.carpeta), 'lo de la pasada anterior se borra antes')

    def test_freezedetect_y_congelados_con_un_argumento(self):
        from test_criterio_18 import SondasFalsas18, catalogo
        self.assertEqual(sondas.FREEZEDETECT, 'freezedetect=n=0.001:d=0.08', 'CI-8 no cambia')
        falsas = SondasFalsas18()
        with catalogo():
            criterio.CENTROIDES.clear()
            criterio.medir('P18', falsas.mp4(self.carpeta), falsas.fuentes(self.carpeta), self.carpeta, falsas)
        self.assertEqual(falsas.congelados_vistos, [(falsas.ruta,)], 'congelados(mp4), sin n')
        self.assertEqual(len(falsas.holguras), 1, 'y la holgura, en su pasada aparte')
        argv = falsas.holguras[0]
        self.assertEqual(argv[argv.index('-i') + 1], falsas.ruta, 'la holgura, del MP4 evaluado (no de una fuente)')


class Falsas:
    """Las sondas de vectores.previo: las estadísticas de cada fuente (por_fuente, en su orden) y, en la pasada de la
    holgura, un congelado en cada n salvo en el de CI-8."""

    def __init__(self, por_fuente=POR_FUENTE):
        self.por_fuente = por_fuente

    def estadisticas(self, ruta, trabajo, nombre):
        k = int(os.path.basename(ruta)[4:-4]) - 1
        return [{'UAVG': u, 'VAVG': v} for u, v in self.por_fuente[k]]

    @staticmethod
    def correr(argv, binario=False, plazo=0):
        for n, ruta in RAMA.findall(argv[argv.index('-filter_complex') + 1]):
            pathlib.Path(ruta).write_text('' if n == '0.001' else GRABADO, encoding='utf-8')
        return 0, '', ''


class Previo(unittest.TestCase):
    def setUp(self):
        self.carpeta = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.carpeta, True)
        self.manifiesto = {'caso': 'R2c', 'clips': [{'nombre': f'clip{k}', 'fichero': f'clip{k}.mp4'}
                                                    for k in range(1, 19)]}
        os.makedirs(os.path.join(self.carpeta, 'vectores'))

    def test_previo_deja_el_previo_en_el_manifiesto(self):
        """Con la rueda: las 9 claves, el peor (√2) en el 0 de la 1 y documento prepara. Y mide con la regla de la
        salida, rangos() (LM1 de la lente de mutantes de 2ebc3fb): un fotograma a más de 10 de su centroide
        (r/2 ≈ 7,36) en un corte (el último de la 1, el primero de la 2 o el de la 18) no cuenta, y en el 0 de la 1,
        el último de la 18 o junto a un corte (el 94 de la 1 o el 1 de la 18) cuenta y es el peor (mutantes: el previo
        sin guarda, M23, con la de antes o con una de 2)."""
        fuente_ = vectores.previo('R2c', self.manifiesto, self.carpeta, Falsas())
        guardado = json.loads(pathlib.Path(self.carpeta, 'vectores', 'manifiesto.json').read_text(encoding='utf-8'))
        self.assertEqual(guardado['separabilidadFuente'], fuente_)
        self.assertEqual(set(fuente_), {'dMinFuentes', 'par', 'radio', 'peor', 'peorEn', 'margen', 'cumple',
                                        'congelados', 'congeladosPorClip'}, 'las 9 del diseño (2.1), que van al recibo')
        r, par = sep.radio(CENTROIDES)
        self.assertEqual({k: fuente_[k] for k in ('dMinFuentes', 'par', 'radio', 'peor', 'peorEn', 'margen', 'cumple')},
                         {'dMinFuentes': round(2 * r, 4), 'par': par, 'radio': round(r, 4),
                          'peor': round(math.sqrt(2), 4), 'peorEn': {'clip': 1, 'fotograma': 0},  # la 1, desde su 0
                          'margen': round(r / math.sqrt(2), 4), 'cumple': True})
        self.assertEqual(fuente_['congelados'], {'0.001': 0, **dict.fromkeys(('0.0011', '0.0012', '0.0013', '0.0015',
                                                                                '0.002'), 18)})
        self.assertEqual(len(fuente_['congeladosPorClip']), 18)
        self.assertEqual(documento.separabilidad_fuente('R2c', self.carpeta), fuente_, '×2 y 0 congelados: se prepara')
        self.assertIsNone(vectores.previo('A2', self.manifiesto, self.carpeta, Falsas()), 'solo en casos.SEPARABILIDAD')
        for clip, fotograma, cuenta in ((1, 95, False), (2, 0, False), (18, 0, False), (1, 0, True), (18, 95, True),
                                        (1, 94, True), (18, 1, True)):
            fuentes = [list(p) for p in POR_FUENTE]
            u, v = fuentes[clip - 1][fotograma]
            fuentes[clip - 1][fotograma] = (u + 12, v)
            with self.subTest(clip=clip, fotograma=fotograma):
                fuente_ = vectores.previo('R2c', self.manifiesto, self.carpeta, Falsas(fuentes))
                self.assertEqual((fuente_['cumple'], fuente_['peorEn'] == {'clip': clip, 'fotograma': fotograma}),
                                 (not cuenta, cuenta), fuente_['peorEn'])

    def test_unas_fuentes_sin_x2_paran_antes_de_las_credenciales(self):
        """El lado que falla del previo (E14, pregunta 6 del visto): con el grano a 7√2 de su centroide (peor > r/2) y
        sin congelados de CI-8, cumple es False por el ×2, parar() para y documento no prepara."""
        gruesas = Falsas([fuente(c, grano=7) for c in CENTROIDES])
        fuente_ = vectores.previo('R2c', self.manifiesto, self.carpeta, gruesas)
        r = sep.radio(CENTROIDES)[0]
        self.assertEqual((fuente_['cumple'], fuente_['margen'], fuente_['congelados']['0.001']),
                         (False, round(r / math.hypot(7, 7), 4), 0))
        self.assertTrue(vectores.parar('R2c', fuente_), 'para antes de pedir las credenciales')
        with self.assertRaisesRegex(ValueError, 'no separan los 18 tintes con margen ×2'):
            documento.separabilidad_fuente('R2c', self.carpeta)

    def test_unas_fuentes_con_el_tinte_de_otra_paran_por_su_centroide(self):
        """(R1 de la relectura de 6d6f985) La puerta de fuente() mira el centroide de SU fuente, no el más cercano: con
        tres fotogramas interiores de la fuente 1 en el centroide de la 2, margen ×0,0871 < 2 ≤ margenCercano ×2,1392,
        así que cumple es False, parar() para y documento no prepara (mutantes: decidir con margenCercano, o medir el
        peor frente al centroide más cercano)."""
        contaminadas = [fuente(c) for c in CENTROIDES]
        contaminadas[0][40:43] = [CENTROIDES[1]] * 3
        f = sep.fuente(contaminadas)
        self.assertEqual((f['cumple'], round(f['margen'], 4), round(f['margenCercano'], 4), f['peorEn']),
                         (False, 0.0871, 2.1392, {'clip': 1, 'fotograma': 40}))
        self.assertTrue(f['margen'] < sep.UMBRAL <= f['margenCercano'])
        fuente_ = vectores.previo('R2c', self.manifiesto, self.carpeta, Falsas(contaminadas))
        self.assertEqual((fuente_['cumple'], fuente_['margen'], fuente_['congelados']['0.001']), (False, 0.0871, 0))
        self.assertTrue(vectores.parar('R2c', fuente_), 'para antes de pedir las credenciales')
        with self.assertRaisesRegex(ValueError, 'no separan los 18 tintes con margen ×2'):
            documento.separabilidad_fuente('R2c', self.carpeta)

    def test_un_congelado_de_ci8_para_y_documento_tampoco_prepara(self):
        """(P-B de la relectura de 6d6f985) Con ×2 y un congelado de CI-8 (n 0,001) en una fuente, cumple es True pero
        el previo para (vectores.parar) y documento tampoco prepara: la segunda capa, como la del ×2, por si el código
        de salida de vectores se perdiera por el camino (docker, herramienta.sh o el paso del YAML)."""
        class Congelada(Falsas):
            @staticmethod
            def correr(argv, binario=False, plazo=0):
                Falsas.correr(argv)
                if argv[argv.index('-i') + 1].endswith('/clip5.mp4'):  # su rama de n 0,001 también ve un congelado
                    ramas = dict(RAMA.findall(argv[argv.index('-filter_complex') + 1]))
                    pathlib.Path(ramas['0.001']).write_text(GRABADO, encoding='utf-8')
                return 0, '', ''
        fuente_ = vectores.previo('R2c', self.manifiesto, self.carpeta, Congelada())
        self.assertEqual((fuente_['cumple'], fuente_['congelados']['0.001']), (True, 1))
        self.assertTrue(vectores.parar('R2c', fuente_))
        with self.assertRaisesRegex(ValueError, r'tienen congelados de CI-8 o no se contaron \(a n 0,001: 1\) \(E14\)'):
            documento.separabilidad_fuente('R2c', self.carpeta)

    def test_si_una_sonda_falla_el_previo_falla_cerrado(self):
        """(P-E de la relectura de 6d6f985) Si una sonda falla en una fuente, el previo no la salta: sin sus
        estadísticas, fuente() da su error y cumple False; sin los ficheros de su holgura, los congelados son None (no
        la suma de las demás). En los dos casos, parar() para y documento no prepara."""
        class SinEstadisticas(Falsas):
            def estadisticas(self, ruta, trabajo, nombre):
                return None if ruta.endswith('/clip5.mp4') else super().estadisticas(ruta, trabajo, nombre)

        class SinHolgura(Falsas):
            @staticmethod
            def correr(argv, binario=False, plazo=0):  # corre, pero no deja los 6 ficheros de la holgura del clip 5
                return (0, '', '') if argv[argv.index('-i') + 1].endswith('/clip5.mp4') else Falsas.correr(argv)
        fuente_ = vectores.previo('R2c', self.manifiesto, self.carpeta, SinEstadisticas())
        self.assertEqual((fuente_['cumple'], 'error' in fuente_, fuente_['congelados']['0.001']), (False, True, 0))
        self.assertTrue(vectores.parar('R2c', fuente_))
        with self.assertRaisesRegex(ValueError, 'no separan los 18 tintes con margen ×2'):
            documento.separabilidad_fuente('R2c', self.carpeta)
        fuente_ = vectores.previo('R2c', self.manifiesto, self.carpeta, SinHolgura())
        self.assertEqual((fuente_['cumple'], fuente_['congelados'], fuente_['congeladosPorClip'][4]),
                         (True, None, None))
        self.assertTrue(vectores.parar('R2c', fuente_))
        with self.assertRaisesRegex(ValueError, r'congelados de CI-8 o no se contaron \(a n 0,001: None\)'):
            documento.separabilidad_fuente('R2c', self.carpeta)

    def test_main_para_antes_de_las_credenciales(self):
        bueno = {'cumple': True, 'margen': 6.7, 'congelados': {'0.001': 0}}
        manifiesto = {'ffmpeg': 'ffmpeg version x', 'clips': [{'nombre': 'clip1', 'bytes': 1, 'sha256': 'a', 'ms': 1}]}
        for caso, fuente_, criterio_, salida in (
                ('R2c', bueno, 'puerta', 0), ('R2c', {**bueno, 'cumple': False}, 'puerta', 1),
                ('R2c', {**bueno, 'congelados': {'0.001': 1}}, 'puerta', 1), ('R2c', {**bueno, 'congelados': None},
                                                                              'puerta', 1),
                ('R2c', {**bueno, 'cumple': False}, 'dato', 0), ('A2', None, 'puerta', 0)):
            with self.subTest(fuente=fuente_, criterio=criterio_), \
                    mock.patch.dict(casos.CASOS, {caso: {**casos.CASOS[caso], 'criterio': criterio_}}), \
                    mock.patch.object(vectores, 'generar', lambda c, d: manifiesto), \
                    mock.patch.object(vectores, 'previo', lambda c, m, d: fuente_), \
                    contextlib.redirect_stdout(io.StringIO()) as impreso:
                self.assertEqual(vectores.main(['vectores.py', caso, self.carpeta]), salida)
            lineas = impreso.getvalue().splitlines()
            self.assertEqual(json.loads(lineas[0]).get('separabilidadFuente'), fuente_ or None)
            if salida:
                self.assertEqual(lineas[1:], [f'::error::{caso}: las fuentes no separan los 18 tintes con margen ×2 o '
                                              'tienen congelados de CI-8 (E14): PARAR antes de pedir las credenciales'])
            else:
                self.assertEqual(len(lineas), 1)


class LineaBaseYResumen(unittest.TestCase):
    def test_linea_base_de_au8(self):
        e = casos.esperado('R2c')
        au8 = [{'L': 1.1, 'R': 1.17} for _ in e['cortes']]
        au8[8] = {'L': 1.2, 'R': 1.45}
        resultados = [{'id': 'AU-8', 'medido': au8}]
        self.assertEqual(sep.linea_base_au8(e, resultados), {}, 'R2c no la lleva (B1 y R2, I1b-2b)')
        con = {**casos.SEPARABILIDAD['R2c'], 'lineaBaseAu8': casos.LINEA_BASE_AU8}
        with mock.patch.dict(casos.SEPARABILIDAD, {'R2c': con}):
            self.assertEqual(sep.linea_base_au8(e, resultados), {'lineaBaseAu8': {
                'max': 1.45, 'corte': '863|864', 'canal': 'R', 'pegada': True, 'pasa': True}})
            for cifra, pegada, pasa in ((1.39, False, True), (1.4, True, True), (1.5, True, True),
                                        (1.51, False, False)):
                au8[8] = {'L': 1.2, 'R': cifra}
                linea = sep.linea_base_au8(e, resultados)['lineaBaseAu8']
                self.assertEqual((linea['pegada'], linea['pasa']), (pegada, pasa), cifra)
            au8[3] = {'L': None, 'R': 1.0}
            self.assertFalse(sep.linea_base_au8(e, resultados)['lineaBaseAu8']['pasa'], 'sin todos los cortes')
            self.assertFalse(sep.linea_base_au8(e, [])['lineaBaseAu8']['pasa'])

    def test_las_lineas_del_resumen(self):
        datos = {'separabilidad': {'margen': 6.7179, 'radio': 14.9221, 'peor': 2.2213, 'malEtiquetados': 0,
                                   'peorEn': {'clip': 5, 'fotograma': 468}, 'margenCortes': 43.2475},
                 'holgura': {'0.001': 0, '0.002': 336}}
        compacto = veredicto.compacto({'veredicto': 'PASA', 'puerta': True, 'fallan': [], 'datos': datos, 'ci': [
            {'id': 'SEP-1', 'estado': 'PASA', 'medido': {'margen': 6.7179}}]})
        lineas = veredicto.lineas({'criterio': compacto, 'separabilidadFuente': {'margen': 6.7196}})
        self.assertEqual(lineas[1], '  - Separabilidad tras FilmCraft (SEP-1, puerta ×2): margen ×6.7179, r 14.9221, '
                                    'peor 2.2213 en el clip 5, fotograma 468; fuentes ×6.7196; malEtiquetados 0; '
                                    "cortes ×43.2475; congelados por n (holgura, dato): {'0.001': 0, '0.002': 336}")
        self.assertIn('  - SEP-1: PASA · {"margen": 6.7179}', lineas)
        linea = {'max': 1.45, 'corte': '863|864', 'canal': 'R', 'pegada': True, 'pasa': True}
        con = veredicto.lineas({'criterio': {**compacto, 'datos': {**datos, 'lineaBaseAu8': linea}}})
        self.assertEqual(con[2], '  - Línea base de AU-8 (T6, dato): máximo 1.45 en el corte 863|864 (R); tope 1,5; '
                                 'pegada sí')
        self.assertIn('fuentes sin medir', con[1])
        sin = veredicto.lineas({'criterio': {**compacto, 'datos': {}}})
        self.assertFalse([x for x in sin if 'Separabilidad' in x or 'Línea base' in x], 'sin SEP-1, sin líneas')
        roto = veredicto.lineas({'criterio': {**compacto, 'datos': {'separabilidad': {'error': 'x'}, 'holgura': None}}})
        self.assertIn('no se puede medir (x)', roto[1])


if __name__ == '__main__':
    unittest.main()
