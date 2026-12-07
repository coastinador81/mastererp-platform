"""Pruebas del evento «humo» del handler (F2, paso 8) con el filmcraft-cli simulado que habla MCP.

En cualquier plataforma: los recursos sintéticos (PNG y WAV), bytes_en con un enlace roto, que la limpieza de
/tmp/craft corre aunque falle la evidencia y que, sin el guardián (fuera de Linux aarch64), el humo no lanza
nada, lo dice y deja /tmp/craft limpio. Solo en Linux aarch64 (la CI): el humo entero por el guardián, con el
filtro seccomp (como en docker) y en la «Lambda simulada», donde el filtro da EPERM y el hijo sale por la vía
«red-privada», como en Lambda; allí también que, si la sonda conecta (IPv4 o IPv6) o si un DNS resuelve, ni
el humo ni el ping lanzan filmcraft-cli (falla cerrado); que sin PR_SET_DUMPABLE el humo sale, pero sus
credenciales dicen «abierto», y que un nieto que sale de su sesión con setsid() se mata y se anota. La sonda
nunca sale de la máquina (apoyo.SONDA_LOCAL). Sin AWS ni red.
"""
import contextlib
import io
import json
import os
import shutil
import signal
import socket
import struct
import tempfile
import unittest
import wave
import zlib
from unittest import mock

import filmcraft_falso
from apoyo import FILTRO_SIN_VOLCADO, LINUX_ARM, SOLO_ARM, DnsFalso, cargar, copiar, en_lambda, vivo

HUMO = {'evento': 'humo'}
FASES = ['red', 'entradas', 'montar', 'reabrir', 'exportar', 'cerrar', 'comprobar', 'limpiar', 'total']
TIENE_RED = 'el hijo tendría red (tcp conecta): falta la VPC sin salida'
SIN_DNS = 'el hijo resolvería nombres (dns resuelve): falta el filtro DNS de la VPC'


class Base(unittest.TestCase):
    def setUp(self):
        self.carpeta = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.carpeta, True)

    def preparar(self, **config):
        self.binario, self.sha = filmcraft_falso.escribir(os.path.join(self.carpeta, 'bin'), **config)
        return cargar(self.carpeta, self.binario, self.sha)

    def copia(self, **cambios):
        """Copia del handler para la «Lambda simulada», con la sonda local y estos cambios."""
        return copiar(self.carpeta, self.binario, self.sha, **cambios)

    def humo(self, handler):
        with contextlib.redirect_stdout(io.StringIO()) as log:
            respuesta = handler.manejar(HUMO, None)
        lineas = log.getvalue().splitlines()
        self.assertEqual(len(lineas), 1, 'una sola línea de log por invocación')
        self.assertFalse(os.path.exists(os.path.join(self.carpeta, 'craft')), 'el humo deja /tmp/craft limpio')
        return respuesta, json.loads(lineas[0])

    def no_lanza(self, humo, motivo):
        self.assertFalse(humo['ok'])
        self.assertEqual(humo['fallos'], [f'no se lanza filmcraft-cli: {motivo}'])
        self.assertEqual(list(humo['fases']), ['red', 'limpiar', 'total'])
        self.assertEqual((humo['hijo']['salidas'], humo['hijo']['log'], humo['cleanupVerified']), (None, [], True))


class Sinteticos(Base):
    def test_png_y_wav(self):
        handler = self.preparar()
        png, sonido = os.path.join(self.carpeta, 'fondo.png'), os.path.join(self.carpeta, 'tono.wav')
        handler.png(png)
        handler.wav(sonido)
        with open(png, 'rb') as fichero:
            datos = fichero.read()
        self.assertEqual(datos[:8], b'\x89PNG\r\n\x1a\n')
        self.assertEqual(struct.unpack('>II', datos[16:24]), (1280, 720))
        largo = struct.unpack('>I', datos[33:37])[0]
        crudo = zlib.decompress(datos[41:41 + largo])
        self.assertEqual(len(crudo), 720 * (1 + 1280 * 3))
        self.assertEqual(crudo[1:4], b'\xeb\xeb\xeb')
        self.assertLess(len(datos), 64 << 10)
        with wave.open(sonido) as lectura:
            self.assertEqual((lectura.getnchannels(), lectura.getsampwidth(), lectura.getframerate(),
                              lectura.getnframes()), (1, 2, 48000, 4 * 48000))

    def test_bytes_en_con_un_enlace_roto(self):
        handler = self.preparar()
        with open(os.path.join(self.carpeta, 'datos'), 'wb') as fichero:
            fichero.write(b'x' * 1000)
        os.symlink('no-existe-12345', os.path.join(self.carpeta, 'SingletonLock'))
        self.assertGreaterEqual(handler.bytes_en(self.carpeta), 1000, 'el enlace roto no tumba la cuenta')

    def test_la_limpieza_corre_aunque_falle_la_evidencia(self):
        handler = self.preparar()
        with mock.patch.object(handler, 'bytes_en', side_effect=FileNotFoundError(2, 'enlace roto')):
            respuesta, _ = self.humo(handler)  # self.humo comprueba que /tmp/craft queda limpio
        self.assertFalse(respuesta['ok'])
        self.assertIn('recibo incompleto: FileNotFoundError: [Errno 2] enlace roto', respuesta['fallos'])
        self.assertIn('limpiar', respuesta['fases'])


class SinGuardian(Base):
    @unittest.skipIf(LINUX_ARM, 'en Linux aarch64 el guardián sí lanza')
    def test_fuera_de_linux_no_lanza_nada(self):
        respuesta, log = self.humo(self.preparar())
        self.assertFalse(respuesta['ok'] or log['ok'] or log['mp4Ok'])
        self.assertIsNone(respuesta['aislamientoRed'])
        self.assertEqual(len(respuesta['fallos']), 2, respuesta['fallos'])
        self.assertTrue(respuesta['fallos'][0].startswith('no se lanza filmcraft-cli: sin sonda de red (sin filtro: '
                                                          'plataforma'), respuesta['fallos'])
        self.assertTrue(respuesta['fallos'][1].startswith('limpieza sin verificar: sesiones None, procesos que quedan '
                                                          'sin /proc'), respuesta['fallos'])
        self.assertEqual((respuesta['procesos'], respuesta['cleanupVerified']), (None, False))
        self.assertEqual(list(respuesta['fases']), ['red', 'limpiar', 'total'])
        self.assertEqual((respuesta['hijo']['salidas'], respuesta['hijo']['log']), (None, []))
        self.assertEqual((respuesta['tmp']['ajenos'], respuesta['tmp']['quedan']), ([], []))


@unittest.skipUnless(LINUX_ARM, SOLO_ARM)
class ConGuardian(Base):
    def comprobar_bien(self, respuesta, log, aislamiento):
        self.assertTrue(respuesta['ok'], respuesta['fallos'])
        self.assertEqual((respuesta['aislamientoRed'], log['aislamientoRed'], log['mp4Ok']),
                         (aislamiento, aislamiento, True))
        self.assertEqual(list(respuesta['fases']), FASES)
        self.assertEqual((respuesta['completed'], respuesta['projectReopened'], respuesta['offlineMedia'],
                          respuesta['cleanupVerified'], respuesta['childNoNetwork']), (True, True, [], True, True))
        self.assertEqual((respuesta['hijo']['salidas'], respuesta['hijo']['finales']), ([0, 0], ['entrada', 'entrada']))
        self.assertEqual(respuesta['credenciales']['prctlDumpable'], 'puesto')
        if os.getuid() != 0:  # el padre sin volcado: el hijo, con el mismo uid, no lee su entorno
            self.assertEqual(respuesta['credenciales']['aislamientoCredenciales'], 'cerrado', respuesta['credenciales'])
        self.assertEqual(respuesta['procesos'], {'nuevos': [], 'quedan': []})
        self.assertNotEqual(respuesta['redHijo']['dns'], 'resuelve')
        self.assertGreater(respuesta['hijo']['rssPicoBytes'], 1 << 20)
        self.assertGreaterEqual(respuesta['hijo']['hilosPico'], 1)
        self.assertEqual(respuesta['mp4']['video']['muestras'], 96)
        self.assertTrue(respuesta['proyecto']['soloWork'])
        self.assertGreater(respuesta['tmp']['bytesPico'], 100_000)
        self.assertEqual((respuesta['tmp']['ajenos'], respuesta['tmp']['quedan']), ([], []))
        texto = '\n'.join(respuesta['hijo']['log'])
        self.assertIn('montar: 2026-11-24T00:00:00Z INFO filmcraft_automation', texto)
        self.assertNotIn('iVBORw0KGgo', texto)
        self.assertNotIn('UONIFY-GUARDIA', texto)
        self.assertLess(len(json.dumps(respuesta)), 16 << 10, 'un recibo pequeño')

    def test_humo_con_filtro(self):
        respuesta, log = self.humo(self.preparar())
        self.comprobar_bien(respuesta, log, 'seccomp')
        self.assertEqual((respuesta['redHijo']['tcp'], respuesta['redHijo']['tcp6'], respuesta['redHijo']['dnsCrudo']),
                         ('eperm', 'eperm', {'127.0.0.1 tcp': 'eperm', '127.0.0.1 udp': 'eperm'}))

    def test_humo_y_ping_en_la_lambda_simulada(self):  # sin filtro; los TCP no tienen ruta y el DNS se rechaza
        self.preparar()
        respuesta, log = en_lambda(self.copia(), 'humo')
        self.comprobar_bien(respuesta, log, 'red-privada')
        self.assertEqual(respuesta['aislamientoDetalle'], 'prctl(PR_SET_SECCOMP) errno 1')
        self.assertEqual((respuesta['redHijo']['tcp'], respuesta['redHijo']['tcp6'], respuesta['redHijo']['dnsCrudo']),
                         ('errno 101', 'errno 101', {'127.0.0.1 tcp': 'rechazo', '127.0.0.1 udp': 'rechazo'}))
        respuesta, log = en_lambda(self.copia(), 'ping')
        self.assertEqual((respuesta['ok'], respuesta['filmcraftExit'], respuesta['aislamientoRed'],
                          respuesta['aislamientoDetalle'], respuesta['childNoNetwork']),
                         (True, 0, 'red-privada', 'prctl(PR_SET_SECCOMP) errno 1', True))

    def test_en_la_lambda_simulada_con_red_no_se_lanza_filmcraft(self):  # el caso de hoy: función aún sin VPC
        self.preparar()
        with socket.socket() as escucha:  # la «IP pública» de la sonda: un puerto local que acepta conexiones
            escucha.bind(('127.0.0.1', 0))
            escucha.listen(4)
            ruta = self.copia(SONDA_DESTINO=('127.0.0.1', escucha.getsockname()[1]))
            humo, log_humo = en_lambda(ruta, 'humo')
            ping, log_ping = en_lambda(ruta, 'ping')
        self.assertFalse(log_humo['ok'] or log_humo['mp4Ok'])
        self.no_lanza(humo, TIENE_RED)
        self.assertEqual((humo['aislamientoRed'], humo['childNoNetwork'], humo['redHijo']['tcp']),
                         ('red-privada', False, 'conecta'))
        self.assertEqual((ping['ok'], ping['filmcraftExit'], ping['filmcraftVersion'], ping['aislamientoRed']),
                         (False, None, None, 'red-privada'), 'sin prueba de que el hijo no sale, el ping sale mal')
        self.assertEqual(ping['filmcraftError'], f'no se lanza: {TIENE_RED}')
        self.assertFalse(ping['childNoNetwork'] or log_ping['childNoNetwork'], 'sin filtro ni VPC, el hijo tiene red')

    def test_ipv6_que_conecta_no_lanza(self):
        self.preparar()
        try:
            escucha = socket.socket(socket.AF_INET6)
            escucha.bind(('::1', 0))
        except OSError as error:
            self.skipTest(f'sin IPv6 en el loopback: {error}')
        with escucha:
            escucha.listen(4)
            humo, _ = en_lambda(self.copia(SONDA_DESTINO6=('::1', escucha.getsockname()[1])), 'humo')
        self.no_lanza(humo, 'el hijo tendría red por IPv6 (tcp6 conecta): falta la VPC sin salida')
        self.assertEqual((humo['redHijo']['tcp'], humo['redHijo']['tcp6'], humo['childNoNetwork']),
                         ('errno 101', 'conecta', False))

    def test_con_filtro_un_dns_que_resuelve_no_frena_pero_el_ok_si(self):  # resolver por AF_UNIX o /etc/hosts
        respuesta, log = self.humo(cargar(self.carpeta, *filmcraft_falso.escribir(
            os.path.join(self.carpeta, 'bin')), SONDA_NOMBRE='localhost'))
        self.assertEqual((respuesta['aislamientoRed'], respuesta['redHijo']['dns'], respuesta['childNoNetwork']),
                         ('seccomp', 'resuelve', False))
        self.assertEqual((respuesta['completed'], respuesta['hijo']['salidas']), (True, [0, 0]), 'se lanzó')
        self.assertFalse(respuesta['ok'] or log['ok'])
        self.assertEqual(len(respuesta['fallos']), 1, respuesta['fallos'])
        self.assertTrue(respuesta['fallos'][0].startswith('el hijo no está sin red (childNoNetwork False)'))

    def test_dns_que_resuelve_no_lanza(self):  # el filtro DNS de la VPC falta: consulta cruda, resolv.conf o getaddrinfo
        self.preparar()
        dns = DnsFalso('resuelve')
        self.addCleanup(dns.cerrar)
        resolv = os.path.join(self.carpeta, 'resolv.conf')
        with open(resolv, 'w', encoding='ascii') as fichero:
            fichero.write('# como /etc/resolv.conf\nsearch ejemplo.invalid\nnameserver 127.0.0.1\noptions ndots:1\n')
        casos = (({'SONDA_PUERTO_DNS': dns.puerto}, {'127.0.0.1 tcp': 'resuelve', '127.0.0.1 udp': 'resuelve'}),
                 ({'SONDA_PUERTO_DNS': dns.puerto, 'SONDA_DNS': (), 'SONDA_RESOLV': resolv},
                  {'127.0.0.1 tcp': 'resuelve', '127.0.0.1 udp': 'resuelve'}),
                 ({'SONDA_NOMBRE': 'localhost'}, {'127.0.0.1 tcp': 'rechazo', '127.0.0.1 udp': 'rechazo'}))
        for cambios, crudo in casos:
            with self.subTest(cambios=cambios):
                humo, _ = en_lambda(self.copia(**cambios), 'humo')
                self.no_lanza(humo, SIN_DNS)
                self.assertEqual((humo['childNoNetwork'], humo['redHijo']['dnsResuelve'], humo['redHijo']['dnsCrudo']),
                                 (False, True, crudo))
        self.assertTrue(dns.vistas, 'las consultas llegaron al DNS falso')
        ping, log = en_lambda(self.copia(SONDA_PUERTO_DNS=dns.puerto), 'ping')
        self.assertEqual((ping['ok'], log['ok'], ping['filmcraftExit'], ping['filmcraftError']),
                         (False, False, None, f'no se lanza: {SIN_DNS}'))

    def test_dns_con_nxdomain_o_mudo_si_lanza(self):  # NXDOMAIN y plazo cuentan como «falla»
        self.preparar()
        for modo, esperado in (('nxdomain', 'nxdomain'), ('calla', 'plazo')):
            with self.subTest(modo=modo):
                dns = DnsFalso(modo)
                self.addCleanup(dns.cerrar)
                humo, log = en_lambda(self.copia(SONDA_PUERTO_DNS=dns.puerto), 'humo')
                self.comprobar_bien(humo, log, 'red-privada')
                self.assertEqual(humo['redHijo']['dnsCrudo'], {'127.0.0.1 tcp': esperado, '127.0.0.1 udp': esperado})

    def test_sin_volcado_lanza_y_las_credenciales_dicen_abierto(self):  # decisión (c): en F2 no frena
        self.preparar()
        humo, _ = en_lambda(self.copia(), 'humo', filtro=FILTRO_SIN_VOLCADO)
        self.assertTrue(humo['ok'], humo['fallos'])
        credenciales = humo['credenciales']
        self.assertEqual(credenciales['prctlDumpable'], 'errno 1')
        self.assertTrue(credenciales['aislamientoCredenciales'].startswith('abierto (PR_SET_DUMPABLE errno 1'),
                        credenciales)
        if os.getuid() != 0:
            self.assertEqual(credenciales['environPadre'], 'legible')
            self.assertIn('el hijo lee el environ del padre', credenciales['aislamientoCredenciales'])

    def test_criterios_del_humo(self):
        casos = {'codec': ('hvc1', 'el MP4 no pasa mp4_check: el vídeo es hvc1'),
                 'ruta_tmp': (True, 'el .fcproj guarda rutas fuera de'),
                 'salida': (1, 'filmcraft-cli no acabó con 0 en sus dos procesos: [1, 1]'),
                 'offline': (True, 'offlineMedia no está vacío')}
        for clave, (valor, texto) in casos.items():
            with self.subTest(clave=clave):
                respuesta, log = self.humo(self.preparar(**{clave: valor}))
                self.assertFalse(respuesta['ok'] or log['ok'])
                self.assertTrue(any(texto in x for x in respuesta['fallos']), respuesta['fallos'])
                self.assertTrue(respuesta['cleanupVerified'], 'falle lo que falle, limpia y lo verifica')

    def test_lo_que_deja_fuera_de_su_carpeta_se_anota_y_se_borra(self):
        respuesta, _ = self.humo(self.preparar(suelto=True))
        self.assertTrue(respuesta['ok'], respuesta['fallos'])
        self.assertEqual(len(respuesta['tmp']['ajenos']), 2, 'uno por proceso del motor')
        self.assertTrue(all(x.startswith('suelto-') for x in respuesta['tmp']['ajenos']))
        self.assertEqual(respuesta['tmp']['quedan'], [])
        self.assertFalse([x for x in os.listdir(self.carpeta) if x.startswith('suelto-')])

    def test_un_enlace_roto_no_deja_sin_recibo(self):  # como el SingletonLock de Chromium
        respuesta, _ = self.humo(self.preparar(enlace=True))
        self.assertTrue(respuesta['ok'], respuesta['fallos'])
        self.assertGreater(respuesta['tmp']['bytesPico'], 100_000)

    def ruta_del_pid(self):
        """Dónde deja el nieto su pid: fuera de la carpeta del humo, que borra lo nuevo que encuentra."""
        otra = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, otra, True)
        return os.path.join(otra, 'nieto.pid')

    def nieto(self, ruta):
        with open(ruta, encoding='ascii') as fichero:
            pid = int(fichero.read())
        self.addCleanup(self.recoger, pid)
        return pid

    @staticmethod
    def recoger(pid):  # si quedó colgando de este proceso (en docker es PID 1), se mata y se recoge
        for paso in (lambda: os.kill(pid, signal.SIGKILL), lambda: os.waitpid(pid, os.WNOHANG)):
            try:
                paso()
            except (ProcessLookupError, ChildProcessError, PermissionError):
                pass

    def test_un_nieto_que_sale_de_su_sesion_se_mata(self):
        ruta = self.ruta_del_pid()
        respuesta, _ = self.humo(self.preparar(escapa=ruta))
        pid = self.nieto(ruta)
        self.assertFalse(vivo(pid), 'oráculo propio (/proc): el nieto escapado ya no vive')
        self.assertTrue(respuesta['ok'], respuesta['fallos'])
        self.assertEqual(respuesta['procesos'], {'nuevos': [{'pid': pid, 'nombre': 'sleep'}], 'quedan': []})
        self.assertTrue(respuesta['cleanupVerified'])

    def test_si_un_proceso_nuevo_sigue_vivo_el_humo_falla(self):
        ruta = self.ruta_del_pid()
        handler = self.preparar(escapa=ruta)
        with mock.patch.object(handler.exec_guard, 'matar', lambda pid: None):  # como si no se dejara matar
            respuesta, log = self.humo(handler)
        pid = self.nieto(ruta)
        self.assertTrue(vivo(pid), 'sin matar, el nieto sigue vivo')
        self.assertFalse(respuesta['ok'] or log['ok'] or respuesta['cleanupVerified'])
        self.assertEqual(respuesta['procesos']['quedan'], [pid])
        self.assertIn(f'limpieza sin verificar: sesiones [True, True], procesos que quedan [{pid}], restos en /tmp []',
                      respuesta['fallos'])


if __name__ == '__main__':
    unittest.main()
