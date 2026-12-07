"""Pruebas del flujo del evento «montaje» (montaje.py, F2, paso 9, I3b) con el filmcraft-cli simulado, sin AWS ni red.

Las entradas y las salidas van por el cubo de ficheros de ci/ensayo.py (HTTP por loopback), inyectado con conectar,
y el evento es el del ensayo (V1 con un PNG y A1 con un WAV, 4 s a 24 fps). El transporte es el de verdad
(transporte.py); la conexión HTTPS de la imagen queda prohibida en cada prueba, así que nada sale de la máquina.
En cualquier plataforma, sin el guardián (como test_fuga.humo_sin_guardian: la sonda contesta como en Lambda y
el simulado se lanza directamente): éxito, un 5xx que se reintenta, sha distinto, 404, PUT rechazado, recibo que
no sube, plazo del contexto, sin tiempo, cancelación, tmp_insuficiente, huella distinta, la sonda que no deja
lanzar, los límites que llegan a abrir y un hijo hostil que copia una URL firmada: ninguna URL ni firma llega
al recibo, a la respuesta ni al log. Sin /proc (Mac), la limpieza no se puede verificar y el ok es false. Solo
en Linux aarch64 (la CI): el éxito por el guardián de verdad, con los límites del caso en el hijo.
"""
import contextlib
import hashlib
import importlib.util
import io
import json
import os
import shutil
import subprocess
import tempfile
import threading
import time
import types
import unittest
from unittest import mock

import filmcraft_falso
import test_driver as td
from apoyo import AQUI, LINUX_ARM, SOLO_ARM, cargar

import montaje
import transporte

spec = importlib.util.spec_from_file_location('ci_ensayo', AQUI / 'ci' / 'ensayo.py')
ENSAYO = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ENSAYO)
HAY_PROC = os.path.isdir('/proc/self')
MARCA = 'UONIFY-GUARDIA aislamiento red-privada: prctl(PR_SET_NO_NEW_PRIVS) errno 1\n'
SONDA = {'environ': 'legible', 'pid1': 'errno 13', 'pid1Aws': [], 'tcp': 'plazo', 'tcp6': 'errno 99',
         'dns': 'falla -2', 'crudo': {'169.254.169.253 udp': 'nxdomain'}}
ENTRADA, SALIDAS, CANCELAR = '/ensayo/entradas/', '/ensayo/salidas/', '/ensayo/marcas/cancelar'
LIBRE = 1 << 40  # /tmp libre que ve el flujo: el de la máquina no cuenta (test_tmp_insuficiente pone el suyo)


class Contexto:
    """Como el contexto de Lambda: aws_request_id y lo que queda hasta un límite."""

    def __init__(self, segundos):
        self.aws_request_id, self.limite = '11111111-2222-4333-8444-555555555555', time.monotonic() + segundos

    def get_remaining_time_in_millis(self):
        return int((self.limite - time.monotonic()) * 1000)


class Base(unittest.TestCase):
    def setUp(self):
        self.carpeta = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.carpeta, True)
        self.fuera = tempfile.mkdtemp()  # el diario y lo que ve el simulado: fuera de la carpeta, que se limpia
        self.addCleanup(shutil.rmtree, self.fuera, True)
        self.cubo_dir = os.path.join(self.carpeta, 'cubo')
        self.cubo = ENSAYO.Cubo(self.cubo_dir)
        self.addCleanup(self.cubo.cerrar)
        sin_red = mock.patch.object(transporte, 'conexion_https', side_effect=AssertionError('sin red en las pruebas'))
        sin_red.start()
        self.addCleanup(sin_red.stop)
        libre = mock.patch.object(montaje, 'libre', return_value=LIBRE)  # el /tmp de la máquina no decide la prueba
        libre.start()
        self.addCleanup(libre.stop)
        self.abiertos, self.diario = [], os.path.join(self.fuera, 'diario.jsonl')

    def preparar(self, **config):
        self.binario, sha = filmcraft_falso.escribir(os.path.join(self.fuera, 'bin'), diario=self.diario, **config)
        self.handler = cargar(self.carpeta, self.binario, sha)
        self.ev = ENSAYO.evento(self.cubo_dir, self.handler.png, self.handler.wav)
        return self.ev

    def abrir(self, orden, trabajo, log, caso=None):
        """Como exec_guard.abrir, sin el guardián: el entorno de su lista blanca (HOME y XDG bajo <trabajo>/tmp)
        encima del de las pruebas, que el simulado hereda."""
        self.abiertos.append(caso)
        entorno = montaje.exec_guard.entorno(trabajo)
        os.makedirs(entorno['HOME'], exist_ok=True)
        return subprocess.Popen([str(self.binario), *orden[1:]], cwd=trabajo, env={**os.environ, **entorno},
                                stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=log, start_new_session=True,
                                bufsize=0)

    def montar(self, evento=None, contexto=None, sonda=None, guardian=False, marca=MARCA):
        """(respuesta, línea de log) de montaje.manejar con el cubo inyectado; sin guardian, la sonda contesta sonda
        con la marca del guardián marca (como en Lambda) y el simulado se lanza directamente."""
        salida = (0, 'sonda ' + json.dumps(sonda or SONDA) + '\n', marca, 5)
        with contextlib.ExitStack() as pila:
            log = pila.enter_context(contextlib.redirect_stdout(io.StringIO()))
            if not guardian:
                pila.enter_context(mock.patch.object(montaje.exec_guard, 'lanzar', return_value=salida))
                pila.enter_context(mock.patch.object(montaje.exec_guard, 'abrir', side_effect=self.abrir))
                pila.enter_context(mock.patch.object(montaje.exec_guard, 'cerrar', side_effect=td.Driver.cerrar))
            respuesta = montaje.manejar(evento or self.ev, contexto, types.SimpleNamespace(**vars(self.handler)),
                                        False, conectar=self.cubo.conectar)
        lineas = log.getvalue().splitlines()
        self.assertEqual(len(lineas), 1, 'una sola línea de log')
        self.assertFalse(os.path.exists(os.path.join(self.carpeta, 'craft')), 'deja /tmp/craft limpio')
        self.assertEqual([x for x in os.listdir(self.carpeta) if x.startswith('uonify-recibo-')], [],
                         'el fichero temporal del recibo se borra')
        self.sin_url(respuesta, lineas[0])
        return respuesta, json.loads(lineas[0])

    def sin_url(self, *textos):
        texto = json.dumps(textos, ensure_ascii=False) + self.leer('recibo.json').decode('utf-8', 'replace')
        for prohibido in (*ENSAYO.PROHIBIDOS, 'cubo/ensayo'):
            self.assertNotIn(prohibido, texto)

    def leer(self, nombre):
        try:
            with open(os.path.join(self.cubo_dir, 'ensayo', 'salidas', nombre), 'rb') as fichero:
                return fichero.read()
        except FileNotFoundError:
            return b''

    def recibo(self):
        return json.loads(self.leer('recibo.json'))

    @staticmethod
    def subido(respuesta):
        """Lo que tiene que decir recibo.json: la respuesta sin subidaRecibo, tras pasar por JSON."""
        return json.loads(json.dumps({k: v for k, v in respuesta.items() if k != 'subidaRecibo'}))

    def pedidas(self, metodo, ruta):
        return sum(1 for m, r in self.cubo.pedidas if m == metodo and r.startswith(ruta))

    def lanzado(self):
        return os.path.exists(self.diario)

    def sin_lanzar(self, respuesta, estado, fallo):
        """Paró antes de lanzar filmcraft-cli: estado, el fallo, el recibo subido y nada más en el cubo."""
        self.assertEqual((respuesta['estado'], respuesta['ok'], respuesta['fallos'][:1]), (estado, False, [fallo]))
        self.assertFalse(self.lanzado(), 'filmcraft-cli no se lanzó')
        self.assertEqual((self.leer('final.mp4'), self.leer('timeline.fcproj')), (b'', b''))
        self.assertEqual(self.recibo(), self.subido(respuesta))
        self.assertEqual(respuesta['subidaRecibo']['intentos'], 1)


class Flujo(Base):
    def test_exito(self):
        self.preparar()
        respuesta, log = self.montar()
        self.assertEqual(set(respuesta), set(montaje.CLAVES) | {'subidaRecibo'})
        self.assertEqual((respuesta['estado'], respuesta['projectReopened'], respuesta['offlineMedia'],
                          respuesta['childNoNetwork'], respuesta['redHijo']['tcp6']), ('completed', True, [], True,
                                                                                    'errno 99'))
        self.assertIsNone(respuesta['aislamientoRed'], 'el del log del hijo: sin el guardián no trae sus marcas')
        self.assertEqual((respuesta['mp4']['ok'], respuesta['mp4']['video']['muestras'],
                          respuesta['secuencia']['durationFrames'], respuesta['proyecto']['soloWork']),
                         (True, 96, 96, True))
        self.assertEqual((respuesta['cleanupVerified'], respuesta['ok'], log['ok']), (HAY_PROC,) * 3,
                         'sin /proc no se puede verificar la limpieza')
        if not HAY_PROC:
            self.assertTrue(respuesta['fallos'][0].startswith('limpieza sin verificar'), respuesta['fallos'])
        self.assertEqual(log, {'evento': 'montaje', 'estado': 'completed', 'ok': HAY_PROC,
                               'ms': respuesta['fases']['total'], 'reciboSubido': True})
        self.assertEqual(list(respuesta['fases']), list(montaje.FASES))
        for clave, nombre in (('mp4', 'final.mp4'), ('proyecto', 'timeline.fcproj')):
            datos, subida = self.leer(nombre), respuesta['subidas'][clave]
            self.assertEqual((subida['sha256'], subida['bytes'], subida['intentos']),
                             (hashlib.sha256(datos).hexdigest(), len(datos), 1), clave)
            self.assertEqual(subida['etag'], f'"{hashlib.md5(datos).hexdigest()}"', 'el ETag, anotado')
        recibo = self.leer('recibo.json')
        self.assertLess(len(recibo), 64 << 10)
        self.assertEqual(respuesta['subidaRecibo']['sha256'], hashlib.sha256(recibo).hexdigest())
        self.assertEqual(self.recibo(), self.subido(respuesta))
        entradas = self.ev['inputs']
        self.assertEqual({k: respuesta['entradas'][k] for k in ('n', 'bytes', 'intentos')},
                         {'n': 2, 'bytes': sum(x['expectedBytes'] for x in entradas), 'intentos': 2})
        self.assertEqual(respuesta['tmp']['necesario'], sum(x['expectedBytes'] for x in entradas) + (768 << 20))
        self.assertEqual(respuesta['plazo'], {'pedido': 300, 'montaje': 300, 'quedaba': None,
                                              'reserva': round(montaje.contrato.margen_subida(256 << 20) + 30, 1)})
        self.assertEqual((self.pedidas('GET', ENTRADA), self.pedidas('PUT', SALIDAS)), (2, 3))
        self.assertGreaterEqual(respuesta['marca']['consultas'], 1, 'la marca (404: seguir)')
        self.assertEqual((respuesta['marca']['raras'], self.pedidas('GET', CANCELAR)),
                         (0, respuesta['marca']['consultas']))
        self.assertEqual((respuesta['hijo']['salidas'], respuesta['hijo']['finales']), ([0, 0], ['entrada'] * 2))
        self.assertIn('montar: 2026-11-24T00:00:00Z INFO filmcraft_automation: servidor MCP por stdio',
                      respuesta['hijo']['log'])
        self.assertEqual(self.abiertos, [self.ev['limites']] * 2, 'los límites del caso, a cada hijo')
        self.assertEqual((respuesta['dispatchId'], respuesta['attemptId'], respuesta['limites']),
                         (self.ev['dispatchId'], self.ev['attemptId'], self.ev['limites']))
        self.assertEqual(respuesta['entorno']['python'], self.handler.platform.python_version())

    def test_un_5xx_se_reintenta_una_vez(self):
        self.preparar()
        self.cubo.estados.update({ENTRADA + 'imagen.png': [503], SALIDAS + 'final.mp4': [500]})
        respuesta, _ = self.montar()
        subidas = respuesta['subidas']
        self.assertEqual((respuesta['estado'], respuesta['entradas']['intentos'], subidas['mp4']['intentos'],
                          subidas['proyecto']['intentos']), ('completed', 3, 2, 1))
        self.assertEqual((self.pedidas('GET', ENTRADA + 'imagen.png'), self.pedidas('PUT', SALIDAS + 'final.mp4')),
                         (2, 2))
        self.cubo.estados[ENTRADA + 'imagen.png'] = [503, 502]
        respuesta, _ = self.montar()
        self.assertEqual((respuesta['estado'], respuesta['fallos'][0]), ('failed', 'ErrorTransporte: GET: HTTP 502'))

    def test_sha_distinto_y_404_no_se_reintentan(self):
        for caso, fallo in (('sha', 'ErrorTransporte: GET: el sha256 no casa'),
                            ('404', 'ErrorTransporte: GET: HTTP 404')):
            with self.subTest(caso=caso):
                self.preparar()
                ruta = os.path.join(self.cubo_dir, 'ensayo', 'entradas', 'audio.wav')
                if caso == 'sha':
                    with open(ruta, 'r+b') as fichero:
                        fichero.seek(100)
                        fichero.write(b'\x7f')
                else:
                    os.remove(ruta)
                antes = self.pedidas('GET', ENTRADA + 'audio.wav')
                respuesta, _ = self.montar()
                self.sin_lanzar(respuesta, 'failed', fallo)
                self.assertEqual(self.pedidas('GET', ENTRADA + 'audio.wav') - antes, 1, 'sin reintento')

    def test_un_put_rechazado_y_un_recibo_que_no_sube(self):
        self.preparar()
        self.cubo.estados[SALIDAS + 'final.mp4'] = [403]
        respuesta, _ = self.montar()
        self.assertEqual((respuesta['estado'], respuesta['ok'], respuesta['fallos'][0]),
                         ('failed', False, 'ErrorTransporte: PUT: HTTP 403'))
        self.assertEqual(self.recibo()['estado'], 'failed', 'el recibo sube igual')
        os.remove(os.path.join(self.cubo_dir, 'ensayo', 'salidas', 'recibo.json'))
        self.cubo.estados[SALIDAS + 'recibo.json'] = [500, 500]
        respuesta, log = self.montar()
        self.assertEqual((respuesta['estado'], respuesta['ok'], log['ok'], log['reciboSubido']),
                         ('completed', False, False, False))
        self.assertEqual(respuesta['subidaRecibo'], {'error': 'ErrorTransporte: PUT: HTTP 500'})

    def test_plazo_del_contexto(self):
        self.preparar(colgado=True)
        reserva = montaje.contrato.margen_subida(256 << 20) + montaje.PARADA
        inicio = time.monotonic()
        respuesta, _ = self.montar(contexto=Contexto(reserva + 3))
        tiempo = time.monotonic() - inicio
        self.assertEqual((respuesta['estado'], respuesta['ok'], respuesta['requestId']),
                         ('timed_out', False, '11111111-2222-4333-8444-555555555555'))
        self.assertLessEqual(respuesta['plazo']['montaje'], 3)
        self.assertLess(tiempo, 3 + 8, 'el plazo del driver sale del contexto, no de plazoSegundos (300 s)')
        self.assertEqual((respuesta['exportacion']['cancelacion'], respuesta['exportacion']['ultimoRegistro']['done']),
                         ('aceptada', 48), 'jobs.cancel y el progreso al parar')
        self.assertEqual((self.leer('final.mp4'), self.recibo()['estado']), (b'', 'timed_out'))

    def test_sin_tiempo_no_se_baja_nada(self):
        self.preparar()
        respuesta, _ = self.montar(contexto=Contexto(montaje.contrato.margen_subida(256 << 20) + 5))
        self.sin_lanzar(respuesta, 'timed_out', 'no queda tiempo de la invocación para la red')
        self.assertEqual(self.pedidas('GET', ENTRADA), 0)

    def test_la_marca_cancela_al_exportar(self):
        self.preparar(colgado=True)
        salida, marca = os.path.join(self.carpeta, 'craft', 'work', 'out', 'filmcraft', 'final.mp4'), \
            os.path.join(self.cubo_dir, 'ensayo', 'marcas', 'cancelar')

        def cancelar():  # «cancelar» en cuanto empieza a exportar, como el runner al cancelar el run
            limite = time.monotonic() + 30
            while not os.path.exists(salida) and time.monotonic() < limite:
                time.sleep(0.05)
            os.makedirs(os.path.dirname(marca), exist_ok=True)
            with open(marca, 'w', encoding='ascii') as fichero:
                fichero.write('cancelar\n')
        hilo = threading.Thread(target=cancelar, daemon=True)
        hilo.start()
        respuesta, _ = self.montar()
        hilo.join()
        self.assertEqual((respuesta['estado'], respuesta['ok'], respuesta['exportacion']['cancelacion']),
                         ('cancelled', False, 'aceptada'))
        self.assertEqual((respuesta['marca']['raras'], self.leer('final.mp4')), (0, b''))
        self.assertGreaterEqual(respuesta['marca']['consultas'], 2)

    def test_tmp_insuficiente(self):
        self.preparar()
        with mock.patch.object(montaje, 'libre', return_value=(768 << 20) - 1):
            respuesta, _ = self.montar()
        self.sin_lanzar(respuesta, 'tmp_insuficiente', f'/tmp tiene {(768 << 20) - 1} bytes libres y el caso necesita '
                                                       f'{respuesta["tmp"]["necesario"]} (entradas + salidaBytes + '
                                                       f'512 MiB): no se baja nada')
        self.assertEqual(self.pedidas('GET', ENTRADA), 0)

    def test_huella_distinta_y_sonda_que_no_deja_lanzar(self):
        self.preparar()
        os.chmod(self.binario, 0o755)
        with open(self.binario, 'a', encoding='utf-8') as fichero:
            fichero.write('# otro\n')
        with mock.patch.object(montaje.exec_guard, 'foto', side_effect=AssertionError('ni la foto')):
            respuesta, _ = self.montar()
        self.sin_lanzar(respuesta, 'failed', 'huella distinta: no se lanza')
        self.assertEqual((respuesta['binaryShaMatches'], respuesta['redHijo']), (False, None))
        self.preparar()
        respuesta, _ = self.montar(sonda={**SONDA, 'tcp': 'conecta'})
        self.sin_lanzar(respuesta, 'failed', 'no se lanza filmcraft-cli: el hijo tendría red (tcp conecta): falta la '
                                             'VPC sin salida')
        self.assertEqual(self.pedidas('GET', ENTRADA), 0, 'la sonda va antes de bajar nada')
        self.preparar()  # con el filtro, bloqueo() deja lanzar aunque el DNS resuelva; el montaje exige childNoNetwork
        respuesta, _ = self.montar(sonda={**SONDA, 'tcp': 'eperm', 'tcp6': 'eperm', 'dns': 'resuelve'},
                                   marca='UONIFY-GUARDIA aislamiento seccomp\n')
        self.sin_lanzar(respuesta, 'failed',
                        'no se lanza filmcraft-cli: el hijo no está sin red (childNoNetwork False)')
        self.assertEqual((respuesta['aislamientoRed'], respuesta['redHijo']['dnsResuelve']), ('seccomp', True))

    def test_un_hijo_que_copia_una_url_firmada_no_la_deja_en_nada(self):
        ev = self.preparar()
        url = ev['inputs'][0]['getUrl']
        # la URL, su consulta, la sesión y la firma
        for eco in (url, url.partition('?')[2], ENSAYO.SESION, ENSAYO.FIRMA):
            with self.subTest(eco=eco[:20]):
                self.preparar(eco=eco)
                respuesta, _ = self.montar()  # montar() ya mira que nada lleva la URL ni la firma
                self.assertEqual(respuesta['estado'], 'completed')
                self.assertIn('montar: eco: ***', respuesta['hijo']['log'])
                self.assertEqual(respuesta['exportacion']['estado'], '***')

    def test_un_error_del_hijo_con_la_url_se_tapa_antes_de_recortar(self):
        ev = self.preparar()
        with mock.patch.dict(os.environ, {'URL_FIRMADA': ev['inputs'][1]['getUrl']}):  # el simulado la hereda
            self.preparar(recorte=['offlineMedia', 'URL_FIRMADA'])
            respuesta, _ = self.montar()
        self.assertEqual(respuesta['estado'], 'failed')
        self.assertTrue(respuesta['fallos'][0].startswith('ErrorMcp: file.exportMedia: offlineMedia no está vacío: '),
                        respuesta['fallos'])
        self.assertTrue(respuesta['fallos'][0].endswith('***'), respuesta['fallos'][0])

    def test_criterios_tras_exportar(self):  # el MP4, el .fcproj y las salidas del hijo, antes de subir nada
        casos = {'codec': ('hvc1', 'el MP4 no pasa mp4_check: el vídeo es hvc1 y se espera avc1'),
                 'ruta_tmp': (True, 'el .fcproj guarda rutas fuera de'),
                 'salida': (1, 'filmcraft-cli no acabó con 0 en sus dos procesos: [1, 1]')}
        for clave, (valor, texto) in casos.items():
            with self.subTest(clave=clave):
                self.preparar(**{clave: valor})
                respuesta, _ = self.montar()
                self.assertEqual((respuesta['estado'], respuesta['ok'], respuesta['subidas']), ('failed', False, None))
                self.assertIn(texto, respuesta['fallos'][0])
                self.assertEqual((self.leer('final.mp4'), self.recibo()['estado']), (b'', 'failed'))

    def test_otro_lienzo_y_otros_fotogramas(self):  # 640×360 a 25 fps y 2 s: mp4_check con los del documento
        ev = self.preparar()
        documento = ev['controlDocument']
        for comando in documento['commands']:
            if comando['id'] in ('file.newSequence', 'file.exportMedia'):
                comando['params'].update(width=640, height=360, fps=25.0)
            if comando['id'] == 'timeline.place':
                comando['params']['duration'] = 2 * ENSAYO.TICKS
        ev['controlSha256'] = hashlib.sha256(ENSAYO.canonico(documento)).hexdigest()
        respuesta, _ = self.montar()
        self.assertEqual(respuesta['estado'], 'completed', respuesta['fallos'])
        video = respuesta['mp4']['video']
        self.assertEqual((video['ancho'], video['alto'], video['muestras'], video['fps']), (640, 360, 50, 25.0))

    def test_lo_que_deja_fuera_de_su_carpeta_se_anota_y_se_borra(self):
        self.preparar(suelto=True)
        respuesta, _ = self.montar()
        self.assertEqual(respuesta['estado'], 'completed')
        self.assertEqual(len(respuesta['tmp']['ajenos']), 2, 'uno por proceso del motor')
        self.assertTrue(all(x.startswith('suelto-') for x in respuesta['tmp']['ajenos']))
        self.assertEqual(respuesta['tmp']['quedan'], [])
        self.assertFalse([x for x in os.listdir(self.carpeta) if x.startswith('suelto-')])

    @unittest.skipUnless(HAY_PROC, 'sin /proc no hay foto de procesos')
    def test_un_proceso_que_sigue_vivo_quita_el_ok(self):
        pid_en = os.path.join(self.fuera, 'nieto.pid')
        self.preparar(escapa=pid_en)
        with mock.patch.object(montaje.exec_guard, 'matar', lambda pid: None):  # como si no se dejara matar
            respuesta, log = self.montar()
        with open(pid_en, encoding='ascii') as fichero:
            pid = int(fichero.read())
        self.addCleanup(lambda: os.kill(pid, 9) if os.path.exists(f'/proc/{pid}') else None)
        self.assertEqual((respuesta['estado'], respuesta['ok'], respuesta['cleanupVerified'], log['ok']),
                         ('completed', False, False, False), 'el montaje acabó; la limpieza, no')
        self.assertEqual(respuesta['procesos']['quedan'], [pid])
        self.assertTrue(respuesta['fallos'][-1].startswith('limpieza sin verificar: sesiones [True, True], procesos '
                                                           f'que quedan [{pid}]'), respuesta['fallos'])
        self.assertFalse(self.recibo()['cleanupVerified'], 'el recibo subido ya lo dice')


@unittest.skipUnless(LINUX_ARM, SOLO_ARM)
class PorElGuardian(Base):
    def test_exito_con_los_limites_del_caso_en_el_hijo(self):
        vistos = os.path.join(self.fuera, 'limites')
        self.preparar(limites=vistos)
        self.ev['limites'].update(ficheros=1000, hilos=300)
        respuesta, log = self.montar(guardian=True)
        self.assertEqual((respuesta['estado'], respuesta['ok'], respuesta['cleanupVerified'], log['ok']),
                         ('completed', True, True, True), respuesta['fallos'])
        self.assertEqual((respuesta['aislamientoRed'], respuesta['childNoNetwork'], respuesta['procesos']),
                         ('seccomp', True, {'nuevos': [], 'quedan': []}))
        for proceso in ('montar', 'exportar'):
            with open(f'{vistos}.{proceso}', encoding='utf-8') as fichero:
                hijo = json.load(fichero)
            self.assertEqual((hijo['RLIMIT_FSIZE'][0], hijo['RLIMIT_NOFILE'][0]), ((256 + 64) << 20, 1000), proceso)
        self.assertGreater(respuesta['hijo']['rssPicoBytes'], 1 << 20)
        self.assertEqual(set(respuesta['hijo']['cpuSegundos']), {'montar', 'exportar'})
        self.assertEqual(self.recibo(), self.subido(respuesta))


if __name__ == '__main__':
    unittest.main()
