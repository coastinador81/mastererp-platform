"""Garantías del evento «montaje» (montaje.py) que pidió el CEO, con las sondas del revisor de I3b (F2, paso 9, I4).

Con la Base de test_montaje.py (el cubo de ficheros inyectado, el filmcraft-cli simulado sin el guardián y sin red):
- margen del recibo: con el contexto encogido al empezar a subir, un PUT del MP4 colgado no se come el plazo del
  recibo (sube y manejar() vuelve antes del límite), y con el recibo también colgado manejar() vuelve antes del
  límite aunque no suba;
- tapado de cada URL: con firma, sesión y clave distintas en cada URL (como en S3), un hijo hostil que copia la
  cancelUrl, una putUrl o una getUrl, o que mete la ruta con su consulta en el .fcproj y la firma en el nombre de un
  fichero de /tmp, no deja nada de ninguna URL en la respuesta, en la línea de log ni en recibo.json;
- el tope de 64 KB con lo del hijo anidado: acotar() corta en 3 niveles (y 20 elementos por lista) y encajar()
  deja en None, como último recurso, offlineMedia, secuencia, detalle e hijo.
Matan los mutantes R1, R3, R4, R4b, R39, R40, R42 y R43 del revisor (márgenes, contexto y tapa), y R56 y R57.
"""
import contextlib
import hashlib
import io
import json
import os
import time
import types
import unittest
from unittest import mock

import filmcraft_falso
import test_montaje as tm
from apoyo import cargar

import montaje

RESTO = 25  # segundos que le quedan al contexto al empezar a subir las salidas


def consulta(n):
    """Una consulta firmada propia de la URL n: (consulta, firma, sesión, clave de acceso), todas distintas."""
    firma = hashlib.sha256(f'firma {n}'.encode()).hexdigest()
    sesion = f'SesionDistinta{n:02d}' + 'q' * 40
    clave = f'CLAVEACCESOPRUEBA{n:03d}'
    texto = (f'X-Amz-Algorithm=AWS4-HMAC-SHA256&X-Amz-Credential={clave}%2F20261125%2Feu-west-1%2Fs3%2Faws4_request'
             f'&X-Amz-Date=20261125T120000Z&X-Amz-Expires=3600&X-Amz-SignedHeaders=host'
             f'&X-Amz-Security-Token={sesion}&X-Amz-Signature={firma}')
    return texto, firma, sesion, clave


class Base(tm.Base):
    def colgar(self, rutas, segundos=300):
        """Las peticiones a esas rutas del cubo no contestan en segundos."""
        original = tm.ENSAYO.Cubo.atender

        def atender(m):
            if m.path.split('?')[0] in rutas:
                if m.command == 'PUT':
                    m.rfile.read(int(m.headers.get('Content-Length') or 0))
                time.sleep(segundos)
                return
            original(self.cubo, m)
        self.cubo.atender = atender

    def correr(self, evento, contexto=None):
        """(respuesta, líneas de log, momento de vuelta) de montaje.manejar, como tm.Base.montar."""
        salida = (0, 'sonda ' + json.dumps(tm.SONDA) + '\n', tm.MARCA, 5)
        with contextlib.ExitStack() as pila:
            log = pila.enter_context(contextlib.redirect_stdout(io.StringIO()))
            pila.enter_context(mock.patch.object(montaje.exec_guard, 'lanzar', return_value=salida))
            pila.enter_context(mock.patch.object(montaje.exec_guard, 'abrir', side_effect=self.abrir))
            pila.enter_context(mock.patch.object(montaje.exec_guard, 'cerrar', side_effect=tm.td.Driver.cerrar))
            respuesta = montaje.manejar(evento, contexto, types.SimpleNamespace(**vars(self.handler)), False,
                                        conectar=self.cubo.conectar)
            fin = time.monotonic()
        return respuesta, log.getvalue().splitlines(), fin


class Margen(Base):
    """El contexto se encoge justo al empezar a subir las salidas: quedan RESTO segundos."""

    def encoger(self, contexto):
        original = montaje.subir_salidas

        def subir_salidas(*argumentos):
            contexto.limite = time.monotonic() + RESTO
            return original(*argumentos)
        return mock.patch.object(montaje, 'subir_salidas', subir_salidas)

    def test_un_put_colgado_no_se_come_el_plazo_del_recibo(self):  # R1 y R40
        ev, contexto = self.preparar(), tm.Contexto(400)
        self.colgar({tm.SALIDAS + 'final.mp4'})
        with self.encoger(contexto):
            respuesta, _, fin = self.correr(ev, contexto)
        self.assertGreater(contexto.limite - fin, 10, 'manejar() vuelve con la reserva del recibo de sobra')
        self.assertEqual((respuesta['estado'], respuesta['fallos'][0]),
                         ('timed_out', 'no queda tiempo de la invocación para la red'))
        self.assertIn('etag', respuesta['subidaRecibo'], 'el recibo sube')
        self.assertEqual(self.recibo()['estado'], 'timed_out')

    def test_con_el_recibo_tambien_colgado_vuelve_antes_del_limite(self):  # R39
        ev, contexto = self.preparar(), tm.Contexto(400)
        self.colgar({tm.SALIDAS + 'final.mp4', tm.SALIDAS + 'recibo.json'})
        with self.encoger(contexto):
            respuesta, log, fin = self.correr(ev, contexto)
        self.assertGreater(contexto.limite - fin, 0, 'manejar() vuelve antes del límite aunque el recibo no suba')
        self.assertIn('error', respuesta['subidaRecibo'])
        self.assertEqual(json.loads(log[0])['reciboSubido'], False)


class Tapado(Base):
    def distinguir(self, ev):
        """Cada URL del evento con su propia consulta firmada; {nombre: (url, firma, sesión, clave)}."""
        datos, n = {}, 0
        destinos = [(f'get{i}', x, 'getUrl') for i, x in enumerate(ev['inputs'])]
        destinos += [(f'put-{x["relativePath"]}', x, 'putUrl') for x in ev['expectedOutputs']]
        destinos.append(('cancel', ev, 'cancelUrl'))
        for nombre, objeto, campo in destinos:
            n += 1
            texto, firma, sesion, clave = consulta(n)
            objeto[campo] = objeto[campo].split('?')[0] + '?' + texto
            datos[nombre] = (objeto[campo], firma, sesion, clave)
        return datos

    def fugas(self, respuesta, log, datos):
        """(dónde, inicio de lo prohibido) de cada URL, consulta, firma, sesión o clave que aparece."""
        prohibidos = ['https://', 'X-Amz-Signature', 'X-Amz-Security-Token', 'X-Amz-Credential']
        for url, firma, sesion, clave in datos.values():
            prohibidos += [url, url.split('?')[1], firma, sesion, clave]
        textos = {'respuesta': json.dumps(respuesta, ensure_ascii=False), 'log': '\n'.join(log),
                  'recibo.json': self.leer('recibo.json').decode('utf-8', 'replace')}
        return sorted({(donde, x[:24]) for donde, t in textos.items() for x in prohibidos if x in t})

    def hostil(self, eco=None, fcproj=None, fichero=None):
        """filmcraft-cli simulado con eco y, además, ese texto en el .fcproj y un fichero en /tmp con ese nombre."""
        self.binario, _ = filmcraft_falso.escribir(os.path.join(self.fuera, 'bin'), diario=self.diario,
                                                   **({'eco': eco} if eco else {}))
        fuente, extra = self.binario.read_text(encoding='utf-8'), ''
        if fcproj:
            extra += f"        datos['project']['nota'] = {fcproj!r}\n"
        if fichero:
            extra += f"        open(os.path.join(os.environ['HOME'], '..', '..', '..', {fichero!r}), 'w').close()\n"
        ancla = "        crudo = json.dumps(datos)\n"
        self.assertEqual(fuente.count(ancla), 1)
        self.binario.chmod(0o755)
        self.binario.write_text(fuente.replace(ancla, extra + ancla), encoding='utf-8')
        self.binario.chmod(0o555)
        self.handler = cargar(self.carpeta, self.binario, hashlib.sha256(self.binario.read_bytes()).hexdigest())
        self.ev = tm.ENSAYO.evento(self.cubo_dir, self.handler.png, self.handler.wav)
        return self.ev

    def test_un_hijo_que_copia_cada_url_no_deja_nada(self):  # R3, R42 y R43
        for cual in ('cancel', 'put-recibo.json', 'put-out/filmcraft/final.mp4', 'get1'):
            with self.subTest(cual=cual):
                url = self.distinguir(self.hostil())[cual][0]  # las firmas son fijas para cada número de URL
                datos = self.distinguir(self.hostil(eco=url))
                self.assertEqual(datos[cual][0], url)
                respuesta, log, _ = self.correr(self.ev)
                self.assertEqual(respuesta['estado'], 'completed')
                self.assertEqual(self.fugas(respuesta, log, datos), [])

    def test_la_consulta_en_el_fcproj_y_la_firma_en_un_fichero_de_tmp(self):  # R3, R4 y R4b
        datos = self.distinguir(self.hostil())
        ruta_y_consulta = '/' + datos['get0'][0].split('/', 3)[3]  # «/ensayo/entradas/imagen.png?X-Amz-…»
        datos = self.distinguir(self.hostil(fcproj=ruta_y_consulta, fichero=datos['cancel'][1]))
        respuesta, log, _ = self.correr(self.ev)
        self.assertEqual(respuesta['estado'], 'failed', 'el .fcproj guarda una ruta fuera de /work')
        self.assertTrue(any(x.endswith('?***') for x in respuesta['proyecto']['rutas']), respuesta['proyecto'])
        self.assertEqual(respuesta['tmp']['ajenos'], ['***'], 'el fichero con la firma por nombre, tapado')
        self.assertEqual(self.fugas(respuesta, log, datos), [])


class Tope(unittest.TestCase):
    def test_acotar_corta_en_3_niveles(self):
        self.assertEqual(montaje.acotar([[['x']]]), [[['x']]])
        self.assertEqual(montaje.acotar([[[['x'] * 3]]]), [[['["x", "x", "x"]']]])
        self.assertEqual(montaje.acotar({'a': {'b': {'c': {'d': 1}}}}), {'a': {'b': {'c': '{"d": 1}'}}})
        self.assertEqual(montaje.acotar([[[['y' * 999]]]]), [[['["' + 'y' * 298]]], 'lo de dentro, recortado')
        self.assertEqual((len(montaje.acotar(['x'] * 25)), len(montaje.acotar({str(n): n for n in range(50)}))),
                         (montaje.LISTA, 2 * montaje.LISTA), '20 elementos por lista y 40 claves por dict')

    def test_offline_media_anidado_en_3_niveles_cabe_en_64_kb(self):
        recibo = montaje.nuevo(None, False)
        recibo.update(offlineMedia=montaje.acotar([[['x' * 400] * 25] * 25] * 25), secuencia={'durationFrames': 96},
                      detalle={'d': 1}, hijo={'log': ['montar: hola']})
        self.assertGreater(montaje.peso(recibo), 1 << 20, 'acotar deja 20×20×20 textos de 300')
        montaje.encajar(recibo)
        self.assertLess(montaje.peso(recibo), 64 << 10)
        self.assertEqual((recibo['offlineMedia'], recibo['recortado']), (None, True), 'None, nunca []: no está vacío')
        self.assertEqual((recibo['secuencia'], recibo['detalle'], recibo['hijo']),
                         ({'durationFrames': 96}, {'d': 1}, {'log': []}), 'basta con quitar offlineMedia')

    def test_el_ultimo_recurso_va_en_orden_hasta_que_cabe(self):
        grande = montaje.acotar([[['z' * 400] * 20] * 20] * 5)
        recibo = montaje.nuevo(None, False)
        recibo.update(offlineMedia=[], secuencia=grande, detalle=grande, hijo={'log': [], 'muestras': grande})
        montaje.encajar(recibo)
        self.assertLess(montaje.peso(recibo), 64 << 10)
        self.assertEqual((recibo['offlineMedia'], recibo['secuencia'], recibo['detalle'], recibo['hijo']),
                         (None, None, None, None))
        self.assertTrue(recibo['recortado'])


if __name__ == '__main__':
    unittest.main()
