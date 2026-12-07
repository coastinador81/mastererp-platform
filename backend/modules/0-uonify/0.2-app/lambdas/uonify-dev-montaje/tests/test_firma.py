"""Las URL firmadas de medida/cubo.py con botocore de verdad y credenciales falsas (F2, paso 9, I4), sin AWS ni red.

Corre en el job pruebas del PR, en un venv con medida/requirements.txt (boto3 y botocore fijados por hash, ruedas
py3-none-any que valen en arm64). En el discover del sistema, sin ese botocore, se salta. Las credenciales son
falsas y no casan con los patrones de secreto de ci/comprobaciones.py. Firmar es local: botocore no llama a nada,
y la prueba no le deja leer ~/.aws ni el IMDS. Para GET y PUT: el host del cubo (estilo virtual sobre
s3.eu-west-1), la ruta de la clave, SigV4 de eu-west-1 y s3, X-Amz-SignedHeaders = host, ningún parámetro de
checksum y 3.600 s; cubo.revisar_url, contrato.partes_url y el transporte de la Lambda la admiten; y la firma
casa con una SigV4 calculada aparte (hmac y hashlib) con la clave falsa: botocore firma solo el host y
UNSIGNED-PAYLOAD. El evento C0 con esas URL cumple el contrato. Lo que no valdría (estilo de ruta,
ChecksumAlgorithm, ContentType, la región global o SigV2) lo rechaza revisar_url.
También el cliente de Lambda de funcion.cliente(), con el que caso.py invoca el montaje. Un manejador de
before-send hace de Lambda y un seguro en URLLib3Session.send impide la red. Ante un corte, un 5xx o un 429, la
petición sale una sola vez: un reintento repetiría el montaje y su gasto. Un cliente de control con 2 intentos sí
la repite, así que la prueba vale. Y el read timeout es mayor que el Timeout de la función, con keepalive.
"""
import hashlib
import hmac
import importlib.util
import os
import re
import shutil
import sys
import tempfile
import unittest
import urllib.parse
from unittest import mock

from apoyo import AQUI

import contrato
import transporte

if str(AQUI / 'medida') not in sys.path:
    sys.path.insert(0, str(AQUI / 'medida'))
import caso  # noqa: E402
import cubo  # noqa: E402
import documento  # noqa: E402
import funcion  # noqa: E402

try:
    import boto3
    import botocore.exceptions
    import botocore.httpsession
    import botocore.session
    from botocore.awsrequest import AWSResponse
    from botocore.config import Config
    VERSION = botocore.__version__
except ImportError:
    VERSION = None
FIJADA = re.search(r'^botocore==([0-9.]+) ', (AQUI / 'medida' / 'requirements.txt').read_text(encoding='utf-8'),
                   re.M).group(1)
ACCESO, PRIVADA, SESION = 'CLAVEFALSADEPRUEBA01', 'falsa/de+prueba=0123456789abcdefghij', 'SesionFalsa' + 'q' * 40
AISLADO = {'AWS_CONFIG_FILE': os.devnull, 'AWS_SHARED_CREDENTIALS_FILE': os.devnull,
           'AWS_EC2_METADATA_DISABLED': 'true'}
CLAVE = 'ejecuciones/45618471679-1/C0/salidas/final.mp4'


def firma_aparte(url, metodo):
    """La SigV4 de una URL prefirmada de S3, sin botocore: solo la cabecera host y UNSIGNED-PAYLOAD."""
    partes = urllib.parse.urlsplit(url)
    pares = urllib.parse.parse_qsl(partes.query, keep_blank_values=True)
    datos = dict(pares)
    alcance = datos['X-Amz-Credential'].split('/', 1)[1]
    consulta = '&'.join(f'{urllib.parse.quote(k, safe="-_.~")}={urllib.parse.quote(v, safe="-_.~")}'
                        for k, v in sorted(pares) if k != 'X-Amz-Signature')
    peticion = '\n'.join((metodo, partes.path, consulta, f'host:{partes.netloc}\n', 'host', 'UNSIGNED-PAYLOAD'))
    resumen = hashlib.sha256(peticion.encode()).hexdigest()
    texto = '\n'.join(('AWS4-HMAC-SHA256', datos['X-Amz-Date'], alcance, resumen))
    llave = ('AWS4' + PRIVADA).encode()
    for parte in alcance.split('/'):
        llave = hmac.new(llave, parte.encode(), hashlib.sha256).digest()
    return hmac.new(llave, texto.encode(), hashlib.sha256).hexdigest()


@unittest.skipUnless(VERSION == FIJADA, f'sin botocore {FIJADA}: corre en el venv de medida/requirements.txt')
class Firma(unittest.TestCase):
    def setUp(self):
        aislado = mock.patch.dict(os.environ, AISLADO)
        aislado.start()
        self.addCleanup(aislado.stop)
        for nombre in [x for x in os.environ if x.startswith('AWS_') and x not in AISLADO]:
            del os.environ[nombre]  # patch.dict lo devuelve todo al acabar
        base = botocore.session.get_session()
        base.set_credentials(ACCESO, PRIVADA, SESION)  # en posición: falsas, solo para firmar en local
        self.sesion = boto3.session.Session(botocore_session=base)
        self.s3 = cubo.cliente_s3(self.sesion)

    def test_get_y_put_como_los_acepta_la_lambda(self):
        for metodo in ('get', 'put'):
            with self.subTest(metodo=metodo):
                url = cubo.firmar(self.s3, CLAVE, metodo)
                partes = urllib.parse.urlsplit(url)
                datos = dict(urllib.parse.parse_qsl(partes.query))
                self.assertEqual(cubo.revisar_url(url, CLAVE), [])
                self.assertEqual((partes.scheme, partes.netloc, partes.path), ('https', cubo.HOST, '/' + CLAVE))
                self.assertEqual(contrato.partes_url(url), (cubo.HOST, f'/{CLAVE}?{partes.query}'))
                self.assertEqual(transporte._partes(url, 'GET'), (cubo.HOST, f'/{CLAVE}?{partes.query}'))
                self.assertEqual((datos['X-Amz-SignedHeaders'], datos['X-Amz-Expires'], datos['X-Amz-Algorithm']),
                                 ('host', '3600', 'AWS4-HMAC-SHA256'))
                self.assertRegex(datos['X-Amz-Credential'], rf'^{ACCESO}/[0-9]{{8}}/eu-west-1/s3/aws4_request$')
                self.assertEqual(datos['X-Amz-Security-Token'], SESION)
                self.assertFalse([x for x in datos if 'checksum' in x.lower()])
                self.assertEqual(datos['X-Amz-Signature'], firma_aparte(url, metodo.upper()))

    def test_el_evento_c0_con_url_de_verdad_cumple_el_contrato(self):
        carpeta = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, carpeta, True)
        plan, base = documento.preparar('C0', carpeta), 'ejecuciones/45618471679-1/C0/'
        urls, malas = caso.firmar_caso(self.s3, plan, base)
        self.assertEqual(malas, [])
        self.assertEqual(len(set(urls.values())), 6, 'dos entradas, tres salidas y la marca')
        evento = caso.evento(plan, urls, base)
        self.assertIs(contrato.validar(evento), evento)
        for entrada in evento['inputs']:
            self.assertEqual(firma_aparte(entrada['getUrl'], 'GET'),
                             dict(urllib.parse.parse_qsl(entrada['getUrl'].split('?')[1]))['X-Amz-Signature'])

    def test_lo_que_no_valdria_lo_rechaza_revisar_url(self):
        def cliente(**ajustes):
            region = ajustes.pop('region', 'eu-west-1')
            extremo = ajustes.pop('extremo', cubo.ENDPOINT)
            return self.sesion.client('s3', endpoint_url=extremo, config=Config(region_name=region, **ajustes))
        casos = (
            ('estilo de ruta', cliente(signature_version='s3v4', s3={'addressing_style': 'path'}), {},
             'el host no es exactamente el del cubo'),
            ('ChecksumAlgorithm', self.s3, {'ChecksumAlgorithm': 'CRC32'}, 'X-Amz-SignedHeaders no es host'),
            ('ContentType', self.s3, {'ContentType': 'video/mp4'}, 'X-Amz-SignedHeaders no es host'),
            ('región global', cliente(signature_version='s3v4', region='us-east-1', extremo=None), {},
             'no es de eu-west-1 y s3'),
            ('SigV2', cliente(signature_version='s3', s3={'addressing_style': 'virtual'}), {}, 'no es SigV4'),
        )
        for nombre, s3, extra, motivo in casos:
            with self.subTest(nombre=nombre):
                url = s3.generate_presigned_url('put_object', Params={'Bucket': cubo.CUBO, 'Key': CLAVE, **extra},
                                                ExpiresIn=cubo.CADUCIDAD)
                self.assertIn(motivo, cubo.revisar_url(url, CLAVE))


class Cuerpo:
    """El cuerpo de una respuesta HTTP falsa: AWSResponse lo lee con stream()."""

    def __init__(self, datos):
        self.datos = datos

    def stream(self, **_):
        yield self.datos


@unittest.skipUnless(VERSION == FIJADA, f'sin botocore {FIJADA}: corre en el venv de medida/requirements.txt')
class ClienteLambda(unittest.TestCase):
    """funcion.cliente(), el de la invocación del caso: nada se repite solo (mata K1, K2 y K3 de la revisión de I4)."""

    def setUp(self):
        local = {**AISLADO, 'AWS_ENDPOINT_URL_LAMBDA': 'https://127.0.0.1:9'}  # si algo saliera, no llega a nada
        entorno = mock.patch.dict(os.environ, local)
        entorno.start()
        self.addCleanup(entorno.stop)
        for nombre in [x for x in os.environ if x.startswith('AWS_') and x not in local]:
            del os.environ[nombre]  # patch.dict lo devuelve todo al acabar
        seguro = mock.patch.object(botocore.httpsession.URLLib3Session, 'send',
                                   side_effect=AssertionError('la prueba no sale a la red'))
        seguro.start()
        self.addCleanup(seguro.stop)
        base = botocore.session.get_session()
        base.set_credentials(ACCESO, PRIVADA, SESION)  # falsas, como en Firma
        sesion = boto3.session.Session(botocore_session=base)
        with mock.patch.object(boto3, 'DEFAULT_SESSION', sesion):
            self.lam = cubo.clientes()['lam']  # el que usa caso.py; boto3.client() toma aquí la sesión de las falsas
        self.control = sesion.client('lambda', config=Config(region_name=funcion.REGION,
                                                             retries={'total_max_attempts': 2, 'mode': 'standard'}))

    def intentos(self, lam, fallar):
        """Las veces que sale la petición de Invoke de lam si cada una acaba como fallar(petición)."""
        vistas = []

        def antes(request, **_):
            tipo = request.headers.get('X-Amz-Invocation-Type')  # botocore la deja en bytes
            vistas.append(tipo.decode() if isinstance(tipo, bytes) else tipo)
            return fallar(request)
        lam.meta.events.register_first('before-send.lambda.Invoke', antes)
        try:
            with self.assertRaises((botocore.exceptions.ClientError, botocore.exceptions.HTTPClientError)):
                lam.invoke(FunctionName=funcion.FUNCION, InvocationType='RequestResponse', LogType='Tail',
                           Payload=b'{}')
        finally:
            lam.meta.events.unregister('before-send.lambda.Invoke', antes)
        return vistas

    def test_un_solo_intento_ante_un_corte_un_5xx_o_un_429(self):
        def corte(peticion):
            raise botocore.exceptions.ReadTimeoutError(endpoint_url=peticion.url, error='plazo')

        def cerrada(peticion):
            raise botocore.exceptions.ConnectionClosedError(endpoint_url=peticion.url)

        def error(codigo, tipo):
            return lambda peticion: AWSResponse(peticion.url, codigo, {'x-amzn-errortype': tipo}, Cuerpo(b'{}'))
        fallos = {'ReadTimeoutError': corte, 'ConnectionClosedError': cerrada, '500': error(500, 'ServiceException'),
                  '503': error(503, 'ServiceException'), '429': error(429, 'TooManyRequestsException')}
        for nombre, fallar in fallos.items():
            with self.subTest(fallo=nombre):
                self.assertEqual(len(self.intentos(self.control, fallar)), 2, 'botocore lo repetiría si pudiera')
                self.assertEqual(self.intentos(self.lam, fallar), ['RequestResponse'], 'sale una vez: no se repite')

    def test_read_timeout_mayor_que_el_timeout_y_keepalive(self):
        config = self.lam.meta.config
        self.assertGreater(config.read_timeout, funcion.TIMEOUT)
        self.assertIs(config.tcp_keepalive, True)
        self.assertEqual(self.lam.meta.region_name, funcion.REGION)


class Credenciales(unittest.TestCase):
    def test_las_falsas_no_casan_con_los_patrones_de_secreto(self):
        spec = importlib.util.spec_from_file_location('comprobaciones', AQUI.parents[1] / 'ci' / 'comprobaciones.py')
        comprobaciones = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(comprobaciones)
        for valor in (ACCESO, PRIVADA, SESION, (AQUI / 'tests' / 'test_firma.py').read_text(encoding='utf-8')):
            self.assertIsNone(comprobaciones.SECRETO.search(valor))


if __name__ == '__main__':
    unittest.main()
