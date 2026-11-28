"""Pruebas de medida/criterio.py con 18 clips (F2, I1b-2a, E7), sin ffmpeg: un catálogo parcheado (P18: los 18 clips
de la receta, clips_18(2, 0,8), de 2 s a 1280×720 con vídeo y audio, y SEP-1 con el prerregistro de R2c) y unas
sondas falsas NUEVAS para N clips (las de test_criterio están atadas a 3 clips y a nombre[-1]): cada fuente en su
sitio de la rueda de test_separabilidad y su tono de casos.TONOS_18 con su nivel en ciclo (−18, −24 y −30 dBFS).
- Un buen montaje PASA en todas sus puertas (CI-1…CI-13, AU-1…AU-5, AU-7…AU-9 y SEP-1; AU-6 no aplica): CI-8 en los
  17 cortes, AU-7 y AU-8 en los 17 cortes con saltos de nivel de 6 y 12 dB, AU-9 en los 18 clips y SEP-1 con sus
  datos (separabilidad y holgura).
- Cada defecto falla justo en su conjunto: el croma del interior del clip 5 corrido +10 en U → {SEP-1}; un repetido
  en el corte del clip 9 al 10 → {CI-8} (SEP-1 no lo ve: la guarda); un clic en el corte de 12 dB → {AU-8}; y los
  clips 9 y 10 cambiados de sitio (vídeo y audio) → el conjunto que dio el «cambio» de B1-ref con ffmpeg real en
  arm64 (c.json del diseñador A: CI-8, AU-3, AU-4, AU-5, AU-7, AU-8, AU-9 y SEP-1).
- Con clips de 4 s, como R2c (decision_pa_sep1_extremos_27_11 de revision-videos: la guarda solo en los 17 cortes),
  de lado que falla: el fotograma 0 o el último (1727) con el croma de otro clip, uno de más (1.729 fotogramas) con
  el de otro clip y el 0 de su propio clip desviado entre r/2 y r fallan justo en {SEP-1} (con la guarda de antes,
  a los dos lados de cada clip, PASABAN); uno de más que duplica el último PASA; y el mismo croma en un fotograma de
  corte (el 95) solo lo ve CI-8.
- Con lineaBaseAu8 en el prerregistro (la de B1 y R2, I1b-2b), criterio.veredicto la lleva a datos (T6).
- fuentes_del_plan (el orden de las fuentes con el que SEP-1 compara en el job medida) da las 18 de R2c en el orden
  del catálogo, con los nombres de producto de verdad (uuid5) y el plan en cualquier orden (F01 de la relectura de
  6d6f985).
"""
import array
import contextlib
import copy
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
from test_criterio import EBUR, probe, tono
from test_documento_a import vectores_falsos
from test_separabilidad import CENTROIDES, RIZO

if str(AQUI / 'medida') not in sys.path:
    sys.path.insert(0, str(AQUI / 'medida'))
import casos  # noqa: E402
import criterio  # noqa: E402
import documento  # noqa: E402
import separabilidad  # noqa: E402
import sondas  # noqa: E402

N, SEGUNDOS, FOTOGRAMAS = 18, 2, 48
CAMBIO = [*range(8), 9, 8, *range(10, N)]
CAMBIO_B1 = ['CI-8', 'AU-3', 'AU-4', 'AU-5', 'AU-7', 'AU-8', 'AU-9', 'SEP-1']  # c.json, a mano


@contextlib.contextmanager
def catalogo(segundos=SEGUNDOS, **prerregistro):
    """El catálogo con P18 de clips de segundos (y SEP-1 con el prerregistro de R2c, más lo que se pida) solo mientras
    dura."""
    p18 = casos._18_en(1280, 720, casos.clips_18(segundos, 0.8), casos.LIMITES_18X4, 'la prueba de E7', audio=True)
    with mock.patch.dict(casos.CASOS, {'P18': p18}), \
            mock.patch.dict(casos.SEPARABILIDAD, {'P18': {**casos.SEPARABILIDAD['R2c'], **prerregistro}}):
        yield p18


def punto(k, j):
    """El (U, V) del fotograma j de la fuente k: su centroide de la rueda y su grano."""
    du, dv = RIZO[j % 4]
    return CENTROIDES[k][0] + du, CENTROIDES[k][1] + dv


class SondasFalsas18:
    """Lo que darían ffprobe y ffmpeg sobre un montaje de P18 de clips de segundos: bueno o con un defecto (repetido:
    el fotograma que repite al de antes; orden: el de los clips, en vídeo y en audio; croma: {clip: (ΔU, ΔV)} en su
    interior, sin el primero ni el último; clic: la muestra con un impulso; fijos: {fotograma: (U, V)}; de_mas: un
    fotograma de más al final, con su (U, V) o «duplicado», que repite el último). Anota cada congelados() y cada
    pasada de la holgura."""

    def __init__(self, repetido=None, orden=None, croma=None, clic=None, segundos=SEGUNDOS, fijos=None, de_mas=None):
        self.repetido, self.orden, self.croma = repetido, orden or list(range(N)), croma or {}
        self.segundos, self.fijos, self.de_mas = segundos, fijos or {}, de_mas
        self.por_clip = segundos * 24
        self.total = N * self.por_clip + (de_mas is not None)
        self.congelados_vistos, self.holguras, self.ruta = [], [], None
        clips, sonido = casos.clips_18(segundos, 0.8), array.array('h')
        for k in self.orden:
            sonido += tono(clips[k]['hz'], clips[k]['dbfs'], segundos)
        if clic is not None:
            sonido[clic] = 20000
        self.sonido = sonido

    def mp4(self, carpeta):
        self.ruta = os.path.join(carpeta, 'final.mp4')
        pathlib.Path(self.ruta).write_bytes(b'mp4')
        return self.ruta

    @staticmethod
    def fuentes(carpeta):
        rutas = [os.path.join(carpeta, f'clip{k + 1}.mp4') for k in range(N)]
        for ruta in rutas:
            pathlib.Path(ruta).write_bytes(ruta.encode())
        return rutas

    def probe(self, mp4):
        return probe(self.total, f'{N * self.segundos:.6f}'), None

    def tipos_de_cuadro(self, mp4):
        return [(i % 48 == 0, 'I' if i % 48 == 0 else 'B') for i in range(self.total)]

    def ebur128(self, mp4):
        return sondas.leer_ebur128(EBUR)

    def negros(self, mp4):
        return []

    def cuadros_negros(self, mp4):
        return []

    def congelados(self, mp4):
        self.congelados_vistos.append((mp4,))
        return []

    def md5s(self, mp4):
        return [f'md5-{i}' for i in range(self.total)]

    def control(self, mp4, segundos, trabajo):
        return {'segundos': segundos, 'extraido': True, 'pblack': 0.0, 'negro': False}

    def integridad(self, mp4):
        return {'codigo': 0, 'errores': ''}

    def cajas(self, mp4):
        return {'lista': [['ftyp', 8], ['mdat', 8], ['moov', 8]], 'completo': True, 'moov': 'después'}

    def estadisticas(self, ruta, trabajo, nombre='croma'):
        if nombre.startswith('fuente'):  # fuente0 … fuente17: el número entero, no nombre[-1]
            k = int(nombre[len('fuente'):])
            return [{'pts': j / 24, 'UAVG': punto(k, j)[0], 'VAVG': punto(k, j)[1]} for j in range(self.por_clip)]
        salida = []
        for i in range(N * self.por_clip):
            sitio, j = divmod(i - (i == self.repetido), self.por_clip)
            k = self.orden[sitio]
            du, dv = self.croma.get(k, (0, 0)) if 0 < j < self.por_clip - 1 else (0, 0)
            u, v = self.fijos.get(i, (punto(k, j)[0] + du, punto(k, j)[1] + dv))
            salida.append({'pts': i / 24, 'UAVG': u, 'VAVG': v})
        if self.de_mas is not None:  # el de más que admite CI-4 (±1)
            u, v = (salida[-1]['UAVG'], salida[-1]['VAVG']) if self.de_mas == 'duplicado' else self.de_mas
            salida.append({'pts': len(salida) / 24, 'UAVG': u, 'VAVG': v})
        return salida

    def pcm(self, mp4):
        return self.sonido, self.sonido

    def correr(self, argv, binario=False, plazo=sondas.PLAZO):
        """El ffmpeg de separabilidad.holgura: cada rama deja su fichero, sin congelados."""
        self.holguras.append(argv)
        for ruta in re.findall(r'file=([^\[;,]+)', argv[argv.index('-filter_complex') + 1]):
            pathlib.Path(ruta).write_text('', encoding='utf-8')
        return 0, '', ''


class Criterio18(unittest.TestCase):
    def setUp(self):
        self.carpeta = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.carpeta, True)

    def veredicto(self, falsas, **prerregistro):
        with catalogo(falsas.segundos, **prerregistro):
            criterio.CENTROIDES.clear()
            m = criterio.medir('P18', falsas.mp4(self.carpeta), falsas.fuentes(self.carpeta), self.carpeta, falsas)
            return criterio.veredicto('P18', copy.deepcopy(m)), m

    def test_un_buen_montaje_pasa_en_todas_sus_puertas(self):
        v, m = self.veredicto(SondasFalsas18())
        self.assertEqual((v['veredicto'], v['fallan']), ('PASA', []), [x for x in v['ci'] if x['estado'] == 'FALLA'])
        estados = {x['id']: x['estado'] for x in v['ci']}
        self.assertEqual(list(estados), list(criterio.NOMBRES), 'todas, en su orden, con SEP-1 al final')
        self.assertEqual(estados['AU-6'], 'NO_APLICA')
        self.assertEqual({k for k, x in estados.items() if x == 'PASA'}, set(criterio.NOMBRES) - {'CI-5', 'AU-6'})
        ci = {x['id']: x['medido'] for x in v['ci']}
        self.assertEqual(len(ci['CI-8']['distintos']), 17, 'CI-8 en los 17 cortes')
        self.assertEqual(ci['CI-8']['tinte'], ci['CI-8']['tinteEsperado'])
        self.assertEqual(len(ci['CI-9']), 19, 'los 19 puntos de control')
        saltos = [round(abs(x['esperado'][0] - x['esperado'][1]), 2) for x in ci['AU-7']]
        self.assertEqual((len(saltos), sorted(set(saltos))), (17, [6.0, 12.0]), 'AU-7: saltos de 6 y 12 dB')
        self.assertEqual(len(ci['AU-8']), 17)
        self.assertTrue(all(x[c] <= 1.2 for x in ci['AU-8'] for c in 'LR'), 'AU-8: sin clic, el salto del tono')
        self.assertEqual(ci['AU-9']['clipMs'], [0.0] * N, 'AU-9 en los 18 clips')
        self.assertEqual(len(ci['AU-4']), 17)
        self.assertTrue(ci['SEP-1']['margen'] > 2 and ci['SEP-1']['peorEn']['clip'] in range(1, N + 1))
        d = v['datos']
        self.assertEqual((d['ordenVideo'], d['sinClip'], d['separabilidad']['malEtiquetados']),
                         (list(range(1, 19)), 0, 0))
        self.assertEqual(d['holgura'], dict.fromkeys(('0.001', '0.0011', '0.0012', '0.0013', '0.0015', '0.002'), 0))
        self.assertEqual(d['separabilidad']['porClip'][4]['delta'], [0.0, 0.0])
        self.assertNotIn('lineaBaseAu8', d, 'el prerregistro de R2c no la lleva')
        self.assertIn('separabilidad', m['video'], 'la medida sin redondear, en m')

    def test_cada_defecto_falla_justo_en_su_conjunto(self):
        corte_12db = 3 * SEGUNDOS * 48000  # del clip 3 (−30 dBFS) al 4 (−18)
        for nombre, falsas, esperado in (
                ('croma del clip 5 +10 en U en su interior', SondasFalsas18(croma={4: (10, 0)}), ['SEP-1']),
                ('repetido en el corte del 9 al 10 (el 432)', SondasFalsas18(repetido=9 * FOTOGRAMAS), ['CI-8']),
                ('un clic en el corte de 12 dB', SondasFalsas18(clic=corte_12db), ['AU-8']),
                ('clips 9 y 10 cambiados (vídeo y audio)', SondasFalsas18(orden=CAMBIO), CAMBIO_B1)):
            with self.subTest(defecto=nombre):
                v, _ = self.veredicto(falsas)
                self.assertEqual(v['fallan'], esperado)
        v, _ = self.veredicto(SondasFalsas18(repetido=9 * FOTOGRAMAS))
        ci = {x['id']: x['medido'] for x in v['ci']}
        self.assertEqual(ci['CI-8']['tinte']['432'], 9, 'el 432, primero del clip 10, con el tinte del 9')
        self.assertGreater(v['datos']['separabilidad']['peorCortes'], v['datos']['separabilidad']['radio'])
        v, _ = self.veredicto(SondasFalsas18(orden=CAMBIO))
        self.assertEqual((v['datos']['separabilidad']['malEtiquetados'], v['datos']['ordenVideo'][7:11]),
                         (2 * (FOTOGRAMAS - 2), [8, 10, 9, 11]))

    def test_la_linea_base_de_au8_llega_a_los_datos(self):
        """(T6, de B1 y R2 en I1b-2b) Con lineaBaseAu8 en el prerregistro, criterio.veredicto la pone en datos: el mayor
        salto relativo de AU-8 de los 17 cortes, con su corte y su canal; con el clic en el corte de 12 dB, no pasa."""
        for falsas, linea in ((SondasFalsas18(), {'max': 1.01, 'corte': '383|384', 'canal': 'R', 'pegada': False,
                                                  'pasa': True}),
                              (SondasFalsas18(clic=3 * SEGUNDOS * 48000), {'max': 126.64, 'corte': '143|144',
                                                                           'canal': 'R', 'pegada': False,
                                                                           'pasa': False})):
            with self.subTest(linea=linea):
                v, _ = self.veredicto(falsas, lineaBaseAu8=casos.LINEA_BASE_AU8)
                self.assertEqual(v['datos']['lineaBaseAu8'], linea)

    def test_solo_p18_ve_sep1_con_el_catalogo_parcheado(self):
        with catalogo():
            self.assertEqual(casos.esperado('P18')['fotogramas'], 864)
            self.assertIn('P18', casos.SEPARABILIDAD)
        self.assertNotIn('P18', casos.CASOS, 'el parche no se queda')
        self.assertEqual(list(casos.SEPARABILIDAD), ['R2c'])


class Extremos18(unittest.TestCase):
    """(P-A de la relectura de 6d6f985; decision_pa_sep1_extremos_27_11 de revision-videos, C-A2 y C-A4) El criterio
    entero de P18 con clips de 4 s, como R2c (1.728 fotogramas y cortes 96k−1|96k): con la guarda de 1 solo en los 17
    cortes, SEP-1 mira el fotograma 0, el último y el de más que admite CI-4, que ninguna otra puerta mira por su
    tinte. De lado que falla: con la guarda de antes (a los dos lados de cada clip), los cuatro defectos PASAN."""

    def setUp(self):
        self.carpeta = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.carpeta, True)
        self.r = separabilidad.radio(CENTROIDES)[0]

    def veredicto(self, falsas):
        with catalogo(4):
            criterio.CENTROIDES.clear()
            m = criterio.medir('P18', falsas.mp4(self.carpeta), falsas.fuentes(self.carpeta), self.carpeta, falsas)
            return criterio.veredicto('P18', m)

    def test_un_extremo_con_el_croma_de_otro_clip_falla_solo_en_sep1(self):
        propio = punto(0, 0)[0] + 10, punto(0, 0)[1]  # el 0 de su clip con U + 10: entre r/2 y r de su centroide
        self.assertTrue(self.r / 2 < math.dist(propio, CENTROIDES[0]) < self.r)
        for nombre, falsas, clip, fotograma, centro, mal in (
                ('el 0 al croma del clip 18', SondasFalsas18(segundos=4, fijos={0: CENTROIDES[17]}), 1, 0,
                 CENTROIDES[17], 1),
                ('el último (1727) al del clip 1', SondasFalsas18(segundos=4, fijos={1727: CENTROIDES[0]}), 18, 1727,
                 CENTROIDES[0], 1),
                ('uno de más (1.729 fotogramas) al del clip 3', SondasFalsas18(segundos=4, de_mas=CENTROIDES[2]), 18,
                 1728, CENTROIDES[2], 1),
                ('el 0 de su clip con U + 10', SondasFalsas18(segundos=4, fijos={0: propio}), 1, 0, propio, 0)):
            with self.subTest(defecto=nombre):
                v = self.veredicto(falsas)
                s, ci = v['datos']['separabilidad'], {x['id']: x for x in v['ci']}
                self.assertEqual(v['fallan'], ['SEP-1'])
                self.assertEqual((s['peorEn'], s['malEtiquetados'], v['datos']['sinClip']),
                                 ({'clip': clip, 'fotograma': fotograma}, mal, 0))
                self.assertEqual(s['margen'], round(self.r / math.dist(centro, CENTROIDES[clip - 1]), 4))
                self.assertEqual(ci['CI-4']['medido'], falsas.total)
                self.assertEqual(ci['CI-8']['estado'], 'PASA', 'no es un fotograma de corte')

    def test_uno_de_mas_que_duplica_el_ultimo_pasa(self):
        v = self.veredicto(SondasFalsas18(segundos=4, de_mas='duplicado'))
        s = v['datos']['separabilidad']
        self.assertEqual((v['veredicto'], v['fallan'], v['datos']['sinClip']), ('PASA', [], 0))
        self.assertEqual(([x['n'] for x in s['porClip']], s['n']), ([95] + [94] * 16 + [96], 1729), 'el de más, medido')

    def test_el_control_en_un_corte_solo_lo_ve_ci8(self):
        """El mismo croma en el 95, el último del clip 1, que es de corte: la guarda lo deja para CI-8 (no cambia)."""
        v = self.veredicto(SondasFalsas18(segundos=4, fijos={95: CENTROIDES[9]}))
        self.assertEqual(v['fallan'], ['CI-8'])
        self.assertEqual({x['id']: x for x in v['ci']}['CI-8']['medido']['tinte']['95'], 10)
        self.assertEqual(v['datos']['separabilidad']['porClip'][0]['n'], 95)


class FuentesDelPlan(unittest.TestCase):
    def test_las_18_fuentes_de_r2c_en_el_orden_del_catalogo(self):
        """(F01 de la relectura de 6d6f985) fuentes_del_plan da las 18 fuentes de R2c en el orden del catálogo
        (casos.clips) con el plan de preparar(): sus nombres de producto (uuid5) ordenados no salen así, y con las
        entradas del plan en otro orden, lo mismo (mutantes: por relativePath o por el orden del plan). Si no, SEP-1
        compararía cada clip con otra fuente y un R2c bueno daría FALLA (CI-8 y SEP-1) tras gastar."""
        with tempfile.TemporaryDirectory() as carpeta:
            vectores_falsos(carpeta, 'R2c')
            plan = documento.preparar('R2c', carpeta)
            por_nombre = {x['nombre']: x['relativePath'] for x in plan['entradas']}
            esperadas = [os.path.join(carpeta, 'entradas', por_nombre[f'clip{k}']) for k in range(1, N + 1)]
            self.assertEqual([c['nombre'] for c in casos.clips('R2c')], [f'clip{k}' for k in range(1, N + 1)])
            self.assertNotEqual(sorted(esperadas), esperadas, 'los uuid5 no salen en el orden del catálogo')
            self.assertEqual(criterio.fuentes_del_plan('R2c', carpeta), esperadas)
            plan['entradas'].reverse()
            pathlib.Path(carpeta, 'plan.json').write_text(json.dumps(plan), encoding='utf-8')
            self.assertEqual(criterio.fuentes_del_plan('R2c', carpeta), esperadas, 'con el plan en otro orden')


if __name__ == '__main__':
    unittest.main()
