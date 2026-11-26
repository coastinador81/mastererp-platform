"""Pruebas de lo que añade la CI para el humo (F2, paso 8), sin docker, red ni AWS.

ci/humo.sh con bash y un docker falso (las banderas parecidas a Lambda, /tmp ejecutable y el perfil seccomp
que niega poner otro filtro), comprobar_imagen.py humo con salidas de ejemplo (también la sonda del hijo, las
credenciales y la línea del resumen cuando no hay recibo), que el Dockerfile, el contexto del build del
workflow y los import del handler hablan de los mismos ficheros del motor (desde I3b, también montaje.py,
contrato.py, transporte.py y tapa.py, que solo importan la biblioteca estándar y entre ellos), y que el humo y el
ensayo de la CI son datos que no frenan la subida a ECR pero quedan en el resumen final del run.
"""
import ast
import json
import re
import sys
import unittest

from test_ci import AQUI, CI, COMPROBAR, FLUJO, Base, falso

MODULOS = ('handler.py', 'exec_guard.py', 'driver.py', 'mp4_check.py', 'sonda.py', 'montaje.py', 'contrato.py',
           'transporte.py', 'tapa.py')
BANDERAS = ('--network none', '--ipc none', '--read-only', '--cap-drop ALL', '--security-opt no-new-privileges',
            '--cpus 2', '--memory 3008m', '--memory-swap 3008m', '--pids-limit 1024',
            '--entrypoint /usr/local/bin/python3')


class Humo(Base):
    def escribir(self, codigo, recibo=None, log=('{"evento": "humo"}',), errores=''):
        datos = {'humo': recibo, 'log': list(log)} if recibo is not None else {'humoError': 'RuntimeError: x'}
        (self.sim / 'humo.codigo').write_text(f'{codigo}\n', encoding='ascii')
        (self.sim / 'humo.out').write_text(json.dumps(datos) + '\n', encoding='utf-8')
        (self.sim / 'humo.err').write_text(errores, encoding='utf-8')

    @staticmethod
    def recibo(**cambios):
        video = {'codec': 'avc1', 'ancho': 1280, 'alto': 720, 'muestras': 96, 'segundos': 4.0}
        sonda = {'tcp': 'errno 101', 'tcp6': 'errno 101', 'dns': 'falla -3', 'dnsCrudo': {'8.8.8.8 udp': 'errno 101'},
                 'dnsResuelve': False, 'ms': 40}
        credenciales = {'prctlDumpable': 'puesto', 'environPadre': 'errno 13', 'environPid1': 'errno 13',
                        'clavesAwsPid1': [], 'aislamientoCredenciales': 'cerrado'}
        return {'ok': True, 'aislamientoRed': 'red-privada', 'fallos': [], 'fases': {'total': 900},
                'mp4': {'ok': True, 'video': video}, 'childNoNetwork': True, 'redHijo': sonda,
                'credenciales': credenciales, **cambios}

    def test_bien(self):
        self.escribir(0, self.recibo())
        fallos, resumen = COMPROBAR.humo(self.sim)
        self.assertEqual(fallos, [])
        self.assertIn('bien; MP4 avc1 1280×720, 96 muestras y 4.0 s', resumen[0])
        self.assertIn("sonda del hijo {'tcp': 'errno 101', 'tcp6': 'errno 101', 'dns': 'falla -3'", resumen[0])
        self.assertTrue(resumen[0].endswith('; credenciales cerrado'), resumen[0])
        self.assertIn('"aislamientoRed": "red-privada"', resumen[1])

    def test_cada_fallo(self):
        abierto = {**self.recibo()['credenciales'], 'environPadre': 'legible',
                   'aislamientoCredenciales': 'abierto (el hijo lee el environ del padre)'}
        casos = {'el humo no salió bien: el MP4 no pasa mp4_check': self.recibo(ok=False, fallos=[
                     'el MP4 no pasa mp4_check: el vídeo es hvc1']),
                 'aislamiento seccomp y se espera red-privada': self.recibo(aislamientoRed='seccomp'),
                 'el hijo del humo tenía red en docker --network none': self.recibo(childNoNetwork=False),
                 'el hijo del humo no tiene las credenciales aisladas': self.recibo(credenciales=abierto),
                 'una sola línea de log': None}
        for texto, recibo in casos.items():
            with self.subTest(texto=texto):
                self.escribir(0, recibo or self.recibo(), log=() if recibo is None else ('{}',))
                fallos, _ = COMPROBAR.humo(self.sim)
                self.assertEqual(len(fallos), 1, fallos)
                self.assertIn(texto, fallos[0])
        self.escribir(0, self.recibo(credenciales=None))
        self.assertIn('el hijo del humo no tiene las credenciales aisladas: {}', COMPROBAR.humo(self.sim)[0])

    def test_sin_recibo_tambien_deja_su_linea_en_el_resumen(self):
        self.escribir(1)
        fallos, resumen = COMPROBAR.humo(self.sim)
        self.assertEqual(fallos, ['ci/en_imagen.py humo salió con 1 sin su recibo: RuntimeError: x'])
        self.assertEqual(resumen, ['- Humo en la imagen: MAL, sin recibo (código 1): `RuntimeError: x`'])
        for nombre in ('humo.out', 'humo.codigo'):  # docker no llegó a arrancar (125) o no quedó nada
            (self.sim / nombre).unlink()
        (self.sim / 'humo.err').write_text('docker: Error response from daemon: OCI runtime create failed\n',
                                           encoding='utf-8')
        fallos, resumen = COMPROBAR.humo(self.sim)
        self.assertEqual(resumen, ['- Humo en la imagen: MAL, sin recibo (código None): `docker: Error response from '
                                   'daemon: OCI runtime create failed`'])
        self.assertEqual(len(fallos), 1)

    def test_humo_sh_con_docker_falso(self):
        self.escribir(0, self.recibo())
        falso(self.bin, 'docker', 'cat > "$SIM/stdin.py"; '
                                  'cp "$(echo "$*" | sed -n \'s/.*seccomp=\\([^ ]*\\).*/\\1/p\')" "$SIM/perfil.json"; '
                                  'cat "$SIM/humo.out"')
        hecho = self.bash('humo.sh', 'sha256:' + 'a' * 64, str(self.sim / 'ficha'))
        self.assertEqual(hecho.returncode, 0, hecho.stdout + hecho.stderr)
        self.assertIn('- Humo en la imagen (docker como Lambda', hecho.stdout)
        llamada = self.llamadas()
        self.assertEqual(len(llamada), 1)
        for bandera in BANDERAS:
            self.assertIn(bandera, llamada[0])
        self.assertTrue(llamada[0].startswith('docker run --rm -i '), llamada[0])
        self.assertTrue(llamada[0].endswith(f'sha256:{"a" * 64} -I -B - humo'), llamada[0])
        self.assertIn('--tmpfs /tmp:rw,exec,nosuid,nodev,mode=1777,size=1g', llamada[0], '/tmp ejecutable, como Lambda')
        self.assertEqual((self.sim / 'stdin.py').read_bytes(), (CI / 'en_imagen.py').read_bytes())
        perfil = json.loads((self.sim / 'perfil.json').read_text(encoding='utf-8'))
        self.assertEqual(perfil['defaultAction'], 'SCMP_ACT_ALLOW')
        reglas = {x['names'][0]: x for x in perfil['syscalls']}
        self.assertEqual(set(reglas), {'seccomp', 'prctl'})
        self.assertEqual({x['errnoRet'] for x in reglas.values()}, {1}, 'EPERM, como Lambda')
        self.assertEqual(reglas['prctl']['args'], [{'index': 0, 'value': 22, 'op': 'SCMP_CMP_EQ'}])
        self.assertEqual((self.sim / 'ficha' / 'humo.codigo').read_text(encoding='ascii'), '0\n')

    def test_humo_sh_si_el_humo_falla(self):
        self.escribir(0, self.recibo(ok=False, fallos=['ErrorMcp: media_import: …']))
        falso(self.bin, 'docker', 'cat > /dev/null; cat "$SIM/humo.out"; exit 1')
        hecho = self.bash('humo.sh', 'sha256:' + 'a' * 64, str(self.sim / 'ficha'))
        self.assertEqual(hecho.returncode, 1)
        self.assertIn('::error::ci/en_imagen.py humo salió con 1', hecho.stderr)


class Coherencia(unittest.TestCase):
    def test_los_ficheros_del_motor(self):
        receta = (AQUI / 'Dockerfile').read_text(encoding='utf-8')
        self.assertIn(f'COPY {" ".join(MODULOS)} ./\n', receta)
        flujo = FLUJO.read_text(encoding='utf-8')
        archivo = re.search(r'archive --format=tar "HEAD:\$MOTOR" (.*?) \| tar -x', flujo, re.S).group(1)
        ficheros = archivo.replace('\\\n', ' ').split()
        self.assertEqual(sorted(ficheros), sorted(['Dockerfile', 'NOTICE', 'descargar_filmcraft.py', 'requirements.txt',
                                                   *MODULOS]))
        self.assertIn(f'-eq {len(ficheros)} ]', flujo)
        self.assertEqual(len(ficheros), 13, 'el Dockerfile y los 12 ficheros que copia')
        fuente = (AQUI / 'handler.py').read_text(encoding='utf-8')
        self.assertEqual(re.findall(r'^import (driver|exec_guard|montaje|mp4_check|sonda)$', fuente, re.M),
                         ['driver', 'exec_guard', 'montaje', 'mp4_check', 'sonda'])
        self.assertEqual(re.findall(r'^from (\w+) import (\w+)$', fuente, re.M), [('tapa', 'tapar')])
        self.assertIn('bash "$MOTOR/ci/humo.sh" "$IMAGEN" "$RUNNER_TEMP/ficha/humo"', flujo)
        self.assertIn('options: [ping, humo, configurar, caso]', flujo)
        pasos = flujo.split('\n      - name: ')
        for script, ident in (('humo.sh', 'humo'), ('ensayo.sh', 'ensayo')):
            paso = [x for x in pasos if f'ci/{script}' in x]
            self.assertEqual(len(paso), 1, script)
            self.assertIn('\n        continue-on-error: true\n', paso[0], f'{ident}: un dato que no frena ECR')
            self.assertIn(f'\n        id: {ident}\n', paso[0])
            self.assertIn(f'bash "$MOTOR/ci/{script}" "$IMAGEN" "$RUNNER_TEMP/ficha/{ident}"', paso[0])
        self.assertEqual(flujo.count('\n        continue-on-error:'), 2, 'ningún otro paso deja pasar un fallo')
        resumen = [x for x in pasos if x.startswith('Resumen (ECR, humo, ensayo y ficha)')]
        self.assertEqual(len(resumen), 1, 'el resumen final del job imagen')
        self.assertIn('\n          HUMO: ${{ steps.humo.outcome }}\n', resumen[0])
        self.assertIn('\n          ENSAYO: ${{ steps.ensayo.outcome }}\n', resumen[0])
        self.assertIn('echo "- Humo de docker (dato que no frena ECR): ${HUMO:-sin correr}', resumen[0])
        self.assertIn('echo "- Ensayo del evento «montaje» en docker (dato que no frena ECR): ${ENSAYO:-sin correr}"',
                      resumen[0])

    def test_los_modulos_de_la_imagen_solo_importan_la_biblioteca_estandar_y_entre_ellos(self):
        propios = {x[:-3] for x in MODULOS}
        for modulo in MODULOS:
            arbol = ast.parse((AQUI / modulo).read_text(encoding='utf-8'))
            nombres = {a.name.split('.')[0] for n in ast.walk(arbol) if isinstance(n, ast.Import) for a in n.names}
            nombres |= {n.module.split('.')[0] for n in ast.walk(arbol) if isinstance(n, ast.ImportFrom)}
            with self.subTest(modulo=modulo):
                self.assertEqual(nombres - propios - set(sys.stdlib_module_names), set())
                self.assertNotIn('handler', nombres, 'nadie importa el handler: sin import circular')


if __name__ == '__main__':
    unittest.main()
