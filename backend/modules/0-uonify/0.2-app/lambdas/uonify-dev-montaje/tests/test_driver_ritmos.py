"""Lo que quedó pendiente de I3a en las pruebas de driver.montar_documento (F2, paso 9; entra en I3b), sin AWS ni red.

Con el filmcraft-cli simulado y sin el guardián, como test_driver_documento.py:
- documentos a 25 fps y a 30000/1001: la secuencia tiene que dar el lienzo con su frame_rate (num/den) y los
  fotogramas del documento, file.exportMedia va con el fps del documento (no con el 24 del humo) y el MP4 pasa
  mp4_check a ese ritmo; un frame_rate distinto en sequence_inspect es un error;
- un jobs.cancel que no contesta: tras el plazo, el driver espera PLAZO_CANCELAR (10 s) y cierra; acaba en el
  plazo + 10 s + el cierre, en timed_out, con el error de jobs.cancel en el recibo;
- la cadencia de la marca con la vigilancia de verdad (2 s): como mucho una consulta cada 2 s.
"""
import os
import time
import unittest

import filmcraft_falso
import test_contrato as tc
import test_driver as td
import test_driver_documento as tdd  # el módulo, no sus clases: sus pruebas no se repiten aquí

import contrato
import driver
import mp4_check

TICKS = driver.TICKS_POR_SEGUNDO
NTSC = 30000 / 1001


def documento(fps, cuadros=(200, 200)):
    """Dos entradas en V1 seguidas, de cuadros fotogramas cada una, a fps (las rutas como las del lanzador)."""
    entradas, inicio, colocaciones = [tc.entrada('a'), tc.entrada('b')], 0, []
    for nombre, n in zip('ab', cuadros):
        colocaciones.append({'id': 'timeline.place', 'params': {
            'item': f'asset:{tc.uid(nombre)}', 'track': 'V1', 'seconds': inicio / fps,
            'duration': round(n / fps * TICKS), 'video': True, 'audio': False}})
        inicio += n
    return contrato.validar(tc.evento(entradas, colocaciones, lienzo=(1280, 720, fps)))


class Ritmos(tdd.Base):
    abrir, montar, llamadas, comandos = (tdd.Documento.abrir, tdd.Documento.montar, tdd.Documento.llamadas,
                                         tdd.Documento.comandos)

    def con(self, ev, **opciones):
        self.ev = ev
        for entrada in ev['inputs']:
            with open(os.path.join(self.trabajo, 'inputs', entrada['relativePath']), 'wb') as fichero:
                fichero.write(b'sintetico')
        return self.montar(**opciones)

    def test_25_y_30000_1001(self):
        for fps, cuadros, ritmo in ((25.0, (200, 200), '25/1'), (NTSC, (240, 480), '30000/1001')):
            with self.subTest(fps=fps):
                recibo, error, _ = self.con(documento(fps, cuadros))
                self.assertIsNone(error)
                total = sum(cuadros)
                self.assertEqual((recibo['estado'], recibo['secuencia']['durationFrames'],
                                  recibo['secuencia']['frameRate']), ('completed', total, ritmo))
                [exportar] = self.comandos('file.exportMedia')[-1:]
                self.assertEqual(exportar['fps'], fps, 'el fps del documento, no el del humo')
                self.assertTrue(mp4_check.comprobar(self.salida(), 1280, 720, fps, total)['ok'])
                self.assertFalse(mp4_check.comprobar(self.salida(), 1280, 720, 24, total)['ok'], 'no es 24 fps')

    def test_un_frame_rate_distinto_es_un_error(self):
        for cuando, ritmo, fps in (('montar', {'num': 24, 'den': 1}, 25.0), ('reabrir', {'num': 24, 'den': 1}, 25.0),
                                   ('montar', {'num': 30, 'den': 1}, NTSC)):
            with self.subTest(cuando=cuando, ritmo=ritmo):
                recibo, error, _ = self.con(documento(fps), desvio=[cuando, {'frame_rate': ritmo}])
                self.assertIn(f'al {cuando}: la secuencia es', error or '')
                self.assertIn(f"'frameRate': '{ritmo['num']}/{ritmo['den']}'", error)
                self.assertEqual((recibo['estado'], recibo['completed']), ('failed', False))


class Cancelar(tdd.Base):
    abrir = tdd.Documento.abrir

    def test_un_jobs_cancel_que_no_contesta(self):
        self.binario, _ = filmcraft_falso.escribir(os.path.join(self.carpeta, 'bin'), colgado=True,
                                                   cuelga_cmd='jobs.cancel')
        recibo, inicio = {}, time.monotonic()
        driver.montar_documento(self.ev['controlDocument'], self.ev['inputs'], 2, None, self.ev['limites'],
                                abrir=self.abrir, cerrar=td.Driver.cerrar, recibo=recibo, vista=self.trabajo,
                                cadencia=0.2)
        tiempo = time.monotonic() - inicio
        self.assertEqual((recibo['estado'], recibo['completed']), ('timed_out', False))
        self.assertEqual(recibo['exportacion']['cancelacion'],
                         f'jobs.cancel: filmcraft-cli no respondió en {driver.PLAZO_CANCELAR} s')
        self.assertGreaterEqual(tiempo, 2 + driver.PLAZO_CANCELAR - 0.5, 'jobs.cancel tiene su propio plazo')
        self.assertLess(tiempo, 2 + driver.PLAZO_CANCELAR + 3 + 2, 'el plazo + 10 s + el cierre (3 s aquí)')


class Cadencia(tdd.Base):
    abrir = tdd.Documento.abrir

    def test_como_mucho_una_consulta_de_la_marca_cada_2_s(self):
        self.binario, _ = filmcraft_falso.escribir(os.path.join(self.carpeta, 'bin'), colgado=True)
        vistas = []
        marca = tdd.Marca(lambda: vistas.append(time.monotonic()) and False)
        recibo, inicio = {}, time.monotonic()
        driver.montar_documento(self.ev['controlDocument'], self.ev['inputs'], 7, marca, self.ev['limites'],
                                abrir=self.abrir, cerrar=td.Driver.cerrar, recibo=recibo, vista=self.trabajo)
        tiempo = time.monotonic() - inicio
        self.assertEqual(recibo['estado'], 'timed_out')
        self.assertGreaterEqual(len(vistas), 3, 'al empezar y cada 2 s')
        self.assertLessEqual(len(vistas), tiempo / driver.VIGILANCIA + 1)
        self.assertGreaterEqual(min(b - a for a, b in zip(vistas, vistas[1:])), driver.VIGILANCIA - 0.05)
        self.assertEqual(recibo['muestras'], len(vistas) + 1, 'las medidas, con la misma cadencia (y al montar)')


if __name__ == '__main__':
    unittest.main()
