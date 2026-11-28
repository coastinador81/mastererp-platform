"""Acción «caso» del job medida de uonify-montaje-medida.yml (F2, paso 9, I4): un montaje de S3 a S3 en la Lambda de
pruebas uonify-dev-montaje-medida, con las credenciales de uonify-dev-gha-montaje.

Uso, con el python del venv de medida/requirements.txt:
  python3 -I caso.py preparar <caso> <carpeta>   antes de pedir las credenciales: las entradas y plan.json
  python3 -I caso.py correr <caso> <carpeta>     con las credenciales: el caso entero
  python3 -I caso.py cancelar <caso>             la marca «cancelar» (el paso if: cancelled() del workflow)
correr, en este orden:
1. plan.json y sus entradas, igual que se prepararon (documento.cargar).
2. La puerta y el despertar de funcion.invocar: si la función no está Active, en su VPC y sin IPv6, ni firma, ni
   sube, ni invoca.
3. Tras la puerta, firma las URL del caso, bajo s3://<cubo>/ejecuciones/<run>-<intento>/<caso>/: un GET por entrada,
   un PUT por salida (final.mp4, timeline.fcproj y recibo.json) y el GET de la marca. Cada URL pasa
   cubo.revisar_url (host exacto, SignedHeaders = host y sin checksum), y el evento entero, contrato.validar: la
   Lambda rechazaría un evento malo sin dejar recibo.json, así que entonces no se invoca.
4. Sube las entradas (cubo.subir, con el MD5 frente al ETag).
5. Invoca en síncrono: un intento, keepalive, read timeout de 1.900 s y LogType Tail (funcion.cliente).
6. Si la conexión se corta después de enviar, NO repite: espera recibo.json en el cubo hasta el Timeout de la
   función y busca el REPORT por FilterLogEvents con el requestId (cubo.buscar_report).
7. recibo.json del cubo tiene que ser la respuesta, sin subidaRecibo. El MP4, si pesa 512 MiB o menos, se baja
   con su sha256 y pasa mp4_check en el runner; va al artefacto si pesa 50 MB o menos. Si pesa más, no se baja: en
   un caso puerta es un fallo, porque sin el MP4 el criterio no corre (#59); en C0, un aviso. Un caso puerta sin el
   MP4 bajado por otra causa (el recibo no lo trae en sus subidas) también falla.
8. (I1a) El .fcproj se baja y sus pistas van al recibo como dato (veredicto.pistas: en A2, dónde cae el audio
   enlazado). Con el MP4 bajado, el criterio CI-1…CI-13 y el de audio corren en la herramienta de medida, sin
   red y sin credenciales en su entorno (veredicto.criterio); su veredicto va al recibo y al resumen. Es puerta
   donde el catálogo lo dice (A1, A2, R1, R1n2, K1 y R2c: un FALLA es un fallo del caso); en C0, un dato. (I1b-1a, E8)
   Justo antes de lanzarlo, RECIBO y el resumen se escriben ya, provisionales (ok false y el criterio «sin
   acabar»): si el paso vence mientras corre, el artefacto no se queda sin recibo. Al acabar, el final los sustituye.
   (Decisión B) En R1 y R1n2, el recibo lleva desde que se crea el prerregistro del modelo de color
   (prerregistroColor: casos.MODELO_COLOR), así que va en el provisional, antes de correr el criterio, y en el final.
   (I1b-2a) En R2c (casos.SEPARABILIDAD), igual: el prerregistro de SEP-1 (prerregistroSeparabilidad, con
   PRUEBA_PREVIA), el α (alfa: ALFA_18 y ALFA_MOTIVO) y el previo de las fuentes del plan (separabilidadFuente).
Ante SIGINT o SIGTERM (se cancela el run; el paso hace exec de este proceso) escribe la marca «cancelar» desde un
hilo, con otro cliente, y sigue: la Lambda la mira cada 2 s, para y devuelve su recibo. Si aún no invocó, ya no
invoca.
Nunca imprime una URL: todo pasa por cubo.limpio, con las del caso en tapa. El recibo va en JSON a la salida, a
RECIBO (el artefacto) y, con su resumen (estado, fases, MB/s, mp4_check y REPORT), a GITHUB_STEP_SUMMARY. Sale
con 0 si el caso sale bien, 1 si no y 2 si los argumentos no valen.
"""
import contextlib
import hashlib
import json
import os
import re
import shutil
import signal
import sys
import threading
import time
import uuid

AQUI = os.path.dirname(os.path.abspath(__file__))
for _ruta in (os.path.dirname(AQUI), AQUI):  # con -I, ni medida/ ni el motor están en sys.path
    if _ruta not in sys.path:
        sys.path.insert(0, _ruta)

import casos  # noqa: E402
import contrato  # noqa: E402
import cubo  # noqa: E402
import documento  # noqa: E402
import funcion  # noqa: E402
import mp4_check  # noqa: E402
import tapa  # noqa: E402
import veredicto  # noqa: E402

SALIDAS = (contrato.SALIDA, contrato.PROYECTO, contrato.RECIBO)
MAX_BAJAR, MAX_ARTEFACTO = 512 << 20, 50 * 10 ** 6
ESPERA_CORTE = funcion.TIMEOUT + 120  # tras un corte: hasta el Timeout de la función, desde que empezó, y 2 min
ESPERA_LOGS = 60
# La conexión se cortó después de enviar la petición: la invocación pudo empezar (botocore las envuelve así).
CORTES = ('ReadTimeoutError', 'ConnectionClosedError', 'ResponseStreamingError', 'HTTPClientError')
UUID = re.compile(r'[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}')
USO = ('uso: python3 -I caso.py preparar <caso> <carpeta>\n'
       '     python3 -I caso.py correr <caso> <carpeta>\n'
       '     python3 -I caso.py cancelar <caso>\n'
       f'casos: {", ".join(documento.CASOS)}')
EN_CURSO = ('sin acabar: recibo provisional, escrito antes de lanzar el criterio (E8); si el artefacto se queda con '
            'él, el paso venció o se canceló mientras corría')
RESUMEN = {}  # GITHUB_STEP_SUMMARY → su tamaño antes del resumen provisional, que el final sustituye


class NoSeInvoca(Exception):
    """Algo falla antes de invocar: el caso no se lanza."""


def reloj():
    return time.time()


def dormir(segundos):
    time.sleep(segundos)


def prerregistro(caso, plan):
    """Lo prerregistrado que va al recibo antes de correr. Decisión B, en los casos de casos.MODELO_COLOR (R1 y R1n2):
    {'prerregistroColor': los tripletes, la tolerancia, la regla, la parada y el convenio}. I1b-2a, en los de
    casos.SEPARABILIDAD (R2c): prerregistroSeparabilidad, alfa ({valor, motivo}) y separabilidadFuente (del plan,
    documento.preparar). En los demás, {}."""
    color = casos.MODELO_COLOR.get(caso)
    salida = {'prerregistroColor': color} if color else {}
    if caso in casos.SEPARABILIDAD:
        salida.update(prerregistroSeparabilidad=casos.SEPARABILIDAD[caso],
                      alfa={'valor': casos.ALFA_18, 'motivo': casos.ALFA_MOTIVO},
                      separabilidadFuente=plan.get('separabilidadFuente'))
    return salida


def identificadores(base):
    """dispatchId y attemptId fijos para cada run, intento y caso (uuid5 del prefijo)."""
    return tuple(str(uuid.uuid5(uuid.NAMESPACE_URL, f'uonify:{base}:{x}')) for x in ('dispatch', 'attempt'))


def evento(plan, urls, base):
    """El evento «montaje» (forma de F0.5 y contrato.py) con las URL firmadas de urls ({clave: URL})."""
    despacho, intento = identificadores(base)
    return {'evento': 'montaje', 'dispatchId': despacho, 'attemptId': intento,
            'controlDocument': plan['documento'], 'controlSha256': plan['controlSha256'],
            'inputs': [{'relativePath': e['relativePath'], 'expectedSha256': e['sha256'], 'expectedBytes': e['bytes'],
                        'getUrl': urls[cubo.clave_entrada(base, e)], 'assetId': e['assetId']}
                       for e in plan['entradas']],
            'expectedOutputs': [{'relativePath': r, 'putUrl': urls[cubo.clave_salida(base, r)]} for r in SALIDAS],
            'cancelUrl': urls[base + cubo.MARCA], 'limites': dict(plan['limites'])}


def firmar_caso(s3, plan, base):
    """({clave: URL}, [motivos]) del caso: GET de cada entrada y de la marca y PUT de cada salida, cada URL con
    cubo.revisar_url; los motivos dicen la clave (sin el prefijo) y la regla, nunca la URL."""
    pedidas = [(cubo.clave_entrada(base, e), 'get') for e in plan['entradas']]
    pedidas += [(cubo.clave_salida(base, r), 'put') for r in SALIDAS] + [(base + cubo.MARCA, 'get')]
    urls, malas = {}, []
    for clave, metodo in pedidas:
        urls[clave] = cubo.firmar(s3, clave, metodo)
        motivos = cubo.revisar_url(urls[clave], clave)
        if motivos:
            malas.append(f'{clave[len(base):]}: {"; ".join(motivos)}')
    return urls, malas


def subir_entradas(s3, plan, base, carpeta):
    """Cada entrada a su clave; NoSeInvoca si lo subido no es lo del plan. {'n', 'bytes', 'ms', 'mbps'}."""
    inicio, total = time.monotonic(), 0
    for entrada in plan['entradas']:
        hecho = cubo.subir(s3, cubo.clave_entrada(base, entrada),
                           os.path.join(carpeta, 'entradas', entrada['relativePath']))
        if (hecho['bytes'], hecho['sha256']) != (entrada['bytes'], entrada['sha256']):
            raise NoSeInvoca(f'la entrada {entrada["nombre"]} subida no es la del plan')
        total += hecho['bytes']
    ms = round((time.monotonic() - inicio) * 1000)
    return {'n': len(plan['entradas']), 'bytes': total, 'ms': ms, 'mbps': round(total / ms / 1000, 2) if ms else None}


def marcar(s3, clave, nota):
    """Escribe la marca «cancelar» y anota en nota['marca'] «escrita» o el error (limpio)."""
    try:
        cubo.escribir_marca(s3, clave)
        nota['marca'] = 'escrita'
    except Exception as error:  # el texto es el dato; la Lambda sigue hasta su plazo
        try:  # este hilo no puede morir sin dejar su nota
            nota['marca'] = cubo.limpio(f'{type(error).__name__}: {error}')[:300]
        except Exception:
            nota['marca'] = type(error).__name__


def vigilar(marca, estado):
    """SIGINT y SIGTERM: la primera deja estado['cancelacion'] y escribe la marca (estado['marca']) desde un hilo,
    con su propio cliente. No corta nada: la invocación en curso vuelve en cuanto la Lambda para, y si aún no se
    invocó, ya no se invoca. Devuelve el manejador (las pruebas lo llaman)."""
    def manejar(numero, _marco):
        if estado.get('cancelacion'):
            return
        estado['cancelacion'] = nota = {'senal': signal.Signals(numero).name, 'marca': 'sin clave'}
        if estado.get('marca'):
            nota['marca'] = 'escribiendo'
            estado['hilo'] = threading.Thread(target=marcar, args=(marca, estado['marca'], nota), daemon=True)
            estado['hilo'].start()
    for senal in (signal.SIGINT, signal.SIGTERM):
        signal.signal(senal, manejar)
    return manejar


def invocar(c, plan, base, carpeta, estado, pila, recibo):
    """Pasos 2 a 5. Devuelve lo que rellenó funcion.invocar; deja en recibo los fallos de antes de invocar y el
    corte, si lo hubo."""
    inv = {}

    def carga():  # solo si se pasa la puerta: aquí se firma
        if estado.get('cancelacion'):
            raise NoSeInvoca('el run se canceló antes de invocar')
        urls, malas = firmar_caso(c['s3'], plan, base)
        pila.enter_context(tapa.evento(list(urls.values())))
        if malas:
            raise NoSeInvoca('URL que la Lambda no aceptaría: ' + ' | '.join(malas))
        datos = evento(plan, urls, base)
        try:
            contrato.validar(datos)
        except contrato.ErrorContrato as error:
            raise NoSeInvoca(f'el evento no cumple el contrato ({error}): la Lambda lo rechazaría sin recibo.json') \
                from None
        recibo['subidaEntradas'] = subir_entradas(c['s3'], plan, base, carpeta)
        if estado.get('cancelacion'):
            raise NoSeInvoca('el run se canceló antes de invocar')
        return json.dumps(datos).encode()
    try:
        funcion.invocar(c['lam'], 'montaje', carga=carga, recibo=inv)
    except NoSeInvoca as error:
        recibo['fallos'].append(f'no se invoca: {error}')
    except Exception as error:  # Lambda dice por qué, o la red
        texto = f'{type(error).__name__}: {error}'[:500]
        if 'inicioMs' in inv and type(error).__name__ in CORTES:
            recibo['corte'] = texto
            recibo['avisos'].append('la invocación síncrona se cortó: no se repite; recibo.json y el REPORT salen '
                                    'del cubo y de los logs')
        else:
            recibo['fallos'].append(texto)
    return inv


def leer_recibo(c, base, inv, recibo):
    """El recibo del montaje: la respuesta o, tras un corte (o un cuerpo que no llegó), recibo.json del cubo, que
    se espera hasta el Timeout de la función. Deja en recibo['reciboCubo'] si recibo.json está y si es la
    respuesta sin subidaRecibo (también su sha256)."""
    respuesta = inv.get('respuesta') if isinstance(inv.get('respuesta'), dict) else None
    cortada = recibo['corte'] is not None or 'errorCuerpo' in inv
    hasta = inv['inicioMs'] / 1000 + ESPERA_CORTE if cortada else 0
    datos = cubo.esperar(c['s3'], cubo.clave_salida(base, contrato.RECIBO), hasta, reloj, dormir)
    try:
        del_cubo = json.loads(datos) if datos else None
    except ValueError:
        del_cubo = None
    recibo['reciboCubo'] = {'esta': datos is not None, 'bytes': None if datos is None else len(datos)}
    if cortada:
        if isinstance(del_cubo, dict):  # el dato es el recibo del cubo, con el mismo juicio que una respuesta
            recibo['fallos'] += funcion.fallos_respuesta('montaje', 200, None, del_cubo)
            return del_cubo
        recibo['fallos'].append('sin respuesta y sin recibo.json en el cubo: no se sabe cómo acabó el montaje')
        return None
    subida = (respuesta or {}).get('subidaRecibo') if isinstance((respuesta or {}).get('subidaRecibo'), dict) else {}
    if subida.get('sha256'):  # la Lambda dice que lo subió: tiene que estar y ser la respuesta
        sin = json.loads(json.dumps({k: v for k, v in respuesta.items() if k != 'subidaRecibo'}))
        recibo['reciboCubo']['igual'] = del_cubo == sin and hashlib.sha256(datos or b'').hexdigest() == subida['sha256']
        if not recibo['reciboCubo']['igual']:
            recibo['fallos'].append('recibo.json del cubo no es la respuesta de la Lambda')
    return respuesta


def paso(recibo, nombre, hacer, *argumentos):
    """hacer(*argumentos); si lanza, un fallo con su nombre y el recibo sigue (lo que ya se sabe no se pierde)."""
    try:
        return hacer(*argumentos)
    except Exception as error:  # el cubo o los logs: el texto es el dato
        recibo['fallos'].append(f'{nombre}: {type(error).__name__}: {error}'[:500])
        return None


def comprobar_mp4(c, plan, base, montaje, carpeta, recibo):
    """El MP4 al runner (si pesa MAX_BAJAR o menos), con el sha256 del recibo y mp4_check; al artefacto si pesa
    MAX_ARTEFACTO o menos."""
    subido = (montaje.get('subidas') or {}).get('mp4') if isinstance(montaje.get('subidas'), dict) else None
    if montaje.get('estado') != 'completed' or not isinstance(subido, dict):
        return
    clave = cubo.clave_salida(base, contrato.SALIDA)
    pesa = cubo.tamano(c['s3'], clave)
    if pesa > MAX_BAJAR:
        recibo['mp4Runner'] = {'bytes': pesa, 'bajado': False}
        recibo['avisos'].append('el MP4 pasa de 512 MiB: no se baja; queda el mp4_check estructural de la Lambda')
        return
    ruta = os.path.join(carpeta, 'final.mp4')
    hecho = cubo.bajar(c['s3'], clave, ruta)
    lienzo = plan['lienzo']
    hecho.update(bajado=True, sha256Igual=hecho['sha256'] == subido.get('sha256'),
                 mp4Check=mp4_check.comprobar(ruta, lienzo['ancho'], lienzo['alto'], lienzo['fps'], plan['fotogramas']))
    recibo['mp4Runner'] = hecho
    if not hecho['sha256Igual']:
        recibo['fallos'].append('el MP4 del cubo no tiene el sha256 del recibo')
    if hecho['mp4Check'].get('ok') is not True:
        recibo['fallos'].append('el MP4 no pasa mp4_check en el runner: ' + '; '.join(hecho['mp4Check']['fallos']))
    if os.environ.get('RECIBO') and hecho['bytes'] <= MAX_ARTEFACTO:
        destino = os.path.dirname(os.environ['RECIBO']) or '.'
        os.makedirs(destino, exist_ok=True)
        shutil.copyfile(ruta, os.path.join(destino, 'final.mp4'))


def juzgar(c, caso, plan, base, montaje, carpeta, recibo, antes=None):
    """Paso 8: las pistas del .fcproj (dato) y, con el MP4 bajado, el criterio en la herramienta (c['criterio']);
    antes(), si está, justo antes de lanzarlo (E8: el recibo provisional)."""
    subidas = montaje.get('subidas') if isinstance(montaje.get('subidas'), dict) else {}
    if montaje.get('estado') == 'completed' and isinstance(subidas.get('proyecto'), dict):
        ruta = os.path.join(carpeta, 'timeline.fcproj')
        with contextlib.suppress(FileNotFoundError):
            os.remove(ruta)
        hecho = cubo.bajar(c['s3'], cubo.clave_salida(base, contrato.PROYECTO), ruta)
        with open(ruta, encoding='utf-8', errors='replace') as fichero:
            nombres = {e['relativePath']: e['nombre'] for e in plan['entradas']}
            recibo['pistas'] = {**veredicto.pistas(fichero.read(), nombres, plan['lienzo']['fps']),
                                'sha256Igual': hecho['sha256'] == subidas['proyecto'].get('sha256')}
    bajado = (recibo.get('mp4Runner') or {}).get('bajado')
    if bajado is not True and montaje.get('estado') == 'completed' and documento.CASOS[caso]['criterio'] == 'puerta':
        # (#59) Un caso puerta sin el MP4 bajado (más de MAX_BAJAR, o sin el MP4 en las subidas del recibo) no tiene
        # veredicto: nunca sale ok en silencio.
        motivo = f'el MP4 pasa de {MAX_BAJAR >> 20} MiB y no se baja' if bajado is False else 'el MP4 no se bajó'
        recibo['fallos'].append(f'el criterio no corrió: {motivo} (en {caso} el criterio es puerta)')
    if c.get('criterio') is None or not bajado:
        return
    if antes:
        antes()
    resultado = c['criterio'](caso, carpeta)
    recibo['criterio'] = veredicto.compacto(resultado)
    if resultado.get('veredicto') != 'PASA':
        motivo = (f'el criterio falla en {", ".join(resultado["fallan"])}' if resultado.get('fallan')
                  else f'el criterio no corrió: {resultado.get("error")}')
        if documento.CASOS[caso]['criterio'] == 'puerta':
            recibo['fallos'].append(motivo)
        else:
            recibo['avisos'].append(f'{motivo} (en {caso} es un dato, no una puerta)')


def correr(caso, carpeta, c, estado, pila):
    """El caso entero (docstring del módulo). c: {'lam', 's3', 'logs', 'marca'}."""
    plan = documento.cargar(caso, carpeta)
    base = cubo.prefijo(caso)
    estado['marca'] = base + cubo.MARCA
    recibo = {'accion': 'caso', 'caso': caso, 'descripcion': documento.CASOS[caso]['descripcion'], 'prefijo': base,
              'ok': False, 'estado': None, 'fallos': [], 'avisos': [], 'corte': None, **prerregistro(caso, plan)}
    inv = invocar(c, plan, base, carpeta, estado, pila, recibo)
    recibo['fallos'] = (inv.get('fallos') or []) + recibo['fallos']
    montaje = None
    if 'statusCode' in inv or recibo['corte']:  # la Lambda contestó o pudo empezar (un corte)
        montaje = paso(recibo, 'recibo.json del cubo', leer_recibo, c, base, inv, recibo)
        peticion = inv.get('requestId') or (montaje or {}).get('requestId')
        report = inv.get('report') or paso(
            recibo, 'REPORT por FilterLogEvents', cubo.buscar_report, c['logs'],
            peticion if isinstance(peticion, str) and UUID.fullmatch(peticion) else None,
            inv['inicioMs'] - 60_000, reloj() + ESPERA_LOGS, reloj, dormir) or ''
        recibo.update(report=report, reportCampos=funcion.campos_report(report))
        if not report:
            recibo['avisos'].append('sin línea REPORT de esta invocación, ni en la cola ni en los logs')
        if montaje:
            paso(recibo, 'MP4 al runner', comprobar_mp4, c, plan, base, montaje, carpeta, recibo)
    if inv.get('respuesta') is montaje:  # va una vez, en «montaje»
        inv.pop('respuesta', None)
    for clave in ('aviso', 'report', 'reportCampos'):
        inv.pop(clave, None)
    recibo.update(invocacion=inv, montaje=montaje, estado=(montaje or {}).get('estado'))
    if montaje:  # el criterio, con el provisional justo antes (E8)
        paso(recibo, 'criterio', juzgar, c, caso, plan, base, montaje, carpeta, recibo, lambda: provisional(recibo))
    if estado.get('hilo'):
        estado['hilo'].join(10)
    recibo['cancelacion'] = estado.get('cancelacion')
    recibo['ok'] = recibo['estado'] == 'completed' and not recibo['fallos']
    return recibo


def resumen(recibo):
    """Markdown para GITHUB_STEP_SUMMARY: estado, fases, MB/s, mp4_check y REPORT (el recibo ya va limpio)."""
    m = recibo.get('montaje') if isinstance(recibo.get('montaje'), dict) else {}
    lineas = [f'### Caso {recibo["caso"]} en {funcion.FUNCION} · {recibo.get("descripcion")}', '']
    lineas += [f'- Falla: {x}' for x in recibo['fallos']] or ['- Sin fallos']
    lineas += [f'- Aviso: {x}' for x in recibo.get('avisos') or []]
    if recibo.get('cancelacion'):
        lineas.append(f'- Cancelación: {recibo["cancelacion"]}')
    lineas.append(f'- Estado del montaje: **{recibo.get("estado")}**; ok {m.get("ok")}; requestId '
                  f'`{m.get("requestId")}`; arranque en frío {m.get("arranqueEnFrio")}; corte: {recibo.get("corte")}')
    if m:
        v, rv = (m.get('mp4') or {}).get('video') or {}, recibo.get('mp4Runner') or {}
        lineas += [f'- Fases en ms: {m.get("fases")}',
                   f'- MB/s: la Lambda bajó las entradas a {(m.get("entradas") or {}).get("mbps")} y subió las '
                   f'salidas a {(m.get("subidas") or {}).get("mbps")}; el runner subió las entradas a '
                   f'{(recibo.get("subidaEntradas") or {}).get("mbps")} y bajó el MP4 a {rv.get("mbps")}',
                   f'- mp4_check en la Lambda: {(m.get("mp4") or {}).get("ok")} ({v.get("codec")} {v.get("ancho")}×'
                   f'{v.get("alto")}, {v.get("muestras")} muestras, {v.get("segundos")} s); en el runner: '
                   f'{(rv.get("mp4Check") or {}).get("ok")}, sha256 igual al del recibo: {rv.get("sha256Igual")}',
                   f'- recibo.json en el cubo: {recibo.get("reciboCubo")}']
    campos = recibo.get('reportCampos') or {}
    lineas.append(f'- REPORT: `{recibo.get("report") or "vacío"}`; Status {campos.get("status")}, Error Type '
                  f'{campos.get("errorType")}; Max Memory Used {campos.get("maxMemoryUsedMb")} MB (vale solo en frío)')
    inv = recibo.get('invocacion') or {}
    if inv.get('red'):
        lineas.append(f'- Imagen `{inv.get("imagen")}`; red: VpcId `{inv["red"].get("VpcId")}`, State '
                      f'{inv["red"].get("State")}, LastUpdateStatus {inv["red"].get("LastUpdateStatus")}')
    lineas += veredicto.lineas(recibo)
    lineas += ['', '~~~json', json.dumps(recibo, indent=2, ensure_ascii=False), '~~~', '']
    return '\n'.join(lineas) + '\n'


def publicar(recibo, provisional_=False):
    """El recibo a la salida, a RECIBO (el artefacto) y, con su resumen, a GITHUB_STEP_SUMMARY. El provisional
    (E8) no va a la salida, y el que viene detrás lo sustituye en RECIBO y en el resumen."""
    texto = json.dumps(recibo, indent=2, ensure_ascii=False)
    if not provisional_:
        print(texto)
    if os.environ.get('RECIBO'):  # el artefacto del run
        os.makedirs(os.path.dirname(os.environ['RECIBO']) or '.', exist_ok=True)
        with open(os.environ['RECIBO'], 'w', encoding='utf-8') as fichero:
            fichero.write(texto + '\n')
    ruta = os.environ.get('GITHUB_STEP_SUMMARY')
    if ruta:
        antes = RESUMEN.pop(ruta, None)
        if antes is not None and os.path.isfile(ruta) and os.path.getsize(ruta) >= antes:
            os.truncate(ruta, antes)  # quita el resumen provisional
        if provisional_:
            RESUMEN[ruta] = os.path.getsize(ruta) if os.path.isfile(ruta) else 0
        with open(ruta, 'a', encoding='utf-8') as fichero:
            fichero.write(resumen(recibo))


def provisional(recibo):
    """E8: RECIBO y el resumen con lo que ya se sabe (ok false y el criterio «sin acabar»), antes de lanzar el
    criterio. Nunca lanza: si no se puede escribir, queda un aviso y el criterio corre igual."""
    try:
        publicar(cubo.limpio({**recibo, 'ok': False, 'provisional': True, 'criterio': {'error': EN_CURSO}}), True)
    except Exception as error:  # el texto es el dato
        recibo['avisos'].append(f'el recibo provisional no se escribió: {type(error).__name__}: {error}'[:300])


def main(argv, clientes=None):
    accion, caso = (list(argv[1:3]) + ['', ''])[:2]
    valido = caso in documento.CASOS and (
        (accion in ('preparar', 'correr') and len(argv) == 4) or (accion == 'cancelar' and len(argv) == 3))
    if not valido:
        print(USO, file=sys.stderr)
        return 2
    if accion == 'preparar':  # sin credenciales ni red
        plan = documento.preparar(caso, argv[3])
        print(json.dumps({'caso': caso, 'controlSha256': plan['controlSha256'], 'entradas': [
            {k: e[k] for k in ('nombre', 'bytes', 'sha256')} for e in plan['entradas']]}, ensure_ascii=False))
        return 0
    c = clientes or {**cubo.clientes(), 'criterio': veredicto.criterio}
    if accion == 'cancelar':
        nota = {'marca': 'sin clave: GITHUB_RUN_ID y GITHUB_RUN_ATTEMPT no son números'}
        with contextlib.suppress(ValueError):
            marcar(c['marca'], cubo.prefijo(caso) + cubo.MARCA, nota)
        print(json.dumps({'accion': 'cancelar', 'caso': caso, 'marca': nota['marca']}, ensure_ascii=False))
        return 0 if nota['marca'] == 'escrita' else 1
    estado = {}
    with contextlib.suppress(ValueError):  # sin la clave, correr() falla con el mismo motivo
        estado['marca'] = cubo.prefijo(caso) + cubo.MARCA
    vigilar(c['marca'], estado)
    with contextlib.ExitStack() as pila:  # tapa tapa las URL del caso hasta publicar
        try:
            recibo = correr(caso, argv[3], c, estado, pila)
        except Exception as error:  # plan.json, el cubo o lo inesperado: el texto, limpio, es el dato
            recibo = {'accion': 'caso', 'caso': caso, 'ok': False, 'estado': None,
                      'fallos': [f'{type(error).__name__}: {error}'[:2000]], 'avisos': []}
        recibo = cubo.limpio(recibo)
        publicar(recibo)
    return 0 if recibo['ok'] else 1


if __name__ == '__main__':
    sys.exit(main(sys.argv))
