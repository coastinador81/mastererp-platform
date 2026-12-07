"""Primera etapa de la imagen del motor (F2, paso 4): baja FilmCraft 0.9.0 y comprueba sus huellas.

Decisión 4 del dueño (D-MONTAJE-F2-DECISIONES-3-4-20261124): el paquete de la release oficial v0.9.0 de
github.com/storytold/filmcraft, con su tamaño, su sha256 y el sha256 del binario fijados aquí, en git.
- Huella distinta (tamaño, sha256 del paquete o del binario, o un fichero que falta o no es normal): para
  con «HUELLA DISTINTA:» y código 3, sin reintentar. Se vuelve a preguntar al dueño.
- Fallo de red (sin conexión, plazo, corte a medias, 429 o 5xx): hasta 3 intentos, con 30 y 60 s de
  espera; si no, código 4 y se puede relanzar el run una vez.
- Otro 4xx (la release ya no está o GitHub no la sirve): para a la primera con «RELEASE NO DISPONIBLE:» y
  código 5, sin reintentar. Se pregunta al dueño.
El workflow distingue las dos marcas en el log del build; cada una va al principio de su línea.
Extrae solo bin/filmcraft-cli (0555) y los 5 textos de licencia (0444), cada uno a un nombre fijo: no
sigue rutas, enlaces ni modos del tar, y solo lo abre después de comprobar su sha256. Ni la GUI, ni los
iconos, ni install.sh. Solo biblioteca estándar; lo lanza el Dockerfile de esta carpeta.

Uso: python3 -I descargar_filmcraft.py <carpeta de salida nueva>
"""
import hashlib
import http.client
import os
import sys
import tarfile
import tempfile
import time
import urllib.error
import urllib.request

URL = 'https://github.com/storytold/filmcraft/releases/download/v0.9.0/filmcraft-0.9.0-linux-aarch64.tar.gz'
BYTES = 66_847_500
SHA256_PAQUETE = 'ee0a54c2154ab34600a6d1c98a3348ac3bbcc5f44961dfa42c2c16b3a6f13c79'
SHA256_CLI = 'fbcc344b985c4330c63f2e967e2e3c7be160c13b68c3dfd0861932e9949559aa'
RAIZ = 'filmcraft-0.9.0-linux-aarch64/'
DOC = RAIZ + 'share/doc/filmcraft/'
# Ruta en el tar → (ruta en la salida, modo). Inventario del paquete: art02-validation-20261018,
# linux-package-manifest.json (licenseFiles) y la radiografía de REA del 22-10.
EXTRAER = {
    RAIZ + 'bin/filmcraft-cli': ('bin/filmcraft-cli', 0o555),
    DOC + 'LICENSE-MIT': ('licencias/LICENSE-MIT', 0o444),
    DOC + 'LICENSE-APACHE': ('licencias/LICENSE-APACHE', 0o444),
    DOC + 'OFL-biz-ud-mincho.txt': ('licencias/OFL-biz-ud-mincho.txt', 0o444),
    DOC + 'OFL-biz-ud-pgothic.txt': ('licencias/OFL-biz-ud-pgothic.txt', 0o444),
    DOC + 'OFL-shippori-mincho.txt': ('licencias/OFL-shippori-mincho.txt', 0o444),
}
ESPERAS = (30, 60)
TROZO = 1 << 20


class Huella(Exception):
    """El paquete no es el de la decisión 4: no se reintenta."""


class Red(Exception):
    """Fallo de transporte: se puede reintentar."""


def bajar(destino):
    """Escribe el paquete en destino y devuelve (bytes, sha256). Lee como mucho BYTES + 1."""
    peticion = urllib.request.Request(URL, headers={'User-Agent': 'uonify-montaje-ci'})
    try:
        with urllib.request.urlopen(peticion, timeout=60) as respuesta, open(destino, 'wb') as fichero:
            anunciado = respuesta.headers.get('Content-Length') or ''
            resumen, total = hashlib.sha256(), 0
            while total <= BYTES:
                trozo = respuesta.read(min(TROZO, BYTES + 1 - total))
                if not trozo:
                    break
                fichero.write(trozo)
                resumen.update(trozo)
                total += len(trozo)
    except urllib.error.HTTPError as error:
        if error.code == 429 or error.code >= 500:
            raise Red(f'HTTP {error.code}') from None
        raise
    except (urllib.error.URLError, http.client.HTTPException, OSError) as error:
        raise Red(f'{type(error).__name__}: {error}') from None
    if anunciado.isdigit() and total < int(anunciado) <= BYTES:
        raise Red(f'descarga cortada: {total} de {anunciado} bytes')
    return total, resumen.hexdigest()


def extraer(paquete, salida):
    """Copia los ficheros de EXTRAER a salida, con su modo, y exige el sha256 del binario."""
    vistos = set()
    with tarfile.open(paquete, 'r:gz') as tar:
        for miembro in tar:
            destino = EXTRAER.get(miembro.name)
            if destino is None:
                continue
            if not miembro.isreg() or miembro.name in vistos:
                raise Huella(f'{miembro.name} no es un fichero normal o está repetido en el paquete')
            vistos.add(miembro.name)
            datos = tar.extractfile(miembro).read()
            ruta = os.path.join(salida, destino[0])
            os.makedirs(os.path.dirname(ruta), mode=0o755, exist_ok=True)
            with open(ruta, 'xb') as fichero:
                fichero.write(datos)
            os.chmod(ruta, destino[1])
            print(f'{destino[0]}: {len(datos)} bytes, sha256 {hashlib.sha256(datos).hexdigest()}')
    faltan = sorted(set(EXTRAER) - vistos)
    if faltan:
        raise Huella('faltan en el paquete: ' + ', '.join(faltan))
    with open(os.path.join(salida, 'bin/filmcraft-cli'), 'rb') as fichero:
        cli = hashlib.sha256(fichero.read()).hexdigest()
    if cli != SHA256_CLI:
        raise Huella(f'filmcraft-cli tiene sha256 {cli} y se espera {SHA256_CLI}')


def main(argv):
    if len(argv) != 2:
        print('uso: python3 -I descargar_filmcraft.py <carpeta de salida nueva>', file=sys.stderr)
        return 2
    salida = argv[1]
    os.makedirs(salida, mode=0o755)
    with tempfile.TemporaryDirectory() as trabajo:
        paquete = os.path.join(trabajo, 'filmcraft.tar.gz')
        for intento, espera in enumerate((*ESPERAS, None), 1):
            try:
                total, huella = bajar(paquete)
                break
            except Red as error:
                if espera is None:
                    print(f'ERROR DE RED tras {intento} intentos ({error}): se puede relanzar el run una vez.',
                          file=sys.stderr)
                    return 4
                print(f'Intento {intento}: {error}. Otro intento en {espera} s.', file=sys.stderr)
                time.sleep(espera)
            except urllib.error.HTTPError as error:
                print(f'RELEASE NO DISPONIBLE: la release oficial responde HTTP {error.code}. No reintentar: '
                      'preguntar al dueño (decisión 4).', file=sys.stderr)
                return 5
        try:
            if total != BYTES or huella != SHA256_PAQUETE:
                raise Huella(f'el paquete tiene {total} bytes y sha256 {huella}; se esperan {BYTES} bytes y '
                             f'sha256 {SHA256_PAQUETE}')
            print(f'Paquete: {total} bytes, sha256 {huella} (decisión 4)')
            extraer(paquete, salida)
        except Huella as error:
            print(f'HUELLA DISTINTA: {error}. No reintentar: preguntar al dueño (decisión 4).', file=sys.stderr)
            return 3
    print(f'filmcraft-cli: sha256 {SHA256_CLI}')
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv))
