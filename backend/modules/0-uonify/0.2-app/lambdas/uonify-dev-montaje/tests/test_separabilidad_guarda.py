"""Pruebas de la guarda de SEP-1 en los extremos (F2, I1b-2a: P-A de la relectura de 6d6f985 y la decisión de
revision-videos decision_pa_sep1_extremos_27_11, C-A1 a C-A4), sin ffmpeg, con la rueda de test_separabilidad. Son de
lado que falla: con la guarda de antes (a los dos lados de cada clip), ninguna pasa.
- separabilidad.rangos(), la única regla: en R2c, [0, 95), [96(k−1)+1, 96k−1) de 2 a 17 y [1633, n), con n de 1727 a
  1729 (todos menos los 34 fotogramas de los 17 cortes); un lado que no es un corte no lleva guarda, y todo va
  recortado a lo medido. En las fuentes, la misma regla sobre su concatenación (rangos_fuentes()).
- porClip n = [95, 94 × 16, 95] con 1728 fotogramas, y en el 18, 94 con 1727 y 96 con 1729 (el de más se mide).
- En salida(), el fotograma 0, el último y el de más, con el croma de otro clip, FALLAN; los de un corte, no (son de
  CI-8). En fuente(), el fotograma 0 de la fuente 1 y el último de la 18 cuentan, y los de los cortes no.
- La identidad por el camino del criterio (autoprueba_tintes.medir_fuentes y medir_sep, que llama a
  criterio.medir_video, con sus cachés): Δ = (0, 0) exacto en los 18 clips, también con las fuentes en otro orden
  (cada fichero en otro sitio) y otra vez en el suyo. La referencia del Δ sale de la posición de cada fuente, no de
  su fichero (mutante: una caché de interiores por fichero).
"""
import math
import os
import pathlib
import shutil
import sys
import tempfile
import unittest
from unittest import mock

from apoyo import AQUI
from test_separabilidad import CENTROIDES, COLOCACIONES, POR_FUENTE, salida

if str(AQUI / 'medida') not in sys.path:
    sys.path.insert(0, str(AQUI / 'medida'))
import autoprueba_tintes as at  # noqa: E402
import casos  # noqa: E402
import criterio  # noqa: E402
import separabilidad as sep  # noqa: E402
import sondas  # noqa: E402


def r2c(n):
    """Los rangos de R2c con n fotogramas medidos, a mano, como los escribe el convenio."""
    return [(0, 95), *((96 * (k - 1) + 1, 96 * k - 1) for k in range(2, 18)), (1633, n)]


def tramos(rangos):
    return [(r.start, r.stop) for r in rangos]


class Rangos(unittest.TestCase):
    def test_los_rangos_exactos_de_r2c(self):
        colocaciones = [(x['inicio'], x['fotogramas']) for x in casos.clips('R2c')]
        self.assertEqual(colocaciones, COLOCACIONES)
        for n in (1727, 1728, 1729):
            with self.subTest(n=n):
                self.assertEqual(tramos(sep.rangos(colocaciones, n)), r2c(n))
        cortes = {i for a, b in casos.esperado('R2c')['cortes'] for i in (a, b)}
        medidos = [i for r in sep.rangos(colocaciones, 1728) for i in r]
        self.assertEqual((len(cortes), medidos), (34, [i for i in range(1728) if i not in cortes]),
                         'todos menos los dos de cada uno de los 17 cortes')
        self.assertEqual(tramos(sep.rangos_fuentes([96] * 18)), [(0, 95)] + [(1, 95)] * 16 + [(1, 96)],
                         'la 1 sin su último, de la 2 a la 17 sin el primero ni el último y la 18 sin el primero')

    def test_sin_guarda_donde_no_hay_corte_y_recortado_a_lo_medido(self):
        self.assertEqual(tramos(sep.rangos([(0, 4), (6, 4), (10, 4)], 14)), [(0, 4), (6, 9), (11, 14)],
                         'entre el 1 y el 2 hay un hueco: ninguno de los dos lleva guarda en ese lado')
        self.assertEqual(tramos(sep.rangos([(0, 4), (4, 4)], 6)), [(0, 3), (5, 6)], 'el último, hasta lo medido')
        self.assertEqual(tramos(sep.rangos([(0, 4), (4, 4)], 8, guarda=0)), [(0, 4), (4, 8)])
        self.assertEqual(tramos(sep.rangos_fuentes([3, 4, 2])), [(0, 2), (1, 3), (1, 2)])


class Extremos(unittest.TestCase):
    def test_porclip_n_con_1727_1728_y_1729(self):
        puntos = salida()
        for n, ultimo in ((1727, 94), (1728, 95), (1729, 96)):
            with self.subTest(n=n):
                hecho = sep.salida((puntos + [puntos[-1]])[:n], CENTROIDES, COLOCACIONES)
                self.assertEqual([x['n'] for x in hecho['porClip']], [95] + [94] * 16 + [ultimo])
                self.assertTrue(hecho['cumple'], 'un duplicado del último pasa')

    def test_cada_extremo_cuenta_y_los_de_los_cortes_no(self):
        r = sep.radio(CENTROIDES)[0]
        for nombre, sitio, centro, en in (
                ('el 0 al croma del clip 18', 0, CENTROIDES[17], {'clip': 1, 'fotograma': 0}),
                ('el 1727 al del clip 1', 1727, CENTROIDES[0], {'clip': 18, 'fotograma': 1727}),
                ('uno de más al del clip 3', 1728, CENTROIDES[2], {'clip': 18, 'fotograma': 1728}),
                ('el 95, de corte, al del clip 10', 95, CENTROIDES[9], None),
                ('el 1632, de corte, al del clip 10', 1632, CENTROIDES[9], None)):
            with self.subTest(defecto=nombre):
                puntos = salida()
                puntos[sitio:sitio + 1] = [centro]
                s = sep.salida(puntos, CENTROIDES, COLOCACIONES)
                if en is None:  # de corte: SEP-1 no lo mide (lo ve CI-8)
                    self.assertTrue(s['cumple'])
                    self.assertGreater(s['peorCortes'], s['radio'], 'peorCortes, un dato, lo ve')
                    continue
                self.assertEqual((s['cumple'], s['peorEn']), (False, en))
                self.assertEqual(s['margen'], r / math.dist(centro, CENTROIDES[en['clip'] - 1]))

    def test_fuente_cuenta_el_0_de_la_1_y_el_ultimo_de_la_18(self):
        for fuente_, fotograma, cuenta in ((0, 0, True), (17, 95, True), (0, 95, False), (1, 0, False),
                                           (8, 95, False), (17, 0, False)):
            with self.subTest(fuente=fuente_ + 1, fotograma=fotograma):
                por_fuente = [list(p) for p in POR_FUENTE]
                u, v = por_fuente[fuente_][fotograma]
                por_fuente[fuente_][fotograma] = (u + 10, v)  # entre r/2 y r de su centroide
                f = sep.fuente(por_fuente)
                if cuenta:
                    self.assertEqual((f['cumple'], f['peorEn']), (False, {'clip': fuente_ + 1, 'fotograma': fotograma}))
                else:
                    self.assertTrue(f['cumple'], 'el de un corte no cuenta')
                    self.assertNotEqual(f['peorEn'], {'clip': fuente_ + 1, 'fotograma': fotograma})


class Identidad(unittest.TestCase):
    """La identidad (las fuentes seguidas, como concat -c copy) por el camino del criterio de «conocidas»."""

    def setUp(self):
        self.carpeta = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.carpeta, True)
        self.rutas = [os.path.join(self.carpeta, f'clip{k}.mp4') for k in range(1, 19)]
        for k, ruta in enumerate(self.rutas, 1):
            pathlib.Path(ruta).write_bytes(b'v' * k)
        self.de, self.salidas, self.vistas = dict(zip(self.rutas, POR_FUENTE)), {}, []

    def estadisticas(self, ruta, trabajo, nombre='croma'):
        """sondas.estadisticas falsa: cada fuente por su fichero (no por su sitio), y cada salida, sus fuentes
        seguidas."""
        self.vistas.append(ruta)
        puntos = self.de.get(ruta) or [p for x in self.salidas[ruta] for p in self.de[x]]
        return [{'UAVG': u, 'VAVG': v} for u, v in puntos]

    def identidad(self, rutas):
        """SEP-1 de la identidad de rutas (las fuentes en ese orden, que es el del catálogo para el criterio)."""
        mp4 = os.path.join(self.carpeta, f'identidad{len(self.salidas)}.mp4')
        self.salidas[mp4] = list(rutas)
        self.vistas.clear()
        hecho = at.medir_sep(mp4, list(rutas), self.carpeta)
        self.assertEqual(self.vistas, [mp4], 'las fuentes salen de la caché')
        return hecho

    def test_delta_exacto_en_los_18_con_sus_caches(self):
        al_reves = self.rutas[::-1]
        with mock.patch.object(sondas, 'estadisticas', self.estadisticas):
            self.assertEqual(at.medir_fuentes(self.rutas, self.carpeta), POR_FUENTE)
            self.assertEqual({criterio.PUNTOS[(r, os.path.getsize(r))] == p for r, p in self.de.items()}, {True})
            for nombre, rutas in (('en su orden', self.rutas), ('al revés', al_reves), ('otra vez en su orden',
                                                                                        self.rutas)):
                with self.subTest(orden=nombre):
                    s = self.identidad(rutas)
                    self.assertEqual([x['delta'] for x in s['porClip']], [[0.0, 0.0]] * 18, 'también en el 1 y el 18')
                    self.assertEqual([x['n'] for x in s['porClip']], [95] + [94] * 16 + [95])
                    self.assertEqual((s['margen'], s['malEtiquetados']),
                                     (sep.fuente([self.de[r] for r in rutas])['margen'], 0))


if __name__ == '__main__':
    unittest.main()
