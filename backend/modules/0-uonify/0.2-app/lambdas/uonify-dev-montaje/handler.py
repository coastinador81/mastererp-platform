"""Uonify · motor de montaje: handler de la Lambda de pruebas uonify-dev-montaje-medida (F2, pasos 4, 7 y 8).

Solo dos eventos: {"evento": "ping"} y {"evento": "humo"}. Los lanza la CI con el rol uonify-dev-gha-montaje
(uonify-montaje-medida.yml); nada de la api, la base ni el producto llama aquí. Cualquier otro evento devuelve
un error de esquema sin lanzar nada.
- Al arrancar (import), calcula el sha256 de filmcraft-cli: si no es el de la decisión 4 (fbcc344b…), falla y
  la función no arranca. Si la huella cambia después, ningún evento lanza nada.
- Todo proceso hijo sale del guardián (exec_guard.py): lista blanca de entorno, modo OFFLINE, HOME y XDG bajo
  /tmp, límites, plazo, limpieza de su sesión, el padre sin volcado (PR_SET_DUMPABLE = 0) y, si la plataforma
  lo deja, un filtro seccomp sin red. Si no lo deja (Lambda), lanza igual y «aislamientoRed» dice
  «red-privada»: la red del hijo la quita la VPC. La Runtime API de Lambda sigue al alcance del hijo por
  loopback (127.0.0.1:9001): la VPC no la corta (ver exec_guard.py).
- Antes de filmcraft-cli, ping y humo lanzan por el guardián la sonda del hijo (sonda.SONDA), en hilos y
  con un plazo duro de 10 s: TCP a una IP pública por IPv4 y por IPv6 (3 s), el nombre por getaddrinfo y
  consultas DNS crudas (UDP y TCP, puerto 53, 1 s) a 169.254.169.253 y a cada nameserver de /etc/resolv.conf,
  y si lee el environ del padre y el de PID 1. Falla cerrado, y el motivo va al recibo: filmcraft-cli solo se
  lanza si los dos TCP dan EPERM (filtro), «plazo» (la VPC sin salida pierde el paquete) o sin ruta (errno 101
  o 113), el de IPv6 también sin IPv6 o sin dirección IPv6 (errno 97 o 99, TCP6_SIN_SALIDA), y, salvo con el
  filtro, si ningún DNS resuelve («el hijo resolvería nombres …»). childNoNetwork es true solo con los dos TCP
  sin salida y ningún DNS que resuelva; el ok del ping y el del humo lo exigen.
- «credenciales» (ping y humo): PR_SET_DUMPABLE, si el hijo lee el environ del padre y los nombres de las claves
  AWS_ de /proc/1/environ, y «aislamientoCredenciales»: «cerrado» o «abierto (motivos)». En F2 es un dato que
  no frena (sin red no hay por dónde sacarlas; decisión (c)); en F3, con salida a Google, bloqueará. Como el
  hijo podría copiar una credencial en su salida, tapar() pone «***» en su lugar antes de cada recorte de lo
  que sale del hijo (log, --version, errores, sonda; driver.py no recorta nada), y manejar() lo repite sobre la
  respuesta entera. Límites aceptados en F2 (Lambda niega PR_SET_DUMPABLE y un hijo hostil lee el environ del
  padre): tapar() solo reconoce el valor literal y entero, y el hijo puede trocearlo o codificarlo; puede
  escribir en la salida del handler por /proc/<ppid>/fd/1, que no pasa por tapar(), y hablar con la Runtime API
  por loopback. La defensa de fondo, que el hijo no pueda leer las credenciales, es de F3. Hoy lo acotan el
  binario fijado por su huella y el rol de ejecución casi sin permisos.
- Ping y humo hacen una foto de los procesos de su uid antes de lanzar y, al cerrar, matan los nuevos que
  queden (también los que salieron de su sesión con setsid) y los anotan en «procesos».
- ping: la huella, el «CPU part», la memoria, /tmp, /dev/shm, glibc, Python y el uid; como datos, la sonda, el
  aislamiento y la versión de filmcraft-cli (plazo de 10 s). «ok» exige la huella y childNoNetwork true.
- humo: el primer montaje sintético, sin entradas de fuera. Genera en /tmp/craft/work/inputs un PNG de
  1280×720 (barras de color, con zlib) y un WAV de 4 s (tono de 1 kHz), y driver.py monta 4 s a 24 fps,
  guarda, reabre y exporta /work/out/humo.mp4 (/work es el enlace de la imagen a /tmp/craft/work). Después,
  mp4_check.py comprueba el MP4 (avc1, 1280×720, 96±1 muestras, 4 s a 24 fps) y se mira que el .fcproj solo
  guarde rutas /work. Devuelve la sonda, las fases en ms, los picos de RSS y de hilos del hijo, cómo acabó
  cada proceso (por su entrada, SIGTERM o SIGKILL), el uso de /tmp, el resultado de mp4_check y el log del
  hijo recortado y sin datos de imagen. Limpia /tmp/craft al empezar y al acabar (en un finally propio, pase
  lo que pase con el recibo), y verifica que no quedan procesos ni ficheros nuevos en /tmp: cleanupVerified,
  que su ok exige.
Una línea de log por invocación, sin rutas ni contenido del evento.
"""
import array
import hashlib
import json
import math
import os
import platform
import re
import shutil
import struct
import sys
import time
import wave
import zlib

import driver
import exec_guard
import mp4_check
import sonda

BINARIO = '/opt/filmcraft/bin/filmcraft-cli'
SHA256_BINARIO = 'fbcc344b985c4330c63f2e967e2e3c7be160c13b68c3dfd0861932e9949559aa'
TRABAJO = '/tmp/craft/work'
VISTA = '/work'
SONDA_NOMBRE = 'example.com'
SONDA_DESTINO = ('1.1.1.1', 443)
SONDA_DESTINO6 = ('2606:4700:4700::1111', 443)
SONDA_DNS = ('169.254.169.253',)
SONDA_RESOLV = '/etc/resolv.conf'
SONDA_PUERTO_DNS = 53
PLAZO_VERSION, PLAZO_SONDA, PLAZO_TCP, PLAZO_DNS = 10, 10, 3.0, 1.0
# Lo que cada sonda TCP (IPv4 e IPv6) tiene que dar para lanzar filmcraft-cli: el filtro (EPERM), la VPC sin
# salida (el paquete se pierde: «plazo») o sin ruta (101 ENETUNREACH, 113 EHOSTUNREACH). Con «conecta», una
# conexión rechazada u otra cosa no hay prueba de que el hijo no sale y no se lanza (decisión (c)).
TCP_SIN_SALIDA = ('eperm', 'plazo', 'errno 101', 'errno 113')
# La sonda IPv6 admite además errno 97 (EAFNOSUPPORT: el kernel no tiene IPv6 y ni siquiera se crea el socket) y
# errno 99 (EADDRNOTAVAIL, como en el ping del 25-11 en la VPC). El 99 solo prueba que la función no tiene ninguna
# dirección IPv6 de origen: no sale ninguna conexión normal. Un paquete con origen falso necesitaría además una
# ruta IPv6, y la VPC sin IPv6 lo descarta; por eso medida/funcion.py exige Ipv6AllowedForDualStack false. Para
# IPv4 no cuentan: la función sí tiene dirección IPv4, y ahí un 97 o un 99 sería un fallo raro, no la prueba de
# que no sale.
TCP6_SIN_SALIDA = TCP_SIN_SALIDA + ('errno 97', 'errno 99')
# Credenciales del entorno del handler que no pueden llegar al recibo aunque el hijo las copie (lee el environ del
# padre si la plataforma niega PR_SET_DUMPABLE): las AWS_* con KEY, SECRET o TOKEN en el nombre (AWS_ACCESS_KEY_ID,
# AWS_SECRET_ACCESS_KEY, AWS_SESSION_TOKEN…) cuyo valor tenga 8 caracteres o más.
CREDENCIAL, CREDENCIAL_MINIMO, TAPADO = ('KEY', 'SECRET', 'TOKEN'), 8, '***'
SIN_DNS = 'el hijo resolvería nombres (dns resuelve): falta el filtro DNS de la VPC'
LOG_LINEAS, LOG_ANCHO, LOG_COLA = 40, 300, 256 << 10
FASES = ('red', 'entradas', 'montar', 'reabrir', 'exportar', 'cerrar', 'comprobar', 'limpiar')
ANSI = re.compile(r'\x1b\[[0-9;?]*[A-Za-z]')
IMAGEN = re.compile(r'[A-Za-z0-9+/=]{120,}|data:image/|iVBORw0KGgo')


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


def ms(desde):
    return round((time.monotonic() - desde) * 1000)


def limpiar_tmp():
    """Borra /tmp/craft entero (la carpeta de trabajo, sus registros y lo que dejara un run anterior)."""
    shutil.rmtree(os.path.dirname(TRABAJO), ignore_errors=True)


def borrar(ruta):
    try:
        if os.path.isdir(ruta) and not os.path.islink(ruta):
            shutil.rmtree(ruta)
        else:
            os.remove(ruta)
    except OSError:
        pass


def tapar(dato):
    """dato (un texto, o un dict, lista o tupla con textos, también en las claves) con «***» en lugar del valor de
    cada credencial del entorno del handler (CREDENCIAL), primero las más largas. Va antes de cualquier recorte
    de lo que sale del hijo: un valor cortado ya no se reconoce. Solo tapa el valor literal y entero (ver los
    límites de F2 en el docstring del módulo)."""
    valores = sorted({v for k, v in os.environ.items() if k.startswith('AWS_') and len(v) >= CREDENCIAL_MINIMO
                      and any(x in k for x in CREDENCIAL)}, key=len, reverse=True)

    def cambiar(x):
        if isinstance(x, str):
            for valor in valores:
                x = x.replace(valor, TAPADO)
            return x
        if isinstance(x, dict):
            return {cambiar(k): cambiar(v) for k, v in x.items()}
        if isinstance(x, (list, tuple)):
            return type(x)(cambiar(y) for y in x)
        return x
    return cambiar(dato)


def version():
    try:
        codigo, salida, errores, tiempo = exec_guard.lanzar([BINARIO, '--version'], TRABAJO, PLAZO_VERSION)
    except OSError as error:  # ni el lanzador arrancó (p. ej., sin procesos libres): es un dato, no tumba el ping
        return {'filmcraftVersion': None, 'filmcraftExit': None, 'filmcraftMs': 0, 'aislamientoRed': None,
                'filmcraftError': f'no se pudo lanzar: {type(error).__name__}'}
    salida, errores = tapar(salida), tapar(errores)  # antes de los recortes de abajo
    modo, motivo = exec_guard.aislamiento(errores)[0], exec_guard.parada(errores)
    resto = '\n'.join(x for x in errores.splitlines() if not x.startswith(exec_guard.MARCA + ' ')).strip()
    datos = {'filmcraftVersion': None, 'filmcraftExit': codigo, 'filmcraftMs': tiempo, 'filmcraftError': None,
             'aislamientoRed': modo}
    if codigo is None:
        datos['filmcraftError'] = f'plazo de {PLAZO_VERSION} s agotado'
    elif motivo or modo is None:
        datos['filmcraftError'] = motivo or resto[-300:] or f'el lanzador salió con {codigo}'
    elif codigo < 0:
        datos['filmcraftError'] = f'filmcraft-cli murió con la señal {-codigo}'
    elif codigo != 0 or not salida.strip():
        datos['filmcraftError'] = f'filmcraft-cli salió con {codigo}: {resto[-300:]}'
    else:
        datos['filmcraftVersion'] = salida.strip()[:200]
    return datos


def credenciales(volcado, vistos):
    """Bloque «credenciales» del recibo: lo que el hijo podría leer de las claves AWS_ del rol (solo nombres)."""
    padre, pid1 = vistos.get('environ'), vistos.get('pid1')
    claves = [str(x)[:64] for x in vistos.get('pid1Aws') or []][:20]
    motivos = [texto for texto, mal in (
        (f'PR_SET_DUMPABLE {volcado}', volcado != 'puesto'),
        ('sin sonda del hijo', padre is None),
        ('el hijo lee el environ del padre', padre == 'legible'),
        ('/proc/1/environ trae ' + ', '.join(claves), bool(claves)),
    ) if mal]
    return {'prctlDumpable': volcado, 'environPadre': padre, 'environPid1': pid1, 'clavesAwsPid1': claves,
            'aislamientoCredenciales': f'abierto ({"; ".join(motivos)})' if motivos else 'cerrado'}


def red():
    """Sonda del hijo, por el guardián y con el padre sin volcado: redHijo (TCP, TCP6 y DNS), childNoNetwork
    (el TCP en TCP_SIN_SALIDA, el TCP6 en TCP6_SIN_SALIDA y ningún DNS que resuelva), el aislamiento con su
    detalle y «credenciales»."""
    datos = {'childNoNetwork': False, 'aislamientoRed': None, 'aislamientoDetalle': None}
    volcado = exec_guard.blindar_padre()
    ajustes = {'nombre': SONDA_NOMBRE, 'v4': SONDA_DESTINO, 'v6': SONDA_DESTINO6, 'dns': SONDA_DNS,
               'resolv': SONDA_RESOLV, 'puertoDns': SONDA_PUERTO_DNS, 'pid1': '/proc/1/environ', 'plazoTcp': PLAZO_TCP,
               'plazoDns': PLAZO_DNS, 'plazoTotal': PLAZO_TCP + 1}
    orden = [sys.executable, '-I', '-S', '-c', sonda.SONDA, json.dumps(ajustes)]
    try:
        codigo, salida, errores, tiempo = exec_guard.lanzar(orden, TRABAJO, PLAZO_SONDA)
    except OSError as error:
        return {**datos, 'redHijo': {'error': f'no se pudo lanzar: {type(error).__name__}'},
                'credenciales': credenciales(volcado, {})}
    salida, errores = tapar(salida), tapar(errores)  # antes de leerla y de sus recortes
    datos['aislamientoRed'], datos['aislamientoDetalle'] = exec_guard.aislamiento(errores)
    try:
        vistos = next((json.loads(x[6:]) for x in salida.splitlines() if x.startswith('sonda ')), {})
    except ValueError:
        vistos = {}
    vistos = vistos if isinstance(vistos, dict) else {}
    datos['credenciales'] = credenciales(volcado, vistos)
    if not all(isinstance(vistos.get(x), str) for x in ('tcp', 'tcp6', 'dns')):
        motivo = exec_guard.parada(errores) or f'la sonda salió con {codigo}'
        return {**datos, 'redHijo': {'error': motivo, 'ms': tiempo}}
    crudo = {str(k): str(v) for k, v in vistos.get('crudo').items()} if isinstance(vistos.get('crudo'), dict) else {}
    resuelve = vistos['dns'] == 'resuelve' or 'resuelve' in crudo.values()
    datos['redHijo'] = {'tcp': vistos['tcp'], 'tcp6': vistos['tcp6'], 'dns': vistos['dns'], 'dnsCrudo': crudo,
                        'dnsResuelve': resuelve, 'ms': tiempo}
    datos['childNoNetwork'] = vistos['tcp'] in TCP_SIN_SALIDA and vistos['tcp6'] in TCP6_SIN_SALIDA and not resuelve
    return datos


def bloqueo(datos):
    """Por qué no se lanza filmcraft-cli tras la sonda (datos de red()), o None si prueba que el hijo no sale.
    Falla cerrado (decisión (c)): sin sonda, con un TCP que no da TCP_SIN_SALIDA, un TCP6 que no da
    TCP6_SIN_SALIDA o, salvo con el filtro seccomp (que deja resolver por AF_UNIX a un demonio local), con un DNS
    que resuelve."""
    red_hijo = datos.get('redHijo') or {}
    tcp, tcp6 = red_hijo.get('tcp'), red_hijo.get('tcp6')
    if tcp is None or tcp6 is None:
        return f'sin sonda de red ({red_hijo.get("error")})'
    if tcp not in TCP_SIN_SALIDA:
        return f'el hijo tendría red (tcp {tcp}): falta la VPC sin salida'
    if tcp6 not in TCP6_SIN_SALIDA:
        return f'el hijo tendría red por IPv6 (tcp6 {tcp6}): falta la VPC sin salida'
    if red_hijo.get('dnsResuelve') is not False and datos.get('aislamientoRed') != 'seccomp':
        return SIN_DNS
    return None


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
        antes = exec_guard.foto()
        limpiar_tmp()
        try:
            respuesta.update(red())  # primero la sonda: sin prueba de que el hijo no sale, no se lanza el binario
            motivo = bloqueo(respuesta)
            respuesta.update(version() if motivo is None else {
                'filmcraftVersion': None, 'filmcraftExit': None, 'filmcraftMs': 0,
                'filmcraftError': f'no se lanza: {motivo}'})
        finally:
            respuesta['procesos'] = exec_guard.limpiar_nuevos(antes)
            limpiar_tmp()
    else:
        respuesta.update(filmcraftVersion=None, filmcraftExit=None, filmcraftMs=0, aislamientoRed=None,
                         aislamientoDetalle=None, filmcraftError='huella distinta: no se lanza', childNoNetwork=False,
                         redHijo=None, credenciales=None, procesos=None)
    respuesta.update(entorno())
    # La huella y el hijo sin red; la versión, el aislamiento y las credenciales son datos (en F2).
    respuesta['ok'] = respuesta['binaryShaMatches'] and respuesta['childNoNetwork'] is True
    return respuesta


def png(ruta, ancho=1280, alto=720):
    """PNG RGB de 8 barras verticales de color, comprimido con zlib (ancho múltiplo de 8)."""
    barras = (b'\xeb\xeb\xeb', b'\xeb\xeb\x10', b'\x10\xeb\xeb', b'\x10\xeb\x10',
              b'\xeb\x10\xeb', b'\xeb\x10\x10', b'\x10\x10\xeb', b'\x10\x10\x10')
    fila = b'\x00' + b''.join(color * (ancho // len(barras)) for color in barras)

    def trozo(tipo, datos):
        return struct.pack('>I', len(datos)) + tipo + datos + struct.pack('>I', zlib.crc32(tipo + datos))
    with open(ruta, 'wb') as fichero:
        fichero.write(b'\x89PNG\r\n\x1a\n' + trozo(b'IHDR', struct.pack('>IIBBBBB', ancho, alto, 8, 2, 0, 0, 0))
                      + trozo(b'IDAT', zlib.compress(fila * alto)) + trozo(b'IEND', b''))


def wav(ruta, segundos=4):
    """WAV mono de 16 bits a 48 kHz con un tono de 1 kHz a −20 dBFS (48 muestras por periodo)."""
    periodo = array.array('h', (round(3277 * math.sin(2 * math.pi * n / 48)) for n in range(48)))
    if sys.byteorder != 'little':
        periodo.byteswap()
    with wave.open(ruta, 'wb') as salida:
        salida.setnchannels(1)
        salida.setsampwidth(2)
        salida.setframerate(48000)
        salida.writeframes(periodo.tobytes() * (segundos * 1000))


def proyecto(ruta):
    """Rutas absolutas que guarda el .fcproj (JSON de FilmCraft) y si todas van por /work, no por /tmp."""
    with open(ruta, encoding='utf-8') as fichero:
        texto = fichero.read()
    rutas = sorted(set(re.findall(r'"(/[^"]*)"', texto)))
    return {'bytes': len(texto.encode()), 'rutas': rutas[:20],
            'soloWork': bool(rutas) and all(x.startswith(VISTA + '/') for x in rutas)}


def bytes_en(carpeta):
    """Bytes de los ficheros bajo carpeta, sin seguir enlaces (un enlace roto cuenta lo suyo, no falla)."""
    total = 0
    for raiz, _, ficheros in os.walk(carpeta):
        for nombre in ficheros:
            try:
                total += os.lstat(os.path.join(raiz, nombre)).st_size
            except OSError:
                continue
    return total


def leer(ruta, desde_el_final):
    """Texto de un registro del hijo: los 4 KB del principio (marcas del guardián) o la cola de 256 KB, sin la línea
    que corte ese límite (podría traer un trozo de credencial, que tapar() ya no reconoce)."""
    try:
        with open(ruta, 'rb') as fichero:
            if desde_el_final:
                desde = max(0, os.fstat(fichero.fileno()).st_size - LOG_COLA)
                fichero.seek(desde)
                datos = fichero.read()
                return (datos.partition(b'\n')[2] if desde else datos).decode('utf-8', 'replace')
            datos = fichero.read(4097)
            return (datos[:4096].rpartition(b'\n')[0] if len(datos) > 4096 else datos).decode('utf-8', 'replace')
    except OSError:
        return ''


def log_hijo(rutas):
    """Las últimas líneas de los registros del hijo, tapadas (tapar, tras quitar los códigos ANSI y antes de
    recortar), recortadas, sin marcas del guardián ni datos de imagen."""
    lineas = []
    for ruta in rutas:
        nombre = os.path.basename(ruta).rsplit('.', 1)[0]
        for linea in leer(ruta, True).splitlines():
            linea = tapar(''.join(c for c in ANSI.sub('', linea) if c.isprintable()).strip())
            if linea and not linea.startswith(exec_guard.MARCA + ' ') and not IMAGEN.search(linea):
                lineas.append(f'{nombre}: {linea}'[:LOG_ANCHO])
    return lineas[-LOG_LINEAS:]


def humo():
    inicio = time.monotonic()
    actual = huella(BINARIO)
    recibo = {'ok': False, 'evento': 'humo', 'binarySha256': actual, 'binaryShaMatches': actual == SHA256_BINARIO,
              'aislamientoRed': None, 'aislamientoDetalle': None, 'childNoNetwork': False, 'redHijo': None,
              'credenciales': None, 'procesos': None, 'fallos': []}
    if not recibo['binaryShaMatches']:
        recibo['fallos'].append('huella distinta: no se lanza')
        recibo.update(entorno())
        return recibo
    raiz = os.path.dirname(TRABAJO)
    base = os.path.dirname(raiz)
    antes, procesos_antes = set(os.listdir(base)), exec_guard.foto()
    fases, datos, logs, parada = {}, {}, [], None

    def abrir(extra, nombre):
        logs.append(os.path.join(raiz, 'registro', nombre + '.log'))
        with open(logs[-1], 'wb') as log:
            return exec_guard.abrir([BINARIO, 'mcp', *extra], TRABAJO, log)
    limpiar_tmp()
    try:
        t = time.monotonic()
        recibo.update(red())  # primero la sonda: sin prueba de que el hijo no sale, no se lanza el binario
        fases['red'] = ms(t)
        motivo = bloqueo(recibo)
        if motivo:
            recibo['fallos'].append(f'no se lanza filmcraft-cli: {motivo}')
        else:
            t = time.monotonic()
            for carpeta in (os.path.join(TRABAJO, 'inputs'), os.path.join(TRABAJO, 'out'),
                            os.path.join(raiz, 'registro')):
                os.makedirs(carpeta)
            png(os.path.join(TRABAJO, 'inputs', 'fondo.png'))
            wav(os.path.join(TRABAJO, 'inputs', 'tono.wav'))
            fases['entradas'] = ms(t)
            driver.montar(abrir, exec_guard.cerrar, VISTA, datos, exec_guard.estado)
            t = time.monotonic()
            recibo['mp4'] = mp4_check.comprobar(os.path.join(TRABAJO, 'out', 'humo.mp4'))
            recibo['proyecto'] = proyecto(os.path.join(TRABAJO, 'out', 'humo.fcproj'))
            fases['comprobar'] = ms(t)
    except Exception as error:  # el motor, el sistema o un dato inesperado: el texto, entero, se tapa y se recorta
        recibo['fallos'].append(tapar(f'{type(error).__name__}: {error}')[:500])
    finally:
        try:
            if logs:  # el aislamiento con el que corrió filmcraft-cli; sin él, se queda el de la sonda
                cabeza = tapar(leer(logs[0], False))
                recibo['aislamientoRed'], recibo['aislamientoDetalle'] = exec_guard.aislamiento(cabeza)
                parada = exec_guard.parada(cabeza)
            recibo['hijo'] = {'salidas': datos.get('salidas'), 'finales': datos.get('finales'),
                              'rssPicoBytes': datos.get('rssPicoBytes'), 'hilosPico': datos.get('hilosPico'),
                              'log': log_hijo(logs)}
            recibo['tmp'] = {'bytesPico': bytes_en(raiz)}
        except Exception as error:  # la evidencia no puede dejar sin limpiar: va al recibo y se sigue
            recibo['fallos'].append(tapar(f'recibo incompleto: {type(error).__name__}: {error}')[:500])
        finally:  # siempre: matar lo que quede del hijo, borrar /tmp/craft y mirar qué queda en /tmp
            t = time.monotonic()
            recibo['procesos'] = exec_guard.limpiar_nuevos(procesos_antes)
            limpiar_tmp()
            ajenos = sorted(set(os.listdir(base)) - antes)
            for nombre in ajenos:  # lo que el hijo dejó en /tmp fuera de /tmp/craft: se anota y se borra
                borrar(os.path.join(base, nombre))
            recibo.setdefault('tmp', {}).update(ajenos=ajenos[:10], quedan=sorted(set(os.listdir(base)) - antes)[:10])
            fases['limpiar'] = ms(t)
    fases.update(datos.get('fases') or {})
    recibo['fases'] = {x: fases[x] for x in FASES if x in fases}
    recibo['fases']['total'] = ms(inicio)
    limpias = datos.get('limpias')  # None: filmcraft-cli no llegó a lanzarse (la sesión de la sonda la limpia lanzar)
    sesiones = limpias is None or (bool(limpias) and all(x is True for x in limpias))
    quedan = None if recibo['procesos'] is None else recibo['procesos']['quedan']  # None: sin /proc, sin verificar
    recibo['cleanupVerified'] = (sesiones and quedan == [] and not os.path.exists(raiz)
                                 and not recibo['tmp']['quedan'])
    for clave in ('secuencia', 'projectReopened', 'completed', 'offlineMedia', 'exportacion'):
        recibo[clave] = datos.get(clave)
    if parada:
        recibo['fallos'].append(f'el guardián no lanzó filmcraft-cli: {parada}')
    if not recibo['fallos']:
        mp4, guardado, salidas = recibo.get('mp4') or {}, recibo.get('proyecto') or {}, datos.get('salidas')
        recibo['fallos'] = [texto for texto, mal in (
            (f'el hijo no está sin red (childNoNetwork {recibo["childNoNetwork"]}): {recibo["redHijo"]}',
             recibo['childNoNetwork'] is not True),
            (f'filmcraft-cli no acabó con 0 en sus dos procesos: {salidas} (cómo acabaron: {datos.get("finales")})',
             salidas != [0, 0]),
            ('el MP4 no pasa mp4_check: ' + '; '.join(mp4.get('fallos') or []), mp4.get('ok') is not True),
            (f'el .fcproj guarda rutas fuera de {VISTA}: {guardado.get("rutas")}',
             guardado.get('soloWork') is not True),
        ) if mal]
    if not recibo['cleanupVerified']:
        recibo['fallos'].append(f'limpieza sin verificar: sesiones {limpias}, procesos que quedan '
                                f'{"sin /proc" if quedan is None else quedan}, restos en /tmp {recibo["tmp"]["quedan"]}')
    recibo.update(entorno())
    recibo['ok'] = not recibo['fallos']
    return recibo


EVENTOS = {'ping': ping, 'humo': humo}


def manejar(evento, contexto):
    """Punto de entrada de Lambda (CMD handler.manejar)."""
    nombre = evento.get('evento') if isinstance(evento, dict) else None
    if not isinstance(nombre, str) or nombre not in EVENTOS or evento != {'evento': nombre}:
        print(json.dumps({'evento': None, 'ok': False, 'error': 'esquema'}))
        return {'ok': False, 'error': 'esquema',
                'mensaje': 'Evento no admitido: solo existen {"evento": "ping"} y {"evento": "humo"}.'}
    respuesta = tapar(EVENTOS[nombre]())  # también lo que llega sin recortar (driver, .fcproj, /tmp, procesos)
    linea = {'evento': nombre, 'ok': respuesta['ok'], 'binaryShaMatches': respuesta['binaryShaMatches'],
             'aislamientoRed': respuesta['aislamientoRed']}
    if nombre == 'ping':
        linea.update(filmcraftExit=respuesta['filmcraftExit'], childNoNetwork=respuesta['childNoNetwork'])
    else:
        linea.update(mp4Ok=(respuesta.get('mp4') or {}).get('ok') is True, ms=respuesta.get('fases', {}).get('total'))
    print(json.dumps(linea))
    return respuesta


HUELLA_AL_ARRANCAR = comprobar_binario()
