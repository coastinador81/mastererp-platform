"""El cubo de medida y los logs de la función, desde el runner del job medida (F2, paso 9, I4), para caso.py.

Con las credenciales de uonify-dev-gha-montaje, que solo puede leer, escribir y listar el cubo y filtrar los logs de
la función (infrastructure, ops/ci.yml: ObjetosDelCuboDeMedida, ListarElCuboDeMedida y LeerSusLogs; el límite de
ops/base.yml deja lo mismo). Nada borra: los objetos caducan a los 14 días.
- cliente_s3(): s3v4, eu-west-1, el endpoint https://s3.eu-west-1.amazonaws.com y estilo virtual. Así el host de
  cada URL es el del cubo, el único nombre que, junto con s3.eu-west-1, resuelve el filtro DNS de la VPC. Sin
  checksums que la operación no pida (when_required).
- firmar() y revisar_url(): cada URL dura 3.600 s (la sesión de 1 h la corta antes). revisar_url exige el host
  EXACTO del cubo, la ruta de su clave, SigV4 de eu-west-1 y s3, X-Amz-SignedHeaders = host (el transporte de la
  Lambda solo manda Host y Content-Length) y ningún parámetro de checksum; y que contrato.partes_url la admita,
  como la Lambda. Sus motivos nunca llevan nada de la URL.
- subir(): PutObject de un fichero con su MD5 frente al ETag (SSE-S3 y una sola parte: el ETag es el MD5).
- leer(): el objeto entero, o None si no está (con ListBucket, una clave que falta da 404, no 403).
- bajar(): a un fichero, con su sha256, sus bytes y sus MB/s.
- buscar_report(): la línea REPORT de una invocación por FilterLogEvents, con las reglas de funcion.linea_report.
- limpio(): nada de una URL en un texto o un dict (tapa.tapar y cada http(s)://… como «<url>»).
boto3 solo se importa al crear un cliente: las pruebas pasan clientes falsos.
"""
import hashlib
import os
import re
import time
import urllib.parse

import contrato
import funcion
import tapa

CUBO, HOST = contrato.CUBO, contrato.HOST_CUBO
REGION, ENDPOINT = funcion.REGION, 'https://s3.eu-west-1.amazonaws.com'
CADUCIDAD = 3600
GRUPO = '/aws/lambda/' + funcion.FUNCION
MARCA = 'marcas/cancelar'
ALGORITMO, ALCANCE = 'AWS4-HMAC-SHA256', f'/{REGION}/s3/aws4_request'
URL = re.compile(r'https?://[^\s"\'<>`\\]+', re.I)
TROZO = 1 << 20


def cliente_s3(sesion=None, marca=False):
    """El cliente de S3 de la CI (las pruebas de la firma le pasan una sesión con credenciales falsas). Con marca,
    plazos cortos: escribir la marca al cancelar no puede quedarse colgado."""
    import boto3
    from botocore.config import Config
    plazos = {'connect_timeout': 5, 'read_timeout': 10} if marca else {'connect_timeout': 10, 'read_timeout': 120}
    return (sesion or boto3.session.Session()).client('s3', endpoint_url=ENDPOINT, config=Config(
        region_name=REGION, signature_version='s3v4', s3={'addressing_style': 'virtual'},
        request_checksum_calculation='when_required', response_checksum_validation='when_required',
        retries={'total_max_attempts': 2 if marca else 3, 'mode': 'standard'}, **plazos))


def clientes():
    """{'lam', 's3', 'logs', 'marca'}: Lambda (funcion.cliente: un intento), S3, CloudWatch Logs y otro S3 para la
    marca de cancelación (con su propio pool: se usa desde otro hilo)."""
    import boto3
    from botocore.config import Config
    logs = boto3.client('logs', config=Config(region_name=REGION, connect_timeout=10, read_timeout=60,
                                              retries={'total_max_attempts': 3, 'mode': 'standard'}))
    return {'lam': funcion.cliente(), 's3': cliente_s3(), 'logs': logs, 'marca': cliente_s3(marca=True)}


def prefijo(caso, entorno=None):
    """ejecuciones/<run>-<intento>/<caso>/: cada intento de cada run tiene su carpeta (y su marca)."""
    entorno = os.environ if entorno is None else entorno
    run, intento = entorno.get('GITHUB_RUN_ID', ''), entorno.get('GITHUB_RUN_ATTEMPT', '')
    if not (re.fullmatch(r'[1-9][0-9]{0,19}', run) and re.fullmatch(r'[1-9][0-9]{0,3}', intento)):
        raise ValueError('GITHUB_RUN_ID y GITHUB_RUN_ATTEMPT no son números')
    return f'ejecuciones/{run}-{intento}/{caso}/'


def clave_entrada(base, entrada):
    return f'{base}entradas/{entrada["relativePath"]}'


def clave_salida(base, relativa):
    return f'{base}salidas/{relativa.rsplit("/", 1)[-1]}'


def firmar(s3, clave, metodo):
    """La URL firmada de clave para 'get' o 'put' (GetObject o PutObject), por CADUCIDAD segundos."""
    return s3.generate_presigned_url(f'{metodo}_object', Params={'Bucket': CUBO, 'Key': clave}, ExpiresIn=CADUCIDAD)


def revisar_url(url, clave):
    """[] si la Lambda aceptaría la URL firmada de clave; si no, los motivos, sin nada de la URL."""
    try:
        partes = urllib.parse.urlsplit(url) if isinstance(url, str) else None
        pares = urllib.parse.parse_qsl(partes.query, keep_blank_values=True) if partes else None
    except ValueError:
        pares = None
    if pares is None:
        return ['no es una URL']
    uno = dict(pares)
    motivos = [texto for texto, mal in (
        ('no es https', partes.scheme != 'https'),
        ('el host no es exactamente el del cubo', partes.netloc != HOST),
        ('la ruta no es la de su clave', urllib.parse.unquote(partes.path) != '/' + clave),
        ('con fragmento', bool(partes.fragment)),
        ('un parámetro repetido', len(uno) != len(pares)),
        ('no es SigV4', uno.get('X-Amz-Algorithm') != ALGORITMO),
        ('no es de eu-west-1 y s3', not uno.get('X-Amz-Credential', '').endswith(ALCANCE)),
        (f'no caduca a los {CADUCIDAD} s', uno.get('X-Amz-Expires') != str(CADUCIDAD)),
        ('X-Amz-SignedHeaders no es host', uno.get('X-Amz-SignedHeaders') != 'host'),
        ('lleva parámetros de checksum', any('checksum' in nombre.lower() for nombre in uno)),
        ('sin firma de 64 hex', not re.fullmatch(r'[0-9a-f]{64}', uno.get('X-Amz-Signature', ''))),
    ) if mal]
    try:
        contrato.partes_url(url)
    except contrato.ErrorContrato as error:  # su texto dice el campo y la regla, nunca la URL
        motivos.append(f'contrato: {error}')
    return motivos


def resumenes(ruta):
    """(bytes, md5, sha256) de un fichero, por trozos."""
    md5, sha, total = hashlib.md5(usedforsecurity=False), hashlib.sha256(), 0
    with open(ruta, 'rb') as fichero:
        for trozo in iter(lambda: fichero.read(TROZO), b''):
            md5.update(trozo)
            sha.update(trozo)
            total += len(trozo)
    return total, md5.hexdigest(), sha.hexdigest()


def subir(s3, clave, ruta):
    """PutObject de ruta en clave, en una sola parte; ValueError si el ETag no es su MD5. {'bytes', 'sha256'}."""
    total, md5, sha = resumenes(ruta)
    with open(ruta, 'rb') as fichero:
        respuesta = s3.put_object(Bucket=CUBO, Key=clave, Body=fichero, ContentLength=total)
    if str(respuesta.get('ETag', '')).strip('"') != md5:
        raise ValueError(f'{os.path.basename(clave)}: el ETag del cubo no es el MD5 de lo subido')
    return {'bytes': total, 'sha256': sha}


def no_esta(error):
    """True si el error de S3 dice que la clave no existe (404)."""
    respuesta = getattr(error, 'response', None) or {}
    return str((respuesta.get('Error') or {}).get('Code')) in ('NoSuchKey', 'NotFound', '404')


def leer(s3, clave):
    """El objeto entero, o None si no está."""
    try:
        return s3.get_object(Bucket=CUBO, Key=clave)['Body'].read()
    except Exception as error:
        if no_esta(error):
            return None
        raise


def esperar(s3, clave, hasta, reloj, dormir, cada=10):
    """leer() cada «cada» segundos hasta que el objeto aparezca o el reloj llegue a hasta (None)."""
    while True:
        datos = leer(s3, clave)
        if datos is not None or reloj() >= hasta:
            return datos
        dormir(max(0.0, min(cada, hasta - reloj())))


def tamano(s3, clave):
    return s3.head_object(Bucket=CUBO, Key=clave)['ContentLength']


def bajar(s3, clave, destino):
    """GetObject de clave a destino (nuevo). {'bytes', 'sha256', 'ms', 'mbps'}."""
    inicio, sha, total = time.monotonic(), hashlib.sha256(), 0
    cuerpo = s3.get_object(Bucket=CUBO, Key=clave)['Body']
    with open(destino, 'xb') as fichero:
        for trozo in iter(lambda: cuerpo.read(TROZO), b''):
            fichero.write(trozo)
            sha.update(trozo)
            total += len(trozo)
    ms = round((time.monotonic() - inicio) * 1000)
    return {'bytes': total, 'sha256': sha.hexdigest(), 'ms': ms, 'mbps': round(total / ms / 1000, 2) if ms else None}


def escribir_marca(s3, clave):
    """La marca de cancelación: «cancelar» en clave (la Lambda la lee con su cancelUrl y para)."""
    s3.put_object(Bucket=CUBO, Key=clave, Body=b'cancelar\n')


def mensajes(logs, patron, desde_ms, paginas=10):
    """Los mensajes de FilterLogEvents del grupo de la función con patron desde desde_ms, en orden de tiempo."""
    eventos, siguiente = [], None
    for _ in range(paginas):
        argumentos = {'logGroupName': GRUPO, 'startTime': int(desde_ms), 'filterPattern': patron, 'limit': 100}
        if siguiente:
            argumentos['nextToken'] = siguiente
        respuesta = logs.filter_log_events(**argumentos)
        eventos += respuesta.get('events') or []
        siguiente = respuesta.get('nextToken')
        if not siguiente:
            break
    eventos.sort(key=lambda x: (x.get('timestamp') or 0, x.get('ingestionTime') or 0))
    return [str(x.get('message') or '').rstrip('\n') for x in eventos]


def buscar_report(logs, peticion, desde_ms, hasta, reloj, dormir, cada=5):
    """La línea REPORT de la invocación peticion por FilterLogEvents: la última que casa entera con su RequestId
    (funcion.linea_report: una línea falsa del hijo no cuenta). Sin peticion (ni recibo ni respuesta), la única
    REPORT entera de la ventana desde desde_ms (la función solo la usa esta CI, en serie); con dos o más, ''.
    CloudWatch tarda unos segundos en tenerla: repite cada «cada» segundos hasta hasta."""
    patron = f'"REPORT RequestId: {peticion}"' if peticion else '"REPORT RequestId"'
    while True:
        cola = '\n'.join(mensajes(logs, patron, desde_ms))
        if peticion:
            linea = funcion.linea_report(cola, peticion)
        else:
            ids = {m['id'] for x in cola.splitlines() if (m := funcion.REPORT.fullmatch(x))}
            linea = funcion.linea_report(cola, ids.pop()) if len(ids) == 1 else ''
        if linea or reloj() >= hasta:
            return linea
        dormir(max(0.0, min(cada, hasta - reloj())))


def limpio(dato):
    """dato sin nada de una URL: tapa.tapar (las URL del evento en curso, sus firmas y las credenciales AWS_*) y
    después cada http(s)://… que quede, como «<url>». Textos, y dicts, listas y tuplas con textos."""
    def cambiar(x):
        if isinstance(x, str):
            return URL.sub('<url>', x)
        if isinstance(x, dict):
            return {cambiar(k): cambiar(v) for k, v in x.items()}
        if isinstance(x, (list, tuple)):
            return type(x)(cambiar(y) for y in x)
        return x
    return cambiar(tapa.tapar(dato))
