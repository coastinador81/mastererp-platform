#!/usr/bin/env python3
"""FsManifiesto (paso F1.5a del plan F1): lo que hay bajo un prefijo del tar de `docker export`.

Uso: docker export <contenedor creado y nunca arrancado> | python3 -I lector_tar.py app/
Solo usa la biblioteca estándar del python3 del host: nada de la imagen se ejecuta (condición 2.a de
REA). REA corre este mismo fichero, fijado por su sha256, contra la imagen que descarga (su P3).
Forma canónica (condición 3.b de REA), una línea por entrada, ordenadas por ruta y sin mtime:
  f <modo> <uid>:<gid> <tamaño> <sha256> <ruta>   fichero normal
  d <modo> <uid>:<gid> - - <ruta>/                carpeta
  l <modo> <uid>:<gid> - <destino> <ruta>         enlace simbólico
  h <modo> <uid>:<gid> - <destino> <ruta>         enlace duro
  ? <modo> <uid>:<gid> - <tipo> <ruta>            cualquier otro tipo
El modo va en octal de 4 cifras. Un .pyc o un __pycache__ no está en git: si la imagen lo trae, sale
aquí y no en esperado_app.py, y el diff lo enseña. Para con una ruta repetida o con espacios, comillas,
barras invertidas o caracteres de control, que romperían la forma canónica.
"""
import hashlib
import re
import sys
import tarfile

RARA = re.compile(r'[\s"\\\x00-\x1f\x7f]')


def fallo(mensaje):
    sys.exit(f'FALLO: {mensaje}')


def main():
    if len(sys.argv) != 2 or not sys.argv[1].endswith('/') or sys.argv[1].startswith('/'):
        print('uso: lector_tar.py <prefijo relativo terminado en />  (tar por la entrada estándar)',
              file=sys.stderr)
        return 2
    prefijo, filas = sys.argv[1], {}
    with tarfile.open(fileobj=sys.stdin.buffer, mode='r|') as tar:
        for miembro in tar:
            ruta = miembro.name[2:] if miembro.name.startswith('./') else miembro.name
            ruta = ruta.strip('/') + ('/' if miembro.isdir() else '')
            if not ruta.startswith(prefijo):
                continue
            if RARA.search(ruta) or RARA.search(miembro.linkname or ''):
                fallo(f'ruta o destino con espacios, comillas o caracteres de control: {ruta!r}')
            if ruta in filas:
                fallo(f'ruta repetida en el tar: {ruta}')
            base = f'{miembro.mode & 0o7777:04o} {miembro.uid}:{miembro.gid}'
            if miembro.isreg():
                suma, datos = hashlib.sha256(), tar.extractfile(miembro)
                for bloque in iter(lambda: datos.read(1 << 20), b''):
                    suma.update(bloque)
                filas[ruta] = f'f {base} {miembro.size} {suma.hexdigest()} {ruta}'
            elif miembro.isdir():
                filas[ruta] = f'd {base} - - {ruta}'
            elif miembro.issym():
                filas[ruta] = f'l {base} - {miembro.linkname} {ruta}'
            elif miembro.islnk():
                filas[ruta] = f'h {base} - {miembro.linkname} {ruta}'
            else:
                filas[ruta] = f'? {base} - {miembro.type.decode("latin-1")!r} {ruta}'
    sys.stdout.write(''.join(filas[ruta] + '\n' for ruta in sorted(filas)))
    return 0


if __name__ == '__main__':
    sys.exit(main())
