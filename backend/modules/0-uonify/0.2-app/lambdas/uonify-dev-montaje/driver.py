"""Cliente MCP por stdio de filmcraft-cli y el montaje del humo (F2, paso 8). Solo biblioteca estándar.

Misma forma que el cliente de ART-02 (art02-validation-20261018/mcp_client.py): JSON-RPC de una línea por
mensaje, initialize con protocolVersion 2025-03-26, notifications/initialized y tools/call, con command_run
para los comandos del motor. Diferencias: lee con os.read y select contra un plazo (una línea a medias nunca
lo cuelga), contesta «método no admitido» a cualquier petición del servidor y no lanza el proceso: lo recibe
ya abierto (en el motor, del guardián exec_guard; en las pruebas, un filmcraft-cli simulado).

montar() hace el humo con la misma lista de comandos que craft_adapter.py del producto (file.newSequence con
2 pistas de vídeo y 2 de audio, media_import, timeline.place con duración en ticks, file.saveAs y
file.exportMedia en H.264 sin aceleración) y en dos procesos, como ART-02: el primero crea la secuencia de
1280×720 a 24 fps, coloca 4 s de imagen fija (V1) y de tono (A1) y guarda el .fcproj; el segundo lo reabre con
--project, comprueba que sigue ahí la secuencia y exporta sin esperar (wait=false): sigue el trabajo con
jobs.list y lo cancela con jobs.cancel si vence el plazo. Rechaza la exportación si offlineMedia no está
vacío. Mientras, mide el pico de RSS (VmHWM) y de hilos de cada proceso con la función que le pasen.
Los errores (ErrorMcp) llevan entero lo que contestó el hijo, sin recortarlo: el hijo podría copiar ahí una
credencial, y un valor cortado ya no se reconoce. El handler lo tapa (tapar) y solo después lo recorta a 500.

montar_documento() (paso 9, I3a; desde I3b la llama montaje.py, el evento «montaje») ejecuta el documento de control del
lanzador (_control_document() de creative_craft_launcher_postgres.py), ya validado por contrato.py, en los
mismos dos procesos y con los límites del caso en cada hijo. El humo no cambia.
"""
import json
import os
import select
import time

PROTOCOLO = '2025-03-26'
TICKS_POR_SEGUNDO = 254_016_000_000
RESPUESTA_MAXIMA = 8 << 20
ANCHO, ALTO, FPS, SEGUNDOS = 1280, 720, 24, 4
PLAZO_PETICION = 60
PLAZO_EXPORTAR = 300
CADENCIA = 0.25
# montar_documento: rutas del documento (como en contrato.py, que no entra en la imagen), vigilancia cada 2 s
# (plazo, marca y medidas) y plazo propio de jobs.cancel, que vale también tras el límite.
TRABAJO_HIJO, RAIZ_ENTRADAS = '/work', '/work/inputs/'
VIGILANCIA, PLAZO_CANCELAR = 2.0, 10
PICOS = (('rss', 'rssPicoBytes'), ('hilos', 'hilosPico'), ('hilosUid', 'hilosUidPico'), ('tmpUsados', 'tmpPicoBytes'))


class ErrorMcp(RuntimeError):
    """Fallo del protocolo o del motor; el texto dice en qué paso."""


class Mcp:
    """Sesión MCP sobre un proceso ya abierto (stdin y stdout en tubería, sin búfer)."""

    def __init__(self, proceso, plazo=PLAZO_PETICION):
        self.proceso, self.plazo, self.siguiente, self.pendiente = proceso, plazo, 1, b''
        self.info = self.peticion('initialize', {
            'protocolVersion': PROTOCOLO, 'capabilities': {},
            'clientInfo': {'name': 'uonify-motor', 'version': '1'}}, etiqueta='initialize')
        self.enviar({'jsonrpc': '2.0', 'method': 'notifications/initialized', 'params': {}})

    def enviar(self, mensaje):
        datos = (json.dumps(mensaje, ensure_ascii=False) + '\n').encode()
        while datos:
            try:
                datos = datos[os.write(self.proceso.stdin.fileno(), datos):]
            except (BrokenPipeError, ValueError):
                raise ErrorMcp(f'filmcraft-cli no admite más órdenes (salió con {self.proceso.poll()})') from None

    def linea(self, limite, etiqueta, plazo=None):
        while b'\n' not in self.pendiente:
            resto = limite - time.monotonic()
            if resto <= 0:
                raise ErrorMcp(f'{etiqueta}: filmcraft-cli no respondió en {round(plazo or self.plazo, 1)} s')
            listo, _, _ = select.select([self.proceso.stdout.fileno()], [], [], min(resto, 1.0))
            if not listo:
                continue
            trozo = os.read(self.proceso.stdout.fileno(), 1 << 16)
            if not trozo:
                raise ErrorMcp(f'{etiqueta}: filmcraft-cli cerró su salida (código {self.proceso.poll()})')
            self.pendiente += trozo
            if len(self.pendiente) > RESPUESTA_MAXIMA:
                raise ErrorMcp(f'{etiqueta}: una respuesta de más de {RESPUESTA_MAXIMA >> 20} MB')
        linea, _, self.pendiente = self.pendiente.partition(b'\n')
        return linea

    def peticion(self, metodo, params, plazo=None, etiqueta=None):
        """El result de la respuesta a esta petición; ErrorMcp si llega un error o vence el plazo."""
        numero, self.siguiente = self.siguiente, self.siguiente + 1
        etiqueta = etiqueta or metodo
        self.enviar({'jsonrpc': '2.0', 'id': numero, 'method': metodo, 'params': params})
        limite = time.monotonic() + (plazo or self.plazo)
        while True:
            crudo = self.linea(limite, etiqueta, plazo).strip()
            if not crudo:
                continue
            try:
                mensaje = json.loads(crudo)
            except ValueError:
                mensaje = None
            if not isinstance(mensaje, dict):
                raise ErrorMcp(f'{etiqueta}: salida que no es JSON-RPC: {crudo!r}')
            if 'method' in mensaje and 'id' in mensaje:  # petición del servidor: no hay nada que ofrecerle
                self.enviar({'jsonrpc': '2.0', 'id': mensaje['id'],
                             'error': {'code': -32601, 'message': 'método no admitido por el cliente'}})
            elif mensaje.get('id') == numero:
                if 'error' in mensaje:
                    raise ErrorMcp(f'{etiqueta}: {json.dumps(mensaje["error"], ensure_ascii=False)}')
                resultado = mensaje.get('result')
                return resultado if isinstance(resultado, dict) else {}

    def herramienta(self, nombre, argumentos=None, plazo=None, etiqueta=None):
        """El valor (JSON de su primer texto) de tools/call; ErrorMcp si el motor dice que falló."""
        etiqueta = etiqueta or nombre
        resultado = self.peticion('tools/call', {'name': nombre, 'arguments': argumentos or {}}, plazo, etiqueta)
        textos = [x.get('text', '') for x in resultado.get('content') or []
                  if isinstance(x, dict) and x.get('type') == 'text']
        try:
            valor = json.loads(textos[0]) if textos else None
        except ValueError:
            valor = textos
        if resultado.get('isError') or (isinstance(valor, dict) and valor.get('errors')):
            raise ErrorMcp(f'{etiqueta}: {json.dumps(valor, ensure_ascii=False)}')
        return valor

    def comando(self, identificador, params=None, plazo=None):
        """Un comando del motor por command_run (como el canal de control y la CLI)."""
        return self.herramienta('command_run', {'id': identificador, 'params': params or {}}, plazo, identificador)


def exigir(condicion, texto):
    if not condicion:
        raise ErrorMcp(texto)


def secuencia(valor, etiqueta):
    """Lo que importa de sequence_inspect: fotogramas, fps y tamaño; exige los 4 s de 1280×720 a 24 fps."""
    ajustes = valor.get('settings') if isinstance(valor, dict) else None
    exigir(isinstance(ajustes, dict), f'{etiqueta}: sequence_inspect sin settings')
    ritmo = ajustes.get('frame_rate') or {}
    datos = {'durationFrames': valor.get('durationFrames'), 'width': ajustes.get('width'),
             'height': ajustes.get('height'), 'frameRate': f'{ritmo.get("num")}/{ritmo.get("den")}'}
    exigir((datos['durationFrames'], datos['width'], datos['height']) == (SEGUNDOS * FPS, ANCHO, ALTO),
           f'{etiqueta}: la secuencia es {datos} y se esperan {SEGUNDOS * FPS} fotogramas de {ANCHO}×{ALTO}')
    return datos


def seguir(mcp, trabajo, plazo, medir):
    """Registro final del trabajo en jobs.list; si vence el plazo, jobs.cancel y ErrorMcp."""
    limite = time.monotonic() + plazo
    while True:
        medir()
        lista = mcp.comando('jobs.list')
        registro = next((x for x in lista if isinstance(x, dict) and x.get('id') == trabajo), None) \
            if isinstance(lista, list) else None
        exigir(registro is not None, f'jobs.list no tiene el trabajo {trabajo}')
        if registro.get('finished'):
            return registro
        if time.monotonic() > limite:
            mcp.comando('jobs.cancel', {'job': trabajo})
            raise ErrorMcp(f'file.exportMedia: no acabó en {plazo} s y se canceló con jobs.cancel')
        time.sleep(CADENCIA)


def montar(abrir, cerrar, vista, recibo, medir=lambda pid: {}, plazo=PLAZO_PETICION,
           plazo_exportar=PLAZO_EXPORTAR):
    """El humo. abrir(extra, nombre) da el proceso de «filmcraft-cli mcp *extra»; cerrar(proceso) lo cierra y
    devuelve (código, sesión limpia, cómo acabó: «entrada», «sigterm» o «sigkill»); vista es la carpeta de
    trabajo tal como la ve el hijo (/work en la imagen), con inputs/fondo.png e inputs/tono.wav; medir(pid) da
    {'rss', 'hilos'} o {}. Va rellenando recibo (un dict) y lo devuelve; si algo falla, lanza ErrorMcp y recibo
    se queda con lo que se llegó a hacer."""
    recibo.update(fases={}, salidas=[], limpias=[], finales=[], rssPicoBytes=None, hilosPico=None, secuencia=None,
                  projectReopened=False, completed=False, offlineMedia=None, exportacion=None)
    proyecto, salida = f'{vista}/out/humo.fcproj', f'{vista}/out/humo.mp4'
    duracion = SEGUNDOS * TICKS_POR_SEGUNDO

    def anotar(proceso):
        datos = medir(proceso.pid)
        if datos:
            recibo['rssPicoBytes'] = max(recibo['rssPicoBytes'] or 0, datos['rss'])
            recibo['hilosPico'] = max(recibo['hilosPico'] or 0, datos['hilos'])

    def fin(proceso, fase, inicio):
        codigo, limpia, como = cerrar(proceso)
        recibo['salidas'].append(codigo)
        recibo['limpias'].append(limpia)
        recibo['finales'].append(como)
        recibo['fases'][fase] = round((time.monotonic() - inicio) * 1000)

    inicio = time.monotonic()
    proceso = abrir([], 'montar')
    try:
        mcp = Mcp(proceso, plazo)
        mcp.comando('file.newSequence', {'name': 'UonifyHumo', 'width': ANCHO, 'height': ALTO, 'fps': FPS,
                                         'sampleRate': 48000, 'video': 2, 'audio': 2})
        importados = mcp.herramienta('media_import', {'paths': [f'{vista}/inputs/fondo.png',
                                                                f'{vista}/inputs/tono.wav']})
        items = importados.get('items') if isinstance(importados, dict) else None
        exigir(isinstance(items, list) and len(items) == 2, f'media_import dio {importados} y se esperan 2 items')
        for item, pista, video in ((items[0], 'V1', True), (items[1], 'A1', False)):
            mcp.comando('timeline.place', {'item': item, 'track': pista, 'seconds': 0, 'duration': duracion,
                                           'video': video, 'audio': not video})
        recibo['secuencia'] = secuencia(mcp.herramienta('sequence_inspect'), 'al montar')
        guardado = mcp.comando('file.saveAs', {'path': proyecto})
        exigir(isinstance(guardado, dict) and guardado.get('bytes'), f'file.saveAs dio {guardado}')
        anotar(proceso)
    finally:
        fin(proceso, 'montar', inicio)
    inicio = time.monotonic()
    proceso = abrir(['--project', proyecto], 'exportar')
    try:
        mcp = Mcp(proceso, plazo)
        abierto = mcp.herramienta('project_inspect')
        exigir(isinstance(abierto, dict) and abierto.get('activeSequence') is not None,
               f'project_inspect tras reabrir no tiene secuencia activa: {abierto}')
        secuencia(mcp.herramienta('sequence_inspect'), 'al reabrir')
        recibo['projectReopened'] = True
        recibo['fases']['reabrir'] = round((time.monotonic() - inicio) * 1000)
        inicio = time.monotonic()
        arranque = mcp.comando('file.exportMedia', {'path': salida, 'format': 'h264', 'width': ANCHO,
                                                    'height': ALTO, 'fps': FPS, 'audio': True,
                                                    'hardwareEncoding': 'off', 'wait': False})
        trabajo = arranque.get('job') if isinstance(arranque, dict) else None
        exigir(trabajo is not None, f'file.exportMedia no dio un trabajo: {arranque}')
        if arranque.get('offlineMedia'):
            mcp.comando('jobs.cancel', {'job': trabajo})
            raise ErrorMcp(f'file.exportMedia: offlineMedia no está vacío ({len(arranque["offlineMedia"])})')
        registro = seguir(mcp, trabajo, plazo_exportar, lambda: anotar(proceso))
        resultado = registro.get('result') if isinstance(registro.get('result'), dict) else {}
        recibo['offlineMedia'] = registro.get('offlineMedia')
        recibo['exportacion'] = {'job': trabajo, 'frames': resultado.get('frames'), 'bytes': resultado.get('bytes'),
                                 'renderFps': resultado.get('render_fps'), 'segundos': resultado.get('seconds'),
                                 'estado': registro.get('status'), 'error': resultado.get('error')}
        exigir(not resultado.get('error'), f'file.exportMedia acabó con error: {resultado.get("error")}')
        exigir(recibo['offlineMedia'] == [],
               f'file.exportMedia: offlineMedia no está vacío: {recibo["offlineMedia"]}')
        recibo['completed'] = True
        recibo['fases']['exportar'] = round((time.monotonic() - inicio) * 1000)
        anotar(proceso)
        inicio = time.monotonic()
    finally:
        fin(proceso, 'cerrar', inicio)
    return recibo


class Parada(Exception):
    """Hay que parar antes de acabar: estado «timed_out» (venció el plazo) o «cancelled» (la marca)."""

    def __init__(self, estado, detalle=None):
        super().__init__(estado)
        self.estado, self.detalle = estado, detalle


def en_vista(ruta, vista):
    """Una ruta /work/… del documento tal como la ve el hijo (vista; en la imagen, el mismo /work)."""
    exigir(isinstance(ruta, str) and ruta.startswith(TRABAJO_HIJO + '/'), f'el documento trae una ruta fuera de '
                                                                          f'{TRABAJO_HIJO}: {ruta}')
    return vista + ruta[len(TRABAJO_HIJO):]


def tamano(ruta):
    """Bytes del fichero (sin seguir un enlace al final), o None si no está."""
    try:
        return os.lstat(ruta).st_size
    except OSError:
        return None


def fotogramas(comandos, fps):
    """Los que tiene que dar la secuencia: el final de la última colocación (seconds + duration), a fps."""
    fin = max((c['params']['seconds'] + c['params']['duration'] / TICKS_POR_SEGUNDO for c in comandos
               if c['id'] == 'timeline.place'), default=0)
    return round(fin * fps)


def secuencia_del_caso(valor, etiqueta, lienzo, esperados):
    """Lo que importa de sequence_inspect; exige el lienzo de file.newSequence (ancho, alto y fps) y los fotogramas
    esperados, ±1 (como mp4_check con las muestras)."""
    ajustes = valor.get('settings') if isinstance(valor, dict) else None
    exigir(isinstance(ajustes, dict), f'{etiqueta}: sequence_inspect sin settings')
    ritmo = ajustes.get('frame_rate') if isinstance(ajustes.get('frame_rate'), dict) else {}
    datos = {'durationFrames': valor.get('durationFrames'), 'width': ajustes.get('width'),
             'height': ajustes.get('height'), 'frameRate': f'{ritmo.get("num")}/{ritmo.get("den")}'}
    try:
        fps = ritmo['num'] / ritmo['den']
    except (KeyError, TypeError, ZeroDivisionError):
        fps = None
    exigir((datos['width'], datos['height']) == lienzo[:2] and fps is not None and abs(fps - lienzo[2]) < 1e-3
           and type(datos['durationFrames']) is int and abs(datos['durationFrames'] - esperados) <= 1,
           f'{etiqueta}: la secuencia es {datos} y se esperan {esperados}±1 fotogramas de {lienzo[0]}×{lienzo[1]} '
           f'a {lienzo[2]} fps')
    return datos


def cancelar(mcp, trabajo, exportacion):
    """jobs.cancel con su propio plazo, que vale también tras el límite; anota «aceptada» o el error, entero."""
    try:
        mcp.comando('jobs.cancel', {'job': trabajo}, PLAZO_CANCELAR)
        exportacion['cancelacion'] = 'aceptada'
    except ErrorMcp as error:
        exportacion['cancelacion'] = str(error)


def montar_documento(documento, entradas, plazo, marca, limites, *, abrir, cerrar, medir=lambda pid: {},
                     recibo=None, vista=TRABAJO_HIJO, cadencia=VIGILANCIA):
    """Ejecuta el documento de control (contrato.py ya lo validó) en dos procesos, como el humo. Devuelve el recibo
    con estado «completed», «timed_out» (venció el plazo) o «cancelled» (marca.mirar() dio True); si algo falla,
    ErrorMcp, y el recibo (si se pasó uno) queda en «failed» con lo que se llegó a hacer.
    - entradas: los inputs del evento; su relativePath y su assetId casan cada ruta de media_import con su asset.
    - plazo: segundos para los dos procesos. Tras el límite solo van jobs.cancel (PLAZO_CANCELAR) y el cierre.
    - marca: algo con mirar() (True = parar) o None. limites: los del contrato; van a abrir(extra, nombre,
      limites) para que exec_guard ponga los del caso en cada hijo. cerrar como en montar(); medir(pid) da los
      datos de exec_guard.muestra (o {}).
    Proceso 1: file.newSequence; una media_import por ruta, para que cada item case con su entrada sin depender
    del orden; timeline.place con «asset:<uuid>» traducido a su item; clip.audioGain con los clips de la última
    colocación de cada asset; mixer.setKeyframe tal cual; sequence_inspect (secuencia_del_caso) y file.saveAs.
    Proceso 2: --project, project_inspect, sequence_inspect y file.exportMedia con wait false (aunque el
    documento diga true), vigilado con jobs.list. Cada cadencia (2 s) mira el plazo y la marca y mide el hijo:
    picos de RSS, de hilos del hijo y del uid y de /tmp usado, CPU en segundos y su ritmo más alto en núcleos.
    Si hay que parar al exportar: el último registro de jobs.list, los bytes ya escritos y jobs.cancel. Lo que
    viene del hijo va entero, sin recortar: lo tapa y lo acota quien llama."""
    recibo = {} if recibo is None else recibo
    recibo.update(estado='failed', detalle=None, fases={}, salidas=[], limpias=[], finales=[], secuencia=None,
                  projectReopened=False, completed=False, offlineMedia=None, exportacion=None, items={}, comandos=0,
                  muestras=0, rssPicoBytes=None, hilosPico=None, hilosUidPico=None, tmpPicoBytes=None,
                  cpuSegundos={}, cpuPicoNucleos=None, nucleos=None)
    comandos = documento['commands']
    exigir([c['id'] for c in comandos[:1] + comandos[-2:]] == ['file.newSequence', 'file.saveAs', 'file.exportMedia'],
           'el documento no empieza en file.newSequence ni acaba en file.saveAs y file.exportMedia')
    nueva = comandos[0]['params']
    lienzo, esperados = (nueva['width'], nueva['height'], nueva['fps']), fotogramas(comandos, nueva['fps'])
    por_ruta = {RAIZ_ENTRADAS + e['relativePath']: e['assetId'] for e in entradas}
    proyecto, limite = en_vista(comandos[-2]['params']['path'], vista), time.monotonic() + plazo
    vigilado = {'proxima': 0.0, 'cpu': {}}

    def anotar(proceso, nombre):
        datos, ahora = medir(proceso.pid) or {}, time.monotonic()
        recibo['muestras'] += 1
        for clave, pico in PICOS:
            if type(datos.get(clave)) is int:
                recibo[pico] = max(recibo[pico] or 0, datos[clave])
        recibo['nucleos'] = datos.get('nucleos') or recibo['nucleos']
        cpu = datos.get('cpu')
        if isinstance(cpu, (int, float)):
            antes, recibo['cpuSegundos'][nombre] = vigilado['cpu'].get(nombre), cpu
            if antes and ahora > antes[0]:
                ritmo = round((cpu - antes[1]) / (ahora - antes[0]), 2)
                recibo['cpuPicoNucleos'] = max(recibo['cpuPicoNucleos'] or 0, ritmo)
            vigilado['cpu'][nombre] = (ahora, cpu)

    def vigilar(proceso, nombre):
        """Cada vez, el plazo; cada cadencia, las medidas del hijo y la marca."""
        if time.monotonic() >= limite:
            raise Parada('timed_out')
        if time.monotonic() >= vigilado['proxima']:
            vigilado['proxima'] = time.monotonic() + cadencia
            anotar(proceso, nombre)
            if marca is not None and marca.mirar():
                raise Parada('cancelled')

    def pedir(funcion, *argumentos):
        """funcion(*argumentos, plazo) sin pasar del límite; si vence en esa petición, Parada con su texto."""
        resto = limite - time.monotonic()
        if resto <= 0:
            raise Parada('timed_out')
        try:
            return funcion(*argumentos, plazo=min(PLAZO_PETICION, resto))
        except ErrorMcp as error:
            if time.monotonic() < limite:
                raise
            detalle = str(error)
        raise Parada('timed_out', detalle)

    def asset(simbolico, conocidos, que):
        clave = simbolico[len('asset:'):] if isinstance(simbolico, str) and simbolico.startswith('asset:') else None
        exigir(clave in conocidos, f'{que}: {simbolico} no es «asset:<uuid>» de una entrada ya importada o colocada')
        return clave

    def montar_proceso(proceso):
        mcp, items, clips = pedir(lambda plazo: Mcp(proceso, plazo)), recibo['items'], {}
        for comando in comandos[:-1]:
            vigilar(proceso, 'montar')
            ident, params = comando['id'], comando['params']
            if ident == 'media_import':
                for ruta in params['paths']:
                    exigir(ruta in por_ruta, f'media_import: {ruta} no es la ruta de ninguna entrada')
                    hecho = pedir(mcp.herramienta, ident, {'paths': [en_vista(ruta, vista)]})
                    nuevos = hecho.get('items') if isinstance(hecho, dict) else None
                    exigir(isinstance(nuevos, list) and len(nuevos) == 1, f'media_import dio {hecho}: se espera 1 item')
                    items[por_ruta[ruta]] = nuevos[0]
            elif ident == 'timeline.place':
                clave = asset(params['item'], items, ident)
                hecho = pedir(mcp.comando, ident, {**params, 'item': items[clave]})
                nuevos = hecho.get('clips') if isinstance(hecho, dict) else None
                exigir(isinstance(nuevos, list) and len(nuevos) > 0, f'timeline.place dio {hecho} y se esperan clips')
                clips[clave] = nuevos
            elif ident == 'clip.audioGain':
                claves = [asset(x, clips, ident) for x in params['clips']]
                pedir(mcp.comando, ident, {**params, 'clips': [x for clave in claves for x in clips[clave]]})
            elif ident == 'file.saveAs':
                recibo['secuencia'] = secuencia_del_caso(pedir(mcp.herramienta, 'sequence_inspect'), 'al montar',
                                                         lienzo, esperados)
                guardado = pedir(mcp.comando, ident, {'path': proyecto})
                exigir(isinstance(guardado, dict) and guardado.get('bytes'), f'file.saveAs dio {guardado}')
            else:  # file.newSequence y mixer.setKeyframe, tal cual
                pedir(mcp.comando, ident, params)
            recibo['comandos'] += 1
        anotar(proceso, 'montar')

    def seguir_trabajo(mcp, proceso, trabajo, salida, exportacion):
        registro = None
        try:
            while True:
                lista = pedir(mcp.comando, 'jobs.list')
                registro = next((x for x in lista if isinstance(x, dict) and x.get('id') == trabajo), None) \
                    if isinstance(lista, list) else None
                exigir(registro is not None, f'jobs.list no tiene el trabajo {trabajo}')
                if registro.get('finished'):
                    return registro
                vigilar(proceso, 'exportar')
                time.sleep(CADENCIA)
        except Parada:  # antes de jobs.cancel, que borra la salida a medias (ART-02, linux-cancel)
            exportacion.update(ultimoRegistro=registro, bytesEscritos=tamano(salida))
            cancelar(mcp, trabajo, exportacion)
            raise

    def exportar_proceso(proceso, inicio):
        mcp = pedir(lambda plazo: Mcp(proceso, plazo))
        abierto = pedir(mcp.herramienta, 'project_inspect')
        exigir(isinstance(abierto, dict) and abierto.get('activeSequence') is not None,
               f'project_inspect tras reabrir no tiene secuencia activa: {abierto}')
        secuencia_del_caso(pedir(mcp.herramienta, 'sequence_inspect'), 'al reabrir', lienzo, esperados)
        recibo['projectReopened'] = True
        recibo['fases']['reabrir'] = round((time.monotonic() - inicio) * 1000)
        inicio = time.monotonic()
        params = {**comandos[-1]['params'], 'path': en_vista(comandos[-1]['params']['path'], vista), 'wait': False}
        arranque = pedir(mcp.comando, 'file.exportMedia', params)
        trabajo = arranque.get('job') if isinstance(arranque, dict) else None
        exigir(trabajo is not None, f'file.exportMedia no dio un trabajo: {arranque}')
        exportacion = recibo['exportacion'] = {'job': trabajo}
        if arranque.get('offlineMedia'):
            cancelar(mcp, trabajo, exportacion)
            raise ErrorMcp(f'file.exportMedia: offlineMedia no está vacío ({len(arranque["offlineMedia"])})')
        registro = seguir_trabajo(mcp, proceso, trabajo, params['path'], exportacion)
        resultado = registro.get('result') if isinstance(registro.get('result'), dict) else {}
        recibo['offlineMedia'] = registro.get('offlineMedia')
        exportacion.update(frames=resultado.get('frames'), bytes=resultado.get('bytes'), estado=registro.get('status'),
                           renderFps=resultado.get('render_fps'), segundos=resultado.get('seconds'),
                           error=resultado.get('error'))
        exigir(not resultado.get('error'), f'file.exportMedia acabó con error: {resultado.get("error")}')
        exigir(recibo['offlineMedia'] == [],
               f'file.exportMedia: offlineMedia no está vacío: {recibo["offlineMedia"]}')
        recibo['completed'] = True
        recibo['fases']['exportar'] = round((time.monotonic() - inicio) * 1000)
        anotar(proceso, 'exportar')

    def fin(proceso, fase, inicio):
        codigo, limpia, como = cerrar(proceso)
        recibo['salidas'].append(codigo)
        recibo['limpias'].append(limpia)
        recibo['finales'].append(como)
        recibo['fases'][fase] = round((time.monotonic() - inicio) * 1000)

    try:
        inicio = time.monotonic()
        proceso = abrir([], 'montar', limites)
        vigilado['cpu']['montar'] = (inicio, 0.0)
        try:
            montar_proceso(proceso)
        finally:
            fin(proceso, 'montar', inicio)
        inicio = time.monotonic()
        proceso = abrir(['--project', proyecto], 'exportar', limites)
        vigilado['cpu']['exportar'] = (inicio, 0.0)
        try:
            exportar_proceso(proceso, inicio)
            inicio = time.monotonic()
        finally:
            fin(proceso, 'cerrar', inicio)
        recibo['estado'] = 'completed'
    except Parada as parada:
        recibo['estado'], recibo['detalle'] = parada.estado, parada.detalle
    return recibo
