"""Bordes de medida/caso.py y medida/cubo.py (F2, paso 9, I4), con los falsos de test_caso.py, sin AWS ni red.

Lo que para antes de invocar (sin la puerta; una URL que la Lambda no aceptaría: otro host, checksum, otra región,
otra caducidad, http; un evento que no cumple el contrato; un ETag que no es el MD5; un plan.json cambiado; unos
argumentos que no valen): no se firma, no se sube o no se invoca, según el caso. Después de invocar: un corte sin
recibo espera hasta el Timeout de la función (sin repetir) y toma el REPORT de la ventana; un error que no es un
corte no espera ni busca nada; un FunctionError lee recibo.json una vez. Lo que tapa el propio runner aunque la
Lambda no tape: trozos de sus URL sin «https://» en la respuesta (tapa.evento de caso.invocar) y la URL del texto
de un error al escribir la marca con «cancelar» (cubo.limpio en marcar). Y las piezas de cubo.py: revisar_url,
limpio, prefijo y buscar_report.
"""
import contextlib
import io
import json
import os
import pathlib
import time
import unittest
import urllib.parse
from unittest import mock

from test_caso import BASE, RUN, ErrorS3, LambdaMontaje, ReadTimeoutError, S3Falso, caso
from test_caso import Base as BaseCaso
from test_funcion import OTRA, PETICION, REPORT
from test_montaje_garantias import consulta

cubo = caso.cubo
TIMEOUT = REPORT.replace(PETICION, OTRA) + '\tStatus: timeout'
REGIONAL = 's3.eu-west-1.amazonaws.com'


class EndpointConnectionError(Exception):  # el nombre es el de botocore: la petición no llegó a salir
    pass


class ConnectionClosedError(Exception):  # botocore: se cortó después de enviar
    pass


class Reloj:
    """Un reloj que solo avanza cuando caso.dormir duerme."""

    def __init__(self):
        self.ahora, self.dormido = time.time(), 0.0

    def __call__(self):
        return self.ahora

    def dormir(self, segundos):
        self.ahora, self.dormido = self.ahora + segundos, self.dormido + segundos


class Base(BaseCaso):
    def correr_con_reloj(self, lam):
        reloj = Reloj()
        with mock.patch.object(caso, 'reloj', reloj), mock.patch.object(caso, 'dormir', reloj.dormir):
            return (*self.correr(lam), reloj)

    def sin_invocar(self, lam):
        self.assertNotIn('invoca', [x[0] for x in lam.llamadas])
        self.assertNotIn('invoca', self.orden)


class AntesDeInvocar(Base):
    def test_sin_la_puerta_ni_firma_ni_sube_ni_invoca(self):
        lam = LambdaMontaje(self, vpc=None)
        codigo, recibo, resumen = self.correr(lam)
        self.assertEqual(codigo, 1)
        self.assertEqual(recibo['fallos'], [f'{caso.funcion.SIN_RED} «montaje» (sin VpcConfig.VpcId; sin '
                                            'VpcConfig.SubnetIds)'])
        self.assertEqual((self.orden, self.claves('put')), (['puerta'], []))
        self.assertIn('- Falla: la función no está en la red privada sin salida', resumen)

    def test_una_url_que_la_lambda_no_aceptaria_no_se_invoca(self):
        texto = consulta(1)[0]
        bien = f'https://{cubo.HOST}/{{}}?{texto}'
        casos = {  # motivo: lo que cambia de una URL buena (en estilo de ruta, otra cabecera firmada…)
            'el host no es exactamente el del cubo': lambda c, n: f'https://{REGIONAL}/{cubo.CUBO}/{c}?{texto}',
            'X-Amz-SignedHeaders no es host': lambda c, n: bien.format(c).replace(
                'SignedHeaders=host', 'SignedHeaders=host%3Bx-amz-sdk-checksum-algorithm'),
            'lleva parámetros de checksum': lambda c, n: bien.format(c) + '&x-amz-checksum-crc32=AAAA',
            'no caduca a los 3600 s': lambda c, n: bien.format(c).replace('=3600', '=7200'),
            'no es de eu-west-1 y s3': lambda c, n: bien.format(c).replace('eu-west-1', 'us-east-1'),
            'no es https': lambda c, n: bien.format(c).replace('https://', 'http://'),
            'la ruta no es la de su clave': lambda c, n: bien.format(c + 'x'),
        }
        for motivo, firmar in casos.items():
            with self.subTest(motivo=motivo):
                self.s3.firmar, self.orden[:] = firmar, []
                lam = LambdaMontaje(self)
                codigo, recibo, _ = self.correr(lam)
                self.assertEqual(codigo, 1)
                self.assertTrue(recibo['fallos'][0].startswith('no se invoca: URL que la Lambda no aceptaría: '
                                                               'entradas/'), recibo['fallos'])
                self.assertIn(motivo, recibo['fallos'][0])
                self.assertEqual(self.claves('put'), [])
                self.sin_invocar(lam)

    def test_un_evento_que_no_cumple_el_contrato_no_se_invoca(self):
        ruta = pathlib.Path(self.caso, 'plan.json')
        plan = json.loads(ruta.read_text(encoding='utf-8'))
        plan['limites']['plazoSegundos'] = 10
        ruta.write_text(json.dumps(plan), encoding='utf-8')
        lam = LambdaMontaje(self)
        codigo, recibo, _ = self.correr(lam)
        self.assertEqual((codigo, recibo['fallos']), (1, [
            'no se invoca: el evento no cumple el contrato (limites.plazoSegundos: no es un entero de 30 a 1740): la '
            'Lambda lo rechazaría sin recibo.json']))
        self.assertEqual(self.claves('put'), [], 'nada se sube')
        self.sin_invocar(lam)

    def test_un_etag_que_no_es_el_md5_no_invoca(self):
        original = S3Falso.put_object
        self.s3.put_object = lambda **k: {**original(self.s3, **k), 'ETag': '"0"'}
        lam = LambdaMontaje(self)
        codigo, recibo, _ = self.correr(lam)
        self.assertEqual(codigo, 1)
        self.assertTrue(recibo['fallos'][0].startswith('ValueError: '), recibo['fallos'])
        self.assertTrue(recibo['fallos'][0].endswith(': el ETag del cubo no es el MD5 de lo subido'))
        self.sin_invocar(lam)

    def test_un_plan_cambiado_no_toca_aws(self):
        entrada = sorted(pathlib.Path(self.caso, 'entradas').iterdir())[0]
        entrada.write_bytes(entrada.read_bytes() + b'\0')
        lam = LambdaMontaje(self)
        codigo, recibo, _ = self.correr(lam)
        self.assertEqual(codigo, 1)
        self.assertRegex(recibo['fallos'][0], r'^ValueError: la entrada (audio|imagen) cambió desde que se preparó$')
        self.assertEqual((lam.llamadas, self.s3.llamadas), ([], []))

    def test_argumentos_que_no_valen(self):
        class Nada(dict):
            def __getitem__(self, clave):
                raise AssertionError('sin argumentos válidos no se crea ni se usa ningún cliente')
        nada = Nada(lam=None)  # no vacío: «clientes or …» no crea los de verdad
        malos = ([], ['correr'], ['correr', 'C9', '/tmp/x'], ['correr', 'C0'], ['preparar', 'C0'],
                 ['cancelar', 'C0', 'x'], ['borrar', 'C0', 'x'], ['CORRER', 'C0', 'x'])
        for argumentos in malos:
            with self.subTest(argumentos=argumentos), contextlib.redirect_stderr(io.StringIO()) as errores:
                self.assertEqual(caso.main(['caso.py', *argumentos], nada), 2)
                self.assertIn('uso: python3 -I caso.py preparar <caso> <carpeta>', errores.getvalue())


class DespuesDeInvocar(Base):
    def test_un_corte_sin_recibo_espera_hasta_el_timeout_sin_repetir(self):
        self.logs.mensajes = [TIMEOUT]
        lam = LambdaMontaje(self, montar=False, corta=ConnectionClosedError('Connection was closed'))
        codigo, recibo, _, reloj = self.correr_con_reloj(lam)
        self.assertEqual(codigo, 1)
        self.assertEqual(sum(1 for x in lam.llamadas if x[0] == 'invoca'), 1)
        self.assertIn('sin respuesta y sin recibo.json en el cubo: no se sabe cómo acabó el montaje',
                      recibo['fallos'])
        lecturas = self.claves('get').count(BASE + 'salidas/recibo.json')
        self.assertGreater(lecturas, (caso.ESPERA_CORTE - 30) // 10, 'espera hasta el Timeout y 2 min')
        self.assertLess(reloj.dormido, caso.ESPERA_CORTE + 30)
        self.assertEqual((recibo['report'], recibo['reportCampos']['status']), (TIMEOUT, 'timeout'))
        self.assertEqual(self.logs.llamadas[0][1], '"REPORT RequestId"', 'sin requestId, la ventana del run')

    def test_un_corte_con_dos_report_en_la_ventana_no_elige(self):
        self.logs.mensajes = [TIMEOUT, REPORT]
        codigo, recibo, _, _ = self.correr_con_reloj(LambdaMontaje(self, montar=False,
                                                                   corta=ReadTimeoutError('Read timeout')))
        self.assertEqual((codigo, recibo['report']), (1, ''))
        self.assertIn('sin línea REPORT de esta invocación, ni en la cola ni en los logs', recibo['avisos'])

    def test_un_error_que_no_es_un_corte_no_espera_ni_busca(self):
        url = 'https://lambda.eu-west-1.amazonaws.com/2015-03-31/functions/x/invocations'
        lam = LambdaMontaje(self, montar=False, corta=EndpointConnectionError(f'Could not connect to "{url}"'))
        codigo, recibo, _, reloj = self.correr_con_reloj(lam)
        self.assertEqual(recibo['fallos'], ['EndpointConnectionError: Could not connect to "<url>"'])
        self.assertEqual((codigo, recibo['corte'], self.claves('get'), self.logs.llamadas, reloj.dormido),
                         (1, None, [], [], 0.0))

    def test_un_function_error_lee_el_recibo_una_vez(self):
        lam = LambdaMontaje(self, montar=False, error_funcion='Unhandled', cola='')
        self.logs.mensajes = [REPORT]
        codigo, recibo, _, reloj = self.correr_con_reloj(lam)
        self.assertEqual(codigo, 1)
        self.assertTrue(recibo['fallos'][0].startswith('la función no devolvió un montaje correcto'))
        self.assertEqual((self.claves('get'), recibo['reciboCubo']), ([BASE + 'salidas/recibo.json'],
                                                                      {'esta': False, 'bytes': None}))
        self.assertEqual((recibo['report'], recibo['invocacion']['functionError']), (REPORT, 'Unhandled'),
                         'sin REPORT en la cola, de los logs con el RequestId de Invoke')
        self.assertEqual(self.logs.llamadas[0][1], f'"REPORT RequestId: {PETICION}"')


    def test_el_mp4_check_del_runner_usa_el_lienzo_y_los_fotogramas_del_plan(self):
        ruta = pathlib.Path(self.caso, 'plan.json')
        plan = json.loads(ruta.read_text(encoding='utf-8'))
        plan['fotogramas'], plan['lienzo']['ancho'] = 48, 640  # fuera del sha del documento: solo los lee el runner
        ruta.write_text(json.dumps(plan), encoding='utf-8')
        codigo, recibo, _ = self.correr()
        self.assertEqual((codigo, recibo['estado'], recibo['mp4Runner']['sha256Igual']), (1, 'completed', True))
        self.assertEqual(len(recibo['fallos']), 1, recibo['fallos'])
        self.assertTrue(recibo['fallos'][0].startswith('el MP4 no pasa mp4_check en el runner: '), recibo['fallos'])
        self.assertIn('640', recibo['fallos'][0])
        self.assertIn('48', recibo['fallos'][0])

    def test_un_error_del_cubo_que_no_es_404_es_un_fallo_y_el_recibo_sigue(self):
        original = S3Falso.get_object

        def get_object(**argumentos):
            if argumentos['Key'].endswith('recibo.json'):
                raise ErrorS3('AccessDenied')
            return original(self.s3, **argumentos)
        self.s3.get_object = get_object
        codigo, recibo, _ = self.correr()
        self.assertEqual((codigo, recibo['estado'], recibo['montaje']), (1, None, None))
        self.assertEqual(recibo['fallos'], ['recibo.json del cubo: ErrorS3: An error occurred (AccessDenied) when '
                                            'calling the operation'])
        self.assertEqual((recibo['report'], recibo['invocacion']['statusCode']), (REPORT, 200), 'lo demás sigue')


class Fugas(Base):
    """Lo que tapa el runner aunque la Lambda no tape (mata L1 y L2 de la revisión de I4). correr() ya falla si llega
    a la salida, al resumen o a RECIBO una URL, su firma, su sesión o su clave de acceso."""

    def test_trozos_de_url_sin_https_en_la_respuesta_salen_tapados(self):
        def eco(evento):  # una Lambda que no tapa (una imagen vieja, un camino de error): cubo.limpio no ve esto
            detalle = {}
            for nombre, url in (('get', evento['inputs'][0]['getUrl']), ('cancel', evento['cancelUrl']),
                                ('put', evento['expectedOutputs'][0]['putUrl'])):
                consulta = url.partition('?')[2]
                datos = dict(urllib.parse.parse_qsl(consulta))
                detalle[nombre] = {'consulta': consulta, 'firma': datos['X-Amz-Signature'],
                                   'sesion': datos['X-Amz-Security-Token'],
                                   'clave': datos['X-Amz-Credential'].split('/')[0]}
            return {'ok': False, 'evento': 'montaje', 'estado': 'failed', 'fallos': [f'eco {json.dumps(detalle)}'],
                    'detalle': detalle}, ''
        self.ejecutar = eco  # LambdaMontaje responde con lo que da self.ejecutar
        codigo, recibo, _ = self.correr()
        tapado = dict.fromkeys(('get', 'cancel', 'put'),
                               dict.fromkeys(('consulta', 'firma', 'sesion', 'clave'), caso.tapa.TAPADO))
        self.assertEqual((codigo, recibo['estado'], recibo['montaje']['detalle']), (1, 'failed', tapado))
        self.assertEqual(recibo['montaje']['fallos'], [f'eco {json.dumps(tapado)}'])

    def test_cancelar_tapa_la_url_de_un_error_del_cubo(self):
        def put_object(**_):  # botocore pone en su texto la URL del objeto
            raise EndpointConnectionError(f'Could not connect to the endpoint URL: "https://{cubo.HOST}/{BASE}'
                                          'marcas/cancelar"')
        self.marca.put_object = put_object
        codigo, salida, _ = self.correr(argumentos=('cancelar', 'C0'))
        self.assertEqual((codigo, json.loads(salida)['marca']),
                         (1, 'EndpointConnectionError: Could not connect to the endpoint URL: "<url>"'))


class Cubo(unittest.TestCase):
    CLAVE = 'ejecuciones/5-2/C0/salidas/final.mp4'

    def test_revisar_url(self):
        texto = consulta(3)[0]
        bien = f'https://{cubo.HOST}/{self.CLAVE}?{texto}'
        self.assertEqual(cubo.revisar_url(bien, self.CLAVE), [])
        for malo, motivo in ((bien + '#x', 'con fragmento'),
                             (bien.replace(cubo.HOST, cubo.HOST + ':443'), 'el host no es exactamente el del cubo'),
                             (bien + '&X-Amz-Expires=3600', 'un parámetro repetido'),
                             (bien.replace('AWS4-HMAC-SHA256', 'AWS4-HMAC-SHA1'), 'no es SigV4'),
                             (bien.split('&X-Amz-Signature')[0], 'sin firma de 64 hex'),
                             (None, 'no es una URL')):
            with self.subTest(motivo=motivo):
                motivos = cubo.revisar_url(malo, self.CLAVE)
                self.assertIn(motivo, motivos)
                self.assertNotIn(consulta(3)[1], json.dumps(motivos), 'ningún motivo lleva la firma ni la URL')
                self.assertNotIn('https://', json.dumps(motivos))
        rara = 'ejecuciones/5-2/../C0/x'  # todo casa salvo lo que solo mira el contrato de la Lambda
        self.assertEqual(cubo.revisar_url(f'https://{cubo.HOST}/{rara}?{texto}', rara),
                         ['contrato: url: segmento vacío, «.» o «..» en la ruta'])

    def test_limpio_y_prefijo(self):
        with mock.patch.dict(os.environ, {'AWS_ACCESS_KEY_ID': 'clave-falsa-de-prueba-123'}):
            self.assertEqual(cubo.limpio({'a': ['x https://h/p?q=1 y', 'clave-falsa-de-prueba-123', 3]}),
                             {'a': ['x <url> y', '***', 3]})
        self.assertEqual(cubo.limpio('"https://h/a\\"b"'), '"<url>\\"b"', 'el JSON sigue siendo JSON')
        self.assertEqual(cubo.prefijo('C0', {'GITHUB_RUN_ID': '45618471679', 'GITHUB_RUN_ATTEMPT': '2'}),
                         'ejecuciones/45618471679-2/C0/')
        for malo in ({}, {**RUN, 'GITHUB_RUN_ID': '0'}, {**RUN, 'GITHUB_RUN_ATTEMPT': '1/../x'}):
            with self.subTest(malo=malo), self.assertRaises(ValueError):
                cubo.prefijo('C0', malo)


if __name__ == '__main__':
    unittest.main()
