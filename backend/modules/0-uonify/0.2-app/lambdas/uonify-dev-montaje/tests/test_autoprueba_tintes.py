"""Pruebas de medida/autoprueba_tintes.py (F2, I1b-2a), sin ffmpeg: lo que corre con ffmpeg de verdad es el job tintes
de uonify-montaje-herramienta.yml, en x64 (y aquí, a mano, en la herramienta de arm64).
- Lo fijado antes de correr (E5): los bloques, R2c, ORDEN (el de E2 más SEP-1), la receta conocida (BT.709 en códigos
  enteros a ±0,3; BT.601, a 8 códigos o más: el mutante que compara con 601 no pasa), EXACTA (1e-6), el cambio de los
  clips 9 y 10 con 2 × 94 mal etiquetados, los corrimientos (±3 PASA y ±7 solo {SEP-1}) a ±0,05 y la pista muda.
- montar() pone solo el vídeo (con un filtro por clip si se pide) y la pista muda de 72 s; probar() exige el
  conjunto exacto, copia los datos de SEP-1 y casa la holgura con CI-8, con calidad solo si se pide.
- correr('tintes') casa solo si casan la receta, los 18 vectores como su lienzo y su determinismo, el previo (×2 y
  0 congelados) y R2c-ref (PASA en todas sus puertas, con SEP-1 ≥ ×2, sinClip 0, malEtiquetados 0, congelados [] y la
  holgura; un FALLA de otra puerta, como CI-6, no casa: P-D de la relectura de 6d6f985); y correr('conocidas'), solo
  si los vectores de «tintes» casan con su manifiesto (si no, no usa nada) y casan la identidad (exacta y sin mal
  etiquetados), el cambio (con sus 188, y el margen previsto y el margenCercano de las fuentes a EXACTA: 2e-6 de más
  o de menos no casan, R3 y L1, y lo mismo el margen de la identidad) y los dos corrimientos, cada uno con sus signos
  hacia 128 y su previsión. Las medidas falsas llevan la referencia del Δ por la posición de cada fuente (la guarda
  solo en los cortes, decision_pa_sep1_extremos_27_11). La identidad no casa con un Δ de 1e-12 en el clip 4 (en V)
  ni en el 1 o el 18 (en U), los dos cuya referencia depende de su posición (LM2 de 2ebc3fb).
- prevision() sale de lo medido y, en cada paso, 3 veces la previsión cabe en su plazo, que es de 30 min o menos.
- La forma del job tintes: needs x64, sin AWS, solo restaura la caché del job x64, el if: plegado que unido es el de
  lienzos, la guarda en bloque, los dos pasos con la misma carpeta y su artefacto (los dos informes, 14 días).
- No importa autoprueba.py.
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
from test_ci_caso import pasos
from test_herramienta import GUARDA, HERRAMIENTA, IF_FORK, trabajo, valor_yaml
from test_separabilidad import CENTROIDES, POR_FUENTE

if str(AQUI / 'medida') not in sys.path:
    sys.path.insert(0, str(AQUI / 'medida'))
import autoprueba_e2 as e2  # noqa: E402
import autoprueba_tintes as at  # noqa: E402
import casos  # noqa: E402

FUENTES = [f'/v/clip{k}.mp4' for k in range(1, 19)]
SEP = {'margen': 6.7179, 'malEtiquetados': 0, 'porClip': [{'delta': [0.0, 0.0]}] * 18}
PREVIO = {'cumple': True, 'margen': 6.7196, 'congelados': {'0.001': 0}}


def veredicto(fallan=(), sep=SEP, holgura=0, congelados=(), sin_clip=0):
    return {'veredicto': 'FALLA' if fallan else 'PASA', 'fallan': list(fallan),
            'datos': {'sinClip': sin_clip, 'separabilidad': sep, 'holgura': {'0.001': holgura}, 'level': 41},
            'ci': [{'id': 'CI-8', 'medido': {'congelados': list(congelados)}}, {'id': 'SEP-1', 'medido': {}}]}


class Fijado(unittest.TestCase):
    def test_lo_fijado_antes_de_correr(self):
        self.assertEqual((at.BLOQUES, at.CASO, at.ORDEN), (('tintes', 'conocidas'), 'R2c', e2.ORDEN + ('SEP-1',)))
        self.assertEqual(at.RECETA, (('rojo', '0xFF0000@1', (102, 240), (90, 240)),
                                     ('azul', '0x0000FF@1', (240, 118), (240, 110))))
        for _, _, bt709, bt601 in at.RECETA:  # el mutante que compara con BT.601 falla por 8 códigos o más
            self.assertGreaterEqual(math.dist(bt709, bt601), 8)
        self.assertEqual((at.TOLERANCIA_RECETA, at.EXACTA, at.TOLERANCIA_CORRIMIENTO), (0.3, 1e-6, 0.05))
        self.assertEqual((at.CAMBIO, at.MAL_CAMBIO, at.CORRIMIENTOS),
                         ((8, 9), 188, ((3, (), True), (7, ('SEP-1',), False))), 'el Δ, puerta en ±3 y dato en ±7')
        self.assertEqual(at.MUDA, 'anullsrc=r=48000:cl=stereo')
        self.assertTrue({'separabilidad', 'holgura', 'lineaBaseAu8', 'calidad', 'sinClip'} <= set(at.DATOS))

    def test_no_importa_la_autoprueba_de_a2(self):
        fuente = (AQUI / 'medida' / 'autoprueba_tintes.py').read_text(encoding='utf-8')
        self.assertNotRegex(fuente, r'(?m)^\s*(import|from) autoprueba\b')


class Piezas(unittest.TestCase):
    def test_montar_solo_el_video_y_la_pista_muda(self):
        with mock.patch.object(e2.subprocess, 'run') as correr:
            at.montar(FUENTES, '/t/r2c-ref.mp4')
            at.montar(FUENTES[:2], '/t/x.mp4', ["lutyuv=u='val-3':v='val+3'", "lutyuv=u='val+3':v='val+3'"])
        ref, corrido = (c.args[0] for c in correr.call_args_list)
        self.assertEqual(ref[ref.index('-f', 6):ref.index('-filter_complex')],
                         ['-f', 'lavfi', '-t', '72', '-i', at.MUDA], 'la pista muda de los 72 s del caso')
        grafo = ref[ref.index('-filter_complex') + 1]
        self.assertEqual(grafo, ''.join(f'[{i}:v]' for i in range(18)) + f'concat=n=18:v=1:a=0,{e2.COLOR}[v]')
        self.assertNotIn(':a]', grafo, 'sin el audio de los clips (R2c coloca solo el vídeo, como A1)')
        self.assertEqual(ref[ref.index('-map'):ref.index('-map') + 4], ['-map', '[v]', '-map', '18:a'])
        i = ref.index('-c:v')
        self.assertEqual(ref[i:i + len(e2.H264) + len(e2.AAC) + len(e2.FIJO)], [*e2.H264, *e2.AAC, *e2.FIJO])
        self.assertEqual(corrido[corrido.index('-filter_complex') + 1],
                         "[0:v]lutyuv=u='val-3':v='val+3'[v0];[1:v]lutyuv=u='val+3':v='val+3'[v1];[v0][v1]concat=n=2:"
                         f'v=1:a=0,{e2.COLOR}[v]')

    def test_probar_exige_el_conjunto_y_casa_la_holgura(self):
        for fallan, esperado, holgura, congelados, bien, casa in (
                ((), (), 0, (), True, True), (('SEP-1',), ('SEP-1',), 0, (), True, True),
                (('CI-8', 'SEP-1'), ('SEP-1',), 1, (2.0,), False, True), ((), (), 1, (), True, False),
                ((), (), 0, None, True, False)):
            hecho = veredicto(fallan, holgura=holgura, congelados=congelados or ())
            if congelados is None:
                hecho['ci'][0]['medido'] = None
            vistos = []
            with self.subTest(fallan=fallan, holgura=holgura), mock.patch.object(
                    at.criterio, 'evaluar', lambda *a, **k: (vistos.append(k), hecho)[1]):
                r = at.probar('/x.mp4', FUENTES, esperado, '/t')
            self.assertEqual((r['bien'], r['holguraCasa']), (bien, casa))
            self.assertEqual(r['fallan'], sorted(fallan, key=at.ORDEN.index))
            self.assertEqual(vistos, [{'calidad': False}], 'la calidad, solo en las referencias')
            self.assertEqual(r['datos']['separabilidad'], SEP)

    def test_receta_contra_los_codigos_enteros(self):
        for medido, bien in (((102.015, 240.023), True), ((102.29, 239.71), True), ((102.31, 240.0), False),
                             ((102.0, 239.69), False), ((90.0, 240.0), False)):
            with self.subTest(medido=medido), mock.patch.object(e2.subprocess, 'run') as correr, \
                    mock.patch.object(at.sondas, 'estadisticas',
                                      lambda r, c, n: [{'UAVG': medido[0], 'VAVG': medido[1]}] * 24):
                r = at.receta('/t')
            self.assertEqual(r['rojo']['bien'], bien)
            argv = correr.call_args_list[0].args[0]
            self.assertIn('format=rgb24,drawbox=x=0:y=0:w=iw:h=ih:color=0xFF0000@1:t=fill', argv[argv.index('-i') + 1])
            self.assertTrue(argv[argv.index('-i') + 1].startswith('testsrc2=size=1920x1080:rate=24/1:duration=1,'))


class Correr(unittest.TestCase):
    def setUp(self):
        self.carpeta = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.carpeta, True)

    def tintes(self, receta=True, fallos=(), deterministas=True, previo=PREVIO, ref=None):
        manifiesto = {'lienzo': {'level': '4.0'}, 'clips': [{'nombre': f'clip{k}', 'fichero': f'clip{k}.mp4'}
                                                             for k in range(1, 19)]}
        self.montados, evaluados = [], []
        with contextlib.ExitStack() as pila:
            pila.enter_context(mock.patch.object(at, 'receta', lambda c: {'rojo': {
                'medido': [102.0, 240.0], 'esperado': (102, 240), 'error': 0.0, 'aBt601': 12.0, 'bien': receta}}))
            pila.enter_context(mock.patch.object(at.vectores, 'generar', lambda caso, c: manifiesto))
            pila.enter_context(mock.patch.object(e2, 'comprobar_vector', lambda r, c, caso: list(fallos)))
            pila.enter_context(mock.patch.object(e2, 'otra_vez', lambda *a: deterministas))
            pila.enter_context(mock.patch.object(at.vectores, 'previo', lambda caso, m, c: previo))
            pila.enter_context(mock.patch.object(at, 'montar', lambda f, d, filtros=None: self.montados.append(d)))
            pila.enter_context(mock.patch.object(at.criterio, 'evaluar', lambda *a, **k: (
                evaluados.append((a[0], k)), ref or veredicto())[1]))
            pila.enter_context(mock.patch.object(at.sondas, 'version', return_value='ffmpeg version x'))
            informe = at.correr('tintes', self.carpeta)
        self.evaluados = evaluados
        return informe

    def test_tintes_casa_solo_si_casa_todo(self):
        informe = self.tintes()
        self.assertTrue(informe['bien'])
        self.assertEqual((self.montados, self.evaluados), ([os.path.join(self.carpeta, 'r2c-ref.mp4')],
                                                           [('R2c', {'calidad': True})]))
        self.assertEqual(list(informe['tiempos']), ['receta', 'vectores', 'comprobarVectores', 'previo', 'montar',
                                                    'criterio'])
        guardado = json.loads(pathlib.Path(self.carpeta, 'autoprueba-tintes.json').read_text(encoding='utf-8'))
        self.assertEqual((guardado['bien'], guardado['prevision']), (True, at.prevision('tintes')))
        self.assertIn('### Autoprueba de E2, bloque «tintes» (R2c): todo casa', at.resumen(informe))
        for cambio in ({'receta': False}, {'fallos': ['bitrate: 9 kb/s']}, {'deterministas': False},
                       {'previo': {**PREVIO, 'cumple': False}}, {'previo': {**PREVIO, 'congelados': {'0.001': 1}}},
                       {'ref': veredicto(('CI-8',), congelados=(1.0,), holgura=1)}, {'ref': veredicto(sin_clip=1)},
                       {'ref': veredicto(('CI-6',))},  # P-D: R2c-ref casa solo si PASA en todas sus puertas
                       {'ref': veredicto(sep={**SEP, 'margen': 1.99})},
                       {'ref': veredicto(sep={**SEP, 'malEtiquetados': 1})},
                       {'ref': veredicto(holgura=1)}, {'ref': veredicto(sep={'error': 'x'})}):
            with self.subTest(cambio=cambio):
                informe = self.tintes(**cambio)
                self.assertFalse(informe['bien'])
                self.assertIn('ALGO NO CASA', at.resumen(informe))

    def preparar_tintes(self, cambiar=None):
        """Lo que deja «tintes» en la carpeta: los vectores (de prueba) y su manifiesto."""
        destino = os.path.join(self.carpeta, 'vectores')
        os.makedirs(destino, exist_ok=True)
        clips = []
        for k in range(1, 19):
            ruta = os.path.join(destino, f'clip{k}.mp4')
            pathlib.Path(ruta).write_bytes(f'clip {k}'.encode())
            clips.append({'nombre': f'clip{k}', 'fichero': f'clip{k}.mp4', **dict(zip(('bytes', 'sha256'),
                                                                                       at.vectores.resumen(ruta)))})
        manifiesto = {'caso': 'R2c', 'lienzo': {'level': '4.0'}, 'clips': clips}
        if cambiar:
            cambiar(manifiesto)
        pathlib.Path(destino, 'manifiesto.json').write_text(json.dumps(manifiesto), encoding='utf-8')

    def conocidas(self, identidad=None, cambio=None, corridos=None):
        """correr('conocidas') con las fuentes de la rueda de test_separabilidad y sus medidas falsas: por defecto, las
        buenas (la identidad y el cambio medidos sobre sus puntos y cada corrimiento con su Δ y su margen previstos)."""
        self.unidos, self.montados = [], []
        medidas = iter([identidad or medida(), cambio or medida(CAMBIO_ORDEN)])
        hechos = iter(corridos or [corrido(3), corrido(7, ('SEP-1',))])
        with contextlib.ExitStack() as pila:
            pila.enter_context(mock.patch.object(at, 'medir_fuentes', lambda f, c: POR_FUENTE))
            pila.enter_context(mock.patch.object(e2, 'unir', lambda f, d: self.unidos.append(list(f))))
            pila.enter_context(mock.patch.object(at, 'medir_sep', lambda r, f, c: next(medidas)))
            pila.enter_context(mock.patch.object(at, 'montar', lambda f, d, filtros=None: (
                self.montados.append(filtros), pathlib.Path(d).write_bytes(b'x'))))
            pila.enter_context(mock.patch.object(at.criterio, 'evaluar', lambda *a, **k: next(hechos)))
            pila.enter_context(mock.patch.object(at.sondas, 'version', return_value='ffmpeg version x'))
            return at.correr('conocidas', self.carpeta)

    def test_conocidas_comprueba_los_vectores_de_tintes(self):
        self.assertIn('sin el manifiesto de los vectores de «tintes»', at.vectores_de_tintes(self.carpeta)[2][0])
        self.preparar_tintes()
        with mock.patch.object(at, 'medir_fuentes', side_effect=AssertionError('no tenía que medir')):
            pathlib.Path(self.carpeta, 'vectores', 'clip7.mp4').write_bytes(b'otro')
            with mock.patch.object(at.sondas, 'version', return_value='x'):
                informe = at.correr('conocidas', self.carpeta)
        self.assertEqual((informe['bien'], informe['vectoresMalos']), (False, ['clip7']))
        self.assertIn('Lo de «tintes» no vale', at.resumen(informe))
        self.preparar_tintes(lambda m: m.update(caso='R1'))
        self.assertIn('el manifiesto no es el de R2c', at.vectores_de_tintes(self.carpeta)[2])

    def test_conocidas_casa_solo_si_casa_todo(self):
        self.preparar_tintes()
        informe = self.conocidas()
        self.assertTrue(informe['bien'], informe)
        rutas = [os.path.join(self.carpeta, 'vectores', f'clip{k}.mp4') for k in range(1, 19)]
        self.assertEqual(self.unidos, [rutas, [rutas[i] for i in CAMBIO_ORDEN]], 'la identidad y el 9↔10, por copia')
        for paso, filtros in zip((3, 7), self.montados):
            self.assertEqual(filtros, [f"lutyuv=u='val{a:+d}':v='val{b:+d}'" for a, b in signos(paso)], 'hacia 128')
        self.assertEqual(list(informe['tiempos']), ['fuentes', 'identidad', 'cambio', 'corrimientos'])
        self.assertEqual(informe['cambio']['medido']['malEtiquetados'], 188)
        self.assertTrue(at.resumen(informe).startswith('### Autoprueba de E2, bloque «conocidas» (R2c): todo casa'))
        # El Δ de la identidad, exacto en cada clip: 1e-12 en V en el 4, y en U en el 1 y el 18, los dos cuya
        # referencia depende de su posición (LM2 de la lente de mutantes de 2ebc3fb: un control del Δ que se saltara
        # el 1 y el 18, M21, vivía; con la U, muere también uno que solo mire la V).
        sin_delta = []
        for clip, delta in ((4, [0.0, 1e-12]), (1, [1e-12, 0.0]), (18, [1e-12, 0.0])):
            identidad_mal = medida()
            identidad_mal['porClip'][clip - 1] = {**identidad_mal['porClip'][clip - 1], 'delta': delta}
            sin_delta.append((f'identidad sin Δ exacto en el clip {clip}', {'identidad': identidad_mal}))
        al_reves = corrido(3)
        al_reves['datos']['separabilidad']['porClip'] = [{'delta': [-a, -b]} for a, b in signos(3)]
        siete_al_reves = corrido(7, ('SEP-1',))
        siete_al_reves['datos']['separabilidad']['porClip'] = [{'delta': [-a, -b]} for a, b in signos(7)]
        self.assertTrue(self.conocidas(corridos=[corrido(3), siete_al_reves])['bien'], 'en ±7, el Δ es un dato')
        # R3 de la relectura de 6d6f985 y L1 de su ronda de arreglos: el margen y el margenCercano del cambio, y el
        # margen de la identidad, en el borde de EXACTA a los dos lados (2e-6 de más y de menos: |Δ| ≤ 1e-6).
        previsto, cercano = medida(CAMBIO_ORDEN)['margen'], at.separabilidad.fuente(POR_FUENTE)['margenCercano']
        bordes = [(f'{que} ({lado})', {clave: {**medida(orden), campo: valor + signo * 2e-6}})
                  for que, clave, orden, campo, valor in (
                      ('identidad con otro margen', 'identidad', range(18), 'margen', medida()['margen']),
                      ('cambio con otro margen', 'cambio', CAMBIO_ORDEN, 'margen', previsto),
                      ('cambio con otro margenCercano', 'cambio', CAMBIO_ORDEN, 'margenCercano', cercano))
                  for lado, signo in (('de más', 1), ('de menos', -1))]
        for nombre, cambio in (*sin_delta, *bordes,
                               ('identidad con mal etiquetados', {'identidad': {**medida(), 'malEtiquetados': 1}}),
                               ('cambio sin sus 188', {'cambio': {**medida(CAMBIO_ORDEN), 'malEtiquetados': 187}}),
                               ('±3 con el signo al revés', {'corridos': [al_reves, corrido(7, ('SEP-1',))]}),
                               ('±3 lejos de su previsión', {'corridos': [corrido(3, margen=0.06),
                                                                          corrido(7, ('SEP-1',))]}),
                               ('±7 con CI-8 de más', {'corridos': [corrido(3), corrido(7, ('CI-8', 'SEP-1'))]}),
                               ('±7 lejos de su previsión', {'corridos': [corrido(3), corrido(7, ('SEP-1',),
                                                                                         margen=-0.06)]}),
                               ('±7 que pasa', {'corridos': [corrido(3), corrido(7)]}),
                               ('sinClip', {'corridos': [corrido(3, sin_clip=1), corrido(7, ('SEP-1',))]}),
                               ('holgura', {'corridos': [corrido(3), corrido(7, ('SEP-1',), holgura=1)]})):
            with self.subTest(cambio=nombre):
                self.assertFalse(self.conocidas(**cambio)['bien'])


CAMBIO_ORDEN = [*range(8), 9, 8, *range(10, 18)]


def medida(orden=range(18)):
    """La medida de SEP-1 (separabilidad.salida, sin redondear) de las fuentes de la rueda seguidas en orden, con la
    referencia del Δ de cada sitio por su posición (test_separabilidad.INTERIORES, a mano: la guarda solo en los
    cortes, decision_pa_sep1_extremos_27_11)."""
    from test_separabilidad import COLOCACIONES, INTERIORES, POR_FUENTE as fuentes
    sep, orden = at.separabilidad, list(orden)
    return sep.salida([x for k in orden for x in fuentes[k]], [sep.centroide(p) for p in fuentes], COLOCACIONES,
                      [k for k in orden for _ in range(96)], INTERIORES)


def signos(paso):
    return [tuple(-paso if x > 128 else paso for x in c) for c in CENTROIDES]


def corrido(paso, fallan=(), margen=0.0, sin_clip=0, holgura=0):
    """El veredicto falso de un corrimiento: con el margen que se prevé desde las fuentes (más margen) y su Δ."""
    sep = at.separabilidad
    previsto = sep.salida([(u + du, v + dv) for p, (du, dv) in zip(POR_FUENTE, signos(paso)) for u, v in p],
                          [sep.centroide(p) for p in POR_FUENTE], [(96 * k, 96) for k in range(18)])['margen']
    datos = {'margen': round(previsto, 4) + margen, 'malEtiquetados': 0,
             'porClip': [{'delta': [float(a), float(b)]} for a, b in signos(paso)]}
    return veredicto(fallan, sep=datos, sin_clip=sin_clip, holgura=holgura)


class Prevision(unittest.TestCase):
    def test_de_lo_medido_y_dentro_del_plazo_de_cada_paso(self):
        x = at.MAC_A_X64
        self.assertEqual(round(x, 2), 1.26)
        self.assertEqual(at.prevision('tintes')['vectores'], round(18 * at.VECTOR_X64))
        self.assertEqual(at.prevision('tintes'), {'receta': 3, 'vectores': 139, 'comprobarVectores': 18, 'previo': 20,
                                                  'montar': 43, 'criterio': 183})
        self.assertEqual(at.prevision('conocidas'), {'fuentes': 5, 'identidad': 6, 'cambio': 6, 'corrimientos': 380})
        self.assertEqual(at.prevision('tintes')['criterio'], round(145.7 * x), 'R2c-ref con calidad, medida en el Mac')
        self.assertEqual(at.prevision('conocidas')['corrimientos'], round(2 * (34.1 + 117.0) * x))
        pasos_ = {x_.split('\n')[0]: x_ for x_ in pasos(trabajo(HERRAMIENTA.read_text(encoding='utf-8'), 'tintes'))}
        for bloque, nombre in (('tintes', 'Autoprueba de los 18 tintes'),
                               ('conocidas', 'Respuestas conocidas de SEP-1')):
            paso = next(v for k, v in pasos_.items() if k.startswith(nombre))
            plazo = int(re.search(r'\n        timeout-minutes: ([0-9]+)\n', paso).group(1))
            total = sum(at.prevision(bloque).values())
            self.assertLessEqual(plazo, 30, 'E6: un paso de más de 30 min se parte')
            self.assertLess(3 * total, plazo * 60, f'{bloque}: con margen ×3 sobre la previsión')


class Job(unittest.TestCase):
    def test_la_forma_del_job_tintes(self):
        texto = HERRAMIENTA.read_text(encoding='utf-8')
        job, lienzos = trabajo(texto, 'tintes'), trabajo(texto, 'lienzos')
        self.assertIn('\n    if: >-\n', job, 'plegado: ninguna línea nueva de más de 120')
        self.assertEqual(valor_yaml(job, '    if'), valor_yaml(lienzos, '    if'))
        self.assertEqual(valor_yaml(job, '    if'), IF_FORK)
        guarda = pasos(job)[0]
        self.assertIn('\n        run: |\n', guarda)
        self.assertEqual(valor_yaml(guarda, '        run'), GUARDA)
        for linea in ('\n    needs: x64\n', '\n    runs-on: ubuntu-24.04\n', '\n    timeout-minutes: 60\n',
                      '\n    permissions:\n      contents: read\n',
                      '\n          key: uonify-herramienta-x64-5c434aded474bf64\n',
                      '\n          name: uonify-montaje-autoprueba-tintes\n',
                      '\n          path: ${{ runner.temp }}/autoprueba-tintes/autoprueba-*.json\n',
                      '\n          retention-days: 14\n', '\n        if: always()\n'):
            self.assertIn(linea, job)
        self.assertNotIn('actions/cache/save', job, 'la caché la guarda el job x64')
        corridas = [valor_yaml(x, '        run') for x in pasos(job) if 'autoprueba-e2' in x]
        self.assertEqual(corridas, [f'bash "$MOTOR/medida/herramienta.sh" autoprueba-e2 {b} "$RUNNER_TEMP/autoprueba-'
                                    'tintes" >> "$GITHUB_STEP_SUMMARY"' for b in ('tintes', 'conocidas')],
                         'los dos pasos, con la misma carpeta')
        plazos = [int(x) for x in re.findall(r'\n        timeout-minutes: ([0-9]+)\n', job)]
        self.assertLessEqual(sum(plazos), 60 + 60, 'los plazos de sus pasos')
        self.assertTrue(all(len(x) <= 120 for x in job.split('\n')), 'ninguna línea de más de 120')
        self.assertEqual(sum(1 for x in pasos(job)), 7)

    def test_argumentos(self):
        with contextlib.redirect_stderr(io.StringIO()):
            for malos in ([], ['x'], ['x', 'clips', '/t'], ['x', 'tintes'], ['x', 'Tintes', '/t']):
                self.assertEqual(at.main(malos), 2, malos)
        with self.assertRaisesRegex(ValueError, 'bloque desconocido'):
            at.correr('lienzos', '/t')
        for bien, salida in ((True, 0), (False, 1)):
            informe = {'bloque': 'conocidas', 'bien': bien, 'vectoresMalos': ['x'], 'ffmpeg': 'f', 'maquina': 'm',
                       'nucleos': 2, 'tiempos': {}, 'prevision': {}}
            with mock.patch.object(at, 'correr', return_value=informe), \
                    contextlib.redirect_stdout(io.StringIO()) as impreso:
                self.assertEqual(at.main(['autoprueba_tintes.py', 'conocidas', '/t']), salida)
            self.assertEqual(impreso.getvalue(), at.resumen(informe) + '\n')


if __name__ == '__main__':
    unittest.main()
