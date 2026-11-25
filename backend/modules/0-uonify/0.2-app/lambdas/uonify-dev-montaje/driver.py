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

    def linea(self, limite, etiqueta):
        while b'\n' not in self.pendiente:
            resto = limite - time.monotonic()
            if resto <= 0:
                raise ErrorMcp(f'{etiqueta}: filmcraft-cli no respondió en {self.plazo} s')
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
            crudo = self.linea(limite, etiqueta).strip()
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
