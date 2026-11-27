"""Pruebas de los 18 tintes y de R2c en I1b-2a (medida/casos.py, vectores.py y documento.py), sin red, ffmpeg ni AWS.

- Los 18 clips de la receta (clips_18): el tinte k es 20·(7·(k−1) mód 18)° en HSV con S = V = 1 (colorsys; 140° entre
  clips seguidos); los tonos tienen ciclos enteros en 2, 4 y 8 s y un hueco de 9,5 % o más sobre el menor (el real,
  9,873 %, de 628 a 690 Hz); los saltos de nivel entre clips seguidos son de 6 y 12 dB; solo valen las opacidades de
  ALFAS (C3).
- La receta RGB: el -i de un clip con receta «rgb» es el grafo de E14 (copiado aquí a mano) y el resto del argv, el
  de sin receta; sin receta, el argv de antes; otra receta, ValueError; generar() exige el α de ALFAS y el manifiesto
  lleva la receta solo si el clip la tiene; documento.vector() exige la del catálogo.
- R2c: lo esperado (1.728±1 fotogramas, 17 cortes 96k−1|96k, 19 puntos de control, audio «silencio», CI-6 en
  avc1/High/4.1 y puerta), sus colocaciones (solo el vídeo en V1, como A1), sus límites (contrato de 386,84 s, 18
  entradas y 22 comandos, que contrato.validar admite) y el guardián (NOFILE 512, FSIZE de 603.979.776 B y NPROC =
  hilos del uid + 512). preparar() exige el previo de las fuentes (en un caso puerta, con cumple y, desde P-B de la
  relectura de 6d6f985, 0 congelados de CI-8 a n 0,001, como vectores.parar; en uno dato, nada) y lo copia a
  plan.json; caso.prerregistro() lo lleva al recibo con el prerregistro de SEP-1 y el α. De la ronda de arreglos de
  esa relectura: caso.py preparar no sale bien sin el previo (L2), y los congelados se leen solo en un caso puerta, y
  si no son un dict, fallan cerrado con el ValueError de E14 (AL1).
- HUELLAS (F7): el sha256 del JSON canónico de cada literal prerregistrado, del TEXTO del diseño (sha256 daeef036…0944,
  con <fecha> = 27-11-2026), salvo el convenio de SEPARABILIDAD_18, que desde decision_pa_sep1_extremos_27_11 de
  revision-videos es el texto nuevo con su visto. ALFA_MOTIVO conserva el descarte de 0,9 (237 y 179 congelados y
  «B1-ref con 0,9 FALLA en CI-8»), como pide el visto a la pregunta 1.
- C0, A1, A2, R1, R1n2 y K1 no ven ninguna puerta ni ningún dato nuevo (ni SEP-1, ni la holgura, ni separabilidad,
  ni lineaBaseAu8), ni su prerregistro.
"""
import colorsys
import contextlib
import hashlib
import io
import json
import pathlib
import shutil
import sys
import tempfile
import unittest
from unittest import mock

from apoyo import AQUI
from test_casos_e2 import FRONTERA_PROXY, evento
from test_criterio import SondasFalsas, buenas
from test_documento_a import PREVIO, vectores_falsos

import contrato
import exec_guard

if str(AQUI / 'medida') not in sys.path:
    sys.path.insert(0, str(AQUI / 'medida'))
import caso  # noqa: E402
import casos  # noqa: E402
import criterio  # noqa: E402
import documento  # noqa: E402
import vectores  # noqa: E402

# El grafo de E14 (con visto), a mano: la caja sobre rgb24 y vuelta a BT.709 de rango tv.
E14 = ('format=rgb24,drawbox=x=0:y=0:w=iw:h=ih:color={}:t=fill,scale=out_color_matrix=bt709:out_range=tv:'
       'flags=bicubic+accurate_rnd+full_chroma_int,format=yuv420p')
# sha256 del JSON canónico de cada literal, sacado del texto del diseño (F2-I1B-2-DISENO-20261127, campo «diseno»); el
# de SEPARABILIDAD_18, con el convenio nuevo (decision_pa_sep1_extremos_27_11, C-A5).
HUELLAS = {'FRONTERA_PROXY': '8445e794e8853c374e4ffb42dd5c5a2defa4856ed9f60cb75c45bd034d537839',
           'SEPARABILIDAD_18': 'ae4e0cc34e61fd1585b2d7b530874546e7280353e5ebec1bc657ec3528241c4a',
           'PRUEBA_PREVIA': '2e5e29ac0a3c11612f07cd1578f9d0f37f776193510b9d24269da424beb75f7a',
           'LINEA_BASE_AU8': '1b58873395b27b8e13fcffaa6eafa96d15822cdeb97d03d4c1108021d450f027',
           'ALFA': 'a744adcf5f637ece4b2b8cbd96b41f40e7a497488354830f68bb330314aff27a'}  # {valor ALFA_18, motivo}
NUEVOS = {'separabilidad', 'holgura', 'lineaBaseAu8'}


def huella(valor):
    return hashlib.sha256(json.dumps(valor, ensure_ascii=False, sort_keys=True, separators=(',', ':'))
                          .encode()).hexdigest()


class Tintes(unittest.TestCase):
    def test_la_regla_hsv_y_140_grados(self):
        for k, tinte in enumerate(casos.TINTES_18, 1):
            angulo = 20 * (7 * (k - 1) % 18)
            rgb = colorsys.hsv_to_rgb(angulo / 360, 1.0, 1.0)
            self.assertEqual(tinte, '0x' + ''.join(f'{round(x * 255):02X}' for x in rgb), k)
        angulos = [20 * (7 * k % 18) for k in range(18)]
        self.assertEqual(len(set(angulos)), 18)
        self.assertEqual({min((b - a) % 360, (a - b) % 360) for a, b in zip(angulos, angulos[1:])}, {140})

    def test_tonos_y_niveles(self):
        self.assertEqual(len(set(casos.TONOS_18)), 18)
        for segundos in (2, 4, 8):
            self.assertTrue(all(hz * segundos == int(hz * segundos) for hz in casos.TONOS_18), segundos)
        huecos = [(b - a) / a for a, b in zip(casos.TONOS_18, casos.TONOS_18[1:])]
        self.assertGreaterEqual(min(huecos), 0.095)
        self.assertEqual((round(min(huecos) * 100, 3), casos.TONOS_18[huecos.index(min(huecos))]), (9.873, 628))
        niveles = [c['dbfs'] for c in casos.CLIPS_18X4]
        self.assertEqual(sorted({abs(a - b) for a, b in zip(niveles, niveles[1:])}), [6.0, 12.0])
        self.assertEqual(niveles[:4], [-18.0, -24.0, -30.0, -18.0])

    def test_alfas_y_clips_18(self):
        self.assertEqual(casos.ALFAS, (0.8, 0.9))
        for alfa in (0.65, 1, 0.85, '0.8'):
            with self.subTest(alfa=alfa), self.assertRaisesRegex(ValueError, 'solo admite'):
                casos.clips_18(4, alfa)
        clips = casos.clips_18(8, 0.9)
        self.assertEqual([c['nombre'] for c in clips], [f'clip{k}' for k in range(1, 19)])
        self.assertEqual({(c['segundos'], c['receta']) for c in clips}, {(8, 'rgb')})
        self.assertEqual(clips[12]['tinte'], '0x0000FF@0.9')
        self.assertEqual(casos.CLIPS_18X4, casos.clips_18(4, 0.8))
        self.assertEqual((casos.ALFA_18, {c['tinte'].rsplit('@')[1] for c in casos.CLIPS_18X4}), (0.8, {'0.8'}))


class Receta(unittest.TestCase):
    def test_el_i_de_e14_y_el_resto_igual(self):
        clip = casos.CLIPS_18X4[4]
        con = vectores.comando(clip, 4, 1920, 1080, 24, 1, '/caso/vectores/clip5.mp4')
        sin = vectores.comando({k: v for k, v in clip.items() if k != 'receta'}, 4, 1920, 1080, 24, 1,
                               '/caso/vectores/clip5.mp4')
        i = con.index('-i') + 1
        self.assertEqual(con[i], 'testsrc2=size=1920x1080:rate=24/1:duration=4,' + E14.format('0x00AAFF@0.8') +
                         ',noise=alls=6:allf=t:all_seed=1004,format=yuv420p,'
                         'setparams=range=tv:color_primaries=bt709:color_trc=bt709:colorspace=bt709')
        self.assertEqual(vectores.RGB.format(caja='X'), E14.split('drawbox')[0] + 'X' + E14.split(':t=fill')[1])
        self.assertEqual([j for j, (a, b) in enumerate(zip(con, sin)) if a != b], [i], 'solo cambia la imagen')
        self.assertEqual((len(con), sin[i].count('format=rgb24')), (len(sin), 0))
        self.assertEqual((con[con.index('-level:v') + 1], con[con.index('-b:v') + 1]), ('4.0', '1946k'))
        with self.assertRaisesRegex(ValueError, 'receta desconocida'):
            vectores.comando({**clip, 'receta': 'yuv'}, 4, 1920, 1080, 24, 1, '/x.mp4')

    def test_generar_exige_el_alfa_y_anota_la_receta(self):
        carpeta = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, carpeta, True)
        hechos = []

        def correr(argv, check):
            hechos.append(argv)
            pathlib.Path(argv[-1]).write_bytes(b'x')
        with mock.patch.object(vectores, 'version', return_value='ffmpeg version 7.1.5'):
            guardado = vectores.generar('R2c', carpeta, correr)
            self.assertEqual(len(hechos), 18)
            self.assertEqual({c['receta'] for c in guardado['clips']}, {'rgb'})
            self.assertTrue(all('format=rgb24' in a[a.index('-i') + 1] for a in hechos))
            self.assertNotIn('receta', vectores.generar('A2', carpeta, correr)['clips'][0], 'sin receta, no va')
            uno = {**casos.CASOS['R2c'], 'vectores': ({**casos.CLIPS_18X4[0], 'tinte': '0xFF0000@1'},)}
            with mock.patch.dict(casos.CASOS, {'R2c': uno}), self.assertRaisesRegex(ValueError, 'el α de 0xFF0000@1'):
                vectores.generar('R2c', carpeta, correr)

    def test_vector_exige_la_receta_del_catalogo(self):
        carpeta = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, carpeta, True)
        vectores_falsos(carpeta, 'R2c', lambda c: {k: v for k, v in c.items() if k != 'receta'}
                        if c['nombre'] == 'clip3' else c)
        with self.assertRaisesRegex(ValueError, 'el vector clip3 no es el del catálogo'):
            documento.preparar('R2c', carpeta)


class R2c(unittest.TestCase):
    def setUp(self):
        self.carpeta = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.carpeta, True)

    def test_lo_esperado(self):
        e = casos.esperado('R2c')
        self.assertEqual((e['ancho'], e['alto'], e['fps'], e['fotogramas'], e['segundos']),
                         (1920, 1080, '24/1', 1728, 72.0))
        self.assertEqual(e['cortes'], [(96 * k - 1, 96 * k) for k in range(1, 18)])
        self.assertEqual((e['cortes'][0], e['cortes'][8], e['cortes'][-1]), ((95, 96), (863, 864), (1631, 1632)))
        self.assertEqual(e['control'], [4 * k + 0.5 for k in range(18)] + [71.5])
        self.assertEqual({k: e[k] for k in ('codec', 'etiqueta', 'perfil', 'level')},
                         {'codec': 'h264', 'etiqueta': 'avc1', 'perfil': 'High', 'level': 41})
        self.assertEqual((e['audio'], e['puerta'], e['fija']), ('silencio', True, False))
        datos = casos.CASOS['R2c']
        self.assertEqual(set(datos), set(casos.CASOS['A1']))
        self.assertEqual([(c['pista'], c['inicio'], c['fotogramas'], c['video'], c['audio'])
                          for c in datos['entradas']], [('V1', 96 * k, 96, True, False) for k in range(18)],
                         'solo el vídeo, como A1')
        self.assertEqual((datos['tonos'], casos.tramos_de_audio('R2c'), datos['vectores']), ((), [], casos.CLIPS_18X4))
        self.assertEqual(datos['descripcion'], '18×4 s a 1920×1080 y 24 fps, la prueba previa de B1 y R2 (C3): los 18 '
                                               'tintes con α 0,8 y solo el vídeo en V1 (como A1)')
        self.assertEqual(casos.FRONTERAS['R2c'], FRONTERA_PROXY)
        self.assertEqual(list(casos.SEPARABILIDAD), ['R2c'])

    def test_limites_contrato_y_guardian(self):
        limites = casos.CASOS['R2c']['limites']
        self.assertEqual(limites, {'plazoSegundos': 300, 'salidaBytes': 512 << 20, 'ficheros': 512, 'hilos': 512})
        self.assertEqual(round(limites['plazoSegundos'] + contrato.margen_subida(limites['salidaBytes']), 2), 386.84)
        vectores_falsos(self.carpeta, 'R2c')
        plan = documento.preparar('R2c', self.carpeta)
        comandos = plan['documento']['commands']
        self.assertEqual((len(plan['entradas']), len(comandos)), (18, 22), 'de los 64 y 2.000 del contrato')
        self.assertEqual([c['params']['seconds'] for c in comandos if c['id'] == 'timeline.place'],
                         [4.0 * k for k in range(18)])
        self.assertEqual({(c['params']['video'], c['params']['audio']) for c in comandos
                          if c['id'] == 'timeline.place'}, {(True, False)})
        armado = evento('R2c', plan)
        self.assertIs(contrato.validar(armado), armado)
        with mock.patch.object(exec_guard, 'hilos_del_uid', return_value=40):
            ajustes = exec_guard.ajustes_hijo('/tmp/craft/work', plan['limites'])
        self.assertEqual(dict(ajustes['limites'])['RLIMIT_NOFILE'], 512)
        self.assertEqual(dict(ajustes['limites'])['RLIMIT_FSIZE'], 603_979_776)
        self.assertEqual(dict(ajustes['limites'])['RLIMIT_NPROC'], 40 + 512, 'los hilos del uid + 512')
        self.assertIsNone(ajustes['nucleos'])

    def test_preparar_exige_el_previo_y_lo_lleva_al_recibo(self):
        vectores_falsos(self.carpeta, 'R2c')
        plan = documento.preparar('R2c', self.carpeta)
        self.assertEqual(plan['separabilidadFuente'], PREVIO)
        guardado = json.loads(pathlib.Path(self.carpeta, 'plan.json').read_text(encoding='utf-8'))
        self.assertEqual(guardado['separabilidadFuente'], PREVIO)
        self.assertEqual(caso.prerregistro('R2c', plan), {
            'prerregistroSeparabilidad': casos.SEPARABILIDAD['R2c'], 'separabilidadFuente': PREVIO,
            'alfa': {'valor': 0.8, 'motivo': casos.ALFA_MOTIVO}})
        self.assertEqual(casos.SEPARABILIDAD['R2c'], {**casos.SEPARABILIDAD_18, 'siguiente': casos.PRUEBA_PREVIA})
        congelado = {**PREVIO, 'congelados': {**PREVIO['congelados'], '0.001': 1}}
        sin_contar = {**PREVIO, 'congelados': None}
        for previo, motivo in ((None, 'faltan las medidas de las fuentes de R2c'),
                               ({**PREVIO, 'cumple': False}, 'no separan los 18 tintes con margen ×2'),
                               ({'error': 'x', 'cumple': False}, 'no separan'),
                               (congelado, r'tienen congelados de CI-8 o no se contaron \(a n 0,001: 1\) \(E14\)'),
                               (sin_contar, r'tienen congelados de CI-8 o no se contaron \(a n 0,001: None\) \(E14\)')):
            with self.subTest(motivo=motivo):
                vectores_falsos(self.carpeta, 'R2c', previo=previo)
                pathlib.Path(self.carpeta, 'plan.json').unlink(missing_ok=True)
                with self.assertRaisesRegex(ValueError, motivo):
                    documento.preparar('R2c', self.carpeta)
                self.assertFalse(pathlib.Path(self.carpeta, 'plan.json').exists(), 'sin plan')
        malo = {**congelado, 'cumple': False}
        vectores_falsos(self.carpeta, 'R2c', previo=malo)
        with mock.patch.dict(casos.CASOS, {'R2c': {**casos.CASOS['R2c'], 'criterio': 'dato'}}):
            self.assertEqual(documento.preparar('R2c', self.carpeta)['separabilidadFuente'], malo,
                             'un dato pasa, aunque no cumpla y tenga congelados')

    def test_caso_preparar_no_sale_bien_sin_el_previo(self):
        """(L2 de la ronda de arreglos de la relectura de 6d6f985) El último eslabón hasta el paso «Entradas del caso»:
        con el previo congelado o sin ×2, caso.main(preparar) no sale con 0 (deja salir el ValueError de documento, y
        el paso sale con 1) y no queda plan.json (mutante: tragarse el error y salir con 0). Con el previo bueno, 0."""
        congelado = {**PREVIO, 'congelados': {**PREVIO['congelados'], '0.001': 1}}
        for previo, motivo in ((congelado, r'tienen congelados de CI-8 o no se contaron \(a n 0,001: 1\) \(E14\)'),
                               ({**PREVIO, 'cumple': False}, 'no separan los 18 tintes con margen ×2 \\(E14\\)')):
            with self.subTest(motivo=motivo):
                vectores_falsos(self.carpeta, 'R2c', previo=previo)
                pathlib.Path(self.carpeta, 'plan.json').unlink(missing_ok=True)
                with contextlib.redirect_stdout(io.StringIO()) as impreso, self.assertRaisesRegex(ValueError, motivo):
                    caso.main(['caso.py', 'preparar', 'R2c', self.carpeta])
                self.assertEqual(impreso.getvalue(), '')
                self.assertFalse(pathlib.Path(self.carpeta, 'plan.json').exists(), 'sin plan')
        vectores_falsos(self.carpeta, 'R2c')
        with contextlib.redirect_stdout(io.StringIO()) as impreso:
            self.assertEqual(caso.main(['caso.py', 'preparar', 'R2c', self.carpeta]), 0)
        self.assertIn('controlSha256', impreso.getvalue())
        self.assertTrue(pathlib.Path(self.carpeta, 'plan.json').exists())

    def test_los_congelados_solo_se_leen_en_un_caso_puerta(self):
        """(AL1 de la ronda de arreglos de la relectura de 6d6f985) documento lee los congelados del previo solo en un
        caso puerta, como vectores.parar: en R2c como dato, unos congelados que no son un dict ni None (una lista, un
        número o un texto) no hacen caer preparar(), que deja plan.json; como puerta, dan el ValueError de E14 (no se
        contaron), no un AttributeError (mutante: leerlos antes de mirar si es puerta, como en 2dd10ba)."""
        for raros in ([0], 1, 'x'):
            previo = {**PREVIO, 'congelados': raros}
            with self.subTest(congelados=raros):
                vectores_falsos(self.carpeta, 'R2c', previo=previo)
                pathlib.Path(self.carpeta, 'plan.json').unlink(missing_ok=True)
                with mock.patch.dict(casos.CASOS, {'R2c': {**casos.CASOS['R2c'], 'criterio': 'dato'}}):
                    self.assertFalse(vectores.parar('R2c', previo))
                    self.assertEqual(documento.separabilidad_fuente('R2c', self.carpeta), previo)
                    self.assertEqual(documento.preparar('R2c', self.carpeta)['separabilidadFuente'], previo)
                self.assertTrue(pathlib.Path(self.carpeta, 'plan.json').exists())
                pathlib.Path(self.carpeta, 'plan.json').unlink()
                with self.assertRaisesRegex(ValueError, r'no se contaron \(a n 0,001: None\) \(E14\): no se prepara'):
                    documento.preparar('R2c', self.carpeta)
                self.assertFalse(pathlib.Path(self.carpeta, 'plan.json').exists(), 'sin plan')


class Prerregistro(unittest.TestCase):
    def test_huellas_de_los_literales(self):
        for nombre in ('FRONTERA_PROXY', 'SEPARABILIDAD_18', 'PRUEBA_PREVIA', 'LINEA_BASE_AU8'):
            self.assertEqual(huella(getattr(casos, nombre)), HUELLAS[nombre], nombre)
        self.assertEqual(huella({'valor': casos.ALFA_18, 'motivo': casos.ALFA_MOTIVO}), HUELLAS['ALFA'])
        self.assertEqual(casos.FRONTERA_PROXY, FRONTERA_PROXY)
        for frase in ('del 27-11-2026 (pregunta 1 del cierre de I1b-2)', '237 en los 18 clips a 1080p y 179 a 720p',
                      'B1-ref con 0,9 FALLA en CI-8'):
            self.assertIn(frase, casos.ALFA_MOTIVO, 'el descarte de 0,9, prerregistrado (visto a la pregunta 1)')
        self.assertEqual(casos.SEPARABILIDAD_18['id'], 'SEP-1')
        self.assertEqual((casos.LINEA_BASE_AU8['tope'], casos.LINEA_BASE_AU8['pegada']), (1.5, 1.4))

    def test_los_casos_de_antes_no_ven_nada_nuevo(self):
        for nombre in ('C0', 'A1', 'A2', 'R1', 'R1n2', 'K1'):
            with self.subTest(caso=nombre):
                v = criterio.veredicto(nombre, buenas(nombre))
                self.assertNotIn('SEP-1', [x['id'] for x in v['ci']], 'ni como NO_APLICA')
                self.assertFalse(NUEVOS & set(v['datos']))
                self.assertFalse({'prerregistroSeparabilidad', 'alfa', 'separabilidadFuente'}
                                 & set(caso.prerregistro(nombre, {'separabilidadFuente': PREVIO})))
                self.assertNotIn(nombre, casos.SEPARABILIDAD)
        carpeta = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, carpeta, True)
        mp4, fuentes = f'{carpeta}/final.mp4', [f'{carpeta}/clip{n}.mp4' for n in (1, 2, 3)]
        for ruta in (mp4, *fuentes):
            pathlib.Path(ruta).write_bytes(ruta.encode())
        criterio.CENTROIDES.clear()
        m = criterio.medir('A2', mp4, fuentes, carpeta, SondasFalsas())
        self.assertFalse({'holgura'} & set(m) or {'separabilidad'} & set(m['video']), 'A2 no mide nada nuevo')
        self.assertEqual(criterio.veredicto('A2', m)['fallan'], [])


if __name__ == '__main__':
    unittest.main()
