"""Pruebas de descargar_filmcraft.py (primera etapa de la imagen del motor) con un servidor HTTP local.

Sin red de verdad: el servidor escucha en 127.0.0.1 y sirve un paquete sintético con los nombres del de
FilmCraft 0.9.0 y contenido falso; las huellas fijadas se cambian por las suyas con mock. Exigen que una
huella distinta pare a la primera (código 3 y una sola petición) y que un fallo de red se reintente.
"""
import contextlib
import hashlib
import http.server
import importlib.util
import io
import os
import pathlib
import shutil
import stat
import tarfile
import tempfile
import threading
import unittest
import urllib.request
from unittest import mock

AQUI = pathlib.Path(__file__).resolve().parent.parent
_spec = importlib.util.spec_from_file_location('descargar_filmcraft_prueba', AQUI / 'descargar_filmcraft.py')
DESCARGA = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(DESCARGA)
CLI = DESCARGA.RAIZ + 'bin/filmcraft-cli'
NO_SE_EXTRAEN = (DESCARGA.RAIZ + 'bin/filmcraft', DESCARGA.RAIZ + 'install.sh')


def setUpModule():  # sin proxies del sistema ni del entorno: el servidor de las pruebas es local
    urllib.request.install_opener(urllib.request.build_opener(urllib.request.ProxyHandler({})))


def tearDownModule():
    urllib.request.install_opener(None)


def contenido(nombre):
    return f'contenido falso de {nombre}\n'.encode()


def paquete(quitar=(), enlace=None):
    """tar.gz sintético: los 6 ficheros que se extraen, más la GUI e install.sh, que no se extraen."""
    salida = io.BytesIO()
    with tarfile.open(fileobj=salida, mode='w:gz') as tar:
        for nombre in (*DESCARGA.EXTRAER, *NO_SE_EXTRAEN):
            if nombre in quitar:
                continue
            info = tarfile.TarInfo(nombre)
            if nombre == enlace:
                info.type, info.linkname = tarfile.SYMTYPE, '/etc/passwd'
                tar.addfile(info)
                continue
            info.size, info.mode = len(contenido(nombre)), 0o777
            tar.addfile(info, io.BytesIO(contenido(nombre)))
    return salida.getvalue()


class Servidor:
    """Responde a cada GET con la siguiente respuesta prevista: ('ok', datos), ('estado', código) o
    ('cortada', datos), que anuncia todos los bytes y solo manda la mitad."""

    def __init__(self, respuestas):
        self.respuestas, self.peticiones = list(respuestas), 0
        servidor = self

        class Manejador(http.server.BaseHTTPRequestHandler):
            def do_GET(self):
                servidor.peticiones += 1
                tipo, datos = servidor.respuestas.pop(0)
                if tipo == 'estado':
                    self.send_error(datos)
                    return
                self.send_response(200)
                self.send_header('Content-Length', str(len(datos)))
                self.end_headers()
                self.wfile.write(datos[:len(datos) // 2] if tipo == 'cortada' else datos)

            def log_message(self, *args):
                pass

        self.http = http.server.ThreadingHTTPServer(('127.0.0.1', 0), Manejador)
        self.url = f'http://127.0.0.1:{self.http.server_port}/filmcraft-0.9.0-linux-aarch64.tar.gz'
        threading.Thread(target=self.http.serve_forever, kwargs={'poll_interval': 0.05}, daemon=True).start()

    def cerrar(self):
        self.http.shutdown()
        self.http.server_close()


class Descarga(unittest.TestCase):
    def setUp(self):
        self.carpeta = pathlib.Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.carpeta, True)
        self.salida = self.carpeta / 'salida'

    def correr(self, respuestas, datos, **cambios):
        servidor = Servidor(respuestas)
        self.addCleanup(servidor.cerrar)
        fijado = {'URL': servidor.url, 'BYTES': len(datos), 'SHA256_PAQUETE': hashlib.sha256(datos).hexdigest(),
                  'SHA256_CLI': hashlib.sha256(contenido(CLI)).hexdigest(), 'ESPERAS': (0, 0), **cambios}
        errores, salida = io.StringIO(), io.StringIO()
        with contextlib.ExitStack() as pila:
            for nombre, valor in fijado.items():
                pila.enter_context(mock.patch.object(DESCARGA, nombre, valor))
            pila.enter_context(contextlib.redirect_stderr(errores))
            pila.enter_context(contextlib.redirect_stdout(salida))
            codigo = DESCARGA.main(['descargar_filmcraft.py', str(self.salida)])
        return codigo, errores.getvalue(), servidor.peticiones

    def ficheros(self):
        return sorted(str(p.relative_to(self.salida)) for p in self.salida.rglob('*') if p.is_file())

    def test_paquete_correcto(self):
        datos = paquete()
        codigo, errores, peticiones = self.correr([('ok', datos)], datos)
        self.assertEqual((codigo, peticiones), (0, 1), errores)
        self.assertEqual(self.ficheros(), sorted(destino for destino, _ in DESCARGA.EXTRAER.values()))
        for nombre, (destino, modo) in DESCARGA.EXTRAER.items():
            ruta = self.salida / destino
            self.assertEqual(ruta.read_bytes(), contenido(nombre))
            self.assertEqual(stat.S_IMODE(ruta.stat().st_mode), modo, destino)

    def test_un_byte_de_mas_para_sin_reintentar(self):
        datos = paquete()
        codigo, errores, peticiones = self.correr([('ok', datos + b'\0'), ('ok', datos)], datos)
        self.assertEqual((codigo, peticiones), (3, 1))
        self.assertIn('HUELLA DISTINTA', errores)
        self.assertIn('No reintentar: preguntar al dueño', errores)
        self.assertEqual(self.ficheros(), [])

    def test_mismo_tamano_otro_sha256_para_sin_reintentar(self):
        datos = paquete()
        codigo, errores, peticiones = self.correr([('ok', datos), ('ok', datos)], datos, SHA256_PAQUETE='0' * 64)
        self.assertEqual((codigo, peticiones), (3, 1))
        self.assertIn('HUELLA DISTINTA: el paquete tiene', errores)

    def test_binario_con_otra_huella(self):
        datos = paquete()
        codigo, errores, _ = self.correr([('ok', datos)], datos, SHA256_CLI='0' * 64)
        self.assertEqual(codigo, 3)
        self.assertIn('HUELLA DISTINTA: filmcraft-cli tiene sha256', errores)

    def test_falta_una_licencia(self):
        datos = paquete(quitar={DESCARGA.DOC + 'OFL-shippori-mincho.txt'})
        codigo, errores, _ = self.correr([('ok', datos)], datos)
        self.assertEqual(codigo, 3)
        self.assertIn('faltan en el paquete', errores)

    def test_enlace_en_vez_de_binario(self):
        datos = paquete(enlace=CLI)
        codigo, errores, _ = self.correr([('ok', datos)], datos)
        self.assertEqual(codigo, 3)
        self.assertIn('no es un fichero normal', errores)
        self.assertFalse((self.salida / 'bin' / 'filmcraft-cli').exists())

    def test_fallo_de_red_se_reintenta(self):
        datos = paquete()
        codigo, errores, peticiones = self.correr([('estado', 503), ('cortada', datos), ('ok', datos)], datos)
        self.assertEqual((codigo, peticiones), (0, 3), errores)
        self.assertIn('HTTP 503', errores)
        self.assertIn('descarga cortada', errores)

    def test_tres_fallos_de_red(self):
        datos = paquete()
        codigo, errores, peticiones = self.correr([('estado', 503)] * 3, datos)
        self.assertEqual((codigo, peticiones), (4, 3))
        self.assertIn('ERROR DE RED tras 3 intentos', errores)

    def test_404_no_se_reintenta_y_lleva_su_marca(self):
        datos = paquete()
        for estado in (404, 403):
            with self.subTest(estado=estado):
                codigo, errores, peticiones = self.correr([('estado', estado), ('ok', datos)], datos)
                self.assertEqual((codigo, peticiones), (5, 1))
                marca = f'RELEASE NO DISPONIBLE: la release oficial responde HTTP {estado}.'
                self.assertTrue(errores.startswith(marca), errores)
                self.assertIn('No reintentar: preguntar al dueño', errores)
                self.assertNotIn('HUELLA DISTINTA', errores)
                shutil.rmtree(self.salida, ignore_errors=True)

    def test_marcas_al_principio_de_linea(self):  # el workflow las busca así en el log del build
        datos = paquete()
        _, errores, _ = self.correr([('ok', datos)], datos, SHA256_CLI='0' * 64)
        self.assertTrue(errores.startswith('HUELLA DISTINTA: '), errores)

    def test_constantes_de_la_decision_4(self):
        self.assertEqual(DESCARGA.URL, 'https://github.com/storytold/filmcraft/releases/download/v0.9.0/'
                                       'filmcraft-0.9.0-linux-aarch64.tar.gz')
        self.assertEqual((DESCARGA.BYTES, DESCARGA.SHA256_PAQUETE), (
            66_847_500, 'ee0a54c2154ab34600a6d1c98a3348ac3bbcc5f44961dfa42c2c16b3a6f13c79'))
        self.assertEqual(DESCARGA.SHA256_CLI, 'fbcc344b985c4330c63f2e967e2e3c7be160c13b68c3dfd0861932e9949559aa')
        self.assertTrue(all(not os.path.isabs(d) and '..' not in d for d, _ in DESCARGA.EXTRAER.values()))


if __name__ == '__main__':
    unittest.main()
