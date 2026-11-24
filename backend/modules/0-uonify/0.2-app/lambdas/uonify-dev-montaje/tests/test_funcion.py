"""Pruebas de medida/funcion.py («configurar» y «ping» de la Lambda de pruebas) con un cliente falso.

Sin AWS ni boto3: main() recibe el cliente. Comprueban el orden de las llamadas, la vuelta a 3.008 MB si la
memoria pedida falla (con el texto del error en el recibo), la comprobación final del digest, la línea
REPORT, la huella del ping, los datos que no lo deciden, el recibo para el artefacto, el despertar de una
función Inactive y que unos argumentos que no valen no tocan nada.
"""
import base64
import contextlib
import importlib.util
import io
import json
import os
import pathlib
import tempfile
import unittest
from unittest import mock

AQUI = pathlib.Path(__file__).resolve().parent.parent
_spec = importlib.util.spec_from_file_location('funcion_prueba', AQUI / 'medida' / 'funcion.py')
FUNCION = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(FUNCION)
DIGEST = 'sha256:' + 'ab' * 32
IMAGEN = f'277352717693.dkr.ecr.eu-west-1.amazonaws.com/uonify-dev-montaje/motor@{DIGEST}'
REPORT = ('REPORT RequestId: 0f0e\tDuration: 812.33 ms\tBilled Duration: 813 ms\tMemory Size: 3008 MB\t'
          'Max Memory Used: 61 MB\tInit Duration: 402.71 ms')
TOPE = "'MemorySize' value failed to satisfy constraint: Member must have value less than or equal to 3008"
SHA = 'fbcc344b985c4330c63f2e967e2e3c7be160c13b68c3dfd0861932e9949559aa'
# Lo que devuelve el handler sin el filtro del hijo (la incógnita del paso 7): el ping sale bien igual.
PING_BIEN = {'ok': True, 'evento': 'ping', 'binarySha256': SHA, 'binaryShaMatches': True, 'cpuPart': ['0xd0c'],
             'cpus': 2, 'memoryMb': 3008, 'glibc': 'glibc 2.41', 'filmcraftVersion': None, 'filmcraftExit': 97,
             'filmcraftError': 'sin filtro: prctl errno 22', 'childNoNetwork': False}
CARGA = json.dumps(PING_BIEN).encode()


class Espera:
    def __init__(self, lam, nombre):
        self.lam, self.nombre = lam, nombre

    def wait(self, FunctionName, WaiterConfig):
        self.lam.llamadas.append(('espera', self.nombre))
        if self.lam.estado == 'Pending':
            self.lam.estado = 'Active'


class LambdaFalsa:
    def __init__(self, tope=None, estado='Active', carga=CARGA, error_funcion=None, resuelta=None):
        self.llamadas, self.tope, self.estado, self.carga = [], tope, estado, carga
        self.error_funcion, self.resuelta = error_funcion, resuelta
        self.memoria, self.timeout, self.tmp, self.imagen = 3008, 900, 2048, None

    def update_function_code(self, FunctionName, ImageUri):
        self.llamadas.append(('codigo', ImageUri))
        self.imagen = ImageUri

    def update_function_configuration(self, FunctionName, MemorySize, Timeout, EphemeralStorage):
        self.llamadas.append(('config', MemorySize, Timeout, EphemeralStorage['Size']))
        if self.tope and MemorySize > self.tope:
            raise ValueError(TOPE)
        self.memoria, self.timeout, self.tmp = MemorySize, Timeout, EphemeralStorage['Size']

    def get_waiter(self, nombre):
        return Espera(self, nombre)

    def get_function(self, FunctionName):
        conf = {'MemorySize': self.memoria, 'Timeout': self.timeout, 'EphemeralStorage': {'Size': self.tmp},
                'Architectures': ['arm64'], 'PackageType': 'Image', 'State': 'Active', 'LastUpdateStatus': 'Successful'}
        return {'Configuration': conf, 'Code': {'ResolvedImageUri': self.resuelta or self.imagen}}

    def get_function_configuration(self, FunctionName):
        return {'State': self.estado}

    def invoke(self, FunctionName, Payload, InvocationType='RequestResponse', LogType='None'):
        self.llamadas.append(('invoca', LogType, json.loads(Payload)))
        if self.estado == 'Inactive':
            self.estado = 'Pending'
            raise RuntimeError('ResourceConflictException: la función está Inactive')
        cola = base64.b64encode(f'START RequestId: 0f0e\nEND RequestId: 0f0e\n{REPORT}\t\n'.encode()).decode()
        respuesta = {'StatusCode': 200, 'Payload': io.BytesIO(self.carga), 'LogResult': cola}
        if self.error_funcion:
            respuesta['FunctionError'] = self.error_funcion
        return respuesta


class Funcion(unittest.TestCase):
    def correr(self, *argumentos, lam=None):
        with tempfile.TemporaryDirectory() as carpeta:
            resumen = pathlib.Path(carpeta) / 'resumen.md'
            archivo = pathlib.Path(carpeta) / 'medida' / 'recibo.json'
            salida = io.StringIO()
            with mock.patch.dict(os.environ, {'GITHUB_STEP_SUMMARY': str(resumen), 'RECIBO': str(archivo)}), \
                    contextlib.redirect_stdout(salida), contextlib.redirect_stderr(io.StringIO()):
                codigo = FUNCION.main(['funcion.py', *argumentos], lam)
            texto = resumen.read_text(encoding='utf-8') if resumen.exists() else ''
            recibo = json.loads(salida.getvalue()) if salida.getvalue() else None
            if recibo is not None:  # el artefacto del run lleva el mismo recibo que el log
                self.assertEqual(json.loads(archivo.read_text(encoding='utf-8')), recibo)
            else:
                self.assertFalse(archivo.exists())
        return codigo, recibo, texto

    def test_huella_coherente_con_el_handler(self):
        self.assertEqual(FUNCION.SHA256_BINARIO, SHA)
        self.assertIn(f"SHA256_BINARIO = '{SHA}'\n", (AQUI / 'handler.py').read_text(encoding='utf-8'))

    def test_configurar(self):
        lam = LambdaFalsa()
        codigo, recibo, resumen = self.correr('configurar', DIGEST, '10240', lam=lam)
        self.assertEqual(codigo, 0, recibo)
        self.assertEqual(lam.llamadas, [('codigo', IMAGEN), ('espera', 'function_updated_v2'),
                                        ('config', 10240, 1800, 10240), ('espera', 'function_updated_v2')])
        self.assertEqual((recibo['errorMemoria'], recibo['funcion']['MemorySize']), (None, 10240))
        self.assertIn('Memoria pedida: 10240 MB', resumen)

    def test_configurar_con_tope_de_memoria_deja_3008(self):
        lam = LambdaFalsa(tope=3008)
        codigo, recibo, resumen = self.correr('configurar', DIGEST, '10240', lam=lam)
        self.assertEqual(codigo, 0, recibo)
        self.assertIn(('config', 3008, 1800, 10240), lam.llamadas)
        self.assertIn('less than or equal to 3008', recibo['errorMemoria'])
        self.assertEqual((recibo['funcion']['MemorySize'], recibo['funcion']['Timeout']), (3008, 1800))
        self.assertIn('less than or equal to 3008', resumen)

    def test_configurar_con_otro_error_no_cambia_la_memoria(self):
        lam = LambdaFalsa()
        lam.update_function_configuration = mock.Mock(side_effect=RuntimeError('ThrottlingException: Rate exceeded'))
        codigo, recibo, _ = self.correr('configurar', DIGEST, '10240', lam=lam)
        self.assertEqual(codigo, 1)
        self.assertEqual(recibo['fallos'], ['RuntimeError: ThrottlingException: Rate exceeded'])
        self.assertEqual(lam.update_function_configuration.call_count, 1, 'sin volver a 3008')

    def test_configurar_exige_el_digest(self):
        lam = LambdaFalsa(resuelta=IMAGEN.replace('ab', 'cd'))
        codigo, recibo, _ = self.correr('configurar', DIGEST, '4096', lam=lam)
        self.assertEqual(codigo, 1)
        self.assertIn('la función no corre ese digest', recibo['fallos'])

    def test_argumentos_que_no_valen_no_tocan_nada(self):
        lam = LambdaFalsa()
        malos = ((), ('ping', 'x'), ('configurar', DIGEST), ('configurar', 'sha256:' + 'AB' * 32, '4096'),
                 ('configurar', DIGEST, '2048'), ('configurar', DIGEST, '10241'), ('configurar', DIGEST, '4096.0'),
                 ('configurar', DIGEST, '04096 '), ('borrar',))
        for argumentos in malos:
            with self.subTest(argumentos=argumentos):
                self.assertEqual(self.correr(*argumentos, lam=lam), (2, None, ''))
        self.assertEqual(lam.llamadas, [])

    def test_ping(self):
        lam = LambdaFalsa()
        codigo, recibo, resumen = self.correr('ping', lam=lam)
        self.assertEqual(codigo, 0, recibo)
        self.assertEqual(lam.llamadas, [('invoca', 'Tail', {'evento': 'ping'})])
        self.assertEqual((recibo['statusCode'], recibo['report']), (200, REPORT))
        self.assertIn(f'- REPORT: `{REPORT}`', resumen)
        self.assertIn("CPU part ['0xd0c'], 2 CPU, 3008 MB, glibc 2.41; filmcraft-cli --version: "
                      '`sin filtro: prctl errno 22`; hijo sin red (seccomp): no', resumen)

    def test_ping_con_otra_huella_falla(self):
        for cambio in ({'binarySha256': '0' * 64}, {'binaryShaMatches': False}, {'binaryShaMatches': None}):
            with self.subTest(cambio=cambio):
                carga = json.dumps({**PING_BIEN, **cambio}).encode()
                codigo, recibo, _ = self.correr('ping', lam=LambdaFalsa(carga=carga))
                self.assertEqual(codigo, 1)
                self.assertIn('huella fbcc344b', recibo['fallos'][0])

    def test_configurar_con_error_de_ecr_deja_la_nota(self):
        lam = LambdaFalsa()
        lam.update_function_code = mock.Mock(side_effect=RuntimeError(
            'AccessDeniedException: Lambda does not have permission to access the ECR image.'))
        codigo, recibo, resumen = self.correr('configurar', DIGEST, '10240', lam=lam)
        self.assertEqual(codigo, 1)
        self.assertEqual(recibo['nota'], FUNCION.NOTA_ECR)
        self.assertIn('- Nota: Si Lambda no puede leer la imagen', resumen)

    def test_ping_despierta_una_funcion_inactive(self):
        lam = LambdaFalsa(estado='Inactive')
        codigo, recibo, _ = self.correr('ping', lam=lam)
        self.assertEqual(codigo, 0, recibo)
        self.assertEqual(recibo['despertar'], 'RuntimeError')
        self.assertEqual([x[:2] for x in lam.llamadas],
                         [('invoca', 'None'), ('espera', 'function_active_v2'), ('invoca', 'Tail')])

    def test_ping_con_error_de_la_funcion(self):
        lam = LambdaFalsa(carga=b'{"errorMessage": "HUELLA DISTINTA", "errorType": "RuntimeError"}',
                          error_funcion='Unhandled')
        codigo, recibo, resumen = self.correr('ping', lam=lam)
        self.assertEqual(codigo, 1)
        self.assertEqual(recibo['functionError'], 'Unhandled')
        self.assertIn('HUELLA DISTINTA', resumen)

    def test_ping_que_no_sale_bien(self):
        codigo, recibo, _ = self.correr('ping', lam=LambdaFalsa(carga=b'{"ok": false, "error": "esquema"}'))
        self.assertEqual(codigo, 1)
        self.assertEqual(recibo['respuesta'], {'ok': False, 'error': 'esquema'})

    def test_error_de_aws_queda_en_el_recibo(self):
        lam = LambdaFalsa()
        lam.update_function_code = mock.Mock(side_effect=PermissionError('AccessDeniedException: no autorizado'))
        codigo, recibo, resumen = self.correr('configurar', DIGEST, '3008', lam=lam)
        self.assertEqual(codigo, 1)
        self.assertEqual(recibo['fallos'], ['PermissionError: AccessDeniedException: no autorizado'])
        self.assertIn('Falla: PermissionError', resumen)


if __name__ == '__main__':
    unittest.main()
