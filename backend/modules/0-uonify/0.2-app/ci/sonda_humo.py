"""Humo de la API (paso F1.5a del plan F1): corre DENTRO del contenedor de la API, con su python.

Uso: docker exec -i <api> python - [--sin-red] < sonda_humo.py   (base: http://127.0.0.1:8000)
     python3 -I sonda_humo.py --base http://127.0.0.1:<puerto>      (pruebas de ci/probar.py)
Solo biblioteca estándar. Imprime un JSON con cada comprobación y sale con 1 si alguna falla:
- /api/health con el Host por defecto y con «api» (el que manda nginx): 200, cuerpo exacto y las 4
  cabeceras de seguridad (app/main.py:145-156 y :171-175);
- con un Host que TrustedHost no admite (dev.uonify.com): 400 (app/main.py:75);
- /api/auth/session con una cookie que no existe: 200 y {"authenticated": false}; consulta users y
  sessions, así que prueba el esquema migrado (app/auth.py:94-106);
- /api/auth/config: ready true, señal de que leyó google-oauth.json (app/settings.py:91-92);
- /openapi.json y /docs: 404, sin documentación pública (app/main.py:74);
- con --sin-red: ni TCP a 1.1.1.1:443 ni DNS de oauth2.googleapis.com (el contenedor no tiene salida).
"""
import json
import socket
import sys
import urllib.error
import urllib.request

SEGURAS = ('no-store', 'DENY', 'nosniff', 'no-referrer')


def pide(base, ruta, **cabeceras):
    peticion = urllib.request.Request(base + ruta, headers=cabeceras)
    try:
        with urllib.request.urlopen(peticion, timeout=10) as respuesta:
            return respuesta.status, respuesta.headers, respuesta.read()
    except urllib.error.HTTPError as error:
        return error.code, error.headers, error.read()


def como_json(cuerpo):
    try:
        return json.loads(cuerpo)
    except ValueError:
        return None


def main():
    argumentos = sys.argv[1:]
    base = 'http://127.0.0.1:8000'
    if argumentos[:1] == ['--base'] and len(argumentos) == 2:
        base, argumentos = argumentos[1], []
    sin_red = argumentos == ['--sin-red']
    if argumentos and not sin_red:
        print('uso: sonda_humo.py [--sin-red | --base <url>]', file=sys.stderr)
        return 2
    pruebas = {}

    def comprueba(nombre, condicion, detalle):
        pruebas[nombre] = {'ok': bool(condicion), 'detalle': detalle}

    for host in (None, 'api'):
        estado, cabeceras, cuerpo = pide(base, '/api/health', **({'Host': host} if host else {}))
        seguras = tuple(cabeceras.get(c) for c in ('Cache-Control', 'X-Frame-Options', 'X-Content-Type-Options',
                                                    'Referrer-Policy'))
        comprueba(f'health con Host {host or "por defecto"}',
                  estado == 200 and como_json(cuerpo) == {'status': 'ok', 'database': 'ok'} and seguras == SEGURAS,
                  [estado, cuerpo.decode('utf-8', 'replace')[:200], seguras])
    estado, _, cuerpo = pide(base, '/api/health', Host='dev.uonify.com')
    comprueba('Host no admitido', estado == 400, [estado, cuerpo.decode('utf-8', 'replace')[:80]])
    estado, _, cuerpo = pide(base, '/api/auth/session', Cookie='uonify_session=humo-ci')
    comprueba('sesión inexistente (consulta users y sessions)',
              estado == 200 and como_json(cuerpo) == {'authenticated': False},
              [estado, cuerpo.decode('utf-8', 'replace')[:200]])
    estado, _, cuerpo = pide(base, '/api/auth/config')
    comprueba('google-oauth.json leído', estado == 200 and (como_json(cuerpo) or {}).get('ready') is True,
              [estado, cuerpo.decode('utf-8', 'replace')[:200]])
    for ruta in ('/openapi.json', '/docs'):
        estado, _, _ = pide(base, ruta)
        comprueba(f'{ruta} cerrado', estado == 404, estado)
    if sin_red:
        try:
            socket.create_connection(('1.1.1.1', 443), timeout=3).close()
            salida = 'conecta'
        except OSError as error:
            salida = type(error).__name__
        comprueba('sin salida a internet (TCP)', salida != 'conecta', salida)
        try:
            socket.getaddrinfo('oauth2.googleapis.com', 443)
            dns = 'resuelve'
        except OSError as error:
            dns = type(error).__name__
        comprueba('sin DNS externo', dns != 'resuelve', dns)
    todo = all(prueba['ok'] for prueba in pruebas.values())
    print(json.dumps({'ok': todo, 'pruebas': pruebas}, ensure_ascii=False, indent=1))
    return 0 if todo else 1


if __name__ == '__main__':
    sys.exit(main())
