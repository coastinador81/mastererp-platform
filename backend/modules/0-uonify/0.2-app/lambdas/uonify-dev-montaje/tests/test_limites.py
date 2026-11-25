"""Pruebas de los límites por caso del guardián (exec_guard.ajustes_hijo, orden_hijo y abrir) y de muestra()
(F2, paso 9, I3a), sin AWS ni red.

En cualquier plataforma: por defecto, los límites de hoy; con los del contrato, FSIZE = max(256 MiB, salida +
64 MiB), NOFILE hasta 1.024, NPROC = hilos del uid + hilos y la afinidad; un valor que no vale es ValueError, que
solo nombra la clave; orden_hijo se los pasa al lanzador; muestra() da sus claves (sin /proc, casi todas en None).
Solo en Linux aarch64 (la CI): el hijo que lanza abrir() ve esos límites y esa afinidad; con más núcleos de los
que hay, el lanzador no lanza nada (95); y muestra() mide la CPU, la memoria y los hilos de un hijo ocupado.
"""
import json
import os
import shutil
import sys
import tempfile
import time
import unittest
from unittest import mock

from apoyo import LINUX_ARM, SOLO_ARM

import exec_guard

MIB, GIB = 1 << 20, 1 << 30
VER = ('import json, os, resource as r; print(json.dumps({**{n: r.getrlimit(getattr(r, n)) for n in ("RLIMIT_CORE", '
       '"RLIMIT_NOFILE", "RLIMIT_FSIZE", "RLIMIT_NPROC")}, "nucleos": sorted(os.sched_getaffinity(0))}))')
OCUPADO = 'import time\nfin = time.monotonic() + 30\nwhile time.monotonic() < fin:\n    pass'


class Ajustes(unittest.TestCase):
    def setUp(self):
        parche = mock.patch.object(exec_guard, 'hilos_del_uid', return_value=40)
        parche.start()
        self.addCleanup(parche.stop)

    def test_por_defecto_los_de_hoy(self):
        ajustes = exec_guard.ajustes_hijo('/tmp/craft/work')
        self.assertEqual(ajustes['limites'], [*exec_guard.LIMITES, ('RLIMIT_NPROC', 40 + exec_guard.HILOS_DEL_HIJO)])
        self.assertEqual((ajustes['nucleos'], ajustes['entorno']), (None, exec_guard.entorno('/tmp/craft/work')))
        self.assertEqual(exec_guard.ajustes_hijo('/tmp/craft/work', {}), ajustes)

    def test_los_del_caso(self):
        for caso, fsize, nofile, nproc, nucleos in (
                ({'salidaBytes': 1}, 256 * MIB, 256, 296, None),
                ({'salidaBytes': 192 * MIB}, 256 * MIB, 256, 296, None),
                ({'salidaBytes': 192 * MIB + 1}, 256 * MIB + 1, 256, 296, None),
                ({'salidaBytes': 512 * MIB, 'ficheros': 1000, 'hilos': 300, 'nucleos': 2}, 576 * MIB, 1000, 340, 2),
                ({'salidaBytes': 9 * GIB // 2, 'ficheros': 1024, 'hilos': 900, 'nucleos': 6},
                 9 * GIB // 2 + 64 * MIB, 1024, 940, 6),
                ({'ficheros': 2000, 'hilos': 1}, 256 * MIB, 1024, 41, None)):
            with self.subTest(caso=caso):
                ajustes = exec_guard.ajustes_hijo('/tmp/craft/work', caso)
                self.assertEqual(ajustes['limites'], [('RLIMIT_CORE', 0), ('RLIMIT_NOFILE', nofile),
                                                      ('RLIMIT_FSIZE', fsize), ('RLIMIT_NPROC', nproc)])
                self.assertEqual(ajustes['nucleos'], nucleos)

    def test_valores_que_no_valen(self):
        for caso in ({'salidaBytes': 0}, {'ficheros': -1}, {'hilos': True}, {'nucleos': 1.0}, {'salidaBytes': '1'},
                     {'hilos': None}, {'nucleos': 0}):
            with self.subTest(caso=caso):
                with self.assertRaises(ValueError) as visto:
                    exec_guard.ajustes_hijo('/tmp/craft/work', caso)
                self.assertEqual(str(visto.exception), 'límites del hijo que no valen: ' + next(iter(caso)))

    def test_orden_hijo_los_lleva_al_lanzador(self):
        trabajo = os.path.join(tempfile.mkdtemp(), 'craft', 'work')
        self.addCleanup(shutil.rmtree, os.path.dirname(os.path.dirname(trabajo)), True)
        orden = exec_guard.orden_hijo(['/bin/true'], trabajo, {'salidaBytes': 512 * MIB, 'nucleos': 2})
        self.assertEqual(orden[:5], [sys.executable, '-I', '-S', '-c', exec_guard.LANZADOR])
        ajustes = json.loads(orden[6])
        self.assertEqual(dict(map(tuple, ajustes['limites']))['RLIMIT_FSIZE'], 576 * MIB)
        self.assertEqual((ajustes['nucleos'], orden[7:]), (2, ['/bin/true']))
        self.assertTrue(os.path.isdir(os.path.join(trabajo, 'tmp', 'filmcraft')))
        self.assertIsNone(json.loads(exec_guard.orden_hijo(['/bin/true'], trabajo)[6])['nucleos'])


class Muestra(unittest.TestCase):
    def test_claves_y_lo_que_no_se_puede_leer(self):
        carpeta = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, carpeta, True)
        with open(os.path.join(carpeta, 'datos'), 'wb') as fichero:  # un tmpfs recién montado da 0 bytes usados
            fichero.write(b'x' * 8192)
        datos = exec_guard.muestra(os.getpid(), carpeta)
        self.assertEqual(set(datos), {'rss', 'hilos', 'cpu', 'nucleos', 'hilosUid', 'tmpUsados'})
        self.assertGreater(datos['tmpUsados'], 0)
        if sys.platform == 'linux':
            self.assertGreater(datos['rss'], MIB)
            self.assertGreaterEqual(datos['hilosUid'], datos['hilos'])
            self.assertIsInstance(datos['cpu'], float)
            self.assertTrue(datos['nucleos'])
        else:  # sin /proc
            self.assertEqual([datos[x] for x in ('rss', 'hilos', 'cpu', 'nucleos', 'hilosUid')], [None] * 5)
        nadie = exec_guard.muestra(2 ** 22 + 7, os.path.join(carpeta, 'no-existe'))
        self.assertEqual([nadie[x] for x in ('rss', 'hilos', 'cpu', 'nucleos', 'tmpUsados')], [None] * 5)


@unittest.skipUnless(LINUX_ARM, SOLO_ARM)
class EnLinuxArm(unittest.TestCase):
    def setUp(self):
        self.trabajo = os.path.join(tempfile.mkdtemp(), 'craft', 'work')
        os.makedirs(self.trabajo)
        self.addCleanup(shutil.rmtree, os.path.dirname(os.path.dirname(self.trabajo)), True)
        self.registro = os.path.join(self.trabajo, 'hijo.log')

    def abrir(self, codigo, caso):
        with open(self.registro, 'wb') as log:
            return exec_guard.abrir([sys.executable, '-I', '-S', '-c', codigo], self.trabajo, log, caso)

    def hijo(self, caso):
        proceso = self.abrir(VER, caso)
        salida = proceso.stdout.read()
        codigo, limpia, _ = exec_guard.cerrar(proceso)
        with open(self.registro, encoding='utf-8') as fichero:
            return codigo, limpia, salida, fichero.read()

    def test_el_hijo_ve_los_del_caso(self):
        antes, libres = exec_guard.hilos_del_uid(), sorted(os.sched_getaffinity(0))[:2]  # 2, o 1 si no hay más
        codigo, limpia, salida, errores = self.hijo({'salidaBytes': 512 * MIB, 'ficheros': 1000, 'hilos': 300,
                                                     'nucleos': len(libres)})
        self.assertEqual((codigo, limpia), (0, True), errores)
        vistos = json.loads(salida)
        self.assertEqual((vistos['RLIMIT_CORE'], vistos['RLIMIT_NOFILE'], vistos['RLIMIT_FSIZE']),
                         ([0, 0], [1000, 1000], [576 * MIB] * 2))
        nproc, duro = vistos['RLIMIT_NPROC']
        self.assertTrue(nproc == duro or abs(nproc - 300 - antes) <= 10, (nproc, duro, antes))
        self.assertEqual(vistos['nucleos'], libres)
        self.assertIn(f'{exec_guard.MARCA} aislamiento seccomp', errores.splitlines())

    def test_por_defecto_los_de_hoy_y_sin_afinidad(self):
        codigo, _, salida, errores = self.hijo(None)
        self.assertEqual(codigo, 0, errores)
        vistos = json.loads(salida)
        self.assertEqual((vistos['RLIMIT_NOFILE'], vistos['RLIMIT_FSIZE']), ([256, 256], [256 * MIB] * 2))
        self.assertEqual(vistos['nucleos'], sorted(os.sched_getaffinity(0)))

    def test_con_mas_nucleos_de_los_que_hay_no_lanza(self):
        hay = len(os.sched_getaffinity(0))
        codigo, _, salida, errores = self.hijo({'nucleos': hay + 1})
        self.assertEqual((codigo, salida), (95, b''))
        self.assertIn(f'{exec_guard.MARCA} sin afinidad: se piden {hay + 1} nucleos y hay {hay}', errores.splitlines())

    def test_muestra_de_un_hijo_ocupado(self):
        proceso = self.abrir(OCUPADO, {'nucleos': 1})
        try:  # con la máquina cargada, el hijo tarda más en sumar CPU: se espera hasta 5 s, sin dormir fijo
            fin = time.monotonic() + 5.0
            datos = exec_guard.muestra(proceso.pid, self.trabajo)
            while datos['cpu'] <= 0.5 and time.monotonic() < fin:
                time.sleep(0.2)
                datos = exec_guard.muestra(proceso.pid, self.trabajo)
        finally:
            exec_guard.cerrar(proceso, gracia=0.1, aviso=0.5)
        self.assertGreater(datos['cpu'], 0.5, 'más de medio segundo de CPU en 5 s como mucho')
        self.assertGreater(datos['rss'], MIB)
        self.assertEqual(datos['hilos'], 1)
        self.assertEqual(datos['nucleos'], str(sorted(os.sched_getaffinity(0))[0]))
        self.assertGreaterEqual(datos['hilosUid'], 2, 'este proceso y el hijo')
        self.assertGreater(datos['tmpUsados'], 0)


if __name__ == '__main__':
    unittest.main()
