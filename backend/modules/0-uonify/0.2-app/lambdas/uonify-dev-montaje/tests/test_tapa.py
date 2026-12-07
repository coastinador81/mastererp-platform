"""Pruebas de tapa.py y de las piezas sueltas de montaje.py (F2, paso 9, I3b), sin red, AWS ni filmcraft-cli.

tapa: qué se tapa de una URL firmada (entera, sin consulta, su consulta, la firma, la sesión y la credencial, tal
cual y descodificadas, y la clave de acceso), que solo dura lo que dura el evento y que va antes de recortar. montaje:
el despacho del handler (con sus constantes y funciones, sin import circular, y el arranque en frío), los plazos
(del driver y de cada petición), el reintento, acotar, el recibo cerrado y que nunca pasa de 64 KB.
"""
import contextlib
import io
import json
import os
import shutil
import tempfile
import time
import types
import unittest
from unittest import mock

from apoyo import cargar, simulado

import montaje
import tapa
import transporte

FIRMA = 'f' * 64
SESION = 'IQoJb3JpZ2luX2VjEXAMPLE/sesion+de=prueba'
CONSULTA = ('X-Amz-Algorithm=AWS4-HMAC-SHA256&X-Amz-Credential=CLAVEDEPRUEBAFALSA12%2F20261125%2Feu-west-1%2Fs3'
            '%2Faws4_request&X-Amz-Date=20261125T120000Z&X-Amz-Expires=3600&X-Amz-SignedHeaders=host'
            f'&X-Amz-Security-Token={SESION.replace("/", "%2F").replace("+", "%2B").replace("=", "%3D")}'
            f'&X-Amz-Signature={FIRMA}')
BASE = 'https://uonify-dev-montaje-medida-277352717693-eu-west-1.s3.eu-west-1.amazonaws.com/run-1/entradas/a.png'
URL = f'{BASE}?{CONSULTA}'


class Contexto:
    def __init__(self, segundos):
        self.limite = time.monotonic() + segundos

    def get_remaining_time_in_millis(self):
        return int((self.limite - time.monotonic()) * 1000)


class Tapa(unittest.TestCase):
    def test_de_url(self):
        valores = tapa.de_url(URL)
        for valor in (URL, BASE, CONSULTA, FIRMA, SESION, 'CLAVEDEPRUEBAFALSA12',
                      'CLAVEDEPRUEBAFALSA12/20261125/eu-west-1/s3/aws4_request'):
            self.assertIn(valor, valores)
        self.assertIn(SESION.replace('/', '%2F').replace('+', '%2B').replace('=', '%3D'), valores, 'tal cual')
        for corto in ('host', '3600', 'AWS4-HMAC-SHA256', '20261125T120000Z'):  # ni cortos ni lo que no se firma
            self.assertNotIn(corto, valores)
        self.assertEqual(tapa.de_url('https://h.example/clave-larga'), {'https://h.example/clave-larga'})

    def test_solo_mientras_dura_el_evento_y_antes_de_recortar(self):
        texto = f'el hijo copió {URL} y {SESION} y la firma {FIRMA[:40]}'
        with mock.patch.dict(os.environ, {}, clear=True):
            self.assertEqual(tapa.tapar(texto), texto, 'fuera de un evento no tapa nada de la URL')
            with tapa.evento([URL, None, 7]):
                with tapa.evento([URL]):  # anidado: el de dentro no quita lo del de fuera
                    pass
                self.assertEqual(tapa.tapar(texto), f'el hijo copió *** y *** y la firma {FIRMA[:40]}')
                self.assertEqual(tapa.tapar({URL: [CONSULTA, (BASE,)]}), {'***': ['***', ('***',)]})
                self.assertEqual(montaje.acotar('x' * 290 + URL, 300), 'x' * 290 + '***', 'tapa y después recorta')
            self.assertEqual(tapa.tapar(texto), texto)
        self.assertEqual(tapa._DEL_EVENTO, set())

    def test_las_credenciales_siguen_y_las_largas_primero(self):
        credencial = {'AWS_SESSION_TOKEN': SESION + '-del-rol', 'AWS_REGION': 'eu-west-1'}
        with mock.patch.dict(os.environ, credencial, clear=True), tapa.evento([URL]):
            self.assertEqual(tapa.tapar(f'{SESION}-del-rol | {SESION} | eu-west-1'), '*** | *** | eu-west-1')


class Piezas(unittest.TestCase):
    def test_plazos(self):
        limites = {'plazoSegundos': 600, 'salidaBytes': 400_000_000}
        reserva = 400_000_000 * 2 / 40_000_000 + 60 + montaje.PARADA  # 20 + 60 + 30
        self.assertEqual(montaje.plazo_montaje(limites, None), (600, None, reserva))
        plazo, queda, _ = montaje.plazo_montaje(limites, Contexto(500))
        self.assertAlmostEqual(plazo, 500 - reserva, delta=1)
        self.assertAlmostEqual(queda, 500, delta=1)
        self.assertEqual(montaje.plazo_montaje(limites, Contexto(2000))[0], 600, 'plazoSegundos, si cabe')
        self.assertEqual(montaje.plazo_red(4_000_000, None, 99), 4_000_000 / 40_000_000 + 30)
        self.assertEqual(montaje.plazo_red(10 ** 12, None, 0), transporte.PLAZO_MAXIMO)
        self.assertAlmostEqual(montaje.plazo_red(4_000_000, Contexto(20), 15), 5, delta=1)
        with self.assertRaises(montaje.Alto) as alto:
            montaje.plazo_red(1, Contexto(10), 9.5)
        self.assertEqual((alto.exception.estado, alto.exception.texto),
                         ('timed_out', 'no queda tiempo de la invocación para la red'))
        self.assertIsNone(montaje.restante(object()), 'un contexto sin get_remaining_time_in_millis')

    def test_un_reintento_solo_si_es_reintentable(self):
        veces = []

        def falla(reintentable, cuantas):
            def hacer():
                veces.append(1)
                if len(veces) <= cuantas:
                    raise transporte.ErrorTransporte('PUT: HTTP 503', reintentable)
                return 'hecho'
            return hacer
        self.assertEqual(montaje.con_reintento(falla(True, 1)), ('hecho', 2))
        veces.clear()
        with self.assertRaises(transporte.ErrorTransporte):
            montaje.con_reintento(falla(True, 2))
        self.assertEqual(len(veces), 2, 'un solo reintento')
        veces.clear()
        with self.assertRaises(transporte.ErrorTransporte):
            montaje.con_reintento(falla(False, 1))
        self.assertEqual(len(veces), 1, 'un 4xx o un sha distinto no se repiten')

    def test_el_recibo_es_cerrado_y_no_pasa_de_64_kb(self):
        recibo = montaje.nuevo(types.SimpleNamespace(aws_request_id='x' * 65), True)
        self.assertEqual(tuple(recibo), montaje.CLAVES)
        self.assertEqual((recibo['requestId'], recibo['arranqueEnFrio'], recibo['estado']), (None, True, 'failed'))
        recibo.update(hijo={'log': [f'montar: {n} ' + 'y' * 290 for n in range(400)]},
                      fallos=['z' * 500] * 40, exportacion={'ultimoRegistro': 'w' * 9000})
        self.assertGreater(montaje.peso(recibo), 64 << 10)
        montaje.encajar(recibo)
        self.assertLess(montaje.peso(recibo), 64 << 10)
        self.assertTrue(recibo['recortado'])
        self.assertTrue(recibo['hijo']['log'][-1].startswith('montar: 399 '), 'quedan las líneas más nuevas')
        pequeno = montaje.nuevo(None, False)
        montaje.encajar(pequeno)
        self.assertFalse(pequeno['recortado'])


class Despacho(unittest.TestCase):
    def setUp(self):
        self.carpeta = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.carpeta, True)
        self.handler = cargar(self.carpeta, *simulado(os.path.join(self.carpeta, 'bin')))

    def test_el_handler_despacha_el_montaje_con_lo_suyo(self):
        evento = {'evento': 'montaje', 'dispatchId': 'x'}
        with mock.patch.dict(montaje._ARRANQUE, frio=True), contextlib.redirect_stdout(io.StringIO()), \
                mock.patch.object(self.handler.montaje, 'manejar', return_value={'ok': True}) as manejar:
            self.assertEqual(self.handler.manejar(evento, 'contexto'), {'ok': True})
            self.handler.manejar({'evento': 'ping', 'otro': 1}, None)  # un evento cualquiera gasta el «frío»
            self.handler.manejar(evento, None)
        (primero, contexto, h, frio), (_, _, _, despues) = [x.args for x in manejar.call_args_list]
        self.assertEqual((primero, contexto, frio, despues), (evento, 'contexto', True, False))
        for nombre in ('BINARIO', 'SHA256_BINARIO', 'TRABAJO', 'VISTA', 'huella', 'red', 'bloqueo', 'limpiar_tmp',
                       'borrar', 'bytes_en', 'leer', 'log_hijo', 'proyecto', 'entorno'):
            self.assertIs(getattr(h, nombre), getattr(self.handler, nombre), nombre)
        self.assertEqual(h.TRABAJO, os.path.join(self.carpeta, 'craft', 'work'), 'el de la copia, no /tmp/craft')
        self.assertIs(self.handler.tapar, tapa.tapar)
        self.assertEqual(json.loads(json.dumps(montaje.nuevo(None, False)))['evento'], 'montaje')


if __name__ == '__main__':
    unittest.main()
