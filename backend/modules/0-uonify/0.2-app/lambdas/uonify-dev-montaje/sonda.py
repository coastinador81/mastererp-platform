"""Sonda de red del hijo del motor (F2, paso 7): el programa que handler.py lanza por el guardián antes de FilmCraft.

Vivía en exec_guard.py como exec_guard.SONDA; desde I3a (paso 9) es un módulo propio para que el guardián tenga
sitio para los límites por caso. El texto del programa es el mismo, byte a byte. handler.red() lo lanza con
python3 -I -S por exec_guard.lanzar y lee su única línea «sonda {json}». Solo biblioteca estándar.
"""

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
