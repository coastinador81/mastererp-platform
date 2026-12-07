"""Lo que añade I4 a medida/funcion.py (F2, paso 9), con el cliente falso de test_funcion.py, sin AWS ni boto3.

- La línea REPORT con líneas grabadas. Las de éxito son de nuestros runs del 25-11 (ping 45524766594, 45618361233 y
  45685631044 en frío; humo 45618471679 en caliente). Las de un corte de la plataforma acaban en «Status: timeout», o
  en «Status: error» y «Error Type: …»: el formato que documenta AWS; esta función aún no ha dado ninguna (la
  primera que dé, en E1 o al forzar un Timeout bajo, sustituye a estas). Sus números y esos campos van al recibo
  (reportCampos), y una línea falsa del hijo sigue sin contar.
- invocar() con la carga del evento: una función que solo se llama si se pasa la puerta (caso.py firma ahí), el
  recibo que se rellena aunque invoke lance (inicioMs dice que la invocación pudo empezar) y un cuerpo que no
  llega (errorCuerpo, con el RequestId ya anotado).
"""
import io
import json
import unittest

from test_funcion import FUNCION, PETICION, SHA, VPC, LambdaFalsa

GRABADAS = {  # run: (línea, campos)
    'ping 45524766594': ('REPORT RequestId: 3755a9e3-3500-4273-9f9c-004afe57a274\tDuration: 3244.32 ms\tBilled '
                         'Duration: 4180 ms\tMemory Size: 3008 MB\tMax Memory Used: 108 MB\tInit Duration: 935.21 ms',
                         (3244.32, 4180, 3008, 108, 935.21)),
    'ping 45618361233': ('REPORT RequestId: 04aac170-9186-450e-aff5-e95ad1f580a3\tDuration: 3365.92 ms\tBilled '
                         'Duration: 4306 ms\tMemory Size: 10240 MB\tMax Memory Used: 108 MB\tInit Duration: 939.31 ms',
                         (3365.92, 4306, 10240, 108, 939.31)),
    'ping 45685631044': ('REPORT RequestId: 767f414c-75e7-41b5-a368-6518636cb328\tDuration: 3429.14 ms\tBilled '
                         'Duration: 6980 ms\tMemory Size: 10240 MB\tMax Memory Used: 106 MB\tInit Duration: 3550.54 ms',
                         (3429.14, 6980, 10240, 106, 3550.54)),
    'humo 45618471679': ('REPORT RequestId: 59a56d9a-2dba-48e9-aee4-39e77d916356\tDuration: 4743.05 ms\tBilled '
                         'Duration: 4744 ms\tMemory Size: 10240 MB\tMax Memory Used: 609 MB',
                         (4743.05, 4744, 10240, 609, None)),
}
BASE = (f'REPORT RequestId: {PETICION}\tDuration: 1800000.00 ms\tBilled Duration: 1800000 ms\tMemory Size: 10240 MB'
        '\tMax Memory Used: 2210 MB')
CORTES = {  # con el formato documentado: (línea, status, errorType, initMs)
    'timeout': (BASE + '\tStatus: timeout', 'timeout', None, None),
    'timeout en frío': (BASE + '\tInit Duration: 1339.75 ms\tStatus: timeout', 'timeout', None, 1339.75),
    'sin memoria': (BASE + '\tStatus: error\tError Type: Runtime.OutOfMemory', 'error', 'Runtime.OutOfMemory', None),
    'el proceso sale': (BASE + '\tStatus: error\tError Type: Runtime.ExitError', 'error', 'Runtime.ExitError', None),
}
TIMEOUT = json.dumps({'errorMessage': 'Task timed out after 1800.00 seconds'}).encode()
MONTAJE = {'ok': True, 'evento': 'montaje', 'estado': 'completed', 'binarySha256': SHA, 'binaryShaMatches': True,
           'aislamientoRed': 'red-privada', 'childNoNetwork': True}


class Report(unittest.TestCase):
    def test_lineas_grabadas_de_exito(self):
        for run, (linea, (duracion, facturado, memoria, pico, init)) in GRABADAS.items():
            with self.subTest(run=run):
                peticion = linea.split('\t')[0].rsplit(' ', 1)[1]
                self.assertEqual(FUNCION.linea_report(f'START RequestId: {peticion}\n{linea}\t\n', peticion), linea)
                self.assertEqual(FUNCION.campos_report(linea), {
                    'duracionMs': duracion, 'facturadoMs': facturado, 'memoriaMb': memoria, 'maxMemoryUsedMb': pico,
                    'initMs': init, 'status': None, 'errorType': None})

    def test_cortes_de_la_plataforma(self):
        for nombre, (linea, status, tipo, init) in CORTES.items():
            with self.subTest(nombre=nombre):
                self.assertEqual(FUNCION.linea_report(linea + '\t\n', PETICION), linea)
                campos = FUNCION.campos_report(linea)
                self.assertEqual((campos['status'], campos['errorType'], campos['initMs'], campos['facturadoMs']),
                                 (status, tipo, init, 1800000))

    def test_lo_que_no_casa_no_cuenta(self):
        malas = (BASE + '\tStatus: otro', BASE + '\tStatus: timeout\tX', BASE + '\tError Type: Runtime.ExitError',
                 BASE + '\tStatus: error\tError Type: con espacio', BASE + '\tStatus: timeout\tInit Duration: 1.00 ms',
                 BASE + '\tStatus: error\tError Type: ' + 'x' * 101, BASE + ' Status: timeout')
        for linea in malas:
            with self.subTest(linea=linea[-40:]):
                self.assertEqual((FUNCION.linea_report(linea, PETICION), FUNCION.campos_report(linea)), ('', {}))

    def test_invocar_anota_el_timeout_de_la_plataforma(self):
        linea = CORTES['timeout'][0]
        falsa = BASE + '\tStatus: success'  # del hijo, entera, antes de la de Lambda: no cuenta
        cola = f'START RequestId: {PETICION}\n{falsa}\nEND RequestId: {PETICION}\n{linea}\t\n'
        recibo = FUNCION.invocar(LambdaFalsa(carga=TIMEOUT, error_funcion='Unhandled', cola=cola), 'humo')
        self.assertEqual((recibo['report'], recibo['reportCampos']['status']), (linea, 'timeout'))
        self.assertEqual((recibo['functionError'], recibo['requestId']), ('Unhandled', PETICION))
        self.assertTrue(recibo['fallos'][0].startswith('la función no devolvió un humo correcto'))


class Carga(unittest.TestCase):
    def test_la_carga_se_pide_tras_la_puerta_y_es_lo_que_se_invoca(self):
        lam, pedidas = LambdaFalsa(carga=json.dumps(MONTAJE).encode()), []

        def carga():
            pedidas.append([x[0] for x in lam.llamadas])
            return json.dumps({'evento': 'montaje', 'x': 1}).encode()
        recibo = FUNCION.invocar(lam, 'montaje', carga=carga)
        self.assertEqual(pedidas, [['lee']], 'después de leer la función y pasar la puerta, antes de invocar')
        self.assertEqual(lam.llamadas[-1], ('invoca', 'Tail', {'evento': 'montaje', 'x': 1}))
        self.assertEqual((recibo['fallos'], recibo['respuesta']['estado']), ([], 'completed'))
        self.assertIsInstance(recibo['inicioMs'], int)
        self.assertEqual(FUNCION.invocar(LambdaFalsa(), 'ping', carga=b'{"evento": "ping"}')['fallos'], [])

    def test_sin_la_puerta_no_se_pide_la_carga(self):
        for cambios in ({'vpc': None}, {'estado': 'Pending'}, {'vpc': {**VPC, 'Ipv6AllowedForDualStack': True}}):
            with self.subTest(cambios=cambios):
                lam = LambdaFalsa(**cambios)
                recibo = FUNCION.invocar(lam, 'montaje', carga=lambda: self.fail('la carga no se pide'))
                self.assertTrue(recibo['fallos'][0].startswith(FUNCION.SIN_RED))
                self.assertNotIn('inicioMs', recibo)
                self.assertEqual([x[0] for x in lam.llamadas], ['lee'])

    def test_el_recibo_queda_aunque_invoke_lance(self):
        class Corta(LambdaFalsa):
            def invoke(self, **argumentos):
                if argumentos.get('InvocationType') == 'RequestResponse':
                    raise TimeoutError('se cortó')
                return super().invoke(**argumentos)
        recibo = {}
        with self.assertRaises(TimeoutError):
            FUNCION.invocar(Corta(estado='Inactive'), 'montaje', carga=b'{}', recibo=recibo)
        self.assertEqual((recibo['estadoInicial'], recibo['red']['State']), ('Inactive', 'Active'))
        self.assertIn('inicioMs', recibo, 'la invocación pudo empezar')

    def test_un_cuerpo_que_no_llega(self):
        class SeCorta(io.BytesIO):
            def read(self, *_):
                raise ConnectionResetError('se cortó al leer')

        class Lam(LambdaFalsa):
            def invoke(self, **argumentos):
                respuesta = super().invoke(**argumentos)
                respuesta['Payload'] = SeCorta()
                return respuesta
        recibo = FUNCION.invocar(Lam(), 'montaje', carga=b'{}')
        self.assertEqual((recibo['errorCuerpo'], recibo['requestId'], recibo['respuesta']),
                         ('ConnectionResetError', PETICION, None))
        self.assertEqual(len(recibo['fallos']), 1)


if __name__ == '__main__':
    unittest.main()
