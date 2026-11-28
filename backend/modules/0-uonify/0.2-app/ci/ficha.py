#!/usr/bin/env python3
"""Ficha de la imagen probada (paso F1.5a del plan F1): copia de conveniencia, nunca autoridad.

Uso, desde la raíz del repo, al final del job imagen: python3 -I ficha.py <carpeta de la ficha>
Junta lo que dejaron los pasos anteriores en la carpeta (motor.txt, build.log, build-meta.json,
inspeccion.json, manifiesto.json, config.json, imagen.json, fs-app.txt, esperado-app.txt, diff-app.txt,
fs-todo.txt, dpkg.txt, pip.txt, inventario.json, pruebas/…, migrations.lock, paquete-comprobado.txt,
manifiesto-migraciones.sha256, migraciones-nuevas/) con el origen del run (variables de GitHub y su
evento) y los datos de git, y escribe ficha.json (con el sha256 de cada fichero de la carpeta) y
resumen.md. Si falta una pieza porque un paso anterior falló, lo anota y sigue: la ficha también sirve
para investigar un run en rojo.
Condición 1 de REA: todo valor con peso (FsManifiesto, AppManifiesto, migraciones, cuenta de los
cambios de la CI, diffIDs) lo recalcula REA desde git, desde la imagen exportada o con la API de
GitHub. El «origen» lo escribe el mismo YAML que corre y los nombres de git los pone cada uno: son datos
para cruzar, no una prueba. Nunca lleva tokens, credenciales, correos ni valores de secretos (los de
prueba se borran antes de llegar aquí).
"""
import hashlib
import json
import os
import re
import subprocess
import sys
from pathlib import Path

B0 = 'backend/modules/0-uonify/0.2-app'
WORKFLOW = '.github/workflows/uonify-backend-ci.yml'
CI = (WORKFLOW, f'{B0}/ci', f'{B0}/Dockerfile', f'{B0}/.dockerignore', f'{B0}/migrations.lock')
DESVIACIONES = [
    'BuildKit: el v0.20.2 que lleva dentro el dockerd de Docker 28.0.4 del runner (driver docker), no uno fijado '
    'por digest: el job para si cambian Docker, BuildKit o el driver y, cuando REA fije el sha256 de dockerd '
    '(motor.txt), si cambia el binario. containerd se anota, no se fija: el contenido se comprueba por digest',
    'Paquetes de Debian: los de snapshot.debian.org a 20261014T212506Z (la hora de la capa apt del ancla), no '
    'los de deb.debian.org de ese día; la foto puede no ser lo que sirvió deb.debian.org a las 21:2x: la CI no '
    'lo compara, lo hace REA con dpkg.txt frente al ancla',
    'Ruedas de pip: mismas versiones que el ancla, sin hashes hasta F1.10 (M9 no queda compensado en la CI): '
    'REA compara pip.txt (sha256 de cada RECORD y etiquetas de cada rueda) y fs-todo.txt con el ancla',
    'Manifiesto Docker v2 suelto, sin attestations; las imágenes de DEV son OCI (la api viva, un índice con '
    'provenance: REA compara la config de su manifiesto linux/arm64)',
    'Sin .pyc en /app (las anclas traen 272): cada proceso compila en memoria al arrancar',
    'clips usa este mismo manifiesto con el command del compose (python -m app.run_clips_only_worker) y conv lo '
    'usará igual (python -m app.run_conversation_worker); el ancla de clips tenía ese Cmd en la imagen (F1.9) y '
    'la de conv (erp-20261110c, montada a mano el 10-11) trae otro /app: al desplegar este digest, el chat corre '
    'el de git',
    'No reproducible bit a bit: dos builds del mismo commit dan otro Id (fechas de git archive y de las '
    'migraciones, created, history, logs y cachés de apt y pip). Lo fijado es /app (FsManifiesto), la base, la '
    'config de arranque y las versiones; en F1.5b, un re-run con git-<sha> ya en ECR prueba ese digest, no '
    'reconstruye',
]
NOTA_CAMBIOS_CI = ('nombres que cada uno pone en git, no la cuenta de GitHub: REA establece la cuenta de cada cambio '
                   'con gh api repos/eticayservicios/mastererp-platform/commits/<sha>/pulls (user.login y '
                   'merged_by.login), el actor del push y la firma verificada del commit')


def git(*args):
    resultado = subprocess.run(('git', *args), stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
    return resultado.stdout.decode('utf-8', 'replace') if resultado.returncode == 0 else ''


def sha256_de(ruta):
    suma = hashlib.sha256()
    with open(ruta, 'rb') as fichero:
        for bloque in iter(lambda: fichero.read(1 << 20), b''):
            suma.update(bloque)
    return suma.hexdigest()


def json_de(ruta):
    try:
        return json.loads(ruta.read_text(encoding='utf-8'))
    except (OSError, ValueError):
        return 'falta: el paso que lo escribe no terminó'


def clave_valor(ruta):
    try:
        return dict(linea.split('=', 1) for linea in ruta.read_text(encoding='utf-8').splitlines() if '=' in linea)
    except OSError:
        return 'falta: el paso que lo escribe no terminó'


def evento():
    try:
        with open(os.environ['GITHUB_EVENT_PATH'], encoding='utf-8') as fichero:
            datos = json.load(fichero)
    except (KeyError, OSError, ValueError):
        return {}
    pr = datos.get('pull_request') or {}
    if pr:
        return {'pr': {'numero': pr.get('number'), 'autor': (pr.get('user') or {}).get('login'),
                       'head_sha': (pr.get('head') or {}).get('sha'), 'base_sha': (pr.get('base') or {}).get('sha')}}
    return {'push_antes': datos.get('before')}


def lineas_de(ruta):
    with open(ruta, 'rb') as fichero:
        return sum(1 for _ in fichero)


def main():
    if len(sys.argv) != 2:
        print('uso: ficha.py <carpeta de la ficha>', file=sys.stderr)
        return 2
    carpeta = Path(sys.argv[1])
    entorno = os.environ.get
    origen = {'commit': entorno('GITHUB_SHA'), 'ejecucion': f'{entorno("GITHUB_RUN_ID")}/{entorno("GITHUB_RUN_ATTEMPT")}',
              'workflow_ref': entorno('GITHUB_WORKFLOW_REF'), 'workflow_sha': entorno('GITHUB_WORKFLOW_SHA'),
              'evento': entorno('GITHUB_EVENT_NAME'), 'ref': entorno('GITHUB_REF'),
              'actor_id': entorno('GITHUB_ACTOR_ID'), 'lanzado_por': entorno('GITHUB_TRIGGERING_ACTOR'),
              'repositorio_id': entorno('GITHUB_REPOSITORY_ID'), 'blob_del_workflow': git('rev-parse', f'HEAD:{WORKFLOW}').strip(),
              'runner': f'{entorno("ImageOS", "?")} {entorno("ImageVersion", "?")}', **evento(),
              # Los árboles de git no cambian con el commit de fusión de prueba de un PR: son los del commit de dev
              # con el mismo contenido.
              'arboles': {nombre or '0.2-app': git('rev-parse', f'HEAD:{B0}' + (f'/{nombre}' if nombre else '')).strip()
                          for nombre in ('', 'app', 'tests', 'tools')}}
    ficheros_ci = {}
    for registro in git('ls-tree', '-r', 'HEAD', '--', *CI).splitlines():
        cabecera, ruta = registro.split('\t', 1)
        contenido = subprocess.run(('git', 'cat-file', 'blob', cabecera.split(' ')[2]), stdout=subprocess.PIPE).stdout
        ficheros_ci[ruta] = hashlib.sha256(contenido).hexdigest()
    cambios_ci = [dict(zip(('commit', 'autor_declarado', 'committer_declarado', 'fecha', 'asunto'), linea.split('\t', 4)))
                  for linea in git('log', '--format=%H%x09%an%x09%cn%x09%cI%x09%s', 'HEAD', '--', *CI).splitlines()]
    dockerfile = git('show', f'HEAD:{B0}/Dockerfile')
    base = re.findall(r'^FROM (\S+)', dockerfile, re.M)
    fs_app, esperado, fs_todo = carpeta / 'fs-app.txt', carpeta / 'esperado-app.txt', carpeta / 'fs-todo.txt'
    nuevas = sorted(p.name for p in (carpeta / 'migraciones-nuevas').glob('*.sql'))
    ficha = {
        'autoridad': 'ninguna: copia de conveniencia; REA recalcula desde git y desde la imagen exportada',
        'paso': 'F1.5a: build y pruebas sin push (no hay nada en ECR con este digest)',
        'origen': origen,
        'motor': clave_valor(carpeta / 'motor.txt'),
        'imagen_base': base,
        'postgres_de_las_pruebas': entorno('IMAGEN_PG'),
        'imagen': json_de(carpeta / 'imagen.json'),
        'app': {'FsManifiesto_sha256': sha256_de(fs_app) if fs_app.exists() else None,
                'AppManifiesto_sha256': sha256_de(esperado) if esperado.exists() else None,
                'entradas': sum(1 for _ in fs_app.open()) if fs_app.exists() else None,
                'igual_a_git': (carpeta / 'diff-app.txt').exists() and (carpeta / 'diff-app.txt').stat().st_size == 0,
                'lector_tar_sha256': ficheros_ci.get(f'{B0}/ci/lector_tar.py'),
                'esperado_app_sha256': ficheros_ci.get(f'{B0}/ci/esperado_app.py')},
        'fs_todo': {'sha256': sha256_de(fs_todo), 'entradas': lineas_de(fs_todo),
                    'lector_todo_sha256': ficheros_ci.get(f'{B0}/ci/lector_todo.py')} if fs_todo.exists() else None,
        'inventario': json_de(carpeta / 'inventario.json'),
        'pruebas': json_de(carpeta / 'pruebas' / 'pruebas.json'),
        'migraciones': {'lock': clave_valor(carpeta / 'migrations.lock'), 'nuevas_respecto_al_lock_anterior': nuevas,
                        'autor': 'lo establece REA en database, con el commit de cada migración nueva'},
        'ficheros_de_la_ci': ficheros_ci,
        'cambios_de_la_ci': cambios_ci,
        'cambios_de_la_ci_nota': NOTA_CAMBIOS_CI,
        'desviaciones': DESVIACIONES,
    }
    ficha['ficheros'] = {str(p.relative_to(carpeta)): sha256_de(p) for p in sorted(carpeta.rglob('*'))
                         if p.is_file() and p.name not in ('ficha.json', 'resumen.md')}
    (carpeta / 'ficha.json').write_text(json.dumps(ficha, indent=1, ensure_ascii=False) + '\n', encoding='utf-8')
    imagen = ficha['imagen'] if isinstance(ficha['imagen'], dict) else {}
    pruebas = ficha['pruebas'] if isinstance(ficha['pruebas'], dict) else {}
    filas = [('Commit', origen['commit']), ('Id (sha256 del manifiesto)', imagen.get('id', 'sin imagen')),
             ('Capas', imagen.get('capas', '?')), ('Motor', ficha['motor'].get('buildkit', '?') if isinstance(
                 ficha['motor'], dict) else '?'),
             ('/app igual a git', 'sí' if ficha['app']['igual_a_git'] else 'no o sin comprobar'),
             ('FsManifiesto (sha256)', ficha['app']['FsManifiesto_sha256'] or '?'),
             ('Manifiesto completo (fs-todo.txt)', f"{ficha['fs_todo']['entradas']} entradas" if ficha['fs_todo'] else '?'),
             ('Cadena dos veces', json.dumps(pruebas.get('cadena', 'sin resultado'), ensure_ascii=False)),
             ('Humo', json.dumps(pruebas.get('humo', 'sin resultado'), ensure_ascii=False)),
             ('Humo del worker de conversación', json.dumps(pruebas.get('humo_conversacion', 'sin resultado'),
                                                            ensure_ascii=False)),
             ('Huella de las migraciones', ficha['migraciones']['lock'].get('huella', '?') if isinstance(
                 ficha['migraciones']['lock'], dict) else '?')]
    (carpeta / 'resumen.md').write_text('### Imagen del backend (F1.5a, sin push)\n\n| Dato | Valor |\n| --- | --- |\n'
                                        + ''.join(f'| {a} | `{b}` |\n' for a, b in filas), encoding='utf-8')
    print(json.dumps({k: ficha[k] for k in ('origen', 'app')}, indent=1, ensure_ascii=False))
    return 0


if __name__ == '__main__':
    sys.exit(main())
