"""Pruebas de contrato.py (F2, paso 9, I2), sin red. Válidos: A1 (el adaptador: V1 sin audio), A2 (F2-4: V1 con
vídeo y audio), L1 (1080p: 18 clips en ciclo, música con ganancia y fundido, 1.500 s, 3,5 GiB) y T2 (sourceIn y
sourceOut, host regional, cancelUrl). Después, cada rechazo; ningún error lleva nada de la URL ni encadena otro.
Con app/ a mano (CI y worktree), comandos, claves, documento y JSON canónico se cotejan con el producto.
"""
import ast
import contextlib
import copy
import hashlib
import json
import pathlib
import sys
import unittest
import uuid

AQUI = pathlib.Path(__file__).resolve().parent.parent
if str(AQUI) not in sys.path:
    sys.path.insert(0, str(AQUI))
import contrato  # noqa: E402

APP = AQUI.parent.parent / 'app'
TICKS = contrato.TICKS_POR_SEGUNDO
GIB = 1024 ** 3
H, R, CUBO = contrato.HOST_CUBO, contrato.HOST_REGIONAL, contrato.CUBO
FIRMA = hashlib.sha256(b'firma de prueba').hexdigest()
SESION = 'SesionDePrueba' + 'q' * 48
CONSULTA = ('X-Amz-Algorithm=AWS4-HMAC-SHA256&X-Amz-Credential=PRUEBA%2F20261125%2Feu-west-1%2Fs3%2Faws4_request'
            '&X-Amz-Date=20261125T120000Z&X-Amz-Expires=3600&X-Amz-SignedHeaders=host'
            f'&X-Amz-Security-Token={SESION}&X-Amz-Signature={FIRMA}')
PROHIBIDOS = ('https://', 'X-Amz-', FIRMA, SESION, 'PRUEBA%2F', 'amazonaws', 'ejemplo.invalid', '127.0.0.1')
REGLAS_URL = {'no es una URL de ASCII visible', 'solo https', 'lleva fragmento', 'lleva usuario o @',
              'lleva barra invertida', 'host no admitido', 'solo el puerto 443', 'no tiene ruta',
              'en el host regional, solo el cubo de pruebas'}
OPCIONALES = {'cancelUrl', 'nucleos', 'sourceIn', 'sourceOut'}
RAROS = (None, True, 0, -1, 1.5, float('nan'), 10 ** 30, '', 'x', [], {}, [None], {'x': 1})


def uid(nombre):
    return str(uuid.uuid5(uuid.NAMESPACE_URL, 'uonify:prueba:' + nombre))


def sha(nombre):
    return hashlib.sha256(nombre.encode()).hexdigest()


def huella_lanzador(valor):
    """_canonical_bytes de creative_craft_launcher_postgres.py, copiado aquí a propósito (no el de contrato.py)."""
    return hashlib.sha256(json.dumps(valor, ensure_ascii=False, sort_keys=True, separators=(',', ':'),
                                     allow_nan=False).encode('utf-8')).hexdigest()


def firmada(base):
    return base + ('&' if '?' in base else '?') + CONSULTA


def url(clave, regional=False):
    return firmada(f'https://{R}/{CUBO}/run-1/{clave}' if regional else f'https://{H}/run-1/{clave}')


def entrada(nombre, extension='mp4', regional=False, octetos=8_000_000):
    activo = uid(nombre)
    return {'relativePath': f'{activo}-r1.{extension}', 'expectedSha256': sha(nombre), 'expectedBytes': octetos,
            'getUrl': url(f'entradas/{nombre}.{extension}', regional), 'assetId': activo}


def colocar(nombre, pista, segundo, segundos, video=True, audio=False, **tramo):
    return {'id': 'timeline.place', 'params': {
        'item': f'asset:{uid(nombre)}', 'track': pista, 'seconds': float(segundo),
        'duration': round(segundos * TICKS), 'video': video, 'audio': audio, **tramo}}


def evento(entradas, colocaciones, lienzo=(1280, 720, 24.0), limites=None, regional=False, cancelar=False,
           importar=None):
    """Un evento como el que montará el job medida: el documento con la forma de craft_adapter.py:122-165."""
    ancho, alto, fps = lienzo
    rutas = [contrato.RAIZ_ENTRADAS + e['relativePath'] for e in entradas]
    comandos = [{'id': 'file.newSequence', 'params': {'name': 'UonifyCraft', 'width': ancho, 'height': alto,
                                                      'fps': fps, 'sampleRate': 48000, 'video': 2, 'audio': 2}},
                *({'id': 'media_import', 'params': {'paths': grupo}} for grupo in (importar or [rutas])),
                *colocaciones,
                {'id': 'file.saveAs', 'params': {'path': '/work/' + contrato.PROYECTO}},
                {'id': 'file.exportMedia', 'params': {'path': '/work/' + contrato.SALIDA, 'format': 'h264',
                                                      'width': ancho, 'height': alto, 'fps': fps, 'audio': True,
                                                      'hardwareEncoding': 'off', 'wait': True}}]
    documento = {'schemaVersion': 1, 'jobId': uid('job'), 'jobBindingSha256': sha('binding'),
                 'adapterPlanSha256': sha('plan'), 'commands': comandos,
                 'nativeProjectRelativePath': contrato.PROYECTO, 'outputRelativePath': contrato.SALIDA}
    resultado = {'evento': 'montaje', 'dispatchId': uid('dispatch'), 'attemptId': uid('attempt'),
                 'controlDocument': documento, 'controlSha256': huella_lanzador(documento), 'inputs': entradas,
                 'expectedOutputs': [{'relativePath': r, 'putUrl': url('salidas/' + r.rsplit('/')[-1], regional)}
                                     for r in (contrato.SALIDA, contrato.PROYECTO, contrato.RECIBO)],
                 'limites': limites or {'plazoSegundos': 300, 'salidaBytes': 256 << 20, 'ficheros': 256,
                                        'hilos': 512}}
    if cancelar:
        resultado['cancelUrl'] = url('marcas/cancelar', regional)
    return resultado


def caso(nombre):
    clips = [f'clip-{n}' for n in range(1, 4)]
    if nombre in ('A1', 'A2'):
        return evento([entrada(c) for c in clips],
                      [colocar(c, 'V1', 8 * n, 8, audio=nombre == 'A2') for n, c in enumerate(clips)])
    if nombre == 'L1':
        largos = [f'largo-{n}' for n in range(1, 19)]
        colocaciones = [colocar(largos[n % 18], 'V1', 8 * n, 8) for n in range(150)]
        colocaciones += [colocar('musica', 'A2', 0, 1200, video=False, audio=True),
                         {'id': 'clip.audioGain', 'params': {'clips': [f'asset:{uid("musica")}'], 'mode': 'set',
                                                             'db': -12.0}},
                         *({'id': 'mixer.setKeyframe', 'params': {'strip': 'A2', 'lane': 'volume',
                                                                  'time': round(t * TICKS), 'value': v}}
                           for t, v in ((1190, 0.0), (1200, -60.0)))]
        return evento([*(entrada(c) for c in largos), entrada('musica', 'wav')], colocaciones,
                      lienzo=(1920, 1080, 24.0), limites={'plazoSegundos': 1500, 'salidaBytes': 7 * GIB // 2,
                                                          'ficheros': 1024, 'hilos': 900, 'nucleos': 6})
    tramo = [colocar('clip-1', 'V1', 0, 8, audio=True, sourceIn=4 * TICKS, sourceOut=12 * TICKS),
             colocar('clip-2', 'V1', 8, 8, audio=True, sourceIn=0, sourceOut=8 * TICKS)]
    return evento([entrada(c, regional=True) for c in clips[:2]], tramo, regional=True, cancelar=True,
                  limites={'plazoSegundos': 600, 'salidaBytes': 512 << 20, 'ficheros': 512, 'hilos': 256,
                           'nucleos': 2})


def caminos(valor, camino=()):
    yield camino, valor
    hijos = valor.items() if isinstance(valor, dict) else enumerate(valor) if isinstance(valor, list) else ()
    for clave, hijo in hijos:
        yield from caminos(hijo, camino + (clave,))


def en(valor, camino):
    for paso in camino:
        valor = valor[paso]
    return valor


def sellado(ev):
    """controlSha256 de nuevo tras cambiar el documento (si el cambio no se puede sellar, queda el anterior)."""
    try:
        ev['controlSha256'] = huella_lanzador(ev['controlDocument'])
    except (TypeError, ValueError):
        pass
    return ev


def cambiado(ev, camino, valor, sellar=True):
    copia = copy.deepcopy(ev)
    en(copia, camino[:-1])[camino[-1]] = valor
    return sellado(copia) if sellar else copia


def comandos(ev):
    return ev['controlDocument']['commands']


class Base(unittest.TestCase):
    def rechaza(self, ev, regla=None, donde=None):
        with self.assertRaises(contrato.ErrorContrato) as visto:
            contrato.validar(ev)
        error, texto = visto.exception, str(visto.exception)
        self.assertEqual((error.__context__, error.__cause__), (None, None))
        for prohibido in PROHIBIDOS:
            self.assertNotIn(prohibido, texto)
        if regla:
            self.assertIn(regla, texto)
        if donde:
            self.assertTrue(texto.startswith(donde + ':'), texto)
        return texto

    def cambia(self, ev, camino, valores, regla, donde=None):
        for valor in valores:
            with self.subTest(camino=camino, valor=valor):
                self.rechaza(cambiado(ev, camino, valor), regla, donde)


class Validos(Base):
    def test_a1_a2_l1_t2(self):
        for nombre in ('A1', 'A2', 'L1', 'T2'):
            with self.subTest(caso=nombre):
                ev = caso(nombre)
                self.assertIs(contrato.validar(ev), ev)
                self.assertEqual(contrato.validar(json.loads(json.dumps(ev))), ev)
        self.assertEqual(len(comandos(caso('L1'))), 158)

    def test_huella_como_la_del_lanzador(self):
        for nombre in ('A1', 'L1', 'T2'):
            documento = caso(nombre)['controlDocument']
            self.assertEqual(contrato.huella(documento), huella_lanzador(documento))
        self.assertEqual(contrato.canonico({'b': [1, 2.5], 'a': 'ñ'}), '{"a":"ñ","b":[1,2.5]}'.encode('utf-8'))

    def test_bordes_que_valen_y_margen(self):
        self.assertEqual(contrato.margen_subida(0), 60)
        self.assertAlmostEqual(contrato.margen_subida(contrato.MAX_SALIDA), 301.5919104, places=6)
        self.assertEqual(contrato.MAX_SALIDA, 4_831_838_208)
        ev = caso('A1')
        for limites in ({'plazoSegundos': 30, 'salidaBytes': 1, 'ficheros': 256, 'hilos': 1, 'nucleos': 1},
                        {'plazoSegundos': 1468, 'salidaBytes': contrato.MAX_SALIDA, 'ficheros': 1024, 'hilos': 900,
                         'nucleos': 6},
                        {'plazoSegundos': 1700, 'salidaBytes': 200_000_000, 'ficheros': 300, 'hilos': 2}):
            with self.subTest(limites=limites):
                contrato.validar(cambiado(ev, ('limites',), limites))

    def test_64_entradas_2000_comandos_e_importar_en_dos(self):
        entradas = [entrada(f'e{n}', octetos=1000) for n in range(64)]
        contrato.validar(evento(entradas, [colocar('e0', 'V1', 0, 8)]))
        colocaciones = [colocar('clip-1', 'V1', 8 * (n % 1000), 8) for n in range(1996)]
        ev = evento([entrada('clip-1')], colocaciones)
        self.assertEqual(len(comandos(ev)), 2000)
        contrato.validar(ev)
        partes = [entrada('clip-1'), entrada('clip-2')]
        rutas = [contrato.RAIZ_ENTRADAS + e['relativePath'] for e in partes]
        contrato.validar(evento(partes, [colocar('clip-2', 'V2', 0, 8)], importar=[rutas[:1], rutas[1:]]))


class Rechazos(Base):
    def test_claves_de_mas_en_todos_los_niveles(self):
        ev = caso('T2')
        objetos = [c for c, v in caminos(ev) if isinstance(v, dict)]
        self.assertEqual(len(objetos), 20)  # el evento, el documento, 6 comandos con sus params, 2 + 3 y limites
        for camino in objetos:
            with self.subTest(camino=camino):
                copia = copy.deepcopy(ev)
                en(copia, camino)['hostsPermitidos'] = [H, 'ejemplo.invalid']
                self.rechaza(sellado(copia), 'claves de más')
        for camino, clave, valor in ((('controlDocument', 'commands', 4, 'params'), 'sourceIn', 0),
                                     (('controlDocument', 'commands', 0, 'params'), 'sourceOut', 1),
                                     (('inputs', 0), 'nucleos', 2), (('limites',), 'cancelUrl', url('m')),
                                     (('controlDocument',), 'cancelUrl', url('m'))):
            with self.subTest(opcional_fuera_de_sitio=clave, camino=camino):  # solo valen donde tocan
                copia = copy.deepcopy(ev)
                en(copia, camino)[clave] = valor
                self.rechaza(sellado(copia), 'claves de más')

    def test_faltan_claves(self):
        ev = caso('T2')
        for camino, valor in caminos(ev):
            for clave in (set(valor) - OPCIONALES if isinstance(valor, dict) else ()):
                with self.subTest(camino=camino, clave=clave):
                    copia = copy.deepcopy(ev)
                    del en(copia, camino)[clave]
                    self.rechaza(copia, 'faltan claves')

    def test_cualquier_nodo_raro_da_error_de_contrato(self):
        for nombre in ('A1', 'T2'):
            ev = caso(nombre)
            for camino, _ in list(caminos(ev))[1:]:
                for raro in RAROS:
                    with contextlib.suppress(contrato.ErrorContrato):  # solo vale ese error, o que pase
                        contrato.validar(cambiado(ev, camino, raro))

    def test_comando_fuera_de_la_lista(self):
        regla = 'comando fuera de la lista del adaptador'
        self.cambia(caso('A1'), ('controlDocument', 'commands', 2, 'id'),
                    ('doc_open', 'file.open', 'jobs.cancel', 'project_inspect', 'command_run', 'image.crop',
                     'FILE.SAVEAS', 'timeline.place ', 'media.import', '', None, 7), regla)

    def test_rutas_fuera_de_work(self):
        ev = caso('A1')
        rel = ev['inputs'][0]['relativePath']
        self.cambia(ev, ('controlDocument', 'commands', 1, 'params', 'paths', 0),
                    ('/etc/passwd', f'/work/inputs/../../etc/{rel}', '/work/' + contrato.SALIDA,
                     f'/tmp/craft/work/inputs/{rel}', f'inputs/{rel}', f'/work/inputs//{rel}', f'/work/inputs/./{rel}',
                     f'/WORK/inputs/{rel}', f'/work/inputs/{rel}/'), 'no es la ruta de una entrada en /work/inputs')
        fuera = 'ruta fuera de /work/out/filmcraft'
        self.cambia(ev, ('controlDocument', 'commands', 5, 'params', 'path'),
                    ('/tmp/timeline.fcproj', '/work/out/filmcraft/../../../etc/x', contrato.PROYECTO,
                     '/work//out/filmcraft/timeline.fcproj', '/work/out/filmcraft/otro.fcproj'), fuera)
        self.cambia(ev, ('controlDocument', 'commands', 6, 'params', 'path'),
                    ('/work/../etc/final.mp4', '/proc/self/fd/1', '/work/out/filmcraft/final.mp4/..'), fuera)
        self.cambia(ev, ('inputs', 0, 'relativePath'),
                    ('../x.mp4', '/abs.mp4', 'a/b.mp4', '.oculto.mp4', '', '.', '..', 'a' * 129, 'ñ.mp4', 'a b.mp4',
                     'a\\b.mp4', '-x.mp4', None, 5), 'no es un nombre seguro dentro de /work/inputs')
        for clave in ('nativeProjectRelativePath', 'outputRelativePath'):
            self.cambia(ev, ('controlDocument', clave), ('../x', '/work/' + contrato.PROYECTO, 'out/filmcraft/otro'),
                        'no es la ruta del adaptador')
        self.cambia(ev, ('expectedOutputs', 2, 'relativePath'),
                    ('../recibo.json', '/work/' + contrato.SALIDA, 'out/filmcraft/../recibo.json'),
                    'no es el .fcproj, el MP4 ni recibo.json')

    def test_mas_de_64_entradas_o_2000_comandos(self):
        entradas = [entrada(f'e{n}', octetos=1000) for n in range(65)]
        self.rechaza(evento(entradas, [colocar('e0', 'V1', 0, 8)]), 'no es una lista de 1 a 64', 'inputs')
        ev = evento([entrada('clip-1')], [colocar('clip-1', 'V1', 8 * (n % 1000), 8) for n in range(1997)])
        self.rechaza(ev, 'no es una lista de 5 a 2000', 'controlDocument.commands')

    def test_source_in_y_source_out(self):
        ev = caso('T2')
        base = ('controlDocument', 'commands', 2, 'params')
        malos = (-1, -TICKS, 1.5, 4.0, '10', True, None, [], contrato.MAX_TICKS + 1)
        for clave in ('sourceIn', 'sourceOut'):
            self.cambia(ev, base + (clave,), malos, 'no es un entero', f'controlDocument.commands[2].params.{clave}')
        self.cambia(ev, base + ('sourceIn',), (12 * TICKS, 13 * TICKS), 'sourceIn no es menor que sourceOut')

    def test_limites_fuera_de_rango(self):
        ev = caso('T2')
        for clave, malos in (('plazoSegundos', (29, 1741, 300.0, True, '300', None)),
                             ('salidaBytes', (0, contrato.MAX_SALIDA + 1, 1.0)), ('ficheros', (255, 1025)),
                             ('hilos', (0, 901, 2.0)), ('nucleos', (0, 7, 2.0, False))):
            self.cambia(ev, ('limites', clave), malos, 'no es un entero', f'limites.{clave}')

    def test_plazo_mas_margen_pasa_de_1770(self):
        for plazo, salida in ((1469, contrato.MAX_SALIDA), (1700, 200_000_001), (1710, 1), (1740, 1),
                              (1500, 4_200_000_001)):
            limites = {'plazoSegundos': plazo, 'salidaBytes': salida, 'ficheros': 256, 'hilos': 64}
            with self.subTest(plazo=plazo, salida=salida):
                self.rechaza(cambiado(caso('A1'), ('limites',), limites), 'plazoSegundos + margen', 'limites')

    def test_urls_rechazadas_sin_copiarlas(self):
        hosts = ('127.0.0.1', '127.0.0.1:443', '52.218.0.1', '[::1]', '2130706433', H.upper(), H[:5].upper() + H[5:],
                 f'{H}.', 's3.amazonaws.com', f'{CUBO}.s3.amazonaws.com', 's3.dualstack.eu-west-1.amazonaws.com',
                 f'{CUBO}.s3.dualstack.eu-west-1.amazonaws.com', 's3-fips.eu-west-1.amazonaws.com',
                 f'{CUBO}.s3-fips.eu-west-1.amazonaws.com', 's3-fips.dualstack.eu-west-1.amazonaws.com',
                 's3.us-east-1.amazonaws.com', f'{CUBO}.s3.eu-west-2.amazonaws.com', 's3-eu-west-1.amazonaws.com',
                 'otro-cubo.s3.eu-west-1.amazonaws.com', f'{H}.ejemplo.invalid', 'xn--s3-eu-west-1-ejemplo.invalid',
                 f'{H}%3A443', f'{H}:80', f'{H}:8443', f'{H}:0443', f'{H}:', f'{H}:443:443', f'usuario@{H}',
                 f'usuario:clave@{H}', f'{H}@ejemplo.invalid', f'{H}%2F@ejemplo.invalid', f'{H}\\@ejemplo.invalid',
                 'ѕ3.eu-west-1.amazonaws.com')  # la primera letra del último es una «s» cirílica
        malas = [firmada(x) for x in (
            *(f'https://{h}/x' for h in hosts), f'http://{H}/x', f'HTTPS://{H}/x', f'Https://{H}/x',
            f'https://{R}./{CUBO}/x', f'https://s3%2Eeu-west-1.amazonaws.com/{CUBO}/x', f'https://{H}\\x',
            f'https://{R}/otro-cubo/x', f'https://{R}/{CUBO}x/y', f'https://{R}/{CUBO}%2Fx', f'https://{R}/x/{CUBO}/y',
            f'https://{H}', f'https://{H}:443', 'https://', 'https:///x', 'https://:443/x', f'//{H}/x', f'{H}/x',
            f'ftp://{H}/x', f'https:{H}/x', f'https:/{H}/x', f'https://{H}/x y', f'https://{H}/x\t', f'https://{H}/ñ',
            f'https://{H}/x\r\nHost: ejemplo.invalid', f'https://{H}/a\\b')]
        malas += [f'https://{H}/x?{CONSULTA}#f', f'https://{H}/' + 'a' * 8200, f'https://{H}?{CONSULTA}', None, 7,
                  f'https://{H}/x'.encode(), [url('x')], {'url': url('x')}]
        ev = caso('A1')
        for mala in malas:
            for camino, donde in ((('inputs', 0, 'getUrl'), 'inputs[0].getUrl'),
                                  (('expectedOutputs', 1, 'putUrl'), 'expectedOutputs[1].putUrl'),
                                  (('cancelUrl',), 'cancelUrl')):
                with self.subTest(url=mala, donde=donde):
                    texto = self.rechaza(cambiado(ev, camino, mala), donde=donde)
                    self.assertIn(texto.split(': ', 1)[1], REGLAS_URL)
            with self.assertRaises(contrato.ErrorContrato):
                contrato.partes_url(mala)

    def test_urls_admitidas_y_cada_regla_con_su_texto(self):
        self.assertEqual(contrato.partes_url(f'https://{H}:443/a.mp4?q=1'), (H, '/a.mp4?q=1'))
        self.assertEqual(contrato.partes_url(f'https://{R}/{CUBO}/a%20b.mp4'), (R, f'/{CUBO}/a%20b.mp4'))
        self.assertEqual(contrato.partes_url(url('x')), (H, url('x')[len('https://') + len(H):]))
        for mala, regla in ((f'http://{H}/x', 'solo https'), (f'https://{H}/x#f', 'lleva fragmento'),
                            (f'https://u@{H}/x', 'lleva usuario o @'), (f'https://{H}/a\\b', 'lleva barra invertida'),
                            (f'https://{H}/ñ', 'no es una URL de ASCII visible'),
                            (f'https://{H}.', 'host no admitido'), (f'https://{H}:8443/x', 'solo el puerto 443'),
                            (f'https://{H}:/x', 'solo el puerto 443'), (f'https://{H}', 'no tiene ruta'),
                            (f'https://{H}:443', 'no tiene ruta'),
                            (f'https://{R}/otro/x', 'en el host regional, solo el cubo de pruebas')):
            with self.subTest(url=mala):
                with self.assertRaises(contrato.ErrorContrato) as visto:
                    contrato.partes_url(mala, 'cancelUrl')
                self.assertEqual(str(visto.exception), f'cancelUrl: {regla}')

    def test_la_lista_de_hosts_es_fija(self):
        self.assertIsInstance(contrato.HOSTS, frozenset)
        self.assertEqual(contrato.HOSTS, {'uonify-dev-montaje-medida-277352717693-eu-west-1.s3.eu-west-1.amazonaws.com',
                                          's3.eu-west-1.amazonaws.com'})
        self.rechaza(dict(caso('A1'), hosts=['ejemplo.invalid']), 'claves de más', 'evento')

    def test_huella_del_documento(self):
        ev = caso('A1')
        for malo in (sha('otro'), ev['controlSha256'].upper(), ev['controlSha256'][:-1], None):
            with self.subTest(malo=malo):
                self.rechaza(cambiado(ev, ('controlSha256',), malo, sellar=False), donde='controlSha256')
        self.rechaza(cambiado(ev, ('controlDocument', 'commands', 2, 'params', 'seconds'), 0.5, sellar=False),
                     'no es el sha256 del documento de control')
        self.rechaza(cambiado(ev, ('controlDocument', 'jobId'), uid('otro'), sellar=False), 'no es el sha256')

    def test_orden_del_adaptador(self):
        orden = 'fuera del orden del adaptador'
        for nombre, mover, regla in (
                ('secuencia después de importar', lambda c: c.insert(1, c.pop(0)), orden),
                ('colocar antes de importar', lambda c: c.insert(1, c.pop(2)), orden),
                ('exportar antes de guardar', lambda c: c.insert(-1, c.pop()), orden),
                ('guardar dos veces', lambda c: c.insert(-1, copy.deepcopy(c[-2])), orden),
                ('colocar después de exportar', lambda c: c.append(copy.deepcopy(c[2])), orden),
                ('sin exportar', lambda c: c.pop(), 'no acaba en file.saveAs y file.exportMedia'),
                ('una entrada sin importar', lambda c: c[1]['params']['paths'].pop(),
                 'media_import no importa todas las entradas'),
                ('importar dos veces', lambda c: c[1]['params']['paths'].append(c[1]['params']['paths'][0]),
                 'entrada importada dos veces'),
                ('mezcla antes de colocar', lambda c: c.insert(2, {'id': 'mixer.setKeyframe', 'params': {
                    'strip': 'A1', 'lane': 'volume', 'time': 0, 'value': 0.0}}), orden)):
            with self.subTest(caso=nombre):
                ev = caso('A1')
                mover(comandos(ev))
                self.rechaza(sellado(ev), regla)
        partes = [entrada('clip-1'), entrada('clip-2')]
        rutas = [[contrato.RAIZ_ENTRADAS + e['relativePath']] for e in partes]
        self.rechaza(evento(partes, [], importar=rutas), orden)
        ev = caso('L1')
        comandos(ev).insert(3, comandos(ev).pop(-5))
        self.rechaza(sellado(ev), 'de una entrada colocada o declarada')

    def test_lienzo_y_exportacion(self):
        ev = caso('A2')
        exportar, secuencia = ('controlDocument', 'commands', 6, 'params'), ('controlDocument', 'commands', 0, 'params')
        for clave, valor in (('width', 1281), ('height', 721), ('fps', 25.0)):
            self.cambia(ev, exportar + (clave,), (valor,), 'el lienzo no es el de file.newSequence')
        for clave, malos, regla in (('format', ('hevc', 'H264', None), 'valor no admitido'),
                                    ('hardwareEncoding', ('on', 'auto', False), 'valor no admitido'),
                                    ('wait', (False, 1, 'true', None), 'no es true'),
                                    ('audio', ('yes', 1, None), 'no es booleano')):
            self.cambia(ev, exportar + (clave,), malos, regla)
        for clave, malos, regla in (('name', ('Otro', None), 'valor no admitido'),
                                    ('sampleRate', (44100, 48000.0), 'no es un entero'),
                                    ('video', (3, 1, 2.0), 'no es un entero'), ('audio', (1, 3), 'no es un entero'),
                                    ('width', (15, 16385, 1280.0), 'no es un entero'),
                                    ('fps', (0, 0.5, 241, float('nan'), float('inf'), '24'), 'no es un número')):
            self.cambia(ev, secuencia + (clave,), malos, regla)

    def test_colocaciones_ganancia_y_mezcla(self):
        ev = caso('L1')
        colocar_ = ('controlDocument', 'commands', 2, 'params')
        self.cambia(ev, colocar_ + ('track',), ('V3', 'a1', 'A3', None), 'valor no admitido')
        self.cambia(ev, colocar_ + ('video',), (1, 'true', None), 'no es booleano')
        self.cambia(ev, colocar_ + ('duration',), (0, -1, 1.5, contrato.MAX_TICKS + 1), 'no es un entero')
        self.cambia(ev, colocar_ + ('seconds',), (-0.5, contrato.MAX_SEGUNDOS + 1, float('nan'), float('-inf'), '0'),
                    'no es un número')
        self.cambia(ev, colocar_ + ('item',), (f'asset:{uid("desconocido")}', 'entrada:largo-1',
                                               f'asset:{uid("largo-1").upper()}', uid('largo-1'), None),
                    'no es «asset:<uuid>» de una entrada')
        self.rechaza(cambiado(ev, colocar_ + ('video',), False), 'ni vídeo ni audio')
        ganancia = ('controlDocument', 'commands', 153, 'params')
        mezcla = ('controlDocument', 'commands', 154, 'params')
        self.cambia(ev, ganancia + ('db',), (-61, 25, float('nan'), None), 'no es un número')
        self.cambia(ev, ganancia + ('mode',), ('add', None), 'valor no admitido')
        self.cambia(ev, ganancia + ('clips',), ([], 'asset:x', [f'asset:{uid("desconocido")}']), None)
        self.cambia(ev, mezcla + ('lane',), ('pan', None), 'valor no admitido')
        self.cambia(ev, mezcla + ('value',), (-61, 25, float('nan')), 'no es un número')
        self.cambia(ev, mezcla + ('time',), (-1, 1.0, contrato.MAX_TICKS + 1), 'no es un entero')

    def test_entradas_y_salidas(self):
        ev = caso('A1')
        otra = ev['inputs'][1]
        self.cambia(ev, ('inputs', 0, 'assetId'), (otra['assetId'],), 'assetId o relativePath repetido')
        self.cambia(ev, ('inputs', 0, 'relativePath'), (otra['relativePath'],), 'assetId o relativePath repetido')
        self.cambia(ev, ('inputs', 0, 'assetId'), (uid('x').upper(), uid('x').replace('-', ''), '{' + uid('x') + '}',
                                                   'urn:uuid:' + uid('x')), 'no es un UUID canónico')
        self.cambia(ev, ('inputs', 0, 'expectedSha256'), (sha('x').upper(), sha('x')[:63], None), 'no es un sha256')
        self.cambia(ev, ('inputs', 0, 'expectedBytes'), (0, 2 * GIB + 1, True, 1.0), 'no es un entero de 1 a')
        grandes = [entrada(c, octetos=GIB) for c in ('clip-1', 'clip-2', 'clip-3')]
        self.rechaza(evento(grandes, [colocar('clip-1', 'V1', 0, 8)]), 'pasan de 2 GiB entre todas', 'inputs')
        salidas = ev['expectedOutputs']
        self.cambia(ev, ('expectedOutputs',), (salidas[:2], salidas + salidas[:1]), 'no es una lista de 3 a 3')
        self.cambia(ev, ('expectedOutputs', 1, 'relativePath'), (contrato.SALIDA,), 'salida o putUrl repetida')
        self.cambia(ev, ('expectedOutputs', 1, 'putUrl'), (salidas[0]['putUrl'],), 'salida o putUrl repetida')

    def test_evento_ids_y_version(self):
        ev = caso('A1')
        self.cambia(ev, ('evento',), ('ping', 'humo', 'Montaje', None), 'valor no admitido', 'evento.evento')
        for malo in ([], 'montaje', None, 7):
            self.rechaza(malo, 'no es un objeto', 'evento')
        for clave in ('dispatchId', 'attemptId'):
            self.cambia(ev, (clave,), (uid('x').upper(), uid('x').replace('-', ''), None), 'no es un UUID canónico')
        self.cambia(ev, ('controlDocument', 'jobId'), (uid('x').upper(), 7), 'no es un UUID canónico')
        self.cambia(ev, ('controlDocument', 'schemaVersion'), (2, True, '1', 1.0), 'no es un entero de 1 a 1')
        self.cambia(ev, ('controlDocument', 'adapterPlanSha256'), (sha('x').upper(), ''), 'no es un sha256')


@unittest.skipUnless((APP / 'craft_adapter.py').is_file(), 'sin app/ a mano: la CI y el worktree sí lo tienen')
class Fidelidad(unittest.TestCase):
    def arbol(self, fichero):
        arbol = ast.parse((APP / fichero).read_text(encoding='utf-8'))
        return {n.name: n for n in ast.walk(arbol) if isinstance(n, ast.FunctionDef)}, arbol

    def test_comandos_y_claves_de_craft_adapter(self):
        funciones, arbol = self.arbol('craft_adapter.py')
        variantes = {}
        for nombre in ('_film_imports', '_canonical_film_plan'):
            for nodo in ast.walk(funciones[nombre]):
                if isinstance(nodo, ast.Call) and getattr(nodo.func, 'id', None) == 'CraftCommand':
                    claves = frozenset(k.value for k in nodo.args[1].keys)
                    variantes.setdefault(nodo.args[0].value, set()).add(claves)
        self.assertEqual(set(variantes), set(contrato.COMANDOS))
        for ident, claves in contrato.CLAVES.items():
            self.assertIn(claves, variantes[ident], ident)
        sobra = variantes['media_import'] - {contrato.CLAVES['media_import']}
        self.assertEqual(sobra, {frozenset(('paths', 'image_sequence'))})  # F2 no admite secuencias de imágenes
        ticks = [n.value.value for n in arbol.body if isinstance(n, ast.Assign)
                 and getattr(n.targets[0], 'id', None) == 'TICKS_PER_SECOND']
        self.assertEqual(ticks, [contrato.TICKS_POR_SEGUNDO])

    def test_documento_y_json_canonico_del_lanzador(self):
        funciones, _ = self.arbol('creative_craft_launcher_postgres.py')
        devuelto = next(n.value for n in ast.walk(funciones['_control_document']) if isinstance(n, ast.Return))
        self.assertEqual({k.value for k in devuelto.keys}, set(contrato.DOCUMENTO))
        llamada = next(n for n in ast.walk(funciones['_canonical_bytes']) if isinstance(n, ast.Call)
                       and getattr(n.func, 'attr', None) == 'dumps')
        self.assertEqual({k.arg: ast.literal_eval(k.value) for k in llamada.keywords},
                         {'ensure_ascii': False, 'sort_keys': True, 'separators': (',', ':'), 'allow_nan': False})


if __name__ == '__main__':
    unittest.main()
