"""Transporte HTTPS de las URL firmadas del evento «montaje» (F2, paso 9, I2).

Aún sin cablear: ni handler.py ni el Dockerfile lo usan; solo sus pruebas (tests/test_transporte.py). Corre en
el proceso padre, nunca en el hijo. Solo http.client y ssl de la biblioteca estándar: ni urllib ni requests,
así que no sigue redirecciones ni lee proxies del entorno. Cada URL pasa antes por contrato.partes_url: https,
el puerto 443 y el host exacto de la lista fija.
- bajar(): GET en flujo a un fichero nuevo (O_EXCL, sin seguir enlaces). Exige un 200, un único
  Content-Length de dígitos igual a los bytes esperados, sin Transfer-Encoding; nunca lee más de esos bytes
  (el tope: 2 GiB) y exige el sha256 esperado. Si algo falla, borra el fichero a medias; si sale bien, lo
  deja en 0444.
- subir(): PUT desde un fichero normal (sin seguir enlaces y sin esperar si es un FIFO), con Content-Length;
  exige un 200 y devuelve el ETag de la respuesta (o None).
- Marca: la marca de cancelación. Cada mirar() es un GET con un plazo de 5 s: 404 = seguir; 200 con el
  cuerpo «cancelar» = parar; cualquier otra respuesta (otro estado u otro cuerpo, el plazo o un fallo de red)
  = seguir, con un contador (raras) y un aviso por motivo (avisos).
Solo se envía la cabecera Host (y Content-Length en el PUT): nada que haya que firmar aparte. Un 30x es un
error y no se sigue. Cada petición tiene un plazo total: al conectar, cada dirección del DNS se prueba con lo
que queda del plazo (no con el plazo entero) y el handshake TLS hereda ese plazo; ya conectada, un reloj corta
el socket al vencer, también a mitad de las cabeceras o del cuerpo. El contexto TLS no escribe claves aunque
haya SSLKEYLOGFILE.
Ningún error ni texto lleva la URL ni nada de ella: solo la petición, el estado HTTP, los bytes, y de un fallo
de red su clase y su errno. Las excepciones salen sin contexto encadenado. ErrorTransporte.reintentable dice
si fue un 5xx, un fallo de red (no un certificado rechazado) o el plazo; repetir o no lo decide quien llama.
La conexión se puede inyectar (conectar): las pruebas usan HTTP y TLS locales. La imagen no tiene interruptor.
"""
import functools
import hashlib
import http.client
import os
import re
import socket
import ssl
import stat
import threading
import time

import contrato

PUERTO = 443
PLAZO_MARCA = 5
PLAZO_MAXIMO = 1800
TOPE_BAJADA = contrato.MAX_BYTES_ENTRADA
TOPE_SUBIDA = contrato.MAX_SALIDA
TOPE_MARCA = 64
CANCELAR = b'cancelar'
TROZO = 1 << 20
LARGO = re.compile(r'[0-9]{1,13}')
ETAG = re.compile(r'[\x21-\x7e]{1,128}')


class ErrorTransporte(RuntimeError):
    """Fallo de una petición; el texto nunca lleva nada de la URL. reintentable: 5xx, fallo de red o plazo."""

    def __init__(self, texto, reintentable=False):
        super().__init__(texto)
        self.reintentable = reintentable


@functools.cache
def contexto_tls():
    """Verifica el certificado y el nombre del host con las CA del sistema; TLS 1.2 como mínimo. Sin -I (el
    ENTRYPOINT de la imagen), create_default_context() lee SSLKEYLOGFILE: se apaga, para que ninguna clave TLS
    acabe en /tmp, desde donde se leerían las URL firmadas de una captura."""
    contexto = ssl.create_default_context()
    contexto.minimum_version = ssl.TLSVersion.TLSv1_2
    contexto.keylog_filename = None
    return contexto


def conexion_https(host, plazo):
    """La conexión de la imagen: HTTPS al puerto 443 del host ya validado, sin proxy ni túnel."""
    return http.client.HTTPSConnection(host, PUERTO, timeout=plazo, context=contexto_tls())


def _partes(url, etiqueta):
    try:
        return contrato.partes_url(url, etiqueta)
    except contrato.ErrorContrato as error:
        texto = str(error)
    raise ErrorTransporte(texto)


def _plazo(plazo, etiqueta):
    if type(plazo) not in (int, float) or not 0 < plazo <= PLAZO_MAXIMO:
        raise ErrorTransporte(f'{etiqueta}: el plazo no va de 0 a {PLAZO_MAXIMO} s')
    return plazo


def _sistema(etiqueta, que, error):
    """Texto de un fallo de fichero: la clase y el errno, sin rutas."""
    return f'{etiqueta}: {que} ({type(error).__name__}, errno {error.errno})'


class _Peticion:
    """Una petición con plazo total. abrir() conecta (tcp) y arranca el reloj, que corta el socket al vencer."""

    def __init__(self, host, plazo, conectar, etiqueta):
        self.host, self.plazo, self.etiqueta = host, plazo, etiqueta
        self.limite = time.monotonic() + plazo
        self.vencido = threading.Event()
        self.conectar = conectar or conexion_https
        self.conexion = self.sock = self.reloj = self.respuesta = None

    def __enter__(self):
        return self

    def __exit__(self, *_):
        if self.reloj is not None:
            self.reloj.cancel()
        for abierto in (self.respuesta, self.conexion):
            try:
                if abierto is not None:
                    abierto.close()
            except OSError:  # cerrar no cambia el resultado de la petición
                pass

    def resto(self):
        resto = self.limite - time.monotonic()
        if resto <= 0 or self.vencido.is_set():
            raise ErrorTransporte(f'{self.etiqueta}: plazo de {self.plazo} s vencido', True)
        return resto

    def red(self, funcion, *argumentos):
        """funcion(*argumentos); un fallo de red o el plazo salen como ErrorTransporte, sin encadenar."""
        self.resto()
        try:
            resultado = funcion(*argumentos)
        except (OSError, http.client.HTTPException, ValueError) as error:
            texto = self.fallo(error)
            reintentable = not isinstance(error, ssl.SSLCertVerificationError)  # repetir no arregla un certificado
        else:
            self.resto()  # si el reloj cortó a mitad, lo que volvió puede estar incompleto: es el plazo
            return resultado
        raise ErrorTransporte(texto, reintentable)

    def fallo(self, error):
        if self.vencido.is_set() or time.monotonic() >= self.limite:
            return f'{self.etiqueta}: plazo de {self.plazo} s vencido'
        numero = getattr(error, 'errno', None)
        detalle = f', errno {numero}' if type(numero) is int else ''
        return f'{self.etiqueta}: fallo de red ({type(error).__name__}{detalle})'

    def cortar(self):
        self.vencido.set()
        try:  # el shutdown del socket de debajo, también si es TLS: despierta cualquier lectura o escritura
            socket.socket.shutdown(self.sock, socket.SHUT_RDWR)
        except (OSError, TypeError, ValueError):
            pass

    def tcp(self, direccion, *_):
        """Lo de socket.create_connection, con el plazo total: cada dirección del DNS se prueba con lo que queda,
        no con el plazo entero (con N direcciones mudas no tarda N plazos). El TLS hereda ese plazo del socket, y
        CPython lo aplica al handshake entero como límite (no a cada lectura): un servidor que lo manda a gotas
        no lo alarga."""
        ultimo = OSError('el DNS no dio direcciones')
        for familia, tipo, proto, _, destino in socket.getaddrinfo(*direccion, type=socket.SOCK_STREAM):
            sock = None
            try:  # también crear el socket: una familia que el kernel no abre (errno 97) pasa a la siguiente
                sock = socket.socket(familia, tipo, proto)
                sock.settimeout(self.resto())
                sock.connect(destino)
                return sock
            except OSError as error:
                ultimo = error
                if sock is not None:
                    sock.close()
            except BaseException:  # el plazo (ErrorTransporte) u otra cosa: sin dejar el socket abierto
                if sock is not None:
                    sock.close()
                raise
        raise ultimo

    def abrir(self):
        self.conexion = self.red(self.conectar, self.host, self.resto())
        self.conexion._create_connection = self.tcp  # http.client conecta con tcp(), no con create_connection
        self.red(self.conexion.connect)
        self.sock = self.conexion.sock
        self.reloj = threading.Timer(self.resto(), self.cortar)
        self.reloj.daemon = True
        self.reloj.start()

    def pedir(self, metodo, ruta, largo=None):
        def enviar():
            self.conexion.putrequest(metodo, ruta, skip_host=True, skip_accept_encoding=True)
            self.conexion.putheader('Host', self.host)
            if largo is not None:
                self.conexion.putheader('Content-Length', str(largo))
            self.conexion.endheaders()
        self.red(enviar)

    def responder(self):
        self.respuesta = self.red(self.conexion.getresponse)
        return self.respuesta

    def cuerpo(self, tope):
        """Hasta tope bytes del cuerpo de la respuesta; None si trae más."""
        datos = b''
        while not self.respuesta.isclosed() and len(datos) <= tope:
            trozo = self.red(self.respuesta.read1, tope + 1 - len(datos))
            if not trozo:
                break
            datos += trozo
        return None if len(datos) > tope else datos


def _estado(respuesta, etiqueta):
    codigo = respuesta.status
    if codigo == 200:
        return
    if 300 <= codigo < 400:
        raise ErrorTransporte(f'{etiqueta}: HTTP {codigo}: una redirección no se sigue')
    raise ErrorTransporte(f'{etiqueta}: HTTP {codigo}', codigo >= 500)


def _largo(respuesta, etiqueta):
    valores = respuesta.headers.get_all('Content-Length') or []
    if (respuesta.headers.get('Transfer-Encoding') is not None or len(valores) != 1
            or not LARGO.fullmatch(valores[0]) or respuesta.length != int(valores[0])):
        raise ErrorTransporte(f'{etiqueta}: la respuesta no trae un Content-Length exacto')
    return int(valores[0])


def _crear(destino):
    try:
        return os.open(destino, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW | os.O_CLOEXEC, 0o600)
    except OSError as error:
        texto = _sistema('GET', 'no se puede crear el destino', error)
    raise ErrorTransporte(texto)


def _escribir(fd, datos):
    vista = memoryview(datos)
    while vista:
        try:
            vista = vista[os.write(fd, vista):]
        except OSError as error:
            texto = _sistema('GET', 'no se puede escribir el destino', error)
            break
    else:
        return
    raise ErrorTransporte(texto)


def _recibir(host, ruta, fd, esperados, plazo, conectar):
    resumen, total = hashlib.sha256(), 0
    with _Peticion(host, plazo, conectar, 'GET') as peticion:
        peticion.abrir()
        peticion.pedir('GET', ruta)
        respuesta = peticion.responder()
        _estado(respuesta, 'GET')
        largo = _largo(respuesta, 'GET')
        if largo != esperados:
            raise ErrorTransporte(f'GET: Content-Length de {largo} bytes y se esperan {esperados}')
        while total < esperados:
            trozo = peticion.red(respuesta.read1, min(TROZO, esperados - total))
            if not trozo:
                raise ErrorTransporte(f'GET: llegaron {total} de {esperados} bytes', True)
            _escribir(fd, trozo)
            resumen.update(trozo)
            total += len(trozo)
    return resumen.hexdigest()


def bajar(url, destino, bytes_esperados, sha256_esperado, *, plazo, conectar=None):
    """GET de url a destino (nuevo). {'bytes', 'sha256', 'ms'}; si no, ErrorTransporte y sin destino."""
    host, ruta = _partes(url, 'GET')
    _plazo(plazo, 'GET')
    if type(bytes_esperados) is not int or not 0 < bytes_esperados <= TOPE_BAJADA:
        raise ErrorTransporte(f'GET: los bytes esperados no van de 1 a {TOPE_BAJADA}')
    if not isinstance(sha256_esperado, str) or not contrato.SHA.fullmatch(sha256_esperado):
        raise ErrorTransporte('GET: el sha256 esperado no es hex de 64')
    inicio = time.monotonic()
    fd, bien = _crear(destino), False
    try:
        if _recibir(host, ruta, fd, bytes_esperados, plazo, conectar) != sha256_esperado:
            raise ErrorTransporte('GET: el sha256 no casa')
        os.fchmod(fd, 0o444)
        bien = True
    finally:
        os.close(fd)
        if not bien:
            try:
                os.unlink(destino)
            except FileNotFoundError:
                pass
    return {'bytes': bytes_esperados, 'sha256': sha256_esperado, 'ms': round((time.monotonic() - inicio) * 1000)}


def _abrir_origen(origen):
    try:  # O_NONBLOCK: un FIFO sin escritor no cuelga el open (y luego no es un fichero normal)
        fd = os.open(origen, os.O_RDONLY | os.O_NOFOLLOW | os.O_CLOEXEC | os.O_NONBLOCK)
    except OSError as error:
        texto = _sistema('PUT', 'no se puede abrir el origen', error)
    else:
        if stat.S_ISREG(os.fstat(fd).st_mode):
            return fd
        os.close(fd)
        texto = 'PUT: el origen no es un fichero normal'
    raise ErrorTransporte(texto)


def _leer(fd, cuantos):
    try:
        return os.read(fd, cuantos)
    except OSError as error:
        texto = _sistema('PUT', 'no se puede leer el origen', error)
    raise ErrorTransporte(texto)


def subir(url, origen, *, plazo, conectar=None):
    """PUT del fichero origen a url. {'bytes', 'sha256', 'ms', 'etag'} de lo enviado (etag: la cabecera ETag de la
    respuesta, None si falta o no es ASCII visible de 128 como mucho); si no, ErrorTransporte."""
    host, ruta = _partes(url, 'PUT')
    _plazo(plazo, 'PUT')
    inicio = time.monotonic()
    fd = _abrir_origen(origen)
    resumen, enviados = hashlib.sha256(), 0
    try:
        total = os.fstat(fd).st_size
        if total > TOPE_SUBIDA:
            raise ErrorTransporte(f'PUT: el origen pasa de {TOPE_SUBIDA} bytes')
        with _Peticion(host, plazo, conectar, 'PUT') as peticion:
            peticion.abrir()
            peticion.pedir('PUT', ruta, total)
            while enviados < total:
                trozo = _leer(fd, min(TROZO, total - enviados))
                if not trozo:
                    break
                peticion.red(peticion.conexion.send, trozo)
                resumen.update(trozo)
                enviados += len(trozo)
            if enviados != total or os.fstat(fd).st_size != total:
                raise ErrorTransporte('PUT: el origen cambió de tamaño mientras se subía')
            respuesta = peticion.responder()
            _estado(respuesta, 'PUT')
            etag = respuesta.headers.get('ETag')
    finally:
        os.close(fd)
    return {'bytes': total, 'sha256': resumen.hexdigest(), 'ms': round((time.monotonic() - inicio) * 1000),
            'etag': etag if isinstance(etag, str) and ETAG.fullmatch(etag) else None}


class Marca:
    """La marca de cancelación de cancelUrl. mirar(): True = parar; False = seguir."""

    def __init__(self, url, *, plazo=PLAZO_MARCA, conectar=None):
        self.host, self.ruta = _partes(url, 'marca')
        self.plazo = _plazo(plazo, 'marca')
        self.conectar = conectar
        self.consultas, self.raras, self.avisos = 0, 0, {}

    def mirar(self):
        self.consultas += 1
        try:
            with _Peticion(self.host, self.plazo, self.conectar, 'marca') as peticion:
                peticion.abrir()
                peticion.pedir('GET', self.ruta)
                codigo = peticion.responder().status
                if codigo == 404:
                    return False
                cuerpo = peticion.cuerpo(TOPE_MARCA) if codigo == 200 else None
                if cuerpo is not None and cuerpo.strip() == CANCELAR:
                    return True
                aviso = f'marca: HTTP {codigo}' + (' sin «cancelar»' if codigo == 200 else '')
        except ErrorTransporte as error:
            aviso = str(error)
        self.raras += 1
        self.avisos[aviso] = self.avisos.get(aviso, 0) + 1
        return False

    def resumen(self):
        """Para el recibo: consultas, raras y cuántas veces salió cada aviso."""
        return {'consultas': self.consultas, 'raras': self.raras, 'avisos': dict(sorted(self.avisos.items()))}
