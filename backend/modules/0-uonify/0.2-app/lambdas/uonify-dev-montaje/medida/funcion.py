"""Acciones de la CI sobre la Lambda de pruebas uonify-dev-montaje-medida (F2, pasos 4, 6 y 8 del plan magro).

Uso, en el job medida de uonify-montaje-medida.yml, con las credenciales de uonify-dev-gha-montaje:
  python3 -I funcion.py configurar sha256:<digest> <memoria en MB, de 3008 a 10240>
  python3 -I funcion.py ping
  python3 -I funcion.py humo
- configurar: update-function-code con uonify-dev-montaje/motor@<digest> y espera; después, la memoria
  pedida, un Timeout de 1.800 s y /tmp de 10.240 MB. Si la memoria falla (la cuenta puede tener un tope),
  apunta el texto del error y deja 3.008. Al final exige que la función corra ese digest, en arm64.
- ping y humo lanzan FilmCraft. Antes, GetFunction, y no se invoca si la función no tiene VpcConfig.VpcId o
  subredes, si su VpcConfig.Ipv6AllowedForDualStack es true (el hijo podría salir por IPv6), si su State no es
  Active o si su LastUpdateStatus no es Successful: con InProgress o Failed, Lambda sigue invocando con la
  configuración anterior aunque GetFunction ya enseñe la VPC nueva (functions-states.html).
  Entonces sale con 1 y el recibo dice «la función no está en la red privada sin salida: no se lanza …». La CI
  no lee EC2: que esa red no tiene salida lo prueba la sonda del handler antes de lanzar FilmCraft. Una función
  Inactive que ya está en la VPC se despierta con {"evento": "despertar"}: Lambda la rechaza y la pasa a
  Pending, y el handler, si llegara, contesta «esquema» sin lanzar nada. Tras esperar a Active se vuelve a leer
  y pasa la misma puerta. Después, invocación síncrona de {"evento": "ping"} o {"evento": "humo"} con LogType
  Tail, que trae la línea REPORT (Init Duration y Max Memory Used). El «report» del recibo es la ÚLTIMA línea de
  esa cola que casa entera con el formato de REPORT y lleva el RequestId de esta invocación (el de la respuesta
  de Invoke): el hijo puede escribir en la salida del handler, que va a la misma cola, y una línea «REPORT …»
  suya no llega al recibo. Si ninguna casa, report vacío y un aviso, que no es un fallo. Keepalive TCP real:
  tcp_keepalive=True pone SO_KEEPALIVE en el socket y el job baja antes los tiempos del kernel a 60 s, para que
  un NAT no corte una espera larga; read_timeout 1.900 s (más que el Timeout de la función), connect_timeout 10
  y un solo intento: nada se repite solo. El recibo dice qué imagen corre la función (si un despliegue la
  devolvió a otro digest, el humo daría «esquema») y su red. Sale bien si la función responde ok con la huella
  fbcc344b… (el ok del handler exige además el hijo sin red; el del humo, también el MP4, la reapertura, las
  salidas en 0 y la limpieza verificada) y, por su cuenta, añade un fallo si la respuesta viene por la vía
  «red-privada» sin childNoNetwork true. El CPU part, la memoria, la versión y el aislamiento son datos; las
  credenciales del rol frente al hijo («credenciales»), también, en una línea propia del resumen: en F2 no
  frenan y en F3 bloquearán.
Imprime el recibo en JSON, lo deja en GITHUB_STEP_SUMMARY y, si la variable RECIBO trae una ruta, también
allí, para el artefacto del run. Sale con 0 si todo está bien, 1 si algo falla (el motivo va en el recibo) y
2 si los argumentos no valen. boto3 solo se importa al crear el cliente: las pruebas pasan uno falso.
Desde I4, caso.py usa invocar() con la carga del evento «montaje»: una función que se llama DESPUÉS de la
puerta (ahí firma sus URL). La línea REPORT admite los campos finales opcionales de un fallo de la plataforma
(Status y Error Type, p. ej. «Status: timeout»), y sus números y esos campos van al recibo («reportCampos»).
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
INVOCACIONES = ('ping', 'humo')
# Evento para despertar una función Inactive: no es ping ni humo, y el handler lo rechaza sin lanzar nada.
DESPERTAR = 'despertar'
SIN_RED = 'la función no está en la red privada sin salida: no se lanza'
DIGEST = re.compile(r'sha256:[0-9a-f]{64}')
# La línea REPORT de Lambda (formato de texto), entera. En el ping del 25-11 (run 45524766594) fue «REPORT
# RequestId: <uuid>\tDuration: 3244.32 ms\tBilled Duration: 4180 ms\tMemory Size: 3008 MB\tMax Memory Used:
# 108 MB\tInit Duration: 935.21 ms», con un tabulador al final; Init Duration solo sale en un arranque en frío.
# Si la plataforma corta la invocación, la línea acaba además en «Status: timeout», o en «Status: error» y
# «Error Type: …» (p. ej., Runtime.OutOfMemory): campos opcionales, que se anotan.
REPORT = re.compile(r'REPORT RequestId: (?P<id>[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12})'
                    r'\tDuration: (?P<duracion>[0-9]{1,7}\.[0-9]{2}) ms'
                    r'\tBilled Duration: (?P<facturado>[0-9]{1,7}) ms'
                    r'\tMemory Size: (?P<memoria>[0-9]{3,5}) MB\tMax Memory Used: (?P<pico>[0-9]{1,5}) MB'
                    r'(?:\tInit Duration: (?P<init>[0-9]{1,7}\.[0-9]{2}) ms)?'
                    r'(?:\tStatus: (?P<status>success|error|failure|timeout)'
                    r'(?:\tError Type: (?P<tipo>[A-Za-z][A-Za-z0-9._-]{0,99}))?)?\t?')
CAMPOS_REPORT = (('duracion', 'duracionMs', float), ('facturado', 'facturadoMs', int), ('memoria', 'memoriaMb', int),
                 ('pico', 'maxMemoryUsedMb', int), ('init', 'initMs', float), ('status', 'status', str),
                 ('tipo', 'errorType', str))
USO = ('uso: python3 -I funcion.py configurar sha256:<digest> <memoria de 3008 a 10240>\n'
       '     python3 -I funcion.py ping\n'
       '     python3 -I funcion.py humo')


def evento(accion):
    return json.dumps({'evento': accion}).encode()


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


def red(conf):
    """La red y el estado de la función según GetFunction: lo que mira la puerta y lo que va al recibo."""
    vpc = conf.get('VpcConfig') if isinstance(conf.get('VpcConfig'), dict) else {}
    return {'VpcId': vpc.get('VpcId'), 'SubnetIds': vpc.get('SubnetIds'),
            'Ipv6AllowedForDualStack': vpc.get('Ipv6AllowedForDualStack'), 'State': conf.get('State'),
            'LastUpdateStatus': conf.get('LastUpdateStatus'),
            'motivos': {x: str(conf[x])[:300] for x in ('StateReason', 'LastUpdateStatusReason') if conf.get(x)}}


def motivos_red(vista, estado='Active'):
    """Por qué no se invoca con ping o humo ([] si se puede): sin VPC o sin subredes, con IPv6 de doble pila, State
    distinto de estado o LastUpdateStatus distinto de Successful."""
    vpc_id, subredes = vista['VpcId'], vista['SubnetIds']
    return [texto for texto, mal in (
        ('sin VpcConfig.VpcId', not (isinstance(vpc_id, str) and vpc_id.strip())),
        ('sin VpcConfig.SubnetIds', not (isinstance(subredes, list) and subredes
                                         and all(isinstance(x, str) and x.strip() for x in subredes))),
        ('VpcConfig.Ipv6AllowedForDualStack es true', vista['Ipv6AllowedForDualStack'] is True),
        (f'State {vista["State"]} y no {estado}', vista['State'] != estado),
        (f'LastUpdateStatus {vista["LastUpdateStatus"]} y no Successful', vista['LastUpdateStatus'] != 'Successful'),
    ) if mal]


def linea_report(cola, peticion):
    """La ÚLTIMA línea de la cola del log que casa entera con REPORT y lleva el RequestId peticion, sin el tabulador
    final, o '' si ninguna. Una línea «REPORT …» que el hijo escriba en la salida del handler no llega al recibo:
    si no casa entera (lleva algo más que números) o trae otro RequestId, no cuenta, y si casa, la de Lambda va
    después (se escribe al acabar la invocación)."""
    casan = [x.rstrip('\t') for x in cola.splitlines() if (m := REPORT.fullmatch(x)) and m['id'] == peticion]
    return casan[-1] if casan else ''


def campos_report(linea):
    """Los números y los campos finales de una línea REPORT que casa entera ({} si no casa): duracionMs,
    facturadoMs, memoriaMb, maxMemoryUsedMb, initMs (solo en frío), status y errorType (solo si la plataforma
    cortó la invocación). Sin el valor, la clave va con None."""
    casa = REPORT.fullmatch(linea or '')
    if not casa:
        return {}
    return {clave: None if casa[grupo] is None else tipo(casa[grupo]) for grupo, clave, tipo in CAMPOS_REPORT}


def fallos_respuesta(accion, codigo, error_funcion, cuerpo):
    """[] si la función respondió bien a accion: 200, sin FunctionError, ok true y la huella fbcc344b…; y, por la
    vía red-privada, childNoNetwork true (aunque una imagen vieja diera ok). caso.py lo usa también con el recibo
    que lee del cubo tras un corte."""
    bien = (codigo == 200 and not error_funcion and isinstance(cuerpo, dict) and cuerpo.get('ok') is True
            and cuerpo.get('binaryShaMatches') is True and cuerpo.get('binarySha256') == SHA256_BINARIO)
    fallos = [] if bien else [f'la función no devolvió un {accion} correcto con la huella fbcc344b… '
                              '(ver la respuesta)']
    if isinstance(cuerpo, dict) and cuerpo.get('aislamientoRed') == 'red-privada' \
            and cuerpo.get('childNoNetwork') is not True:
        fallos.append(f'«{accion}» por la vía red-privada sin childNoNetwork true: el hijo podría tener red '
                      f'({str(cuerpo.get("redHijo"))[:400]})')
    return fallos


def invocar(lam, accion, carga=None, recibo=None):
    """GetFunction, el despertar de una función Inactive, la puerta de red y la invocación síncrona de accion.
    carga: los bytes del evento o una función que los da, que se llama solo si se pasa la puerta (caso.py firma
    ahí sus URL); sin carga, {"evento": accion}. recibo: el dict que se rellena, para que quien llama conserve lo
    que hay si invoke lanza (inicioMs, justo antes de invocar, dice que la invocación pudo empezar)."""
    recibo = {} if recibo is None else recibo
    datos = lam.get_function(FunctionName=FUNCION)
    conf = datos.get('Configuration') or {}
    recibo.update(accion=accion, estadoInicial=conf.get('State'))
    if conf.get('State') == 'Inactive' and not motivos_red(red(conf), 'Inactive'):
        try:
            lam.invoke(FunctionName=FUNCION, Payload=evento(DESPERTAR))
            recibo['despertar'] = 'respondió'
        except Exception as error:  # se espera: una función Inactive falla y pasa a Pending
            recibo['despertar'] = type(error).__name__
        esperar(lam, 'function_active_v2')
        datos = lam.get_function(FunctionName=FUNCION)  # la puerta mira cómo quedó tras despertar
        conf = datos.get('Configuration') or {}
    recibo.update(imagen=(datos.get('Code') or {}).get('ResolvedImageUri'), red=red(conf))
    motivos = motivos_red(recibo['red'])
    if motivos:  # ni ping ni humo ni montaje: no consta que corrieran en la red privada sin salida
        recibo['fallos'] = [f'{SIN_RED} «{accion}» ({"; ".join(motivos)})']
        return recibo
    datos_evento = evento(accion) if carga is None else carga() if callable(carga) else carga
    inicio = time.monotonic()
    recibo['inicioMs'] = round(time.time() * 1000)  # desde aquí, la invocación pudo empezar
    respuesta = lam.invoke(FunctionName=FUNCION, InvocationType='RequestResponse', LogType='Tail',
                           Payload=datos_evento)
    meta = respuesta.get('ResponseMetadata') or {}  # el RequestId de esta invocación: el de la respuesta de Invoke
    peticion = meta.get('RequestId') or (meta.get('HTTPHeaders') or {}).get('x-amzn-requestid')
    recibo.update(statusCode=respuesta.get('StatusCode'), functionError=respuesta.get('FunctionError'),
                  requestId=peticion)
    try:  # el cuerpo se lee por la red: si se corta aquí, la función ya acabó y su RequestId está arriba
        crudo = respuesta['Payload'].read()
    except Exception as error:  # caso.py busca entonces recibo.json en el cubo
        crudo, recibo['errorCuerpo'] = None, type(error).__name__
    recibo['segundos'] = round(time.monotonic() - inicio, 3)
    try:
        cuerpo = None if crudo is None else json.loads(crudo)
    except ValueError:
        cuerpo = crudo.decode('utf-8', 'replace')[:4000]
    cola = base64.b64decode(respuesta.get('LogResult') or '').decode('utf-8', 'replace')
    recibo.update(respuesta=cuerpo, report=linea_report(cola, peticion))
    recibo['reportCampos'] = campos_report(recibo['report'])
    if not recibo['report']:  # un dato que falta, no un fallo
        recibo['aviso'] = (f'ninguna línea REPORT de la cola casa entera con el formato de Lambda y el RequestId '
                           f'{peticion} de esta invocación: report vacío')
    recibo['fallos'] = fallos_respuesta(accion, recibo['statusCode'], recibo['functionError'], cuerpo)
    return recibo


def resumen(recibo):
    lineas = [f'### Función de pruebas {FUNCION} · {recibo["accion"]}', '']
    lineas += [f'- Falla: {texto}' for texto in recibo['fallos']] or ['- Sin fallos']
    if recibo.get('nota'):
        lineas.append(f'- Nota: {recibo["nota"]}')
    if recibo.get('aviso'):
        lineas.append(f'- Aviso: {recibo["aviso"]}')
    if recibo['accion'] == 'configurar' and 'funcion' in recibo:
        lineas.append(f'- Memoria pedida: {recibo["memoriaPedida"]} MB; error al ponerla: '
                      f'`{recibo["errorMemoria"] or "ninguno"}`')
    r = recibo['respuesta'] if isinstance(recibo.get('respuesta'), dict) else {}
    if recibo['accion'] in INVOCACIONES and 'red' in recibo:
        vista = recibo['red']
        lineas.append(f'- Red de la función: VpcId `{vista["VpcId"]}`, subredes `{vista["SubnetIds"]}`; State '
                      f'{vista["State"]}, LastUpdateStatus {vista["LastUpdateStatus"]}')
    if recibo['accion'] in INVOCACIONES and 'statusCode' in recibo:
        lineas.append(f'- REPORT: `{recibo["report"] or "vacío"}`')
        lineas.append(f'- Imagen que corre la función: `{recibo.get("imagen")}`')
        c = r.get('credenciales') if isinstance(r.get('credenciales'), dict) else {}
        lineas.append(f'- Credenciales del rol frente al hijo (en F2 no frenan; en F3 bloquearán): '
                      f'**{c.get("aislamientoCredenciales", "sin dato")}**; PR_SET_DUMPABLE {c.get("prctlDumpable")}, '
                      f'environ del padre {c.get("environPadre")}, /proc/1/environ {c.get("environPid1")} con claves '
                      f'AWS_ {", ".join(map(str, c.get("clavesAwsPid1") or [])) or "ninguna"}')
    if recibo['accion'] == 'ping' and 'statusCode' in recibo:
        lineas.append(f'- Datos, que no deciden el ping: CPU part {r.get("cpuPart")}, {r.get("cpus")} CPU, '
                      f'{r.get("memoryMb")} MB, {r.get("glibc")}; filmcraft-cli --version: '
                      f'`{r.get("filmcraftVersion") or r.get("filmcraftError")}`; aislamiento del hijo: '
                      f'{r.get("aislamientoRed")}; hijo sin red: {"sí" if r.get("childNoNetwork") is True else "no"} '
                      f'({r.get("redHijo")})')
    if recibo['accion'] == 'humo' and 'statusCode' in recibo:
        v, hijo = ((r.get('mp4') or {}).get('video') or {}), (r.get('hijo') or {})
        lineas.append(f'- Humo: MP4 {v.get("codec")} {v.get("ancho")}×{v.get("alto")}, {v.get("muestras")} muestras '
                      f'y {v.get("segundos")} s; aislamiento {r.get("aislamientoRed")}; fases en ms {r.get("fases")}; '
                      f'RSS pico del hijo {hijo.get("rssPicoBytes")} bytes y {hijo.get("hilosPico")} hilos; /tmp '
                      f'{(r.get("tmp") or {}).get("bytesPico")} bytes; CPU part {r.get("cpuPart")}; hijo sin red: '
                      f'{"sí" if r.get("childNoNetwork") is True else "no"} ({r.get("redHijo")})')
    lineas += ['', '~~~json', json.dumps(recibo, indent=2, ensure_ascii=False), '~~~', '']
    return '\n'.join(lineas) + '\n'


def main(argv, lam=None):
    accion = argv[1] if len(argv) > 1 else ''
    valido = (accion in INVOCACIONES and len(argv) == 2) or (
        accion == 'configurar' and len(argv) == 4 and DIGEST.fullmatch(argv[2]) is not None
        and re.fullmatch(r'[0-9]{4,5}', argv[3]) is not None
        and MEMORIA_SEGURA <= int(argv[3]) <= MEMORIA_MAXIMA)
    if not valido:
        print(USO, file=sys.stderr)
        return 2
    try:
        lam = lam or cliente()
        recibo = configurar(lam, argv[2], int(argv[3])) if accion == 'configurar' else invocar(lam, accion)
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
