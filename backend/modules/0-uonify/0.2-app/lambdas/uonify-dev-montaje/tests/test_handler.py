"""Pruebas del handler del motor (F2, pasos 4 y 7): arranque, esquema, ping y la sonda, con un filmcraft-cli simulado.

Corren en la CI (job pruebas de uonify-montaje-medida.yml, en ubuntu-24.04-arm, con python3 -I -m unittest
discover) y en un Mac. handler.py se carga desde una copia (apoyo.py) con el binario simulado, su carpeta de
trabajo en una carpeta temporal y la sonda local (SONDA_LOCAL). Lo que solo existe en Linux aarch64 (el filtro
seccomp en el kernel y el execve del binario) se salta en otras plataformas; la lógica de los filtros se prueba
en test_guardia.py. Sin AWS ni red: la sonda solo toca la máquina.
"""
import contextlib
import importlib.util
import io
import json
import os
import platform
import shutil
import signal
import sys
import tempfile
import unittest
from unittest import mock

from apoyo import AQUI, LINEAS, LINUX_ARM, SHA_REAL, SOLO_ARM, cargar, simulado, vivo

PING = {'evento': 'ping'}
CLAVES = {'ok', 'evento', 'binarySha256', 'binaryShaMatches', 'filmcraftVersion', 'filmcraftExit', 'filmcraftMs',
          'filmcraftError', 'aislamientoRed', 'aislamientoDetalle', 'childNoNetwork', 'redHijo', 'credenciales',
          'procesos', 'cpuPart', 'cpus', 'memoryMb', 'tmpFreeBytes', 'tmpTotalBytes', 'devShm', 'glibc', 'python',
          'uid', 'afinidad'}
SIN_SALIDA = ('eperm', 'plazo', 'errno 101', 'errno 113')
SIN_SALIDA6 = SIN_SALIDA + ('errno 97', 'errno 99')  # IPv6: además sin IPv6 en el kernel o sin dirección IPv6
# El primer ping en Lambda dentro de la VPC sin salida (run 45524766594, 25-11): la sonda no salió por ninguna vía,
# pero tcp6 dio errno 99 (la función no tiene dirección IPv6) y filmcraft-cli no se lanzó. Lo que imprimió la sonda,
# su marca y lo que el recibo trajo de ella.
MARCA_LAMBDA = 'UONIFY-GUARDIA aislamiento red-privada: prctl(PR_SET_NO_NEW_PRIVS) errno 1\n'
CRUDO_25_11 = {'169.254.100.5 tcp': 'nxdomain', '169.254.100.5 udp': 'nxdomain', '169.254.169.253 tcp': 'nxdomain',
               '169.254.169.253 udp': 'nxdomain'}
SONDA_25_11 = {'environ': 'legible', 'pid1': 'errno 13', 'pid1Aws': [], 'tcp': 'plazo', 'tcp6': 'errno 99',
               'dns': 'falla -2', 'crudo': CRUDO_25_11}
RECIBO_25_11 = {'redHijo': {'tcp': 'plazo', 'tcp6': 'errno 99', 'dns': 'falla -2', 'dnsCrudo': CRUDO_25_11,
                            'dnsResuelve': False, 'ms': 3199},
                'credenciales': {'prctlDumpable': 'errno 1', 'environPadre': 'legible', 'environPid1': 'errno 13',
                                 'clavesAwsPid1': [], 'aislamientoCredenciales':
                                 'abierto (PR_SET_DUMPABLE errno 1; el hijo lee el environ del padre)'},
                'aislamientoRed': 'red-privada', 'aislamientoDetalle': 'prctl(PR_SET_NO_NEW_PRIVS) errno 1'}


class Base(unittest.TestCase):
    def setUp(self):
        self.carpeta = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.carpeta, True)
        self.binario, self.sha = simulado(os.path.join(self.carpeta, 'bin'))
        self.handler = cargar(self.carpeta, self.binario, self.sha)

    def manejar(self, evento, entorno=None, handler=None):
        with mock.patch.dict(os.environ, entorno or {}), contextlib.redirect_stdout(io.StringIO()) as log:
            respuesta = (handler or self.handler).manejar(evento, None)
        lineas = log.getvalue().splitlines()
        self.assertEqual(len(lineas), 1, 'una sola línea de log por invocación')
        return respuesta, json.loads(lineas[0])

    def ejecutado(self):
        return os.path.exists(os.path.join(self.carpeta, 'bin', 'ejecutado'))


class Arranque(Base):
    def test_constantes_de_produccion_coherentes(self):
        fuente = (AQUI / 'handler.py').read_text(encoding='utf-8')
        for linea in LINEAS.values():
            self.assertEqual(fuente.count(linea), 1, linea)
        spec = importlib.util.spec_from_file_location('descarga_constantes', AQUI / 'descargar_filmcraft.py')
        descarga = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(descarga)
        self.assertEqual(descarga.SHA256_CLI, SHA_REAL)
        self.assertIn(('bin/filmcraft-cli', 0o555), descarga.EXTRAER.values())
        receta = (AQUI / 'Dockerfile').read_text(encoding='utf-8')
        self.assertIn('COPY --from=filmcraft /salida/ /opt/filmcraft/\n', receta)
        self.assertIn('COPY handler.py exec_guard.py driver.py mp4_check.py sonda.py montaje.py contrato.py '
                      'transporte.py tapa.py ./\n', receta)
        self.assertIn('CMD ["handler.manejar"]\n', receta)
        self.assertIn('&& ln -s /tmp/craft/work /work \\\n', receta, '/work, enlace de root a /tmp/craft/work')
        self.assertLess(receta.index('ln -s /tmp/craft/work /work'), receta.index('USER 10001:10001'))
        api = (AQUI.parent.parent / 'Dockerfile').read_text(encoding='utf-8')
        base_api = [x.split()[1] for x in api.splitlines() if x.startswith('FROM ')]
        bases = {x.split()[1] for x in receta.splitlines() if x.startswith('FROM ')}
        self.assertEqual(len(base_api), 1)
        self.assertEqual(bases, set(base_api), 'el motor usa la misma base, por digest, que la API')

    def test_arranca_con_la_huella_correcta_sin_lanzar_nada(self):
        self.assertEqual(self.handler.HUELLA_AL_ARRANCAR, self.sha)
        self.assertFalse(self.ejecutado())

    def test_no_arranca_con_otra_huella(self):
        with self.assertRaisesRegex(RuntimeError, 'HUELLA DISTINTA'):
            cargar(self.carpeta, self.binario, SHA_REAL)

    def test_no_arranca_sin_binario(self):
        with self.assertRaises(FileNotFoundError):
            cargar(self.carpeta, os.path.join(self.carpeta, 'no-existe'), SHA_REAL)


class Esquema(Base):
    def test_otros_eventos_no_leen_ni_lanzan_nada(self):
        malos = (None, [], 'ping', 7, {}, {'evento': 'MONTAJE'}, {'evento': 'PING'}, {'evento': 'Humo'},
                 {'evento': ['ping']}, {'evento': {'humo': 1}}, {'evento': 'ping', 'extra': 1},
                 {'evento': 'humo', 'extra': 1}, {'Evento': 'ping'}, {'evento': 'despertar'})
        with mock.patch.object(self.handler, 'huella', side_effect=AssertionError('no lee el binario')), \
                mock.patch.object(self.handler.exec_guard.subprocess, 'Popen',
                                  side_effect=AssertionError('no lanza nada')):
            for evento in malos:
                with self.subTest(evento=evento):
                    respuesta, log = self.manejar(evento)
                    self.assertEqual(set(respuesta), {'ok', 'error', 'mensaje'})
                    self.assertEqual((respuesta['ok'], respuesta['error']), (False, 'esquema'))
                    self.assertEqual(log, {'evento': None, 'ok': False, 'error': 'esquema'})
        self.assertFalse(os.path.exists(os.path.join(self.carpeta, 'craft')), 'ni toca la carpeta de trabajo')

    def test_un_montaje_que_no_cumple_el_contrato_se_rechaza_sin_leer_ni_lanzar_nada(self):
        with mock.patch.object(self.handler, 'huella', side_effect=AssertionError('no lee el binario')), \
                mock.patch.object(self.handler.exec_guard.subprocess, 'Popen',
                                  side_effect=AssertionError('no lanza nada')):
            for evento in ({'evento': 'montaje'}, {'evento': 'montaje', 'extra': 1}):
                with self.subTest(evento=evento):
                    respuesta, log = self.manejar(evento)
                    self.assertEqual((respuesta['estado'], respuesta['ok'], respuesta['subidaRecibo']),
                                     ('rechazado', False, None))
                    self.assertEqual(respuesta['fallos'], ['evento: faltan claves'])
                    self.assertEqual(log, {'evento': 'montaje', 'estado': 'rechazado', 'ok': False,
                                           'ms': respuesta['fases']['total'], 'reciboSubido': False})
        self.assertFalse(os.path.exists(os.path.join(self.carpeta, 'craft')), 'ni toca la carpeta de trabajo')


class Ping(Base):
    def test_ping(self):
        entorno = {'AWS_LAMBDA_FUNCTION_MEMORY_SIZE': '3008', 'AWS_ACCESS_KEY_ID': 'FALSA',
                   'AWS_LAMBDA_RUNTIME_API': '127.0.0.1:9001'}
        respuesta, log = self.manejar(PING, entorno)
        self.assertEqual(set(respuesta), CLAVES)
        self.assertEqual((respuesta['evento'], respuesta['binarySha256'], respuesta['binaryShaMatches']),
                         ('ping', self.sha, True))
        self.assertEqual((respuesta['memoryMb'], respuesta['python'], respuesta['uid']),
                         (3008, platform.python_version(), os.getuid()))
        self.assertGreater(respuesta['tmpTotalBytes'], 0)
        self.assertIsInstance(respuesta['devShm'], bool)
        self.assertLess(len(json.dumps(respuesta)), 4096, 'un JSON pequeño')
        self.assertEqual(set(log), {'evento', 'ok', 'binaryShaMatches', 'aislamientoRed', 'filmcraftExit',
                                    'childNoNetwork'})
        self.assertFalse(os.path.exists(os.path.join(self.carpeta, 'craft')), 'el ping deja /tmp/craft limpio')
        if LINUX_ARM:  # el filtro entra (CI y docker): el hijo no tiene red y ningún paquete sale de la máquina
            self.assertTrue(respuesta['ok'], 'la huella y el hijo sin red')
            self.assertEqual((respuesta['filmcraftVersion'], respuesta['filmcraftExit'], respuesta['aislamientoRed']),
                             ('filmcraft-cli 0.9.0', 0, 'seccomp'))
            self.assertIsNone(respuesta['filmcraftError'])
            red = respuesta['redHijo']
            self.assertEqual((red['tcp'], red['tcp6'], red['dnsCrudo'], red['dnsResuelve']),
                             ('eperm', 'eperm', {'127.0.0.1 tcp': 'eperm', '127.0.0.1 udp': 'eperm'}, False))
            self.assertNotEqual(red['dns'], 'resuelve')
            self.assertTrue(respuesta['childNoNetwork'])
            self.assertEqual(respuesta['credenciales']['prctlDumpable'], 'puesto')
            if os.getuid() != 0:  # con el padre sin volcado, el hijo (mismo uid) no lee su entorno; root sí
                self.assertEqual(respuesta['credenciales']['aislamientoCredenciales'], 'cerrado',
                                 respuesta['credenciales'])
            self.assertEqual(respuesta['procesos'], {'nuevos': [], 'quedan': []})
            self.assertTrue(respuesta['glibc'].startswith('glibc '))
            self.assertTrue(self.ejecutado())
        else:  # sin el filtro ni Linux, la sonda no se lanza y el binario tampoco: el ping no sale bien
            self.assertFalse(respuesta['ok'] or log['ok'])
            self.assertEqual((respuesta['filmcraftVersion'], respuesta['filmcraftExit'], respuesta['childNoNetwork']),
                             (None, None, False))
            self.assertIsNone(respuesta['aislamientoRed'])
            self.assertTrue(respuesta['filmcraftError'].startswith('no se lanza: sin sonda de red (sin filtro'),
                            respuesta['filmcraftError'])
            self.assertIn('sin filtro', respuesta['redHijo']['error'])
            self.assertEqual(respuesta['credenciales']['aislamientoCredenciales'],
                             'abierto (PR_SET_DUMPABLE sin Linux; sin sonda del hijo)')
            self.assertIsNone(respuesta['procesos'], 'sin /proc no hay foto de procesos')
            self.assertFalse(self.ejecutado(), 'sin filtro no se lanza el binario')

    def test_si_el_lanzador_no_arranca_el_ping_sale_mal_sin_excepcion(self):
        with mock.patch.object(self.handler.exec_guard.subprocess, 'Popen',
                               side_effect=BlockingIOError(11, 'sin procesos')):
            respuesta, log = self.manejar(PING)
        self.assertFalse(respuesta['ok'] or log['ok'], 'sin sonda no hay prueba de que el hijo no sale')
        self.assertEqual((respuesta['filmcraftExit'], respuesta['childNoNetwork'], respuesta['filmcraftError']),
                         (None, False, 'no se lanza: sin sonda de red (no se pudo lanzar: BlockingIOError)'))
        self.assertEqual(respuesta['redHijo']['error'], 'no se pudo lanzar: BlockingIOError')
        self.assertIn('sin sonda del hijo', respuesta['credenciales']['aislamientoCredenciales'])

    def test_bloqueo_falla_cerrado(self):  # filmcraft-cli solo se lanza si la sonda prueba que el hijo no sale
        def datos(aislamiento='red-privada', **red):
            return {'aislamientoRed': aislamiento,
                    'redHijo': {'tcp': 'plazo', 'tcp6': 'errno 101', 'dns': 'falla -2', 'dnsResuelve': False, **red}}
        bloqueo = self.handler.bloqueo
        self.assertEqual((self.handler.TCP_SIN_SALIDA, self.handler.TCP6_SIN_SALIDA), (SIN_SALIDA, SIN_SALIDA6))
        for tcp in SIN_SALIDA:
            for tcp6 in SIN_SALIDA6:
                self.assertIsNone(bloqueo(datos(tcp=tcp, tcp6=tcp6)), (tcp, tcp6))
        for tcp in ('conecta', 'rechazo', 'errno 13', 'errno 97', 'errno 99', 'error OSError'):  # IPv4: 97 y 99 no
            self.assertEqual(bloqueo(datos(tcp=tcp)), f'el hijo tendría red (tcp {tcp}): falta la VPC sin salida')
        for tcp6 in ('conecta', 'rechazo', 'errno 13', 'errno 111', 'error OSError'):
            self.assertEqual(bloqueo(datos(tcp6=tcp6)),
                             f'el hijo tendría red por IPv6 (tcp6 {tcp6}): falta la VPC sin salida')
        sin_dns = 'el hijo resolvería nombres (dns resuelve): falta el filtro DNS de la VPC'
        for aislamiento in ('red-privada', None):
            self.assertEqual(bloqueo(datos(aislamiento, dnsResuelve=True)), sin_dns)
            self.assertEqual(bloqueo(datos(aislamiento, dnsResuelve=None)), sin_dns, 'sin dato, no se lanza')
        self.assertIsNone(bloqueo(datos('seccomp', dnsResuelve=True)), 'con el filtro, el DNS no frena el lanzamiento')
        self.assertEqual(bloqueo({'redHijo': {'error': 'la sonda salió con 1'}}),
                         'sin sonda de red (la sonda salió con 1)')
        self.assertEqual(bloqueo({'redHijo': None}), 'sin sonda de red (None)')
        self.assertEqual(bloqueo(datos(tcp6=None)), 'sin sonda de red (None)')

    def test_credenciales(self):
        cerrado = self.handler.credenciales('puesto', {'environ': 'errno 13', 'pid1': 'errno 13', 'pid1Aws': []})
        self.assertEqual(cerrado, {'prctlDumpable': 'puesto', 'environPadre': 'errno 13', 'environPid1': 'errno 13',
                                   'clavesAwsPid1': [], 'aislamientoCredenciales': 'cerrado'})
        abierto = self.handler.credenciales('errno 1', {'environ': 'legible', 'pid1': 'legible',
                                                        'pid1Aws': ['AWS_ACCESS_KEY_ID', 'AWS_SESSION_TOKEN']})
        self.assertEqual(abierto['aislamientoCredenciales'],
                         'abierto (PR_SET_DUMPABLE errno 1; el hijo lee el environ del padre; /proc/1/environ trae '
                         'AWS_ACCESS_KEY_ID, AWS_SESSION_TOKEN)')
        self.assertEqual(self.handler.credenciales('puesto', {'environ': 'errno 13', 'pid1': 'legible'})
                         ['aislamientoCredenciales'], 'cerrado', 'un PID 1 legible sin claves AWS_ no abre nada')

    def test_red_lee_la_sonda(self):  # sin lanzar nada: lo que imprimiría la sonda y cómo lo juzga red()
        def red(salida, errores='UONIFY-GUARDIA aislamiento red-privada: prctl(PR_SET_SECCOMP) errno 1\n'):
            with mock.patch.object(self.handler.exec_guard, 'lanzar', return_value=(0, salida, errores, 5)) as lanzar:
                datos = self.handler.red()
            orden, trabajo, plazo = lanzar.call_args[0]
            self.assertEqual((orden[1:5], orden[4], trabajo, plazo),
                             (['-I', '-S', '-c', self.handler.sonda.SONDA], self.handler.sonda.SONDA,
                              self.handler.TRABAJO, 10), 'la sonda, por el guardián y con 10 s de plazo duro')
            ajustes = json.loads(orden[5])
            self.assertEqual({k: ajustes[k] for k in ('pid1', 'plazoTcp', 'plazoDns', 'plazoTotal', 'v4', 'puertoDns')},
                             {'pid1': '/proc/1/environ', 'plazoTcp': 3.0, 'plazoDns': 1.0, 'plazoTotal': 4.0,
                              'v4': ['224.0.0.1', 443], 'puertoDns': 9})
            return datos
        base = {'environ': 'errno 13', 'pid1': 'errno 13', 'pid1Aws': [], 'tcp': 'plazo', 'tcp6': 'errno 101',
                'dns': 'falla -2', 'crudo': {'169.254.169.253 udp': 'nxdomain', '169.254.169.253 tcp': 'plazo'}}
        datos = red('sonda ' + json.dumps(base) + '\n')
        self.assertEqual((datos['childNoNetwork'], datos['aislamientoRed'], datos['redHijo']['dnsResuelve']),
                         (True, 'red-privada', False))
        for cambio in ({'dns': 'resuelve'}, {'crudo': {'10.0.0.2 tcp': 'resuelve', '10.0.0.2 udp': 'plazo'}}):
            datos = red('sonda ' + json.dumps({**base, **cambio}) + '\n')
            self.assertEqual((datos['childNoNetwork'], datos['redHijo']['dnsResuelve']), (False, True), cambio)
            self.assertEqual(self.handler.bloqueo(datos), self.handler.SIN_DNS)
        for salida in ('', 'sonda {roto\n', 'sonda []\n', 'sonda ' + json.dumps({**base, 'tcp6': None}) + '\n'):
            datos = red(salida, 'UONIFY-GUARDIA sin filtro: prctl(PR_SET_SECCOMP) errno 22\n')
            self.assertEqual((datos['childNoNetwork'], datos['redHijo']['error']),
                             (False, 'sin filtro: prctl(PR_SET_SECCOMP) errno 22'), salida)

    def ping_con(self, sonda):
        """Ping como en Lambda, sin lanzar nada: la sonda imprime sonda y, si llega, filmcraft-cli --version contesta.
        (respuesta, línea de log, veces que se lanzó un hijo)."""
        salidas = iter([(0, 'sonda ' + json.dumps(sonda) + '\n', MARCA_LAMBDA, 3199),
                        (0, 'filmcraft-cli 0.9.0\n', MARCA_LAMBDA, 40)])
        with mock.patch.object(self.handler.exec_guard, 'lanzar', side_effect=lambda *_: next(salidas)) as lanzar, \
                mock.patch.object(self.handler.exec_guard, 'blindar_padre', return_value='errno 1'):
            respuesta, log = self.manejar(PING)
        return respuesta, log, lanzar.call_count

    def test_el_ping_del_25_11_daria_el_hijo_sin_red(self):  # la salida real de la sonda, con tcp6 errno 99
        respuesta, log, lanzados = self.ping_con(SONDA_25_11)
        self.assertEqual(lanzados, 2, 'la sonda y, con ella en verde, filmcraft-cli --version')
        self.assertEqual((respuesta['ok'], respuesta['childNoNetwork'], log['ok'], log['childNoNetwork']),
                         (True, True, True, True))
        self.assertEqual({k: respuesta[k] for k in RECIBO_25_11}, RECIBO_25_11, 'la sonda dice lo mismo que en Lambda')
        self.assertEqual((respuesta['filmcraftVersion'], respuesta['filmcraftExit'], respuesta['filmcraftError']),
                         ('filmcraft-cli 0.9.0', 0, None))

    def test_tcp6_con_errno_97_o_99_lanza_y_tcp_no(self):  # 97 y 99 solo cuentan como sin salida en IPv6
        for tcp, tcp6 in (('plazo', 'errno 97'), ('plazo', 'errno 99'), ('errno 101', 'errno 97')):
            with self.subTest(tcp=tcp, tcp6=tcp6):
                respuesta, _, lanzados = self.ping_con({**SONDA_25_11, 'tcp': tcp, 'tcp6': tcp6})
                self.assertEqual((lanzados, respuesta['ok'], respuesta['childNoNetwork'], respuesta['filmcraftExit']),
                                 (2, True, True, 0))
        for tcp in ('errno 99', 'errno 97'):
            with self.subTest(tcp=tcp):
                respuesta, log, lanzados = self.ping_con({**SONDA_25_11, 'tcp': tcp})
                self.assertEqual((lanzados, respuesta['ok'], log['ok'], respuesta['childNoNetwork']),
                                 (1, False, False, False), 'solo la sonda: filmcraft-cli no se lanza')
                self.assertEqual((respuesta['filmcraftExit'], respuesta['filmcraftError']),
                                 (None, f'no se lanza: el hijo tendría red (tcp {tcp}): falta la VPC sin salida'))

    def test_binario_cambiado_despues_de_arrancar(self):
        os.chmod(self.binario, 0o755)
        with open(self.binario, 'w', encoding='utf-8') as fichero:
            fichero.write('#!/bin/sh\necho otro\n')
        with mock.patch.object(self.handler.exec_guard.subprocess, 'Popen',
                               side_effect=AssertionError('no lanza nada')):
            respuesta, _ = self.manejar(PING)
            humo, log = self.manejar({'evento': 'humo'})
        self.assertFalse(respuesta['binaryShaMatches'] or respuesta['ok'])
        self.assertEqual(respuesta['filmcraftError'], 'huella distinta: no se lanza')
        self.assertFalse(humo['ok'] or humo['binaryShaMatches'] or log['ok'])
        self.assertEqual(humo['fallos'], ['huella distinta: no se lanza'])

    def test_cpu_part(self):
        cpuinfo = os.path.join(self.carpeta, 'cpuinfo')
        with open(cpuinfo, 'w', encoding='ascii') as fichero:
            fichero.write('processor\t: 0\nCPU implementer\t: 0x41\nCPU part\t: 0xd40\n\nprocessor\t: 1\n'
                          'CPU part\t: 0xd40\n')
        self.assertEqual(self.handler.cpu_part(cpuinfo), ['0xd40'])
        self.assertEqual(self.handler.cpu_part(os.path.join(self.carpeta, 'no-existe')), [])

    def test_afinidad(self):  # SUPUESTO de E2: que la plataforma deja poner la afinidad que pide «nucleos»
        self.assertEqual(self.handler.afinidad(), 'admite' if hasattr(os, 'sched_setaffinity') else None)
        self.assertEqual(self.manejar(PING)[0]['afinidad'], self.handler.afinidad(), 'el ping la anota')
        with mock.patch.object(self.handler.os, 'sched_getaffinity', return_value={0}, create=True), \
                mock.patch.object(self.handler.os, 'sched_setaffinity', side_effect=PermissionError(1, 'no'),
                                  create=True) as poner:
            self.assertEqual(self.handler.afinidad(), 'errno 1')
        poner.assert_called_once_with(0, {0})  # los núcleos que ya tiene: no cambia nada


@unittest.skipUnless(LINUX_ARM, SOLO_ARM)
class PingEnLinuxArm(Base):
    def test_binario_que_no_se_puede_ejecutar(self):  # el lanzador lo dice; no se lo atribuye a filmcraft-cli
        binario, sha = simulado(os.path.join(self.carpeta, 'sin-permiso'))
        os.chmod(binario, 0o444)
        respuesta = cargar(self.carpeta, binario, sha).ping()
        self.assertEqual((respuesta['ok'], respuesta['filmcraftExit'], respuesta['aislamientoRed']),
                         (True, 96, 'seccomp'))
        self.assertIn('no se pudo ejecutar el binario', respuesta['filmcraftError'])

    def test_senal_del_binario(self):  # p. ej. SIGILL en una CPU sin las instrucciones que pide el binario
        binario, sha = simulado(os.path.join(self.carpeta, 'otro'), 'kill -ILL $$')
        respuesta = cargar(self.carpeta, binario, sha).ping()
        self.assertTrue(respuesta['ok'], 'la señal es un dato del recibo; el humo la decide')
        self.assertEqual(respuesta['filmcraftExit'], -signal.SIGILL)
        self.assertIn(f'señal {int(signal.SIGILL)}', respuesta['filmcraftError'])

    def test_un_nieto_que_sale_de_su_sesion_en_el_ping_se_mata(self):
        otra = tempfile.mkdtemp()  # fuera de la carpeta de trabajo, que el ping borra
        self.addCleanup(shutil.rmtree, otra, True)
        escapa, pid_en = os.path.join(otra, 'escapa.py'), os.path.join(otra, 'nieto.pid')
        with open(escapa, 'w', encoding='utf-8') as fichero:
            fichero.write('import subprocess, sys\nnada = subprocess.DEVNULL\n'  # sin heredar las tuberías del ping
                          'p = subprocess.Popen(["/bin/sleep", "300"], start_new_session=True, stdin=nada, stdout=nada, '
                          'stderr=nada)\nopen(sys.argv[1], "w").write(str(p.pid))\n')
        binario, sha = simulado(os.path.join(self.carpeta, 'escapa'),
                                f'{sys.executable} -I {escapa} {pid_en}\necho "filmcraft-cli 0.9.0"')
        respuesta = cargar(self.carpeta, binario, sha).ping()
        with open(pid_en, encoding='ascii') as fichero:
            pid = int(fichero.read())

        def recoger():  # si sigue vivo, se mata; si quedó colgando de este proceso (PID 1 en docker), se recoge
            for paso in (lambda: os.kill(pid, signal.SIGKILL), lambda: os.waitpid(pid, os.WNOHANG)):
                try:
                    paso()
                except (ProcessLookupError, ChildProcessError, PermissionError):
                    pass
        self.addCleanup(recoger)
        self.assertFalse(vivo(pid), 'oráculo propio (/proc): el nieto escapado ya no vive')
        self.assertEqual(respuesta['procesos'], {'nuevos': [{'pid': pid, 'nombre': 'sleep'}], 'quedan': []})
        self.assertEqual((respuesta['ok'], respuesta['filmcraftExit']), (True, 0))


if __name__ == '__main__':
    unittest.main()
