"""Acciones de la CI sobre la Lambda de pruebas uonify-dev-montaje-medida (F2, pasos 4 y 6 del plan magro).

Uso, en el job medida de uonify-montaje-medida.yml, con las credenciales de uonify-dev-gha-montaje:
  python3 -I funcion.py configurar sha256:<digest> <memoria en MB, de 3008 a 10240>
  python3 -I funcion.py ping
- configurar: update-function-code con uonify-dev-montaje/motor@<digest> y espera; después, la memoria
  pedida, un Timeout de 1.800 s y /tmp de 10.240 MB. Si la memoria falla (la cuenta puede tener un tope),
  apunta el texto del error y deja 3.008. Al final exige que la función corra ese digest, en arm64.
- ping: invocación síncrona de {"evento": "ping"} con LogType Tail, que trae la línea REPORT (Init Duration y
  Max Memory Used). Keepalive TCP real: Config(tcp_keepalive=True) pone SO_KEEPALIVE en el socket y el job
  baja antes los tiempos del kernel a 60 s, para que un NAT no corte una espera larga; read_timeout 1.900 s
  (más que el Timeout de la función), connect_timeout 10 y un solo intento: nada se repite solo. Si la
  función está Inactive, una primera invocación la despierta (se espera que falle) y se espera a Active.
  Sale bien si la función responde ok con la huella fbcc344b… (hecho_cuando del paso 6). El CPU part, la
  memoria, la versión de filmcraft-cli y si el hijo quedó sin red se anotan como datos y no lo deciden.
Imprime el recibo en JSON, lo deja en GITHUB_STEP_SUMMARY y, si la variable RECIBO trae una ruta, también
allí, para el artefacto del run. Sale con 0 si todo está bien, 1 si algo falla (el motivo va en el recibo) y
2 si los argumentos no valen. boto3 solo se importa al crear el cliente: las pruebas pasan uno falso.
"""
import base64
import json
import os
import re
import sys
import time

FUNCION = 'uonify-dev-montaje-medida'
REGION = 'eu-west-1'
REPOSITORIO = '277352717693.dkr.ecr.eu-west-1.amazonaws.com/uonify-dev-montaje/motor'
MEMORIA_SEGURA, MEMORIA_MAXIMA, TIMEOUT, TMP_MB = 3008, 10240, 1800, 10240
SHA256_BINARIO = 'fbcc344b985c4330c63f2e967e2e3c7be160c13b68c3dfd0861932e9949559aa'  # filmcraft-cli, decisión 4
ESPERA = {'Delay': 5, 'MaxAttempts': 120}
# Si UpdateFunctionCode falla por la lectura de ECR (images-create.html: si el repo no lo permite, Lambda
# intenta añadir su sentencia con los permisos de quien llama, y la CI no tiene ecr:SetRepositoryPolicy).
NOTA_ECR = ('Si Lambda no puede leer la imagen con los permisos de la CI, el arreglo es una sentencia en la '
            'política del repo uonify-dev-montaje/motor para lambda.amazonaws.com, sin Resource (PR de '
            'infrastructure, una sola vez); antes, el dueño mira aws ecr get-repository-policy.')
EVENTO = json.dumps({'evento': 'ping'}).encode()
DIGEST = re.compile(r'sha256:[0-9a-f]{64}')
USO = ('uso: python3 -I funcion.py configurar sha256:<digest> <memoria de 3008 a 10240>\n'
       '     python3 -I funcion.py ping')


def cliente():
    import boto3
    from botocore.config import Config
    return boto3.client('lambda', config=Config(
        region_name=REGION, tcp_keepalive=True, read_timeout=1900, connect_timeout=10,
        retries={'total_max_attempts': 1, 'mode': 'standard'}))


def esperar(lam, cual='function_updated_v2'):
    lam.get_waiter(cual).wait(FunctionName=FUNCION, WaiterConfig=ESPERA)


def configurar(lam, digest, memoria):
    imagen = f'{REPOSITORIO}@{digest}'
    recibo = {'accion': 'configurar', 'imagen': imagen, 'memoriaPedida': memoria, 'errorMemoria': None}
    lam.update_function_code(FunctionName=FUNCION, ImageUri=imagen)
    esperar(lam)
    ajustes = {'FunctionName': FUNCION, 'Timeout': TIMEOUT, 'EphemeralStorage': {'Size': TMP_MB}}
    try:
        lam.update_function_configuration(MemorySize=memoria, **ajustes)
    except Exception as error:  # el texto es el dato que se busca: el tope de memoria de la cuenta
        if memoria == MEMORIA_SEGURA or 'memory' not in str(error).lower():
            raise  # otro error (permisos, límites, ritmo): al recibo, sin tocar la memoria
        recibo['errorMemoria'] = f'{type(error).__name__}: {error}'[:1000]
        lam.update_function_configuration(MemorySize=MEMORIA_SEGURA, **ajustes)
    esperar(lam)
    datos = lam.get_function(FunctionName=FUNCION)
    conf, codigo = datos['Configuration'], datos.get('Code') or {}
    claves = ('MemorySize', 'Timeout', 'EphemeralStorage', 'Architectures', 'PackageType', 'State', 'LastUpdateStatus')
    recibo['funcion'] = {clave: conf.get(clave) for clave in claves}
    recibo['funcion']['ResolvedImageUri'] = codigo.get('ResolvedImageUri')
    esperada = MEMORIA_SEGURA if recibo['errorMemoria'] else memoria
    comprobaciones = (
        ('la función no corre ese digest', codigo.get('ResolvedImageUri') != imagen),
        ('la función no es una imagen arm64',
         conf.get('PackageType') != 'Image' or conf.get('Architectures') != ['arm64']),
        (f'memoria, Timeout o /tmp no quedaron en {esperada} MB, {TIMEOUT} s y {TMP_MB} MB',
         conf.get('MemorySize') != esperada or conf.get('Timeout') != TIMEOUT
         or (conf.get('EphemeralStorage') or {}).get('Size') != TMP_MB),
        ('la actualización no acabó en Successful', conf.get('LastUpdateStatus') != 'Successful'),
    )
    recibo['fallos'] = [texto for texto, mal in comprobaciones if mal]
    return recibo


def ping(lam):
    recibo = {'accion': 'ping', 'estadoInicial': lam.get_function_configuration(FunctionName=FUNCION).get('State')}
    if recibo['estadoInicial'] == 'Inactive':
        try:
            lam.invoke(FunctionName=FUNCION, Payload=EVENTO)
            recibo['despertar'] = 'respondió'
        except Exception as error:  # se espera: una función Inactive falla y pasa a Pending
            recibo['despertar'] = type(error).__name__
    if recibo['estadoInicial'] != 'Active':
        esperar(lam, 'function_active_v2')
    inicio = time.monotonic()
    respuesta = lam.invoke(FunctionName=FUNCION, InvocationType='RequestResponse', LogType='Tail', Payload=EVENTO)
    recibo['segundos'] = round(time.monotonic() - inicio, 3)
    carga = respuesta['Payload'].read()
    try:
        cuerpo = json.loads(carga)
    except ValueError:
        cuerpo = carga.decode('utf-8', 'replace')[:4000]
    cola = base64.b64decode(respuesta.get('LogResult') or '').decode('utf-8', 'replace')
    recibo.update(statusCode=respuesta.get('StatusCode'), functionError=respuesta.get('FunctionError'),
                  respuesta=cuerpo,
                  report=next((x.strip() for x in cola.splitlines() if x.startswith('REPORT RequestId:')), None))
    bien = (recibo['statusCode'] == 200 and not recibo['functionError'] and isinstance(cuerpo, dict)
            and cuerpo.get('ok') is True and cuerpo.get('binaryShaMatches') is True
            and cuerpo.get('binarySha256') == SHA256_BINARIO)
    recibo['fallos'] = [] if bien else ['la función no devolvió un ping correcto con la huella fbcc344b… '
                                        '(ver la respuesta)']
    return recibo


def resumen(recibo):
    lineas = [f'### Función de pruebas {FUNCION} · {recibo["accion"]}', '']
    lineas += [f'- Falla: {texto}' for texto in recibo['fallos']] or ['- Sin fallos']
    if recibo.get('nota'):
        lineas.append(f'- Nota: {recibo["nota"]}')
    if recibo['accion'] == 'configurar' and 'funcion' in recibo:
        lineas.append(f'- Memoria pedida: {recibo["memoriaPedida"]} MB; error al ponerla: '
                      f'`{recibo["errorMemoria"] or "ninguno"}`')
    if recibo['accion'] == 'ping' and 'statusCode' in recibo:
        lineas.append(f'- REPORT: `{recibo["report"] or "no vino en la cola del log"}`')
        r = recibo['respuesta'] if isinstance(recibo['respuesta'], dict) else {}
        lineas.append(f'- Datos, que no deciden el ping: CPU part {r.get("cpuPart")}, {r.get("cpus")} CPU, '
                      f'{r.get("memoryMb")} MB, {r.get("glibc")}; filmcraft-cli --version: '
                      f'`{r.get("filmcraftVersion") or r.get("filmcraftError")}`; hijo sin red (seccomp): '
                      f'{"sí" if r.get("childNoNetwork") is True else "no"}')
    lineas += ['', '~~~json', json.dumps(recibo, indent=2, ensure_ascii=False), '~~~', '']
    return '\n'.join(lineas) + '\n'


def main(argv, lam=None):
    accion = argv[1] if len(argv) > 1 else ''
    valido = (accion == 'ping' and len(argv) == 2) or (
        accion == 'configurar' and len(argv) == 4 and DIGEST.fullmatch(argv[2]) is not None
        and re.fullmatch(r'[0-9]{4,5}', argv[3]) is not None
        and MEMORIA_SEGURA <= int(argv[3]) <= MEMORIA_MAXIMA)
    if not valido:
        print(USO, file=sys.stderr)
        return 2
    try:
        lam = lam or cliente()
        recibo = configurar(lam, argv[2], int(argv[3])) if accion == 'configurar' else ping(lam)
    except Exception as error:  # AWS dice por qué: va al recibo y el paso queda en rojo
        recibo = {'accion': accion, 'fallos': [f'{type(error).__name__}: {error}'[:2000]]}
        if accion == 'configurar' and 'ecr' in str(error).lower():
            recibo['nota'] = NOTA_ECR
    texto = json.dumps(recibo, indent=2, ensure_ascii=False)
    print(texto)
    if os.environ.get('RECIBO'):  # el artefacto del run (job medida): recibo y línea REPORT
        os.makedirs(os.path.dirname(os.environ['RECIBO']) or '.', exist_ok=True)
        with open(os.environ['RECIBO'], 'w', encoding='utf-8') as fichero:
            fichero.write(texto + '\n')
    if os.environ.get('GITHUB_STEP_SUMMARY'):
        with open(os.environ['GITHUB_STEP_SUMMARY'], 'a', encoding='utf-8') as fichero:
            fichero.write(resumen(recibo))
    return 1 if recibo['fallos'] else 0


if __name__ == '__main__':
    sys.exit(main(sys.argv))
