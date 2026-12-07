"""Pruebas del guardián del hijo (exec_guard.py, F2 paso 7), sin AWS ni red.

En todas las plataformas: la lógica de los filtros (el del hijo y los de la «Lambda simulada») con un
intérprete de cBPF, la lista blanca de entorno y la lectura de las marcas. Solo en Linux aarch64 (la CI): el
lanzamiento de verdad (entorno, límites, plazo, sockets, cierre por la entrada, SIGTERM o SIGKILL, el environ
del padre, que el hijo no lee, limpieza de la sesión y de los procesos nuevos del uid, con un oráculo propio
que lee /proc) y que, si la plataforma niega el filtro con otro errno, no se lanza nada (97). La vía
«red-privada» (la plataforma da EPERM al poner el filtro, como Lambda) la prueba test_humo.py en la «Lambda
simulada».
"""
import json
import os
import resource
import shutil
import signal
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

from apoyo import FILTRO_EINVAL, FILTRO_LAMBDA, FILTRO_SIN_VOLCADO, LINUX_ARM, SOLO_ARM, con_filtro, filtrar, \
    simulado, vivo

import exec_guard
import sonda

EPERM, PERMITIR, MATAR = 0x00050001, 0x7FFF0000, 0x80000000
CLAVES = {'PATH', 'LANG', 'LC_ALL', 'HOME', 'TMPDIR', 'XDG_CONFIG_HOME', 'XDG_DATA_HOME', 'XDG_CACHE_HOME',
          'XDG_STATE_HOME', 'FILMCRAFT_DATA_DIR', 'FILMCRAFT_OFFLINE', 'HF_HUB_OFFLINE'}


class Filtros(unittest.TestCase):
    def test_filtro_del_hijo(self):
        filtro = exec_guard.FILTRO
        self.assertEqual(len(filtro) % 8, 0)
        for dominio in (2, 10, 16, 17, 40):  # AF_INET, AF_INET6, AF_NETLINK, AF_PACKET y AF_VSOCK
            self.assertEqual(filtrar(filtro, 198, dominio=dominio), EPERM, dominio)
        self.assertEqual(filtrar(filtro, 198, dominio=1), PERMITIR, 'AF_UNIX sí')
        for nr in (425, 426, 427):  # io_uring_setup, io_uring_enter e io_uring_register
            self.assertEqual(filtrar(filtro, nr), EPERM, nr)
        for nr in (63, 64, 167, 199, 203, 221, 424, 428):  # read, write, prctl, socketpair, connect, execve…
            self.assertEqual(filtrar(filtro, nr), PERMITIR, nr)
        self.assertEqual(filtrar(filtro, 198, arch=0xC000003E, dominio=1), MATAR, 'otra arquitectura')

    def test_filtro_de_la_lambda_simulada(self):
        self.assertEqual(filtrar(FILTRO_LAMBDA, 167, dominio=22), EPERM, 'prctl(PR_SET_SECCOMP)')
        self.assertEqual(filtrar(FILTRO_LAMBDA, 277), EPERM, 'seccomp()')
        for nr, primero in ((167, 38), (167, 15), (167, 4), (198, 2), (221, 0), (63, 0)):  # no_new_privs, socket…
            self.assertEqual(filtrar(FILTRO_LAMBDA, nr, dominio=primero), PERMITIR, (nr, primero))
        self.assertEqual(filtrar(FILTRO_LAMBDA, 277, arch=0xC000003E), PERMITIR)
        for dominio in (22, 4):  # la variante que además niega PR_SET_DUMPABLE
            self.assertEqual(filtrar(FILTRO_SIN_VOLCADO, 167, dominio=dominio), EPERM, dominio)
        self.assertEqual(filtrar(FILTRO_SIN_VOLCADO, 167, dominio=38), PERMITIR)
        self.assertEqual(filtrar(FILTRO_EINVAL, 167, dominio=22), 0x00050016, 'EINVAL en vez de EPERM')
        self.assertEqual(filtrar(FILTRO_EINVAL, 167, dominio=4), PERMITIR)

    def test_lanzador_y_sonda_compilan_y_solo_ascii(self):
        for nombre, programa in (('LANZADOR', exec_guard.LANZADOR), ('SONDA', sonda.SONDA)):
            compile(programa, nombre, 'exec')
            self.assertTrue(programa.isascii(), nombre)


class Entorno(unittest.TestCase):
    def test_lista_blanca(self):
        entorno = exec_guard.entorno('/tmp/craft/work')
        self.assertEqual(set(entorno), CLAVES)
        self.assertFalse([x for x in entorno if x.startswith('AWS')])
        for clave in ('HOME', 'TMPDIR', 'XDG_CONFIG_HOME', 'XDG_DATA_HOME', 'XDG_CACHE_HOME', 'XDG_STATE_HOME',
                      'FILMCRAFT_DATA_DIR'):
            self.assertTrue(entorno[clave].startswith('/tmp/craft/work/tmp'), clave)
        self.assertEqual((entorno['FILMCRAFT_OFFLINE'], entorno['HF_HUB_OFFLINE']), ('1', '1'))

    def test_marcas(self):
        marca = exec_guard.MARCA
        casos = ((f'{marca} aislamiento seccomp\notra\n', ('seccomp', None), None),
                 (f'x\n{marca} aislamiento red-privada: prctl(PR_SET_SECCOMP) errno 1',
                  ('red-privada', 'prctl(PR_SET_SECCOMP) errno 1'), None),
                 (f'{marca} sin filtro: plataforma darwin arm64\n', (None, None),
                  'sin filtro: plataforma darwin arm64'),
                 (f'{marca} aislamiento seccomp\n{marca} no se pudo ejecutar el binario: errno 13\n', ('seccomp', None),
                  'no se pudo ejecutar el binario: errno 13'),
                 ('nada del guardián', (None, None), None))
        for errores, aislamiento, parada in casos:
            with self.subTest(errores=errores):
                self.assertEqual(exec_guard.aislamiento(errores), aislamiento)
                self.assertEqual(exec_guard.parada(errores), parada)

    def test_estado_y_restos_sin_proceso(self):
        self.assertEqual(exec_guard.estado(2 ** 22 + 7), {})
        restos = exec_guard.restos(2 ** 22 + 7)
        self.assertIn(restos, ([], None), 'sin /proc (Mac) no se puede verificar: None')
        self.assertIsNone(exec_guard.limpiar_nuevos(None), 'sin foto de antes no se verifica nada')
        foto = exec_guard.foto()
        if foto is None:  # sin /proc (Mac): nada que matar ni que verificar
            self.assertIsNone(exec_guard.limpiar_nuevos({}))
        else:
            self.assertIn(os.getpid(), foto, 'la foto incluye este proceso')

    def test_blindar_padre(self):  # en Linux deja este proceso sin volcado (como el handler antes de cada hijo)
        self.assertEqual(exec_guard.blindar_padre(), 'puesto' if sys.platform == 'linux' else 'sin Linux')


@unittest.skipUnless(LINUX_ARM, SOLO_ARM)
class EnLinuxArm(unittest.TestCase):
    def setUp(self):
        self.trabajo = os.path.join(tempfile.mkdtemp(), 'craft', 'work')
        self.addCleanup(shutil.rmtree, os.path.dirname(os.path.dirname(self.trabajo)), True)

    def python(self, codigo, plazo=20):
        return exec_guard.lanzar([sys.executable, '-I', '-S', '-c', codigo], self.trabajo, plazo)

    def test_socket_de_red_da_eperm_y_af_unix_no(self):
        codigo, _, errores, _ = self.python('import socket; socket.socket(socket.AF_INET6, socket.SOCK_STREAM)')
        self.assertEqual(codigo, 1, errores)
        self.assertIn('PermissionError', errores)
        self.assertIn(f'{exec_guard.MARCA} aislamiento seccomp', errores.splitlines())
        codigo, _, errores, _ = self.python('import socket; [s.close() for s in socket.socketpair()]; '
                                            'socket.socket(socket.AF_UNIX).close()')
        self.assertEqual(codigo, 0, errores)

    def test_entorno_de_lista_blanca(self):
        os.environ['AWS_ACCESS_KEY_ID'] = 'FALSA'
        self.addCleanup(os.environ.pop, 'AWS_ACCESS_KEY_ID', None)
        codigo, salida, errores, _ = exec_guard.lanzar(['/usr/bin/env'], self.trabajo, 10)
        self.assertEqual(codigo, 0, errores)
        vistas = dict(x.split('=', 1) for x in salida.splitlines())
        self.assertEqual(vistas, exec_guard.entorno(self.trabajo))
        self.assertTrue(os.path.isdir(os.path.join(self.trabajo, 'tmp', 'filmcraft')), 'HOME y XDG existen')

    def test_limites(self):
        codigo, salida, errores, _ = self.python(
            'import json, resource as r; print(json.dumps({n: r.getrlimit(getattr(r, n)) for n in '
            '("RLIMIT_CORE", "RLIMIT_NOFILE", "RLIMIT_FSIZE", "RLIMIT_NPROC")}))')
        self.assertEqual(codigo, 0, errores)
        limites = json.loads(salida)
        self.assertEqual(limites['RLIMIT_CORE'], [0, 0])
        self.assertEqual(limites['RLIMIT_NOFILE'], [256, 256])
        self.assertEqual(limites['RLIMIT_FSIZE'], [256 << 20, 256 << 20])
        nproc = limites['RLIMIT_NPROC'][0]
        duro = resource.getrlimit(resource.RLIMIT_NPROC)[1]
        self.assertTrue(nproc == duro or exec_guard.HILOS_DEL_HIJO < nproc, (nproc, duro))

    def test_plazo_y_limpieza_de_la_sesion(self):
        codigo, salida, _, ms = self.python('import os, subprocess, time; p = subprocess.Popen(["/bin/sleep", "30"]); '
                                            'print(os.getsid(0), p.pid, flush=True); time.sleep(30)', plazo=1)
        self.assertIsNone(codigo)
        self.assertLess(ms, 8000)
        sesion, nieto = map(int, salida.split())
        self.assertEqual(exec_guard.restos(sesion), [], 'el plazo mata al hijo y a su nieto')
        self.assertFalse(vivo(nieto), 'oráculo propio (/proc): el nieto ya no vive')
        dejado = ('import os, subprocess; p = subprocess.Popen(["/bin/sleep", "30"], stdout=subprocess.DEVNULL, '
                  'stderr=subprocess.DEVNULL); print(os.getsid(0), p.pid, flush=True)')
        codigo, salida, errores, _ = self.python(dejado)
        self.assertEqual(codigo, 0, errores)
        sesion, nieto = map(int, salida.split())
        self.assertEqual(exec_guard.restos(sesion), [], 'el nieto que quedó en la sesión ya no vive')
        self.assertFalse(vivo(nieto), 'oráculo propio (/proc)')

    def test_abrir_y_cerrar(self):
        os.makedirs(self.trabajo)
        with open(os.path.join(self.trabajo, 'log'), 'wb') as log:
            proceso = exec_guard.abrir([sys.executable, '-I', '-S', '-c',
                                        'import sys; print(sys.stdin.read().upper())'], self.trabajo, log)
        os.write(proceso.stdin.fileno(), b'hola\n')
        self.assertEqual(exec_guard.cerrar(proceso), (0, True, 'entrada'))
        with open(os.path.join(self.trabajo, 'log'), encoding='utf-8') as fichero:
            self.assertIn(f'{exec_guard.MARCA} aislamiento seccomp', fichero.read())
        colgado = exec_guard.abrir([sys.executable, '-I', '-S', '-c', 'import time; time.sleep(60)'],
                                   self.trabajo, subprocess.DEVNULL)
        self.assertEqual(exec_guard.cerrar(colgado, gracia=0.5), (-signal.SIGTERM, True, 'sigterm'))
        sordo = exec_guard.abrir([sys.executable, '-I', '-S', '-c', 'import signal, time; signal.signal('
                                  'signal.SIGTERM, signal.SIG_IGN); print("listo", flush=True); time.sleep(60)'],
                                 self.trabajo, subprocess.DEVNULL)
        self.assertEqual(sordo.stdout.readline(), b'listo\n', 'ya ignora SIGTERM')
        self.assertEqual(exec_guard.cerrar(sordo, gracia=0.2, aviso=0.5), (-signal.SIGKILL, True, 'sigkill'))

    def test_el_hijo_no_lee_el_environ_del_padre(self):
        os.environ['AWS_ACCESS_KEY_ID'] = 'FALSA'
        self.addCleanup(os.environ.pop, 'AWS_ACCESS_KEY_ID', None)
        codigo, _, errores, _ = self.python('import os; open("/proc/%d/environ" % os.getppid(), "rb").read(1)')
        if os.getuid() != 0:  # root lo leería igual: el CI y Lambda corren sin root
            self.assertEqual(codigo, 1, errores)
            self.assertIn('PermissionError', errores)

    def test_estado_de_un_proceso(self):
        datos = exec_guard.estado(os.getpid())
        self.assertGreater(datos['rss'], 1 << 20)
        self.assertGreaterEqual(datos['hilos'], 1)
        self.assertGreaterEqual(exec_guard.hilos_del_uid(), datos['hilos'])

    def dormido(self):
        """Un proceso en su propia sesión, como un nieto que llamó a setsid(); se recoge al acabar la prueba."""
        proceso = subprocess.Popen(['/bin/sleep', '30'], start_new_session=True)
        self.addCleanup(proceso.wait)
        self.addCleanup(lambda: proceso.poll() is None and proceso.kill())
        return proceso

    def test_restos_ve_la_sesion_viva(self):
        proceso = self.dormido()
        self.assertEqual(exec_guard.restos(proceso.pid), [proceso.pid], 'el proceso vivo de esa sesión')
        self.assertTrue(exec_guard.terminar(proceso.pid))
        self.assertFalse(vivo(proceso.pid), 'oráculo propio (/proc): ya no vive')

    def test_foto_y_limpiar_nuevos(self):
        viejo = self.dormido()  # ya estaba antes de la foto: no se toca
        antes = exec_guard.foto()
        nuevo = self.dormido()
        arranque = exec_guard.leer_stat(nuevo.pid)[1]
        self.assertEqual((exec_guard.foto()[nuevo.pid], antes[viejo.pid]),
                         (arranque, exec_guard.leer_stat(viejo.pid)[1]), 'la foto los ve con su arranque')
        real = exec_guard.uid_real
        with mock.patch.object(exec_guard, 'uid_real', lambda pid: '0' if int(pid) == nuevo.pid else real(pid)):
            self.assertNotIn(nuevo.pid, exec_guard.foto(), 'un proceso de otro uid no entra en la foto')
        with mock.patch.object(exec_guard, 'matar', lambda pid: None):  # si no se deja matar, queda y se dice
            self.assertEqual(exec_guard.limpiar_nuevos(antes, espera=0.3),
                             {'nuevos': [{'pid': nuevo.pid, 'nombre': 'sleep'}], 'quedan': [nuevo.pid]})
        self.assertTrue(vivo(nuevo.pid))
        self.assertEqual(exec_guard.limpiar_nuevos(antes), {'nuevos': [{'pid': nuevo.pid, 'nombre': 'sleep'}],
                                                            'quedan': []})
        self.assertFalse(vivo(nuevo.pid), 'oráculo propio (/proc): el nuevo ya no vive')
        self.assertTrue(vivo(viejo.pid), 'el que ya estaba sigue vivo')

    def test_con_otro_errno_no_lanza_nada(self):  # la plataforma niega el filtro con EINVAL: código 97
        binario, _ = simulado(os.path.join(os.path.dirname(self.trabajo), 'bin'))
        programa = 'import exec_guard, json; print(json.dumps(exec_guard.lanzar([sys.argv[4]], sys.argv[5], 10)))'
        hecho = con_filtro(FILTRO_EINVAL, programa, binario, self.trabajo)
        self.assertEqual(hecho.returncode, 0, hecho.stderr[-2000:])
        codigo, _, errores, _ = json.loads(hecho.stdout)
        self.assertEqual(codigo, 97)
        self.assertIn(f'{exec_guard.MARCA} sin filtro: prctl(PR_SET_SECCOMP) errno 22', errores.splitlines())
        self.assertFalse(os.path.exists(os.path.join(os.path.dirname(self.trabajo), 'bin', 'ejecutado')),
                         'el binario no se ejecuta')


if __name__ == '__main__':
    unittest.main()
