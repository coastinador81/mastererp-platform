"""Radiografía automática de filmcraft-cli, fuera de la imagen y sin arrancarlo (job imagen de
uonify-montaje-medida.yml; F2, paso 4). Sustituye, como paso de la CI, a la radiografía de REA
(que_cae_del_plan_viejo[3]), con las binutils del runner (readelf y objdump):
- el sha256 del fichero que docker cp sacó de la imagen tiene que ser el de la decisión 4;
- readelf -d: las bibliotecas que pide (NEEDED), si lleva RPATH o RUNPATH, y sus banderas;
- objdump -T: el GLIBC_ más alto que pide y si importa getauxval, con la que se leen los HWCAP para detectar
  la CPU al ejecutar (también se miran las cadenas /proc/self/auxv y /proc/cpuinfo);
- objdump -d: cuántas instrucciones SVE (o SME), i8mm y bf16 lleva, con 3 ejemplos de cada clase. Graviton2
  (Neoverse N1) no tiene ninguna de las tres: sin detección de CPU darían SIGILL según la generación (F0.4,
  A1). Se avisa y no falla: lo deciden en Lambda el CPU part del ping y el humo del paso 8. En un binario
  sin símbolos, un dato metido en .text también se cuenta: por eso van los ejemplos.
Deja en la ficha readelf-d.txt, objdump-T.txt, objdump-d.err y binario.json, e imprime el resumen en
Markdown. Falla si la huella no casa, si falta o falla una herramienta, o si no saca nada (NEEDED, GLIBC_ o
instrucciones): así un formato de salida inesperado nunca pasa por «cero instrucciones».
Uso: python3 -I binario.py <binario> <carpeta de la ficha>. Sale con 1 si algo falla y con 2 si los
argumentos no valen. Solo biblioteca estándar.
"""
import hashlib
import importlib.util
import json
import pathlib
import re
import shutil
import subprocess
import sys

AQUI = pathlib.Path(__file__).resolve().parent.parent
GLIBC = re.compile(r'\bGLIBC_([0-9]+(?:\.[0-9]+)+)\b')
NEEDED = re.compile(r'\(NEEDED\)\s+Shared library: \[([^\]]+)\]')
RUTAS = re.compile(r'\((?:RPATH|RUNPATH)\)\s+Library r(?:un)?path: \[([^\]]*)\]')
# «(FLAGS)              BIND_NOW» y «(FLAGS_1)            Flags: NOW PIE».
BANDERAS = re.compile(r'\((FLAGS(?:_1)?)\)\s+(?:Flags: *)?(.*?) *$', re.M)
INSTRUCCION = re.compile(r'^\s*([0-9a-f]+):\s+([a-z][a-z0-9.]*)(?:\s+(.*?))?\s*$')
SIN_DECODIFICAR = re.compile(r'^\s*[0-9a-f]+:\s+\.inst\b')
SOBRA = re.compile(r'//.*$|<[^>]*>')
# Registros Z (z0-z31) y de predicado (p0-p15) de SVE/SME: ninguna instrucción base o NEON los usa.
REGISTRO_SVE = re.compile(r'\b(?:z(?:[12]?[0-9]|3[01])|p(?:1[0-5]|[0-9]))(?:\.[bhsdq]|/[zm])?\b')
# Las de SVE/SME que solo llevan registros generales.
SVE_ESCALARES = frozenset(
    ['rdvl', 'addvl', 'addpl', 'rdsvl', 'addsvl', 'addspl', 'setffr']
    + [f'{a}{b}' for a in ('cnt', 'inc', 'dec') for b in 'bhwd']
    + [f'{s}q{o}{b}' for s in 'su' for o in ('inc', 'dec') for b in 'bhwd'])
I8MM = frozenset({'smmla', 'ummla', 'usmmla', 'usdot', 'sudot'})
BF_BASE = frozenset({'bfm', 'bfi', 'bfxil', 'bfc'})  # campos de bits de la A64 base, no BF16
CLASES = ('sve', 'i8mm', 'bf16')
EJEMPLOS = 3


def huella_fijada():
    """SHA256_CLI de descargar_filmcraft.py (decisión 4): la huella no se copia a un tercer sitio."""
    spec = importlib.util.spec_from_file_location('descargar_filmcraft', AQUI / 'descargar_filmcraft.py')
    modulo = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(modulo)
    return modulo.SHA256_CLI


def clase(mnemonico, operandos):
    """'sve', 'i8mm', 'bf16' o None para una instrucción de objdump -d."""
    if mnemonico in I8MM:
        return 'i8mm'
    if mnemonico.startswith('bf') and mnemonico not in BF_BASE:
        return 'bf16'
    if mnemonico in SVE_ESCALARES or REGISTRO_SVE.search(SOBRA.sub('', operandos)):
        return 'sve'
    return None


def contar(lineas):
    """(cuentas, ejemplos) de las líneas de objdump -d --no-show-raw-insn (texto, una a una)."""
    cuentas, ejemplos = {'total': 0, 'inst': 0, **{x: 0 for x in CLASES}}, {x: [] for x in CLASES}
    for linea in lineas:
        coincide = INSTRUCCION.match(linea)
        if not coincide:
            cuentas['inst'] += bool(SIN_DECODIFICAR.match(linea))
            continue
        direccion, mnemonico, operandos = coincide.group(1), coincide.group(2), coincide.group(3) or ''
        cuentas['total'] += 1
        tipo = clase(mnemonico, operandos)
        if tipo:
            cuentas[tipo] += 1
            if len(ejemplos[tipo]) < EJEMPLOS:
                ejemplos[tipo].append(f'{direccion}: {mnemonico} {SOBRA.sub("", operandos).strip()}'[:120])
    return cuentas, ejemplos


def dinamica(readelf, objdump_t):
    """Lo que dicen readelf -d y objdump -T: NEEDED, rutas, banderas, versiones de GLIBC_ y getauxval."""
    versiones = sorted({tuple(int(x) for x in v.split('.')) for v in GLIBC.findall(objdump_t)})
    return {'needed': NEEDED.findall(readelf), 'rpath': RUTAS.findall(readelf),
            'banderas': [f'{tipo} {valor}' for tipo, valor in BANDERAS.findall(readelf)],
            'glibc': ['.'.join(map(str, v)) for v in versiones],
            'glibcMax': '.'.join(map(str, versiones[-1])) if versiones else None,
            'getauxval': re.search(r'\bgetauxval\b', objdump_t) is not None}


def herramienta(orden, destino):
    """Salida de orden (readelf u objdump), que queda también en destino; RuntimeError si falla."""
    hecho = subprocess.run(orden, stdout=subprocess.PIPE, stderr=subprocess.PIPE, check=False)
    texto = hecho.stdout.decode('utf-8', 'replace')
    pathlib.Path(destino).write_text(texto, encoding='utf-8')
    if hecho.returncode:
        raise RuntimeError(f'{" ".join(orden[:2])} salió con {hecho.returncode}: '
                           f'{hecho.stderr.decode("utf-8", "replace").strip()[-300:]}')
    return texto


def desensamblar(binario, errores):
    """cuentas y ejemplos de objdump -d, leído línea a línea (son cientos de MB de texto)."""
    with open(errores, 'wb') as salida_errores:
        proceso = subprocess.Popen(['objdump', '-d', '--no-show-raw-insn', str(binario)],
                                   stdout=subprocess.PIPE, stderr=salida_errores)
        cuentas, ejemplos = contar(x.decode('ascii', 'replace') for x in proceso.stdout)
        codigo = proceso.wait()
    if codigo:
        raise RuntimeError(f'objdump -d salió con {codigo} (ver objdump-d.err en la ficha)')
    return cuentas, ejemplos


def analizar(binario, ficha, esperado):
    """(informe, fallos) del binario; deja los ficheros en la ficha."""
    datos = pathlib.Path(binario).read_bytes()
    informe = {'sha256': hashlib.sha256(datos).hexdigest(), 'bytes': len(datos),
               'procSelfAuxv': b'/proc/self/auxv' in datos, 'procCpuinfo': b'/proc/cpuinfo' in datos}
    fallos = [] if informe['sha256'] == esperado else [
        f'el binario que sale de la imagen tiene sha256 {informe["sha256"]} y la decisión 4 fija {esperado}']
    faltan = [x for x in ('readelf', 'objdump') if shutil.which(x) is None]
    if faltan:
        return informe, fallos + [f'falta {" y ".join(faltan)} en el runner (binutils)']
    try:
        informe['binutils'] = herramienta(['objdump', '--version'], ficha / 'objdump-version.txt').split('\n')[0]
        informe.update(dinamica(herramienta(['readelf', '-d', '-W', str(binario)], ficha / 'readelf-d.txt'),
                                herramienta(['objdump', '-T', str(binario)], ficha / 'objdump-T.txt')))
        informe['instrucciones'], informe['ejemplos'] = desensamblar(binario, ficha / 'objdump-d.err')
    except (OSError, RuntimeError) as error:
        return informe, fallos + [str(error)]
    vacios = [nombre for nombre, vacio in (('NEEDED', not informe['needed']), ('GLIBC_', not informe['glibc']),
                                           ('instrucciones', not informe['instrucciones']['total'])) if vacio]
    if vacios:
        fallos.append(f'readelf u objdump no dieron {", ".join(vacios)}: formato de salida inesperado')
    return informe, fallos


def resumen(informe):
    si = {True: 'sí', False: 'no'}
    lineas = [f'- filmcraft-cli fuera de la imagen (docker cp): sha256 `{informe["sha256"]}`, {informe["bytes"]} bytes']
    if 'instrucciones' in informe:
        cuentas = informe['instrucciones']
        lineas += [
            '- readelf -d: NEEDED ' + ', '.join(f'`{x}`' for x in informe['needed'])
            + f'; RPATH o RUNPATH: {", ".join(informe["rpath"]) or "ninguno"}; banderas: '
            + (', '.join(informe['banderas']) or 'ninguna'),
            f'- objdump -T: GLIBC_ más alto `{informe["glibcMax"]}` (pide {", ".join(informe["glibc"])})',
            f'- objdump -d ({informe["binutils"]}): {cuentas["total"]} instrucciones; SVE {cuentas["sve"]}, '
            f'i8mm {cuentas["i8mm"]}, bf16 {cuentas["bf16"]}; sin decodificar (.inst) {cuentas["inst"]}',
            f'- Detección de CPU al ejecutar: getauxval (HWCAP) {si[informe["getauxval"]]}, /proc/self/auxv '
            f'{si[informe["procSelfAuxv"]]}, /proc/cpuinfo {si[informe["procCpuinfo"]]}']
    return '\n'.join(lineas)


def main(argv, esperado=None):
    if len(argv) != 3:
        print('uso: python3 -I binario.py <binario> <carpeta de la ficha>', file=sys.stderr)
        return 2
    ficha = pathlib.Path(argv[2])
    ficha.mkdir(parents=True, exist_ok=True)
    informe, fallos = analizar(argv[1], ficha, esperado or huella_fijada())
    (ficha / 'binario.json').write_text(json.dumps(informe, indent=2, ensure_ascii=False) + '\n', encoding='utf-8')
    raras = sum(informe.get('instrucciones', {}).get(x, 0) for x in CLASES)
    if raras:
        print(f'::warning::filmcraft-cli lleva {raras} instrucciones SVE, i8mm o bf16 (ejemplos en binario.json): '
              'en una CPU sin esas extensiones (Graviton2, Neoverse N1) darían SIGILL, salvo que solo corran tras '
              f'detectar la CPU (getauxval: {"sí" if informe.get("getauxval") else "no"}). Lo deciden el CPU part '
              'del ping y el humo en Lambda (paso 8).', file=sys.stderr)
    for texto in fallos:
        print(f'::error::{texto}', file=sys.stderr)
    print(resumen(informe))
    return 1 if fallos else 0


if __name__ == '__main__':
    sys.exit(main(sys.argv))
