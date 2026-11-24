"""Uonify · motor de montaje: handler de la Lambda de pruebas uonify-dev-montaje-medida (F2, paso 4).

Solo existe el evento {"evento": "ping"}, que no monta nada. Lo lanza la CI con el rol uonify-dev-gha-montaje
(uonify-montaje-medida.yml, acción «ping»); nada de la api, la base ni el producto llama aquí.
- Al arrancar (import), calcula el sha256 de filmcraft-cli: si no es el de la decisión 4 (fbcc344b…), falla
  y la función no arranca.
- El ping devuelve un JSON pequeño: la huella del binario, el «CPU part» de /proc/cpuinfo, la memoria de la
  función, /tmp, /dev/shm, glibc, Python y, como datos, la versión de filmcraft-cli (lanzada con el entorno
  vacío, como env -i, sin red y con un plazo de 10 s). Cualquier otro evento devuelve un error de esquema sin
  lanzar nada.
- «ok» solo depende del esquema y de la huella (hecho_cuando del paso 6). La versión y el filtro del hijo son
  datos del recibo y nunca lo deciden: que Lambda admita el filtro es la incógnita del paso 7, y un SIGILL se
  mira en el humo (paso 8). La prueba con docker del job imagen sí exige que el hijo arranque sin red.
- Sin red para el hijo: un filtro seccomp (aarch64) le niega todo socket que no sea AF_UNIX y io_uring, que
  abriría sockets sin pasar por socket(). Antes de ejecutar el binario, el lanzador comprueba que un socket
  AF_INET da EPERM; si la plataforma no admite el filtro, no lanza nada y el ping lo dice. El guardián
  completo del hijo (límites, afinidad y sin acceso al padre) es exec_guard, en el paso 7.
Una línea de log por invocación, sin rutas ni contenido del evento.
"""
import hashlib
import json
import os
import platform
import shutil
import struct
import subprocess
import sys
import time

BINARIO = '/opt/filmcraft/bin/filmcraft-cli'
SHA256_BINARIO = 'fbcc344b985c4330c63f2e967e2e3c7be160c13b68c3dfd0861932e9949559aa'
PLAZO_VERSION = 10
MARCA = 'UONIFY-GUARDIA'
PING = {'evento': 'ping'}


def _bpf(codigo, si, no, k):
    return struct.pack('<HBBI', codigo, si, no, k)


# cBPF sobre seccomp_data (nr en el byte 0, arch en el 4 y args[0] en el 16); los saltos cuentan desde la
# instrucción siguiente. Números de llamada de aarch64: socket 198, io_uring_setup…io_uring_register 425-427.
FILTRO = b''.join((
    _bpf(0x20, 0, 0, 4),           # 0  A = arquitectura
    _bpf(0x15, 1, 0, 0xC00000B7),  # 1  AUDIT_ARCH_AARCH64 → 3
    _bpf(0x06, 0, 0, 0x80000000),  # 2  otra arquitectura: SECCOMP_RET_KILL_PROCESS
    _bpf(0x20, 0, 0, 0),           # 3  A = número de llamada
    _bpf(0x15, 0, 3, 198),         # 4  socket → 5; si no, → 8
    _bpf(0x20, 0, 0, 16),          # 5  A = dominio (32 bits bajos de args[0])
    _bpf(0x15, 4, 0, 1),           # 6  AF_UNIX → 11
    _bpf(0x06, 0, 0, 0x00050001),  # 7  SECCOMP_RET_ERRNO | EPERM
    _bpf(0x35, 0, 2, 425),         # 8  ≥ io_uring_setup → 9; si no, → 11
    _bpf(0x25, 1, 0, 427),         # 9  > io_uring_register → 11
    _bpf(0x06, 0, 0, 0x00050001),  # 10 EPERM
    _bpf(0x06, 0, 0, 0x7FFF0000),  # 11 SECCOMP_RET_ALLOW
))

# Corre con el entorno vacío (python3 -I -S): pone no_new_privs y el filtro, comprueba que un socket AF_INET
# da EPERM y hace execve del binario con el entorno vacío (Python añade LC_CTYPE al arrancar con el locale C).
# Si algo falla, lo dice con la marca y no ejecuta nada: 97 sin filtro, 98 con red y 96 si execve falla.
LANZADOR = r'''
import ctypes, os, socket, sys
def para(motivo, codigo):
    sys.stderr.write("UONIFY-GUARDIA " + motivo + "\n"); sys.stderr.flush(); os._exit(codigo)
if sys.platform != "linux" or os.uname().machine != "aarch64":
    para("sin filtro: plataforma %s %s" % (sys.platform, os.uname().machine), 97)
filtro = bytes.fromhex(sys.argv[1])
copia = ctypes.create_string_buffer(filtro, len(filtro))
class Programa(ctypes.Structure):
    _fields_ = [("len", ctypes.c_ushort), ("filter", ctypes.c_void_p)]
programa = Programa(len(filtro) // 8, ctypes.addressof(copia))
libc = ctypes.CDLL(None, use_errno=True)
libc.prctl.argtypes = [ctypes.c_int] + [ctypes.c_ulong] * 4
if libc.prctl(38, 1, 0, 0, 0) or libc.prctl(22, 2, ctypes.addressof(programa), 0, 0):
    para("sin filtro: prctl errno %d" % ctypes.get_errno(), 97)
try:
    socket.socket(socket.AF_INET, socket.SOCK_DGRAM).close()
except PermissionError:
    pass
else:
    para("el filtro no bloquea la red", 98)
sys.stderr.write("UONIFY-GUARDIA red-bloqueada\n"); sys.stderr.flush()
try:
    os.execve(sys.argv[2], sys.argv[2:], {})
except OSError as error:
    para("no se pudo ejecutar el binario: errno %d" % error.errno, 96)
'''


def huella(ruta):
    resumen = hashlib.sha256()
    with open(ruta, 'rb') as fichero:
        for trozo in iter(lambda: fichero.read(1 << 20), b''):
            resumen.update(trozo)
    return resumen.hexdigest()


def comprobar_binario():
    leida = huella(BINARIO)
    if leida != SHA256_BINARIO:
        raise RuntimeError(f'HUELLA DISTINTA: {BINARIO} tiene sha256 {leida} y se espera {SHA256_BINARIO}; '
                           'la función no arranca (decisión 4)')
    return leida


def lanzar(orden, plazo=PLAZO_VERSION):
    """(código o None, salida, errores, ms) de orden con el entorno vacío, el filtro y un plazo."""
    inicio = time.monotonic()
    try:
        hecho = subprocess.run([sys.executable, '-I', '-S', '-c', LANZADOR, FILTRO.hex(), *orden], env={},
                               stdin=subprocess.DEVNULL, capture_output=True, timeout=plazo)
        codigo, salida, errores = hecho.returncode, hecho.stdout, hecho.stderr
    except subprocess.TimeoutExpired as agotado:
        codigo, salida, errores = None, agotado.stdout or b'', agotado.stderr or b''
    ms = round((time.monotonic() - inicio) * 1000)
    return codigo, salida.decode('utf-8', 'replace'), errores.decode('utf-8', 'replace'), ms


def version():
    try:
        codigo, salida, errores, ms = lanzar([BINARIO, '--version'])
    except OSError as error:  # ni el lanzador arrancó (p. ej., sin procesos libres): es un dato, no tumba el ping
        return {'filmcraftVersion': None, 'filmcraftExit': None, 'filmcraftMs': 0, 'childNoNetwork': False,
                'filmcraftError': f'no se pudo lanzar: {type(error).__name__}'}
    lineas = errores.splitlines()
    sin_red = f'{MARCA} red-bloqueada' in lineas
    guardia = [x[len(MARCA) + 1:] for x in lineas if x.startswith(MARCA + ' ') and x != f'{MARCA} red-bloqueada']
    resto = '\n'.join(x for x in lineas if not x.startswith(MARCA + ' ')).strip()
    datos = {'filmcraftVersion': None, 'filmcraftExit': codigo, 'filmcraftMs': ms, 'filmcraftError': None,
             'childNoNetwork': sin_red}
    if codigo is None:
        datos['filmcraftError'] = f'plazo de {PLAZO_VERSION} s agotado'
    elif guardia:
        datos['filmcraftError'] = guardia[-1]
    elif not sin_red:
        datos['filmcraftError'] = resto[-300:] or f'el lanzador salió con {codigo}'
    elif codigo < 0:
        datos['filmcraftError'] = f'filmcraft-cli murió con la señal {-codigo}'
    elif codigo != 0 or not salida.strip():
        datos['filmcraftError'] = f'filmcraft-cli salió con {codigo}: {resto[-300:]}'
    else:
        datos['filmcraftVersion'] = salida.strip()[:200]
    return datos


def cpu_part(ruta='/proc/cpuinfo'):
    """Valores distintos de «CPU part» (aarch64: 0xd0c Neoverse N1, 0xd40 V1, 0xd4f V2…)."""
    try:
        with open(ruta, encoding='ascii', errors='replace') as fichero:
            return sorted({x.split(':', 1)[1].strip() for x in fichero if x.startswith('CPU part')})
    except OSError:
        return []


def entorno():
    tmp = shutil.disk_usage('/tmp')
    memoria = os.environ.get('AWS_LAMBDA_FUNCTION_MEMORY_SIZE', '')
    try:
        glibc = os.confstr('CS_GNU_LIBC_VERSION')
    except (ValueError, OSError):
        glibc = None
    cpus = len(os.sched_getaffinity(0)) if hasattr(os, 'sched_getaffinity') else os.cpu_count()
    return {'cpuPart': cpu_part(), 'cpus': cpus, 'memoryMb': int(memoria) if memoria.isdigit() else None,
            'tmpFreeBytes': tmp.free, 'tmpTotalBytes': tmp.total, 'devShm': os.path.isdir('/dev/shm'),
            'glibc': glibc, 'python': platform.python_version(), 'uid': os.getuid()}


def ping():
    actual = huella(BINARIO)
    respuesta = {'ok': False, 'evento': 'ping', 'binarySha256': actual, 'binaryShaMatches': actual == SHA256_BINARIO}
    if respuesta['binaryShaMatches']:
        respuesta.update(version())
    else:
        respuesta.update(filmcraftVersion=None, filmcraftExit=None, filmcraftMs=0, childNoNetwork=False,
                         filmcraftError='huella distinta: no se lanza')
    respuesta.update(entorno())
    respuesta['ok'] = respuesta['binaryShaMatches']  # la versión y el filtro del hijo no lo deciden
    return respuesta


def manejar(evento, contexto):
    """Punto de entrada de Lambda (CMD handler.manejar)."""
    if not isinstance(evento, dict) or evento != PING:
        print(json.dumps({'evento': None, 'ok': False, 'error': 'esquema'}))
        return {'ok': False, 'error': 'esquema',
                'mensaje': 'Evento no admitido: en este paso solo existe {"evento": "ping"}.'}
    respuesta = ping()
    print(json.dumps({'evento': 'ping', 'ok': respuesta['ok'], 'binaryShaMatches': respuesta['binaryShaMatches'],
                      'filmcraftExit': respuesta['filmcraftExit'], 'childNoNetwork': respuesta['childNoNetwork']}))
    return respuesta


HUELLA_AL_ARRANCAR = comprobar_binario()
