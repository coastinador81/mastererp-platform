#!/usr/bin/env python3
"""migrations.lock y el paquete de migraciones del puente (paso F1.5a del plan F1).

Uso, con el python3 del runner (solo biblioteca estándar):
  python3 -I migraciones.py lock <migrations.lock>
      Comprueba el formato e imprime commit= y clave=migraciones/<commit>.tar.gz (job comprobaciones; el
      job migraciones, el del token, lee las mismas 6 líneas con una regex de bash, sin scripts del repo).
  python3 -I migraciones.py comprobar <migrations.lock> <migraciones.tar.gz>
      Comprueba el paquete contra el lock e imprime las 5 líneas que imprime empaquetar.py del puente.
  python3 -I migraciones.py extraer <migrations.lock> <migraciones.tar.gz> <carpeta nueva> <manifiesto>
      Lo mismo y, si todo cuadra, escribe cada migración en <carpeta nueva> (0755; ficheros 0644) y el
      manifiesto «<sha256>  <fichero>» en el orden de migrate().
  python3 -I migraciones.py nuevas <migrations.lock> <migraciones.tar.gz> <lock anterior | -> <carpeta>
      Copia en <carpeta> el texto de las migraciones posteriores a la «ultima» del lock anterior.

migrations.lock (git manda; el artefacto entre jobs y la ficha solo transportan): exactamente estas 6
líneas, en este orden, con salto final. La primera fija migraciones/<commit>.tar.gz; las otras 5 son la
salida de empaquetar.py del puente (database modules/0-uonify/0.2-app/ci) para ese commit.
  commit=<40 hex>  ficheros=<n>  ultima=<NNN_tema.sql>  huella=<64 hex>  tar_sha256=<64 hex>
  tarball_sha256=<64 hex>
Comprobar no confía en el tarball: lo recorre sin extractall, exige ficheros normales con nombre
migrations/NNN_<tema>.sql, sin repetir y en orden, en UTF-8 y sin CR (así el sha256 de cada fichero es
el checksum que guarda migrate()), y recalcula las 5 líneas. Cualquier diferencia para el job.
"""
import gzip
import hashlib
import io
import os
import re
import sys
import tarfile
from pathlib import Path

NOMBRE = r'[0-9]{3}_[a-z0-9]+(?:_[a-z0-9]+)*\.sql'
MIEMBRO = re.compile(rf'migrations/({NOMBRE})')
LOCK = re.compile(
    r'commit=(?P<commit>[0-9a-f]{40})\n'
    r'ficheros=(?P<ficheros>[1-9][0-9]{0,3})\n'
    rf'ultima=(?P<ultima>{NOMBRE})\n'
    r'huella=(?P<huella>[0-9a-f]{64})\n'
    r'tar_sha256=(?P<tar_sha256>[0-9a-f]{64})\n'
    r'tarball_sha256=(?P<tarball_sha256>[0-9a-f]{64})\n')
MAX_TARBALL = 64 * 1024 * 1024
MAX_TAR = 256 * 1024 * 1024


def fallo(mensaje):
    sys.exit(f'FALLO: {mensaje}')


def sha256(datos):
    return hashlib.sha256(datos).hexdigest()


def leer_lock(ruta):
    datos = Path(ruta).read_bytes()
    try:
        texto = datos.decode('ascii')
    except UnicodeDecodeError:
        fallo(f'{ruta} no es ASCII')
    coincide = LOCK.fullmatch(texto) if len(datos) <= 1024 else None
    if not coincide:
        fallo(f'{ruta} no tiene el formato de 6 líneas (commit, ficheros, ultima, huella, tar_sha256 y '
              'tarball_sha256, en ese orden y con salto final)')
    return coincide.groupdict()


def leer_tarball(ruta):
    with open(ruta, 'rb') as fichero:
        datos = fichero.read(MAX_TARBALL + 1)
    if len(datos) > MAX_TARBALL:
        fallo(f'{ruta} pasa de {MAX_TARBALL} bytes')
    return datos


def descomprimir(datos):
    with gzip.GzipFile(fileobj=io.BytesIO(datos), mode='rb') as gz:
        crudo = gz.read(MAX_TAR + 1)
    if len(crudo) > MAX_TAR:
        fallo(f'el tar descomprimido pasa de {MAX_TAR} bytes')
    return crudo


def miembros(crudo):
    """[(nombre, bytes)] del tar, validados uno a uno y en el orden del tar."""
    entradas, vistos = [], set()
    with tarfile.open(fileobj=io.BytesIO(crudo), mode='r:') as tar:
        for miembro in tar:
            coincide = MIEMBRO.fullmatch(miembro.name)
            if not miembro.isreg() or not coincide:
                fallo(f'miembro no admitido en el tarball: {miembro.name!r}')
            nombre = coincide.group(1)
            if nombre in vistos:
                fallo(f'{nombre} está repetido en el tarball')
            vistos.add(nombre)
            datos = tar.extractfile(miembro).read()
            try:
                texto = datos.decode('utf-8')
            except UnicodeDecodeError:
                fallo(f'{nombre}: no es UTF-8')
            if '\r' in texto:
                fallo(f'{nombre}: lleva CR')
            entradas.append((nombre, datos))
    if not entradas:
        fallo('el tarball no trae ninguna migración')
    if [nombre for nombre, _ in entradas] != sorted(vistos):
        fallo('las migraciones del tarball no van en el orden de migrate() (por nombre)')
    return entradas


def comprobar(lock, ruta_tarball):
    """Comprueba el paquete contra el lock; devuelve (entradas, manifiesto en bytes)."""
    datos = leer_tarball(ruta_tarball)
    if sha256(datos) != lock['tarball_sha256']:
        fallo(f'el tarball tiene sha256 {sha256(datos)} y migrations.lock fija {lock["tarball_sha256"]}')
    crudo = descomprimir(datos)
    entradas = miembros(crudo)
    manifiesto = ''.join(f'{sha256(contenido)}  {nombre}\n' for nombre, contenido in entradas).encode('ascii')
    calculado = (f'ficheros={len(entradas)}\nultima={entradas[-1][0]}\nhuella={sha256(manifiesto)}\n'
                 f'tar_sha256={sha256(crudo)}\ntarball_sha256={sha256(datos)}\n')
    fijado = ''.join(f'{clave}={lock[clave]}\n'
                     for clave in ('ficheros', 'ultima', 'huella', 'tar_sha256', 'tarball_sha256'))
    if calculado != fijado:
        fallo('el paquete no es el de migrations.lock:\n  calculado:\n    '
              + calculado.strip().replace('\n', '\n    ') + '\n  fijado:\n    '
              + fijado.strip().replace('\n', '\n    '))
    return entradas, manifiesto, calculado


def escribir_nuevo(ruta, datos, modo=0o644):
    descriptor = os.open(ruta, os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, 'O_NOFOLLOW', 0), 0o600)
    with os.fdopen(descriptor, 'wb') as fichero:
        fichero.write(datos)
        os.fchmod(fichero.fileno(), modo)


def extraer(lock, ruta_tarball, destino, ruta_manifiesto):
    entradas, manifiesto, calculado = comprobar(lock, ruta_tarball)
    destino = Path(destino)
    if os.path.lexists(destino):
        fallo(f'{destino} ya existe: la carpeta de las migraciones tiene que ser nueva')
    destino.mkdir()
    destino.chmod(0o755)
    for nombre, datos in entradas:
        escribir_nuevo(destino / nombre, datos)
    escribir_nuevo(Path(ruta_manifiesto), manifiesto)
    return calculado


def nuevas(lock, ruta_tarball, ruta_anterior, destino):
    entradas, _, _ = comprobar(lock, ruta_tarball)
    destino = Path(destino)
    destino.mkdir(parents=True, exist_ok=True)
    if ruta_anterior == '-':
        print(f'primer lock en git: {len(entradas)} migraciones; las nuevas respecto a lo que corre en DEV '
              'las calcula REA')
        return
    ultima_anterior = leer_lock(ruta_anterior)['ultima']
    lista = [(nombre, datos) for nombre, datos in entradas if nombre > ultima_anterior]
    for nombre, datos in lista:
        escribir_nuevo(destino / nombre, datos)
    print(f'{len(lista)} nuevas desde {ultima_anterior}: ' + (', '.join(n for n, _ in lista) or 'ninguna'))


def main():
    argumentos = sys.argv[1:]
    orden = argumentos[0] if argumentos else ''
    if orden == 'lock' and len(argumentos) == 2:
        lock = leer_lock(argumentos[1])
        print(f'commit={lock["commit"]}\nclave=migraciones/{lock["commit"]}.tar.gz')
    elif orden == 'comprobar' and len(argumentos) == 3:
        sys.stdout.write(comprobar(leer_lock(argumentos[1]), argumentos[2])[2])
    elif orden == 'extraer' and len(argumentos) == 5:
        sys.stdout.write(extraer(leer_lock(argumentos[1]), *argumentos[2:]))
    elif orden == 'nuevas' and len(argumentos) == 5:
        nuevas(leer_lock(argumentos[1]), *argumentos[2:])
    else:
        print(__doc__, file=sys.stderr)
        return 2
    return 0


if __name__ == '__main__':
    sys.exit(main())
