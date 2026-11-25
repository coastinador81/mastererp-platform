"""Pruebas de transporte.py (F2, paso 9, I2) con servidores HTTP y TLS locales.

Sin red ni AWS: cada prueba levanta su servidor en 127.0.0.1 y se lo pasa a transporte con conectar (la imagen
no tiene interruptor: sin conectar, HTTPS al host de la lista). El servidor contesta con el guion de la
prueba, a gotas si hace falta, y anota lo que recibe. Cubren: bytes y sha256 exactos, más o menos bytes, sin
Content-Length o con Transfer-Encoding, 30x que no se sigue, 4xx y 5xx, plazos (también con las cabeceras o
el cuerpo a gotas), el PUT y la marca (404, «cancelar», otro cuerpo, 5xx y su plazo de 5 s). En cada error y
aviso se mira que no lleve la URL, «https://», «X-Amz-», la firma ni la credencial de sesión, y que no
encadene otra excepción. Con openssl a mano (el Mac, la CI y la base arm64 lo tienen), también TLS con la
conexión de la imagen: acepta un certificado de confianza para el host y rechaza el mismo con las CA del sistema.
"""
import ast
import hashlib
import http.client
import http.server
import json
import os
import pathlib
import shutil
import socket
import ssl
import stat
import subprocess
import sys
import tempfile
import threading
import time
import traceback
import unittest
from unittest import mock

AQUI = pathlib.Path(__file__).resolve().parent.parent
if str(AQUI) not in sys.path:
    sys.path.insert(0, str(AQUI))
import contrato  # noqa: E402
import transporte  # noqa: E402

H, R, CUBO = contrato.HOST_CUBO, contrato.HOST_REGIONAL, contrato.CUBO
FIRMA = hashlib.sha256(b'firma de transporte').hexdigest()
SESION = 'SesionDeTransporte' + 'w' * 48
CONSULTA = ('X-Amz-Algorithm=AWS4-HMAC-SHA256&X-Amz-Credential=PRUEBA%2F20261125%2Feu-west-1%2Fs3%2Faws4_request'
            '&X-Amz-Date=20261125T120000Z&X-Amz-Expires=3600&X-Amz-SignedHeaders=host'
            f'&X-Amz-Security-Token={SESION}&X-Amz-Signature={FIRMA}')
RUTA = '/run-1/entradas/clip-1.mp4'
URL = f'https://{H}{RUTA}?{CONSULTA}'
URL_REGIONAL = f'https://{R}:443/{CUBO}/run-1/salidas/final.mp4?{CONSULTA}'
PROHIBIDOS = ('https://', 'X-Amz-', FIRMA, SESION, 'PRUEBA%2F', 'clip-1.mp4', 'final.mp4', 'run-1')
DATOS = bytes(range(256)) * 4096
SHA_DATOS = hashlib.sha256(DATOS).hexdigest()
OPENSSL = shutil.which('openssl')
CERTIFICADO = f'''[req]
distinguished_name = dn
x509_extensions = ext
prompt = no
[dn]
CN = uonify-prueba
[ext]
basicConstraints = critical,CA:TRUE
keyUsage = critical,digitalSignature,keyCertSign
extendedKeyUsage = serverAuth
subjectKeyIdentifier = hash
subjectAltName = DNS:{H},DNS:{R},IP:127.0.0.1
'''


def puerto_cerrado():
    with socket.socket() as libre:
        libre.bind(('127.0.0.1', 0))
        return libre.getsockname()[1]


def sin_conectar(host, plazo):
    raise AssertionError('no tenía que conectar')


class Servidor:
    """HTTP (o TLS) en 127.0.0.1. Cada petición recibe el paso siguiente del guion, que dice el estado, las
    cabeceras, el cuerpo y cómo mandarlo: espera (antes), enviar (solo esos bytes y cierra), gota y pausa
    (a trozos) o goteo (una cabecera sin fin, una letra cada 50 ms y 8 s como mucho). Anota cada petición."""

    def __init__(self, guion, tls=None):
        self.guion, self.peticiones, self.llamadas, self.sni = list(guion), [], [], []
        self.parar, dueno, contexto = threading.Event(), self, None
        if tls is not None:
            contexto = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
            contexto.load_cert_chain(*tls)
            contexto.sni_callback = lambda _socket, nombre, _contexto: self.sni.append(nombre)

        class Manejador(http.server.BaseHTTPRequestHandler):
            def setup(self):
                if contexto is not None:
                    self.request = contexto.wrap_socket(self.request, server_side=True)
                super().setup()

            def finish(self):
                try:
                    super().finish()
                finally:  # el socket TLS es otro objeto: socketserver solo cierra el de antes
                    self.request.close()

            def do_GET(self):
                dueno.atender(self)

            do_PUT = do_GET

            def log_message(self, *_):
                pass

        class Http(http.server.ThreadingHTTPServer):
            def handle_error(self, *_):  # los cortes y los TLS rechazados son parte de las pruebas
                pass

        self.http = Http(('127.0.0.1', 0), Manejador)
        self.puerto = self.http.server_port
        threading.Thread(target=self.http.serve_forever, kwargs={'poll_interval': 0.02}, daemon=True).start()

    def conectar(self, host, plazo):
        self.llamadas.append((host, plazo))
        return http.client.HTTPConnection('127.0.0.1', self.puerto, timeout=plazo)

    def atender(self, m):
        paso = self.guion.pop(0) if self.guion else {'estado': 500}
        largo = int(m.headers.get('Content-Length', 0))
        self.peticiones.append({'metodo': m.command, 'ruta': m.path, 'cuerpo': m.rfile.read(largo),
                                'cabeceras': [(k.lower(), v) for k, v in m.headers.items()]})
        if self.parar.wait(paso.get('espera', 0)):
            return
        datos = paso.get('cuerpo', b'')
        cabeceras = paso.get('cabeceras', [('Content-Length', str(len(datos)))])
        inicio = f'HTTP/1.1 {paso.get("estado", 200)} Prueba\r\n' + ''.join(f'{k}: {v}\r\n' for k, v in cabeceras)
        if paso.get('goteo'):
            m.wfile.write(inicio.encode('latin-1') + b'X-Lento: ')
            limite = time.monotonic() + 8
            while time.monotonic() < limite and not self.parar.wait(0.05):
                m.wfile.write(b'a')
                m.wfile.flush()
            return
        m.wfile.write((inicio + '\r\n').encode('latin-1'))
        datos = datos[:paso['enviar']] if 'enviar' in paso else datos
        gota = paso.get('gota') or len(datos) or 1
        for desde in range(0, len(datos), gota):
            m.wfile.write(datos[desde:desde + gota])
            m.wfile.flush()
            if paso.get('pausa') and self.parar.wait(paso['pausa']):
                return

    def cerrar(self):
        self.parar.set()
        self.http.shutdown()
        self.http.server_close()


class Base(unittest.TestCase):
    def setUp(self):
        self.carpeta = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.carpeta, True)
        self.destino = os.path.join(self.carpeta, 'clip.mp4')

    def servidor(self, *guion, tls=None):
        servidor = Servidor(guion, tls)
        self.addCleanup(servidor.cerrar)
        return servidor

    def sin_fuga(self, *textos):
        for texto in textos:
            for prohibido in PROHIBIDOS:
                self.assertNotIn(prohibido, texto)

    def falla(self, funcion, regla, reintentable=None):
        with self.assertRaises(transporte.ErrorTransporte) as visto:
            funcion()
        error = visto.exception
        self.assertIsNone(error.__context__)
        self.assertIsNone(error.__cause__)
        self.sin_fuga(str(error), repr(error), *map(str, error.args), *traceback.format_exception_only(error))
        self.assertIn(regla, str(error))
        if reintentable is not None:
            self.assertIs(error.reintentable, reintentable)
        return error

    def bajar(self, servidor=None, url=URL, octetos=len(DATOS), huella=SHA_DATOS, plazo=5, conectar=None):
        conectar = conectar or (servidor.conectar if servidor else sin_conectar)
        return transporte.bajar(url, self.destino, octetos, huella, plazo=plazo, conectar=conectar)

    def no_baja(self, servidor, regla, reintentable=None, **argumentos):
        error = self.falla(lambda: self.bajar(servidor, **argumentos), regla, reintentable)
        self.assertFalse(os.path.lexists(self.destino))
        return error


class Bajar(Base):
    def test_bytes_y_sha256_exactos(self):
        servidor = self.servidor({'cuerpo': DATOS, 'gota': 100_000})
        resultado = self.bajar(servidor)
        self.assertEqual((resultado['bytes'], resultado['sha256']), (len(DATOS), SHA_DATOS))
        with open(self.destino, 'rb') as fichero:
            self.assertEqual(fichero.read(), DATOS)
        self.assertEqual(stat.S_IMODE(os.stat(self.destino).st_mode), 0o444)
        self.assertEqual(servidor.peticiones, [{'metodo': 'GET', 'ruta': f'{RUTA}?{CONSULTA}', 'cuerpo': b'',
                                                'cabeceras': [('host', H)]}])
        self.assertEqual([h for h, _ in servidor.llamadas], [H])
        self.sin_fuga(json.dumps(resultado))

    def test_sha256_distinto(self):
        otro = bytes([DATOS[0] ^ 1]) + DATOS[1:]
        self.no_baja(self.servidor({'cuerpo': otro}), 'GET: el sha256 no casa', False)

    def test_mas_bytes(self):
        servidor = self.servidor({'cuerpo': DATOS + b'x'})
        self.no_baja(servidor, f'Content-Length de {len(DATOS) + 1} bytes y se esperan {len(DATOS)}', False)
        # Si anuncia lo justo y manda de más, nunca lee de más: el tope son los bytes esperados.
        self.bajar(self.servidor({'cuerpo': DATOS + b'basura', 'cabeceras': [('Content-Length', str(len(DATOS)))]}))
        with open(self.destino, 'rb') as fichero:
            self.assertEqual(fichero.read(), DATOS)

    def test_menos_bytes(self):
        self.no_baja(self.servidor({'cuerpo': DATOS[:-1]}), f'Content-Length de {len(DATOS) - 1} bytes', False)
        cortada = self.servidor({'cuerpo': DATOS, 'enviar': len(DATOS) // 2})
        self.no_baja(cortada, f'GET: llegaron {len(DATOS) // 2} de {len(DATOS)} bytes', True)

    def test_sin_un_content_length_exacto(self):
        trozos = b'%x\r\n' % len(DATOS) + DATOS + b'\r\n0\r\n\r\n'
        for cabeceras, cuerpo in (([], DATOS), ([('Transfer-Encoding', 'chunked')], trozos),
                                  ([('Transfer-Encoding', 'identity'), ('Content-Length', str(len(DATOS)))], DATOS),
                                  ([('Content-Length', str(len(DATOS)))] * 2, DATOS),
                                  ([('Content-Length', f'+{len(DATOS)}')], DATOS),
                                  ([('Content-Length', '1_048_576')], DATOS)):
            with self.subTest(cabeceras=cabeceras):
                servidor = self.servidor({'cabeceras': cabeceras, 'cuerpo': cuerpo})
                self.no_baja(servidor, 'GET: la respuesta no trae un Content-Length exacto', False)

    def test_30x_es_un_error_y_no_se_sigue(self):
        for estado in (301, 302, 303, 307, 308):
            with self.subTest(estado=estado):
                servidor = self.servidor({'estado': estado, 'cabeceras': [
                    ('Location', f'http://127.0.0.1:{puerto_cerrado()}/otra'), ('Content-Length', '0')]})
                self.no_baja(servidor, f'GET: HTTP {estado}: una redirección no se sigue', False)
                self.assertEqual(len(servidor.peticiones), 1)
                self.assertEqual(len(servidor.llamadas), 1)

    def test_4xx_y_5xx(self):
        for estado, reintentable in ((403, False), (404, False), (500, True), (503, True)):
            with self.subTest(estado=estado):
                self.no_baja(self.servidor({'estado': estado, 'cuerpo': b'<Error/>'}), f'GET: HTTP {estado}',
                             reintentable)

    def test_plazos(self):
        for paso, plazo in (({'espera': 3, 'cuerpo': DATOS}, 0.5), ({'goteo': True}, 1),
                            ({'cuerpo': DATOS, 'gota': 1024, 'pausa': 0.1}, 1)):
            with self.subTest(paso=paso):
                inicio = time.monotonic()
                self.no_baja(self.servidor(paso), f'GET: plazo de {plazo} s vencido', True, plazo=plazo)
                self.assertLess(time.monotonic() - inicio, plazo + 1.5)

    def test_conexion_rechazada(self):
        puerto = puerto_cerrado()
        conectar = lambda host, plazo: http.client.HTTPConnection('127.0.0.1', puerto, timeout=plazo)  # noqa: E731
        self.no_baja(None, 'GET: fallo de red (ConnectionRefusedError, errno', True, conectar=conectar)

    def test_destino_que_ya_existe(self):
        with open(self.destino, 'wb') as fichero:
            fichero.write(b'de antes')
        self.falla(lambda: self.bajar(), 'GET: no se puede crear el destino (FileExistsError, errno')
        with open(self.destino, 'rb') as fichero:
            self.assertEqual(fichero.read(), b'de antes')
        os.unlink(self.destino)
        os.symlink(os.path.join(self.carpeta, 'otro'), self.destino)
        self.falla(lambda: self.bajar(), 'GET: no se puede crear el destino')
        self.assertFalse(os.path.exists(os.path.join(self.carpeta, 'otro')))

    def test_argumentos_y_url_que_no_valen(self):
        for argumentos, regla in (({'octetos': 0}, 'los bytes esperados no van de 1 a'),
                                  ({'octetos': transporte.TOPE_BAJADA + 1}, 'los bytes esperados'),
                                  ({'octetos': True}, 'los bytes esperados'),
                                  ({'huella': SHA_DATOS.upper()}, 'el sha256 esperado no es hex de 64'),
                                  ({'plazo': 0}, 'el plazo no va de 0 a 1800 s'), ({'plazo': 1801}, 'el plazo'),
                                  ({'plazo': float('nan')}, 'el plazo'), ({'plazo': '5'}, 'el plazo'),
                                  ({'url': URL.replace('https://', 'http://')}, 'GET: solo https'),
                                  ({'url': URL.replace(H, 's3.amazonaws.com')}, 'GET: host no admitido'),
                                  ({'url': URL.replace(H, H + ':8443')}, 'GET: solo el puerto 443'),
                                  ({'url': URL + '#f'}, 'GET: lleva fragmento')):
            with self.subTest(argumentos=argumentos):
                self.no_baja(None, regla, **argumentos)


class Subir(Base):
    def setUp(self):
        super().setUp()
        self.origen = os.path.join(self.carpeta, 'final.mp4')
        with open(self.origen, 'wb') as fichero:
            fichero.write(DATOS)

    def subir(self, servidor, url=URL_REGIONAL, plazo=5):
        return transporte.subir(url, self.origen, plazo=plazo, conectar=servidor.conectar if servidor else sin_conectar)

    def test_put_con_content_length_y_solo_host(self):
        servidor = self.servidor({'cuerpo': b''})
        resultado = self.subir(servidor)
        self.assertEqual((resultado['bytes'], resultado['sha256']), (len(DATOS), SHA_DATOS))
        self.assertEqual(servidor.peticiones, [{
            'metodo': 'PUT', 'ruta': f'/{CUBO}/run-1/salidas/final.mp4?{CONSULTA}', 'cuerpo': DATOS,
            'cabeceras': [('host', R), ('content-length', str(len(DATOS)))]}])
        self.assertEqual([h for h, _ in servidor.llamadas], [R])
        self.sin_fuga(json.dumps(resultado))

    def test_fichero_vacio(self):
        open(self.origen, 'wb').close()
        servidor = self.servidor({})
        self.assertEqual(self.subir(servidor, URL)['sha256'], hashlib.sha256(b'').hexdigest())
        self.assertEqual(servidor.peticiones[0]['cabeceras'], [('host', H), ('content-length', '0')])

    def test_30x_4xx_5xx_y_plazo(self):
        for paso, regla, reintentable in (
                ({'estado': 307, 'cabeceras': [('Location', '/otra'), ('Content-Length', '0')]},
                 'PUT: HTTP 307: una redirección no se sigue', False),
                ({'estado': 403}, 'PUT: HTTP 403', False), ({'estado': 500}, 'PUT: HTTP 500', True),
                ({'espera': 3}, 'PUT: plazo de 0.5 s vencido', True)):
            with self.subTest(regla=regla):
                servidor = self.servidor(paso)
                self.falla(lambda: self.subir(servidor, plazo=0.5), regla, reintentable)
                self.assertEqual(len(servidor.peticiones), 1)

    def test_origen_que_no_vale(self):
        enlace = os.path.join(self.carpeta, 'enlace.mp4')
        os.symlink(self.origen, enlace)
        for origen, regla in ((enlace, 'PUT: no se puede abrir el origen'), (self.carpeta, 'no es un fichero normal'),
                              (os.path.join(self.carpeta, 'no-esta'), '(FileNotFoundError, errno 2)')):
            with self.subTest(origen=origen):
                self.origen = origen
                self.falla(lambda: self.subir(None), regla)
        self.falla(lambda: self.subir(None, url=URL_REGIONAL.replace(CUBO, 'otro-cubo')),
                   'PUT: en el host regional, solo el cubo de pruebas')


class MarcaDeCancelacion(Base):
    def marca(self, servidor, plazo=0.5):
        conectar = servidor.conectar if isinstance(servidor, Servidor) else servidor
        return transporte.Marca(URL, plazo=plazo, conectar=conectar)

    def test_404_sigue_y_cancelar_para(self):
        servidor = self.servidor({'estado': 404, 'cuerpo': b'<Error>NoSuchKey</Error>'}, {'cuerpo': b'cancelar'},
                                 {'cuerpo': b'cancelar\n'})
        marca = self.marca(servidor)
        self.assertEqual([marca.mirar(), marca.mirar(), marca.mirar()], [False, True, True])
        self.assertEqual(marca.resumen(), {'consultas': 3, 'raras': 0, 'avisos': {}})
        self.assertEqual({p['ruta'] for p in servidor.peticiones}, {f'{RUTA}?{CONSULTA}'})
        self.assertEqual({tuple(p['cabeceras']) for p in servidor.peticiones}, {(('host', H),)})

    def test_otra_respuesta_sigue_con_contador_y_aviso(self):
        guion = [{'cuerpo': b'continuar'}, {'cuerpo': b''}, {'cuerpo': b'Cancelar'},
                 {'cuerpo': b'cancelar' + b' ' * 100}, {'estado': 403}, {'estado': 500}, {'estado': 503},
                 {'estado': 204}, {'estado': 301, 'cabeceras': [('Location', '/otra'), ('Content-Length', '0')]}]
        servidor = self.servidor(*guion)
        marca = self.marca(servidor)
        self.assertEqual([marca.mirar() for _ in guion], [False] * len(guion))
        self.assertEqual(len(servidor.peticiones), len(guion))
        self.assertEqual(marca.resumen(), {'consultas': 9, 'raras': 9, 'avisos': {
            'marca: HTTP 200 sin «cancelar»': 4, 'marca: HTTP 204': 1, 'marca: HTTP 301': 1, 'marca: HTTP 403': 1,
            'marca: HTTP 500': 1, 'marca: HTTP 503': 1}})
        self.sin_fuga(json.dumps(marca.resumen(), ensure_ascii=False))

    def test_plazo_y_fallo_de_red_siguen(self):
        servidor = self.servidor({'espera': 3}, {'goteo': True})
        marca = self.marca(servidor)
        for _ in range(2):
            inicio = time.monotonic()
            self.assertFalse(marca.mirar())
            self.assertLess(time.monotonic() - inicio, 2)
        puerto = puerto_cerrado()
        rechazada = self.marca(lambda host, plazo: http.client.HTTPConnection('127.0.0.1', puerto, timeout=plazo))
        self.assertFalse(rechazada.mirar())
        self.assertEqual(marca.resumen(), {'consultas': 2, 'raras': 2, 'avisos': {'marca: plazo de 0.5 s vencido': 2}})
        [aviso] = rechazada.resumen()['avisos']
        self.assertRegex(aviso, r'^marca: fallo de red \(ConnectionRefusedError, errno [0-9]+\)$')

    def test_plazo_por_defecto_de_5_s(self):
        self.assertEqual(transporte.PLAZO_MARCA, 5)
        servidor = self.servidor({'espera': 30})
        marca = transporte.Marca(URL, conectar=servidor.conectar)
        self.assertEqual(marca.plazo, 5)
        inicio = time.monotonic()
        self.assertFalse(marca.mirar())
        self.assertTrue(4.5 <= time.monotonic() - inicio < 8, time.monotonic() - inicio)
        self.assertEqual(marca.resumen()['avisos'], {'marca: plazo de 5 s vencido': 1})
        self.assertLessEqual(servidor.llamadas[0][1], 5)

    def test_url_de_la_marca(self):
        for mala, regla in ((URL.replace(H, '127.0.0.1'), 'marca: host no admitido'),
                            (URL.replace('https://', 'https://usuario@'), 'marca: lleva usuario o @')):
            self.falla(lambda: transporte.Marca(mala, conectar=sin_conectar), regla)


class Conexion(unittest.TestCase):
    def test_contexto_tls(self):
        contexto = transporte.contexto_tls()
        self.assertIs(contexto, transporte.contexto_tls())
        self.assertEqual(contexto.verify_mode, ssl.CERT_REQUIRED)
        self.assertTrue(contexto.check_hostname)
        self.assertGreaterEqual(contexto.minimum_version, ssl.TLSVersion.TLSv1_2)

    def test_https_al_443_sin_proxy(self):
        entorno = {clave: 'http://127.0.0.1:9' for clave in ('HTTPS_PROXY', 'https_proxy', 'ALL_PROXY', 'all_proxy')}
        with mock.patch.dict(os.environ, entorno):
            conexion = transporte.conexion_https(H, 7)
        self.assertIsInstance(conexion, http.client.HTTPSConnection)
        self.assertEqual((conexion.host, conexion.port, conexion.timeout), (H, 443, 7))
        self.assertIs(conexion._context, transporte.contexto_tls())
        self.assertIsNone(conexion._tunnel_host)

    def test_solo_http_client_y_ssl(self):
        arbol = ast.parse((AQUI / 'transporte.py').read_text(encoding='utf-8'))
        modulos = {a.name for n in ast.walk(arbol) if isinstance(n, ast.Import) for a in n.names}
        modulos |= {n.module for n in ast.walk(arbol) if isinstance(n, ast.ImportFrom)}
        self.assertEqual(modulos, {'contrato', 'functools', 'hashlib', 'http.client', 'os', 're', 'socket', 'ssl',
                                   'stat', 'threading', 'time'})


@unittest.skipUnless(OPENSSL, 'sin openssl para el certificado de prueba')
class Tls(Base):
    @classmethod
    def setUpClass(cls):
        cls.claves = tempfile.mkdtemp()
        configuracion = os.path.join(cls.claves, 'cert.cnf')
        with open(configuracion, 'w', encoding='utf-8') as fichero:
            fichero.write(CERTIFICADO)
        cls.tls = (os.path.join(cls.claves, 'cert.pem'), os.path.join(cls.claves, 'clave.pem'))
        subprocess.run([OPENSSL, 'req', '-x509', '-newkey', 'rsa:2048', '-nodes', '-days', '2', '-config',
                        configuracion, '-out', cls.tls[0], '-keyout', cls.tls[1]], check=True, capture_output=True,
                       timeout=120)
        cls.confianza = ssl.create_default_context(cafile=cls.tls[0])

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.claves, True)

    def por_la_imagen(self, servidor, confiar):
        """Como en la imagen (conectar=None), pero el DNS da este servidor (sin preguntar fuera) y, si confiar, con
        su CA."""
        llamadas, original = [], socket.getaddrinfo

        def a_local(host, puerto, *argumentos, **opciones):
            llamadas.append((host, puerto))
            return original('127.0.0.1', servidor.puerto, *argumentos, **opciones)
        parches = [mock.patch.object(socket, 'getaddrinfo', a_local)]
        if confiar:
            parches.append(mock.patch.object(transporte, 'contexto_tls', lambda: self.confianza))
        for parche in parches:
            parche.start()
            self.addCleanup(parche.stop)
        return llamadas

    def test_la_conexion_de_la_imagen_por_tls(self):
        servidor = self.servidor({'cuerpo': DATOS}, {'cuerpo': b''}, tls=self.tls)
        llamadas = self.por_la_imagen(servidor, confiar=True)
        self.assertEqual(transporte.bajar(URL, self.destino, len(DATOS), SHA_DATOS, plazo=5)['sha256'], SHA_DATOS)
        self.assertEqual(transporte.subir(URL_REGIONAL, self.destino, plazo=5)['bytes'], len(DATOS))
        self.assertEqual(llamadas, [(H, 443), (R, 443)])
        self.assertEqual(servidor.sni, [H, R])
        self.assertEqual([p['cabeceras'][0] for p in servidor.peticiones], [('host', H), ('host', R)])

    def test_el_plazo_corta_tambien_el_tls(self):
        servidor = self.servidor({'goteo': True}, {'espera': 3}, tls=self.tls)
        self.por_la_imagen(servidor, confiar=True)
        for _ in range(2):
            inicio = time.monotonic()
            self.falla(lambda: transporte.bajar(URL, self.destino, len(DATOS), SHA_DATOS, plazo=1),
                       'GET: plazo de 1 s vencido', True)
            self.assertLess(time.monotonic() - inicio, 2.5)

    def test_las_ca_del_sistema_rechazan_el_certificado(self):
        servidor = self.servidor({'cuerpo': DATOS}, tls=self.tls)
        self.por_la_imagen(servidor, confiar=False)
        error = self.falla(lambda: transporte.bajar(URL, self.destino, len(DATOS), SHA_DATOS, plazo=5),
                           'GET: fallo de red (SSLCertVerificationError, errno 1)', False)
        self.assertFalse(os.path.lexists(self.destino))
        self.assertEqual(servidor.peticiones, [])
        self.assertNotIn(H, str(error))
        marca = transporte.Marca(URL)
        self.assertFalse(marca.mirar())
        self.assertEqual(marca.resumen()['avisos'], {'marca: fallo de red (SSLCertVerificationError, errno 1)': 1})


if __name__ == '__main__':
    unittest.main()
