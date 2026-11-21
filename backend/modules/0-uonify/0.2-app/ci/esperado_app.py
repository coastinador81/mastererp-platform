#!/usr/bin/env python3
"""AppManifiesto (paso F1.5a del plan F1): lo que tiene que haber en /app, desde git y el puente.

Uso, desde cualquier carpeta del repo: python3 -I esperado_app.py <commit> <migrations.lock> <tarball>
Misma forma canónica que lector_tar.py, sobre el mismo subconjunto (condición 3.b de REA). Lee los
objetos de git del commit, nunca el árbol de trabajo, y el tarball del puente que fija el lock:
  backend/modules/0-uonify/0.2-app/{app,tests,tools}/** y requirements.lock  ->  app/<lo mismo>
  migrations/<NNN_tema>.sql del tarball                                         ->  app/migrations/<fichero>
que son los COPY del Dockerfile. Ficheros 0644 y carpetas 0755, de 0:0: es lo que da COPY (sin
--chown) desde el contexto que monta la CI (git archive con tar.umask 0022 y las migraciones de
migraciones.py). En git solo se admiten blobs 100644: un enlace, un ejecutable o un submódulo paran
aquí. No hay .pyc ni __pycache__: si la imagen los trae, sobran.
"""
import hashlib
import os
import re
import subprocess
import sys
import tarfile

B0 = 'backend/modules/0-uonify/0.2-app'
ORIGENES = ('app', 'tests', 'tools', 'requirements.lock')
MIGRACION = re.compile(r'migrations/([0-9]{3}_[a-z0-9]+(?:_[a-z0-9]+)*\.sql)')
TARBALL = re.compile(r'^tarball_sha256=([0-9a-f]{64})$', re.M)
RARA = re.compile(r'[\s"\\\x00-\x1f\x7f]')


def fallo(mensaje):
    sys.exit(f'FALLO: {mensaje}')


def git(*args, entrada=None):
    return subprocess.run(('git', *args), input=entrada, check=True, stdout=subprocess.PIPE).stdout


def fila_fichero(ruta, datos):
    return f'f 0644 0:0 {len(datos)} {hashlib.sha256(datos).hexdigest()} {ruta}'


def desde_git(commit):
    objetos = {}
    for registro in git('ls-tree', '-r', '-z', commit, '--', *(f'{B0}/{o}' for o in ORIGENES)).split(b'\0'):
        if not registro:
            continue
        cabecera, ruta = registro.split(b'\t', 1)
        modo, tipo, objeto = cabecera.decode('ascii').split(' ')
        ruta = ruta.decode('utf-8', 'replace')
        if (modo, tipo) != ('100644', 'blob') or RARA.search(ruta):
            fallo(f'entrada no admitida en git: {modo} {tipo} {ruta!r}')
        objetos['app/' + ruta[len(B0) + 1:]] = objeto
    if not objetos:
        fallo(f'{B0} no tiene app/, tests/, tools/ ni requirements.lock en {commit}')
    lote = git('cat-file', '--batch', entrada=''.join(o + '\n' for o in objetos.values()).encode('ascii'))
    filas, posicion = {}, 0
    for ruta, objeto in objetos.items():
        fin = lote.index(b'\n', posicion)
        nombre, tipo, tamano = lote[posicion:fin].decode('ascii').split(' ')
        if nombre != objeto or tipo != 'blob':
            fallo(f'git cat-file no devolvió el blob {objeto} de {ruta}')
        datos = lote[fin + 1:fin + 1 + int(tamano)]
        posicion = fin + 2 + int(tamano)
        filas[ruta] = fila_fichero(ruta, datos)
    return filas


def desde_tarball(ruta_lock, ruta_tarball):
    with open(ruta_lock, encoding='ascii') as fichero:
        fijado = TARBALL.findall(fichero.read())
    with open(ruta_tarball, 'rb') as fichero:
        datos = fichero.read()
    if len(fijado) != 1 or hashlib.sha256(datos).hexdigest() != fijado[0]:
        fallo('el tarball no es el que fija migrations.lock')
    filas = {}
    with tarfile.open(ruta_tarball, mode='r:gz') as tar:
        for miembro in tar:
            coincide = MIGRACION.fullmatch(miembro.name)
            if not miembro.isreg() or not coincide:
                fallo(f'miembro no admitido en el tarball: {miembro.name!r}')
            ruta = 'app/migrations/' + coincide.group(1)
            if ruta in filas:
                fallo(f'{ruta} está repetida en el tarball')
            filas[ruta] = fila_fichero(ruta, tar.extractfile(miembro).read())
    return filas


def main():
    if len(sys.argv) != 4:
        print('uso: esperado_app.py <commit> <migrations.lock> <migraciones.tar.gz>', file=sys.stderr)
        return 2
    commit, ruta_lock, ruta_tarball = sys.argv[1:]
    ruta_lock, ruta_tarball = os.path.abspath(ruta_lock), os.path.abspath(ruta_tarball)
    os.chdir(git('rev-parse', '--show-toplevel').decode('utf-8').strip())
    filas = desde_git(commit)
    migraciones = desde_tarball(ruta_lock, ruta_tarball)
    if set(filas) & set(migraciones):
        fallo('git ya trae app/migrations/: las migraciones solo vienen del puente (D4)')
    filas.update(migraciones)
    carpetas = {'app/'}
    for ruta in filas:
        partes = ruta.split('/')[:-1]
        carpetas.update('/'.join(partes[:i]) + '/' for i in range(1, len(partes) + 1))
    for carpeta in carpetas:
        filas[carpeta] = f'd 0755 0:0 - - {carpeta}'
    sys.stdout.write(''.join(filas[ruta] + '\n' for ruta in sorted(filas)))
    return 0


if __name__ == '__main__':
    sys.exit(main())
