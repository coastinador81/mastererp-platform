"""Pruebas de ci/ del motor (jobs pruebas e imagen de uonify-montaje-medida.yml), sin docker, red ni AWS.

comprobar_imagen.py y binario.py se prueban con salidas de ejemplo de docker, readelf y objdump (formato de las
binutils de GNU, como en el runner) y con readelf y objdump falsos en el PATH; en_imagen.py, fuera de la
imagen, con awslambdaric y el handler simulados; arranque.sh y subir_ecr.sh, con bash y un docker y un aws
falsos (PATH sin ~/.local/bin); reglas.py, sobre el workflow real y sobre copias rotas.
"""
import contextlib
import hashlib
import importlib.util
import io
import json
import os
import pathlib
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

AQUI = pathlib.Path(__file__).resolve().parent.parent
CI = AQUI / 'ci'
FLUJO = AQUI.parents[5] / '.github' / 'workflows' / 'uonify-montaje-medida.yml'  # desde la raíz del repo
SHA = 'fbcc344b985c4330c63f2e967e2e3c7be160c13b68c3dfd0861932e9949559aa'
VERSION = 'filmcraft-cli 0.9.0'
SISTEMA = '/bin:/usr/bin'  # para cat y compañía; los falsos van delante y nunca está ~/.local/bin


def cargar(nombre):
    spec = importlib.util.spec_from_file_location(f'ci_{nombre}', CI / f'{nombre}.py')
    modulo = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(modulo)
    return modulo


COMPROBAR, BINARIO, REGLAS = cargar('comprobar_imagen'), cargar('binario'), cargar('reglas')
LD_DEBUG = '\n'.join(f'        17:\t{x}' for x in (
    'find library=libgcc_s.so.1 [0]; searching', ' search cache=/etc/ld.so.cache',
    '  trying file=/lib/aarch64-linux-gnu/libgcc_s.so.1', '', 'find library=libc.so.6 [0]; searching',
    'calling init: /lib/ld-linux-aarch64.so.1', 'calling init: /lib/aarch64-linux-gnu/libc.so.6',
    'calling init: /lib/aarch64-linux-gnu/libgcc_s.so.1', 'initialize program: /opt/filmcraft/bin/filmcraft-cli'))
READELF = '\n'.join((
    'Dynamic section at offset 0x3a6f760 contains 33 entries:', '  Tag        Type                         Name/Value',
    ' 0x0000000000000001 (NEEDED)             Shared library: [libgcc_s.so.1]',
    ' 0x0000000000000001 (NEEDED)             Shared library: [libm.so.6]',
    ' 0x0000000000000001 (NEEDED)             Shared library: [libc.so.6]',
    ' 0x000000000000001e (FLAGS)              BIND_NOW', ' 0x000000006ffffffb (FLAGS_1)            Flags: NOW PIE'))
OBJDUMP_T = '\n'.join((
    'DYNAMIC SYMBOL TABLE:', '0000000000000000      DF *UND*\t0000000000000000 (GLIBC_2.17) getauxval',
    '0000000000000000      DF *UND*\t0000000000000000 (GLIBC_2.34) pthread_create',
    '0000000000000000      DF *UND*\t0000000000000000 (GLIBC_2.25) getrandom',
    '0000000000000000  w   D  *UND*\t0000000000000000  Base        __gmon_start__',
    '0000000000000000      DO *UND*\t0000000000000000 (GLIBC_PRIVATE) _rtld_global_ro'))
OBJDUMP_D = '\n'.join((
    'filmcraft-cli:     file format elf64-littleaarch64', '', 'Disassembly of section .text:', '',
    '0000000000401000 <.text>:', '  401000:\tpaciasp', '  401004:\tstp\tx29, x30, [sp, #-16]!',
    '  401008:\tbl\t4012a0 <memcpy@plt>', '  40100c:\tmov\tw0, #0x1                   \t// #1',
    '  401010:\tprfm\tpldl1keep, [x0]', '  401014:\tmrs\tx0, id_aa64pfr1_el1', '  401018:\tbfi\tw0, w1, #3, #2',
    '  40101c:\tbfxil\tx0, x1, #0, #8', '  401020:\tld1d\t{z0.d}, p0/z, [x0]', '  401024:\tptrue\tp0.b',
    '  401028:\trdvl\tx0, #1', '  40102c:\tfmla\tz0.s, p0/m, z1.s, z2.s', '  401030:\twhilelo\tp1.s, xzr, x8',
    '  401034:\tsmmla\tv0.4s, v1.16b, v2.16b', '  401038:\tbfdot\tv0.2s, v1.4h, v2.4h', '  40103c:\tbfcvt\th0, s0',
    '  401040:\t.inst\t0x00000000 ; undefined', '\t...', '  401044:\tret'))


def falso(carpeta, nombre, cuerpo):
    """Programa falso en carpeta (sh): registra la llamada en $SIM/llamadas y hace lo que diga cuerpo."""
    ruta = pathlib.Path(carpeta) / nombre
    ruta.write_text(f'#!/bin/sh\necho "{nombre} $*" >> "$SIM/llamadas"\n{cuerpo}\n', encoding='utf-8')
    ruta.chmod(0o755)
    return ruta


class Base(unittest.TestCase):
    def setUp(self):
        self.sim = pathlib.Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.sim, True)
        self.bin = self.sim / 'bin'
        self.bin.mkdir()
        (self.bin / 'python3').write_text(f'#!/bin/sh\nexec "{sys.executable}" "$@"\n', encoding='utf-8')
        (self.bin / 'python3').chmod(0o755)

    def llamadas(self):
        ruta = self.sim / 'llamadas'
        return ruta.read_text(encoding='utf-8').splitlines() if ruta.exists() else []

    def bash(self, script, *argumentos, entorno=None):
        todo = {'PATH': f'{self.bin}:{SISTEMA}', 'SIM': str(self.sim), 'HOME': str(self.sim), **(entorno or {})}
        return subprocess.run(['bash', str(CI / script), *argumentos], env=todo, capture_output=True, text=True,
                              timeout=60)


class Manifiesto(unittest.TestCase):
    def datos(self, capas=3, **cambios):
        m = {'schemaVersion': 2, 'mediaType': 'application/vnd.oci.image.manifest.v1+json',
             'config': {'digest': 'sha256:' + '1' * 64}, 'layers': [{'size': 1_000_000}] * capas}
        arranque = {'Entrypoint': ['/usr/local/bin/python3', '-m', 'awslambdaric'], 'Cmd': ['handler.manejar'],
                    'User': '10001:10001', 'WorkingDir': '/opt/uonify/motor'}
        c = {'os': 'linux', 'architecture': 'arm64', 'config': arranque}
        m.update(cambios.pop('m', {}))
        c.update(cambios.pop('c', {}))
        crudo = json.dumps(m).encode()
        return 'sha256:' + hashlib.sha256(crudo).hexdigest(), crudo, c

    def comprobar(self, imagen, crudo, c):
        with tempfile.TemporaryDirectory() as carpeta:
            (pathlib.Path(carpeta) / 'm.json').write_bytes(crudo)
            (pathlib.Path(carpeta) / 'c.json').write_text(json.dumps(c), encoding='utf-8')
            return COMPROBAR.manifiesto(imagen, f'{carpeta}/m.json', f'{carpeta}/c.json')

    def test_bien(self):
        fallos, resumen = self.comprobar(*self.datos())
        self.assertEqual(fallos, [])
        self.assertIn('linux/arm64, 3 capas, 3.0 MB comprimidos', resumen[0])

    def test_cada_fallo(self):
        imagen, crudo, c = self.datos()
        casos = {'el Id no es el sha256 del manifiesto': ('sha256:' + '0' * 64, crudo, c),
                 'no es un manifiesto de una sola arquitectura': self.datos(m={'manifests': []}),
                 'no es linux/arm64': self.datos(c={'architecture': 'amd64'}),
                 'Lambda pide menos de 25400': self.datos(capas=1400),
                 'la config de arranque no es la del Dockerfile': self.datos(c={'config': {'Cmd': ['otro.f']}})}
        for texto, datos in casos.items():
            with self.subTest(texto=texto):
                fallos, _ = self.comprobar(*datos)
                self.assertEqual(len(fallos), 1, fallos)
                self.assertIn(texto, fallos[0])


class Arranque(Base):
    def escribir(self, nombre, codigo, salida='', errores=''):
        (self.sim / f'{nombre}.codigo').write_text(f'{codigo}\n', encoding='ascii')
        (self.sim / f'{nombre}.out').write_text(salida, encoding='utf-8')
        (self.sim / f'{nombre}.err').write_text(errores, encoding='utf-8')

    def preparar(self, **cambios):
        ping = {'ok': True, 'binarySha256': SHA, 'binaryShaMatches': True, 'filmcraftVersion': VERSION,
                'filmcraftExit': 0, 'childNoNetwork': True, 'aislamientoRed': 'seccomp', 'uid': 10001,
                **cambios.pop('ping', {})}
        datos = {'awslambdaric': '2.0.12', 'runtimeClient': True, 'ping': ping, 'log': ['{"evento": "ping"}'],
                 'work': {'enlace': True, 'destino': '/tmp/craft/work', 'uid': 0}, **cambios}
        self.escribir('version', 0, VERSION + '\n')
        self.escribir('ayuda', 0, 'Usage: filmcraft-cli <COMMAND>\n\nCommands:\n')
        self.escribir('ld_debug', 0, VERSION + '\n', LD_DEBUG)
        self.escribir('en_imagen', 0, json.dumps(datos) + '\n')

    def test_bien(self):
        self.preparar()
        fallos, resumen = COMPROBAR.arranque(self.sim)
        self.assertEqual(fallos, [])
        texto = '\n'.join(resumen)
        self.assertIn(f'`{VERSION}`', texto)
        self.assertIn('busca `libgcc_s.so.1`, `libc.so.6`; inicializa `/lib/ld-linux-aarch64.so.1`', texto)
        self.assertIn('runtime_client nativo: sí', texto)

    def test_cada_fallo(self):
        casos = {'awslambdaric no es 2.0.12': {'runtimeClient': False},
                 '/work no es un enlace de root': {'work': {'error': 'FileNotFoundError'}},
                 'el ping no salió bien': {'ping': {'ok': False}},
                 'el hijo no se lanzó sin red': {'ping': {'childNoNetwork': False}},
                 'el hijo no tuvo el filtro seccomp': {'ping': {'aislamientoRed': 'red-privada'}},
                 'misma versión': {'ping': {'filmcraftVersion': 'otra'}},
                 'usuario de la imagen': {'ping': {'uid': 0}},
                 'una sola línea de log': {'log': []}}
        for texto, cambios in casos.items():
            with self.subTest(texto=texto):
                self.preparar(**cambios)
                fallos, _ = COMPROBAR.arranque(self.sim)
                self.assertEqual(len(fallos), 1, fallos)
                self.assertIn(texto, fallos[0])

    def test_fallos_de_los_runs(self):
        casos = (('version', (1, '', 'error'), '--version salió con 1'),
                 ('ayuda', (132, '', ''), '132 es SIGILL'),
                 ('ld_debug', (0, VERSION, 'sin nada del cargador'), 'LD_DEBUG=libs'),
                 ('ld_debug', (127, '', LD_DEBUG + '\nerror while loading shared libraries: x'), 'LD_DEBUG=libs'),
                 ('en_imagen', (1, '', 'Traceback'), 'ci/en_imagen.py salió con 1'))
        for nombre, run, texto in casos:
            with self.subTest(nombre=nombre, texto=texto):
                self.preparar()
                self.escribir(nombre, *run)
                fallos, _ = COMPROBAR.arranque(self.sim)
                self.assertTrue(fallos and texto in fallos[0], fallos)
        self.preparar()
        self.escribir('ayuda', 2, '', 'error: unexpected argument')
        self.assertEqual(COMPROBAR.arranque(self.sim)[0], [], 'un --help que sale con 2 no es un fallo')

    def test_arranque_sh_con_docker_falso(self):
        self.preparar()
        datos = (self.sim / 'en_imagen.out').read_text(encoding='utf-8')
        (self.sim / 'datos.json').write_text(datos, encoding='utf-8')
        (self.sim / 'ld.txt').write_text(LD_DEBUG + '\n', encoding='utf-8')
        falso(self.bin, 'docker', 'case "$*" in\n'
              f'  *LD_DEBUG=libs*) echo "{VERSION}"; cat "$SIM/ld.txt" >&2 ;;\n'
              f'  *filmcraft-cli*--version) echo "{VERSION}" ;;\n'
              '  *filmcraft-cli*--help) echo "Usage: filmcraft-cli <COMMAND>" ;;\n'
              '  *"-I -B -") cat > "$SIM/stdin.py"; cat "$SIM/datos.json" ;;\n'
              '  *) echo "no simulado" >&2; exit 125 ;;\nesac')
        hecho = self.bash('arranque.sh', 'sha256:' + 'a' * 64, str(self.sim / 'ficha'))
        self.assertEqual(hecho.returncode, 0, hecho.stderr)
        self.assertIn(f'- filmcraft-cli --version (docker --network none): `{VERSION}`', hecho.stdout)
        self.assertEqual((self.sim / 'stdin.py').read_bytes(), (CI / 'en_imagen.py').read_bytes())
        llamadas = self.llamadas()
        self.assertEqual(len(llamadas), 4)
        for llamada in llamadas:
            self.assertTrue(llamada.startswith('docker run --rm --network none --read-only --tmpfs /tmp:'), llamada)
            self.assertIn('--cap-drop ALL --security-opt no-new-privileges', llamada)
        self.assertEqual(sorted(p.name for p in (self.sim / 'ficha').iterdir() if p.suffix == '.codigo'),
                         ['ayuda.codigo', 'en_imagen.codigo', 'ld_debug.codigo', 'version.codigo'])


class Inventario(unittest.TestCase):
    def comprobar(self, dpkg, pip):
        with tempfile.TemporaryDirectory() as carpeta:
            (pathlib.Path(carpeta) / 'dpkg.txt').write_text(dpkg, encoding='utf-8')
            (pathlib.Path(carpeta) / 'pip.txt').write_text(pip, encoding='utf-8')
            return COMPROBAR.inventario(f'{carpeta}/dpkg.txt', f'{carpeta}/pip.txt')

    def test_inventario(self):
        dpkg, pip = 'base-files\t13.8\nlibc6:arm64\t2.41-12\n', 'awslambdaric==2.0.12\nsimplejson==3.20.2\npip==25.2\n'
        fallos, resumen = self.comprobar(dpkg, pip)
        self.assertEqual(fallos, [])
        self.assertIn('2 paquetes de Debian (libc6 2.41-12) y 3 de pip', resumen[0])
        self.assertIn('pip list no tiene simplejson==3.20.2', self.comprobar(dpkg, 'awslambdaric==2.0.12\n')[0][0])
        self.assertIn('dpkg-query -W', self.comprobar('sin tabulador\n', pip)[0][0])

    def test_argumentos_que_no_valen(self):
        with contextlib.redirect_stderr(io.StringIO()):
            for argv in ([], ['x'], ['manifiesto', 'a'], ['arranque'], ['inventario', 'a']):
                self.assertEqual(COMPROBAR.main(['comprobar_imagen.py', *argv]), 2, argv)


class Binario(Base):
    def test_clases(self):
        casos = {('ld1d', '{z0.d}, p0/z, [x0]'): 'sve', ('rdvl', 'x0, #1'): 'sve', ('ptrue', 'p0.b'): 'sve',
                 ('cntd', 'x1'): 'sve', ('smmla', 'v0.4s, v1.16b, v2.16b'): 'i8mm',
                 ('usdot', 'z0.s, z1.b, z2.b'): 'i8mm',
                 ('bfdot', 'v0.2s, v1.4h, v2.4h'): 'bf16', ('bfcvt', 'h0, s0'): 'bf16', ('bfi', 'w0, w1, #3, #2'): None,
                 ('bfxil', 'x0, x1, #0, #8'): None, ('bfc', 'w0, #1, #2'): None, ('bfm', 'x0, x1, #1, #2'): None,
                 ('prfm', 'pldl1keep, [x0]'): None, ('mrs', 'x0, id_aa64pfr1_el1'): None,
                 ('bl', '4012a0 <z0.p1>'): None, ('mov', 'w0, #0x1 // p0 z1'): None, ('cnt', 'v0.8b, v1.8b'): None}
        for (mnemonico, operandos), esperada in casos.items():
            with self.subTest(mnemonico=mnemonico, operandos=operandos):
                self.assertEqual(BINARIO.clase(mnemonico, operandos), esperada)

    def test_contar_y_dinamica(self):
        cuentas, ejemplos = BINARIO.contar(OBJDUMP_D.split('\n'))
        self.assertEqual(cuentas, {'total': 17, 'inst': 1, 'sve': 5, 'i8mm': 1, 'bf16': 2})
        self.assertEqual(ejemplos['sve'],
                         ['401020: ld1d {z0.d}, p0/z, [x0]', '401024: ptrue p0.b', '401028: rdvl x0, #1'])
        dinamica = BINARIO.dinamica(READELF, OBJDUMP_T)
        self.assertEqual(dinamica, {'needed': ['libgcc_s.so.1', 'libm.so.6', 'libc.so.6'], 'rpath': [],
                                    'banderas': ['FLAGS BIND_NOW', 'FLAGS_1 NOW PIE'],
                                    'glibc': ['2.17', '2.25', '2.34'], 'glibcMax': '2.34', 'getauxval': True})

    def herramientas(self, desensamblado=OBJDUMP_D):
        for nombre, texto in (('readelf', READELF), ('objdump-T', OBJDUMP_T), ('objdump-d', desensamblado)):
            (self.sim / f'{nombre}.txt').write_text(texto + '\n', encoding='utf-8')
        falso(self.bin, 'readelf', 'cat "$SIM/readelf.txt"')
        falso(self.bin, 'objdump', 'case "$1" in\n  --version) echo "GNU objdump (GNU Binutils for Ubuntu) 2.42" ;;\n'
              '  -T) cat "$SIM/objdump-T.txt" ;;\n  -d) cat "$SIM/objdump-d.txt" ;;\n  *) exit 2 ;;\nesac')
        binario = self.sim / 'filmcraft-cli'
        binario.write_bytes(b'\x7fELF falso /proc/self/auxv')
        return binario, hashlib.sha256(binario.read_bytes()).hexdigest()

    def correr(self, binario, esperado, ruta=None):
        errores, salida = io.StringIO(), io.StringIO()
        with mock.patch.dict(os.environ, {'PATH': ruta or f'{self.bin}:{SISTEMA}', 'SIM': str(self.sim)}), \
                contextlib.redirect_stderr(errores), contextlib.redirect_stdout(salida):
            codigo = BINARIO.main(['binario.py', str(binario), str(self.sim / 'ficha')], esperado)
        return codigo, salida.getvalue(), errores.getvalue()

    def test_binario_con_herramientas_falsas(self):
        binario, sha = self.herramientas()
        codigo, salida, errores = self.correr(binario, sha)
        self.assertEqual(codigo, 0, errores)
        informe = json.loads((self.sim / 'ficha' / 'binario.json').read_text(encoding='utf-8'))
        self.assertEqual((informe['glibcMax'], informe['getauxval'], informe['procSelfAuxv'], informe['procCpuinfo']),
                         ('2.34', True, True, False))
        self.assertEqual(informe['instrucciones']['sve'], 5)
        self.assertIn('GLIBC_ más alto `2.34`', salida)
        self.assertIn('getauxval (HWCAP) sí, /proc/self/auxv sí, /proc/cpuinfo no', salida)
        self.assertIn('::warning::filmcraft-cli lleva 8 instrucciones SVE, i8mm o bf16', errores)
        self.assertEqual(sorted(p.name for p in (self.sim / 'ficha').iterdir()),
                         ['binario.json', 'objdump-T.txt', 'objdump-d.err', 'objdump-version.txt', 'readelf-d.txt'])

    def test_fallos(self):
        binario, sha = self.herramientas()
        codigo, _, errores = self.correr(binario, '0' * 64)
        self.assertEqual(codigo, 1)
        self.assertIn('la decisión 4 fija 000', errores)
        vacio = self.sim / 'vacio'
        vacio.mkdir()
        codigo, _, errores = self.correr(binario, sha, ruta=str(vacio))
        self.assertEqual(codigo, 1)
        self.assertIn('falta readelf y objdump en el runner (binutils)', errores)
        binario, sha = self.herramientas(desensamblado='otro formato\n  sin instrucciones')
        codigo, _, errores = self.correr(binario, sha)
        self.assertEqual(codigo, 1)
        self.assertIn('no dieron instrucciones: formato de salida inesperado', errores)

    def test_huella_fijada(self):
        self.assertEqual(BINARIO.huella_fijada(), SHA)


class EnImagen(Base):
    def preparar(self, runtime_client=True, handler='return {"ok": True, "evento": evento["evento"]}', argumentos=()):
        stubs, workdir = self.sim / 'stubs', self.sim / 'motor'
        (stubs / 'awslambdaric').mkdir(parents=True)
        workdir.mkdir()
        if runtime_client:
            (stubs / 'runtime_client.py').write_text('def initialize_client(agente):\n    pass\n', encoding='utf-8')
        (stubs / 'awslambdaric' / '__init__.py').write_text("__version__ = '2.0.12'\n", encoding='utf-8')
        (stubs / 'awslambdaric' / 'bootstrap.py').write_text('from . import lambda_runtime_client\n', encoding='utf-8')
        (stubs / 'awslambdaric' / 'lambda_runtime_client.py').write_text(
            'try:\n    import runtime_client\n    runtime_client.initialize_client("x")\n'
            'except ImportError:\n    runtime_client = None\n', encoding='utf-8')
        (workdir / 'handler.py').write_text('import json\ndef manejar(evento, contexto):\n'
                                            f'    print(json.dumps({{"evento": "ping"}}))\n    {handler}\n',
                                            encoding='utf-8')
        fuente = (CI / 'en_imagen.py').read_text(encoding='utf-8')
        self.assertEqual(fuente.count("WORKDIR = '/opt/uonify/motor'\n"), 1)
        fuente = fuente.replace("WORKDIR = '/opt/uonify/motor'\n", f'WORKDIR = {str(workdir)!r}\n')
        programa = f'import sys\nsys.path.insert(0, {str(stubs)!r})\n' + fuente
        hecho = subprocess.run([sys.executable, '-I', '-B', '-', *argumentos], input=programa, capture_output=True,
                               text=True, timeout=60)
        self.assertEqual(hecho.returncode, 0, hecho.stderr)
        self.assertEqual(len(hecho.stdout.splitlines()), 1, 'una sola línea JSON')
        return json.loads(hecho.stdout)

    def test_en_imagen(self):
        datos = self.preparar()
        self.assertEqual((datos['awslambdaric'], datos['runtimeClient']), ('2.0.12', True))
        self.assertEqual((datos['ping'], datos['log']), ({'ok': True, 'evento': 'ping'}, ['{"evento": "ping"}']))
        self.assertIn('work', datos)

    def test_en_imagen_con_el_evento_humo(self):  # como lo lanza ci/humo.sh
        datos = self.preparar(argumentos=('humo',))
        self.assertEqual(datos['humo'], {'ok': True, 'evento': 'humo'})
        self.assertNotIn('ping', datos)

    def test_sin_runtime_client_y_handler_que_falla(self):
        datos = self.preparar(runtime_client=False, handler='raise RuntimeError("HUELLA DISTINTA")')
        self.assertIn('runtime_client', datos['awslambdaricError'])
        self.assertNotIn('runtimeClient', datos)
        self.assertEqual(datos['pingError'], 'RuntimeError: HUELLA DISTINTA')


class SubirEcr(Base):
    IMAGEN, GIT = 'sha256:' + 'ab' * 32, 'c' * 40

    def correr(self, ya=None, empuja=None, arn='arn:aws:sts::277352717693:assumed-role/uonify-dev-gha-montaje/s'):
        for nombre in ('llamadas', 'subida', 'salida', 'resumen'):  # cada run empieza con ECR vacío
            (self.sim / nombre).unlink(missing_ok=True)
        if ya:
            (self.sim / 'subida').write_text(ya + '\n', encoding='utf-8')
        falso(self.bin, 'aws', 'case "$1 $2" in\n  "sts get-caller-identity") echo "$FALSO_ARN" ;;\n'
              '  "ecr describe-images") [ -f "$SIM/subida" ] && cat "$SIM/subida" \\\n'
              '    || { echo "ImageNotFound" >&2; exit 254; } ;;\n'
              '  "ecr get-login-password") echo "clave-falsa" ;;\n  *) exit 2 ;;\nesac')
        falso(self.bin, 'docker', 'case "$1" in\n  login) cat > /dev/null ;;\n  tag|logout) : ;;\n'
              '  push) echo "$FALSO_PUSH" > "$SIM/subida" ;;\n  *) exit 2 ;;\nesac')
        salida, resumen = self.sim / 'salida', self.sim / 'resumen'
        entorno = {'IMAGEN': self.IMAGEN, 'GITHUB_SHA': self.GIT, 'REG': '277352717693.dkr.ecr.eu-west-1.amazonaws.com',
                   'REPO': 'uonify-dev-montaje/motor', 'GITHUB_OUTPUT': str(salida),
                   'GITHUB_STEP_SUMMARY': str(resumen), 'FALSO_ARN': arn, 'FALSO_PUSH': empuja or self.IMAGEN}
        hecho = self.bash('subir_ecr.sh', entorno=entorno)
        leer = lambda ruta: ruta.read_text(encoding='utf-8') if ruta.exists() else ''  # noqa: E731
        return hecho, leer(salida), leer(resumen), [x.split(' ')[:2] for x in self.llamadas()]

    def test_etiqueta_nueva(self):
        hecho, salida, resumen, llamadas = self.correr()
        self.assertEqual(hecho.returncode, 0, hecho.stdout + hecho.stderr)
        self.assertEqual(salida, f'digest={self.IMAGEN}\n')
        self.assertIn(f'`uonify-dev-montaje/motor:git-{self.GIT}` = `{self.IMAGEN}`', resumen)
        self.assertIn(['docker', 'push'], llamadas)
        self.assertEqual(llamadas[-1], ['docker', 'logout'])

    def test_etiqueta_que_ya_estaba(self):
        otro = 'sha256:' + 'cd' * 32
        hecho, salida, _, llamadas = self.correr(ya=otro)
        self.assertEqual(hecho.returncode, 0)
        self.assertEqual(salida, f'digest={otro}\n')
        self.assertIn('ya estaba', hecho.stdout)
        self.assertNotIn(['docker', 'push'], llamadas)

    def test_digest_distinto_e_identidad_inesperada(self):
        hecho, salida, _, _ = self.correr(empuja='sha256:' + 'ef' * 32)
        self.assertEqual((hecho.returncode, salida), (1, ''))
        self.assertIn('::error::ECR da', hecho.stdout)
        hecho, _, _, llamadas = self.correr(arn='arn:aws:sts::277352717693:assumed-role/otro-rol/s')
        self.assertEqual(hecho.returncode, 1)
        self.assertEqual(llamadas, [['aws', 'sts']])


class Reglas(unittest.TestCase):
    def setUp(self):
        self.c = REGLAS.cargar_comprobaciones(AQUI.parents[1] / 'ci')

    def revisar(self, texto):
        with tempfile.TemporaryDirectory() as carpeta:
            flujo = pathlib.Path(carpeta) / FLUJO.name
            flujo.write_text(texto, encoding='utf-8')
            return REGLAS.revisar(self.c, AQUI, flujo)

    def test_workflow_real(self):
        fallos, admitidas = REGLAS.revisar(self.c, AQUI, FLUJO)
        self.assertEqual(fallos, [])
        self.assertEqual(len(admitidas), 3, admitidas)

    def test_copias_rotas(self):
        texto = FLUJO.read_text(encoding='utf-8')
        roto = {'id-token': texto.replace('    permissions:\n      contents: read\n',
                                          '    permissions:\n      contents: read\n      id-token: write\n', 1),
                'expresión dentro de run': texto.replace('run: bash "$MOTOR/ci/subir_ecr.sh"',
                                                         'run: echo "$' + '{{ github.sha }}"'),
                'Permisos globales o disparador': texto.replace('- name: Imagen base por digest (3 intentos)',
                                                                '- name: Imagen base (workflow_run)'),
                'líneas; el máximo es 500': texto + '#\n' * 120}
        for mensaje, malo in roto.items():
            with self.subTest(mensaje=mensaje):
                self.assertNotEqual(malo, texto)
                fallos, _ = self.revisar(malo)
                self.assertTrue(any(mensaje in x for x in fallos), fallos)


if __name__ == '__main__':
    unittest.main()
