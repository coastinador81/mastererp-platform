#!/usr/bin/env python3
"""Pruebas de los scripts de ci/ con datos sintéticos (paso F1.5a del plan F1).

Uso: python3 -I probar.py   (lo lanza el job comprobaciones; también corre en un Mac con python3 y git)
Monta en una carpeta temporal repos de git, tarballs del puente, tars de «docker export», manifiestos y
configs de imagen, un servidor HTTP falso y un aws y un docker falsos (para subir_ecr.sh), y exige a cada
script un resultado exacto: que pase, o que pare con su código y su mensaje. No usa red, docker ni el repo
real. Lo que parece un secreto se monta al vuelo, para que el escaneo del propio cambio no lo vea. Los casos
de comprobaciones.py están en probar_comprobaciones.py, que se carga desde aquí.
"""
import base64
import gzip
import hashlib
import http.server
import importlib.util
import io
import json
import os
import subprocess
import sys
import tarfile
import tempfile
import threading
import types
from pathlib import Path

CI = Path(__file__).resolve().parent
B0 = 'backend/modules/0-uonify/0.2-app'
WORKFLOW = '.github/workflows/uonify-backend-ci.yml'
# Sin el evento real del run: en la CI, GITHUB_EVENT_PATH apunta al PR de verdad.
ENTORNO = dict(os.environ, GIT_CONFIG_GLOBAL=os.devnull, GIT_CONFIG_SYSTEM=os.devnull, GIT_AUTHOR_NAME='prueba',
               GIT_AUTHOR_EMAIL='prueba@example.invalid', GIT_COMMITTER_NAME='prueba',
               GIT_COMMITTER_EMAIL='prueba@example.invalid', GITHUB_EVENT_NAME='', GITHUB_EVENT_PATH='')
resultados = []


def ejecutar(script, *args, cwd=None, entrada=None, entorno=None):
    proceso = subprocess.run((sys.executable, '-I', str(CI / script), *map(str, args)), cwd=cwd, input=entrada,
                             stdout=subprocess.PIPE, stderr=subprocess.STDOUT, env=entorno or ENTORNO)
    return proceso.returncode, proceso.stdout.decode('utf-8', 'replace')


def caso(nombre, codigo_esperado, texto_esperado, resultado):
    codigo, salida = resultado
    bien = codigo == codigo_esperado and texto_esperado in salida
    resultados.append((nombre, bien))
    print(f'{"ok   " if bien else "FALLO"}  {nombre}' + ('' if bien else f'\n  salió {codigo}:\n{salida[-1500:]}'))


def sha(datos):
    return hashlib.sha256(datos).hexdigest()


def git(repo, *args):
    return subprocess.run(('git', '-c', 'init.defaultBranch=dev', '-c', 'commit.gpgsign=false', *args), cwd=repo,
                          env=ENTORNO, check=True, stdout=subprocess.PIPE).stdout.decode().strip()


def miembro(tar, nombre, datos=b'', tipo=tarfile.REGTYPE, modo=0o644, uid=0, enlace=''):
    info = tarfile.TarInfo(nombre)
    info.type, info.mode, info.uid, info.gid, info.linkname = tipo, modo, uid, uid, enlace
    info.size = len(datos) if tipo == tarfile.REGTYPE else 0
    tar.addfile(info, io.BytesIO(datos) if tipo == tarfile.REGTYPE else None)


def paquete(entradas):
    """(tarball, tar) como empaquetar.py del puente; entradas: [(nombre, bytes, tipo)]."""
    crudo = io.BytesIO()
    with tarfile.open(fileobj=crudo, mode='w', format=tarfile.USTAR_FORMAT) as tar:
        for nombre, datos, tipo in entradas:
            miembro(tar, nombre, datos, tipo, enlace='001_a.sql' if tipo == tarfile.SYMTYPE else '')
    comprimido = io.BytesIO()
    with gzip.GzipFile(filename='', mode='wb', fileobj=comprimido, compresslevel=9, mtime=0) as gz:
        gz.write(crudo.getvalue())
    return comprimido.getvalue(), crudo.getvalue()


def lock(entradas, tarball, crudo, commit='a' * 40, **cambios):
    validas = [(n[len('migrations/'):], d) for n, d, _ in entradas]
    manifiesto = ''.join(f'{sha(d)}  {n}\n' for n, d in validas).encode()
    campos = {'commit': commit, 'ficheros': str(len(validas)), 'ultima': validas[-1][0], 'huella': sha(manifiesto),
              'tar_sha256': sha(crudo), 'tarball_sha256': sha(tarball)}
    campos.update(cambios)
    return ''.join(f'{k}={campos[k]}\n' for k in ('commit', 'ficheros', 'ultima', 'huella', 'tar_sha256',
                                                  'tarball_sha256'))


def escribir(ruta, datos):
    ruta = Path(ruta)
    ruta.parent.mkdir(parents=True, exist_ok=True)
    ruta.write_bytes(datos if isinstance(datos, bytes) else datos.encode())
    return ruta


def probar_migraciones(tmp):
    buenas = [('migrations/001_a.sql', b'CREATE TABLE a (id int);\n', tarfile.REGTYPE),
              ('migrations/002_b.sql', b'CREATE TABLE b (id int);\n', tarfile.REGTYPE)]
    tarball, crudo = paquete(buenas)
    tgz, ruta_lock = escribir(tmp / 'm.tar.gz', tarball), escribir(tmp / 'm.lock', lock(buenas, tarball, crudo))
    caso('lock: clave del paquete', 0, f'clave=migraciones/{"a" * 40}.tar.gz', ejecutar('migraciones.py', 'lock', ruta_lock))
    caso('comprobar: paquete del lock', 0, f'huella={sha(f"{sha(buenas[0][1])}  001_a.sql\n{sha(buenas[1][1])}  002_b.sql\n".encode())}',
         ejecutar('migraciones.py', 'comprobar', ruta_lock, tgz))
    malos = {'lock con una línea de más': lock(buenas, tarball, crudo) + 'otra=1\n',
             'lock con hex en mayúsculas': lock(buenas, tarball, crudo).replace('commit=' + 'a' * 40, 'commit=' + 'A' * 40),
             'lock sin salto final': lock(buenas, tarball, crudo).rstrip('\n')}
    for nombre, texto in malos.items():
        caso(nombre, 1, 'formato', ejecutar('migraciones.py', 'lock', escribir(tmp / 'malo.lock', texto)))
    cambios = {'otro tarball': {'tarball_sha256': 'f' * 64}, 'otro tar': {'tar_sha256': 'f' * 64},
               'otra huella': {'huella': 'f' * 64}, 'otro número de ficheros': {'ficheros': '3'},
               'otra última': {'ultima': '001_a.sql'}}
    for nombre, cambio in cambios.items():
        caso(f'comprobar: {nombre}', 1, 'FALLO', ejecutar('migraciones.py', 'comprobar',
             escribir(tmp / 'c.lock', lock(buenas, tarball, crudo, **cambio)), tgz))
    # Un tarball que no es el del lock no se llega a abrir (ni gzip ni tar): para antes, por su sha256.
    caso('comprobar: no abre un tarball ajeno', 1, 'y migrations.lock fija', ejecutar('migraciones.py', 'comprobar',
         ruta_lock, escribir(tmp / 'basura.tar.gz', b'no es gzip')))
    raros = {'miembro fuera de migrations/': [('otra/001_a.sql', b'SELECT 1;\n', tarfile.REGTYPE)],
             'ruta con ..': [('migrations/../001_a.sql', b'SELECT 1;\n', tarfile.REGTYPE)],
             'enlace simbólico': [buenas[0], ('migrations/002_b.sql', b'', tarfile.SYMTYPE)],
             'carpeta': [('migrations/', b'', tarfile.DIRTYPE), buenas[0]],
             'desordenado': [buenas[1], buenas[0]], 'repetido': [buenas[0], buenas[0]],
             'con CR': [('migrations/001_a.sql', b'SELECT 1;\r\n', tarfile.REGTYPE)],
             'no UTF-8': [('migrations/001_a.sql', b'SELECT \xff;\n', tarfile.REGTYPE)]}
    for nombre, entradas in raros.items():
        otro, otro_crudo = paquete(entradas)
        validas = [e for e in entradas if e[2] == tarfile.REGTYPE and e[0].startswith('migrations/0')] or buenas
        caso(f'comprobar: {nombre}', 1, 'FALLO', ejecutar('migraciones.py', 'comprobar',
             escribir(tmp / 'r.lock', lock(validas, otro, otro_crudo)), escribir(tmp / 'r.tar.gz', otro)))
    destino = tmp / 'ctx' / 'migrations'
    destino.parent.mkdir()
    caso('extraer: carpeta nueva', 0, 'ficheros=2', ejecutar('migraciones.py', 'extraer', ruta_lock, tgz, destino,
                                                            tmp / 'manifiesto.sha256'))
    modos = sorted(f'{p.name}:{p.stat().st_mode & 0o777:o}' for p in [destino, *destino.iterdir()])
    caso('extraer: 0755 y 0644', 0, "['001_a.sql:644', '002_b.sql:644', 'migrations:755']", (0, str(modos)))
    caso('extraer: carpeta que ya existe', 1, 'ya existe', ejecutar('migraciones.py', 'extraer', ruta_lock, tgz,
                                                                    destino, tmp / 'otro.sha256'))
    terceras = buenas + [('migrations/003_c.sql', b'SELECT 3;\n', tarfile.REGTYPE)]
    t3, c3 = paquete(terceras)
    caso('nuevas: solo las posteriores al lock anterior', 0, '1 nuevas desde 002_b.sql: 003_c.sql',
         ejecutar('migraciones.py', 'nuevas', escribir(tmp / 't3.lock', lock(terceras, t3, c3)),
                  escribir(tmp / 't3.tar.gz', t3), ruta_lock, tmp / 'nuevas'))
    return buenas, tgz, ruta_lock


def repo_sintetico(tmp):
    repo = tmp / 'repo'
    repo.mkdir()
    git(repo, 'init', '-q')
    ficheros = {f'{B0}/app/__init__.py': b'', f'{B0}/app/main.py': b'print(1)\n', f'{B0}/tests/test_a.py': b'x = 1\n',
                f'{B0}/tools/q.py': b'y = 2\n', f'{B0}/requirements.lock': b'alpha==1.0\n', f'{B0}/README.md': b'# B0\n',
                f'{B0}/ci/x.py': b'z = 3\n', f'{B0}/Dockerfile': b'FROM scratch\n', f'{B0}/app/database.py': b'db = 1\n',
                f'{B0}/app/admin_set_password.py': ''.join(f'linea_{i} = {i}\n' for i in range(1, 11)).encode(),
                WORKFLOW: b'name: prueba\njobs:\n  a:\n    steps:\n      - run: echo hola\n'}
    for ruta, datos in ficheros.items():
        escribir(repo / ruta, datos)
    git(repo, 'add', '-A')
    git(repo, 'commit', '-q', '-m', 'base')
    return repo, ficheros


def exportado(ficheros, migraciones, variante=None):
    """Tar como el de docker export: el /app esperado y algo fuera; la variante lo estropea."""
    salida, carpetas = io.BytesIO(), {'app'}
    contenido = {'app/' + r[len(B0) + 1:]: d for r, d in ficheros.items()
                 if r.startswith(f'{B0}/') and r.split('/')[4] in ('app', 'tests', 'tools', 'requirements.lock')}
    contenido.update({'app/' + n: d for n, d, _ in migraciones})
    if variante == 'pyc':
        contenido['app/app/__pycache__/main.cpython-312.pyc'] = b'\x00pyc'
    if variante == 'sobra':
        contenido['app/README.md'] = b'# B0\n'
    if variante == 'falta':
        del contenido['app/tests/test_a.py']
    if variante == 'contenido':
        contenido['app/app/main.py'] = b'print(2)\n'
    if variante == 'migracion':
        del contenido['app/migrations/002_b.sql']
    for ruta in contenido:
        carpetas.update('/'.join(ruta.split('/')[:i]) for i in range(1, ruta.count('/') + 1))
    with tarfile.open(fileobj=salida, mode='w', format=tarfile.PAX_FORMAT) as tar:
        miembro(tar, 'bin', tipo=tarfile.DIRTYPE, modo=0o755)
        miembro(tar, 'bin/sh', b'ELF', modo=0o755)
        for carpeta in sorted(carpetas):
            miembro(tar, carpeta, tipo=tarfile.DIRTYPE, modo=0o755)
        for ruta, datos in sorted(contenido.items()):
            if variante == 'enlace' and ruta == 'app/tools/q.py':
                miembro(tar, ruta, tipo=tarfile.SYMTYPE, modo=0o777, enlace='/etc/passwd')
            elif variante == 'duro' and ruta == 'app/tools/q.py':
                miembro(tar, ruta, tipo=tarfile.LNKTYPE, enlace='app/app/main.py')
            else:
                miembro(tar, ruta, datos, modo=0o600 if variante == 'modo' and ruta.endswith('main.py') else 0o644,
                        uid=1000 if variante == 'uid' and ruta.endswith('q.py') else 0)
        if variante == 'repetida':
            miembro(tar, 'app/app/main.py', b'otra\n')
        if variante == 'espacio':
            miembro(tar, 'app/con espacio.py', b'')
    return salida.getvalue()


def probar_app(tmp, migraciones, tgz, ruta_lock):
    repo, ficheros = repo_sintetico(tmp)
    codigo, esperado = ejecutar('esperado_app.py', 'HEAD', ruta_lock, tgz, cwd=repo)
    caso('esperado: AppManifiesto desde git y el puente', 0, 'd 0755 0:0 - - app/migrations/', (codigo, esperado))
    caso('esperado: nada de README, ci/ ni Dockerfile', 0, 'sin', (0, 'sin' if 'README' not in esperado
                                                                    and 'ci/x.py' not in esperado else esperado))
    for variante, texto in (('igual', None), ('pyc', '__pycache__'), ('sobra', 'README.md'), ('falta', 'test_a.py'),
                            ('contenido', 'main.py'), ('migracion', '002_b.sql'), ('modo', '0600'), ('uid', '1000:1000'),
                            ('enlace', 'l 0777'), ('duro', 'h 0644')):
        codigo, leido = ejecutar('lector_tar.py', 'app/', entrada=exportado(ficheros, migraciones, variante))
        distinto = [x for x in set(leido.splitlines()) ^ set(esperado.splitlines())]
        if variante == 'igual':
            caso('lector: /app igual a git', 0, 'iguales', (codigo, 'iguales' if leido == esperado else leido))
        else:
            caso(f'lector: el diff enseña «{variante}»', 0, texto, (codigo, '\n'.join(distinto)))
    caso('lector: ruta repetida', 1, 'repetida', ejecutar('lector_tar.py', 'app/', entrada=exportado(ficheros, migraciones, 'repetida')))
    caso('lector: ruta con espacio', 1, 'espacios', ejecutar('lector_tar.py', 'app/', entrada=exportado(ficheros, migraciones, 'espacio')))
    caso('lector: prefijo sin barra', 2, 'uso', ejecutar('lector_tar.py', 'app', entrada=b''))
    caso('esperado: tarball que no es el del lock', 1, 'no es el que fija',
         ejecutar('esperado_app.py', 'HEAD', ruta_lock, escribir(tmp / 'otro.tar.gz', paquete(migraciones[:1])[0]), cwd=repo))
    os.symlink('main.py', repo / B0 / 'app' / 'enlace.py')
    git(repo, 'add', '-A')
    git(repo, 'commit', '-q', '-m', 'enlace')
    caso('esperado: un enlace en git', 1, '120000', ejecutar('esperado_app.py', 'HEAD', ruta_lock, tgz, cwd=repo))


def imagen_falsa(tmp, modulo, **cambios):
    cfg = {'architecture': 'arm64', 'os': 'linux', 'created': '2026-11-21T00:00:00Z',
           'rootfs': {'type': 'layers', 'diff_ids': list(modulo.BASE) + [f'sha256:{i:064x}' for i in range(8)]},
           'config': {'Env': list(modulo.ENV), 'Cmd': list(modulo.CMD), 'User': 'uonify', 'WorkingDir': '/app',
                      'ArgsEscaped': True}}
    for clave, valor in cambios.get('config', {}).items():
        cfg['config'][clave] = valor
    cfg.update(cambios.get('raiz', {}))
    config_bytes = json.dumps(cfg).encode()
    capas = [{'mediaType': modulo.CAPA_TIPOS[0], 'size': 10, 'digest': f'sha256:{i:064x}'}
             for i in range(cambios.get('capas', modulo.CAPAS))]
    manifiesto = {'schemaVersion': 2, 'mediaType': cambios.get('tipo', modulo.MANIFIESTOS[0]),
                  'config': {'mediaType': 'application/vnd.docker.container.image.v1+json', 'digest': 'sha256:' + sha(config_bytes),
                             'size': len(config_bytes)}, 'layers': capas}
    manifiesto_bytes = json.dumps(manifiesto).encode()
    identificador = 'sha256:' + sha(manifiesto_bytes)
    inspeccion = [{'Id': identificador, 'Descriptor': {'mediaType': manifiesto['mediaType'], 'digest': identificador}}]
    metadatos = {'containerimage.digest': cambios.get('meta_id', identificador)}
    if cambios.get('meta_config', 'igual') != 'sin':  # 'sin': como buildx con el almacén containerd
        metadatos['containerimage.config.digest'] = cambios.get('meta_config', 'sha256:' + sha(config_bytes))
    rutas = [escribir(tmp / n, json.dumps(d).encode() if not isinstance(d, bytes) else d) for n, d in
             (('inspeccion.json', inspeccion), ('meta.json', metadatos), ('manifiesto.json', manifiesto_bytes),
              ('config.json', cambios.get('config_bytes', config_bytes)))]
    return ejecutar('imagen.py', 'config', cambios.get('id', identificador), *rutas)


def probar_imagen(tmp):
    sys.dont_write_bytecode = True  # importar imagen.py no deja __pycache__ en ci/
    especificacion = importlib.util.spec_from_file_location('imagen_ci', CI / 'imagen.py')
    modulo = importlib.util.module_from_spec(especificacion)
    especificacion.loader.exec_module(modulo)
    caso('imagen: la del ancla', 0, '"errores": []', imagen_falsa(tmp, modulo))
    caso('imagen: buildx sin la config (almacén containerd)', 0, 'omitida por buildx',
         imagen_falsa(tmp, modulo, meta_config='sin'))
    malas = {'Env de más': {'config': {'Env': list(modulo.ENV) + ['X=1']}}, 'otro Cmd': {'config': {'Cmd': ['sh']}},
             'Entrypoint': {'config': {'Entrypoint': ['sh', '-c']}}, 'etiquetas': {'config': {'Labels': {'a': 'b'}}},
             'healthcheck': {'config': {'Healthcheck': {'Test': ['NONE']}}}, 'otro usuario': {'config': {'User': 'root'}},
             'amd64': {'raiz': {'architecture': 'amd64'}}, '11 capas': {'capas': 11},
             'otra base': {'raiz': {'rootfs': {'type': 'layers', 'diff_ids': ['sha256:' + 'f' * 64] * 12}}},
             'índice': {'tipo': 'application/vnd.oci.image.index.v1+json'}, 'Id que no es el manifiesto': {'id': 'sha256:' + 'e' * 64},
             'buildx da otro digest': {'meta_id': 'sha256:' + 'e' * 64}, 'config cambiada': {'config_bytes': b'{}'},
             'buildx da otra config': {'meta_config': 'sha256:' + 'e' * 64}}
    for nombre, cambio in malas.items():
        caso(f'imagen: {nombre}', 1, '::error::Imagen', imagen_falsa(tmp, modulo, **cambio))
    estado = ''.join(f'Package: {p}\nStatus: install ok installed\nVersion: 1.0\nArchitecture: arm64\n\n'
                     for p in (*modulo.APT, 'libc6'))
    dists = {'Alpha-1.0': ('Alpha', '1.0'), 'beta_two-2.0b1': ('beta_two', '2.0b1'), 'pip-25.0.1': ('pip', '25.0.1')}

    def export(estado_dpkg, distribuciones, extra=(), mal_sha=False):
        salida, site = io.BytesIO(), 'usr/local/lib/python3.12/site-packages/'
        with tarfile.open(fileobj=salida, mode='w') as tar:
            miembro(tar, 'var/lib/dpkg/status', estado_dpkg.encode())
            for carpeta, (nombre, version) in distribuciones.items():
                codigo = f'VERSION = "{version}"\n'.encode()
                suma = base64.urlsafe_b64encode(hashlib.sha256(b'otro' if mal_sha else codigo).digest()).rstrip(b'=').decode()
                miembro(tar, f'{site}{nombre}/__init__.py', codigo)
                for parte, texto in (('METADATA', f'Metadata-Version: 2.1\nName: {nombre}\nVersion: {version}\n\nTexto\n'),
                                     ('WHEEL', 'Wheel-Version: 1.0\nGenerator: bdist_wheel (0.45.1)\nTag: py3-none-any\n'),
                                     ('RECORD', f'{nombre}/__init__.py,sha256={suma},{len(codigo)}\n' + ''.join(
                                         f'{carpeta}.dist-info/{x},,\n' for x in ('METADATA', 'WHEEL', 'RECORD')))):
                    miembro(tar, f'{site}{carpeta}.dist-info/{parte}', texto.encode())
            for ruta in extra:
                miembro(tar, ruta, b'import os\n')
        return escribir(tmp / 'export.tar', salida.getvalue())

    lock_pip = escribir(tmp / 'requirements.lock', 'Alpha==1.0\nbeta-two==2.0b1\n')
    variantes = {'site-packages igual al lock': (0, '"errores": []', estado, dists),
                 'una de más': (1, 'setuptools', estado, {**dists, 'setuptools-80': ('setuptools', '80')}),
                 'otra versión': (1, 'instalada 2.0', estado, {**dists, 'Alpha-1.0': ('Alpha', '2.0')}),
                 'falta una': (1, 'falta beta-two', estado, {k: v for k, v in dists.items() if k != 'beta_two-2.0b1'}),
                 'falta un paquete del sistema': (1, 'ghostscript', estado.replace('Package: ghostscript\n', 'Package: otro\n'), dists)}
    site, carpetas = 'usr/local/lib/python3.12/site-packages/', {}
    for nombre, (codigo, texto, estado_dpkg, distribuciones), extra, mal_sha in (
            [(n, v, (), False) for n, v in variantes.items()]
            + [('RECORD con otro sha256: aviso', (0, 'otro sha256 que el de su RECORD', estado, dists), (), True),
               ('fichero fuera de todo RECORD: aviso', (0, 'fuera de todo RECORD', estado, dists), (site + 'suelto.py',), False),
               ('un .pth fuera de todo RECORD', (1, 'al arrancar Python', estado, dists), (site + 'inyecta.pth',), False),
               ('un sitecustomize fuera de todo RECORD', (1, 'al arrancar Python', estado, dists),
                ('usr/local/lib/python3.12/sitecustomize.py',), False)]):
        carpeta = carpetas[nombre] = tmp / f'inv-{len(resultados)}'
        carpeta.mkdir()
        caso(f'inventario: {nombre}', codigo, texto, ejecutar('imagen.py', 'inventario', export(estado_dpkg, distribuciones,
                                                              extra, mal_sha), lock_pip, carpeta))
    igual = carpetas['site-packages igual al lock']
    primera = (igual / 'pip.txt').read_text().split('\n')[0].split(' ')
    avisos = json.loads((igual / 'inventario.json').read_text())['avisos']
    caso('inventario: pip.txt con la etiqueta y el generador de cada rueda, sin avisos', 0, 'ok', (0, 'ok' if (
        primera[0] == 'Alpha==1.0' and primera[2:] == ['etiquetas=py3-none-any', 'generador=bdist_wheel_(0.45.1)']
        and avisos == []) else f'{primera} {avisos}'))
    caso('inventario: lock mal formado', 1, 'no es «nombre==versión»', ejecutar('imagen.py', 'inventario', export(estado, dists),
                                                                                 escribir(tmp / 'malo.txt', 'alpha>=1\n'), tmp))


def probar_comprobaciones(tmp):
    especificacion = importlib.util.spec_from_file_location('probar_comprobaciones_ci', CI / 'probar_comprobaciones.py')
    modulo = importlib.util.module_from_spec(especificacion)
    especificacion.loader.exec_module(modulo)
    return modulo.probar(tmp, types.SimpleNamespace(ejecutar=ejecutar, caso=caso, git=git, escribir=escribir, sha=sha,
                                                    B0=B0, WORKFLOW=WORKFLOW, ENTORNO=ENTORNO))


def probar_lector_todo(tmp):
    salida = io.BytesIO()
    with tarfile.open(fileobj=salida, mode='w', format=tarfile.PAX_FORMAT) as tar:
        miembro(tar, 'usr', tipo=tarfile.DIRTYPE, modo=0o755)
        miembro(tar, 'usr/con espacio "y" %.py', b'x = 1\n')
        miembro(tar, 'usr/a.py', b'')
        miembro(tar, '.dockerenv')
        miembro(tar, 'usr/enlace', tipo=tarfile.SYMTYPE, modo=0o777, enlace='/etc/pass wd')
    codigo, leido = ejecutar('lector_todo.py', entrada=salida.getvalue())
    esperado = ''.join(f'{x}\n' for x in (
        f'f 0644 0:0 0 {sha(b"")} .dockerenv', 'd 0755 0:0 - - usr/', f'f 0644 0:0 0 {sha(b"")} usr/a.py',
        f'f 0644 0:0 6 {sha(b"x = 1" + chr(10).encode())} usr/con%20espacio%20%22y%22%20%25.py',
        'l 0777 0:0 - /etc/pass%20wd usr/enlace'))
    caso('lector completo: escapa en vez de parar, ordenado y sin quitar nada', 0, 'iguales',
         (codigo, 'iguales' if leido == esperado else leido))


class Falso(http.server.BaseHTTPRequestHandler):
    modo = 'bien'

    def log_message(self, *args):
        pass

    def do_GET(self):
        respuestas = {'/api/health': (200, {'status': 'ok', 'database': 'ok'}),
                      '/api/auth/session': (503 if Falso.modo == 'sesion503' else 200, {'authenticated': False}),
                      '/api/auth/config': (200, {'provider': 'google', 'ready': True})}
        estado, cuerpo = respuestas.get(self.path, (404, {'detail': 'Not Found'}))
        if self.headers.get('Host', '').split(':')[0] not in ('127.0.0.1', 'localhost', 'api'):
            estado, cuerpo = 400, 'Invalid host header'
        datos = json.dumps(cuerpo).encode()
        self.send_response(estado)
        for clave, valor in (('Cache-Control', 'no-store'), ('X-Frame-Options', 'DENY'), ('X-Content-Type-Options', 'nosniff'),
                             ('Referrer-Policy', 'no-referrer'), ('Content-Length', str(len(datos)))):
            self.send_header(clave, valor)
        self.end_headers()
        self.wfile.write(datos)


def probar_sonda():
    servidor = http.server.ThreadingHTTPServer(('127.0.0.1', 0), Falso)
    threading.Thread(target=servidor.serve_forever, daemon=True).start()
    base = f'http://127.0.0.1:{servidor.server_address[1]}'
    try:
        caso('humo: API sana', 0, '"ok": true', ejecutar('sonda_humo.py', '--base', base))
        Falso.modo = 'sesion503'
        caso('humo: sesión sin esquema (503)', 1, '"ok": false', ejecutar('sonda_humo.py', '--base', base))
    finally:
        servidor.shutdown()


# aws y docker falsos para subir_ecr.sh: ECR es un JSON {repo: {etiqueta: digest}} y cada push se anota.
FALSOS_ECR = '''import json, os, sys
herramienta, args, ruta = os.path.basename(sys.argv[0]), sys.argv[1:], os.environ['FALSO_ECR']
ecr = json.load(open(ruta))
if herramienta == 'aws' and args[:2] == ['sts', 'get-caller-identity']:
    print('arn:aws:sts::277352717693:assumed-role/uonify-dev-gha-build/prueba')
elif herramienta == 'aws' and args[0] == 'ecr' and args[1].startswith('get-login'):
    print('falsa')
elif herramienta == 'aws' and args[:2] == ['ecr', 'describe-images']:
    repo, etiqueta = args[args.index('--repository-name') + 1], args[args.index('--image-ids') + 1].split('=', 1)[1]
    print(ecr.get(repo, {}).get(etiqueta) or sys.exit('ImageNotFoundException'))
elif herramienta == 'docker' and args[:2] == ['image', 'inspect']:
    print(os.environ['FALSO_ID'])
elif herramienta == 'docker' and args[0] in ('login', 'logout', 'tag'):
    sys.stdin.read() if args[0] == 'login' else None
elif herramienta == 'docker' and args[0] == 'push':
    repo, etiqueta = args[-1].split('/', 1)[1].rsplit(':', 1)
    open(os.environ['FALSO_SUBIDAS'], 'a').write(repo + '\\n')
    if repo in os.environ['FALSO_DENEGADO'].split():
        sys.exit('denied: not authorized to perform ecr:InitiateLayerUpload')
    ecr.setdefault(repo, {})[etiqueta] = os.environ['FALSO_ID']
    json.dump(ecr, open(ruta, 'w'))
else:
    sys.exit(f'{herramienta} falso: {args}')
'''


def probar_subir_ecr(tmp):
    falsos = tmp / 'falsos'
    for nombre in ('aws', 'docker'):
        escribir(falsos / nombre, f'#!{sys.executable} -I\n' + FALSOS_ECR).chmod(0o755)
    sha_git, d1, d2 = 'c' * 40, 'sha256:' + '1' * 64, 'sha256:' + '2' * 64
    repos, etiqueta = ('uonify-dev/conv', 'uonify-dev/api', 'uonify-dev/clips'), f'git-{sha_git}'

    def subir(nombre, ecr, denegado=''):
        carpeta = tmp / f'ecr-{nombre}'
        rutas = [escribir(carpeta / n, d) for n, d in (('ecr.json', json.dumps(ecr)), ('subidas', ''), ('salida', ''),
                                                        ('resumen', ''))]
        entorno = dict(ENTORNO, PATH=f'{falsos}{os.pathsep}{os.environ["PATH"]}', IMAGEN=d2, FALSO_ID=d2,
                       REG='277352717693.dkr.ecr.eu-west-1.amazonaws.com', GITHUB_SHA=sha_git,
                       GITHUB_OUTPUT=str(rutas[2]), GITHUB_STEP_SUMMARY=str(rutas[3]), FALSO_ECR=str(rutas[0]),
                       FALSO_SUBIDAS=str(rutas[1]), FALSO_DENEGADO=denegado)
        proceso = subprocess.run(('bash', str(CI / 'subir_ecr.sh')), env=entorno, stdout=subprocess.PIPE,
                                 stderr=subprocess.STDOUT)
        return (proceso.returncode, proceso.stdout.decode('utf-8', 'replace'), *(r.read_text() for r in rutas))

    codigo, log, ecr, subidas, salida, resumen = subir('nuevo', {})
    bien = (subidas.split() == list(repos) and salida == f'digest={d2}\n'
            and 'uonify-dev/api, /clips y /conv' in resumen and json.loads(ecr) == {r: {etiqueta: d2} for r in repos})
    caso('subir_ecr: conv, api y clips, por ese orden y con un solo digest', 0, 'ok', (codigo, 'ok' if bien else log))
    codigo, log, ecr, subidas, salida, _ = subir('sin-conv', {}, denegado='uonify-dev/conv')
    caso('subir_ecr: sin permiso en conv, no sube nada ni deja digest', 1, 'ok',
         (codigo, 'ok' if subidas.split() == [repos[0]] and json.loads(ecr) == {} and not salida else log))
    codigo, log, _, subidas, salida, _ = subir('rerun', {r: {etiqueta: d1} for r in repos})
    caso('subir_ecr: re-run con git-<sha> en los tres, sin subir, con el digest de ECR', 0, 'ok',
         (codigo, 'ok' if not subidas and salida == f'digest={d1}\n' and log.count('ya estaba') == 3 else log))
    codigo, log, _, subidas, salida, _ = subir('distintos', {repos[0]: {etiqueta: d1}})
    caso('subir_ecr: conv de un run anterior y api con otro digest, en rojo', 1, 'no hay un solo digest',
         (codigo, log if subidas.split() == [repos[1]] and not salida else f'subidas {subidas!r}, salida {salida!r}'))


def probar_ficha(tmp, repo):
    carpeta = tmp / 'ficha'
    escribir(carpeta / 'fs-app.txt', 'd 0755 0:0 - - app/\n')
    escribir(carpeta / 'diff-app.txt', '')
    escribir(carpeta / 'migrations.lock', 'huella=' + 'a' * 64 + '\n')
    codigo, salida = ejecutar('ficha.py', carpeta, cwd=repo)
    ficha = json.loads((carpeta / 'ficha.json').read_text()) if (carpeta / 'ficha.json').exists() else {}
    caso('ficha: sin autoridad, con sumas y tolerante a piezas que faltan', 0, 'ok',
         (codigo, 'ok' if ficha.get('autoridad', '').startswith('ninguna') and 'fs-app.txt' in ficha.get('ficheros', {})
          and ficha['imagen'].startswith('falta') else salida))


def main():
    with tempfile.TemporaryDirectory(prefix='uonify-ci-') as temporal:
        tmp = Path(temporal)
        migraciones, tgz, ruta_lock = probar_migraciones(tmp)
        probar_app(tmp, migraciones, tgz, ruta_lock)
        probar_imagen(tmp)
        repo = probar_comprobaciones(tmp)
        probar_lector_todo(tmp)
        probar_sonda()
        probar_ficha(tmp, repo)
        probar_subir_ecr(tmp)
        for script in ('pruebas_imagen.sh', 'subir_ecr.sh'):
            sintaxis = subprocess.run(('bash', '-n', str(CI / script)), stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
            caso(f'{script}: sintaxis de bash', 0, '', (sintaxis.returncode, sintaxis.stdout.decode()))
    malos = [nombre for nombre, bien in resultados if not bien]
    print(f'Pruebas de ci/: {len(resultados) - len(malos)} de {len(resultados)} bien')
    if os.environ.get('GITHUB_STEP_SUMMARY'):
        with open(os.environ['GITHUB_STEP_SUMMARY'], 'a', encoding='utf-8') as resumen:
            resumen.write(f'### Pruebas de ci/: {len(resultados) - len(malos)} de {len(resultados)} bien\n\n'
                          + ''.join(f'- FALLO: {nombre}\n' for nombre in malos) + '\n')
    return 1 if malos else 0


if __name__ == '__main__':
    sys.exit(main())
