"""Pruebas del handler del motor (F2, paso 4) con un filmcraft-cli simulado, sin AWS ni red.

Corren en la CI (job pruebas de uonify-montaje-medida.yml, en ubuntu-24.04-arm, con python3 -I -m unittest
discover) y en un Mac (pytest o unittest). handler.py se carga desde una copia, en una carpeta temporal, con
BINARIO y SHA256_BINARIO cambiados por los del binario simulado: el código de producción no tiene ningún
interruptor de pruebas. Lo que solo existe en Linux aarch64 (el filtro seccomp en el kernel y el execve del
binario) se salta en otras plataformas; la lógica del filtro se prueba en todas con un intérprete de cBPF.
"""
import contextlib
import hashlib
import importlib.util
import io
import itertools
import json
import os
import pathlib
import platform
import shutil
import signal
import struct
import sys
import tempfile
import unittest
from unittest import mock

AQUI = pathlib.Path(__file__).resolve().parent.parent
LINUX_ARM = sys.platform == 'linux' and platform.machine() == 'aarch64'
SOLO_ARM = 'solo en Linux aarch64: la CI corre estas pruebas en ubuntu-24.04-arm'
SHA_REAL = 'fbcc344b985c4330c63f2e967e2e3c7be160c13b68c3dfd0861932e9949559aa'
LINEA_BINARIO = "BINARIO = '/opt/filmcraft/bin/filmcraft-cli'\n"
LINEA_SHA = f"SHA256_BINARIO = '{SHA_REAL}'\n"
PING = {'evento': 'ping'}
EPERM, PERMITIR, MATAR = 0x00050001, 0x7FFF0000, 0x80000000
CLAVES = {'ok', 'evento', 'binarySha256', 'binaryShaMatches', 'filmcraftVersion', 'filmcraftExit', 'filmcraftMs',
          'filmcraftError', 'childNoNetwork', 'cpuPart', 'cpus', 'memoryMb', 'tmpFreeBytes', 'tmpTotalBytes',
          'devShm', 'glibc', 'python', 'uid'}
NUMERO = itertools.count()


def cargar(carpeta, binario, sha):
    """Importa una copia de handler.py con otro binario y otra huella; falla igual que al arrancar en Lambda."""
    fuente = (AQUI / 'handler.py').read_text(encoding='utf-8')
    assert fuente.count(LINEA_BINARIO) == 1 and fuente.count(LINEA_SHA) == 1
    fuente = fuente.replace(LINEA_BINARIO, f'BINARIO = {str(binario)!r}\n')
    fuente = fuente.replace(LINEA_SHA, f'SHA256_BINARIO = {sha!r}\n')
    nombre = f'handler_prueba_{next(NUMERO)}'
    ruta = pathlib.Path(carpeta) / f'{nombre}.py'
    ruta.write_text(fuente, encoding='utf-8')
    spec = importlib.util.spec_from_file_location(nombre, ruta)
    modulo = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(modulo)
    return modulo


def simulado(carpeta, cuerpo='echo "filmcraft-cli 0.9.0"'):
    """filmcraft-cli falso en carpeta: deja la marca «ejecutado» y hace lo que diga cuerpo. (ruta, sha256)."""
    carpeta = pathlib.Path(carpeta)
    carpeta.mkdir(exist_ok=True)
    ruta = carpeta / 'filmcraft-cli'
    ruta.write_text(f"#!/bin/sh\n: > '{carpeta / 'ejecutado'}'\n{cuerpo}\n", encoding='utf-8')
    ruta.chmod(0o555)
    return ruta, hashlib.sha256(ruta.read_bytes()).hexdigest()


def filtrar(filtro, nr, arch=0xC00000B7, dominio=0):
    """Intérprete mínimo de cBPF para seccomp: LD W ABS, JEQ, JGT y JGE con K, y RET K."""
    datos = struct.pack('<iIQ6Q', nr, arch, 0, dominio, 0, 0, 0, 0, 0)
    instrucciones = [struct.unpack_from('<HBBI', filtro, i) for i in range(0, len(filtro), 8)]
    pc, a = 0, 0
    while pc < len(instrucciones):
        codigo, si, no, k = instrucciones[pc]
        if codigo == 0x06:
            return k
        if codigo == 0x20:
            a, pc = struct.unpack_from('<I', datos, k)[0], pc + 1
            continue
        cumple = {0x15: a == k, 0x25: a > k, 0x35: a >= k}[codigo]
        pc += 1 + (si if cumple else no)
    raise AssertionError('el filtro se sale sin RET')


class Base(unittest.TestCase):
    def setUp(self):
        self.carpeta = pathlib.Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.carpeta, True)
        self.binario, self.sha = simulado(self.carpeta / 'bin')
        self.handler = cargar(self.carpeta, self.binario, self.sha)

    def manejar(self, evento, entorno=None):
        with mock.patch.dict(os.environ, entorno or {}), contextlib.redirect_stdout(io.StringIO()) as log:
            respuesta = self.handler.manejar(evento, None)
        lineas = log.getvalue().splitlines()
        self.assertEqual(len(lineas), 1, 'una sola línea de log por invocación')
        return respuesta, json.loads(lineas[0])


class Arranque(Base):
    def test_constantes_de_produccion_coherentes(self):
        self.assertIn(LINEA_BINARIO, (AQUI / 'handler.py').read_text(encoding='utf-8'))
        spec = importlib.util.spec_from_file_location('descarga_constantes', AQUI / 'descargar_filmcraft.py')
        descarga = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(descarga)
        self.assertEqual(descarga.SHA256_CLI, SHA_REAL)
        self.assertIn(('bin/filmcraft-cli', 0o555), descarga.EXTRAER.values())
        receta = (AQUI / 'Dockerfile').read_text(encoding='utf-8')
        self.assertIn('COPY --from=filmcraft /salida/ /opt/filmcraft/\n', receta)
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
        self.assertFalse((self.carpeta / 'bin' / 'ejecutado').exists())

    def test_no_arranca_con_otra_huella(self):
        with self.assertRaisesRegex(RuntimeError, 'HUELLA DISTINTA'):
            cargar(self.carpeta, self.binario, SHA_REAL)

    def test_no_arranca_sin_binario(self):
        with self.assertRaises(FileNotFoundError):
            cargar(self.carpeta, self.carpeta / 'no-existe', SHA_REAL)


class Esquema(Base):
    def test_otros_eventos_no_leen_ni_lanzan_nada(self):
        malos = (None, [], 'ping', 7, {}, {'evento': 'humo'}, {'evento': 'PING'}, {'evento': ['ping']},
                 {'evento': 'ping', 'extra': 1}, {'Evento': 'ping'})
        with mock.patch.object(self.handler, 'huella', side_effect=AssertionError('no lee el binario')), \
                mock.patch.object(self.handler.subprocess, 'run', side_effect=AssertionError('no lanza nada')):
            for evento in malos:
                with self.subTest(evento=evento):
                    respuesta, log = self.manejar(evento)
                    self.assertEqual(set(respuesta), {'ok', 'error', 'mensaje'})
                    self.assertEqual((respuesta['ok'], respuesta['error']), (False, 'esquema'))
                    self.assertEqual(log, {'evento': None, 'ok': False, 'error': 'esquema'})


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
        self.assertIsInstance(respuesta['tmpFreeBytes'], int)
        self.assertIsInstance(respuesta['devShm'], bool)
        self.assertLess(len(json.dumps(respuesta)), 2048, 'un JSON pequeño')
        self.assertEqual(set(log), {'evento', 'ok', 'binaryShaMatches', 'filmcraftExit', 'childNoNetwork'})
        ejecutado = (self.carpeta / 'bin' / 'ejecutado').exists()
        self.assertTrue(respuesta['ok'], 'con la huella correcta, el ping sale bien en cualquier plataforma')
        if LINUX_ARM:
            self.assertEqual((respuesta['filmcraftVersion'], respuesta['filmcraftExit'], respuesta['childNoNetwork']),
                             ('filmcraft-cli 0.9.0', 0, True))
            self.assertIsNone(respuesta['filmcraftError'])
            self.assertTrue(respuesta['glibc'].startswith('glibc '))
            self.assertTrue(ejecutado)
        else:  # sin el filtro no se lanza nada; el recibo lo dice, pero no decide «ok» (incógnita del paso 7)
            self.assertEqual((respuesta['filmcraftVersion'], respuesta['filmcraftExit'], respuesta['childNoNetwork']),
                             (None, 97, False))
            self.assertIn('sin filtro', respuesta['filmcraftError'])
            self.assertFalse(ejecutado, 'sin filtro no se lanza el binario')

    def test_si_el_lanzador_no_arranca_el_ping_sale_igual(self):
        with mock.patch.object(self.handler.subprocess, 'run', side_effect=BlockingIOError(11, 'sin procesos')):
            respuesta, log = self.manejar(PING)
        self.assertTrue(respuesta['ok'] and log['ok'])
        self.assertEqual((respuesta['filmcraftExit'], respuesta['childNoNetwork'], respuesta['filmcraftError']),
                         (None, False, 'no se pudo lanzar: BlockingIOError'))

    def test_binario_cambiado_despues_de_arrancar(self):
        self.binario.chmod(0o755)
        self.binario.write_text('#!/bin/sh\necho otro\n', encoding='utf-8')
        with mock.patch.object(self.handler.subprocess, 'run', side_effect=AssertionError('no lanza nada')):
            respuesta, _ = self.manejar(PING)
        self.assertFalse(respuesta['binaryShaMatches'] or respuesta['ok'])
        self.assertEqual(respuesta['filmcraftError'], 'huella distinta: no se lanza')

    def test_cpu_part(self):
        cpuinfo = self.carpeta / 'cpuinfo'
        cpuinfo.write_text('processor\t: 0\nCPU implementer\t: 0x41\nCPU part\t: 0xd40\n\n'
                           'processor\t: 1\nCPU part\t: 0xd40\n', encoding='ascii')
        self.assertEqual(self.handler.cpu_part(str(cpuinfo)), ['0xd40'])
        self.assertEqual(self.handler.cpu_part(str(self.carpeta / 'no-existe')), [])


class Filtro(Base):
    def test_logica_del_filtro(self):
        filtro = self.handler.FILTRO
        self.assertEqual(len(filtro) % 8, 0)
        for dominio in (2, 10, 16, 17, 40):  # AF_INET, AF_INET6, AF_NETLINK, AF_PACKET y AF_VSOCK
            self.assertEqual(filtrar(filtro, 198, dominio=dominio), EPERM, dominio)
        self.assertEqual(filtrar(filtro, 198, dominio=1), PERMITIR, 'AF_UNIX sí')
        for nr in (425, 426, 427):  # io_uring_setup, io_uring_enter e io_uring_register
            self.assertEqual(filtrar(filtro, nr), EPERM, nr)
        for nr in (63, 64, 199, 203, 221, 424, 428):  # read, write, socketpair, connect, execve…
            self.assertEqual(filtrar(filtro, nr), PERMITIR, nr)
        self.assertEqual(filtrar(filtro, 198, arch=0xC000003E, dominio=1), MATAR, 'otra arquitectura')


@unittest.skipUnless(LINUX_ARM, SOLO_ARM)
class HijoEnLinuxArm(Base):
    def lanzar(self, codigo_python):
        return self.handler.lanzar([sys.executable, '-I', '-S', '-c', codigo_python])

    def test_socket_de_red_da_eperm(self):
        codigo, _, errores, _ = self.lanzar('import socket; socket.socket(socket.AF_INET6, socket.SOCK_STREAM)')
        self.assertEqual(codigo, 1, errores)
        self.assertIn('PermissionError', errores)
        self.assertIn('UONIFY-GUARDIA red-bloqueada', errores.splitlines())

    def test_af_unix_si(self):
        codigo, _, errores, _ = self.lanzar('import socket; [s.close() for s in socket.socketpair()]; '
                                            'socket.socket(socket.AF_UNIX).close()')
        self.assertEqual(codigo, 0, errores)

    def test_entorno_vacio(self):
        with mock.patch.dict(os.environ, {'AWS_ACCESS_KEY_ID': 'FALSA', 'AWS_LAMBDA_RUNTIME_API': '127.0.0.1:9001'}):
            codigo, salida, errores, _ = self.handler.lanzar(['/usr/bin/env'])
        self.assertEqual((codigo, salida), (0, ''), errores)

    def test_plazo(self):
        codigo, _, _, ms = self.handler.lanzar(['/bin/sleep', '5'], plazo=1)
        self.assertIsNone(codigo)
        self.assertLess(ms, 4000)

    def test_binario_que_no_se_puede_ejecutar(self):  # el lanzador lo dice; no se lo atribuye a filmcraft-cli
        binario, sha = simulado(self.carpeta / 'sin-permiso')
        binario.chmod(0o444)
        respuesta = cargar(self.carpeta, binario, sha).ping()
        self.assertEqual((respuesta['ok'], respuesta['filmcraftExit'], respuesta['childNoNetwork']), (True, 96, True))
        self.assertIn('no se pudo ejecutar el binario', respuesta['filmcraftError'])

    def test_senal_del_binario(self):  # p. ej. SIGILL en una CPU sin las instrucciones que pide el binario
        binario, sha = simulado(self.carpeta / 'otro', 'kill -ILL $$')
        respuesta = cargar(self.carpeta, binario, sha).ping()
        self.assertTrue(respuesta['ok'], 'la señal es un dato del recibo; el humo del paso 8 la decide')
        self.assertEqual(respuesta['filmcraftExit'], -signal.SIGILL)
        self.assertIn(f'señal {int(signal.SIGILL)}', respuesta['filmcraftError'])


if __name__ == '__main__':
    unittest.main()
