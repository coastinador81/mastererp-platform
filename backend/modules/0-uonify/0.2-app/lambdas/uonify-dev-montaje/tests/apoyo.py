"""Apoyo común de las pruebas del motor: copias del handler, filmcraft-cli simulados y la «Lambda simulada».

El código de producción no tiene ningún interruptor de pruebas: handler.py se carga desde una copia, en una
carpeta temporal, con BINARIO y SHA256_BINARIO del binario simulado, TRABAJO y VISTA dentro de esa carpeta
(nunca el /tmp/craft de verdad) y la sonda de red apuntando a la máquina (SONDA_LOCAL): un nombre que no
resuelve, TCP a multicast (el kernel no conecta TCP a multicast: errno 101 al momento) y DNS a un puerto local
cerrado, sin resolv.conf. Ninguna sonda sale de la máquina. La «Lambda simulada» pone antes un filtro seccomp
que, como Lambda (prctl errno 1 en el ping del 24-11), da EPERM a quien intente poner otro filtro; con
filtro_lambda() hay variantes (otro errno, PR_SET_DUMPABLE negado). DnsFalso es un servidor DNS local.
"""
import hashlib
import importlib.util
import itertools
import json
import pathlib
import platform
import socket
import struct
import subprocess
import sys
import threading

AQUI = pathlib.Path(__file__).resolve().parent.parent
if str(AQUI) not in sys.path:  # handler.py importa exec_guard, driver y mp4_check, como en la imagen
    sys.path.insert(0, str(AQUI))
LINUX_ARM = sys.platform == 'linux' and platform.machine() == 'aarch64'
SOLO_ARM = 'solo en Linux aarch64: la CI corre estas pruebas en ubuntu-24.04-arm'
SHA_REAL = 'fbcc344b985c4330c63f2e967e2e3c7be160c13b68c3dfd0861932e9949559aa'
LINEAS = {'BINARIO': "BINARIO = '/opt/filmcraft/bin/filmcraft-cli'\n",
          'SHA256_BINARIO': f"SHA256_BINARIO = '{SHA_REAL}'\n", 'TRABAJO': "TRABAJO = '/tmp/craft/work'\n",
          'VISTA': "VISTA = '/work'\n", 'SONDA_NOMBRE': "SONDA_NOMBRE = 'example.com'\n",
          'SONDA_DESTINO': "SONDA_DESTINO = ('1.1.1.1', 443)\n",
          'SONDA_DESTINO6': "SONDA_DESTINO6 = ('2606:4700:4700::1111', 443)\n",
          'SONDA_DNS': "SONDA_DNS = ('169.254.169.253',)\n", 'SONDA_RESOLV': "SONDA_RESOLV = '/etc/resolv.conf'\n",
          'SONDA_PUERTO_DNS': 'SONDA_PUERTO_DNS = 53\n'}
NO_RESUELVE = 'nombre-que-no-existe.invalid'
SONDA_LOCAL = {'SONDA_NOMBRE': NO_RESUELVE, 'SONDA_DESTINO': ('224.0.0.1', 443), 'SONDA_DESTINO6': ('ff02::1', 443),
               'SONDA_DNS': ('127.0.0.1',), 'SONDA_RESOLV': '/dev/null', 'SONDA_PUERTO_DNS': 9}
NUMERO = itertools.count()


def copiar(carpeta, binario, sha, **cambios):
    """Ruta de una copia de handler.py con otro binario y otra huella, TRABAJO y VISTA en carpeta/craft/work y la
    sonda local (SONDA_LOCAL), salvo lo que cambie cambios."""
    trabajo = str(pathlib.Path(carpeta) / 'craft' / 'work')
    valores = {'BINARIO': str(binario), 'SHA256_BINARIO': sha, 'TRABAJO': trabajo, 'VISTA': trabajo, **SONDA_LOCAL,
               **cambios}
    fuente = (AQUI / 'handler.py').read_text(encoding='utf-8')
    for nombre, valor in valores.items():
        assert fuente.count(LINEAS[nombre]) == 1, nombre
        fuente = fuente.replace(LINEAS[nombre], f'{nombre} = {valor!r}\n')
    ruta = pathlib.Path(carpeta) / f'handler_prueba_{next(NUMERO)}.py'
    ruta.write_text(fuente, encoding='utf-8')
    return ruta


def cargar(carpeta, binario, sha, **cambios):
    """Importa esa copia; falla igual que al arrancar en Lambda si la huella no casa."""
    ruta = copiar(carpeta, binario, sha, **cambios)
    spec = importlib.util.spec_from_file_location(ruta.stem, ruta)
    modulo = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(modulo)
    return modulo


def simulado(carpeta, cuerpo='echo "filmcraft-cli 0.9.0"'):
    """filmcraft-cli falso de sh en carpeta: deja la marca «ejecutado» y hace lo que diga cuerpo. (ruta, sha256)."""
    carpeta = pathlib.Path(carpeta)
    carpeta.mkdir(parents=True, exist_ok=True)
    ruta = carpeta / 'filmcraft-cli'
    ruta.write_text(f"#!/bin/sh\n: > '{carpeta / 'ejecutado'}'\n{cuerpo}\n", encoding='utf-8')
    ruta.chmod(0o555)
    return ruta, hashlib.sha256(ruta.read_bytes()).hexdigest()


def _bpf(codigo, si, no, k):
    return struct.pack('<HBBI', codigo, si, no, k)


def filtro_lambda(errno=1, prctls=(22,)):
    """Como Lambda: errno a seccomp() (277) y a prctl (167) con args[0] en prctls, en aarch64; lo demás pasa."""
    n = len(prctls)
    return b''.join((
        _bpf(0x20, 0, 0, 4),                                    # A = arquitectura
        _bpf(0x15, 0, n + 4, 0xC00000B7),                       # aarch64 → sigue; si no, → permitir
        _bpf(0x20, 0, 0, 0),                                    # A = número de llamada
        _bpf(0x15, n + 3, 0, 277),                              # seccomp → errno
        _bpf(0x15, 0, n + 1, 167),                              # prctl → sigue; si no, → permitir
        _bpf(0x20, 0, 0, 16),                                   # A = args[0]
        *(_bpf(0x15, n - i, 0, p) for i, p in enumerate(prctls)),  # cada opción negada → errno
        _bpf(0x06, 0, 0, 0x7FFF0000),                           # permitir
        _bpf(0x06, 0, 0, 0x00050000 | errno),                   # SECCOMP_RET_ERRNO | errno
    ))


FILTRO_LAMBDA = filtro_lambda()                        # EPERM a poner un filtro, como Lambda
FILTRO_SIN_VOLCADO = filtro_lambda(prctls=(22, 4))     # además niega PR_SET_DUMPABLE
FILTRO_EINVAL = filtro_lambda(errno=22)                # otro errno: el guardián no lanza nada (97)

# Proceso aparte: pone el filtro (argv[1]) y ejecuta el código de argv[3] con el motor (argv[2]) en sys.path.
ENVOLTORIO = r'''
import ctypes, sys
filtro = bytes.fromhex(sys.argv[1])
copia = ctypes.create_string_buffer(filtro, len(filtro))
class Programa(ctypes.Structure):
    _fields_ = [("len", ctypes.c_ushort), ("filter", ctypes.c_void_p)]
programa = Programa(len(filtro) // 8, ctypes.addressof(copia))
libc = ctypes.CDLL(None, use_errno=True)
libc.prctl.argtypes = [ctypes.c_int] + [ctypes.c_ulong] * 4
assert libc.prctl(38, 1, 0, 0, 0) == 0 and libc.prctl(22, 2, ctypes.addressof(programa), 0, 0) == 0
sys.path.insert(0, sys.argv[2])
exec(sys.argv[3])
'''
# Carga la copia del handler (argv[4]) e imprime su respuesta al evento (argv[5]).
HANDLER = r'''
import importlib.util, json
spec = importlib.util.spec_from_file_location("handler_en_lambda", sys.argv[4])
modulo = importlib.util.module_from_spec(spec)
spec.loader.exec_module(modulo)
print(json.dumps(modulo.manejar({"evento": sys.argv[5]}, None)))
'''


def con_filtro(filtro, codigo, *argumentos, plazo=120):
    """subprocess.run de codigo (Python) tras poner filtro, con el motor en sys.path y argumentos en argv[4:]."""
    return subprocess.run([sys.executable, '-I', '-c', ENVOLTORIO, filtro.hex(), str(AQUI), codigo,
                           *map(str, argumentos)], capture_output=True, text=True, timeout=plazo)


def en_lambda(ruta, evento, plazo=120, filtro=FILTRO_LAMBDA):
    """(respuesta, línea de log) del handler copiado en ruta para ese evento, dentro de la Lambda simulada."""
    hecho = con_filtro(filtro, HANDLER, ruta, evento, plazo=plazo)
    assert hecho.returncode == 0, hecho.stderr[-2000:]
    lineas = hecho.stdout.splitlines()
    return json.loads(lineas[-1]), json.loads(lineas[0])


def vivo(pid):
    """Oráculo propio, sin exec_guard: True si /proc/<pid> existe y no es un zombi."""
    try:
        with open(f'/proc/{pid}/stat', 'rb') as fichero:
            return fichero.read().rsplit(b')', 1)[1].split()[0] not in (b'Z', b'X')
    except OSError:
        return False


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


class DnsFalso:
    """Servidor DNS en 127.0.0.1, por UDP y TCP en el mismo puerto: modo «resuelve» (una A), «nxdomain» o «calla».
    Anota las preguntas que le llegan en vistas. Hilos daemon; cerrar() lo para."""

    def __init__(self, modo='resuelve'):
        self.modo, self.vistas = modo, []
        for _ in range(20):  # el mismo puerto libre en UDP y en TCP
            self.udp = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
            self.udp.bind(('127.0.0.1', 0))
            self.puerto, self.tcp = self.udp.getsockname()[1], socket.socket()
            try:
                self.tcp.bind(('127.0.0.1', self.puerto))
                break
            except OSError:
                self.udp.close()
                self.tcp.close()
        self.tcp.listen(8)
        for objetivo in (self._udp, self._tcp):
            threading.Thread(target=objetivo, daemon=True).start()

    def respuesta(self, pregunta):
        self.vistas.append(pregunta)
        fin = 12 + pregunta[12:].index(b'\0') + 5
        if self.modo == 'calla':
            return None
        if self.modo == 'nxdomain':
            return pregunta[:2] + struct.pack('>5H', 0x8183, 1, 0, 0, 0) + pregunta[12:fin]
        registro = b'\xc0\x0c' + struct.pack('>HHIH', 1, 1, 60, 4) + bytes((192, 0, 2, 1))
        return pregunta[:2] + struct.pack('>5H', 0x8180, 1, 1, 0, 0) + pregunta[12:fin] + registro

    def _udp(self):
        while True:
            try:
                datos, origen = self.udp.recvfrom(4096)
            except OSError:
                return
            try:
                contesta = self.respuesta(datos)
                if contesta:
                    self.udp.sendto(contesta, origen)
            except (OSError, ValueError):
                continue

    def _tcp(self):
        while True:
            try:
                conexion, _ = self.tcp.accept()
            except OSError:
                return
            with conexion:
                try:
                    largo = struct.unpack('>H', conexion.recv(2))[0]
                    contesta = self.respuesta(conexion.recv(largo))
                    if contesta:
                        conexion.sendall(struct.pack('>H', len(contesta)) + contesta)
                    else:
                        conexion.recv(1)  # calla: espera a que el cliente se canse
                except (OSError, ValueError, struct.error):
                    continue

    def cerrar(self):
        for conexion in (self.udp, self.tcp):
            conexion.close()
