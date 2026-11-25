"""Guardián del proceso hijo del motor (F2, paso 7): cómo lanza handler.py a filmcraft-cli y a la sonda de red.

El padre nunca ejecuta el binario directamente. Antes de cada hijo se pone PR_SET_DUMPABLE = 0 (blindar_padre):
así un hijo con su mismo uid no lee su /proc/<pid>/environ (las credenciales AWS_* del rol) ni lo puede trazar.
Después lanza, con el entorno vacío (como env -i) y en una sesión propia, un intérprete aislado (python3 -I -S)
con LANZADOR, que en el hijo y antes del execve:
- pone los límites (prlimit): por defecto, core 0, nofile 256, fsize 256 MiB (la mayor salida que admite el
  transporte del producto) y NPROC por hilos: los que ya tiene el uid más 256 para el hijo (F0.5, corrección 1).
  Con los límites de un caso (ajustes_hijo, I3a): fsize = max(256 MiB, salidaBytes + 64 MiB), nofile =
  ficheros (1.024 como mucho), NPROC = hilos del uid + hilos y, si se pide, la afinidad a N núcleos;
- intenta PR_SET_NO_NEW_PRIVS y un filtro seccomp (aarch64) que niega todo socket que no sea AF_UNIX e
  io_uring. Si entran, comprueba que un socket AF_INET da EPERM: «aislamiento seccomp». Si la plataforma los
  niega con EPERM, como Lambda (prctl errno 1 en el ping del 24-11), lanza igual: «aislamiento red-privada»,
  y la red del hijo la quita la VPC sin salida de la función (decisión (c), D-MONTAJE-F2-ARRANQUE-20261124).
  El lanzador no comprueba esa red: handler.py lanza antes la sonda del hijo y, si no prueba que no sale por
  TCP (IPv4 e IPv6) ni resuelve nombres por DNS, no lanza filmcraft-cli. Con otro errno, o fuera de Linux
  aarch64, no lanza nada (código 97); si el filtro no corta la red, tampoco (98); si no puede poner un límite
  o la afinidad (con menos núcleos libres que los pedidos), tampoco (95);
- hace execve con una lista blanca de entorno: sin AWS_* ni AWS_LAMBDA_RUNTIME_API, modo OFFLINE y HOME,
  XDG_*, FILMCRAFT_DATA_DIR y TMPDIR bajo <trabajo>/tmp (en Lambda, /tmp/craft/work/tmp).
  Ojo: quitar la variable no quita la ruta. En la vía «red-privada» la Runtime API de Lambda (127.0.0.1:9001)
  sigue al alcance del hijo por loopback: podría pedir la invocación siguiente o, con su request id, contestar
  en lugar del handler. La VPC no lo corta (el loopback no sale de la función); hoy lo acotan los datos
  sintéticos y el rol casi sin permisos.
Las marcas «UONIFY-GUARDIA …» van al stderr del hijo. Al acabar o al vencer el plazo, el padre mata la sesión
del hijo y comprueba en /proc que no queda ningún proceso de ella (terminar); el MCP se cierra con su entrada,
después con SIGTERM y al final con SIGKILL (cerrar). Como un proceso puede salir de la sesión con setsid(),
el handler hace además una foto de los procesos de su uid (pid y arranque) antes de lanzar y, al cerrar, mata
los nuevos que sigan vivos (foto y limpiar_nuevos). muestra() es lo que el driver mide del hijo cada 2 s. La sonda
del hijo, que el handler lanza antes de filmcraft-cli, está en sonda.py. Solo biblioteca estándar.
"""
import ctypes
import json
import os
import shutil
import signal
import struct
import subprocess
import sys
import time

MARCA = 'UONIFY-GUARDIA'
SALIDA_MAXIMA = 256 << 20
LIMITES = (('RLIMIT_CORE', 0), ('RLIMIT_NOFILE', 256), ('RLIMIT_FSIZE', SALIDA_MAXIMA))
HILOS_DEL_HIJO = 256
# Límites por caso (I3a): 64 MiB de holgura sobre la salida para los temporales y el log del motor (un FSIZE
# justo lo mataría con SIGXFSZ) y NOFILE hasta 1.024, el tope de Lambda.
HOLGURA_SALIDA, FICHEROS_MAXIMOS = 64 << 20, 1024
# SUPUESTO: REA vio un modo OFFLINE en las cadenas del binario, sin el nombre exacto de la variable; se ponen
# las dos candidatas (una variable que no existe no cambia nada). La red la quitan además el filtro o la VPC.
OFFLINE = {'FILMCRAFT_OFFLINE': '1', 'HF_HUB_OFFLINE': '1'}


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

# Corre con el entorno vacío: argv = filtro en hex, ajustes en JSON (límites, núcleos y entorno) y la orden. Solo
# ASCII. Los núcleos (afinidad) van tras los límites y antes del filtro; los hereda el binario tras el execve.
LANZADOR = r'''
import ctypes, json, os, resource, socket, sys
def di(texto):
    sys.stderr.write("UONIFY-GUARDIA " + texto + "\n"); sys.stderr.flush()
def para(motivo, codigo):
    di(motivo); os._exit(codigo)
if sys.platform != "linux" or os.uname().machine != "aarch64":
    para("sin filtro: plataforma %s %s" % (sys.platform, os.uname().machine), 97)
ajustes = json.loads(sys.argv[2])
for nombre, valor in ajustes["limites"]:
    clave = getattr(resource, nombre)
    duro = resource.getrlimit(clave)[1]
    valor = valor if duro == resource.RLIM_INFINITY else min(valor, duro)
    try:
        resource.setrlimit(clave, (valor, valor))
    except (ValueError, OSError) as error:
        para("sin prlimit: %s %s" % (nombre, error), 95)
nucleos = ajustes.get("nucleos")
if nucleos:
    libres = sorted(os.sched_getaffinity(0))
    if len(libres) < nucleos:
        para("sin afinidad: se piden %d nucleos y hay %d" % (nucleos, len(libres)), 95)
    try:
        os.sched_setaffinity(0, libres[:nucleos])
    except OSError as error:
        para("sin afinidad: errno %d" % error.errno, 95)
filtro = bytes.fromhex(sys.argv[1])
copia = ctypes.create_string_buffer(filtro, len(filtro))
class Programa(ctypes.Structure):
    _fields_ = [("len", ctypes.c_ushort), ("filter", ctypes.c_void_p)]
programa = Programa(len(filtro) // 8, ctypes.addressof(copia))
libc = ctypes.CDLL(None, use_errno=True)
libc.prctl.argtypes = [ctypes.c_int] + [ctypes.c_ulong] * 4
fallo = None
if libc.prctl(38, 1, 0, 0, 0):
    fallo = ("prctl(PR_SET_NO_NEW_PRIVS)", ctypes.get_errno())
elif libc.prctl(22, 2, ctypes.addressof(programa), 0, 0):
    fallo = ("prctl(PR_SET_SECCOMP)", ctypes.get_errno())
if fallo is None:
    try:
        socket.socket(socket.AF_INET, socket.SOCK_DGRAM).close()
    except PermissionError:
        di("aislamiento seccomp")
    else:
        para("el filtro no bloquea la red", 98)
elif fallo[1] == 1:
    di("aislamiento red-privada: %s errno 1" % fallo[0])
else:
    para("sin filtro: %s errno %d" % fallo, 97)
try:
    os.execve(sys.argv[3], sys.argv[3:], ajustes["entorno"])
except OSError as error:
    para("no se pudo ejecutar el binario: errno %d" % error.errno, 96)
'''


def entorno(trabajo):
    """Lista blanca del entorno del hijo: nada del padre (ni AWS_* ni la Runtime API de Lambda)."""
    propia = os.path.join(trabajo, 'tmp')
    return {'PATH': '/usr/bin:/bin', 'LANG': 'C', 'LC_ALL': 'C', 'HOME': propia, 'TMPDIR': propia,
            'XDG_CONFIG_HOME': propia + '/config', 'XDG_DATA_HOME': propia + '/data',
            'XDG_CACHE_HOME': propia + '/cache', 'XDG_STATE_HOME': propia + '/state',
            'FILMCRAFT_DATA_DIR': propia + '/filmcraft', **OFFLINE}


def hilos_del_uid():
    """Hilos del uid real según /proc, que es lo que cuenta RLIMIT_NPROC; 0 sin /proc."""
    uid, total = str(os.getuid()), 0
    try:
        nombres = [x for x in os.listdir('/proc') if x.isdigit()]
    except OSError:
        return 0
    for nombre in nombres:
        try:
            with open(f'/proc/{nombre}/status', encoding='ascii', errors='replace') as fichero:
                campos = dict(x.split(':', 1) for x in fichero if ':' in x)
            if campos.get('Uid', '').split()[:1] == [uid]:
                total += int(campos.get('Threads', '1'))
        except (OSError, ValueError):
            continue
    return total


def blindar_padre():
    """PR_SET_DUMPABLE = 0 en este proceso, el padre de los hijos: sus ficheros de /proc pasan a root y un hijo con
    el mismo uid ya no lee su environ ni lo traza. Tras su execve el hijo vuelve a ser volcable, así que el padre
    sigue leyendo su /proc/<pid>/status. Devuelve «puesto», «errno N» si la plataforma lo niega (un dato para el
    recibo; la sonda del hijo dice si el environ del padre sigue legible) o «sin Linux»."""
    if sys.platform != 'linux':
        return 'sin Linux'
    libc = ctypes.CDLL(None, use_errno=True)
    libc.prctl.argtypes = [ctypes.c_int] + [ctypes.c_ulong] * 4
    return 'puesto' if libc.prctl(4, 0, 0, 0, 0) == 0 else f'errno {ctypes.get_errno()}'


def ajustes_hijo(trabajo, caso=None):
    """Lo que el lanzador pone en el hijo: límites, núcleos y entorno. Sin caso, los de hoy: LIMITES, NPROC = hilos
    del uid + 256 y sin afinidad. caso son los límites del contrato del evento (salidaBytes, ficheros, hilos y
    nucleos; cada uno opcional y, si está, un entero ≥ 1): FSIZE = max(256 MiB, salidaBytes + 64 MiB), NOFILE =
    ficheros (1.024 como mucho), NPROC = hilos del uid + hilos y la afinidad a nucleos núcleos. ValueError si un
    valor no vale (solo dice cuál)."""
    caso = caso or {}
    malos = [x for x in ('salidaBytes', 'ficheros', 'hilos', 'nucleos')
             if x in caso and (type(caso[x]) is not int or caso[x] < 1)]
    if malos:
        raise ValueError('límites del hijo que no valen: ' + ', '.join(malos))
    salida = caso.get('salidaBytes')
    limites = [('RLIMIT_CORE', 0), ('RLIMIT_NOFILE', min(caso.get('ficheros', 256), FICHEROS_MAXIMOS)),
               ('RLIMIT_FSIZE', SALIDA_MAXIMA if salida is None else max(SALIDA_MAXIMA, salida + HOLGURA_SALIDA)),
               ('RLIMIT_NPROC', hilos_del_uid() + caso.get('hilos', HILOS_DEL_HIJO))]
    return {'limites': limites, 'nucleos': caso.get('nucleos'), 'entorno': entorno(trabajo)}


def orden_hijo(orden, trabajo, caso=None):
    """La orden del lanzador para orden, con límites (los de hoy o los de caso: ajustes_hijo), filtro y lista
    blanca; crea <trabajo>/tmp y lo de dentro. Antes deja al padre sin volcado (blindar_padre)."""
    blindar_padre()
    for sub in ('config', 'data', 'cache', 'state', 'filmcraft'):
        os.makedirs(os.path.join(trabajo, 'tmp', sub), mode=0o700, exist_ok=True)
    ajustes = ajustes_hijo(trabajo, caso)
    return [sys.executable, '-I', '-S', '-c', LANZADOR, FILTRO.hex(), json.dumps(ajustes), *orden]


def abrir(orden, trabajo, log, caso=None):
    """Hijo con stdin y stdout en tubería (MCP) y stderr al fichero log, en su sesión y con cwd en trabajo; caso,
    los límites por caso (ajustes_hijo)."""
    return subprocess.Popen(orden_hijo(orden, trabajo, caso), env={}, cwd=trabajo, stdin=subprocess.PIPE,
                            stdout=subprocess.PIPE, stderr=log, start_new_session=True, bufsize=0)


def lanzar(orden, trabajo, plazo):
    """(código o None si vence el plazo, salida, errores, ms) de orden hasta que acabe; no deja procesos."""
    inicio = time.monotonic()
    proceso = subprocess.Popen(orden_hijo(orden, trabajo), env={}, cwd=trabajo, stdin=subprocess.DEVNULL,
                               stdout=subprocess.PIPE, stderr=subprocess.PIPE, start_new_session=True)
    try:
        salida, errores = proceso.communicate(timeout=plazo)
        codigo = proceso.returncode
    except subprocess.TimeoutExpired:
        terminar(proceso.pid)
        try:
            salida, errores = proceso.communicate(timeout=5)
        except subprocess.TimeoutExpired:  # algo fuera de la sesión retiene las tuberías: sin su salida
            salida, errores = b'', b''
        codigo = None
    terminar(proceso.pid)
    ms = round((time.monotonic() - inicio) * 1000)
    return codigo, salida.decode('utf-8', 'replace'), errores.decode('utf-8', 'replace'), ms


def restos(sesion):
    """PIDs vivos (ni zombis) de esa sesión según /proc; None si no hay /proc (fuera de Linux)."""
    try:
        nombres = [x for x in os.listdir('/proc') if x.isdigit()]
    except OSError:
        return None
    vivos = []
    for nombre in nombres:
        try:
            with open(f'/proc/{nombre}/stat', 'rb') as fichero:
                campos = fichero.read().rsplit(b')', 1)[1].split()
        except (OSError, IndexError):
            continue
        if len(campos) > 3 and campos[3] == str(sesion).encode() and campos[0] not in (b'Z', b'X'):
            vivos.append(int(nombre))
    return vivos


def terminar(sesion, espera=2.0):
    """Mata lo que quede de la sesión del hijo: True si queda limpia, False si no y None sin /proc."""
    limite = time.monotonic() + espera
    while True:
        try:
            os.killpg(sesion, signal.SIGKILL)
        except (ProcessLookupError, PermissionError):
            pass
        vivos = restos(sesion)
        if not vivos:
            return None if vivos is None else True
        for pid in vivos:
            try:
                os.kill(pid, signal.SIGKILL)
            except (ProcessLookupError, PermissionError):
                pass
        if time.monotonic() > limite:
            return False
        time.sleep(0.05)


def leer_stat(pid):
    """(estado, arranque en ticks desde el boot, nombre) de /proc/<pid>/stat, o None si no se puede leer."""
    try:
        with open(f'/proc/{pid}/stat', 'rb') as fichero:
            nombre, resto = fichero.read().split(b' (', 1)[1].rsplit(b')', 1)
        campos = resto.split()
        return campos[0].decode('ascii', 'replace'), int(campos[19]), nombre.decode('utf-8', 'replace')
    except (OSError, IndexError, ValueError):
        return None


def uid_real(pid):
    """Uid real del proceso según /proc/<pid>/status (también vale si no es volcable), o None."""
    try:
        with open(f'/proc/{pid}/status', encoding='ascii', errors='replace') as fichero:
            return next((x.split()[1] for x in fichero if x.startswith('Uid:')), None)
    except (OSError, IndexError):
        return None


def foto():
    """{pid: arranque} de los procesos vivos (ni zombis) con el uid real de este, según /proc; None sin /proc."""
    try:
        nombres = [x for x in os.listdir('/proc') if x.isdigit()]
    except OSError:
        return None
    uid, vivos = str(os.getuid()), {}
    for nombre in nombres:
        datos = leer_stat(nombre)
        if datos and datos[0] not in ('Z', 'X') and uid_real(nombre) == uid:
            vivos[int(nombre)] = datos[1]
    return vivos


def matar(pid):
    try:
        os.kill(pid, signal.SIGKILL)
    except (ProcessLookupError, PermissionError):
        pass


def limpiar_nuevos(antes, espera=2.0):
    """Mata los procesos del uid que no estaban en la foto antes (mismo pid y arranque) y siguen vivos: lo que dejó
    un hijo, aunque saliera de su sesión con setsid(). Repite la foto hasta que no quede ninguno o venza la
    espera. {'nuevos': [{'pid', 'nombre'}], 'quedan': [pid]} o None sin foto (fuera de Linux)."""
    if antes is None:
        return None
    vistos, limite = {}, time.monotonic() + espera
    while True:
        ahora = foto()
        if ahora is None:
            return None
        nuevos = sorted(pid for pid, arranque in ahora.items() if antes.get(pid) != arranque and pid != os.getpid())
        for pid in nuevos:
            datos = leer_stat(pid)
            if datos and datos[1] == ahora[pid]:  # el mismo proceso de la foto, no un pid reutilizado
                vistos.setdefault(pid, ''.join(x for x in datos[2] if x.isprintable())[:32])
        if not nuevos or time.monotonic() > limite:
            return {'nuevos': [{'pid': pid, 'nombre': nombre} for pid, nombre in sorted(vistos.items())][:20],
                    'quedan': nuevos[:20]}
        for pid in nuevos:
            if (leer_stat(pid) or (None, None))[1] == ahora[pid]:
                matar(pid)
        time.sleep(0.05)


def cerrar(proceso, gracia=10.0, aviso=3.0):
    """Fin del MCP: cierra la entrada del hijo y espera su salida; si no sale en la gracia, SIGTERM a su sesión y,
    si sigue vivo tras el aviso, SIGKILL. Al final limpia la sesión.

    Según las notas MCP de ART-02, al cerrarse su entrada el servidor acaba lo pendiente y termina solo; con el
    FilmCraft real aún no está medido. Devuelve (código de salida, sesión limpia: True, False o None sin /proc,
    cómo acabó: «entrada», «sigterm» o «sigkill»)."""
    try:
        proceso.stdin.close()
    except OSError:
        pass
    como = 'entrada'
    try:
        codigo = proceso.wait(timeout=gracia)
    except subprocess.TimeoutExpired:
        como = 'sigterm'
        try:
            os.killpg(proceso.pid, signal.SIGTERM)
        except (ProcessLookupError, PermissionError):
            pass
        try:
            codigo = proceso.wait(timeout=aviso)
        except subprocess.TimeoutExpired:
            como = 'sigkill'
            terminar(proceso.pid)
            codigo = proceso.wait()
    limpia = terminar(proceso.pid)
    proceso.stdout.close()
    return codigo, limpia, como


def estado(pid):
    """{'rss': VmHWM en bytes, 'hilos': Threads} del proceso según /proc, o {} si no se puede leer."""
    try:
        with open(f'/proc/{pid}/status', encoding='ascii', errors='replace') as fichero:
            campos = dict(x.split(':', 1) for x in fichero if ':' in x)
        return {'rss': int(campos['VmHWM'].split()[0]) * 1024, 'hilos': int(campos['Threads'])}
    except (OSError, KeyError, ValueError, IndexError):
        return {}


def muestra(pid, tmp='/tmp'):
    """Lo que el driver mide del hijo cada 2 s (I3a): rss (VmHWM, en bytes) e hilos (estado), cpu (utime + stime
    de /proc/<pid>/stat, en segundos), nucleos (Cpus_allowed_list), hilosUid (hilos_del_uid) y tmpUsados (bytes
    usados del sistema de ficheros de tmp). Lo que no se puede leer va en None (sin /proc, casi todo)."""
    datos = {'rss': None, 'hilos': None, 'cpu': None, 'nucleos': None, 'hilosUid': hilos_del_uid() or None,
             'tmpUsados': None, **estado(pid)}
    try:
        with open(f'/proc/{pid}/stat', 'rb') as fichero:
            campos = fichero.read().rsplit(b')', 1)[1].split()
        datos['cpu'] = round((int(campos[11]) + int(campos[12])) / os.sysconf('SC_CLK_TCK'), 3)
        with open(f'/proc/{pid}/status', encoding='ascii', errors='replace') as fichero:
            datos['nucleos'] = next((x.split(':', 1)[1].strip() for x in fichero
                                     if x.startswith('Cpus_allowed_list:')), None)
    except (OSError, IndexError, ValueError):
        pass
    try:
        datos['tmpUsados'] = shutil.disk_usage(tmp).used
    except OSError:
        pass
    return datos


def marcas(errores):
    return [x[len(MARCA) + 1:] for x in errores.splitlines() if x.startswith(MARCA + ' ')]


def aislamiento(errores):
    """(«seccomp» o «red-privada», detalle de por qué no hubo filtro) según las marcas; (None, None) si no hay."""
    for marca in marcas(errores):
        if marca == 'aislamiento seccomp':
            return 'seccomp', None
        if marca.startswith('aislamiento red-privada: '):
            return 'red-privada', marca[len('aislamiento red-privada: '):]
    return None, None


def parada(errores):
    """Por qué el lanzador no ejecutó la orden (su última marca que no es de aislamiento), o None."""
    otras = [x for x in marcas(errores) if not x.startswith('aislamiento ')]
    return otras[-1] if otras else None
