"""Pruebas de la herramienta de medida (F2, I1a), sin red, docker ni AWS.

- medida/herramienta.Dockerfile: la misma base que el motor y la API, por digest; el snapshot de Debian con fecha
  fija (igual o posterior al 06-10-2026 de la base) en https, y la versión de cada paquete de ffmpeg; sin contexto
  (ni COPY ni ADD) y sin root.
- Las claves de la caché, LITERALES en los dos workflows, son la arquitectura y los 16 primeros hex del sha256 del
  Dockerfile: si cambia el Dockerfile y no la clave, esta prueba falla. actions/cache fijado por SHA (v6.1.0).
- Nada de esto entra en la imagen del motor: ni el Dockerfile del motor ni el contexto del job imagen llevan nada
  de medida/, el motor no instala ffmpeg y ningún módulo de la imagen importa los de medida/.
- uonify-montaje-herramienta.yml: sin id-token ni escrituras, con ci/reglas.py en verde, la autoprueba en arm64
  y en x64 y, desde I1b-1a, el job lienzos (x64, detrás del job x64, solo restaura su caché) con la autoprueba de
  E2; desde I1b-1b, también el job lienzos4k, igual, con el bloque del 4K. En el job medida: la caché antes de las
  entradas y guardarla después, solo si no estaba.
- lienzos4k es lienzos línea a línea, salvo sus nombres, el run de su autoprueba y su informe. En los dos workflows,
  cada acción fijada por SHA y con su versión, una sola por acción; en el de la herramienta, un plazo en cada job y
  en cada paso, y cada checkout con persist-credentials: false.
- herramienta.sh con un docker falso: de la caché si la etiqueta casa; si no, construye y guarda; 3 intentos y
  para; y cada docker run sin red, sin bajar nada, de solo lectura y sin capacidades, y cada rama sale con el código
  de su docker run (P-B y P-C de la relectura de 6d6f985). Sin argumentos sale con 2, sin llamar a docker, y su uso
  nombra autoprueba-e2 lienzos (I1b-1a), autoprueba-e2 4k (I1b-1b) y, desde I1b-2a, autoprueba-e2 tintes|conocidas
  (líneas 3 a 11), que corren autoprueba_tintes.py («clips» sigue sin valer).
- Desde I1b-2a, el job tintes (x64, detrás del job x64, solo restaura su caché; su forma, en
  tests/test_autoprueba_tintes.py) y, en cada job del workflow de la herramienta (B2 de la relectura de #59), la
  guarda literal de RUNNER_ENVIRONMENT (sin un if: suyo), el if: del fork y ningún continue-on-error, en una línea o
  plegados.
"""
import hashlib
import pathlib
import re
import subprocess
import tempfile
import unittest

from test_ci import AQUI, FLUJO, REGLAS, falso
from test_ci_caso import pasos

MEDIDA = AQUI / 'medida'
RECETA = MEDIDA / 'herramienta.Dockerfile'
HERRAMIENTA = FLUJO.parent / 'uonify-montaje-herramienta.yml'
SHA = hashlib.sha256(RECETA.read_bytes()).hexdigest()
CACHE = 'actions/cache/{}@55cc8345863c7cc4c66a329aec7e433d2d1c52a9 # v6.1.0'
NUEVOS = ('casos.py', 'vectores.py', 'sondas.py', 'criterio.py', 'audio.py', 'autoprueba.py', 'veredicto.py',
          'herramienta.sh', 'herramienta.Dockerfile', 'documento.py', 'keepalive.sh', 'autoprueba_e2.py',
          'modelo_color.py', 'autoprueba_4k.py', 'separabilidad.py', 'autoprueba_tintes.py')
VERSION = '7:7.1.5-0+deb13u1'
# La guarda y el if: de cada job del workflow de la herramienta, unidos (en una línea o plegados: valor_yaml()).
GUARDA = ('[ "${RUNNER_ENVIRONMENT:-}" = github-hosted ] || { echo "::error::Este workflow solo corre en runners '
          'alojados por GitHub."; exit 1; }')
IF_FORK = ("github.event_name == 'push' || (github.event_name == 'pull_request' && "
           "github.event.pull_request.head.repo.full_name == github.repository)")


def trabajo(texto, nombre):
    """El texto del job nombre (de su cabecera a la del siguiente; los nombres pueden llevar cifras)."""
    return re.search(rf'\n  {nombre}:\n(.*?)(?=\n  [a-z0-9]+:\n|\Z)', texto, re.S).group(1)


def sin_comentarios(texto):
    return '\n'.join(x for x in texto.split('\n') if not x.lstrip().startswith('#'))


def valor_yaml(texto, clave):
    """El valor de la primera clave de texto (con su sangría: «    if»), como lo leen YAML y bash en estos workflows: en
    una línea, sin las comillas simples de fuera; plegado (>-), sus líneas unidas por un espacio; literal (|), sus
    líneas, y una barra al final de una la une con la siguiente (como bash)."""
    lineas = texto.split('\n')
    i = next(n for n, x in enumerate(lineas) if x.startswith(clave + ': '))
    sangria, valor = len(clave) - len(clave.lstrip()), lineas[i][len(clave) + 2:]
    if valor not in ('>-', '|'):
        return valor[1:-1] if valor[:1] == valor[-1:] == "'" else valor
    cuerpo = []
    for linea in lineas[i + 1:]:
        if linea.strip() and len(linea) - len(linea.lstrip()) <= sangria:
            break
        cuerpo.append(linea.strip())
    if valor == '>-':
        return ' '.join(x for x in cuerpo if x)
    return re.sub(r'\\\n', '', '\n'.join(cuerpo).strip())


class Receta(unittest.TestCase):
    def test_base_snapshot_y_versiones_fijas(self):
        texto = RECETA.read_text(encoding='utf-8')
        base = re.findall(r'^FROM (\S+)', texto, re.M)
        motor = re.findall(r'^FROM (\S+)', (AQUI / 'Dockerfile').read_text(encoding='utf-8'), re.M)
        api = re.findall(r'^FROM (\S+)', (AQUI.parents[1] / 'Dockerfile').read_text(encoding='utf-8'), re.M)
        self.assertEqual(len(base), 1)
        self.assertRegex(base[0], r'^docker\.io/library/python:3\.12-slim@sha256:[0-9a-f]{64}$')
        self.assertEqual({base[0]}, set(motor), 'la base del motor')
        self.assertEqual([base[0]], api, 'la de la API')
        fecha = re.findall(r'\bs=([0-9]{8}T[0-9]{6}Z);', texto)
        self.assertEqual(len(fecha), 1)
        self.assertGreaterEqual(fecha[0], '20261006T000000Z', 'igual o posterior a la base')
        self.assertEqual(sorted(set(re.findall(r'https://snapshot\.debian\.org/archive/(debian(?:-security)?)/\$s/',
                                               texto))), ['debian', 'debian-security'])
        self.assertIn(f"v={VERSION};", texto)
        paquetes = re.findall(r'([a-z0-9]+)=\$v', texto)
        self.assertEqual(sorted(paquetes), sorted(['ffmpeg', 'libavcodec61', 'libavdevice61', 'libavfilter10',
                                                   'libavformat61', 'libavutil59', 'libpostproc58', 'libswresample5',
                                                   'libswscale8']))
        self.assertIn('Acquire::Check-Valid-Until=false', texto)
        self.assertIn('--no-install-recommends', texto)
        self.assertNotRegex(texto, r'^(COPY|ADD) ', 'sin contexto')
        self.assertNotIn('deb.debian.org', sin_comentarios(texto), 'sin plan B que cambie de versión')
        self.assertRegex(texto, r'(?m)^USER 10001:10001$')
        self.assertNotRegex(texto, r'(?m)^# syntax=')


class Cache(unittest.TestCase):
    def claves(self, texto):
        return re.findall(r'\n          key: (\S+)\n', texto)

    def test_claves_literales_atadas_al_dockerfile(self):
        herramienta, flujo = HERRAMIENTA.read_text(encoding='utf-8'), FLUJO.read_text(encoding='utf-8')
        self.assertEqual(self.claves(trabajo(herramienta, 'arm64')), [f'uonify-herramienta-arm64-{SHA[:16]}'] * 2)
        self.assertEqual(self.claves(trabajo(herramienta, 'x64')), [f'uonify-herramienta-x64-{SHA[:16]}'] * 2)
        for job in ('lienzos', 'lienzos4k', 'tintes'):
            self.assertEqual(self.claves(trabajo(herramienta, job)), [f'uonify-herramienta-x64-{SHA[:16]}'],
                             f'{job}: solo restaura la caché que deja el job x64')
        self.assertEqual(self.claves(trabajo(flujo, 'medida')), [f'uonify-herramienta-x64-{SHA[:16]}'] * 2)
        self.assertEqual(self.claves(trabajo(flujo, 'imagen')) + self.claves(trabajo(flujo, 'pruebas')), [])
        for texto in (herramienta, flujo):
            for linea in re.findall(r'uses: actions/cache\S*.*', texto):
                self.assertIn(linea[len('uses: '):], (CACHE.format('restore'), CACHE.format('save')))
            self.assertNotRegex(texto, r'key: .*\$\{\{', 'clave literal')

    def test_el_job_medida_restaura_antes_y_guarda_despues(self):
        medida = trabajo(FLUJO.read_text(encoding='utf-8'), 'medida')
        nombres = [x.split('\n')[0] for x in pasos(medida)]
        orden = [nombres.index(x) for x in ('Herramienta de medida desde la caché de x64',
                                             'Entradas del caso, antes de las credenciales',
                                             'Herramienta de medida a la caché de x64 (si no estaba)',
                                             'Credenciales de AWS por OIDC (uonify-dev-gha-montaje, 1 h)')]
        self.assertEqual(orden, sorted(orden))
        guardar = pasos(medida)[orden[2]]
        self.assertIn("if: env.ACCION == 'caso' && steps.herramienta.outputs.cache-hit != 'true'", guardar)
        entradas = pasos(medida)[orden[1]]
        for orden_ in ('medida/herramienta.sh" construir "$RUNNER_TEMP/herramienta"',
                       'medida/herramienta.sh" vectores "$CASO" "$RUNNER_TEMP/caso"',
                       'medida/caso.py" preparar "$CASO" "$RUNNER_TEMP/caso"'):
            self.assertIn(orden_, entradas)


class FueraDelMotor(unittest.TestCase):
    def test_nada_entra_en_la_imagen_del_motor(self):
        receta = (AQUI / 'Dockerfile').read_text(encoding='utf-8')
        copias = ' '.join(re.findall(r'^COPY (.*)$', receta, re.M))
        for nombre in NUEVOS:
            self.assertNotIn(nombre, copias)
        self.assertNotIn('medida', copias)
        self.assertNotRegex(receta, r'apt-get|ffmpeg|ffprobe', 'el motor no instala ffmpeg')
        flujo = FLUJO.read_text(encoding='utf-8')
        contexto = re.search(r'archive --format=tar "HEAD:\$MOTOR" (.*?) \| tar -x', flujo, re.S).group(1)
        self.assertFalse(set(contexto.replace('\\\n', ' ').split()) & set(NUEVOS))
        self.assertNotIn('medida/', contexto)
        for modulo in AQUI.glob('*.py'):
            importa = set(re.findall(r'^\s*(?:import|from) (\w+)', modulo.read_text(encoding='utf-8'), re.M))
            self.assertFalse(importa & {x[:-3] for x in NUEVOS if x.endswith('.py')}, modulo.name)

    def test_workflow_de_la_herramienta(self):
        texto = HERRAMIENTA.read_text(encoding='utf-8')
        self.assertRegex(texto, r'(?m)^permissions: \{\}$')
        self.assertNotIn('id-token', sin_comentarios(texto))
        self.assertNotIn('aws-actions', texto)
        self.assertNotRegex(texto, r'(?m)^\s+[a-z-]+: write\s*$')
        self.assertEqual(re.findall(r'(?m)^  ([a-z0-9]+):$', texto.split('\njobs:\n', 1)[1]),
                         ['arm64', 'x64', 'lienzos', 'lienzos4k', 'tintes'])
        self.assertEqual((texto.count('runs-on: ubuntu-24.04-arm'), texto.count('runs-on: ubuntu-24.04\n')), (1, 4))
        self.assertEqual(texto.count('medida/herramienta.sh" autoprueba "$RUNNER_TEMP/autoprueba"'), 2)
        self.assertEqual(texto.count('\n          persist-credentials: false\n'), 5)
        # x64, detrás del job x64 (su caché), con la autoprueba de E2: lienzos (1080p) y lienzos4k (4K, I1b-1b).
        for job, bloque, carpeta, informe in (('lienzos', 'lienzos', 'autoprueba-e2', 'autoprueba-e2.json'),
                                              ('lienzos4k', '4k', 'autoprueba-4k', 'autoprueba-4k.json')):
            texto_job = trabajo(texto, job)
            for linea in ('\n    needs: x64\n', '\n    runs-on: ubuntu-24.04\n', '\n    timeout-minutes: 45\n',
                          '\n    permissions:\n      contents: read\n',
                          f'\n        run: bash "$MOTOR/medida/herramienta.sh" autoprueba-e2 {bloque} '
                          f'"$RUNNER_TEMP/{carpeta}" >> "$GITHUB_STEP_SUMMARY"\n',
                          f'\n          path: ${{{{ runner.temp }}}}/{carpeta}/{informe}\n',
                          f'\n          name: uonify-montaje-autoprueba-{bloque}\n'):
                self.assertIn(linea, texto_job, job)
            self.assertNotIn('actions/cache/save', texto_job, f'{job}: la caché la guarda el job x64')
        fallos, admitidas = REGLAS.revisar(REGLAS.cargar_comprobaciones(AQUI.parents[1] / 'ci'), AQUI, HERRAMIENTA)
        self.assertEqual((fallos, admitidas), ([], []))
        self.assertLessEqual(len(FLUJO.read_text(encoding='utf-8').split('\n')), 481, 'techo de ~480 líneas')


def clave(linea):
    """La sangría y la clave de YAML de una línea (con el «- » de un paso)."""
    return re.match(r' *(?:- )?(?:[a-z-]+:)?', linea).group(0)


def lineas_de_claves(paso):
    """Las líneas de sangría 8 de un paso (sus claves), con el valor de run: fuera: una de más se ve, la escriba como
    la escriba («if: false», «'if': false», «"if": false» o «if : false», que YAML y GitHub leen igual)."""
    return [re.sub(r'^( {8}run:).*$', r'\1', x) for x in paso.split('\n')[1:] if re.match(r' {8}\S', x)]


class Disciplina(unittest.TestCase):
    def test_cada_job_con_la_guarda_el_if_del_fork_y_sin_continue_on_error(self):
        """(B2 de la relectura de #59) En cada job del workflow de la herramienta: el primer paso es la guarda literal
        (RUNNER_ENVIRONMENT = github-hosted), sin más claves que su plazo y su run (un if: suyo la saltaría, también
        con la clave entre comillas: R2 de la relectura de 6d6f985), el if: es el del fork (un PR desde un fork no
        corre) y nada lleva continue-on-error. Los 4 de antes, en una línea; tintes, plegados (>- y |): unidos, lo
        mismo. Una copia rota (otra guarda, la guarda con un if: con comillas o sin ellas, otro if: o un
        continue-on-error en un job) no pasa."""
        texto = HERRAMIENTA.read_text(encoding='utf-8')
        jobs = re.findall(r'(?m)^  ([a-z0-9]+):$', texto.split('\njobs:\n', 1)[1])
        self.assertEqual(jobs, ['arm64', 'x64', 'lienzos', 'lienzos4k', 'tintes'])

        def malos(flujo):
            salida = []
            for job in jobs:
                texto_job = sin_comentarios(trabajo(flujo, job))
                guarda = pasos(texto_job)[0]
                if (valor_yaml(texto_job, '    if') != IF_FORK or 'continue-on-error' in texto_job
                        or not guarda.startswith('Guarda · solo en un runner alojado por GitHub\n')
                        or lineas_de_claves(guarda) != ['        timeout-minutes: 1', '        run:']
                        or valor_yaml(guarda, '        run') != GUARDA):
                    salida.append(job)
            return salida
        self.assertEqual(malos(texto), [])
        for job in jobs:
            plegado, texto_job = job == 'tintes', trabajo(texto, job)
            self.assertEqual(('\n    if: >-\n' in texto_job, '\n        run: |\n' in pasos(texto_job)[0]),
                             (plegado, plegado), job)
        sin_if, con_if = ('GitHub\n        timeout-minutes: 1\n        run: ',
                          'GitHub\n        if: false\n        timeout-minutes: 1\n        run: ')
        for roto, job in ((texto.replace('github-hosted ] \\', 'self-hosted ] \\'), 'tintes'),
                          (texto.replace(sin_if + '|', con_if + '|'), 'tintes'),  # la guarda con un if: suyo
                          (texto.replace(sin_if + "'[", con_if + "'[", 1), 'arm64'),
                          (texto.replace('\n      && github.event.pull_request.head', '\n      && true || github', 1),
                           'tintes'),
                          (texto.replace('  lienzos:\n    name:', '  lienzos:\n    continue-on-error: true\n    name:'),
                           'lienzos'),
                          (texto.replace("    if: github.event_name == 'push'", "    if: github.event_name != ''", 1),
                           'arm64')):
            self.assertEqual(malos(roto), [job])
        cabeza, x64 = texto.split('\n  x64:\n', 1)
        for escrita in ("'if': false", '"if": false', 'if : false'):  # R2: la guarda de x64 (en una línea)
            roto = cabeza + '\n  x64:\n' + x64.replace(sin_if + "'[", con_if.replace('if: false', escrita) + "'[", 1)
            self.assertEqual(malos(roto), ['x64'], escrita)

    def test_lienzos4k_es_lienzos_salvo_lo_suyo(self):
        """Sin comentarios y línea a línea (como K1 frente a R1 en test_casos_4k), solo cambian el nombre del job, el
        nombre y el run de la autoprueba, y el nombre del paso del informe, el del artefacto y su ruta: lienzos4k lleva
        las guardas, los SHA y los plazos de lienzos, y su informe, if: always() y 14 días."""
        texto = HERRAMIENTA.read_text(encoding='utf-8')
        lienzos, k = (sin_comentarios(trabajo(texto, job)).split('\n') for job in ('lienzos', 'lienzos4k'))
        self.assertEqual(len(k), len(lienzos))
        self.assertEqual([(clave(a), clave(b)) for a, b in zip(lienzos, k) if a != b],
                         [(x, x) for x in ('    name:', '      - name:', '        run:', '      - name:',
                                           '          name:', '          path:')])
        for job in ('lienzos', 'lienzos4k'):
            self.assertIn('\n      # E6: previsión en este runner, unos ', trabajo(texto, job), job)

    def test_acciones_por_sha_y_un_plazo_en_cada_paso(self):
        """En los dos workflows, cada uses: por SHA (40 hex) con su versión al lado (# vX.Y.Z), una sola por acción; y
        en el de la herramienta, un plazo en cada job y en cada paso y cada checkout sin credenciales guardadas."""
        versiones = {}
        for flujo in (HERRAMIENTA, FLUJO):
            usos = re.findall(r'(?m)^ +(?:- )?uses: (.*)$', flujo.read_text(encoding='utf-8'))
            self.assertTrue(usos, flujo.name)
            for uso in usos:
                hecho = re.fullmatch(r'([a-z0-9-]+/[a-z0-9/-]+)@([0-9a-f]{40}) # (v[0-9]+\.[0-9]+\.[0-9]+)', uso)
                self.assertIsNotNone(hecho, f'{flujo.name}: {uso}')
                versiones.setdefault(hecho.group(1), set()).add(hecho.group(2, 3))
        self.assertEqual([accion for accion, x in versiones.items() if len(x) > 1], [], 'una sola versión por acción')
        texto = HERRAMIENTA.read_text(encoding='utf-8')
        for job in re.findall(r'(?m)^  ([a-z0-9]+):$', texto.split('\njobs:\n', 1)[1]):
            texto_job = trabajo(texto, job)
            self.assertRegex(texto_job, r'\n    timeout-minutes: [0-9]+\n', job)
            self.assertEqual(texto_job.count('\n      - '), texto_job.count('\n      - name: '),
                             f'{job}: cada paso empieza por name (pasos() parte por él: uno sin name se pegaría al de '
                             'antes y heredaría su plazo)')
            for paso in pasos(texto_job):
                self.assertRegex(paso, r'\n        timeout-minutes: [0-9]+\n', f'{job}: {paso.splitlines()[0]}')
                if 'uses: actions/checkout@' in paso:
                    self.assertIn('\n          persist-credentials: false\n', paso, job)


DOCKER = '''case "$*" in
  *"Config.Labels"*) [ -f "$SIM/etiqueta" ] && cat "$SIM/etiqueta" || exit 1 ;;
  "image inspect --format {{.Id}} "*) echo "sha256:$(printf %064d 7)" ;;
  "image inspect docker.io/library/python"*) [ -f "$SIM/base" ] || exit 1 ;;
  "pull --quiet "*) touch "$SIM/base" ;;
  "load -q -i "*) cp "$4" "$SIM/etiqueta" ;;
  "save -o "*) cp "$SIM/etiqueta" "$3" ;;
  build*) cat > /dev/null; n=$(cat "$SIM/fallos" 2>/dev/null || echo 0)
          if [ "$n" -gt 0 ]; then echo $((n - 1)) > "$SIM/fallos"; exit 1; fi
          for x in "$@"; do case "$x" in uonify.herramienta.dockerfile=*) echo "${x#*=}" > "$SIM/etiqueta" ;; esac; done ;;
  run*ffmpeg*-version*) echo "ffmpeg version 7.1.5-0+deb13u1 Copyright (c) 2000-2026 the FFmpeg developers" ;;
  run*ffprobe*-version*) echo "ffprobe version 7.1.5-0+deb13u1 Copyright (c) 2007-2026 the FFmpeg developers" ;;
  run*) echo '{"veredicto": "PASA"}'; exit "$(cat "$SIM/codigo" 2> /dev/null || echo 0)" ;;
  *) echo "no simulado: $*" >&2; exit 125 ;;
esac'''


class Script(unittest.TestCase):
    def setUp(self):
        self.sim = pathlib.Path(tempfile.mkdtemp())
        self.addCleanup(__import__('shutil').rmtree, self.sim, True)
        self.bin = self.sim / 'bin'
        self.bin.mkdir()
        falso(self.bin, 'docker', DOCKER)
        falso(self.bin, 'sleep', 'true')

    def bash(self, *argumentos):
        entorno = {'PATH': f'{self.bin}:/bin:/usr/bin', 'SIM': str(self.sim), 'HOME': str(self.sim)}
        return subprocess.run(['bash', str(MEDIDA / 'herramienta.sh'), *argumentos], env=entorno,
                              capture_output=True, text=True, timeout=60)

    def llamadas(self):
        ruta = self.sim / 'llamadas'
        return ruta.read_text(encoding='utf-8').splitlines() if ruta.exists() else []

    def test_construye_guarda_y_despues_sale_de_la_cache(self):
        hecho = self.bash('construir', str(self.sim / 'cache'))
        self.assertEqual(hecho.returncode, 0, hecho.stderr)
        self.assertIn('### Herramienta de medida (construida en', hecho.stdout)
        self.assertIn('- ffmpeg version 7.1.5-0+deb13u1', hecho.stdout)
        self.assertIn('Snapshot de Debian 20261120T000000Z', hecho.stdout)
        self.assertEqual((self.sim / 'cache' / 'herramienta.tar').read_text().strip(), SHA)
        construir = [x for x in self.llamadas() if x.startswith('docker build')]
        self.assertEqual(construir, [f'docker build --provenance=false --sbom=false --label '
                                     f'uonify.herramienta.dockerfile={SHA} -t uonify-herramienta:{SHA[:16]} -'])
        (self.sim / 'llamadas').unlink()
        (self.sim / 'etiqueta').unlink()
        hecho = self.bash('construir', str(self.sim / 'cache'))
        self.assertEqual(hecho.returncode, 0, hecho.stderr)
        self.assertIn('(caché en', hecho.stdout)
        self.assertFalse([x for x in self.llamadas() if x.startswith(('docker build', 'docker pull'))])

    def test_una_cache_de_otro_dockerfile_se_reconstruye(self):
        (self.sim / 'cache').mkdir()
        (self.sim / 'cache' / 'herramienta.tar').write_text('0' * 64 + '\n')
        hecho = self.bash('construir', str(self.sim / 'cache'))
        self.assertEqual(hecho.returncode, 0, hecho.stderr)
        self.assertIn('La caché no es de este herramienta.Dockerfile', hecho.stderr)
        self.assertEqual(len([x for x in self.llamadas() if x.startswith('docker build')]), 1)

    def test_tres_intentos_y_para(self):
        (self.sim / 'fallos').write_text('2')
        self.assertEqual(self.bash('construir', str(self.sim / 'c1')).returncode, 0, 'al tercer intento')
        self.assertEqual([x for x in self.llamadas() if x.startswith('sleep')], ['sleep 30', 'sleep 60'])
        (self.sim / 'llamadas').unlink()
        (self.sim / 'etiqueta').unlink()
        (self.sim / 'fallos').write_text('3')
        hecho = self.bash('construir', str(self.sim / 'c2'))
        self.assertEqual(hecho.returncode, 1)
        self.assertIn('::error::Construir la herramienta: falló 3 veces', hecho.stderr)
        self.assertEqual(len([x for x in self.llamadas() if x.startswith('docker build')]), 3)
        self.assertFalse((self.sim / 'c2' / 'herramienta.tar').exists())

    def test_cada_docker_run_aislado(self):
        caso = self.sim / 'caso'
        caso.mkdir()
        for argumentos in (('vectores', 'A2', str(caso)), ('criterio', 'A2', str(caso)),
                           ('autoprueba', str(self.sim / 'auto')), ('autoprueba-e2', 'lienzos', str(self.sim / 'e2')),
                           ('autoprueba-e2', '4k', str(self.sim / 'k')),
                           ('autoprueba-e2', 'tintes', str(self.sim / 't')),
                           ('autoprueba-e2', 'conocidas', str(self.sim / 't'))):
            self.assertEqual(self.bash(*argumentos).returncode, 0)
        corridas = [x for x in self.llamadas() if x.startswith('docker run')]
        self.assertEqual(len(corridas), 7)
        for n, bloque in ((5, 'tintes'), (6, 'conocidas')):  # I1b-2a: los dos pasos del job tintes, la misma carpeta
            self.assertIn(f'-v {self.sim / "t"}:/trabajo uonify-herramienta:{SHA[:16]} python3 -I -B '
                          f'/medida/autoprueba_tintes.py {bloque} /trabajo', corridas[n])
        self.assertIn(f'-v {self.sim / "e2"}:/trabajo uonify-herramienta:{SHA[:16]} python3 -I -B '
                      '/medida/autoprueba_e2.py lienzos /trabajo', corridas[3])
        self.assertIn(f'-v {self.sim / "k"}:/trabajo uonify-herramienta:{SHA[:16]} python3 -I -B '
                      '/medida/autoprueba_4k.py 4k /trabajo', corridas[4])
        for malos in (('autoprueba-e2', 'clips', str(self.sim / 'e2')), ('autoprueba-e2', 'lienzos'),
                      ('autoprueba-e2', str(self.sim / 'e2')), ('autoprueba-e2', '4k'),
                      ('autoprueba-e2', '4K', str(self.sim / 'k')), ('autoprueba-e2', '4k', str(self.sim / 'k'), 'x'),
                      ('autoprueba-e2', 'tintes'), ('autoprueba-e2', 'Tintes', str(self.sim / 't')),
                      ('autoprueba-e2', 'tintes|conocidas', str(self.sim / 't')), ('autoprueba-e2', 'conocida', 'x')):
            self.assertEqual(self.bash(*malos).returncode, 2, malos)
        self.assertEqual(len([x for x in self.llamadas() if x.startswith('docker run')]), 7, 'los malos no corren')
        for corrida in corridas:
            for opcion in ('--pull never', '--network none', '--read-only', '--cap-drop ALL',
                           '--security-opt no-new-privileges', f'-v {MEDIDA}:/medida:ro',
                           f'uonify-herramienta:{SHA[:16]} python3 -I -B /medida/'):
                self.assertIn(opcion, corrida)
        self.assertIn(f'-v {caso}:/caso:ro ', corridas[1], 'el criterio lee el caso de solo lectura')
        self.assertIn(f'-v {caso}:/caso ', corridas[0])
        self.assertEqual(self.bash('otra').returncode, 2)
        self.assertEqual(self.bash('criterio', 'A2').returncode, 2)

    def test_cada_rama_sale_con_el_codigo_del_contenedor(self):
        """(P-B y P-C de la relectura de 6d6f985) El docker falso sale de run con el código que se le pide ($SIM/codigo)
        y herramienta.sh sale con ese mismo código en vectores, criterio, autoprueba y autoprueba-e2: un 1 del
        contenedor (la parada de E14 de vectores o un «ALGO NO CASA») llega al paso del workflow, y un 7, tal cual. Un
        «|| true» o un «|| exit 1» tras un docker run no pasan."""
        caso = self.sim / 'caso'
        caso.mkdir()
        corridas = (('vectores', 'R2c', str(caso)), ('criterio', 'R2c', str(caso)), ('autoprueba', str(self.sim / 'a')),
                    *(('autoprueba-e2', b, str(self.sim / b)) for b in ('lienzos', '4k', 'tintes', 'conocidas')))
        for codigo in (1, 7):
            (self.sim / 'codigo').write_text(str(codigo))
            for argumentos in corridas:
                with self.subTest(codigo=codigo, argumentos=argumentos[:2]):
                    self.assertEqual(self.bash(*argumentos).returncode, codigo)
        self.assertEqual(len([x for x in self.llamadas() if x.startswith('docker run')]), 2 * len(corridas))

    def test_el_uso_nombra_autoprueba_e2(self):
        hecho = self.bash()
        self.assertEqual(hecho.returncode, 2)
        self.assertIn('bash herramienta.sh autoprueba-e2 lienzos <carpeta>    la de E2: el bloque de los lienzos '
                      '(I1b-1a, 1080p)', hecho.stderr)
        self.assertIn('\n     bash herramienta.sh autoprueba-e2 4k <carpeta>         la de E2: el bloque del 4K '
                      '(I1b-1b, K1)\n', hecho.stderr)
        self.assertTrue(hecho.stderr.endswith('\n     bash herramienta.sh autoprueba-e2 tintes|conocidas <carpeta>  la '
                                              'de E2: los 18 tintes (I1b-2a, R2c)\n'), hecho.stderr[-200:])
        self.assertEqual(len(hecho.stderr.splitlines()), 9, 'las líneas 3 a 11 de herramienta.sh')
        self.assertEqual(self.llamadas(), [], 'sin argumentos no llama a docker')


if __name__ == '__main__':
    unittest.main()
