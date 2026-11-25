"""Pruebas del ensayo del evento «montaje» en la CI (F2, paso 9, I3b), sin docker, red ni AWS.

En cualquier plataforma: ci/ensayo.sh con bash y un docker falso (las banderas del humo, /tmp de 1 GB ejecutable y
el perfil seccomp que niega poner otro filtro), comprobar_imagen.py ensayo con salidas de ejemplo (bien, cada fallo
y la línea del resumen sin recibo), el cubo de ficheros de ci/ensayo.py (GET, PUT con su ETag, 404, estados
forzados y nada fuera de su carpeta) y su evento(), que cumple el contrato con la forma de _control_document().
Solo en Linux aarch64 (la CI): ci/ensayo.py entero, fuera de la imagen, en la «Lambda simulada» y con el
filmcraft-cli simulado; su salida tiene que pasar comprobar_imagen.py ensayo.
"""
import contextlib
import hashlib
import io
import json
import os
import pathlib
import shutil
import tempfile
import unittest

import filmcraft_falso
from apoyo import FILTRO_LAMBDA, LINUX_ARM, SOLO_ARM, con_filtro, copiar
from test_ci import CI, COMPROBAR, Base, falso
from test_montaje import ENSAYO

import contrato

BANDERAS = ('--network none', '--ipc none', '--read-only', '--cap-drop ALL', '--security-opt no-new-privileges',
            '--cpus 2', '--memory 3008m', '--memory-swap 3008m', '--pids-limit 1024',
            '--tmpfs /tmp:rw,exec,nosuid,nodev,mode=1777,size=1g', '--entrypoint /usr/local/bin/python3')


def recibo(**cambios):
    video = {'codec': 'avc1', 'ancho': 1280, 'alto': 720, 'muestras': 96, 'segundos': 4.0}
    return {'estado': 'completed', 'ok': True, 'fallos': [], 'mp4': {'ok': True, 'video': video},
            'projectReopened': True, 'offlineMedia': [], 'cleanupVerified': True, 'aislamientoRed': 'red-privada',
            'childNoNetwork': True, 'fases': {'total': 900}, **cambios}


def cubo(**cambios):
    return {'mp4': {'mp4': True, 'proyecto': True}, 'mp4Check': True,
            'recibo': {'subido': True, 'bytes': 9000, 'igual': True}, 'sinUrlNiFirma': True, **cambios}


class Comprobar(Base):
    def escribir(self, codigo, respuesta=None, datos_cubo=None, log=('{"evento": "montaje"}',), errores=''):
        datos = ({'ensayo': respuesta, 'cubo': datos_cubo or cubo(), 'log': list(log), 'pedidas': {'GET entradas': 2}}
                 if respuesta is not None else {'ensayoError': 'RuntimeError: x', 'log': []})
        (self.sim / 'ensayo.codigo').write_text(f'{codigo}\n', encoding='ascii')
        (self.sim / 'ensayo.out').write_text(json.dumps(datos) + '\n', encoding='utf-8')
        (self.sim / 'ensayo.err').write_text(errores, encoding='utf-8')

    def test_bien(self):
        self.escribir(0, recibo())
        fallos, resumen = COMPROBAR.ensayo(self.sim)
        self.assertEqual(fallos, [])
        self.assertIn('bien; estado completed; MP4 avc1 1280×720, 96 muestras', resumen[0])
        self.assertIn("peticiones al cubo {'GET entradas': 2}; recibo de 9000 bytes", resumen[0])
        self.escribir(0, recibo(mp4={'ok': True, 'video': {'muestras': 97}}))
        self.assertEqual(COMPROBAR.ensayo(self.sim)[0], [], '96±1')

    def test_cada_fallo(self):
        casos = {'el ensayo no acabó bien: estado timed_out': (recibo(estado='timed_out', ok=False), cubo()),
                 'el MP4 no pasa mp4_check con 96±1 fotogramas: 98': (
                     recibo(mp4={'ok': True, 'video': {'muestras': 98}}), cubo()),
                 'el proyecto no se reabrió': (recibo(offlineMedia=['/work/inputs/x.png']), cubo()),
                 'no fue por la vía de Lambda: aislamiento seccomp': (recibo(aislamientoRed='seccomp'), cubo()),
                 'el cubo no tiene el MP4 y el .fcproj': (recibo(), cubo(mp4={'mp4': False, 'proyecto': True})),
                 'recibo.json no está subido': (recibo(), cubo(recibo={'subido': True, 'bytes': 70000, 'igual': True})),
                 'llevan una URL o la firma': (recibo(), cubo(sinUrlNiFirma=False))}
        for texto, (respuesta, datos_cubo) in casos.items():
            with self.subTest(texto=texto):
                self.escribir(0, respuesta, datos_cubo)
                fallos, resumen = COMPROBAR.ensayo(self.sim)
                self.assertEqual(len(fallos), 1, fallos)
                self.assertIn(texto, fallos[0])
                self.assertIn('MAL', resumen[0])
        self.escribir(0, recibo(), log=())
        self.assertIn('una sola línea de log', COMPROBAR.ensayo(self.sim)[0][0])

    def test_sin_recibo_tambien_deja_su_linea_en_el_resumen(self):
        self.escribir(1)
        fallos, resumen = COMPROBAR.ensayo(self.sim)
        self.assertEqual(fallos, ['ci/ensayo.py salió con 1 sin su recibo: RuntimeError: x'])
        self.assertEqual(resumen, ['- Ensayo del evento «montaje»: MAL, sin recibo (código 1): `RuntimeError: x`'])
        with contextlib.redirect_stderr(io.StringIO()):
            self.assertEqual(COMPROBAR.main(['comprobar_imagen.py', 'ensayo']), 2, 'falta la carpeta')

    def test_ensayo_sh_con_docker_falso(self):
        self.escribir(0, recibo())
        falso(self.bin, 'docker', 'cat > "$SIM/stdin.py"; '
                                  'cp "$(echo "$*" | sed -n \'s/.*seccomp=\\([^ ]*\\).*/\\1/p\')" "$SIM/perfil.json"; '
                                  'cat "$SIM/ensayo.out"')
        hecho = self.bash('ensayo.sh', 'sha256:' + 'a' * 64, str(self.sim / 'ficha'))
        self.assertEqual(hecho.returncode, 0, hecho.stdout + hecho.stderr)
        self.assertIn('- Ensayo del evento «montaje» (docker como Lambda', hecho.stdout)
        [llamada] = self.llamadas()
        for bandera in BANDERAS:
            self.assertIn(bandera, llamada)
        self.assertTrue(llamada.startswith('docker run --rm -i '), llamada)
        self.assertTrue(llamada.endswith(f'sha256:{"a" * 64} -I -B -'), llamada)
        self.assertEqual((self.sim / 'stdin.py').read_bytes(), (CI / 'ensayo.py').read_bytes())
        perfil = json.loads((self.sim / 'perfil.json').read_text(encoding='utf-8'))
        self.assertEqual({x['names'][0]: x['errnoRet'] for x in perfil['syscalls']}, {'seccomp': 1, 'prctl': 1})
        self.assertEqual((self.sim / 'ficha' / 'ensayo.codigo').read_text(encoding='ascii'), '0\n')
        falso(self.bin, 'docker', 'cat > /dev/null; cat "$SIM/ensayo.out"; exit 1')
        self.assertEqual(self.bash('ensayo.sh', 'sha256:' + 'a' * 64, str(self.sim / 'ficha')).returncode, 1)


class Cubo(unittest.TestCase):
    def setUp(self):
        self.carpeta = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.carpeta, True)
        self.cubo = ENSAYO.Cubo(self.carpeta)
        self.addCleanup(self.cubo.cerrar)

    def pedir(self, metodo, ruta, cuerpo=None):
        conexion = self.cubo.conectar('cualquier-host.invalid', 5)
        try:
            conexion.request(metodo, ruta, body=cuerpo)
            respuesta = conexion.getresponse()
            return respuesta.status, respuesta.read(), respuesta.getheader('ETag')
        finally:
            conexion.close()

    def test_get_put_404_estados_y_nada_fuera_de_su_carpeta(self):
        self.assertEqual(self.pedir('PUT', '/a/b/salida.mp4?X-Amz-Signature=f', b'datos'),
                         (200, b'', f'"{hashlib.md5(b"datos").hexdigest()}"'))
        self.assertEqual(pathlib.Path(self.carpeta, 'a', 'b', 'salida.mp4').read_bytes(), b'datos')
        self.assertEqual(self.pedir('GET', '/a/b/salida.mp4?firma')[:2], (200, b'datos'))
        self.assertEqual(self.pedir('GET', '/a/b/no-esta')[0], 404)
        self.cubo.estados['/a/b/salida.mp4'] = [503]
        self.assertEqual([self.pedir('GET', '/a/b/salida.mp4')[0] for _ in range(2)], [503, 200])
        self.assertEqual(self.pedir('GET', '/../fuera')[0], 403)
        self.assertEqual(self.cubo.pedidas[:2], [('PUT', '/a/b/salida.mp4'), ('GET', '/a/b/salida.mp4')])

    def test_el_evento_cumple_el_contrato(self):
        ev = ENSAYO.evento(self.carpeta, lambda ruta: pathlib.Path(ruta).write_bytes(b'png' * 10),
                           lambda ruta: pathlib.Path(ruta).write_bytes(b'wav' * 20))
        self.assertIs(contrato.validar(ev), ev)
        self.assertEqual(ev['controlSha256'], contrato.huella(ev['controlDocument']))
        comandos = ev['controlDocument']['commands']
        self.assertEqual([c['id'] for c in comandos], ['file.newSequence', 'media_import', 'timeline.place',
                                                       'timeline.place', 'file.saveAs', 'file.exportMedia'])
        colocadas = [(c['params']['track'], c['params']['video'], c['params']['audio'], c['params']['duration'])
                     for c in comandos if c['id'] == 'timeline.place']
        self.assertEqual(colocadas, [('V1', True, False, 4 * ENSAYO.TICKS), ('A1', False, True, 4 * ENSAYO.TICKS)])
        self.assertEqual(comandos[0]['params']['fps'], 24.0, 'como el adaptador: numerator / denominator')
        self.assertEqual([(e['expectedBytes'], e['expectedSha256']) for e in ev['inputs']],
                         [(30, hashlib.sha256(b'png' * 10).hexdigest()), (60, hashlib.sha256(b'wav' * 20).hexdigest())])
        self.assertEqual(ev['limites'], ENSAYO.LIMITES)
        self.assertIn('cancelUrl', ev)


@unittest.skipUnless(LINUX_ARM, SOLO_ARM)
class EnsayoEntero(Base):
    def test_ensayo_py_fuera_de_la_imagen_en_la_lambda_simulada(self):
        binario, sha = filmcraft_falso.escribir(self.sim / 'bin-falso')
        motor = self.sim / 'motor'
        motor.mkdir()
        (motor / 'handler.py').write_text(copiar(self.sim, binario, sha).read_text(encoding='utf-8'), encoding='utf-8')
        fuente = (CI / 'ensayo.py').read_text(encoding='utf-8')
        self.assertEqual(fuente.count("WORKDIR = '/opt/uonify/motor'\n"), 1)
        fuente = fuente.replace("WORKDIR = '/opt/uonify/motor'\n", f'WORKDIR = {str(motor)!r}\n')
        hecho = con_filtro(FILTRO_LAMBDA, fuente)
        self.assertEqual(hecho.returncode, 0, hecho.stderr[-2000:])
        self.assertEqual(len(hecho.stdout.splitlines()), 1, 'una sola línea JSON')
        (self.sim / 'ensayo.out').write_text(hecho.stdout, encoding='utf-8')
        (self.sim / 'ensayo.codigo').write_text('0\n', encoding='ascii')
        (self.sim / 'ensayo.err').write_text(hecho.stderr, encoding='utf-8')
        fallos, resumen = COMPROBAR.ensayo(self.sim)
        self.assertEqual(fallos, [], resumen[0])
        datos = json.loads(hecho.stdout)
        self.assertEqual(datos['pedidas'], {'GET entradas': 2, 'GET marcas': datos['ensayo']['marca']['consultas'],
                                            'PUT salidas': 3})
        self.assertFalse([x for x in os.listdir(self.sim) if x.startswith(('cubo-ensayo-', 'craft'))], 'limpio')


if __name__ == '__main__':
    unittest.main()
