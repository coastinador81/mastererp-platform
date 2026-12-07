"""Pruebas de lo que añade I4 a uonify-montaje-medida.yml y de medida/venv.sh (F2, paso 9), sin red ni AWS.

El job medida: 75 min y un plazo en cada paso; la entrada «caso» validada en bash (solo los del catálogo, desde
I1b-1a también R1 y R1n2, desde I1b-1b K1 y desde I1b-2a R2c, con B1 y R2 aún fuera, y sin digest; nada que no
case llega a AWS ni se repite en el log); las entradas del caso antes de las credenciales (desde P-B de la relectura
de 6d6f985, sus líneas exactas, sin nada detrás que se trague la parada de E14, y ni las credenciales ni la acción
con un if:); caso.py con exec
(para que le lleguen SIGINT y SIGTERM al cancelar el run) y el paso if: cancelled() que escribe la marca. El job
pruebas: test_firma en el venv de medida/venv.sh. venv.sh, con un python3 falso: el venv, pip con
--require-hashes, --only-binary=:all: y --no-deps sobre medida/requirements.txt, pip check y el import de boto3.
"""
import os
import pathlib
import re
import subprocess
import textwrap
import unittest

from test_ci import AQUI, FLUJO, Base, falso

DIGEST = 'sha256:' + 'ab' * 32


def trabajo(texto, nombre):
    """El texto del job nombre del workflow (de su cabecera a la del siguiente job)."""
    return re.search(rf'\n  {nombre}:\n(.*?)(?=\n  [a-z]+:\n|\Z)', texto, re.S).group(1)


def pasos(texto):
    return texto.split('\n      - name: ')[1:]


def bloque(paso):
    """El run: | de un paso, sin la sangría."""
    cuerpo = paso.split('        run: |\n', 1)[1]
    lineas = []
    for linea in cuerpo.split('\n'):
        if linea.strip() and not linea.startswith(' ' * 10):
            break
        lineas.append(linea)
    return textwrap.dedent('\n'.join(lineas))


def claves(paso):
    """Las claves de un paso (sangría 8), con comillas o sin ellas («'if': x» o «if : x», que YAML lee igual)."""
    return re.findall(r'''(?m)^ {8}['"]?([A-Za-z_-]+)['"]?\s*:''', paso)


class Flujo(unittest.TestCase):
    def setUp(self):
        self.texto = FLUJO.read_text(encoding='utf-8')
        self.medida = trabajo(self.texto, 'medida')

    def test_job_medida(self):
        self.assertIn('\n    timeout-minutes: 75\n', self.medida)
        self.assertIn('\n      CASO: ${{ inputs.caso }}\n', self.medida)
        for paso in pasos(self.medida):
            with self.subTest(paso=paso.split('\n')[0]):
                self.assertRegex(paso, r'\n        timeout-minutes: [0-9]+\n', 'cada paso con su plazo')
        nombres = [x.split('\n')[0] for x in pasos(self.medida)]
        entradas = nombres.index('Entradas del caso, antes de las credenciales')
        self.assertLess(entradas, nombres.index('Credenciales de AWS por OIDC (uonify-dev-gha-montaje, 1 h)'))
        paso = pasos(self.medida)[entradas]
        self.assertIn("\n        if: env.ACCION == 'caso'\n", paso, 'sin depender de las credenciales')
        self.assertIn('medida/caso.py" preparar "$CASO" "$RUNNER_TEMP/caso"', paso)
        accion = bloque([x for x in pasos(self.medida) if x.startswith('Acción sobre')][0])
        self.assertIn('caso) exec "$RUNNER_TEMP/venv/bin/python" -I "$MOTOR/medida/caso.py" correr "$CASO" '
                      '"$RUNNER_TEMP/caso" ;;', accion)
        marca = [x for x in pasos(self.medida) if x.startswith('Marca «cancelar»')]
        self.assertEqual(len(marca), 1)
        self.assertIn("if: cancelled() && env.ACCION == 'caso' && steps.credenciales.outcome == 'success'", marca[0])
        self.assertIn('medida/caso.py" cancelar "$CASO"', marca[0])
        self.assertLess(nombres.index('Acción sobre uonify-dev-montaje-medida'),
                        nombres.index(marca[0].split('\n')[0]), 'justo después de la acción')
        self.assertIn('run: bash "$MOTOR/medida/venv.sh" "$RUNNER_TEMP/venv"', self.medida)

    def test_las_entradas_del_caso_paran_antes_de_las_credenciales(self):
        """(P-B de la relectura de 6d6f985) La parada de E14 (vectores sale con 1) llega al job: el paso «Entradas del
        caso» es set -euo pipefail y sus tres órdenes, exactas y sin nada detrás (un «|| true» o un «|| echo» tras
        vectores se tragarían el 1), sin más claves que su if:, su plazo y su run (ni continue-on-error ni otra
        shell); y ni las credenciales ni la acción llevan if: (con las entradas en rojo, se saltan)."""
        nombres = [x.split('\n')[0] for x in pasos(self.medida)]
        entradas = pasos(self.medida)[nombres.index('Entradas del caso, antes de las credenciales')]
        self.assertEqual(bloque(entradas).strip().split('\n'), [
            'set -euo pipefail',
            'bash "$MOTOR/medida/herramienta.sh" construir "$RUNNER_TEMP/herramienta" >> "$GITHUB_STEP_SUMMARY"',
            'bash "$MOTOR/medida/herramienta.sh" vectores "$CASO" "$RUNNER_TEMP/caso"',
            '"$RUNNER_TEMP/venv/bin/python" -I "$MOTOR/medida/caso.py" preparar "$CASO" "$RUNNER_TEMP/caso"'])
        self.assertEqual(claves(entradas), ['if', 'timeout-minutes', 'run'])
        for nombre, sus_claves in (('Credenciales de AWS por OIDC (uonify-dev-gha-montaje, 1 h)',
                                    ['id', 'uses', 'timeout-minutes', 'with']),
                                   ('Acción sobre uonify-dev-montaje-medida', ['id', 'timeout-minutes', 'env', 'run'])):
            self.assertEqual(claves(pasos(self.medida)[nombres.index(nombre)]), sus_claves, f'{nombre}: sin if:')

    def test_job_pruebas_corre_test_firma_en_el_venv(self):
        paso = [x for x in pasos(trabajo(self.texto, 'pruebas')) if x.startswith('Firma de las URL')]
        self.assertEqual(len(paso), 1)
        self.assertEqual(bloque(paso[0]).strip().split('\n')[1:], [
            'bash "$MOTOR/medida/venv.sh" "$RUNNER_TEMP/venv"',
            '"$RUNNER_TEMP/venv/bin/python" -I -B -m unittest discover -s "$MOTOR/tests" -t "$MOTOR/tests" '
            '-p test_firma.py -v'])

    def test_entradas_acotadas_en_bash(self):
        script = bloque([x for x in pasos(self.medida) if x.startswith('Entradas acotadas')][0])
        casos = ((('caso', '', 'C0'), 0), (('caso', '', 'C1'), 1), (('caso', DIGEST, 'C0'), 1), (('caso', '', ''), 1),
                 (('caso', '', 'C0 $(id)'), 1), (('caso', '', 'C0\nC0'), 1), (('ping', '', 'C0'), 1),
                 (('ping', '', ''), 0), (('humo', DIGEST, ''), 1), (('configurar', DIGEST, ''), 0),
                 (('configurar', DIGEST, 'C0'), 1), (('borrar', '', 'C0'), 1),
                 (('caso', '', 'R1'), 0), (('caso', '', 'R1n2'), 0), (('caso', '', 'R1n3'), 1), (('caso', '', 'K1'), 0),
                 (('caso', '', 'K2'), 1), (('caso', '', 'B1'), 1), (('caso', '', 'R1 $(id)'), 1),
                 (('caso', DIGEST, 'R1n2'), 1), (('caso', '', 'K1n2'), 1), (('caso', '', 'K1 $(id)'), 1),
                 (('caso', DIGEST, 'K1'), 1), (('caso', '', 'k1'), 1),
                 (('caso', '', 'R2c'), 0), (('caso', '', 'r2c'), 1), (('caso', '', 'R2C'), 1),
                 (('caso', '', 'R2c $(id)'), 1), (('caso', DIGEST, 'R2c'), 1), (('caso', '', 'R2c9'), 1),
                 (('caso', '', 'R2'), 1))
        for (accion, digest, caso), salida in casos:
            with self.subTest(accion=accion, digest=digest, caso=caso):
                entorno = {'PATH': '/bin:/usr/bin', 'ACCION': accion, 'DIGEST': digest, 'MEMORIA': '10240',
                           'CASO': caso}
                hecho = subprocess.run(['bash', '-c', script], env=entorno, capture_output=True, text=True, timeout=30)
                self.assertEqual(hecho.returncode, salida, hecho.stdout + hecho.stderr)
                if salida:
                    self.assertNotIn('(id)', hecho.stdout, 'el valor que no vale no se repite en el log')
                else:
                    self.assertEqual(hecho.stdout, f'Acción: {accion}{" " + caso if caso else ""}\n')


class Venv(Base):
    def test_venv_sh_con_un_python3_falso(self):
        # python3 -m venv <carpeta> crea <carpeta>/bin con un pip y un python falsos que anotan su llamada.
        falso(self.bin, 'python3', 'mkdir -p "$3/bin"\n'
              'for x in pip python; do printf \'#!/bin/sh\\necho "%s $*" >> "$SIM/llamadas"\\n\' "$x" > "$3/bin/$x"; '
              'chmod +x "$3/bin/$x"; done')
        hecho = self.bash_medida('venv.sh', str(self.sim / 'venv'))
        self.assertEqual(hecho.returncode, 0, hecho.stdout + hecho.stderr)
        requisitos = str(AQUI / 'medida' / 'requirements.txt')
        self.assertEqual(self.llamadas(), [
            f'python3 -m venv {self.sim / "venv"}',
            'pip install --disable-pip-version-check --no-cache-dir --require-hashes --only-binary=:all: --no-deps '
            f'-r {requisitos}', 'pip check',
            'python -I -c import boto3, botocore; print("boto3", boto3.__version__, "botocore", botocore.__version__)'])
        self.assertEqual(self.bash_medida('venv.sh').returncode, 2, 'sin la carpeta, uso')

    def bash_medida(self, script, *argumentos):
        todo = {'PATH': f'{self.bin}:/bin:/usr/bin', 'SIM': str(self.sim), 'HOME': str(self.sim)}
        return subprocess.run(['bash', str(AQUI / 'medida' / script), *argumentos], env=todo, capture_output=True,
                              text=True, timeout=60)


class Requisitos(unittest.TestCase):
    def test_todo_fijado_por_hash_y_ruedas_py3_none_any(self):
        texto = pathlib.Path(AQUI, 'medida', 'requirements.txt').read_text(encoding='utf-8')
        paquetes = re.findall(r'^([a-z0-9-]+)==([0-9.a-z]+) \\\n    --hash=sha256:[0-9a-f]{64}$', texto, re.M)
        self.assertEqual([x[0] for x in paquetes], ['boto3', 'botocore', 's3transfer', 'jmespath', 'python-dateutil',
                                                    'six', 'urllib3'])
        self.assertEqual(len(re.findall(r'^[^#\s]', texto, re.M)), len(paquetes), 'nada sin su hash')
        self.assertTrue(os.path.isfile(AQUI / 'medida' / 'venv.sh'))


if __name__ == '__main__':
    unittest.main()
