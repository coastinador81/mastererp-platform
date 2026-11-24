"""Reglas de uonify-montaje-medida.yml en su job pruebas (F2, paso 4), con las funciones de ci/comprobaciones.py.

ci/comprobaciones.py (CI del backend) ya revisa lambdas/, que está dentro de 0.2-app, pero solo aplica su
disciplina a uonify-backend-ci.yml. Aquí se aplica a este workflow:
- 500 líneas como mucho en cada fichero de la carpeta del motor y en el workflow;
- ninguna expresión ${{ }} dentro de un run;
- la disciplina de comprobaciones.disciplina(), que solo admite, de este workflow, el disparo a mano
  (workflow_dispatch, para «configurar» y «ping»), el id-token del job medida y la línea if de ese job.
Uso, desde la raíz del repo: python3 -I -B reglas.py <ci/ de 0.2-app> <carpeta del motor> <workflow>
Sale con 1 si hay fallos (cada uno como ::error::) y con 2 si los argumentos no valen.
"""
import importlib.util
import pathlib
import re
import sys

ADMITIDAS = {(None, 'workflow_dispatch:'), ('medida', 'id-token: write')}
IF_MEDIDA = "if: github.event_name == 'workflow_dispatch' && "


def cargar_comprobaciones(carpeta):
    """ci/comprobaciones.py del backend como módulo (sin ejecutar su main)."""
    spec = importlib.util.spec_from_file_location('comprobaciones', pathlib.Path(carpeta) / 'comprobaciones.py')
    modulo = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(modulo)
    return modulo


def trabajos(lineas):
    """{número de línea: cabecera de 2 espacios en la que está} («medida» para las líneas de ese job)."""
    trabajo, de = None, {}
    for numero, linea in enumerate(lineas, 1):
        cabecera = re.fullmatch(r'  ([a-z0-9_-]+):\s*', linea)
        trabajo = cabecera.group(1) if cabecera else trabajo
        de[numero] = trabajo
    return de


def revisar(c, motor, flujo):
    """(fallos, admitidas): textos de cada fallo y de cada línea admitida."""
    fallos, admitidas = [], []
    for ruta in [*sorted(pathlib.Path(motor).rglob('*')), pathlib.Path(flujo)]:
        if ruta.is_file() and '__pycache__' not in ruta.parts and c.lineas(ruta.read_bytes()) > 500:
            fallos.append(f'{ruta}: {c.lineas(ruta.read_bytes())} líneas; el máximo es 500')
    texto = pathlib.Path(flujo).read_text(encoding='utf-8')
    lineas = texto.split('\n')
    fallos += [f'{flujo}:{n}: expresión dentro de run' for n in c.expresiones_en_run(texto)]
    de = trabajos(lineas)
    for numero, mensaje in c.disciplina(texto):
        linea = lineas[numero - 1].strip()
        trabajo = de[numero] if de[numero] == 'medida' else None
        if (trabajo == 'medida' and linea.startswith(IF_MEDIDA)) or (trabajo, linea) in ADMITIDAS:
            admitidas.append(f'{flujo}:{numero}: {linea}')
        else:
            fallos.append(f'{flujo}:{numero}: {mensaje}')
    return fallos, admitidas


def main(argv):
    if len(argv) != 4:
        print('uso: python3 -I -B reglas.py <ci/ de 0.2-app> <carpeta del motor> <workflow>', file=sys.stderr)
        return 2
    fallos, admitidas = revisar(cargar_comprobaciones(argv[1]), argv[2], argv[3])
    for linea in admitidas:
        print(f'admitido {linea}')
    for fallo in fallos:
        print(f'::error::{fallo}')
    print(f'Reglas: {len(fallos)} fallos')
    return 1 if fallos else 0


if __name__ == '__main__':
    sys.exit(main(sys.argv))
