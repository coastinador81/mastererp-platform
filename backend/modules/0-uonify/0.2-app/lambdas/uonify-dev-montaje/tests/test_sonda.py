"""Pruebas de la sonda del hijo (exec_guard.SONDA) lanzada directamente, sin el guardián, en cualquier plataforma.

La sonda solo toca la máquina: TCP a puertos locales y consultas DNS crudas a un DNS falso en 127.0.0.1
(apoyo.DnsFalso), con plazos cortos; el nombre que busca acaba en .invalid, que un resolvedor contesta sin
preguntar fuera (RFC 6761). Comprueban cómo juzga cada respuesta («resuelve» solo con registros; NXDOMAIN,
rechazo y plazo no), que lee los nameserver de un resolv.conf (sin repetir y como mucho 4) y que de PID 1 solo
saca los nombres de las claves AWS_, nunca un valor. Sin AWS.
"""
import json
import os
import shutil
import socket
import subprocess
import sys
import tempfile
import time
import unittest

from apoyo import NO_RESUELVE, DnsFalso

import exec_guard

OCULTO = 'valor-que-no-debe-salir-0123456789'


class Sonda(unittest.TestCase):
    def setUp(self):
        self.carpeta = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.carpeta, True)
        self.pid1 = os.path.join(self.carpeta, 'environ')
        with open(self.pid1, 'wb') as fichero:  # como /proc/1/environ: VARIABLE=valor separadas por \0
            fichero.write(f'PATH=/bin\0AWS_SECRET_ACCESS_KEY={OCULTO}\0AWS_SESSION_TOKEN={OCULTO}\0'
                          f'HOME=/x\0AWS_REGION=eu-west-1'.encode())
        self.escucha = socket.socket()
        self.escucha.bind(('127.0.0.1', 0))
        self.escucha.listen(8)
        self.addCleanup(self.escucha.close)
        try:  # el mismo caso por IPv6, si el loopback lo tiene
            self.escucha6 = socket.socket(socket.AF_INET6)
            self.escucha6.bind(('::1', 0))
            self.escucha6.listen(8)
            self.addCleanup(self.escucha6.close)
        except OSError:
            self.escucha6 = None

    def sonda(self, **cambios):
        v6 = ['::1', self.escucha6.getsockname()[1]] if self.escucha6 else ['::1', 9]
        ajustes = {'nombre': NO_RESUELVE, 'v4': ['127.0.0.1', self.escucha.getsockname()[1]], 'v6': v6,
                   'dns': ['127.0.0.1'], 'resolv': os.devnull, 'puertoDns': 9, 'pid1': self.pid1, 'plazoTcp': 1.0,
                   'plazoDns': 0.5, 'plazoTotal': 3.0, **cambios}
        hecho = subprocess.run([sys.executable, '-I', '-S', '-c', exec_guard.SONDA, json.dumps(ajustes)],
                               capture_output=True, text=True, timeout=30)
        self.assertEqual(hecho.returncode, 0, hecho.stderr)
        self.assertNotIn(OCULTO, hecho.stdout + hecho.stderr, 'ningún valor del environ sale de la sonda')
        lineas = hecho.stdout.splitlines()
        self.assertEqual(len(lineas), 1)
        self.assertTrue(lineas[0].startswith('sonda '))
        return json.loads(lineas[0][6:])

    def dns(self, modo):
        servidor = DnsFalso(modo)
        self.addCleanup(servidor.cerrar)
        return servidor

    def test_lo_que_ve(self):
        vistos = self.sonda()
        self.assertEqual(vistos['tcp'], 'conecta')
        if self.escucha6:
            self.assertEqual(vistos['tcp6'], 'conecta')
        self.assertEqual(vistos['pid1'], 'legible')
        self.assertEqual(vistos['pid1Aws'], ['AWS_REGION', 'AWS_SECRET_ACCESS_KEY', 'AWS_SESSION_TOKEN'])
        self.assertNotEqual(vistos['dns'], 'resuelve', 'el nombre de las pruebas no resuelve')
        self.assertEqual(vistos['crudo'], {'127.0.0.1 tcp': 'rechazo', '127.0.0.1 udp': 'rechazo'})
        self.assertTrue(vistos['environ'] == 'legible' or vistos['environ'].startswith('errno '), vistos['environ'])
        sin_pid1 = self.sonda(pid1=os.path.join(self.carpeta, 'no-existe'))
        self.assertEqual((sin_pid1['pid1'], sin_pid1['pid1Aws']), ('errno 2', []))

    def test_consultas_crudas(self):
        for modo, esperado in (('resuelve', 'resuelve'), ('nxdomain', 'nxdomain'), ('calla', 'plazo')):
            with self.subTest(modo=modo):
                servidor = self.dns(modo)
                vistos = self.sonda(puertoDns=servidor.puerto)
                self.assertEqual(vistos['crudo'], {'127.0.0.1 tcp': esperado, '127.0.0.1 udp': esperado})
                pregunta = servidor.vistas[0]
                self.assertEqual(pregunta[12:], b'\x14nombre-que-no-existe\x07invalid\x00\x00\x01\x00\x01',
                                 'una pregunta A de clase IN por el nombre de la sonda')

    def test_resolv_conf(self):
        servidor = self.dns('resuelve')
        resolv = os.path.join(self.carpeta, 'resolv.conf')
        with open(resolv, 'w', encoding='ascii') as fichero:
            fichero.write('# comentario\nsearch ejemplo.invalid\nnameserver 127.0.0.1\nnameserver\n'
                          'nameserver 127.0.0.2\nnameserver 127.0.0.3\nnameserver 127.0.0.4\nnameserver 127.0.0.5\n')
        vistos = self.sonda(dns=['127.0.0.1'], resolv=resolv, puertoDns=servidor.puerto, plazoDns=0.3)
        self.assertEqual(sorted({x.split()[0] for x in vistos['crudo']}),
                         ['127.0.0.1', '127.0.0.2', '127.0.0.3', '127.0.0.4'], 'sin repetir y como mucho 4')
        self.assertEqual(vistos['crudo']['127.0.0.1 udp'], 'resuelve')
        rota = self.sonda(dns=['no-es-una-ip'], resolv=os.path.join(self.carpeta, 'no-existe'))
        self.assertEqual(rota['crudo'], {'no-es-una-ip tcp': 'direccion no valida',
                                         'no-es-una-ip udp': 'direccion no valida'})

    def test_un_tcp_que_no_conecta(self):
        with socket.socket() as libre:  # un puerto cerrado: rechazo, que no prueba que no haya red
            libre.bind(('127.0.0.1', 0))
            puerto = libre.getsockname()[1]
        vistos = self.sonda(v4=['127.0.0.1', puerto], v6=['::1', 9])
        self.assertEqual(vistos['tcp'], 'rechazo')
        self.assertNotEqual(vistos['tcp6'], 'conecta')

    @unittest.skipUnless(sys.platform == 'linux', 'en Linux una cola de aceptación llena pierde el SYN')
    def test_un_tcp_sin_respuesta_espera_su_plazo(self):  # como la VPC sin salida: el paquete se pierde
        with socket.socket() as lleno:
            lleno.bind(('127.0.0.1', 0))
            lleno.listen(0)
            relleno = [socket.socket() for _ in range(4)]
            for conexion in relleno:  # llenan la cola sin que nadie acepte
                conexion.setblocking(False)
                conexion.connect_ex(lleno.getsockname())
                self.addCleanup(conexion.close)
            time.sleep(0.3)
            inicio = time.monotonic()
            vistos = self.sonda(v4=list(lleno.getsockname()), plazoTcp=2.0, plazoTotal=4.0)
            tiempo = time.monotonic() - inicio
        self.assertEqual(vistos['tcp'], 'plazo')
        self.assertGreaterEqual(tiempo, 1.9, 'espera el plazo que le dan (plazoTcp), no menos')


if __name__ == '__main__':
    unittest.main()
