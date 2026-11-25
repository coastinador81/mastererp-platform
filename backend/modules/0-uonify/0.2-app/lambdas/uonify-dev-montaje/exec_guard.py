"""Guardián del proceso hijo del motor (F2, paso 7): cómo lanza handler.py a filmcraft-cli y a la sonda de red.

El padre nunca ejecuta el binario directamente. Antes de cada hijo se pone PR_SET_DUMPABLE = 0 (blindar_padre):
así un hijo con su mismo uid no lee su /proc/<pid>/environ (las credenciales AWS_* del rol) ni lo puede trazar.
Después lanza, con el entorno vacío (como env -i) y en una sesión propia, un intérprete aislado (python3 -I -S)
con LANZADOR, que en el hijo y antes del execve:
- pone los límites (prlimit): core 0, nofile 256, fsize 256 MiB (la mayor salida que admite el transporte
  del producto) y NPROC por hilos: los que ya tiene el uid más 256 para el hijo (F0.5, corrección 1);
- intenta PR_SET_NO_NEW_PRIVS y un filtro seccomp (aarch64) que niega todo socket que no sea AF_UNIX e
  io_uring. Si entran, comprueba que un socket AF_INET da EPERM: «aislamiento seccomp». Si la plataforma los
  niega con EPERM, como Lambda (prctl errno 1 en el ping del 24-11), lanza igual: «aislamiento red-privada»,
  y la red del hijo la quita la VPC sin salida de la función (decisión (c), D-MONTAJE-F2-ARRANQUE-20261124).
  El lanzador no comprueba esa red: handler.py lanza antes la sonda del hijo y, si no prueba que no sale por
  TCP (IPv4 e IPv6) ni resuelve nombres por DNS, no lanza filmcraft-cli. Con otro errno, o fuera de Linux
  aarch64, no lanza nada (código 97); si el filtro no corta la red, tampoco (98); si no puede poner un límite,
  tampoco (95);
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
los nuevos que sigan vivos (foto y limpiar_nuevos). SONDA es el programa de la sonda del hijo, que el handler
lanza antes de filmcraft-cli. Solo biblioteca estándar.
"""
import ctypes
import json
import os
import signal
import struct
import subprocess
import sys
import time

MARCA = 'UONIFY-GUARDIA'
SALIDA_MAXIMA = 256 << 20
LIMITES = (('RLIMIT_CORE', 0), ('RLIMIT_NOFILE', 256), ('RLIMIT_FSIZE', SALIDA_MAXIMA))
HILOS_DEL_HIJO = 256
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

# Corre con el entorno vacío: argv = filtro en hex, ajustes en JSON (límites y entorno) y la orden. Solo ASCII.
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

# Sonda del hijo (python3 -I -S por el guardián; argv[1] = ajustes en JSON). En hilos y con un plazo total:
# - credenciales: si lee el environ de su padre y el de PID 1 y, de este, los NOMBRES de las claves AWS_ (nunca
#   un valor);
# - TCP a una IP pública por IPv4 y por IPv6 (plazoTcp);
# - DNS: el nombre por getaddrinfo y consultas crudas de tipo A (UDP y TCP) a cada servidor (los fijos y los
#   nameserver del resolv.conf); «resuelve» solo si una respuesta trae registros.
# Imprime una línea «sonda {json}». Solo ASCII.
SONDA = r'''
import json, os, socket, struct, sys, threading, time
c = json.loads(sys.argv[1])
r = {}
def legible(ruta, todo):
    try:
        with open(ruta, "rb") as fichero:
            return "legible", fichero.read(1 << 20 if todo else 1)
    except OSError as error:
        return "errno %d" % error.errno, b""
r["environ"] = legible("/proc/%d/environ" % os.getppid(), False)[0]
r["pid1"], crudo = legible(c["pid1"], True)
r["pid1Aws"] = sorted({x.split(b"=", 1)[0].decode("ascii", "replace")[:64] for x in crudo.split(b"\0")
                       if x.startswith(b"AWS_")})[:20]
def error(e):
    if isinstance(e, PermissionError):
        return "eperm"
    if isinstance(e, socket.timeout):
        return "plazo"
    if isinstance(e, ConnectionRefusedError):
        return "rechazo"
    return "errno %s" % e.errno
def tcp(familia, destino):
    try:
        conexion = socket.socket(familia, socket.SOCK_STREAM)
    except OSError as e:
        return error(e)
    conexion.settimeout(c["plazoTcp"])
    try:
        conexion.connect(tuple(destino))
        return "conecta"
    except OSError as e:
        return error(e)
    finally:
        conexion.close()
def resolver():
    try:
        socket.getaddrinfo(c["nombre"], 443, proto=socket.IPPROTO_TCP)
        return "resuelve"
    except socket.gaierror as e:
        return "falla %d" % e.errno
    except OSError as e:
        return error(e)
def pregunta():
    nombre = b"".join(bytes([len(x)]) + x for x in c["nombre"].encode("ascii").split(b".") if x)
    return struct.pack(">6H", int.from_bytes(os.urandom(2), "big"), 0x100, 1, 0, 0, 0) + nombre + b"\0\0\1\0\1"
def veredicto(datos):
    if len(datos) < 12 or not datos[2] & 0x80:
        return "sin respuesta valida"
    if struct.unpack(">H", datos[6:8])[0]:
        return "resuelve"
    return "nxdomain" if datos[3] & 15 == 3 else "sin registros (rcode %d)" % (datos[3] & 15)
def leer(conexion, n):
    datos = b""
    while len(datos) < n:
        trozo = conexion.recv(n - len(datos))
        if not trozo:
            break
        datos += trozo
    return datos
def consulta(servidor, udp):
    tipo = socket.SOCK_DGRAM if udp else socket.SOCK_STREAM
    try:
        familia, _, _, _, direccion = socket.getaddrinfo(servidor, c["puertoDns"], 0, tipo, 0,
                                                         socket.AI_NUMERICHOST)[0]
        conexion = socket.socket(familia, tipo)
    except socket.gaierror:
        return "direccion no valida"
    except OSError as e:
        return error(e)
    conexion.settimeout(c["plazoDns"])
    q = pregunta()
    try:
        conexion.connect(direccion)
        if udp:
            conexion.send(q)
            return veredicto(conexion.recv(4096))
        conexion.sendall(struct.pack(">H", len(q)) + q)
        largo = leer(conexion, 2)
        return veredicto(leer(conexion, struct.unpack(">H", largo)[0]) if len(largo) == 2 else b"")
    except OSError as e:
        return error(e)
    finally:
        conexion.close()
servidores = list(c["dns"])
try:
    with open(c["resolv"], encoding="ascii", errors="replace") as fichero:
        servidores += [x.split()[1] for x in fichero if x.split()[:1] == ["nameserver"] and len(x.split()) > 1]
except OSError:
    pass
trabajos = {"tcp": lambda: tcp(socket.AF_INET, c["v4"]), "tcp6": lambda: tcp(socket.AF_INET6, c["v6"]),
            "dns": resolver}
for servidor in list(dict.fromkeys(servidores))[:4]:
    for udp in (True, False):
        trabajos["%s %s" % (servidor, "udp" if udp else "tcp")] = lambda s=servidor, u=udp: consulta(s, u)
hechos = {}
def correr(nombre, funcion):
    try:
        hechos[nombre] = funcion()
    except Exception as e:
        hechos[nombre] = "error " + type(e).__name__
hilos = [threading.Thread(target=correr, args=x, daemon=True) for x in trabajos.items()]
for hilo in hilos:
    hilo.start()
limite = time.monotonic() + c["plazoTotal"]
for hilo in hilos:
    hilo.join(max(0.0, limite - time.monotonic()))
for nombre in ("tcp", "tcp6", "dns"):
    r[nombre] = hechos.get(nombre, "plazo")
r["crudo"] = {x: hechos.get(x, "plazo") for x in trabajos if x not in ("tcp", "tcp6", "dns")}
print("sonda " + json.dumps(r, sort_keys=True), flush=True)
os._exit(0)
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


def orden_hijo(orden, trabajo):
    """La orden del lanzador para orden, con límites, filtro y lista blanca; crea <trabajo>/tmp y lo de dentro.
    Antes deja al padre sin volcado (blindar_padre)."""
    blindar_padre()
    for sub in ('config', 'data', 'cache', 'state', 'filmcraft'):
        os.makedirs(os.path.join(trabajo, 'tmp', sub), mode=0o700, exist_ok=True)
    ajustes = {'limites': [*LIMITES, ('RLIMIT_NPROC', hilos_del_uid() + HILOS_DEL_HIJO)],
               'entorno': entorno(trabajo)}
    return [sys.executable, '-I', '-S', '-c', LANZADOR, FILTRO.hex(), json.dumps(ajustes), *orden]


def abrir(orden, trabajo, log):
    """Hijo con stdin y stdout en tubería (MCP) y stderr al fichero log, en su sesión y con cwd en trabajo."""
    return subprocess.Popen(orden_hijo(orden, trabajo), env={}, cwd=trabajo, stdin=subprocess.PIPE,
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
