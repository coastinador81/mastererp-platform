"""Pruebas de las 7 bajas de la verificación de I2 (contrato.py y transporte.py, F2 paso 9), cerradas en I3a.

Sin red ni AWS: los servidores son locales (test_transporte.Servidor) y el DNS se sustituye en la prueba, así que
ningún nombre de AWS se resuelve de verdad. Cubren: la ruta de las URL (segmentos vacíos, «.» y «..», también
con %2e, y una clave no vacía); un media_import después de un timeline.place; un FIFO como origen de subir(),
que no cuelga; un origen de 4,5 GiB + 1 (disperso, con os.truncate); el ETag del PUT; la marca con «no cancelar»
y «cancelar!»; el contexto TLS sin registro de claves aunque haya SSLKEYLOGFILE (en un python sin -I); y el
plazo total al conectar: cada dirección del DNS se prueba con lo que queda, también en el TLS. Con N
direcciones mudas (en Linux, una cola de aceptación llena pierde el SYN) no se tarda N plazos. La séptima baja
(los rangos de F3) no cambia el código: queda anotada en el roadmap.
"""
import http.client
import os
import socket
import subprocess
import sys
import threading
import time
import unittest
from unittest import mock

import test_contrato as tc
import test_transporte as tt

import contrato  # noqa: E402  (test_contrato deja el motor en sys.path)
import transporte  # noqa: E402

H, R, CUBO = contrato.HOST_CUBO, contrato.HOST_REGIONAL, contrato.CUBO
TCP = (socket.AF_INET, socket.SOCK_STREAM, socket.IPPROTO_TCP, '')
SEGMENTO = 'segmento vacío, «.» o «..» en la ruta'
SIN_CLAVE = 'sin clave en la ruta'


def directo(host, plazo):
    """Como la conexión de la imagen, pero HTTP: el TCP lo hace transporte (tcp) con el DNS de la prueba."""
    return http.client.HTTPConnection(host, 443, timeout=plazo)


def dns(*destinos, vistas=None):
    """getaddrinfo de la prueba: siempre esos destinos (o lanza el error que se le dé), anotando lo pedido."""
    def resolver(host, puerto, *_, **opciones):
        if vistas is not None:
            vistas.append((host, puerto, opciones.get('type')))
        if destinos and isinstance(destinos[0], BaseException):
            raise destinos[0]
        return [(*TCP, x) for x in destinos]
    return mock.patch.object(socket, 'getaddrinfo', resolver)


class Ruta(tc.Base):
    def test_segmentos_y_clave(self):
        for mala, regla in (
                (f'https://{R}/{CUBO}/../otro-cubo/x', SEGMENTO), (f'https://{R}/{CUBO}/%2e%2e/otro-cubo/x', SEGMENTO),
                (f'https://{R}/{CUBO}/%2E%2e/x', SEGMENTO), (f'https://{R}/{CUBO}/./x', SEGMENTO),
                (f'https://{R}/{CUBO}/.%2E/x', SEGMENTO), (f'https://{R}/{CUBO}//x', SEGMENTO),
                (f'https://{H}//ejemplo.invalid/x', SEGMENTO), (f'https://{H}/a//b', SEGMENTO),
                (f'https://{H}/a/', SEGMENTO), (f'https://{H}/./a', SEGMENTO), (f'https://{H}/a/..?q=1', SEGMENTO),
                (f'https://{H}/%2e', SEGMENTO), (f'https://{H}/', SIN_CLAVE),
                (f'https://{H}/?{tc.CONSULTA}', SIN_CLAVE),
                (f'https://{R}/{CUBO}/', SIN_CLAVE), (f'https://{R}/{CUBO}', SIN_CLAVE),
                (f'https://{R}/{CUBO}?x=1', SIN_CLAVE),
                (f'https://{R}/x/{CUBO}/y', 'en el host regional, solo el cubo de pruebas')):
            with self.subTest(url=mala):
                with self.assertRaises(contrato.ErrorContrato) as visto:
                    contrato.partes_url(mala, 'cancelUrl')
                self.assertEqual(str(visto.exception), f'cancelUrl: {regla}')
        for buena in (f'https://{H}/.../x', f'https://{H}/a%2eb.mp4', f'https://{H}/.oculto', f'https://{H}/a?b=/../',
                      f'https://{R}/{CUBO}/run-1/x.mp4?{tc.CONSULTA}'):
            with self.subTest(url=buena):
                self.assertEqual(contrato.partes_url(buena)[0], buena[8:].split('/')[0])

    def test_en_el_evento_sin_copiar_la_url(self):
        ev = tc.caso('A1')
        mala = tc.firmada(f'https://{R}/{CUBO}/%2e%2e/otro-cubo/clip.mp4')
        self.rechaza(tc.cambiado(ev, ('inputs', 0, 'getUrl'), mala), SEGMENTO, 'inputs[0].getUrl')
        self.rechaza(tc.cambiado(ev, ('expectedOutputs', 0, 'putUrl'), tc.firmada(f'https://{H}/')), SIN_CLAVE,
                     'expectedOutputs[0].putUrl')

    def test_importar_despues_de_colocar(self):
        partes = [tc.entrada('clip-1'), tc.entrada('clip-2')]
        rutas = [[contrato.RAIZ_ENTRADAS + e['relativePath']] for e in partes]
        ev = tc.evento(partes, [tc.colocar('clip-1', 'V1', 0, 8)], importar=rutas)
        contrato.validar(ev)
        tc.comandos(ev).insert(3, tc.comandos(ev).pop(2))  # la segunda importación, tras colocar
        self.rechaza(tc.sellado(ev), 'fuera del orden del adaptador', 'controlDocument.commands[3]')


class Subida(tt.Base):
    def test_un_fifo_no_cuelga(self):
        fifo = os.path.join(self.carpeta, 'final.mp4')
        os.mkfifo(fifo)
        errores = []

        def subir():
            try:
                transporte.subir(tt.URL_REGIONAL, fifo, plazo=5, conectar=tt.sin_conectar)
            except transporte.ErrorTransporte as error:
                errores.append(error)
        hilo = threading.Thread(target=subir, daemon=True)
        inicio = time.monotonic()
        hilo.start()
        hilo.join(3)
        if hilo.is_alive():  # sin O_NONBLOCK se queda en open(): se suelta abriendo el otro extremo
            os.close(os.open(fifo, os.O_WRONLY))
            hilo.join(3)
            self.fail('subir() se colgó al abrir un FIFO')
        self.assertLess(time.monotonic() - inicio, 1)
        self.assertEqual(str(errores[0]), 'PUT: el origen no es un fichero normal')
        self.assertEqual((errores[0].__context__, errores[0].__cause__), (None, None))

    def test_origen_de_mas_de_4_5_gib(self):
        origen = os.path.join(self.carpeta, 'final.mp4')
        with open(origen, 'wb'):
            pass
        os.truncate(origen, transporte.TOPE_SUBIDA + 1)  # disperso: no ocupa disco
        self.falla(lambda: transporte.subir(tt.URL_REGIONAL, origen, plazo=5, conectar=tt.sin_conectar),
                   f'PUT: el origen pasa de {transporte.TOPE_SUBIDA} bytes', False)
        self.assertEqual(transporte.TOPE_SUBIDA, 4_831_838_208)

    def test_devuelve_el_etag(self):
        origen = os.path.join(self.carpeta, 'final.mp4')
        with open(origen, 'wb') as fichero:
            fichero.write(tt.DATOS)
        servidor = self.servidor({'cabeceras': [('ETag', '"9f1c0d"'), ('Content-Length', '0')]}, {},
                                 {'cabeceras': [('ETag', 'x' * 129), ('Content-Length', '0')]})
        etags = [transporte.subir(tt.URL_REGIONAL, origen, plazo=5, conectar=servidor.conectar)['etag']
                 for _ in range(3)]
        self.assertEqual(etags, ['"9f1c0d"', None, None])


class Marca(tt.Base):
    def test_cancelar_solo_con_el_cuerpo_entero(self):
        servidor = self.servidor({'cuerpo': b'no cancelar'}, {'cuerpo': b'cancelar!'}, {'cuerpo': b' cancelar\r\n'})
        marca = transporte.Marca(tt.URL, plazo=0.5, conectar=servidor.conectar)
        self.assertEqual([marca.mirar() for _ in range(3)], [False, False, True])
        self.assertEqual(marca.resumen(),
                         {'consultas': 3, 'raras': 2, 'avisos': {'marca: HTTP 200 sin «cancelar»': 2}})


class Tls(tt.Base):
    def test_sin_registro_de_claves_aunque_haya_sslkeylogfile(self):
        registro = os.path.join(self.carpeta, 'claves.log')
        entorno = {'SSLKEYLOGFILE': registro, 'PATH': os.defpath}
        programas = ('import sys; sys.path.insert(0, sys.argv[1]); import transporte; '
                     'print(transporte.contexto_tls().keylog_filename)',
                     'import ssl; print(ssl.create_default_context().keylog_filename)')  # sin el arreglo, lo leería
        vistos = []
        for programa in programas:  # sin -I, como el ENTRYPOINT de la imagen (python3 -m awslambdaric)
            hecho = subprocess.run([sys.executable, '-B', '-s', '-c', programa, str(tt.AQUI)], env=entorno,
                                   capture_output=True, text=True, timeout=60)
            self.assertEqual(hecho.returncode, 0, hecho.stderr)
            vistos.append(hecho.stdout.strip())
        self.assertEqual(vistos, ['None', registro])

    def test_el_plazo_corta_el_handshake(self):  # acepta en su cola y nunca contesta al ClientHello
        with socket.socket() as callado:
            callado.bind(('127.0.0.1', 0))
            callado.listen(8)
            with dns(callado.getsockname()):
                inicio = time.monotonic()
                self.falla(lambda: transporte.bajar(tt.URL, self.destino, len(tt.DATOS), tt.SHA_DATOS, plazo=1),
                           'GET: plazo de 1 s vencido', True)
                self.assertLess(time.monotonic() - inicio, 1.8)
        self.assertFalse(os.path.lexists(self.destino))

    def test_el_plazo_corta_un_handshake_a_gotas(self):  # cada recv llega a tiempo: el plazo vale para todo el TLS
        parar = threading.Event()
        with socket.socket() as escucha:
            escucha.bind(('127.0.0.1', 0))
            escucha.listen(1)

            def servir():
                conexion, _ = escucha.accept()
                with conexion:
                    try:  # el ClientHello; contesta un registro de 16 KB que llega a gotas durante 5 s
                        conexion.recv(4096)
                        conexion.sendall(b'\x16\x03\x03\x40\x00')
                        limite = time.monotonic() + 5
                        while time.monotonic() < limite and not parar.wait(0.1):
                            conexion.sendall(b'\x00')
                    except OSError:  # el cliente ya cortó
                        pass
            hilo = threading.Thread(target=servir, daemon=True)
            hilo.start()
            self.addCleanup(hilo.join, 7)
            self.addCleanup(parar.set)
            with dns(escucha.getsockname()):
                inicio = time.monotonic()
                self.falla(lambda: transporte.bajar(tt.URL, self.destino, len(tt.DATOS), tt.SHA_DATOS, plazo=1),
                           'GET: plazo de 1 s vencido', True)
                self.assertLess(time.monotonic() - inicio, 1.8)


class Conexion(tt.Base):
    def test_prueba_cada_direccion_del_dns(self):
        servidor = self.servidor({'cuerpo': tt.DATOS})
        cerrado, vistas = ('127.0.0.1', tt.puerto_cerrado()), []
        with dns(cerrado, cerrado, ('127.0.0.1', servidor.puerto), vistas=vistas):
            self.assertEqual(self.bajar(conectar=directo)['sha256'], tt.SHA_DATOS)
        self.assertEqual(vistas, [(H, 443, socket.SOCK_STREAM)])
        os.unlink(self.destino)
        sin_nombre = socket.gaierror(-2, 'nombre desconocido')
        for respuesta, regla in (((), 'GET: fallo de red (OSError)'),
                                 ((sin_nombre,), 'GET: fallo de red (gaierror, errno -2)'),
                                 ((cerrado,), 'GET: fallo de red (ConnectionRefusedError, errno')):
            with self.subTest(regla=regla), dns(*respuesta):
                self.no_baja(None, regla, True, conectar=directo)

    def test_una_familia_que_no_se_abre_pasa_a_la_siguiente(self):
        servidor = self.servidor({'cuerpo': tt.DATOS})
        rara = (255, socket.SOCK_STREAM, socket.IPPROTO_TCP, '', ('127.0.0.1', 443))  # socket() da EAFNOSUPPORT
        buena = (*TCP, ('127.0.0.1', servidor.puerto))
        with mock.patch.object(socket, 'getaddrinfo', lambda *_, **__: [rara, buena]):
            self.assertEqual(self.bajar(conectar=directo)['sha256'], tt.SHA_DATOS)

    @unittest.skipUnless(sys.platform == 'linux', 'en Linux una cola de aceptación llena pierde el SYN')
    def test_n_direcciones_mudas_no_multiplican_el_plazo(self):
        with socket.socket() as lleno:
            lleno.bind(('127.0.0.1', 0))
            lleno.listen(0)
            for _ in range(4):  # llenan la cola sin que nadie acepte
                relleno = socket.socket()
                self.addCleanup(relleno.close)
                relleno.setblocking(False)
                relleno.connect_ex(lleno.getsockname())
            time.sleep(0.3)
            with dns(*[lleno.getsockname()] * 4):
                for etiqueta, llamada in (('GET', lambda: self.bajar(conectar=directo, plazo=1)),
                                          ('PUT', lambda: transporte.subir(tt.URL, __file__, plazo=1,
                                                                           conectar=directo))):
                    inicio = time.monotonic()
                    self.falla(llamada, f'{etiqueta}: plazo de 1 s vencido', True)
                    self.assertLess(time.monotonic() - inicio, 1.8, 'con 4 direcciones, un plazo y no cuatro')
                marca = transporte.Marca(tt.URL, plazo=1, conectar=directo)
                inicio = time.monotonic()
                self.assertFalse(marca.mirar())
                self.assertLess(time.monotonic() - inicio, 1.8)
                self.assertEqual(marca.resumen()['avisos'], {'marca: plazo de 1 s vencido': 1})


if __name__ == '__main__':
    unittest.main()
