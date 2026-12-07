"""Pruebas de medida/funcion.py («configurar», «ping» y «humo» de la Lambda de pruebas) con un cliente falso.

Sin AWS ni boto3: main() recibe el cliente. Comprueban el orden de las llamadas, la vuelta a 3.008 MB si la
memoria pedida falla (con el texto del error en el recibo), la comprobación final del digest, la línea
REPORT (la última que casa entera y trae el RequestId de la invocación: una línea REPORT falsa del hijo, con un
valor, antes o después de la de Lambda, no llega al recibo; si ninguna casa, vacía y con un aviso que no es un
fallo), la huella del ping, los datos que no lo deciden, el recibo para el artefacto, el despertar de una
función Inactive, que unos argumentos que no valen no tocan nada y la puerta de red: ni ping ni humo sin VPC,
sin subredes, con IPv6 de doble pila, sin State Active o sin LastUpdateStatus Successful, y «configurar» sin
cambios. También que una respuesta por la vía red-privada sin childNoNetwork true es un fallo aunque traiga ok
y que las credenciales del rol frente al hijo quedan en una línea del resumen.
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

import apoyo

AQUI = pathlib.Path(__file__).resolve().parent.parent
_spec = importlib.util.spec_from_file_location('funcion_prueba', AQUI / 'medida' / 'funcion.py')
FUNCION = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(FUNCION)
DIGEST = 'sha256:' + 'ab' * 32
IMAGEN = f'277352717693.dkr.ecr.eu-west-1.amazonaws.com/uonify-dev-montaje/motor@{DIGEST}'
# La invocación: su RequestId (el de la respuesta de Invoke) y su línea REPORT, con el formato de la del 25-11.
PETICION, OTRA = '0f0e0d0c-0b0a-4908-8706-050403020100', '0f0e0d0c-0b0a-4908-8706-0504030201ff'
REPORT = (f'REPORT RequestId: {PETICION}\tDuration: 812.33 ms\tBilled Duration: 813 ms\tMemory Size: 3008 MB\t'
          'Max Memory Used: 61 MB\tInit Duration: 402.71 ms')
VALOR = 'clave/falsa+de=prueba-0123456789abcdef'  # lo que un hijo hostil querría sacar en una línea REPORT
TOPE = "'MemorySize' value failed to satisfy constraint: Member must have value less than or equal to 3008"
SHA = 'fbcc344b985c4330c63f2e967e2e3c7be160c13b68c3dfd0861932e9949559aa'
# Respuestas del handler en la VPC sin salida (vía red-privada): la sonda no sale por TCP ni resuelve nombres.
RED = {'tcp': 'plazo', 'tcp6': 'errno 101', 'dns': 'falla -2', 'dnsCrudo': {'169.254.169.253 udp': 'nxdomain'},
       'dnsResuelve': False, 'ms': 3100}
CREDENCIALES = {'prctlDumpable': 'puesto', 'environPadre': 'errno 13', 'environPid1': 'errno 13', 'clavesAwsPid1': [],
                'aislamientoCredenciales': 'cerrado'}
PING_BIEN = {'ok': True, 'evento': 'ping', 'binarySha256': SHA, 'binaryShaMatches': True, 'cpuPart': ['0xd0c'],
             'cpus': 2, 'memoryMb': 3008, 'glibc': 'glibc 2.41', 'filmcraftVersion': 'filmcraft-cli 0.9.0',
             'filmcraftExit': 0, 'filmcraftError': None, 'aislamientoRed': 'red-privada', 'childNoNetwork': True,
             'redHijo': RED, 'credenciales': CREDENCIALES}
CARGA = json.dumps(PING_BIEN).encode()
HUMO_BIEN = {'ok': True, 'evento': 'humo', 'binarySha256': SHA, 'binaryShaMatches': True, 'fallos': [],
             'aislamientoRed': 'red-privada', 'fases': {'montar': 400, 'exportar': 2100, 'total': 3500},
             'mp4': {'ok': True, 'video': {'codec': 'avc1', 'ancho': 1280, 'alto': 720, 'muestras': 96,
                                          'segundos': 4.0}},
             'hijo': {'salidas': [0, 0], 'rssPicoBytes': 300 << 20, 'hilosPico': 9}, 'tmp': {'bytesPico': 2 << 20},
             'cpuPart': ['0xd0c'], 'childNoNetwork': True, 'redHijo': RED, 'credenciales': CREDENCIALES}
# Lo que daría una imagen vieja (ok con el hijo con red) o un DNS sin filtrar.
CON_RED = {'tcp': 'plazo', 'tcp6': 'errno 101', 'dns': 'resuelve', 'dnsResuelve': True}
VPC = {'SubnetIds': ['subnet-0a1b2c3d4e5f60718', 'subnet-0f1e2d3c4b5a69788'], 'SecurityGroupIds': ['sg-0a1b2c3d'],
       'VpcId': 'vpc-0a1b2c3d4e5f60718', 'Ipv6AllowedForDualStack': False}
SIN_VPC = {'SubnetIds': [], 'SecurityGroupIds': [], 'VpcId': ''}
SIN_RED = 'la función no está en la red privada sin salida: no se lanza'
# Lo que hace «configurar», con la lectura final de GetFunction; nunca invoca.
CONFIGURAR = [('codigo', IMAGEN), ('espera', 'function_updated_v2'), ('config', 10240, 1800, 10240),
              ('espera', 'function_updated_v2'), ('lee',)]


class Espera:
    def __init__(self, lam, nombre):
        self.lam, self.nombre = lam, nombre

    def wait(self, FunctionName, WaiterConfig):
        self.lam.llamadas.append(('espera', self.nombre))
        if self.lam.estado == 'Pending':
            self.lam.estado = 'Active'


class LambdaFalsa:
    """Por defecto, la función ya está en la VPC, Active y con su última actualización en Successful."""
    def __init__(self, tope=None, estado='Active', carga=CARGA, error_funcion=None, resuelta=None, vpc=VPC,
                 ultima='Successful', extra=None, cola=None, meta=None):
        self.llamadas, self.tope, self.estado, self.carga = [], tope, estado, carga
        self.error_funcion, self.resuelta, self.vpc, self.ultima = error_funcion, resuelta, vpc, ultima
        self.extra = extra or {}
        # La cola del log (LogResult) y ResponseMetadata, como los da boto3 (RequestId y la cabecera en minúsculas).
        self.cola = f'START RequestId: {PETICION} Version: $LATEST\nEND RequestId: {PETICION}\n{REPORT}\t\n' \
            if cola is None else cola
        self.meta = {'RequestId': PETICION, 'HTTPStatusCode': 200, 'HTTPHeaders': {'x-amzn-requestid': PETICION}} \
            if meta is None else meta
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
        self.llamadas.append(('lee',))
        conf = {'MemorySize': self.memoria, 'Timeout': self.timeout, 'EphemeralStorage': {'Size': self.tmp},
                'Architectures': ['arm64'], 'PackageType': 'Image', 'State': self.estado,
                'LastUpdateStatus': self.ultima, **self.extra}
        if self.vpc is not None:
            conf['VpcConfig'] = self.vpc
        return {'Configuration': conf, 'Code': {'ResolvedImageUri': self.resuelta or self.imagen}}

    def get_function_configuration(self, FunctionName):
        return {'State': self.estado}

    def invoke(self, FunctionName, Payload, InvocationType='RequestResponse', LogType='None'):
        self.llamadas.append(('invoca', LogType, json.loads(Payload)))
        if self.estado == 'Inactive':
            self.estado = 'Pending'
            raise RuntimeError('ResourceConflictException: la función está Inactive')
        respuesta = {'StatusCode': 200, 'Payload': io.BytesIO(self.carga), 'ResponseMetadata': self.meta,
                     'LogResult': base64.b64encode(self.cola.encode()).decode()}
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
        self.assertEqual(lam.llamadas, CONFIGURAR)
        self.assertEqual((recibo['errorMemoria'], recibo['funcion']['MemorySize']), (None, 10240))
        self.assertIn('Memoria pedida: 10240 MB', resumen)

    def test_configurar_no_mira_la_red(self):  # no lanza FilmCraft: sin VPC, Pending o Failed, hace lo mismo
        for cambios in ({'vpc': None}, {'vpc': SIN_VPC}, {'estado': 'Pending'}, {'estado': 'Failed'}):
            with self.subTest(cambios=cambios):
                lam = LambdaFalsa(**cambios)
                codigo, recibo, resumen = self.correr('configurar', DIGEST, '10240', lam=lam)
                self.assertEqual((codigo, recibo['fallos']), (0, []))
                self.assertEqual(lam.llamadas, CONFIGURAR)
                self.assertNotIn('red', recibo)
                self.assertNotIn('Red de la función', resumen)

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
        malos = ((), ('ping', 'x'), ('humo', 'x'), ('HUMO',), ('configurar', DIGEST),
                 ('configurar', 'sha256:' + 'AB' * 32, '4096'), ('configurar', DIGEST, '2048'),
                 ('configurar', DIGEST, '10241'), ('configurar', DIGEST, '4096.0'), ('configurar', DIGEST, '04096 '),
                 ('borrar',))
        for argumentos in malos:
            with self.subTest(argumentos=argumentos):
                self.assertEqual(self.correr(*argumentos, lam=lam), (2, None, ''))
        self.assertEqual(lam.llamadas, [])

    def test_ping(self):
        lam = LambdaFalsa(resuelta=IMAGEN)
        codigo, recibo, resumen = self.correr('ping', lam=lam)
        self.assertEqual(codigo, 0, recibo)
        self.assertEqual(lam.llamadas, [('lee',), ('invoca', 'Tail', {'evento': 'ping'})])
        self.assertEqual((recibo['statusCode'], recibo['report'], recibo['imagen']), (200, REPORT, IMAGEN))
        self.assertIn(f'- REPORT: `{REPORT}`', resumen)
        self.assertIn(f'- Imagen que corre la función: `{IMAGEN}`', resumen)
        self.assertIn("CPU part ['0xd0c'], 2 CPU, 3008 MB, glibc 2.41; filmcraft-cli --version: "
                      '`filmcraft-cli 0.9.0`; aislamiento del hijo: red-privada; hijo sin red: sí '
                      f'({RED})', resumen)
        self.assertIn('- Credenciales del rol frente al hijo (en F2 no frenan; en F3 bloquearán): **cerrado**; '
                      'PR_SET_DUMPABLE puesto, environ del padre errno 13, /proc/1/environ errno 13 con claves AWS_ '
                      'ninguna\n', resumen)

    def test_humo(self):
        lam = LambdaFalsa(carga=json.dumps(HUMO_BIEN).encode())
        codigo, recibo, resumen = self.correr('humo', lam=lam)
        self.assertEqual(codigo, 0, recibo)
        self.assertEqual(lam.llamadas, [('lee',), ('invoca', 'Tail', {'evento': 'humo'})])
        self.assertIn(f'- REPORT: `{REPORT}`', resumen)
        self.assertIn('- Humo: MP4 avc1 1280×720, 96 muestras y 4.0 s; aislamiento red-privada; fases en ms ', resumen)
        self.assertIn(f'RSS pico del hijo {300 << 20} bytes y 9 hilos; /tmp {2 << 20} bytes', resumen)
        self.assertIn(f'hijo sin red: sí ({RED})', resumen)
        self.assertIn('- Credenciales del rol frente al hijo (en F2 no frenan; en F3 bloquearán): **cerrado**', resumen)

    def test_la_linea_report_real_casa_entera(self):  # la del ping del 25-11 (run 45524766594), en frío y en caliente
        real = ('REPORT RequestId: 3755a9e3-3500-4273-9f9c-004afe57a274\tDuration: 3244.32 ms\tBilled Duration: 4180 '
                'ms\tMemory Size: 3008 MB\tMax Memory Used: 108 MB\tInit Duration: 935.21 ms')
        caliente = real.rsplit('\tInit Duration', 1)[0]
        for linea in (real, caliente):
            self.assertEqual(FUNCION.linea_report(f'{linea}\t\n', '3755a9e3-3500-4273-9f9c-004afe57a274'), linea)

    def test_un_report_falso_del_hijo_no_llega_al_recibo(self):  # el hijo puede escribir en la salida del handler
        cola = '\n'.join((f'START RequestId: {PETICION} Version: $LATEST',
                          REPORT.replace('812.33', '1.00'),  # casa entera, pero la de Lambda va después
                          f'REPORT RequestId: {PETICION}\t{VALOR}',  # falsa, con un valor, antes de la verdadera
                          f'END RequestId: {PETICION}', REPORT + '\t',  # la de Lambda
                          f'{REPORT}\t{VALOR}',  # falsa, con un valor, después: empieza igual pero no casa entera
                          REPORT.replace('Used: 61', f'Used: {VALOR}'),  # falsa, con el valor en vez de un número
                          REPORT.replace(PETICION, OTRA) + '\t', ''))  # casa entera, pero es de otra invocación
        for accion, carga in (('ping', CARGA), ('humo', json.dumps(HUMO_BIEN).encode())):
            with self.subTest(accion=accion):
                codigo, recibo, resumen = self.correr(accion, lam=LambdaFalsa(carga=carga, cola=cola))
                self.assertEqual((codigo, recibo['fallos'], recibo['report']), (0, [], REPORT))
                self.assertNotIn('aviso', recibo)
                self.assertIn(f'- REPORT: `{REPORT}`', resumen)
                self.assertNotIn(VALOR, resumen, 'ni en el resumen ni en el recibo (va dentro, como en el artefacto)')
        for meta in ({'RequestId': PETICION}, {'HTTPHeaders': {'x-amzn-requestid': PETICION}}):  # vale uno u otro
            with self.subTest(meta=meta):
                self.assertEqual(self.correr('ping', lam=LambdaFalsa(cola=cola, meta=meta))[1]['report'], REPORT)

    def test_sin_report_de_esta_invocacion_queda_vacio_con_un_aviso(self):  # un aviso, no un fallo
        casos = ((f'REPORT RequestId: {PETICION}\t{VALOR}\n{REPORT}\t{VALOR}\n', None, PETICION),  # ninguna entera
                 (REPORT.replace(PETICION, OTRA) + '\t\n', None, PETICION),  # entera, pero de otra invocación
                 (None, {'HTTPStatusCode': 200}, None))  # la respuesta de Invoke no trae el RequestId
        for cola, meta, peticion in casos:
            with self.subTest(peticion=peticion, cola=cola):
                codigo, recibo, resumen = self.correr('ping', lam=LambdaFalsa(cola=cola, meta=meta))
                self.assertEqual((codigo, recibo['fallos'], recibo['report']), (0, [], ''))
                aviso = (f'ninguna línea REPORT de la cola casa entera con el formato de Lambda y el RequestId '
                         f'{peticion} de esta invocación: report vacío')
                self.assertEqual(recibo['aviso'], aviso)
                self.assertIn(f'- Aviso: {aviso}\n', resumen)
                self.assertIn('- REPORT: `vacío`\n', resumen)
                self.assertNotIn(VALOR, resumen)

    def test_credenciales_abiertas_no_frenan_pero_se_ven(self):  # decisión (c): en F2 son un dato
        abiertas = {**CREDENCIALES, 'prctlDumpable': 'errno 1', 'environPadre': 'legible', 'environPid1': 'legible',
                    'clavesAwsPid1': ['AWS_ACCESS_KEY_ID', 'AWS_SECRET_ACCESS_KEY'],
                    'aislamientoCredenciales': 'abierto (PR_SET_DUMPABLE errno 1; el hijo lee el environ del padre)'}
        for accion, cuerpo in (('ping', PING_BIEN), ('humo', HUMO_BIEN)):
            with self.subTest(accion=accion):
                carga = json.dumps({**cuerpo, 'credenciales': abiertas}).encode()
                codigo, recibo, resumen = self.correr(accion, lam=LambdaFalsa(carga=carga))
                self.assertEqual((codigo, recibo['fallos']), (0, []))
                self.assertIn('en F3 bloquearán): **abierto (PR_SET_DUMPABLE errno 1; el hijo lee el environ del '
                              'padre)**; PR_SET_DUMPABLE errno 1, environ del padre legible, /proc/1/environ legible '
                              'con claves AWS_ AWS_ACCESS_KEY_ID, AWS_SECRET_ACCESS_KEY\n', resumen)

    def test_red_privada_sin_hijo_sin_red_falla_aunque_traiga_ok(self):  # p. ej., una imagen vieja
        for accion, cuerpo in (('ping', PING_BIEN), ('humo', HUMO_BIEN)):
            for cambio in ({'childNoNetwork': False, 'redHijo': CON_RED}, {'childNoNetwork': None}):
                with self.subTest(accion=accion, cambio=cambio):
                    carga = json.dumps({**cuerpo, **cambio}).encode()
                    codigo, recibo, resumen = self.correr(accion, lam=LambdaFalsa(carga=carga))
                    self.assertEqual(codigo, 1)
                    self.assertEqual(len(recibo['fallos']), 1, recibo['fallos'])
                    self.assertTrue(recibo['fallos'][0].startswith(
                        f'«{accion}» por la vía red-privada sin childNoNetwork true: el hijo podría tener red'))
                    self.assertIn('- Falla: «', resumen)
            carga = json.dumps({**cuerpo, 'aislamientoRed': 'seccomp', 'childNoNetwork': False}).encode()
            self.assertEqual(self.correr(accion, lam=LambdaFalsa(carga=carga))[1]['fallos'], [],
                             'con el filtro, el ok del handler decide')

    def test_humo_que_no_sale_bien(self):
        carga = json.dumps({**HUMO_BIEN, 'ok': False, 'fallos': ['el MP4 no pasa mp4_check: …']}).encode()
        codigo, recibo, resumen = self.correr('humo', lam=LambdaFalsa(carga=carga))
        self.assertEqual(codigo, 1)
        self.assertEqual(recibo['fallos'], ['la función no devolvió un humo correcto con la huella fbcc344b… '
                                            '(ver la respuesta)'])
        self.assertIn('el MP4 no pasa mp4_check', resumen)

    def test_humo_despierta_sin_lanzar_nada(self):  # despierta con un evento que no es ping ni humo
        lam = LambdaFalsa(estado='Inactive', carga=json.dumps(HUMO_BIEN).encode())
        codigo, recibo, _ = self.correr('humo', lam=lam)
        self.assertEqual(codigo, 0, recibo)
        self.assertEqual([x[2] for x in lam.llamadas if x[0] == 'invoca'],
                         [{'evento': 'despertar'}, {'evento': 'humo'}])

    def test_el_handler_rechaza_el_evento_de_despertar(self):  # «esquema», sin ejecutar el binario
        with tempfile.TemporaryDirectory() as carpeta:
            binario, sha = apoyo.simulado(os.path.join(carpeta, 'bin'))
            handler = apoyo.cargar(carpeta, binario, sha)
            with contextlib.redirect_stdout(io.StringIO()):
                respuesta = handler.manejar(json.loads(FUNCION.evento(FUNCION.DESPERTAR)), None)
            self.assertEqual((respuesta['ok'], respuesta['error']), (False, 'esquema'))
            self.assertFalse(os.path.exists(os.path.join(carpeta, 'bin', 'ejecutado')))
            self.assertFalse(os.path.exists(os.path.join(carpeta, 'craft')))
        self.assertNotIn(FUNCION.DESPERTAR, FUNCION.INVOCACIONES)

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
        self.assertEqual([x[:2] for x in lam.llamadas], [('lee',), ('invoca', 'None'),
                                                         ('espera', 'function_active_v2'), ('lee',), ('invoca', 'Tail')])
        self.assertEqual((recibo['estadoInicial'], recibo['red']['State']), ('Inactive', 'Active'))

    # Puerta de red: ping y humo lanzan FilmCraft; sin pasarla, se lee la función y no se invoca nada.
    def no_invoca(self, accion, lam, motivos):
        codigo, recibo, resumen = self.correr(accion, lam=lam)
        self.assertEqual(codigo, 1, recibo)
        self.assertEqual(recibo['fallos'], [f'{SIN_RED} «{accion}» ({motivos})'])
        self.assertEqual(lam.llamadas, [('lee',)], 'ni despierta, ni espera, ni invoca')
        self.assertNotIn('statusCode', recibo)
        self.assertIn(f'- Falla: {SIN_RED} «{accion}» ({motivos})', resumen)
        return recibo, resumen

    def test_sin_vpc_no_invoca(self):
        ninguna = 'sin VpcConfig.VpcId; sin VpcConfig.SubnetIds'
        casos = ((None, ninguna), (SIN_VPC, ninguna), ('vpc-0a1b2c3d4e5f60718', ninguna),
                 ({**VPC, 'VpcId': ' '}, 'sin VpcConfig.VpcId'), ({**VPC, 'SubnetIds': []}, 'sin VpcConfig.SubnetIds'),
                 ({**VPC, 'SubnetIds': ['']}, 'sin VpcConfig.SubnetIds'))
        for accion in FUNCION.INVOCACIONES:
            for vpc, motivos in casos:
                with self.subTest(accion=accion, vpc=vpc):
                    recibo, resumen = self.no_invoca(accion, LambdaFalsa(vpc=vpc), motivos)
                    self.assertEqual((recibo['red']['State'], recibo['red']['LastUpdateStatus']),
                                     ('Active', 'Successful'))
        self.assertIn('- Red de la función: VpcId `None`, subredes `None`; State Active, LastUpdateStatus '
                      'Successful', self.no_invoca('humo', LambdaFalsa(vpc=None), ninguna)[1])

    def test_ipv6_de_doble_pila_no_invoca(self):  # el hijo podría salir por IPv6
        for accion in FUNCION.INVOCACIONES:
            with self.subTest(accion=accion):
                recibo, _ = self.no_invoca(accion, LambdaFalsa(vpc={**VPC, 'Ipv6AllowedForDualStack': True}),
                                           'VpcConfig.Ipv6AllowedForDualStack es true')
                self.assertIs(recibo['red']['Ipv6AllowedForDualStack'], True)
        sin_campo = {k: v for k, v in VPC.items() if k != 'Ipv6AllowedForDualStack'}
        codigo, recibo, _ = self.correr('ping', lam=LambdaFalsa(vpc=sin_campo))
        self.assertEqual((codigo, recibo['fallos'], recibo['red']['Ipv6AllowedForDualStack']), (0, [], None),
                         'sin el campo (función solo IPv4) se invoca')

    def test_failed_no_invoca(self):
        razon = {'LastUpdateStatusReason': 'The subnet does not have enough free addresses.'}
        casos = (({'estado': 'Failed'}, 'State Failed y no Active'),
                 ({'ultima': 'Failed', 'extra': razon}, 'LastUpdateStatus Failed y no Successful'))
        for accion in FUNCION.INVOCACIONES:
            for cambios, motivos in casos:
                with self.subTest(accion=accion, cambios=cambios):
                    recibo, _ = self.no_invoca(accion, LambdaFalsa(**cambios), motivos)
                    self.assertEqual(recibo['red']['motivos'], cambios.get('extra', {}))

    def test_pending_o_in_progress_no_invoca(self):  # con InProgress, Lambda aún invoca con la red anterior
        casos = (({'estado': 'Pending'}, 'State Pending y no Active'),
                 ({'ultima': 'InProgress'}, 'LastUpdateStatus InProgress y no Successful'),
                 ({'estado': 'Pending', 'ultima': 'InProgress', 'vpc': None},
                  'sin VpcConfig.VpcId; sin VpcConfig.SubnetIds; State Pending y no Active; '
                  'LastUpdateStatus InProgress y no Successful'),
                 ({'estado': None, 'ultima': None}, 'State None y no Active; LastUpdateStatus None y no Successful'))
        for accion in FUNCION.INVOCACIONES:
            for cambios, motivos in casos:
                with self.subTest(accion=accion, cambios=cambios):
                    self.no_invoca(accion, LambdaFalsa(**cambios), motivos)

    def test_con_vpc_y_successful_invoca(self):
        for accion, carga in (('ping', CARGA), ('humo', json.dumps(HUMO_BIEN).encode())):
            with self.subTest(accion=accion):
                lam = LambdaFalsa(carga=carga)
                codigo, recibo, resumen = self.correr(accion, lam=lam)
                self.assertEqual((codigo, recibo['fallos']), (0, []))
                self.assertEqual(lam.llamadas, [('lee',), ('invoca', 'Tail', {'evento': accion})])
                self.assertEqual(recibo['red'], {'VpcId': VPC['VpcId'], 'SubnetIds': VPC['SubnetIds'],
                                                 'Ipv6AllowedForDualStack': False, 'State': 'Active',
                                                 'LastUpdateStatus': 'Successful', 'motivos': {}})
                self.assertIn(f"- Red de la función: VpcId `{VPC['VpcId']}`, subredes `{VPC['SubnetIds']}`; "
                              'State Active, LastUpdateStatus Successful', resumen)

    def test_inactive_fuera_de_la_vpc_ni_se_despierta(self):
        casos = (({'vpc': None}, 'sin VpcConfig.VpcId; sin VpcConfig.SubnetIds; State Inactive y no Active'),
                 ({'ultima': 'Failed'}, 'State Inactive y no Active; LastUpdateStatus Failed y no Successful'))
        for cambios, motivos in casos:
            with self.subTest(cambios=cambios):
                recibo, _ = self.no_invoca('ping', LambdaFalsa(estado='Inactive', **cambios), motivos)
                self.assertNotIn('despertar', recibo)

    def test_tras_despertar_vuelve_a_pasar_la_puerta(self):
        class SaleDeLaVpc(LambdaFalsa):
            def invoke(self, **argumentos):  # mientras despierta, alguien le quita la VPC
                self.vpc = SIN_VPC
                return super().invoke(**argumentos)
        lam = SaleDeLaVpc(estado='Inactive', carga=json.dumps(HUMO_BIEN).encode())
        codigo, recibo, _ = self.correr('humo', lam=lam)
        self.assertEqual(codigo, 1)
        self.assertEqual(recibo['fallos'], [f'{SIN_RED} «humo» (sin VpcConfig.VpcId; sin VpcConfig.SubnetIds)'])
        self.assertEqual(lam.llamadas, [('lee',), ('invoca', 'None', {'evento': 'despertar'}),
                                        ('espera', 'function_active_v2'), ('lee',)])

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
