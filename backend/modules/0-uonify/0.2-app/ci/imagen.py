#!/usr/bin/env python3
"""Huella, config e inventario de la imagen construida (paso F1.5a del plan F1).

Con el python3 del host y los bytes que da containerd (`ctr content get`), nunca con herramientas de la
imagen (condición 2.a de REA).

  python3 -I imagen.py config <Id> <docker image inspect> <--metadata-file de buildx> <manifiesto> <config>
      Exige: Id = Digest = containerimage.digest = sha256 de los bytes del manifiesto; un manifiesto
      (no un índice, sin attestations); la config es la del descriptor, distinta del Id, y la de buildx
      si la da (con el almacén containerd no la da: prefer-image-digest); arm64/linux;
      12 capas con las 4 de la base del ancla delante; y la config de arranque del ancla (condición
      2.b): estas 8 Env en este orden, Cmd python -m app.run, sin Entrypoint, User uonify,
      WorkingDir /app, y sin etiquetas, puertos, volúmenes, healthcheck, OnBuild, StopSignal ni Shell.
      Imprime en JSON lo comprobado, para la ficha.
  python3 -I imagen.py inventario <tar de docker export> <requirements.lock> <carpeta de la ficha>
      Escribe dpkg.txt (paquetes de Debian instalados), pip.txt (cada distribución de site-packages con
      el sha256 de su RECORD y las etiquetas y el generador de su rueda) e inventario.json. Exige los
      paquetes del sistema del Dockerfile; en site-packages, exactamente las 78 de requirements.lock con
      su versión, más el pip de la base; y que ningún .pth, sitecustomize ni usercustomize (código que
      Python ejecuta al arrancar) quede fuera de un RECORD. Comprueba el sha256 de cada fichero que lista
      un RECORD y cuenta lo que no está en ninguno: lo avisa, sin parar, hasta que REA revise el primer run.
      No compensa M9 (--require-hashes llega en F1.10): compara versiones con el lock, no el contenido con
      lo que corre en DEV; eso lo hace REA con pip.txt, dpkg.txt y fs-todo.txt (ci/lector_todo.py).
"""
import base64
import csv
import hashlib
import io
import json
import posixpath
import re
import sys
import tarfile
from email.parser import BytesHeaderParser
from pathlib import Path

# REA-ANCLA-PARIDAD-IMAGENES-DEV-ORIGIN-20261107, capas 000-003: python:3.12-slim del 06-10-2026, arm64.
BASE = ('sha256:258ba1f62b513e7bb7492d3cc8ce445e4ef176a14980f193f789b6d7270ae61c',
        'sha256:373ce1c1778b9a35fa1db898d648974a737e314bb3503ac5c988fa42ca1f63d5',
        'sha256:11d89b6e886fe5bea9177eb50df86009b68b75957e4605f2bb472bbb4a76751b',
        'sha256:84dd5a4db43e5a9bfe3a50e18c5b5ad0a8789ea9b894392200ad8a95388a745e')
CAPAS = 12  # 4 de la base, WORKDIR, apt, COPY del lock, pip y useradd, y los 4 COPY del código
ENV = ['PATH=/usr/local/bin:/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin',
       'LANG=C.UTF-8',
       'GPG_KEY=7169605F62C751356D054A26A821E680E5FA6305',
       'PYTHON_VERSION=3.12.15',
       'PYTHON_SHA256=c2c4321961fab0fb999d66e0cecf521c2ab3994c7992873ea99e306c1094fd5a',
       'PYTHONDONTWRITEBYTECODE=1',
       'PYTHONUNBUFFERED=1',
       'PIP_DISABLE_PIP_VERSION_CHECK=1']
CMD = ['python', '-m', 'app.run']
VACIOS = ('Entrypoint', 'Labels', 'ExposedPorts', 'Volumes', 'Healthcheck', 'OnBuild', 'StopSignal', 'Shell')
MANIFIESTOS = ('application/vnd.docker.distribution.manifest.v2+json',
               'application/vnd.oci.image.manifest.v1+json')
CAPA_TIPOS = ('application/vnd.docker.image.rootfs.diff.tar.gzip',
              'application/vnd.oci.image.layer.v1.tar+gzip')
DIGEST = re.compile(r'sha256:[0-9a-f]{64}')
APT = ('libcairo2', 'tesseract-ocr', 'tesseract-ocr-eng', 'tesseract-ocr-spa', 'tesseract-ocr-fra',
       'tesseract-ocr-deu', 'tesseract-ocr-ita', 'tesseract-ocr-por', 'fonts-dejavu-core', 'ghostscript',
       'libseccomp2')
SITE = 'usr/local/lib/python3.12/site-packages/'
DIST_INFO = re.compile(re.escape(SITE) + r'([^/]+)\.dist-info/(METADATA|RECORD|WHEEL)')
ARRANQUE = re.compile(r'usr/local/lib/python3\.12/(?:site-packages/)?(?:sitecustomize|usercustomize)\.py'
                      + '|' + re.escape(SITE) + r'[^/]+\.pth')
LINEA_LOCK = re.compile(r'([A-Za-z0-9][A-Za-z0-9._-]*)==([A-Za-z0-9.+!_-]+)')


def sha(datos):
    return 'sha256:' + hashlib.sha256(datos).hexdigest()


def config(identificador, ruta_inspeccion, ruta_metadatos, ruta_manifiesto, ruta_config):
    errores = []

    def exige(condicion, mensaje):
        if not condicion:
            errores.append(mensaje)

    manifiesto_bytes, config_bytes = Path(ruta_manifiesto).read_bytes(), Path(ruta_config).read_bytes()
    manifiesto, cfg = json.loads(manifiesto_bytes), json.loads(config_bytes)
    inspeccion = json.loads(Path(ruta_inspeccion).read_text())
    inspeccion = inspeccion[0] if isinstance(inspeccion, list) and len(inspeccion) == 1 else {}
    metadatos = json.loads(Path(ruta_metadatos).read_text())
    descriptor = inspeccion.get('Descriptor') or {}
    exige(DIGEST.fullmatch(identificador or ''), f'Id no válido: {identificador!r}')
    exige(sha(manifiesto_bytes) == identificador, f'sha256 del manifiesto {sha(manifiesto_bytes)} ≠ Id')
    exige(inspeccion.get('Id') == identificador, 'docker image inspect da otro Id')
    exige(descriptor.get('digest') == identificador, f'Descriptor.digest {descriptor.get("digest")} ≠ Id')
    exige(metadatos.get('containerimage.digest') == identificador, 'containerimage.digest de buildx ≠ Id')
    tipo = manifiesto.get('mediaType')
    exige(manifiesto.get('schemaVersion') == 2 and tipo in MANIFIESTOS,
          f'no es un manifiesto de imagen (mediaType {tipo}): ¿índice o attestations?')
    exige(descriptor.get('mediaType') == tipo, 'el Descriptor no apunta al manifiesto')
    config_digest = (manifiesto.get('config') or {}).get('digest')
    exige(sha(config_bytes) == config_digest, 'el sha256 de la config no es el de su descriptor')
    # Con el almacén containerd, buildx pide prefer-image-digest y quita esta clave de su respuesta
    # (docker/buildx v0.39.0: build/opt.go:543-548 y build/build.go:1025-1031; moby/moby#45458). Si falta, la
    # config queda atada por los bytes del manifiesto (sha256 = Id) y por su propio sha256; si viene, es la misma.
    config_buildx = metadatos.get('containerimage.config.digest')
    exige(config_buildx in (None, config_digest), f'config de buildx {config_buildx} ≠ la del manifiesto {config_digest}')
    exige(config_digest != identificador, 'la config coincide con el Id: el Id no es el del manifiesto')
    capas = manifiesto.get('layers') or []
    exige(len(capas) == CAPAS and all(c.get('mediaType') in CAPA_TIPOS for c in capas),
          f'{len(capas)} capas o tipos de capa no previstos; se esperan {CAPAS} capas tar+gzip')
    exige((cfg.get('architecture'), cfg.get('os')) == ('arm64', 'linux'),
          f'plataforma {cfg.get("os")}/{cfg.get("architecture")}; se espera linux/arm64')
    diff_ids = (cfg.get('rootfs') or {}).get('diff_ids') or []
    exige(len(diff_ids) == CAPAS, f'{len(diff_ids)} diff_ids; se esperan {CAPAS}')
    exige(tuple(diff_ids[:4]) == BASE, 'las 4 primeras capas no son las de la base del ancla')
    arranque = cfg.get('config') or {}
    exige(arranque.get('Env') == ENV, f'Env distinto del ancla: {arranque.get("Env")}')
    exige(arranque.get('Cmd') == CMD, f'Cmd {arranque.get("Cmd")}; se espera {CMD}')
    exige(arranque.get('User') == 'uonify', f'User {arranque.get("User")!r}; se espera uonify')
    exige(arranque.get('WorkingDir') == '/app', f'WorkingDir {arranque.get("WorkingDir")!r}')
    for clave in VACIOS:
        exige(not arranque.get(clave), f'{clave} no está vacío: {arranque.get(clave)!r}')
    resultado = {
        'id': identificador, 'manifiesto': {'mediaType': tipo, 'bytes': len(manifiesto_bytes)},
        'config': {'digest': config_digest, 'bytes': len(config_bytes),
                   'buildx': config_buildx or 'omitida por buildx (prefer-image-digest del almacén containerd)'},
        'plataforma': f'{cfg.get("os")}/{cfg.get("architecture")}', 'capas': len(capas),
        'diff_ids': diff_ids, 'tamano_comprimido': sum(c.get('size', 0) for c in capas),
        'arranque': {clave: arranque.get(clave) for clave in ('Env', 'Cmd', 'Entrypoint', 'User', 'WorkingDir',
                                                               'ArgsEscaped')},
        'creada': cfg.get('created'), 'errores': errores}
    print(json.dumps(resultado, indent=1, ensure_ascii=False))
    for error in errores:
        print(f'::error::Imagen: {error}', file=sys.stderr)
    return 1 if errores else 0


def normalizar(nombre):
    return re.sub(r'[-_.]+', '-', nombre).lower()


def leer_lock(ruta):
    fijadas = {}
    for numero, linea in enumerate(Path(ruta).read_text(encoding='utf-8').splitlines(), 1):
        coincide = LINEA_LOCK.fullmatch(linea.strip())
        if not coincide or normalizar(coincide.group(1)) in fijadas:
            sys.exit(f'FALLO: {ruta}:{numero} no es «nombre==versión» o repite una distribución')
        fijadas[normalizar(coincide.group(1))] = (coincide.group(1), coincide.group(2))
    return fijadas


def dpkg(texto):
    paquetes = []
    for estrofa in texto.split('\n\n'):
        campos = dict(linea.split(': ', 1) for linea in estrofa.splitlines() if ': ' in linea and linea[:1] != ' ')
        if campos.get('Status') == 'install ok installed':
            paquetes.append((campos.get('Package', '?'), campos.get('Version', '?'), campos.get('Architecture', '?')))
    return sorted(paquetes)


def suma_b64(fichero):
    """sha256 en la forma de un RECORD de pip: base64 urlsafe sin relleno."""
    suma = hashlib.sha256()
    for bloque in iter(lambda: fichero.read(1 << 20), b''):
        suma.update(bloque)
    return base64.urlsafe_b64encode(suma.digest()).rstrip(b'=').decode('ascii')


def records(info, sumas):
    """(listados, sha256 distinto, listados que faltan) de todos los RECORD frente a lo que hay en /usr/local."""
    listados, distinto, faltan = set(), [], []
    for partes in info.values():
        for fila in csv.reader(io.StringIO(partes.get('RECORD', b'').decode('utf-8', 'replace'))):
            if not fila:
                continue
            ruta = posixpath.normpath(SITE + fila[0])
            listados.add(ruta)
            algoritmo, _, valor = (fila[1] if len(fila) > 1 else '').partition('=')
            if algoritmo == 'sha256' and ruta not in sumas:
                faltan.append(ruta)
            elif algoritmo == 'sha256' and sumas[ruta] != valor:
                distinto.append(ruta)
    return listados, sorted(distinto), sorted(faltan)


def inventario(ruta_export, ruta_lock, carpeta):
    fijadas, estado, info, sumas = leer_lock(ruta_lock), None, {}, {}
    with tarfile.open(ruta_export, mode='r:') as tar:
        for miembro in tar:
            nombre = miembro.name[2:] if miembro.name.startswith('./') else miembro.name
            if not (miembro.isreg() or miembro.islnk()):
                continue
            if nombre == 'var/lib/dpkg/status':
                estado = tar.extractfile(miembro).read().decode('utf-8', 'replace')
            elif nombre.startswith('usr/local/'):
                coincide = DIST_INFO.fullmatch(nombre)
                if coincide:
                    info.setdefault(coincide.group(1), {})[coincide.group(2)] = tar.extractfile(miembro).read()
                sumas[nombre] = suma_b64(tar.extractfile(miembro))
    errores, paquetes = [], dpkg(estado or '')
    if estado is None:
        errores.append('no hay var/lib/dpkg/status en la imagen')
    faltan_apt = sorted(set(APT) - {p for p, _, _ in paquetes})
    if faltan_apt:
        errores.append(f'faltan paquetes del sistema: {", ".join(faltan_apt)}')
    instaladas = {}
    for partes in info.values():
        if 'METADATA' not in partes:
            continue
        cabecera, rueda = BytesHeaderParser().parsebytes(partes['METADATA']), BytesHeaderParser().parsebytes(
            partes.get('WHEEL', b''))
        nombre, version = cabecera.get('Name', ''), cabecera.get('Version', '')
        if normalizar(nombre) in instaladas:
            errores.append(f'{nombre} aparece dos veces en site-packages')
        instaladas[normalizar(nombre)] = (nombre, version, hashlib.sha256(partes.get('RECORD', b'')).hexdigest(),
                                          ','.join(rueda.get_all('Tag') or ['?']),
                                          re.sub(r'\s+', '_', rueda.get('Generator') or '?'))
    listados, distinto, faltan = records(info, sumas)
    fuera = sorted(r for r in sumas if r.startswith(SITE) and r not in listados and '/__pycache__/' not in r
                   and r != SITE + 'README.txt')
    arranque = sorted(r for r in sumas if ARRANQUE.fullmatch(r) and r not in listados)
    if arranque:
        errores.append(f'se ejecuta al arrancar Python y no es de ningún RECORD de pip: {", ".join(arranque)}')
    avisos = [f'{len(lista)} {texto} (inventario.json)' for lista, texto in (
        (distinto, 'ficheros con otro sha256 que el de su RECORD'), (faltan, 'ficheros de un RECORD que no están'),
        (fuera, 'ficheros de site-packages fuera de todo RECORD')) if lista]
    for clave, (nombre, version) in fijadas.items():
        if clave not in instaladas:
            errores.append(f'falta {nombre}=={version} en site-packages')
        elif instaladas[clave][1] != version:
            errores.append(f'{nombre}: instalada {instaladas[clave][1]}, fijada {version}')
    sobran = sorted(set(instaladas) - set(fijadas) - {'pip'})
    if sobran:
        errores.append(f'site-packages trae distribuciones que no están en el lock: {", ".join(sobran)}')
    if 'pip' not in instaladas:
        errores.append('falta el pip de la base')
    carpeta = Path(carpeta)
    (carpeta / 'dpkg.txt').write_text(''.join(f'{p} {v} {a}\n' for p, v, a in paquetes), encoding='utf-8')
    (carpeta / 'pip.txt').write_text(''.join(f'{n}=={v} {r} etiquetas={t} generador={g}\n'
                                             for _, (n, v, r, t, g) in sorted(instaladas.items())), encoding='utf-8')
    resumen = {'dpkg': len(paquetes), 'site_packages': len(instaladas), 'lock': len(fijadas),
               'pip_base': (instaladas.get('pip') or ('', '?'))[1],
               'record': {'verificados': len(listados), 'sha256_distinto': distinto[:50], 'faltan': faltan[:50],
                          'fuera_de_record': fuera[:50]}, 'avisos': avisos, 'errores': errores}
    (carpeta / 'inventario.json').write_text(json.dumps(resumen, indent=1, ensure_ascii=False) + '\n',
                                             encoding='utf-8')
    print(json.dumps({k: v for k, v in resumen.items() if k != 'record'}, ensure_ascii=False))
    for aviso in avisos:
        print(f'::warning::Inventario: {aviso}', file=sys.stderr)
    for error in errores:
        print(f'::error::Inventario: {error}', file=sys.stderr)
    return 1 if errores else 0


def main():
    argumentos = sys.argv[1:]
    if argumentos[:1] == ['config'] and len(argumentos) == 6:
        return config(*argumentos[1:])
    if argumentos[:1] == ['inventario'] and len(argumentos) == 4:
        return inventario(*argumentos[1:])
    print(__doc__, file=sys.stderr)
    return 2


if __name__ == '__main__':
    sys.exit(main())
