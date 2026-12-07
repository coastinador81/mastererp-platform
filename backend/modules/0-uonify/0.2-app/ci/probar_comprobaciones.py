"""Casos de comprobaciones.py con repos de git desechables (paso F1.5a del plan F1).

No se ejecuta solo: lo carga ci/probar.py, que le pasa sus utilidades (ejecutar, caso, git, escribir, sha,
B0, WORKFLOW) y cuenta los resultados. Lo que parece un secreto o un correo se monta al vuelo, para que el
escaneo del propio cambio no lo vea.
"""
import json
import os

PERMISOS = 'permissions: {}\n'
BASE_WORKFLOW = PERMISOS + 'jobs:\n  a:\n    steps:\n      - run: echo hola\n'
E = '${{ github.event.pull_request.title }}'
# Formas de colar una expresión en un run sin un bloque | o >, y los permisos o disparadores que no se admiten.
WORKFLOWS_MALOS = {
    'expresión dentro de run': ('dentro de run', '      - run: |\n          echo ' + E + '\n'),
    'escalar plano de varias líneas': ('dentro de run', '      - run: echo uno\n          ' + E + '\n'),
    'comillas de varias líneas': ('dentro de run', '      - run: "echo uno\n          X: ' + E + '"\n'),
    'mapa en flujo': ('fuera de un valor', '      - { run: "echo ' + E + '" }\n'),
    'clave entre comillas': ('dentro de run', '      - "run": echo ' + E + '\n'),
    'shell con expresión': ('fuera de un valor', '      - run: echo hola\n        shell: bash -c "' + E + ' {0}"\n'),
    'id-token en otro job': ('id-token', '    permissions:\n      id-token: write\n    steps:\n      - run: echo hola\n'),
    'contents: write': ('escritura', '    permissions:\n      contents: write\n    steps:\n      - run: echo hola\n'),
}


def probar(tmp, h):
    """Devuelve el repo, para que la prueba de la ficha lo reutilice."""
    repo = tmp / 'cambios'
    repo.mkdir()
    h.git(repo, 'init', '-q')
    secreto_conocido = 'CLAVE = "' + 'sk' + '_test_' + 'falsa_de_prueba"'
    base_ficheros = {f'{h.B0}/app/database.py': 'db = 1\n',
                     f'{h.B0}/app/admin_set_password.py': ''.join(f'linea_{i} = {i}\n' for i in range(1, 11)),
                     f'{h.B0}/app/main.py': 'print(1)\n', f'{h.B0}/ci/conocido.py': f'x = 1\n{secreto_conocido}\n',
                     f'{h.B0}/README.md': '# B0\n', h.WORKFLOW: BASE_WORKFLOW}
    for ruta, texto in base_ficheros.items():
        h.escribir(repo / ruta, texto)
    h.git(repo, 'add', '-A')
    h.git(repo, 'commit', '-q', '-m', 'base')
    base = h.git(repo, 'rev-parse', 'HEAD')
    excepciones = h.escribir(tmp / 'excepciones.txt', f'# conocidas\n{h.B0}/ci/conocido.py:2:{h.sha(secreto_conocido.encode())}\n')
    sha_db = h.sha(b'db = 1\n')
    evento = h.escribir(tmp / 'evento.json', json.dumps({'pull_request': {'body': 'clave ' + 'AK' + 'IA' + 'Z' * 16}}))
    entorno_pr = dict(h.ENTORNO, GITHUB_EVENT_NAME='pull_request', GITHUB_EVENT_PATH=str(evento))

    def corre(desde=None, ancla=None, entorno=None):
        return h.ejecutar('comprobaciones.py', desde or base, excepciones, sha_db, ancla or base, cwd=repo, entorno=entorno)

    def cambio(nombre, codigo, texto, preparar, mensaje='cambio', **opciones):
        h.git(repo, 'checkout', '-q', '--detach', base)
        preparar()
        h.git(repo, 'add', '-A')
        h.git(repo, 'commit', '-q', '--allow-empty', '-m', mensaje)
        h.caso(f'comprobaciones: {nombre}', codigo, texto, corre(**opciones))

    def nuevo(ruta, texto):
        return lambda: h.escribir(repo / ruta, texto)

    def linea(numero, texto):
        def preparar():
            ruta = repo / f'{h.B0}/app/admin_set_password.py'
            lineas = ruta.read_text().splitlines(keepends=True)
            lineas[numero - 1] = texto + '\n'
            ruta.write_text(''.join(lineas))
        return preparar

    def commit_previo(preparar, mensaje):
        """Un commit sobre la base (otra cuenta, [skip ci] o un run en rojo) y después otro cambio encima."""
        def hacer():
            preparar()
            h.git(repo, 'add', '-A')
            h.git(repo, 'commit', '-q', '-m', mensaje)
            h.escribir(repo / f'{h.B0}/ci/nuevo.py', 'z = 3\n')
        return hacer

    clave_aws = 'AK' + 'IA' + 'ABCDEFGHIJKLMNOP'
    linea_6 = '    python -m app.admin_set_password --email persona' + '@uonify.com'
    lock_dev = ('commit=' + 'b' * 40 + '\nficheros=140\nultima=143_erp_connections.sql\nhuella=d0d768cec2a4535e6a88f9a450558'
                'ded3b11263077a37ca2e484a7c8dedf153b\ntar_sha256=' + 'c' * 64 + '\ntarball_sha256=' + 'd' * 64 + '\n')
    cambio('cambio permitido en ci/', 0, 'sin errores', nuevo(f'{h.B0}/ci/nuevo.py', 'z = 3\n'))
    # Sin congelación desde el 25-11-2026 (F1.8 hecho el 24-11): app/, tests/, tools/ y requirements.lock cambian
    # sin error, y las demás reglas les siguen aplicando.
    cambio('sin congelación: app/, tests/, tools/ y requirements.lock', 0, 'sin errores', lambda: [
        h.escribir(repo / f'{h.B0}/{ruta}', texto) for ruta, texto in (
            ('app/main.py', 'print(2)\n'), ('app/nuevo.py', 'y = 2\n'), ('tests/test_nuevo.py', 'x = 1\n'),
            ('tools/sonda.py', 'z = 3\n'), ('requirements.lock', 'alpha==1.0\n'))])
    cambio('sin congelación: la línea 6 con el buzón genérico, solo el aviso del correo', 0, 'Correo fuera',
           linea(6, linea_6))
    cambio('app/: un secreto sigue siendo error', 1, 'Patrón de secreto', nuevo(f'{h.B0}/app/main.py', f'k = "{clave_aws}"\n'))
    cambio('app/: más de 500 líneas sigue siendo error', 1, 'el máximo es 500', nuevo(f'{h.B0}/app/largo.py', 'x = 1\n' * 501))
    cambio('secreto nuevo', 1, 'Patrón de secreto', nuevo(f'{h.B0}/ci/nuevo.py', f'k = "{clave_aws}"\n'))
    cambio('excepción que se mueve', 1, 'Patrón de secreto', nuevo(f'{h.B0}/ci/conocido.py', f'x = 1\ny = 2\n{secreto_conocido}\n'))
    cambio('excepción nueva en la lista: aviso', 0, 'Excepción nueva', nuevo(f'{h.B0}/ci/excepciones-secretos.lst', 'a:1:' + 'e' * 64 + '\n'))
    cambio('más de 500 líneas', 1, 'el máximo es 500', nuevo(f'{h.B0}/ci/largo.py', 'x = 1\n' * 501))
    cambio('un .lock no cuenta', 0, 'sin errores', nuevo(f'{h.B0}/ci/prueba.lock', 'x\n' * 600))
    cambio('migrations.lock que cambia: aviso', 0, 'migrations.lock cambia', nuevo(f'{h.B0}/migrations.lock', lock_dev))
    cambio('migrations.lock con la 144: ya no es error, solo el aviso', 0, 'migrations.lock cambia', nuevo(
        f'{h.B0}/migrations.lock', lock_dev.replace('ficheros=140\nultima=143_erp_connections', 'ficheros=141\nultima=144_nueva')))
    cambio('migración en platform', 1, 'no se sube nunca', nuevo(f'{h.B0}/migrations/001_a.sql', 'SELECT 1;\n'))
    cambio('overlay local', 1, 'no se sube nunca', nuevo(f'{h.B0}/Dockerfile.prueba-overlay', 'FROM x\n'))
    cambio('Dockerfile.dockerignore', 1, 'no se sube nunca', nuevo(f'{h.B0}/Dockerfile.dockerignore', '*\n'))
    cambio('secreto de /run/uonify', 1, 'no se sube nunca', nuevo(f'{h.B0}/ci/encryption-key', 'x\n'))
    cambio('binario', 1, 'Binario', nuevo(f'{h.B0}/ci/dato.bin', b'\x00\x01'))
    cambio('ejecutable', 1, 'Modo 100755', lambda: (h.escribir(repo / f'{h.B0}/ci/x.sh', 'echo\n'),
                                                     os.chmod(repo / f'{h.B0}/ci/x.sh', 0o755)))
    cambio('enlace', 1, 'Modo 120000', lambda: os.symlink('main.py', repo / f'{h.B0}/ci/enlace.py'))
    cambio('database.py cambiado', 1, 'réplica de migrate()', nuevo(f'{h.B0}/app/database.py', 'db = 2\n'))
    cambio('espacio al final', 1, 'trailing whitespace', nuevo(f'{h.B0}/ci/nuevo.py', 'z = 3 \n'))
    cambio('espacio al final con un .gitattributes que lo permite', 1, 'trailing whitespace', lambda: (
        h.escribir(repo / f'{h.B0}/.gitattributes', '*.py whitespace=-trailing-space\n'),
        h.escribir(repo / f'{h.B0}/ci/nuevo.py', 'z = 3 \n')))
    cambio('secreto en el mensaje', 1, 'mensaje de commit', nuevo(f'{h.B0}/ci/nuevo.py', 'z = 3\n'), mensaje=f'clave {clave_aws}')
    cambio('secreto en el cuerpo del PR (del evento)', 1, 'cuerpo del PR', nuevo(f'{h.B0}/ci/nuevo.py', 'z = 3\n'),
           entorno=entorno_pr)
    cambio('correo: solo aviso', 0, 'Correo fuera', nuevo(f'{h.B0}/ci/nuevo.py', '# ' + 'persona' + '@' + 'uonify.com\n'))
    for nombre, (texto, pasos) in WORKFLOWS_MALOS.items():
        cambio(f'workflow: {nombre}', 1, texto, nuevo(h.WORKFLOW, PERMISOS + 'jobs:\n  a:\n' + ('' if 'permissions' in pasos
                                                                                               else '    steps:\n') + pasos))
    cambio('workflow: sin permissions: {}', 1, 'permissions: {}', nuevo(h.WORKFLOW, BASE_WORKFLOW[len(PERMISOS):]))
    cambio('workflow: workflow_dispatch', 1, 'disparador', nuevo(h.WORKFLOW, 'on:\n  workflow_dispatch:\n' + BASE_WORKFLOW))
    cambio('workflow: id-token en migraciones y env con expresión', 0, 'sin errores', nuevo(h.WORKFLOW, PERMISOS
           + 'jobs:\n  migraciones:\n    permissions:\n      id-token: write\n    steps:\n      - env:\n'
           + '          X: ' + E + '\n        run: echo "$X"\n'))
    cambio('workflow: id-token en imagen (F1.5b)', 0, 'sin errores', nuevo(h.WORKFLOW, PERMISOS
           + 'jobs:\n  imagen:\n    permissions:\n      id-token: write\n    steps:\n      - run: echo hola\n'))
    cambio('ruta con comillas', 1, 'rutas con comillas', nuevo(f'{h.B0}/ci/a"b.py', 'x = 1\n'))

    def entra_y_sale(atributos=None):
        def hacer():
            if atributos:
                h.escribir(repo / atributos, '*.py -diff\n')
            h.escribir(repo / f'{h.B0}/ci/nuevo.py', f'k = "{clave_aws}"\n')
            h.git(repo, 'add', '-A')
            h.git(repo, 'commit', '-q', '-m', 'entra')
            h.escribir(repo / f'{h.B0}/ci/nuevo.py', 'k = 0\n')
        return hacer
    cambio('secreto que entra y sale en el mismo cambio', 1, 'el commit', entra_y_sale())
    cambio('secreto que entra y sale con un .gitattributes -diff', 1, 'el commit', entra_y_sale(f'{h.B0}/.gitattributes'))
    # Lo que entró en dev sin un run en verde ya es parte de la base del push siguiente: desde el ancla se ve.
    for nombre, codigo, texto, preparar in (
            ('app/ con [skip ci] antes de la base: ya no es error', 0, 'sin errores', nuevo(f'{h.B0}/app/main.py', 'print(3)\n')),
            ('secreto que entró y salió con [skip ci] antes de la base', 1, 'Patrón de secreto en el commit', entra_y_sale())):
        h.git(repo, 'checkout', '-q', '--detach', base)
        commit_previo(preparar, 'otra cuenta [skip ci]')()
        previo = h.git(repo, 'rev-parse', 'HEAD')
        h.git(repo, 'add', '-A')
        h.git(repo, 'commit', '-q', '-m', 'cambio de ci/')
        h.caso(f'comprobaciones: {nombre}', codigo, texto, corre(desde=previo))
    h.caso('comprobaciones: ancla que no es antecesora', 1, 'no es antecesora', corre(ancla='f' * 40))
    return repo
