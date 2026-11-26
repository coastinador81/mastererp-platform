"""Evento «montaje» de la Lambda de pruebas uonify-dev-montaje-medida (F2, paso 9, I3b).

handler.py solo lo despacha y le pasa sus constantes y funciones (h), sin import circular: BINARIO,
SHA256_BINARIO, TRABAJO, VISTA, huella, red, bloqueo, limpiar_tmp, borrar, bytes_en, leer, log_hijo, proyecto y
entorno. El flujo:
1. contrato.validar. Si el evento no lo cumple, «rechazado»: ni lee el binario, ni lanza nada, ni sube nada (sus
   URL no valen).
2. La huella del binario, la foto de los procesos del uid y /tmp/craft limpio.
3. La sonda del hijo (h.red y h.bloqueo): sin prueba de que el hijo no sale (childNoNetwork true, también con el
   filtro seccomp), no se lanza filmcraft-cli.
4. /tmp libre ≥ entradas + salidaBytes + 512 MiB; si no, «tmp_insuficiente», sin bajar nada.
5. Baja cada entrada a /tmp/craft/work/inputs con transporte.bajar (bytes y sha256 exactos).
6. driver.montar_documento, con los límites del caso en cada hijo y plazo = min(plazoSegundos, lo que queda del
   contexto de Lambda menos la reserva: contrato.margen_subida(salidaBytes) más PARADA). Sin contexto (pruebas y
   ensayo), plazoSegundos. Con cancelUrl, la marca de cancelación.
7. mp4_check con el lienzo y los fotogramas del documento, el .fcproj solo con rutas /work y las salidas del hijo
   en 0.
8. Sube el MP4 y el .fcproj y anota bytes, sha256 y ETag.
9. Pase lo que pase: la evidencia, matar los procesos nuevos, borrar /tmp/craft y verificarlo (cleanupVerified).
   Después, en un finally, sube recibo.json, que ya lleva esa verificación, desde un fichero temporal de /tmp que
   borra al acabar.
Cada GET y cada PUT lleva un reintento si el error es reintentable (5xx, red o plazo; nunca un 4xx ni un sha
distinto). Estados: completed, timed_out, cancelled, failed, rechazado y tmp_insuficiente. ok exige completed y
ningún fallo: MP4 y .fcproj bien y subidos, salidas en 0, childNoNetwork true y la limpieza verificada.
El recibo es cerrado (siempre las claves de CLAVES) y pesa menos de 64 KB: acotar() recorta textos, listas y
profundidad (3 niveles), y encajar() quita lo que sobre, al final lo del hijo aunque venga anidado. Mientras dura
el evento, tapa.tapar tapa también sus URL y sus firmas, y todo texto pasa por él antes de cada recorte. Una sola
línea de log, sin URL ni rutas. La conexión del transporte se puede inyectar (conectar): solo lo hacen las pruebas
y ci/ensayo.py; ni el evento ni el entorno pueden pedirla.
"""
import json
import os
import shutil
import tempfile
import time

import contrato
import driver
import exec_guard
import mp4_check
import tapa
import transporte

CLAVES = ('ok', 'evento', 'estado', 'requestId', 'dispatchId', 'attemptId', 'arranqueEnFrio', 'binarySha256',
          'binaryShaMatches', 'aislamientoRed', 'aislamientoDetalle', 'childNoNetwork', 'redHijo', 'credenciales',
          'limites', 'plazo', 'tmp', 'entradas', 'secuencia', 'projectReopened', 'offlineMedia', 'exportacion',
          'detalle', 'mp4', 'proyecto', 'subidas', 'marca', 'hijo', 'procesos', 'cleanupVerified', 'fases',
          'entorno', 'fallos', 'recortado')
FASES = ('red', 'bajar', 'montar', 'reabrir', 'exportar', 'cerrar', 'comprobar', 'subir', 'limpiar', 'total')
HIJO = ('salidas', 'limpias', 'finales', 'comandos', 'muestras', 'rssPicoBytes', 'hilosPico', 'hilosUidPico',
        'cpuSegundos', 'cpuPicoNucleos', 'nucleos')
DEL_DRIVER = ('secuencia', 'projectReopened', 'offlineMedia', 'exportacion', 'detalle')
RESERVA_TMP = 512 << 20
# Tras el límite, el driver aún usa jobs.cancel (10 s) y el cierre del hijo (10 s de gracia y 3 de aviso), y puede
# haber una consulta de la marca en curso (5 s, más su DNS, que queda fuera de ese plazo): 30 s de reserva.
PARADA = 30
# Cada petición: sus bytes a contrato.RITMO_SUBIDA (40 MB/s) más 30 s. Las de las salidas dejan 15 s para limpiar y
# subir el recibo; la del recibo, 1 s.
FIJO_RED, CIERRE = 30, 15
RECIBO_MAXIMO, TEXTO, FALLO, LISTA, PROFUNDIDAD = 64 << 10, 300, 500, 20, 3
# Lo que encajar() deja en None como último recurso, en este orden: lo que trae el hijo y puede venir anidado.
ULTIMO_RECURSO = ('offlineMedia', 'secuencia', 'detalle', 'hijo')
_ARRANQUE = {'frio': True}


class Alto(Exception):
    """El flujo para aquí con este estado y este texto (no es un error del código)."""

    def __init__(self, estado, texto):
        super().__init__(texto)
        self.estado, self.texto = estado, texto


def arranque():
    """True solo la primera vez en este entorno de ejecución (el arranque en frío); el handler lo llama en cada
    evento. El Max Memory Used del REPORT es el pico de todas las invocaciones del entorno, así que solo vale en
    frío; el VmHWM del hijo, en cambio, es de cada proceso."""
    frio, _ARRANQUE['frio'] = _ARRANQUE['frio'], False
    return frio


def ms(desde):
    return round((time.monotonic() - desde) * 1000)


def mbps(octetos, milis):
    """MB/s (10^6 bytes por segundo) de octetos en milis ms, o None."""
    return round(octetos / milis / 1000, 2) if milis else None


def libre(ruta):
    return shutil.disk_usage(ruta).free


def restante(contexto):
    """Segundos que quedan de la invocación según el contexto de Lambda, o None sin contexto (pruebas y ensayo)."""
    try:
        return contexto.get_remaining_time_in_millis() / 1000
    except (AttributeError, TypeError, ValueError):
        return None


def plazo_montaje(limites, contexto):
    """(plazo del driver, segundos que quedaban o None, reserva): min(plazoSegundos, lo que queda del contexto menos
    la reserva de subida, contrato.margen_subida(salidaBytes), y de parada, PARADA)."""
    reserva = contrato.margen_subida(limites['salidaBytes']) + PARADA
    queda = restante(contexto)
    plazo = limites['plazoSegundos'] if queda is None else min(limites['plazoSegundos'], queda - reserva)
    return plazo, queda, reserva


def plazo_red(octetos, contexto, reserva):
    """Plazo de un GET o un PUT: octetos a contrato.RITMO_SUBIDA más FIJO_RED, sin pasar de transporte.PLAZO_MAXIMO
    ni de lo que queda del contexto menos reserva. Alto (timed_out) si queda menos de 1 s."""
    plazo = min(transporte.PLAZO_MAXIMO, octetos / contrato.RITMO_SUBIDA + FIJO_RED)
    queda = restante(contexto)
    if queda is not None:
        plazo = min(plazo, queda - reserva)
    if plazo < 1:
        raise Alto('timed_out', 'no queda tiempo de la invocación para la red')
    return plazo


def con_reintento(hacer):
    """(lo que da hacer(), intentos): un reintento si el ErrorTransporte es reintentable; si no, se propaga."""
    try:
        return hacer(), 1
    except transporte.ErrorTransporte as error:
        if not error.reintentable:
            raise
    return hacer(), 2


def acotar(valor, largo=TEXTO):
    """valor tapado (tapa.tapar) y después acotado: cada texto a largo caracteres, cada lista a LISTA elementos y
    PROFUNDIDAD niveles de dict o lista; lo que va más dentro queda como su JSON, recortado a largo."""
    def corto(x, nivel):
        if isinstance(x, str):
            return x[:largo]
        if isinstance(x, (dict, list, tuple)) and nivel >= PROFUNDIDAD:
            return json.dumps(x, ensure_ascii=False, default=str)[:largo]
        if isinstance(x, dict):
            return {corto(k, nivel + 1): corto(v, nivel + 1) for k, v in list(x.items())[:2 * LISTA]}
        if isinstance(x, (list, tuple)):
            return [corto(y, nivel + 1) for y in list(x)[:LISTA]]
        return x
    return corto(tapa.tapar(valor), 0)


def fallo(recibo, texto):
    recibo['fallos'].append(tapa.tapar(texto)[:FALLO])


def nuevo(contexto, frio):
    """El recibo cerrado: todas las claves de CLAVES, con lo que vale antes de empezar."""
    peticion = getattr(contexto, 'aws_request_id', None)
    recibo = dict.fromkeys(CLAVES)
    recibo.update(ok=False, evento='montaje', estado='failed', arranqueEnFrio=frio, binaryShaMatches=False,
                  childNoNetwork=False, projectReopened=False, cleanupVerified=False, fallos=[], fases={}, tmp={},
                  recortado=False, requestId=peticion if isinstance(peticion, str) and len(peticion) <= 64 else None)
    return recibo


def bajar(evento, contexto, h, recibo, conectar):
    """Cada entrada a <TRABAJO>/inputs/<relativePath>, con bytes y sha256 exactos y un reintento."""
    limites, carpeta, total, intentos = evento['limites'], os.path.join(h.TRABAJO, 'inputs'), 0, 0
    reserva = contrato.margen_subida(limites['salidaBytes']) + PARADA
    inicio = time.monotonic()
    for entrada in evento['inputs']:
        def hacer(entrada=entrada):
            return transporte.bajar(entrada['getUrl'], os.path.join(carpeta, entrada['relativePath']),
                                    entrada['expectedBytes'], entrada['expectedSha256'],
                                    plazo=plazo_red(entrada['expectedBytes'], contexto, reserva), conectar=conectar)
        total, intentos = total + entrada['expectedBytes'], intentos + con_reintento(hacer)[1]
    recibo['fases']['bajar'] = ms(inicio)
    recibo['entradas'] = {'n': len(evento['inputs']), 'bytes': total, 'intentos': intentos,
                          'mbps': mbps(total, recibo['fases']['bajar'])}


def subir_salidas(destino, contexto, h, recibo, conectar):
    """El MP4 y el .fcproj a sus putUrl, con un reintento; anota bytes, sha256, ETag, intentos y MB/s."""
    inicio, recibo['subidas'] = time.monotonic(), {}
    for clave, relativa in (('mp4', contrato.SALIDA), ('proyecto', contrato.PROYECTO)):
        ruta = os.path.join(h.TRABAJO, relativa)

        def hacer(ruta=ruta, relativa=relativa):
            octetos = driver.tamano(ruta) or 0
            return transporte.subir(destino[relativa], ruta, plazo=plazo_red(octetos, contexto, CIERRE),
                                    conectar=conectar)
        hecho, intentos = con_reintento(hacer)
        recibo['subidas'][clave] = {**hecho, 'intentos': intentos}
    recibo['fases']['subir'] = ms(inicio)
    subidos = sum(x['bytes'] for x in recibo['subidas'].values())
    recibo['subidas']['mbps'] = mbps(subidos, recibo['fases']['subir'])


def comprobar(documento, h, recibo, datos):
    """mp4_check con el lienzo y los fotogramas del documento, el .fcproj solo con rutas VISTA y salidas en 0."""
    inicio, nueva = time.monotonic(), documento['commands'][0]['params']
    esperados = driver.fotogramas(documento['commands'], nueva['fps'])
    recibo['mp4'] = mp4_check.comprobar(os.path.join(h.TRABAJO, contrato.SALIDA), nueva['width'], nueva['height'],
                                        nueva['fps'], esperados)
    recibo['proyecto'] = h.proyecto(os.path.join(h.TRABAJO, contrato.PROYECTO))
    recibo['fases']['comprobar'] = ms(inicio)
    malos = [texto for texto, mal in (
        ('el MP4 no pasa mp4_check: ' + '; '.join(recibo['mp4']['fallos']), recibo['mp4']['ok'] is not True),
        (f'el .fcproj guarda rutas fuera de {h.VISTA}: {recibo["proyecto"]["rutas"]}',
         recibo['proyecto']['soloWork'] is not True),
        (f'filmcraft-cli no acabó con 0 en sus dos procesos: {datos.get("salidas")} '
         f'(cómo acabaron: {datos.get("finales")})', datos.get('salidas') != [0, 0]),
    ) if mal]
    if malos:
        raise Alto('failed', '; '.join(malos))


def montar(evento, contexto, h, recibo, conectar, datos, logs):
    """Pasos 3 a 8. Para con Alto, ErrorMcp, ErrorTransporte u otra excepción; quien llama limpia."""
    limites, fases = evento['limites'], recibo['fases']
    raiz = os.path.dirname(h.TRABAJO)
    base = os.path.dirname(raiz)
    inicio = time.monotonic()
    recibo.update(h.red())  # primero la sonda: sin prueba de que el hijo no sale, no se lanza el binario
    fases['red'] = ms(inicio)
    motivo = h.bloqueo(recibo) or (None if recibo['childNoNetwork'] is True else  # con el filtro, también el DNS
                                   f'el hijo no está sin red (childNoNetwork {recibo["childNoNetwork"]})')
    if motivo:
        raise Alto('failed', f'no se lanza filmcraft-cli: {motivo}')
    necesario = sum(e['expectedBytes'] for e in evento['inputs']) + limites['salidaBytes'] + RESERVA_TMP
    recibo['tmp'].update(libreAntes=libre(base), necesario=necesario)
    if recibo['tmp']['libreAntes'] < necesario:
        raise Alto('tmp_insuficiente', f'/tmp tiene {recibo["tmp"]["libreAntes"]} bytes libres y el caso necesita '
                                       f'{necesario} (entradas + salidaBytes + 512 MiB): no se baja nada')
    for carpeta in (os.path.join(h.TRABAJO, 'inputs'), os.path.dirname(os.path.join(h.TRABAJO, contrato.SALIDA)),
                    os.path.join(raiz, 'registro')):
        os.makedirs(carpeta)
    bajar(evento, contexto, h, recibo, conectar)
    plazo, queda, reserva = plazo_montaje(limites, contexto)
    recibo['plazo'] = {'pedido': limites['plazoSegundos'], 'montaje': round(plazo, 1),
                       'quedaba': None if queda is None else round(queda, 1), 'reserva': round(reserva, 1)}
    if plazo < 1:
        raise Alto('timed_out', f'no queda tiempo para montar: quedaban {round(queda, 1)} s y la reserva es de '
                                f'{round(reserva, 1)} s')
    marca = transporte.Marca(evento['cancelUrl'], conectar=conectar) if 'cancelUrl' in evento else None

    def abrir(extra, nombre, caso):
        logs.append(os.path.join(raiz, 'registro', nombre + '.log'))
        with open(logs[-1], 'wb') as log:
            return exec_guard.abrir([h.BINARIO, 'mcp', *extra], h.TRABAJO, log, caso)
    try:
        driver.montar_documento(evento['controlDocument'], evento['inputs'], plazo, marca, limites, abrir=abrir,
                                cerrar=exec_guard.cerrar, medir=lambda pid: exec_guard.muestra(pid, base),
                                recibo=datos, vista=h.VISTA)
    finally:
        recibo['marca'] = None if marca is None else marca.resumen()
    recibo['estado'] = datos['estado']
    if datos['estado'] == 'completed':
        comprobar(evento['controlDocument'], h, recibo, datos)
        subir_salidas({x['relativePath']: x['putUrl'] for x in evento['expectedOutputs']}, contexto, h, recibo,
                      conectar)


def evidencia(recibo, datos, logs, h):
    """Lo que dejó el hijo: el aislamiento con el que corrió (cabeza de su primer log), sus datos y su log, lo del
    driver (tapado y acotado) y los bytes de /tmp/craft antes de borrarlo."""
    if logs:
        cabeza = tapa.tapar(h.leer(logs[0], False))
        recibo['aislamientoRed'], recibo['aislamientoDetalle'] = exec_guard.aislamiento(cabeza)
        parada = exec_guard.parada(cabeza)
        if parada:
            fallo(recibo, f'el guardián no lanzó filmcraft-cli: {parada}')
    recibo['hijo'] = {**{x: acotar(datos.get(x)) for x in HIJO}, 'log': h.log_hijo(logs)}
    for clave in DEL_DRIVER:
        if clave in datos:
            recibo[clave] = acotar(datos[clave], FALLO if clave == 'detalle' else TEXTO)
    recibo['fases'].update(datos.get('fases') or {})
    recibo['tmp'].update(usadosPico=datos.get('tmpPicoBytes'), bytesFinal=h.bytes_en(os.path.dirname(h.TRABAJO)))


def limpiar(recibo, datos, h, antes, procesos):
    """Mata los procesos nuevos del uid, borra /tmp/craft y lo nuevo de /tmp, y lo verifica (cleanupVerified)."""
    inicio, raiz = time.monotonic(), os.path.dirname(h.TRABAJO)
    base = os.path.dirname(raiz)
    recibo['procesos'] = exec_guard.limpiar_nuevos(procesos)
    h.limpiar_tmp()
    ajenos = sorted(set(os.listdir(base)) - antes)
    for nombre in ajenos:  # lo que el hijo dejó en /tmp fuera de /tmp/craft: se anota y se borra
        h.borrar(os.path.join(base, nombre))
    quedan = sorted(set(os.listdir(base)) - antes)
    recibo['tmp'].update(ajenos=ajenos[:10], quedan=quedan[:10])
    recibo['fases']['limpiar'] = ms(inicio)
    limpias = datos.get('limpias')  # None: filmcraft-cli no llegó a lanzarse (la sonda la limpia lanzar)
    sesiones = limpias is None or (bool(limpias) and all(x is True for x in limpias))
    vivos = None if recibo['procesos'] is None else recibo['procesos']['quedan']  # None: sin /proc, sin verificar
    recibo['cleanupVerified'] = sesiones and vivos == [] and not os.path.exists(raiz) and not quedan
    if not recibo['cleanupVerified']:
        fallo(recibo, f'limpieza sin verificar: sesiones {limpias}, procesos que quedan '
                      f'{"sin /proc" if vivos is None else vivos}, restos en /tmp {quedan[:10]}')


def ejecutar(evento, contexto, h, recibo, conectar):
    """Pasos 2 a 9 de un evento que ya cumple el contrato."""
    actual = h.huella(h.BINARIO)
    recibo.update(binarySha256=actual, binaryShaMatches=actual == h.SHA256_BINARIO)
    if not recibo['binaryShaMatches']:
        fallo(recibo, 'huella distinta: no se lanza')
        return
    antes, procesos = set(os.listdir(os.path.dirname(os.path.dirname(h.TRABAJO)))), exec_guard.foto()
    datos, logs = {}, []
    h.limpiar_tmp()
    try:
        montar(evento, contexto, h, recibo, conectar, datos, logs)
    except Alto as alto:
        recibo['estado'] = alto.estado
        fallo(recibo, alto.texto)
    except Exception as error:  # el motor, la red, el sistema o un dato inesperado: el texto, tapado y recortado
        recibo['estado'] = 'failed'
        fallo(recibo, f'{type(error).__name__}: {error}')
    finally:
        try:
            evidencia(recibo, datos, logs, h)
        except Exception as error:  # la evidencia no puede dejar sin limpiar: va al recibo y se sigue
            fallo(recibo, f'recibo incompleto: {type(error).__name__}: {error}')
        finally:
            limpiar(recibo, datos, h, antes, procesos)


def juzgar(recibo, inicio, h):
    """Cierra el recibo: el entorno, las fases en orden, ok y menos de RECIBO_MAXIMO. Un fallo que no es del montaje
    (la limpieza) no cambia el estado: solo quita el ok."""
    try:
        recibo['entorno'] = h.entorno()
    except (OSError, ValueError) as error:
        fallo(recibo, f'sin entorno: {type(error).__name__}: {error}')
    fases = recibo['fases']
    recibo['fases'] = {**{x: fases[x] for x in FASES if x in fases}, 'total': ms(inicio)}
    recibo['ok'] = recibo['estado'] == 'completed' and not recibo['fallos']
    encajar(recibo)


def peso(recibo):
    return len(json.dumps(recibo, ensure_ascii=False, default=str).encode('utf-8'))


def encajar(recibo):
    """Deja el recibo por debajo de RECIBO_MAXIMO: quita primero las líneas más viejas del log del hijo y, si no
    basta, deja 5 fallos de TEXTO caracteres; después deja en None proyecto, exportacion, redHijo, procesos y
    marca y, como último recurso, ULTIMO_RECURSO (lo del hijo que puede venir anidado), uno a uno hasta que quepa.
    recortado lo dice. None no es []: un offlineMedia quitado no se lee como vacío."""
    hijo = recibo['hijo'] if isinstance(recibo['hijo'], dict) else {}
    while peso(recibo) >= RECIBO_MAXIMO and hijo.get('log'):
        hijo['log'], recibo['recortado'] = hijo['log'][len(hijo['log']) // 2 + 1:], True
    if peso(recibo) >= RECIBO_MAXIMO:
        recibo['fallos'], recibo['recortado'] = [x[:TEXTO] for x in recibo['fallos'][:5]], True
    for clave in ('proyecto', 'exportacion', 'redHijo', 'procesos', 'marca', *ULTIMO_RECURSO):
        if peso(recibo) >= RECIBO_MAXIMO:
            recibo[clave], recibo['recortado'] = None, True


def subir_recibo(recibo, url, h, contexto, conectar):
    """recibo.json a su putUrl desde un fichero temporal de /tmp, con un reintento; lo borra al acabar.
    {'bytes', 'sha256', 'etag', 'intentos'} o {'error'}."""
    datos = json.dumps(tapa.tapar(recibo), ensure_ascii=False, sort_keys=True).encode('utf-8')
    ruta = None
    try:
        fd, ruta = tempfile.mkstemp(prefix='uonify-recibo-', suffix='.json',
                                    dir=os.path.dirname(os.path.dirname(h.TRABAJO)))
        with os.fdopen(fd, 'wb') as fichero:
            fichero.write(datos)
        hecho, intentos = con_reintento(lambda: transporte.subir(url, ruta, plazo=plazo_red(len(datos), contexto, 1),
                                                                 conectar=conectar))
        return {'bytes': hecho['bytes'], 'sha256': hecho['sha256'], 'etag': hecho['etag'], 'intentos': intentos}
    except (transporte.ErrorTransporte, Alto, OSError) as error:
        return {'error': tapa.tapar(f'{type(error).__name__}: {error}')[:TEXTO]}
    finally:
        if ruta is not None:
            h.borrar(ruta)


def responder(recibo, subida):
    """La respuesta (el recibo tapado y subidaRecibo) y la única línea de log, sin URL ni rutas."""
    respuesta = {**tapa.tapar(recibo), 'subidaRecibo': subida}
    subido = isinstance(subida, dict) and 'error' not in subida
    respuesta['ok'] = recibo['ok'] is True and subido
    print(json.dumps({'evento': 'montaje', 'estado': respuesta['estado'], 'ok': respuesta['ok'],
                      'ms': respuesta['fases'].get('total'), 'reciboSubido': subido}))
    return respuesta


def manejar(evento, contexto, h, frio=False, conectar=None):
    """El evento «montaje» entero (ver el docstring del módulo): la respuesta, con subidaRecibo."""
    inicio, recibo = time.monotonic(), nuevo(contexto, frio)
    try:
        contrato.validar(evento)
    except contrato.ErrorContrato as error:  # el texto dice el campo y la regla, nunca un valor del evento
        recibo.update(estado='rechazado', fallos=[str(error)[:FALLO]], fases={'total': ms(inicio)})
        return responder(recibo, None)
    urls = [x['getUrl'] for x in evento['inputs']] + [x['putUrl'] for x in evento['expectedOutputs']]
    recibo.update(dispatchId=evento['dispatchId'], attemptId=evento['attemptId'], limites=dict(evento['limites']))
    destino = {x['relativePath']: x['putUrl'] for x in evento['expectedOutputs']}
    with tapa.evento(urls + ([evento['cancelUrl']] if 'cancelUrl' in evento else [])):
        subida = None
        try:
            ejecutar(evento, contexto, h, recibo, conectar)
        except Exception as error:  # p. ej., el binario no se puede leer: va al recibo, que se sube igual
            recibo['estado'] = 'failed'
            fallo(recibo, f'{type(error).__name__}: {error}')
        finally:
            juzgar(recibo, inicio, h)
            subida = subir_recibo(recibo, destino[contrato.RECIBO], h, contexto, conectar)
        return responder(recibo, subida)
