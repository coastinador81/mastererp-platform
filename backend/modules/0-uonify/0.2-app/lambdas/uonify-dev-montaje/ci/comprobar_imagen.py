"""Comprobaciones de la imagen del motor con el python3 del runner (job imagen de uonify-montaje-medida.yml).

Sustituyen, como pasos automáticos de la CI, a la radiografía y el sello de REA (F2, paso 4;
que_cae_del_plan_viejo[3]). Ninguna corre nada de la imagen: leen lo que el workflow dejó en la ficha.
  manifiesto <id> <manifiesto.json> <config.json>: Id = sha256 del manifiesto (almacén containerd), una sola
    arquitectura (Lambda no admite imágenes multiarquitectura), linux/arm64, menos de 25.400 bytes
    (images-create.html) y la config de arranque del Dockerfile;
  arranque <carpeta>: lo que dejaron, con docker --network none, filmcraft-cli --version y --help, el
    --version con LD_DEBUG=libs y ci/en_imagen.py (awslambdaric con su runtime_client nativo, el enlace
    /work y el ping del handler); cada uno en <nombre>.out, .err y .codigo;
  humo <carpeta>: lo que dejó ci/humo.sh (F2, paso 8): el humo del handler, que tiene que salir bien y por
    la vía de Lambda («red-privada»), con el hijo sin TCP ni DNS (docker --network none), con las credenciales
    aisladas («cerrado») y con una sola línea de log; sin recibo, también deja su línea en el resumen;
  ensayo <carpeta>: lo que dejó ci/ensayo.sh (F2, paso 9, I3b): el evento «montaje» de 4 s con el FilmCraft de
    la imagen y un cubo de ficheros local, en completed, con el MP4, el .fcproj y recibo.json en el cubo;
  inventario <dpkg.txt> <pip.txt>: los paquetes de Debian (dpkg-query -W) y de pip (pip list --format=freeze).
Imprime el resumen en Markdown (para GITHUB_STEP_SUMMARY) y cada fallo como ::error:: en stderr. Sale con 1
si algo falla y con 2 si los argumentos no valen. Solo biblioteca estándar.
"""
import hashlib
import json
import pathlib
import re
import sys

TIPOS = ('application/vnd.docker.distribution.manifest.v2+json', 'application/vnd.oci.image.manifest.v1+json')
ARRANQUE = (['/usr/local/bin/python3', '-m', 'awslambdaric'], ['handler.manejar'], '10001:10001', '/opt/uonify/motor')
MANIFIESTO_MAXIMO = 25_400
AWSLAMBDARIC = '2.0.12'
PIP_FIJADOS = ('awslambdaric==2.0.12', 'simplejson==3.20.2')
WORK = {'enlace': True, 'destino': '/tmp/craft/work', 'uid': 0}
UID = 10001


def manifiesto(imagen, ruta_m, ruta_c):
    crudo = pathlib.Path(ruta_m).read_bytes()
    m, c = json.loads(crudo), json.loads(pathlib.Path(ruta_c).read_bytes())
    f = c.get('config') or {}
    capas = m.get('layers') or []
    fallos = [texto for texto, mal in (
        ('el Id no es el sha256 del manifiesto', 'sha256:' + hashlib.sha256(crudo).hexdigest() != imagen),
        ('no es un manifiesto de una sola arquitectura', m.get('mediaType') not in TIPOS or 'manifests' in m),
        ('no es linux/arm64', (c.get('os'), c.get('architecture')) != ('linux', 'arm64')),
        (f'el manifiesto tiene {len(crudo)} bytes y Lambda pide menos de {MANIFIESTO_MAXIMO}',
         len(crudo) >= MANIFIESTO_MAXIMO),
        ('la config de arranque no es la del Dockerfile',
         (f.get('Entrypoint'), f.get('Cmd'), f.get('User'), f.get('WorkingDir')) != ARRANQUE),
    ) if mal]
    resumen = [f'- Imagen `{imagen}`: un manifiesto ({m.get("mediaType")}, {len(crudo)} bytes, menos de '
               f'{MANIFIESTO_MAXIMO}), linux/arm64, {len(capas)} capas, '
               f'{sum(x.get("size", 0) for x in capas) / 1e6:.1f} MB comprimidos']
    return fallos, resumen


def leer(carpeta, nombre):
    """(código o None, salida, errores) que dejó el workflow para <nombre>."""
    base = pathlib.Path(carpeta)
    try:
        codigo = int((base / f'{nombre}.codigo').read_text(encoding='ascii').strip())
    except (OSError, ValueError):
        codigo = None
    textos = []
    for sufijo in ('out', 'err'):
        try:
            textos.append((base / f'{nombre}.{sufijo}').read_bytes().decode('utf-8', 'replace'))
        except OSError:
            textos.append('')
    return codigo, textos[0], textos[1]


def cargador(errores):
    """(pedidas, inicializadas): bibliotecas que busca y que inicializa el cargador, según LD_DEBUG=libs."""
    pedidas, iniciadas = [], []
    for linea in errores.splitlines():
        for patron, lista in ((r'find library=(\S+)', pedidas), (r'calling init: (\S+)', iniciadas)):
            coincide = re.search(patron, linea)
            if coincide and coincide.group(1) not in lista:
                lista.append(coincide.group(1))
    return pedidas, iniciadas


def arranque(carpeta):
    fallos, resumen = [], []
    codigo, salida, _ = leer(carpeta, 'version')
    version = salida.strip()
    if codigo != 0 or not version:
        fallos.append(f'filmcraft-cli --version salió con {codigo} y {"con" if version else "sin"} salida')
    resumen.append(f'- filmcraft-cli --version (docker --network none): `{version[:200]}`')
    codigo, salida, errores = leer(carpeta, 'ayuda')
    if codigo is None or codigo >= 125:
        fallos.append(f'filmcraft-cli --help salió con {codigo} (125 o más: docker no lo lanzó o murió por una '
                      'señal; 132 es SIGILL)')
    lineas = (salida.strip() or errores.strip()).splitlines()
    resumen.append(f'- filmcraft-cli --help: código {codigo}, {len(lineas)} líneas; la primera: '
                   f'`{(lineas or [""])[0][:160]}`')
    codigo, _, errores = leer(carpeta, 'ld_debug')
    pedidas, iniciadas = cargador(errores)
    if codigo != 0 or not iniciadas or 'error while loading shared libraries' in errores:
        fallos.append(f'LD_DEBUG=libs: --version salió con {codigo} o el cargador no inicializó ninguna biblioteca')
    resumen.append('- LD_DEBUG=libs (--version): busca ' + (', '.join(f'`{x}`' for x in pedidas) or 'nada')
                   + '; inicializa ' + (', '.join(f'`{x}`' for x in iniciadas) or 'nada'))
    codigo, salida, errores = leer(carpeta, 'en_imagen')
    try:
        datos = json.loads(salida.strip().splitlines()[-1])
    except (IndexError, ValueError):
        datos = {}
    if codigo != 0 or not isinstance(datos, dict) or not datos:
        fallos.append(f'ci/en_imagen.py salió con {codigo} sin su JSON: {errores.strip()[-300:]}')
        return fallos, resumen
    r, work = datos.get('ping') or {}, datos.get('work') or {}
    fallos += [texto for texto, mal in (
        (f'awslambdaric no es {AWSLAMBDARIC} con su runtime_client nativo ({datos.get("awslambdaricError")})',
         datos.get('awslambdaric') != AWSLAMBDARIC or datos.get('runtimeClient') is not True),
        (f'/work no es un enlace de root a {WORK["destino"]}: {work}', work != WORK),
        (f'el ping no salió bien ({datos.get("pingError")})',
         r.get('ok') is not True or r.get('binaryShaMatches') is not True),
        ('el hijo no se lanzó sin red', r.get('childNoNetwork') is not True or r.get('filmcraftExit') != 0),
        (f'el hijo no tuvo el filtro seccomp en docker (aislamiento {r.get("aislamientoRed")})',
         r.get('aislamientoRed') != 'seccomp'),
        ('el ping no da la misma versión que --version', r.get('filmcraftVersion') != version[:200]),
        ('el handler no corre con el usuario de la imagen', r.get('uid') != UID),
        ('el handler no dejó una sola línea de log', len(datos.get('log') or []) != 1),
    ) if mal]
    resumen.append(f'- awslambdaric {datos.get("awslambdaric")}, runtime_client nativo: '
                   f'{"sí" if datos.get("runtimeClient") else "no"} (lo que importa Lambda al arrancar); '
                   f'/work → `{work.get("destino")}` (uid {work.get("uid")})')
    resumen.append('- Ping del handler en la imagen (sin red):\n\n~~~json\n' + json.dumps(r, indent=2) + '\n~~~\n')
    return fallos, resumen


def humo(carpeta):
    codigo, salida, errores = leer(carpeta, 'humo')
    try:
        datos = json.loads(salida.strip().splitlines()[-1])
    except (IndexError, ValueError):
        datos = {}
    r = datos.get('humo') if isinstance(datos, dict) else None
    if codigo != 0 or not isinstance(r, dict):
        motivo = (datos.get('humoError') if isinstance(datos, dict) else None) or errores.strip()[-300:]
        return ([f'ci/en_imagen.py humo salió con {codigo} sin su recibo: {motivo}'],
                [f'- Humo en la imagen: MAL, sin recibo (código {codigo}): `{motivo or "sin texto"}`'])
    v, sonda = (r.get('mp4') or {}).get('video') or {}, r.get('redHijo') or {}
    credenciales = r.get('credenciales') if isinstance(r.get('credenciales'), dict) else {}
    fallos = [texto for texto, mal in (
        ('el humo no salió bien: ' + '; '.join(map(str, r.get('fallos') or ['sin motivo']))[:1500],
         r.get('ok') is not True),
        (f'el humo no fue por la vía de Lambda: aislamiento {r.get("aislamientoRed")} y se espera red-privada',
         r.get('aislamientoRed') != 'red-privada'),
        (f'el hijo del humo tenía red en docker --network none: {sonda}', r.get('childNoNetwork') is not True),
        (f'el hijo del humo no tiene las credenciales aisladas: {credenciales}',
         credenciales.get('aislamientoCredenciales') != 'cerrado'),
        ('el handler no dejó una sola línea de log', len(datos.get('log') or []) != 1),
    ) if mal]
    resumen = [f'- Humo en la imagen (docker como Lambda: sin red ni /dev/shm, 2 CPU, 3.008 MB, uid 10001 y sin '
               f'filtro seccomp): {"bien" if r.get("ok") is True else "MAL"}; MP4 {v.get("codec")} '
               f'{v.get("ancho")}×{v.get("alto")}, {v.get("muestras")} muestras y {v.get("segundos")} s; fases en ms '
               f'{r.get("fases")}; sonda del hijo {sonda}; credenciales '
               f'{credenciales.get("aislamientoCredenciales")}',
               '\n~~~json\n' + json.dumps(r, indent=2, ensure_ascii=False) + '\n~~~\n']
    return fallos, resumen


def ensayo(carpeta):
    """Lo que dejó ci/ensayo.sh (F2, paso 9, I3b): el evento «montaje» en completed y ok, mp4_check con 96±1, la
    reapertura, offlineMedia vacío, la limpieza verificada, la vía de Lambda, una línea de log y el cubo en verde
    (MP4 y .fcproj con su sha256, recibo.json igual que la respuesta y de menos de 64 KB, sin URL ni firma)."""
    codigo, salida, errores = leer(carpeta, 'ensayo')
    try:
        datos = json.loads(salida.strip().splitlines()[-1])
    except (IndexError, ValueError):
        datos = {}
    r = datos.get('ensayo') if isinstance(datos, dict) else None
    if codigo != 0 or not isinstance(r, dict):
        motivo = (datos.get('ensayoError') if isinstance(datos, dict) else None) or errores.strip()[-300:]
        return ([f'ci/ensayo.py salió con {codigo} sin su recibo: {motivo}'],
                [f'- Ensayo del evento «montaje»: MAL, sin recibo (código {codigo}): `{motivo or "sin texto"}`'])
    v, cubo = (r.get('mp4') or {}).get('video') or {}, datos.get('cubo') or {}
    recibo = cubo.get('recibo') or {}
    fallos = [texto for texto, mal in (
        (f'el ensayo no acabó bien: estado {r.get("estado")}; ' + '; '.join(map(str, r.get('fallos') or []))[:1500],
         r.get('estado') != 'completed' or r.get('ok') is not True),
        (f'el MP4 no pasa mp4_check con 96±1 fotogramas: {v.get("muestras")}',
         (r.get('mp4') or {}).get('ok') is not True or abs((v.get('muestras') or 0) - 96) > 1),
        ('el proyecto no se reabrió, offlineMedia no está vacío o la limpieza no se verificó',
         (r.get('projectReopened'), r.get('offlineMedia'), r.get('cleanupVerified')) != (True, [], True)),
        (f'el ensayo no fue por la vía de Lambda: aislamiento {r.get("aislamientoRed")}, childNoNetwork '
         f'{r.get("childNoNetwork")}', (r.get('aislamientoRed'), r.get('childNoNetwork')) != ('red-privada', True)),
        (f'el cubo no tiene el MP4 y el .fcproj subidos con su sha256: {cubo.get("mp4")}',
         cubo.get('mp4') != {'mp4': True, 'proyecto': True} or cubo.get('mp4Check') is not True),
        (f'recibo.json no está subido, no es igual que la respuesta o pasa de 64 KB: {recibo}',
         recibo.get('subido') is not True or recibo.get('igual') is not True or not 0 < recibo.get('bytes', 0) < 65536),
        ('la respuesta, el log o el recibo llevan una URL o la firma', cubo.get('sinUrlNiFirma') is not True),
        ('el montaje no dejó una sola línea de log', len(datos.get('log') or []) != 1),
    ) if mal]
    resumen = [f'- Ensayo del evento «montaje» (docker como Lambda, entradas desde un cubo de ficheros local): '
               f'{"bien" if not fallos else "MAL"}; estado {r.get("estado")}; MP4 {v.get("codec")} '
               f'{v.get("ancho")}×{v.get("alto")}, {v.get("muestras")} muestras; fases en ms {r.get("fases")}; '
               f'peticiones al cubo {datos.get("pedidas")}; recibo de {recibo.get("bytes")} bytes',
               '\n~~~json\n' + json.dumps(r, indent=2, ensure_ascii=False) + '\n~~~\n']
    return fallos, resumen


def inventario(ruta_dpkg, ruta_pip):
    dpkg = [x.split('\t') for x in pathlib.Path(ruta_dpkg).read_text(encoding='utf-8').splitlines() if x.strip()]
    pip = [x.strip() for x in pathlib.Path(ruta_pip).read_text(encoding='utf-8').splitlines() if x.strip()]
    libc = next((x[1] for x in dpkg if len(x) == 2 and x[0].split(':')[0] == 'libc6'), None)
    fallos = []
    if not dpkg or any(len(x) != 2 for x in dpkg):
        fallos.append('dpkg-query -W no dio «paquete<TAB>versión» en cada línea')
    faltan = [x for x in PIP_FIJADOS if x not in pip]
    if faltan:
        fallos.append('pip list no tiene ' + ', '.join(faltan))
    resumen = [f'- Inventario (ficha: dpkg.txt y pip.txt): {len(dpkg)} paquetes de Debian (libc6 {libc}) y '
               f'{len(pip)} de pip: ' + ', '.join(f'`{x}`' for x in pip)]
    return fallos, resumen


ORDENES = {'manifiesto': (manifiesto, 3), 'arranque': (arranque, 1), 'humo': (humo, 1), 'ensayo': (ensayo, 1),
           'inventario': (inventario, 2)}


def main(argv):
    orden = ORDENES.get(argv[1] if len(argv) > 1 else '')
    if not orden or len(argv) != 2 + orden[1]:
        print('uso: comprobar_imagen.py manifiesto <id> <manifiesto.json> <config.json> | arranque <carpeta> | '
              'humo <carpeta> | ensayo <carpeta> | inventario <dpkg.txt> <pip.txt>', file=sys.stderr)
        return 2
    fallos, resumen = orden[0](*argv[2:])
    for texto in fallos:
        print(f'::error::{texto}', file=sys.stderr)
    print('\n'.join(resumen))
    return 1 if fallos else 0


if __name__ == '__main__':
    sys.exit(main(sys.argv))
