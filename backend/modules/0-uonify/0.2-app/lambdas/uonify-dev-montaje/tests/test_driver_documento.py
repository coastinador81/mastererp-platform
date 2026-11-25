"""Pruebas de driver.montar_documento (F2, paso 9, I3a) con el filmcraft-cli simulado, sin AWS ni red.

Los documentos salen de los ayudantes de test_contrato.py y pasan antes contrato.validar: el driver ejecuta lo
mismo que el contrato admite, con «asset:<uuid>» y una media_import de N rutas, como _control_document() del
lanzador. El simulado anota cada tools/call (diario) y guarda en el .fcproj sus items, clips, ganancias y
keyframes, así que se ve qué recibió de verdad. En cualquier plataforma, sin el guardián (abrir y cerrar se
inyectan, como en test_driver.py): 3 entradas en V1 + A1 con los ids traducidos y la media_import en otro orden
que las entradas; clip.audioGain con los clips de la última colocación (dos con vídeo y audio); exportar con
wait false aunque el documento diga true; el plazo (en la exportación, jobs.cancel y timed_out con el último
registro y los bytes ya escritos; en el proceso 1, timed_out); la marca (cancelled); la secuencia distinta (±1
fotograma vale); offlineMedia; una ruta sin entrada; los límites que van a abrir y las medidas. Solo en Linux
aarch64 (la CI): por el guardián de verdad, el hijo ve el FSIZE, el NOFILE, el NPROC y la afinidad del caso.
"""
import json
import os
import shutil
import subprocess
import tempfile
import time
import unittest

import filmcraft_falso
import test_contrato as tc
import test_driver as td
from apoyo import LINUX_ARM, SOLO_ARM

import contrato
import driver
import exec_guard
import mp4_check

TICKS = driver.TICKS_POR_SEGUNDO
LIMITES = {'plazoSegundos': 300, 'salidaBytes': 512 << 20, 'ficheros': 1000, 'hilos': 300, 'nucleos': 2}


def ganancia(nombre, db):
    return {'id': 'clip.audioGain', 'params': {'clips': [f'asset:{tc.uid(nombre)}'], 'mode': 'set', 'db': db}}


def clave(segundo, valor):
    return {'id': 'mixer.setKeyframe', 'params': {'strip': 'A1', 'lane': 'volume', 'time': segundo * TICKS,
                                                  'value': valor}}


def caso():
    """3 entradas (a y b en V1, c en A1), a colocada dos veces (la segunda con vídeo y audio), ganancias,
    keyframes y la media_import en el orden c, a, b: 24 s a 24 fps, 576 fotogramas."""
    entradas = [tc.entrada('a'), tc.entrada('b'), tc.entrada('c', 'wav')]
    ruta = {e['assetId']: contrato.RAIZ_ENTRADAS + e['relativePath'] for e in entradas}
    colocaciones = [tc.colocar('a', 'V1', 0, 8), tc.colocar('b', 'V1', 8, 8),
                    tc.colocar('c', 'A1', 0, 24, video=False, audio=True), ganancia('c', -6.0),
                    tc.colocar('a', 'V1', 16, 8, audio=True), ganancia('a', -3.0), clave(20, 0.0), clave(24, -60.0)]
    orden = [ruta[tc.uid(x)] for x in ('c', 'a', 'b')]
    return contrato.validar(tc.evento(entradas, colocaciones, importar=[orden], limites=dict(LIMITES)))


def cpus(lista):
    """Cpus_allowed_list («0-1,4») como lista de núcleos."""
    salida = []
    for trozo in lista.split(','):
        desde, _, hasta = trozo.partition('-')
        salida += range(int(desde), int(hasta or desde) + 1)
    return salida


class Marca:
    """La marca de cancelación de las pruebas: dice «parar» cuando cuando() es cierto."""

    def __init__(self, cuando):
        self.cuando, self.veces = cuando, 0

    def mirar(self):
        self.veces += 1
        return self.cuando()


class Base(unittest.TestCase):
    def setUp(self):
        self.carpeta = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.carpeta, True)
        self.trabajo = os.path.join(self.carpeta, 'craft', 'work')
        for carpeta in ('inputs', os.path.join('out', 'filmcraft')):
            os.makedirs(os.path.join(self.trabajo, carpeta))
        self.diario, self.abiertos, self.ev = os.path.join(self.carpeta, 'diario.jsonl'), [], caso()
        for entrada in self.ev['inputs']:
            with open(os.path.join(self.trabajo, 'inputs', entrada['relativePath']), 'wb') as fichero:
                fichero.write(b'sintetico')

    def log(self, nombre):
        log = open(os.path.join(self.carpeta, nombre + '.log'), 'wb')  # noqa: SIM115
        self.addCleanup(log.close)
        return log

    def salida(self):
        return os.path.join(self.trabajo, contrato.SALIDA)


class Documento(Base):
    def abrir(self, extra, nombre, limites):
        self.abiertos.append((nombre, extra, limites))
        return subprocess.Popen([str(self.binario), 'mcp', *extra], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                stderr=self.log(nombre), cwd=self.trabajo, start_new_session=True, bufsize=0)

    def montar(self, plazo=20, marca=None, entradas=None, medir=lambda pid: {}, **config):
        self.binario, _ = filmcraft_falso.escribir(os.path.join(self.carpeta, 'bin'), diario=self.diario, **config)
        recibo, inicio = {}, time.monotonic()
        try:
            driver.montar_documento(self.ev['controlDocument'], self.ev['inputs'] if entradas is None else entradas,
                                    plazo, marca, self.ev['limites'], abrir=self.abrir, cerrar=td.Driver.cerrar,
                                    medir=medir, recibo=recibo, vista=self.trabajo, cadencia=0.2)
        except driver.ErrorMcp as error:
            return recibo, str(error), time.monotonic() - inicio
        return recibo, None, time.monotonic() - inicio

    def llamadas(self):
        with open(self.diario, encoding='utf-8') as fichero:
            return [json.loads(x) for x in fichero]

    def comandos(self, ident):
        return [x['arguments']['params'] for x in self.llamadas()
                if x['name'] == 'command_run' and x['arguments']['id'] == ident]

    def test_tres_entradas_en_v1_y_a1_con_los_ids_traducidos(self):
        recibo, error, _ = self.montar()
        self.assertIsNone(error)
        self.assertEqual((recibo['estado'], recibo['completed'], recibo['projectReopened'], recibo['offlineMedia'],
                          recibo['salidas'], recibo['comandos']), ('completed', True, True, [], [0, 0], 11))
        self.assertEqual((recibo['secuencia']['durationFrames'], recibo['secuencia']['width']), (576, 1280))
        importadas = [x['arguments']['paths'] for x in self.llamadas() if x['name'] == 'media_import']
        orden = [f'{self.trabajo}/inputs/{tc.uid(x)}-r1.{"wav" if x == "c" else "mp4"}' for x in 'cab']
        self.assertEqual(importadas, [[x] for x in orden], 'una media_import por ruta, en el orden del documento')
        proyecto = os.path.join(self.trabajo, contrato.PROYECTO)
        with open(proyecto, encoding='utf-8') as fichero:
            guardado = json.load(fichero)
        rutas = {int(k): v['path'] for k, v in guardado['project']['items'].items()}
        for entrada in self.ev['inputs']:  # cada asset, con el item de su propia ruta
            self.assertEqual(rutas[recibo['items'][entrada['assetId']]],
                             f'{self.trabajo}/inputs/{entrada["relativePath"]}')
        de, clips = {recibo['items'][tc.uid(x)]: x for x in 'abc'}, guardado['simulado']['clips']
        self.assertEqual([(de[c['item']], c['track'], c['start'] // TICKS, c['clase'], c['gainDb']) for c in clips],
                         [('a', 'V1', 0, 'video', 0.0), ('b', 'V1', 8, 'video', 0.0), ('c', 'A1', 0, 'audio', -6.0),
                          ('a', 'V1', 16, 'video', -3.0), ('a', 'V1', 16, 'audio', -3.0)],
                         'la ganancia de a, solo en su última colocación (el clip y su audio)')
        self.assertTrue(all(type(x['item']) is int for x in self.comandos('timeline.place')))
        self.assertEqual([x['clips'] for x in self.comandos('clip.audioGain')],
                         [[clips[2]['clip']], [clips[3]['clip'], clips[4]['clip']]])
        self.assertEqual([(x['strip'], x['value']) for x in guardado['simulado']['claves']],
                         [('A1', 0.0), ('A1', -60.0)])
        [exportar] = self.comandos('file.exportMedia')
        self.assertEqual((exportar['wait'], exportar['path']), (False, self.salida()), 'wait false aunque diga true')
        self.assertIs(self.ev['controlDocument']['commands'][-1]['params']['wait'], True, 'el documento no cambia')
        self.assertEqual(self.comandos('jobs.cancel'), [])
        self.assertEqual({x['proceso'] for x in self.llamadas() if x['name'] == 'project_inspect'}, {'exportar'})
        self.assertTrue(mp4_check.comprobar(self.salida(), 1280, 720, 24, 576)['ok'])
        self.assertEqual(self.abiertos, [('montar', [], self.ev['limites']),
                                         ('exportar', ['--project', proyecto], self.ev['limites'])])

    def test_plazo_en_la_exportacion(self):
        recibo, error, tiempo = self.montar(plazo=2.5, colgado=True)
        self.assertIsNone(error)
        self.assertEqual((recibo['estado'], recibo['completed'], recibo['projectReopened'], recibo['salidas']),
                         ('timed_out', False, True, [0, 0]))
        exportacion = recibo['exportacion']
        self.assertEqual({k: exportacion['ultimoRegistro'][k] for k in ('finished', 'done', 'total', 'progress')},
                         {'finished': False, 'done': 288, 'total': 576, 'progress': 0.5}, 'el progreso al parar')
        self.assertGreater(exportacion['bytesEscritos'], 1000, 'medidos antes de jobs.cancel')
        self.assertFalse(os.path.exists(self.salida()), 'el simulado, como el real, borra la salida al cancelar')
        self.assertEqual((exportacion['cancelacion'], self.comandos('jobs.cancel')), ('aceptada', [{'job': 1}]))
        self.assertLess(tiempo, 2.5 + 2)

    def test_plazo_en_el_primer_proceso(self):
        recibo, error, tiempo = self.montar(plazo=1.5, cuelga_en='sequence_inspect')
        self.assertIsNone(error)
        self.assertEqual((recibo['estado'], len(recibo['salidas']), recibo['exportacion']), ('timed_out', 1, None))
        self.assertIn('sequence_inspect: filmcraft-cli no respondió', recibo['detalle'])
        self.assertLess(tiempo, 1.5 + 5)

    def test_la_marca_cancela(self):
        marca = Marca(lambda: os.path.exists(self.salida()))  # «cancelar» en cuanto empieza a exportar
        recibo, error, _ = self.montar(marca=marca, colgado=True)
        self.assertIsNone(error)
        self.assertEqual((recibo['estado'], recibo['exportacion']['cancelacion'], recibo['salidas']),
                         ('cancelled', 'aceptada', [0, 0]))
        self.assertEqual(self.comandos('jobs.cancel'), [{'job': 1}])
        self.assertEqual(recibo['exportacion']['ultimoRegistro']['done'], 288)
        self.assertGreaterEqual(marca.veces, 2)
        recibo, error, _ = self.montar(marca=Marca(lambda: True))  # ya al empezar: ni exporta
        self.assertEqual((error, recibo['estado'], len(recibo['salidas']), recibo['exportacion']),
                         (None, 'cancelled', 1, None))

    def test_secuencia_distinta(self):
        for desvio, texto, salidas in ((['montar', {'durationFrames': 578}], 'al montar: la secuencia es', 1),
                                       (['montar', {'width': 1282}], 'al montar: la secuencia es', 1),
                                       (['reabrir', {'durationFrames': 574}], 'al reabrir: la secuencia es', 2),
                                       (['reabrir', {'height': 721}], 'al reabrir: la secuencia es', 2)):
            with self.subTest(desvio=desvio):
                recibo, error, _ = self.montar(desvio=desvio)
                self.assertIn(texto, error or '')
                self.assertIn('se esperan 576±1 fotogramas de 1280×720', error)
                self.assertEqual((recibo['estado'], len(recibo['salidas']), recibo['completed']),
                                 ('failed', salidas, False))
        recibo, error, _ = self.montar(desvio=['reabrir', {'durationFrames': 577}])
        self.assertEqual((error, recibo['estado']), (None, 'completed'), 'un fotograma de más vale (±1)')

    def test_offline_media(self):
        recibo, error, _ = self.montar(offline=True)
        self.assertIn('file.exportMedia: offlineMedia no está vacío (1)', error)
        self.assertEqual((recibo['estado'], recibo['exportacion']['cancelacion']), ('failed', 'aceptada'))
        recibo, error, _ = self.montar(offline_final=True)
        self.assertIn("offlineMedia no está vacío: ['/work/inputs/tono.wav']", error)
        self.assertEqual((recibo['estado'], recibo['completed'], recibo['salidas']), ('failed', False, [0, 0]))

    def test_una_ruta_sin_entrada_o_un_medio_que_falta(self):
        recibo, error, _ = self.montar(entradas=self.ev['inputs'][:2])
        self.assertIn('media_import: /work/inputs/', error)
        self.assertIn('no es la ruta de ninguna entrada', error)
        self.assertEqual((recibo['estado'], len(recibo['salidas'])), ('failed', 1))
        os.remove(os.path.join(self.trabajo, 'inputs', self.ev['inputs'][0]['relativePath']))
        recibo, error, _ = self.montar()
        self.assertIn('No such file', error)
        self.assertEqual(recibo['estado'], 'failed')

    def test_medidas(self):
        veces = iter(range(1000))

        def medir(pid):  # los picos no van en la última muestra: se guarda el máximo, no lo último
            n = next(veces)
            return {'rss': (5 << 20) if n == 0 else 1 << 20, 'hilos': 3 if n == 1 else 2, 'cpu': n * 0.1,
                    'hilosUid': 12 if n == 0 else 9, 'tmpUsados': 7000 if n == 1 else 10, 'nucleos': '0-1'}
        recibo, error, _ = self.montar(medir=medir)
        self.assertIsNone(error)
        picos = {'rssPicoBytes': 5 << 20, 'hilosPico': 3, 'hilosUidPico': 12, 'tmpPicoBytes': 7000, 'nucleos': '0-1'}
        self.assertEqual({k: recibo[k] for k in picos}, picos)
        self.assertGreaterEqual(recibo['muestras'], 3, 'al empezar el proceso 1 y al acabar cada uno')
        self.assertEqual(set(recibo['cpuSegundos']), {'montar', 'exportar'})
        self.assertGreater(recibo['cpuPicoNucleos'], 0)


@unittest.skipUnless(LINUX_ARM, SOLO_ARM)
class PorElGuardian(Base):
    def abrir(self, extra, nombre, limites):
        return exec_guard.abrir([str(self.binario), 'mcp', *extra], self.trabajo, self.log(nombre), limites)

    def test_el_hijo_ve_los_limites_del_caso(self):
        vistos = os.path.join(self.carpeta, 'limites')
        self.binario, _ = filmcraft_falso.escribir(os.path.join(self.carpeta, 'bin'), limites=vistos)
        libres = sorted(os.sched_getaffinity(0))[:LIMITES['nucleos']]  # 2, o 1 en una máquina de un núcleo
        limites = {**self.ev['limites'], 'nucleos': len(libres)}
        recibo = driver.montar_documento(self.ev['controlDocument'], self.ev['inputs'], 60, None, limites,
                                         abrir=self.abrir, cerrar=exec_guard.cerrar, vista=self.trabajo,
                                         medir=lambda pid: exec_guard.muestra(pid, self.carpeta))
        self.assertEqual((recibo['estado'], recibo['limpias'], recibo['finales']),
                         ('completed', [True, True], ['entrada', 'entrada']))
        for proceso in ('montar', 'exportar'):
            with open(f'{vistos}.{proceso}', encoding='utf-8') as fichero:
                hijo = json.load(fichero)
            self.assertEqual(hijo['RLIMIT_FSIZE'], [(512 + 64) << 20] * 2, proceso)
            self.assertEqual(hijo['RLIMIT_NOFILE'][0], 1000, proceso)
            nproc, duro = hijo['RLIMIT_NPROC']
            self.assertTrue(nproc == duro or nproc > LIMITES['hilos'], (proceso, nproc, duro))
            self.assertEqual(hijo['nucleos'], libres, proceso)
        self.assertEqual(cpus(recibo['nucleos']), libres, 'Cpus_allowed_list del hijo, en el recibo')
        self.assertGreater(recibo['rssPicoBytes'], 1 << 20)
        self.assertGreaterEqual(recibo['hilosUidPico'], recibo['hilosPico'])
        self.assertGreater(recibo['tmpPicoBytes'], 0)
        self.assertEqual(set(recibo['cpuSegundos']), {'montar', 'exportar'})


if __name__ == '__main__':
    unittest.main()
