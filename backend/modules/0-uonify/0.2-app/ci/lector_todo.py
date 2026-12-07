#!/usr/bin/env python3
"""Manifiesto completo de ficheros de la imagen (paso F1.5a del plan F1): todo el tar de `docker export`.

Uso: docker export <contenedor creado y nunca arrancado> | python3 -I lector_todo.py
Misma forma canónica que lector_tar.py (condición 3.b de REA), sobre todas las entradas y sin parar por
rutas raras: cada byte de la ruta o del destino fuera de [A-Za-z0-9._/+=@:,~-] sale como %XX (el propio
%, como %25). Una línea por entrada, ordenadas por ruta y sin mtime:
  f <modo> <uid>:<gid> <tamaño> <sha256> <ruta>   fichero normal
  d <modo> <uid>:<gid> - - <ruta>/                carpeta
  l|h <modo> <uid>:<gid> - <destino> <ruta>       enlace simbólico | enlace duro
  ? <modo> <uid>:<gid> - <tipo> <ruta>            cualquier otro tipo
No quita nada, tampoco lo que añada docker create (.dockerenv, etc/hostname…): REA compara con un export
hecho igual. Va a la ficha (fs-todo.txt): con él se ve también lo que hay fuera de /app (site-packages,
/etc, /usr/local/bin) de una imagen de PR, que no se publica. Solo biblioteca estándar del python3 del
host: nada de la imagen se ejecuta (condición 2.a de REA).
"""
import hashlib
import re
import sys
import tarfile

FUERA = re.compile(rb'[^A-Za-z0-9._/+=@:,~-]')


def escapa(texto):
    crudo = texto.encode('utf-8', 'surrogateescape')
    return FUERA.sub(lambda m: b'%%%02X' % m.group()[0], crudo).decode('ascii')


def main():
    if len(sys.argv) != 1:
        print('uso: lector_todo.py  (tar de docker export por la entrada estándar)', file=sys.stderr)
        return 2
    filas = []
    with tarfile.open(fileobj=sys.stdin.buffer, mode='r|', encoding='utf-8', errors='surrogateescape') as tar:
        for miembro in tar:
            nombre = miembro.name[2:] if miembro.name.startswith('./') else miembro.name
            ruta = escapa(nombre.strip('/')) + ('/' if miembro.isdir() else '')
            base = f'{miembro.mode & 0o7777:04o} {miembro.uid}:{miembro.gid}'
            if miembro.isreg():
                suma, datos = hashlib.sha256(), tar.extractfile(miembro)
                for bloque in iter(lambda: datos.read(1 << 20), b''):
                    suma.update(bloque)
                fila = f'f {base} {miembro.size} {suma.hexdigest()} {ruta}'
            elif miembro.isdir():
                fila = f'd {base} - - {ruta}'
            elif miembro.issym() or miembro.islnk():
                fila = f'{"l" if miembro.issym() else "h"} {base} - {escapa(miembro.linkname)} {ruta}'
            else:
                fila = f'? {base} - {escapa(miembro.type.decode("latin-1"))} {ruta}'
            filas.append((ruta, fila))
    sys.stdout.write(''.join(fila + '\n' for _, fila in sorted(filas)))
    return 0


if __name__ == '__main__':
    sys.exit(main())
