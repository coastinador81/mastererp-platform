"""Pruebas de medida/caso.py (F2, paso 9, I4): el caso C0 de punta a punta, sin AWS ni red.

S3Falso guarda en la carpeta del cubo de ficheros de ci/ensayo.py (HTTP por loopback). Así la «Lambda» falsa
(LambdaMontaje) corre el montaje de verdad (montaje.manejar, contrato, transporte y driver, con el filmcraft-cli
simulado de test_montaje) sobre las URL que firma caso.py, y el runner lee de ahí recibo.json y el MP4. Las URL
falsas tienen la forma de las de botocore (test_firma.py prueba las de verdad), con firma, sesión y clave
distintas en cada una. LogsFalso da las líneas REPORT, también una falsa del hijo. Se prueba: el éxito (orden: la
puerta, firmar, subir, invocar; recibo.json igual que la respuesta; el MP4 con su sha256 y mp4_check; el artefacto),
un corte (no se repite: el recibo sale del cubo y el REPORT de los logs), la cancelación (SIGINT escribe la marca y
la Lambda para) y que ninguna URL llega a la salida, al resumen ni a RECIBO.
"""
import base64
import contextlib
import hashlib
import io
import json
import os
import pathlib
import shutil
import signal
import sys
import tempfile
import types
import unittest
from unittest import mock

import test_montaje as tm
from apoyo import AQUI
from test_funcion import PETICION, REPORT, LambdaFalsa
from test_montaje_garantias import consulta

import montaje

if str(AQUI / 'medida') not in sys.path:
    sys.path.insert(0, str(AQUI / 'medida'))
import caso  # noqa: E402

RUN, BASE = {'GITHUB_RUN_ID': '77', 'GITHUB_RUN_ATTEMPT': '1'}, 'ejecuciones/77-1/C0/'


class ErrorS3(Exception):
    def __init__(self, codigo):
        super().__init__(f'An error occurred ({codigo}) when calling the operation')
        self.response = {'Error': {'Code': codigo}}


class ReadTimeoutError(Exception):  # el nombre es el de botocore
    pass


class S3Falso:
    """Lo que caso.py usa de S3, sobre la carpeta del cubo de ficheros. firmar(clave, n) cambia las URL."""

    def __init__(self, carpeta, firmar=None, tamanos=None):
        self.carpeta, self.firmar, self.tamanos = carpeta, firmar, tamanos or {}
        self.llamadas, self.emitidas = [], []

    def generate_presigned_url(self, metodo, Params, ExpiresIn):
        assert (Params['Bucket'], ExpiresIn) == (caso.cubo.CUBO, 3600)
        self.llamadas.append(('firma', metodo, Params['Key']))
        n = 100 + len(self.emitidas)
        url = (self.firmar or (lambda c, n: f'https://{caso.cubo.HOST}/{c}?{consulta(n)[0]}'))(Params['Key'], n)
        self.emitidas.append((url, *consulta(n)[1:]))
        return url

    def put_object(self, Bucket, Key, Body, ContentLength=None):
        datos = Body if isinstance(Body, bytes) else Body.read()
        self.llamadas.append(('put', Key))
        os.makedirs(os.path.dirname(os.path.join(self.carpeta, Key)), exist_ok=True)
        with open(os.path.join(self.carpeta, Key), 'wb') as fichero:
            fichero.write(datos)
        return {'ETag': f'"{hashlib.md5(datos).hexdigest()}"'}

    def get_object(self, Bucket, Key):
        self.llamadas.append(('get', Key))
        if not os.path.isfile(os.path.join(self.carpeta, Key)):
            raise ErrorS3('NoSuchKey')
        with open(os.path.join(self.carpeta, Key), 'rb') as fichero:
            return {'Body': io.BytesIO(fichero.read())}

    def head_object(self, Bucket, Key):
        self.llamadas.append(('head', Key))
        return {'ContentLength': self.tamanos.get(Key) or os.path.getsize(os.path.join(self.carpeta, Key))}


class LogsFalso:
    """FilterLogEvents sobre mensajes fijos, en dos páginas (nextToken) si hay más de uno."""

    def __init__(self, mensajes=()):
        self.mensajes, self.llamadas = list(mensajes), []

    def filter_log_events(self, logGroupName, startTime, filterPattern, limit, nextToken=None):
        self.llamadas.append((logGroupName, filterPattern, nextToken))
        casan = [{'timestamp': 1000 + i, 'message': m + '\n'} for i, m in enumerate(self.mensajes)
                 if filterPattern.strip('"') in m]
        if nextToken is None and len(casan) > 1:
            return {'events': casan[:1], 'nextToken': 'pagina-2'}
        return {'events': casan[1:] if nextToken else casan}


class LambdaMontaje(LambdaFalsa):
    """La Lambda de pruebas: con el evento «montaje», corre el montaje de prueba.ejecutar; antes(), despues() y
    corta (una excepción después de montar, como un corte de la conexión) cambian lo que pasa."""

    def __init__(self, prueba, antes=None, despues=None, corta=None, montar=True, **otros):
        super().__init__(**{'cola': f'{REPORT}\t\n', **otros})
        self.prueba, self.antes, self.despues, self.corta, self.montar = prueba, antes, despues, corta, montar

    def get_function(self, FunctionName):
        self.prueba.orden.append('puerta')
        return super().get_function(FunctionName)

    def invoke(self, FunctionName, Payload, InvocationType='RequestResponse', LogType='None'):
        evento = json.loads(Payload)
        if evento.get('evento') != 'montaje':
            return super().invoke(FunctionName=FunctionName, Payload=Payload, LogType=LogType)
        self.llamadas.append(('invoca', LogType, 'montaje'))
        self.prueba.orden.append('invoca')
        if self.antes:
            self.antes()
        respuesta, log = self.prueba.ejecutar(evento) if self.montar else ({}, '')
        if self.despues:
            self.despues()
        if self.corta:
            raise self.corta
        cola = f'START RequestId: {PETICION} Version: $LATEST\n{log}END RequestId: {PETICION}\n{self.cola}'
        return {'StatusCode': 200, 'Payload': io.BytesIO(json.dumps(respuesta).encode()),
                'ResponseMetadata': {'RequestId': PETICION}, 'LogResult': base64.b64encode(cola.encode()).decode(),
                **({'FunctionError': self.error_funcion} if self.error_funcion else {})}


class Base(tm.Base):
    def setUp(self):
        super().setUp()
        self.preparar()  # el filmcraft-cli simulado y la copia del handler
        self.caso, self.medida = tempfile.mkdtemp(), tempfile.mkdtemp()
        for carpeta in (self.caso, self.medida):
            self.addCleanup(shutil.rmtree, carpeta, True)
        self.s3, self.marca, self.logs = S3Falso(self.cubo_dir), S3Falso(self.cubo_dir), LogsFalso()
        self.orden, self.manejadores = [], {}
        with contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(caso.main(['caso.py', 'preparar', 'C0', self.caso]), 0)

    def ejecutar(self, evento):
        """La invocación en la «Lambda»: montaje.manejar con el cubo inyectado y la sonda como en Lambda."""
        salida = (0, 'sonda ' + json.dumps(tm.SONDA) + '\n', tm.MARCA, 5)
        contexto = tm.Contexto(900)
        contexto.aws_request_id = PETICION
        with contextlib.ExitStack() as pila:
            log = pila.enter_context(contextlib.redirect_stdout(io.StringIO()))
            pila.enter_context(mock.patch.object(montaje.exec_guard, 'lanzar', return_value=salida))
            pila.enter_context(mock.patch.object(montaje.exec_guard, 'abrir', side_effect=self.abrir))
            pila.enter_context(mock.patch.object(montaje.exec_guard, 'cerrar', side_effect=tm.td.Driver.cerrar))
            if not tm.HAY_PROC:  # sin /proc no se puede verificar la limpieza (Mac): como en Linux
                pila.enter_context(mock.patch.object(montaje.exec_guard, 'limpiar_nuevos',
                                                     return_value={'nuevos': [], 'quedan': []}))
            respuesta = montaje.manejar(evento, contexto, types.SimpleNamespace(**vars(self.handler)), False,
                                        conectar=self.cubo.conectar)
        return respuesta, log.getvalue()

    def correr(self, lam=None, argumentos=('correr', 'C0'), entorno=RUN):
        """(código, recibo de la salida, resumen) de caso.main; mira que nada lleva una URL o una firma."""
        lam = lam or LambdaMontaje(self)
        recibo_en = os.path.join(self.medida, 'medida', 'recibo.json')
        resumen_en = os.path.join(self.medida, 'resumen.md')
        for ruta in (recibo_en, resumen_en):  # cada run deja los suyos
            with contextlib.suppress(FileNotFoundError):
                os.remove(ruta)
        variables = {**entorno, 'RECIBO': recibo_en, 'GITHUB_STEP_SUMMARY': resumen_en}
        salida = io.StringIO()
        firma, sube = self.s3.generate_presigned_url, self.s3.put_object
        with mock.patch.dict(os.environ, variables), contextlib.redirect_stdout(salida), \
                mock.patch.object(caso.signal, 'signal', side_effect=lambda s, f: self.manejadores.update({s: f})), \
                mock.patch.object(caso.funcion, 'SHA256_BINARIO', self.handler.SHA256_BINARIO), \
                mock.patch.object(self.s3, 'generate_presigned_url',
                                  lambda *a, **k: (self.orden.append('firma'), firma(*a, **k))[1]), \
                mock.patch.object(self.s3, 'put_object', lambda *a, **k: (self.orden.append('sube'), sube(*a, **k))[1]):
            codigo = caso.main(['caso.py', *argumentos, *([self.caso] if argumentos[0] == 'correr' else [])],
                               {'lam': lam, 's3': self.s3, 'logs': self.logs, 'marca': self.marca})
        resumen, guardado = (pathlib.Path(x).read_text(encoding='utf-8') if os.path.exists(x) else ''
                             for x in (resumen_en, recibo_en))
        prohibidos = ['https://', 'http://', 'X-Amz-Signature=', 'X-Amz-Credential=', 'X-Amz-Security-Token=',
                      *[x for e in self.s3.emitidas for x in e]]  # cada URL, su firma, su sesión y su clave
        for texto in (salida.getvalue(), resumen, guardado):
            for prohibido in prohibidos:
                self.assertNotIn(prohibido, texto)
        recibo = json.loads(salida.getvalue()) if argumentos[0] == 'correr' else salida.getvalue()
        if guardado:
            self.assertEqual(json.loads(guardado), recibo, 'RECIBO es lo mismo que la salida')
        return codigo, recibo, resumen

    def claves(self, que):
        return [k for q, *_, k in self.s3.llamadas if q == que]


class Caso(Base):
    def test_c0_de_punta_a_punta(self):
        lam = LambdaMontaje(self)
        codigo, recibo, resumen = self.correr(lam)
        self.assertEqual((codigo, recibo['ok'], recibo['estado'], recibo['fallos']), (0, True, 'completed', []))
        self.assertEqual([x[:2] for x in lam.llamadas], [('lee',), ('invoca', 'Tail')])
        self.assertEqual(self.orden, ['puerta'] + ['firma'] * 6 + ['sube'] * 2 + ['invoca'],
                         'la puerta, firmar (una vez cada URL), subir las entradas e invocar')
        entradas = [BASE + 'entradas/' + e for e in sorted(os.listdir(os.path.join(self.caso, 'entradas')))]
        self.assertEqual(sorted(self.claves('put')), entradas, 'el runner solo sube las entradas')
        self.assertEqual(sorted(self.claves('firma')), sorted(entradas + [
            BASE + 'salidas/final.mp4', BASE + 'salidas/timeline.fcproj', BASE + 'salidas/recibo.json',
            BASE + 'marcas/cancelar']))
        self.assertEqual((recibo['reciboCubo']['igual'], recibo['mp4Runner']['sha256Igual'],
                          recibo['mp4Runner']['mp4Check']['ok'], recibo['mp4Runner']['mp4Check']['video']['muestras']),
                         (True, True, True, 96))
        self.assertEqual((recibo['report'], recibo['reportCampos']['maxMemoryUsedMb'], recibo['corte']),
                         (REPORT, 61, None))
        self.assertEqual((recibo['montaje']['requestId'], recibo['invocacion']['requestId']), (PETICION, PETICION))
        self.assertEqual(recibo['subidaEntradas']['n'], 2)
        with open(os.path.join(self.cubo_dir, BASE, 'salidas', 'final.mp4'), 'rb') as mp4, \
                open(os.path.join(self.medida, 'medida', 'final.mp4'), 'rb') as artefacto:
            self.assertEqual(mp4.read(), artefacto.read(), 'el MP4 de menos de 50 MB va al artefacto')
        for texto in ('- Sin fallos', '- Estado del montaje: **completed**; ok True', 'Fases en ms: {',
                      'mp4_check en la Lambda: True (avc1 1280×720, 96 muestras, 4.0 s); en el runner: True',
                      f'- REPORT: `{REPORT}`; Status None', 'la Lambda bajó las entradas a '):
            self.assertIn(texto, resumen)
        self.assertEqual(set(self.manejadores), {signal.SIGINT, signal.SIGTERM})

    def test_un_corte_no_repite_y_lee_el_cubo_y_los_logs(self):
        falsa = REPORT.replace('812.33', '1.00')  # del hijo: entera, con el RequestId, pero antes que la de Lambda
        self.logs.mensajes = [falsa, '{"evento": "montaje"}', REPORT + '\t']
        lam = LambdaMontaje(self, corta=ReadTimeoutError('Read timeout on endpoint URL: "https://lambda.x/y"'))
        codigo, recibo, resumen = self.correr(lam)
        self.assertEqual((codigo, recibo['ok'], recibo['estado'], recibo['fallos']), (0, True, 'completed', []))
        self.assertEqual(sum(1 for x in lam.llamadas if x[0] == 'invoca'), 1, 'no se repite')
        self.assertTrue(recibo['corte'].startswith('ReadTimeoutError: Read timeout on endpoint URL: "<url>"'))
        self.assertEqual((recibo['report'], recibo['reciboCubo']['esta']), (REPORT, True))
        self.assertEqual(self.logs.llamadas, [(caso.cubo.GRUPO, f'"REPORT RequestId: {PETICION}"', None),
                                              (caso.cubo.GRUPO, f'"REPORT RequestId: {PETICION}"', 'pagina-2')])
        self.assertIn('la invocación síncrona se cortó: no se repite', resumen)
        self.assertTrue(recibo['mp4Runner']['sha256Igual'])

    def test_sigint_escribe_la_marca_y_la_lambda_para(self):
        self.preparar(colgado=True)  # la exportación no acaba: solo la marca la para
        lam = LambdaMontaje(self, antes=lambda: self.manejadores[signal.SIGINT](signal.SIGINT, None))
        codigo, recibo, _ = self.correr(lam)
        self.assertEqual((codigo, recibo['estado'], recibo['ok']), (1, 'cancelled', False))
        self.assertEqual(recibo['cancelacion'], {'senal': 'SIGINT', 'marca': 'escrita'})
        self.assertEqual(self.marca.llamadas, [('put', BASE + 'marcas/cancelar')])
        marca = recibo['montaje']['marca']
        self.assertTrue(marca['consultas'] >= 1 and marca['raras'] == 0, marca)
        self.manejadores[signal.SIGTERM](signal.SIGTERM, None)  # la segunda señal no escribe otra vez
        self.assertEqual(len(self.marca.llamadas), 1)

    def test_cancelado_antes_de_invocar_no_invoca(self):
        lam = LambdaMontaje(self)
        original = lam.get_function

        def get_function(**argumentos):  # la señal llega mientras se mira la puerta
            self.manejadores[signal.SIGTERM](signal.SIGTERM, None)
            return original(**argumentos)
        lam.get_function = get_function
        codigo, recibo, _ = self.correr(lam)
        self.assertEqual((codigo, recibo['fallos']), (1, ['no se invoca: el run se canceló antes de invocar']))
        self.assertEqual([x[0] for x in lam.llamadas], ['lee'])
        self.assertEqual((self.claves('firma'), self.claves('put')), ([], []))
        self.assertEqual(recibo['cancelacion']['senal'], 'SIGTERM')

    def test_recibo_del_cubo_distinto_y_mp4_cambiado(self):
        def tocar():
            for nombre, cambio in (('recibo.json', b' '), ('final.mp4', b'\x00')):
                with open(os.path.join(self.cubo_dir, BASE, 'salidas', nombre), 'ab') as fichero:
                    fichero.write(cambio)
        codigo, recibo, _ = self.correr(LambdaMontaje(self, despues=tocar))
        self.assertEqual((codigo, recibo['ok'], recibo['estado']), (1, False, 'completed'))
        self.assertEqual(recibo['fallos'][:2], ['recibo.json del cubo no es la respuesta de la Lambda',
                                                'el MP4 del cubo no tiene el sha256 del recibo'])
        self.assertFalse(recibo['reciboCubo']['igual'])

    def test_un_mp4_de_mas_de_512_mib_no_se_baja(self):
        self.s3.tamanos[BASE + 'salidas/final.mp4'] = (512 << 20) + 1
        codigo, recibo, _ = self.correr()
        self.assertEqual((codigo, recibo['ok'], recibo['mp4Runner']), (0, True, {'bytes': (512 << 20) + 1,
                                                                                  'bajado': False}))
        self.assertNotIn(BASE + 'salidas/final.mp4', self.claves('get'))
        self.assertIn('el MP4 pasa de 512 MiB: no se baja; queda el mp4_check estructural de la Lambda',
                      recibo['avisos'])
        self.assertFalse(os.path.exists(os.path.join(self.medida, 'medida', 'final.mp4')))

    def test_cancelar_escribe_la_marca(self):
        codigo, salida, _ = self.correr(argumentos=('cancelar', 'C0'))
        self.assertEqual((codigo, json.loads(salida)['marca']), (0, 'escrita'))
        with open(os.path.join(self.cubo_dir, BASE, 'marcas', 'cancelar'), 'rb') as fichero:
            self.assertEqual(fichero.read(), b'cancelar\n')
        codigo, salida, _ = self.correr(argumentos=('cancelar', 'C0'), entorno={'GITHUB_RUN_ID': 'x'})
        self.assertEqual((codigo, json.loads(salida)['marca'][:9]), (1, 'sin clave'))
        self.assertEqual(len(self.marca.llamadas), 1)


if __name__ == '__main__':
    unittest.main()
