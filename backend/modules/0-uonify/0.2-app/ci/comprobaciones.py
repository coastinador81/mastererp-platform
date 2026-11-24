#!/usr/bin/env python3
"""Comprobaciones del cambio del backend (job comprobaciones de uonify-backend-ci.yml, paso F1.5a).

Uso, desde la raíz del repo:
  python3 -I comprobaciones.py <base> <excepciones> <sha256 de app/database.py> <ancla>
<base>: lo que había antes del cambio (PR, la punta de dev; push, el before). <ancla>: un commit de dev
fijado en el workflow, antecesor de HEAD. El cuerpo del PR sale del evento (GITHUB_EVENT_NAME y
GITHUB_EVENT_PATH), nunca de env:, que el log imprime. Solo biblioteca estándar y git; lee los objetos de
git, nunca el árbol de trabajo, con GIT_ATTR_SOURCE en el árbol vacío: ningún .gitattributes del cambio
(-diff, binary, whitespace) altera lo que se revisa. Alcance: 0.2-app y el workflow. Es una red contra
descuidos, no un cortafuegos: lo vigila REA. Error (sale con 1), en el árbol de HEAD y en cada commit
desde la base y desde el ancla (lo que entró en dev sin un run en verde se vuelve a revisar):
 0. rutas con comillas, barras invertidas o caracteres de control (se cuentan sin imprimirlas);
 1. lo que no es un fichero normal 100644: enlaces, submódulos y ejecutables (los scripts van con bash
    o python3 -I);
 2. lo que nunca se sube (Reglas comunes, sección 8): .env, claves, volcados, bases, tarballs, ficheros
    de secretos y listas piloto de /run/uonify, overlays Dockerfile.*-overlay, <nombre>.dockerignore
    (le ganaría al .dockerignore del contexto) y migrations/ o .sql en platform (D4: las migraciones solo
    vienen del puente); y los binarios;
 3. git diff --check y más de 500 líneas en lo que cambia desde la base (salvo los ficheros *.lock);
 4. patrones de secreto en el árbol de HEAD y en las líneas que añade cada commit, salvo la lista
    cerrada de <excepciones> («ruta:línea:sha256 del texto de la línea»); solo se enseña fichero:línea;
 5. patrones de secreto en los mensajes de commit y en el cuerpo del PR;
 6. congelación (README de 0.2-app, «Reglas»), desde el ancla: ningún cambio en app/, tests/, tools/ ni
    requirements.lock, salvo cambiar solo la línea 6 de app/admin_set_password.py por el ejemplo con el
    buzón genérico; y migrations.lock fija las 140 migraciones que corren en DEV;
 7. app/database.py con otro sha256 que el de la réplica de migrate() del puente;
 8. en el workflow: «${{» fuera de un valor de env:, if, group, cancel-in-progress, role-session-name,
    path o base, o dentro del valor de un run:; sin permissions: {} arriba; id-token fuera de los jobs
    migraciones e imagen (F1.5b) o un permiso de escritura; un disparador pull_request_target, workflow_run,
    workflow_call o *_dispatch.
Aviso, sin parar: líneas añadidas con password, secret o token y correos fuera de los dominios
reservados (fichero:línea), cada excepción nueva de <excepciones> (la revisa ciberseguridad) y un cambio
de migrations.lock (REA revisa las migraciones nuevas).
"""
import hashlib
import json
import os
import re
import subprocess
import sys

# Árbol vacío de git (git ≥ 2.40): los atributos se leen de ahí y no de los .gitattributes del checkout.
os.environ['GIT_ATTR_SOURCE'] = '4b825dc642cb6eb9a060e54bf8d69288fbee4904'
B0 = 'backend/modules/0-uonify/0.2-app'
WORKFLOW = '.github/workflows/uonify-backend-ci.yml'
ALCANCE = (B0, WORKFLOW)
CONGELADO = tuple(f'{B0}/{p}' for p in ('app', 'tests', 'tools', 'requirements.lock'))
EXCEPCION_LINEA_6 = f'{B0}/app/admin_set_password.py'
# El ejemplo de uso con el buzón genérico de app/admin_setup.py:7 (README de 0.2-app, Pendientes); el correo
# se monta al vuelo para que el aviso de correos no salte en este fichero.
LINEA_6 = '    python -m app.admin_set_password --email persona' + '@uonify.com'
# Las 140 migraciones que corren en DEV (hasta 143_erp_connections.sql): hasta cerrar F1.8, migrations.lock
# solo puede cambiar de commit a otro con el mismo conjunto. Se quitan en un PR propio con la congelación.
LOCK_DEV = {'ficheros': '140', 'ultima': '143_erp_connections.sql',
            'huella': 'd0d768cec2a4535e6a88f9a450558ded3b11263077a37ca2e484a7c8dedf153b'}
EXCEPCIONES = f'{B0}/ci/excepciones-secretos.lst'
BLOQUEO = re.compile(r'(^|/)[^/]+\.lock$')
RARA = re.compile(r'["\\\x00-\x1f\x7f]')
PROHIBIDO = re.compile(
    r'(^|/)\.env($|\.)|\.(pem|key|p12|pfx|jks|keystore|sql|dump|pgdump|db|sqlite3?|bak|tar|tgz)(\.(gz|bz2|xz|zip|7z))?$'
    r'|(^|/)(google-oauth\.json|encryption-key|postgres-password|stripe-test-[^/]*|stripe-webhook-secret'
    r'|amazon-client-secret|amazon-config\.json|jev-api-key|\.?pgpass|client_secret[^/]*\.json'
    r'|[^/]*-pilot-users\.json|live-(adk|gateway)-users\.json|semantic-model-pilot\.json'
    r'|creative-clips-only-rate-snapshots\.json|Dockerfile\.[^/]*-overlay|[^/]+\.dockerignore)$'
    rf'|^{re.escape(B0)}/migrations(/|$)')
EJEMPLO = re.compile(r'\.env\.example$')
# Los de la sección 8, con corchetes para que este fichero no se detecte a sí mismo (como la CI de la web).
DURO = (r'(AKIA|ASIA)[0-9A-Z]{16}|AIza[0-9A-Za-z_-]{35}|GOCSPX[-]|ya29[.]|1//0[0-9A-Za-z_-]{20}|(sk|rk)_live_'
        r'|whsec[_]|gh[pousr]_[0-9A-Za-z]{36}|github[_]pat[_]|eyJ[0-9A-Za-z_-]{20,}[.]eyJ|PRIVATE[ ]KEY')
SECRETO = re.compile(DURO + r'|(sk|rk)_test_')
REVISAR = re.compile('password|secret|token', re.I)
CORREO = re.compile(r'[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z][A-Za-z]+')
RESERVADO = re.compile(r'@([a-z0-9-]+\.)*(example|test|invalid|localhost)$|@example\.(com|net|org)$')
HUNK = re.compile(rb'@@ -[0-9]+(?:,[0-9]+)? \+([0-9]+)(?:,[0-9]+)? @@')
RUN = re.compile(r'(-\s+)?(?:run|"run"|\'run\')\s*:\s*(.*)$')
EXPRESION = r"\$\{\{ [a-z0-9_.|=' -]+ \}\}"
PERMITIDA = re.compile(r'\s*(?:-\s+)?(?:[A-Z][A-Z0-9_]*|if|group|cancel-in-progress|role-session-name|path|base): '
                       rf'[^$\n]*{EXPRESION}(?:[^$\n]*{EXPRESION})*[^$\n]*')
DISPARADOR = re.compile(r'\b(pull_request_target|workflow_run|workflow_call|workflow_dispatch|repository_dispatch)\b')

dichos, estado, usadas = set(), {'fallo': False}, set()


def anota(nivel, mensaje, fichero=None, linea=None):
    donde = ','.join(x for x in (f'file={fichero}' if fichero else '', f'line={linea}' if linea else '') if x)
    texto = f'::{nivel} {donde}::{mensaje}' if donde else f'::{nivel}::{mensaje}'
    if texto not in dichos:
        dichos.add(texto)
        print(texto)
    if nivel == 'error':
        estado['fallo'] = True


def git(*args, entrada=None):
    return subprocess.run(('git', '-c', 'core.quotePath=false', *args), input=entrada, check=True,
                          stdout=subprocess.PIPE).stdout


def blobs(objetos):
    """{objeto: bytes} con un solo git cat-file --batch."""
    objetos = sorted(set(objetos))
    if not objetos:
        return {}
    lote, datos, posicion = git('cat-file', '--batch', entrada=''.join(o + '\n' for o in objetos).encode()), {}, 0
    for objeto in objetos:
        fin = lote.index(b'\n', posicion)
        nombre, _, tamano = lote[posicion:fin].decode('ascii').split(' ')
        datos[nombre] = lote[fin + 1:fin + 1 + int(tamano)]
        posicion = fin + 2 + int(tamano)
    return datos


def arbol(commit):
    """[(modo, tipo, objeto, ruta)] del alcance en el commit."""
    salida = []
    for registro in git('ls-tree', '-r', '-z', commit, '--', *ALCANCE).split(b'\0'):
        if registro:
            cabecera, ruta = registro.split(b'\t', 1)
            salida.append((*cabecera.decode('ascii').split(' '), ruta.decode('utf-8', 'replace')))
    return salida


def cambios(commit):
    """[(modo nuevo, objeto nuevo, estado, ruta)] de un commit (contra su padre o el árbol vacío)."""
    partes = git('diff-tree', '-r', '-z', '--no-renames', '--root', '--no-commit-id', commit, '--',
                 *ALCANCE).split(b'\0')
    salida = []
    for cabecera, ruta in zip(partes[0::2], partes[1::2]):
        if cabecera.startswith(b':'):
            _, modo, _, objeto, letra = cabecera[1:].decode('ascii').split(' ')
            salida.append((modo, objeto, letra, ruta.decode('utf-8', 'replace')))
    return salida


def anadidas(diff):
    """[(ruta, número, bytes)] de las líneas que añade un diff unificado con -U0."""
    salida, ruta, numero, en_cabecera = [], None, 0, False
    for linea in diff.split(b'\n'):
        if linea.startswith(b'diff --git '):
            ruta, en_cabecera = None, True
        elif en_cabecera and linea.startswith(b'+++ '):
            ruta = linea[6:].decode('utf-8', 'replace').rstrip('\t') if linea.startswith(b'+++ b/') else None
        elif linea.startswith(b'@@ '):
            coincide = HUNK.match(linea)
            if not coincide:
                anota('error', 'Cabecera de diff no reconocida: no se puede revisar el cambio')
                return salida
            numero, en_cabecera = int(coincide.group(1)), False
        elif not en_cabecera and linea.startswith(b'+') and ruta is not None:
            salida.append((ruta, numero, linea[1:]))
            numero += 1
    return salida


def lineas(datos):
    return datos.count(b'\n') + (1 if datos and not datos.endswith(b'\n') else 0)


def busca_secretos(donde, ruta, numero, crudo, excepciones):
    if SECRETO.search(crudo.decode('utf-8', 'replace')):
        clave = f'{ruta}:{numero}:{hashlib.sha256(crudo).hexdigest()}'
        usadas.add(clave)
        if clave not in excepciones:
            anota('error', f'Patrón de secreto en {donde} (sección 8): no se sube', ruta, numero)


def expresiones_en_run(texto):
    """Líneas del workflow con «${{» en el valor de un run: (en línea, en un bloque | o > o en las líneas que
    siguen más sangradas: un escalar de varias líneas, con o sin comillas)."""
    malas, sangria = [], None
    for numero, linea in enumerate(texto.split('\n'), 1):
        cuerpo = linea.lstrip(' ')
        nivel = len(linea) - len(cuerpo)
        if sangria is not None and (not cuerpo.strip() or nivel > sangria):
            if '${{' in linea:
                malas.append(numero)
            continue
        sangria, coincide = None, RUN.match(cuerpo)
        if coincide:
            sangria = nivel + len(coincide.group(1) or '')
            if '${{' in coincide.group(2):
                malas.append(numero)
    return malas


def disciplina(texto):
    """[(línea, mensaje)]: expresiones fuera de un valor permitido, permisos y disparadores del workflow."""
    malas, seccion, trabajo = [], None, None
    if not re.search(r'^permissions: \{\}[ \t]*$', texto, re.M):
        malas.append((1, 'Falta permissions: {} a nivel de workflow (condición F1.5 de ciberseguridad)'))
    for numero, linea in enumerate(texto.split('\n'), 1):
        if '${{' in linea and not PERMITIDA.fullmatch(linea):
            malas.append((numero, 'Expresión ${{ }} fuera de un valor de env:, if, group, cancel-in-progress, '
                                  'role-session-name, path o base: los datos del evento van por env:'))
        if not linea.strip() or linea.lstrip().startswith('#'):
            continue
        arriba, job = re.match(r'([A-Za-z_-]+):', linea), re.fullmatch(r'  ([A-Za-z0-9_-]+):\s*', linea)
        if arriba:
            seccion, trabajo = arriba.group(1), None
        elif seccion == 'jobs' and job:
            trabajo = job.group(1)
        token = re.match(r'\s*id-token\s*:', linea)
        libre = token and trabajo in ('migraciones', 'imagen')
        if (token or re.match(r'\s*[a-z-]+\s*:\s*write\s*$', linea)) and not libre:
            malas.append((numero, 'id-token solo en los jobs migraciones e imagen, y ninguna otra escritura (F1.5b)'))
        if re.search(r'\b(write-all|read-all)\b', linea) or DISPARADOR.search(linea):
            malas.append((numero, 'Permisos globales o disparador no admitidos: solo PR y push a dev'))
    return malas


def cuerpo_pr():
    if os.environ.get('GITHUB_EVENT_NAME') != 'pull_request':
        return ''
    with open(os.environ['GITHUB_EVENT_PATH'], encoding='utf-8') as fichero:
        return (json.load(fichero).get('pull_request') or {}).get('body') or ''


def lista_commits(*desde):
    """Commits sin fusiones que tocan el alcance desde cada punto, sin repetir y en el orden de rev-list."""
    vistos = []
    for punto in desde:
        for commit in git('rev-list', '--no-merges', '--full-history', f'{punto}..HEAD', '--',
                          *ALCANCE).decode('ascii').split():
            if commit not in vistos:
                vistos.append(commit)
    return vistos


def congelacion(ancla, contenido, por_ruta):
    partes = git('diff', '--name-status', '-z', '--no-renames', ancla, 'HEAD', '--', *CONGELADO).split(b'\0')
    for letra, ruta in zip(partes[0::2], partes[1::2]):
        letra, ruta = letra.decode('ascii'), ruta.decode('utf-8', 'replace')
        cabeceras = [x for x in git('diff', '-U0', ancla, 'HEAD', '--', ruta).split(b'\n') if x.startswith(b'@@ ')]
        nuevas = contenido.get(por_ruta.get(ruta, ''), b'').split(b'\n')
        if ruta == EXCEPCION_LINEA_6 and letra == 'M' and len(cabeceras) == 1 \
                and cabeceras[0].startswith(b'@@ -6 +6 @@') and len(nuevas) > 5 and nuevas[5] == LINEA_6.encode():
            anota('notice', 'Cambio solo en la línea 6, por el ejemplo con el buzón genérico: la excepción de la '
                            'regla de congelación', ruta)
        else:
            anota('error', 'Congelado hasta cerrar F1.8: ningún cambio en app/, tests/, tools/ ni requirements.lock '
                           'desde el ancla (README de 0.2-app, «Reglas»)', ruta)
    objeto = por_ruta.get(f'{B0}/migrations.lock')
    if objeto:
        texto = contenido.get(objeto, b'').decode('ascii', 'replace')
        campos = dict(linea.split('=', 1) for linea in texto.splitlines() if '=' in linea)
        if any(campos.get(clave) != valor for clave, valor in LOCK_DEV.items()):
            anota('error', 'Congelado hasta cerrar F1.8: migrations.lock tiene que fijar las 140 migraciones de DEV '
                           '(hasta 143_erp_connections.sql, huella d0d768cec2a4…)', f'{B0}/migrations.lock')


def main():
    if len(sys.argv) != 5 or not re.fullmatch(r'[0-9a-f]{40}', sys.argv[1]) \
            or not re.fullmatch(r'[0-9a-f]{64}', sys.argv[3]) or not re.fullmatch(r'[0-9a-f]{40}', sys.argv[4]):
        print('uso: comprobaciones.py <base: 40 hex> <excepciones> <sha256 de app/database.py> <ancla: 40 hex>',
              file=sys.stderr)
        return 2
    base, ruta_excepciones, sha_database, ancla = sys.argv[1:]
    if subprocess.run(('git', 'merge-base', '--is-ancestor', ancla, 'HEAD')).returncode:
        anota('error', f'El ancla {ancla[:12]} no es antecesora de HEAD (¿historia reescrita?): no se puede revisar')
        return 1
    with open(ruta_excepciones, encoding='utf-8') as fichero:
        excepciones = {x.strip() for x in fichero if x.strip() and not x.startswith('#')}
    if any(not re.fullmatch(r'[^:]+:[1-9][0-9]*:[0-9a-f]{64}', x) for x in excepciones):
        anota('error', f'{ruta_excepciones}: cada línea es «ruta:línea:sha256»')
    cabeza = arbol('HEAD')
    commits = lista_commits(base, ancla)
    por_commit = [(c, cambios(c)) for c in commits]
    rutas = {r for *_, r in cabeza} | {r for _, lista in por_commit for *_, r in lista}
    raras = sum(1 for r in rutas if RARA.search(r))
    if raras:
        anota('error', f'{raras} rutas con comillas, barras invertidas o caracteres de control: no se admiten')
        return 1
    contenido = blobs([o for _, t, o, _ in cabeza if t == 'blob']
                      + [o for _, lista in por_commit for m, o, letra, _ in lista if letra != 'D' and m != '160000'])
    # 1 y 2: tipo, modo, nombre y binarios, en HEAD y en cada commit.
    revisar = [('HEAD', m, o, r) for m, _, o, r in cabeza]
    revisar += [(f'el commit {c[:7]}', m, o, r) for c, lista in por_commit for m, o, letra, r in lista if letra != 'D']
    for donde, modo, objeto, ruta in revisar:
        if modo != '100644':
            anota('error', f'Modo {modo} en {donde}: solo ficheros normales 100644 (sin enlaces, submódulos ni '
                           'ejecutables)', ruta)
        if PROHIBIDO.search(ruta) and not EJEMPLO.search(ruta):
            anota('error', f'Este fichero no se sube nunca (sección 8; migraciones solo del puente, D4) ({donde})', ruta)
        if b'\0' in contenido.get(objeto, b'')[:8000]:
            anota('error', f'Binario en {donde}: no se sube (sección 8)', ruta)
    # 3. git diff --check y 500 líneas en lo que cambia.
    comprobado = subprocess.run(('git', '-c', 'core.quotePath=false', 'diff', '--check', base, 'HEAD', '--',
                                 *ALCANCE), stdout=subprocess.PIPE)
    for linea in comprobado.stdout.decode('utf-8', 'replace').splitlines():
        coincide = re.match(r'([^+][^:]*):([0-9]+): (.*)$', linea)
        if coincide:
            anota('error', coincide.group(3), coincide.group(1), coincide.group(2))
    por_ruta = {r: o for _, _, o, r in cabeza}
    for ruta in git('diff', '--name-only', '-z', '--no-renames', '--diff-filter=d', base, 'HEAD', '--',
                    *ALCANCE).decode('utf-8', 'replace').split('\0'):
        datos = contenido.get(por_ruta.get(ruta, ''), b'')
        if ruta and not BLOQUEO.search(ruta) and b'\0' not in datos[:8000] and lineas(datos) > 500:
            anota('error', f'{lineas(datos)} líneas: el máximo es 500 (sección 3, D3)', ruta)
    # 4. Secretos: árbol de HEAD y líneas añadidas por cada commit.
    for _, tipo, objeto, ruta in cabeza:
        if tipo == 'blob' and b'\0' not in contenido.get(objeto, b'')[:8000]:
            for numero, crudo in enumerate(contenido[objeto].split(b'\n'), 1):
                busca_secretos('HEAD', ruta, numero, crudo, excepciones)
    for sobra in sorted(excepciones - usadas):
        anota('warning', f'Excepción de secreto que ya no coincide con nada: quitarla de la lista ({sobra.rsplit(":", 1)[0]})')
    for c in commits:
        diff = git('diff-tree', '-p', '-U0', '--no-renames', '--root', '--no-commit-id', '--no-color', '--no-ext-diff',
                   '--no-textconv', '--src-prefix=a/', '--dst-prefix=b/', c, '--', *ALCANCE)
        for ruta, numero, crudo in anadidas(diff):
            busca_secretos(f'el commit {c[:7]}', ruta, numero, crudo, excepciones)
    # Avisos sobre lo que añade el cambio entero: se revisan a mano.
    diff = git('diff', '-U0', '--no-renames', '--no-color', '--no-ext-diff', '--no-textconv', '--src-prefix=a/',
               '--dst-prefix=b/', base, 'HEAD', '--', *ALCANCE)
    revisables = []
    for ruta, numero, crudo in anadidas(diff):
        texto = crudo.decode('utf-8', 'replace')
        if REVISAR.search(texto):
            revisables.append(f'{ruta}:{numero}')
        if any(not RESERVADO.search(c.lower()) for c in CORREO.findall(texto)):
            anota('warning', 'Correo fuera de los dominios reservados: solo valen buzones genéricos (sección 8)',
                  ruta, numero)
        if ruta == EXCEPCIONES and texto.strip() and not texto.startswith('#'):
            anota('warning', 'Excepción nueva del escaneo de secretos: ciberseguridad la revisa antes de fusionar '
                             '(C-F13·1)', ruta, numero)
    if revisables:
        print('\n'.join('  revisar ' + r for r in revisables))
        anota('warning', f'{len(revisables)} líneas añadidas con password, secret o token: revisarlas (sección 8)')
    # 5. Mensajes de commit y cuerpo del PR.
    textos = git('log', '--format=%B', f'{base}..HEAD').decode('utf-8', 'replace') + '\n' + cuerpo_pr()
    if SECRETO.search(textos):
        anota('error', 'Patrón de secreto en un mensaje de commit o en el cuerpo del PR (sección 8)')
    correos = [c for c in CORREO.findall(textos) if not RESERVADO.search(c.lower())]
    if correos:
        anota('warning', f'{len(correos)} correos fuera de los dominios reservados en los mensajes o en el PR: revisarlos')
    # 6. Congelación de app/, tests/, tools/, requirements.lock y las migraciones, desde el ancla.
    congelacion(ancla, contenido, por_ruta)
    # 7. app/database.py es la réplica de migrate() que fija el puente de database.
    objeto = por_ruta.get(f'{B0}/app/database.py')
    if not objeto or hashlib.sha256(contenido.get(objeto, b'')).hexdigest() != sha_database:
        anota('error', 'app/database.py no tiene el sha256 de la réplica de migrate() del puente: se cambian los dos '
                       'el mismo día (README de database 0.2-app)', f'{B0}/app/database.py')
    # 8. Expresiones, permisos y disparadores del workflow.
    if WORKFLOW in por_ruta:
        texto = contenido[por_ruta[WORKFLOW]].decode('utf-8', 'replace')
        for numero in expresiones_en_run(texto):
            anota('error', 'Expresión ${{ }} dentro de run: los datos del evento van por env:', WORKFLOW, numero)
        for numero, mensaje in disciplina(texto):
            anota('error', mensaje, WORKFLOW, numero)
    if subprocess.run(('git', 'diff', '--quiet', base, 'HEAD', '--', f'{B0}/migrations.lock')).returncode:
        anota('notice', 'migrations.lock cambia: el puente tiene que haber publicado ese commit y REA revisa las '
                        'migraciones nuevas (ficha, migraciones-nuevas/)', f'{B0}/migrations.lock')
    print(f'Comprobaciones: {len(cabeza)} ficheros en HEAD y {len(commits)} commits desde {base[:12]} y el ancla '
          f'{ancla[:12]}: ' + ('con errores' if estado['fallo'] else 'sin errores'))
    return 1 if estado['fallo'] else 0


if __name__ == '__main__':
    sys.exit(main())
