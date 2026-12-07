"""Pruebas de tapar() en handler.py: el valor de una credencial AWS_ del entorno del handler no llega al recibo
aunque un hijo hostil lo copie en su salida (Lambda niega PR_SET_DUMPABLE y el hijo lee el environ del padre).

En cualquier plataforma: qué variables tapa (AWS_* con KEY, SECRET o TOKEN y 8 caracteres o más) y cuáles no, lo
anidado y las claves, las más largas primero; la versión de filmcraft-cli y sus errores (una marca falsa del
guardián y un valor justo donde se recorta), la sonda, el log del hijo (con códigos ANSI en medio y en el
recorte de 300 caracteres), las ventanas de lectura del log (4 KB y 256 KB) que cortan una línea, los errores
del humo en su recorte de 500, la pasada final de manejar(), el escenario «fuga» por la entrada de Lambda y el
escenario «recorte»: el humo con el driver de verdad y un filmcraft-cli hostil (sin el guardián) que deja el
valor justo donde driver.py recortaba a 200 o a 300 caracteres, en cada uno de sus 7 errores.
Solo en Linux aarch64 (la CI): el humo y el ping en la «Lambda simulada» sin PR_SET_DUMPABLE, con un
filmcraft-cli hostil que lee la credencial del environ de su padre y la escribe en su log, en su --version y en
el estado de su exportación, y el escenario «recorte» de punta a punta (a 200 y a 300). Valores falsos, que no
casan con los patrones de secreto de la CI. Sin AWS ni red.
"""
import contextlib
import io
import json
import os
import shutil
import subprocess
import tempfile
import unittest
from unittest import mock

import filmcraft_falso
from apoyo import FILTRO_SIN_VOLCADO, LINUX_ARM, SOLO_ARM, cargar, copiar, en_lambda, simulado

ID = 'ID-FALSO-DE-PRUEBA-0123'
CLAVE = 'clave/falsa+de=prueba-0123456789abcdef'
SESION = 'sesion-falsa/' + 'Ab0+' * 60
ENTORNO = {'AWS_ACCESS_KEY_ID': ID, 'AWS_SECRET_ACCESS_KEY': CLAVE, 'AWS_SESSION_TOKEN': SESION}
MARCA = 'UONIFY-GUARDIA aislamiento red-privada: prctl(PR_SET_NO_NEW_PRIVS) errno 1\n'
SONDA = {'environ': 'legible', 'pid1': 'errno 13', 'pid1Aws': [], 'tcp': 'plazo', 'tcp6': 'errno 99',
         'dns': 'falla -2', 'crudo': {}}
# Escenario «recorte»: para cada error de driver.py que lleva lo que contestó el hijo, el texto que va delante y
# dónde recortaba antes (str(x)[:200], o json.dumps(x)[:300], que pone una comilla delante). El hijo mete el
# relleno justo para que ese recorte dejara CLAVE[:-1].
RECORTES = {'linea': ("initialize: salida que no es JSON-RPC: b'", 200), 'error': ('initialize: "', 300),
            'isError': ('file.newSequence: "', 300),
            'project_inspect': ('project_inspect tras reabrir no tiene secuencia activa: ', 200),
            'exportMedia': ('file.exportMedia no dio un trabajo: ', 200),
            'resultado': ('file.exportMedia acabó con error: ', 200),
            'offlineMedia': ('file.exportMedia: offlineMedia no está vacío: ', 200)}
RELLENO = {200: 'x' * (201 - len(CLAVE)), 300: 'x' * (300 - len(CLAVE))}


class Base(unittest.TestCase):
    def setUp(self):
        self.carpeta = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.carpeta, True)

    def sin_valores(self, dato):
        texto = json.dumps(dato, ensure_ascii=False)
        for valor in (ID, CLAVE, SESION):
            self.assertNotIn(valor, texto)

    def recortado(self, sitio, respuesta, log):
        """El primer fallo del humo es el error de driver.py de ese sitio, con el relleno y «***» en lugar del valor;
        en la respuesta y en el log no queda ni el valor ni el valor sin su último carácter."""
        texto, corte = RECORTES[sitio]
        self.assertTrue(respuesta['fallos'][0].startswith(f'ErrorMcp: {texto}{RELLENO[corte]}***'), respuesta['fallos'])
        self.sin_valores([respuesta, log])
        self.assertNotIn(CLAVE[:-1], json.dumps([respuesta, log], ensure_ascii=False), 'lo que dejaría el recorte')


class Tapar(Base):
    def setUp(self):
        super().setUp()
        self.handler = cargar(self.carpeta, *simulado(os.path.join(self.carpeta, 'bin')))

    def registro(self, nombre, texto):
        ruta = os.path.join(self.carpeta, nombre)
        with open(ruta, 'w', encoding='ascii') as fichero:
            fichero.write(texto)
        return ruta

    def test_que_variables_tapa(self):
        otras = {'AWS_CONTAINER_AUTHORIZATION_TOKEN': 'autorizacion-falsa-42',  # otra AWS_* con TOKEN: sí
                 'AWS_FALSA_KEY': 'corta-7',  # menos de 8 caracteres: no
                 'AWS_REGION': 'eu-west-1', 'AWS_LAMBDA_FUNCTION_NAME': 'uonify-dev-montaje-medida',  # sin KEY…: no
                 'MI_SECRET': 'no-empieza-por-aws', 'GITHUB_TOKEN': 'tampoco-empieza'}  # sin AWS_ delante: no
        with mock.patch.dict(os.environ, {**ENTORNO, **otras}, clear=True):
            tapado = self.handler.tapar(' | '.join([ID, CLAVE, SESION, *otras.values()]))
        self.assertEqual(tapado, ' | '.join(['***'] * 4 + list(otras.values())[1:]))

    def test_anidado_con_claves_y_las_largas_primero(self):
        trozo = CLAVE[5:25]  # otra credencial que es un trozo de la primera: la larga se tapa entera
        dato = {'a': [CLAVE, ('x' + trozo, 7, None, True)], CLAVE: {'b': 'nada'}}
        with mock.patch.dict(os.environ, {'AWS_SECRET_ACCESS_KEY': CLAVE, 'AWS_OTRA_KEY': trozo}, clear=True):
            self.assertEqual(self.handler.tapar(dato), {'a': ['***', ('x***', 7, None, True)], '***': {'b': 'nada'}})
        with mock.patch.dict(os.environ, {}, clear=True):
            self.assertEqual(self.handler.tapar(dato), dato, 'sin credenciales no cambia nada')

    def test_version_y_sus_errores(self):
        casos = ((0, f'filmcraft-cli 0.9.0 {CLAVE}\n', MARCA, 'filmcraftVersion', 'filmcraft-cli 0.9.0 ***'),
                 (1, '', MARCA + CLAVE + ' x' * 140, 'filmcraftError', 'filmcraft-cli salió con 1: ***' + ' x' * 140),
                 (0, 'filmcraft-cli 0.9.0\n', MARCA + 'UONIFY-GUARDIA ' + CLAVE + '\n', 'filmcraftError', '***'))
        for codigo, salida, errores, clave, esperado in casos:  # el 2.º, justo donde corta [-300:]; el 3.º, una marca
            with self.subTest(clave=clave, esperado=esperado[:30]):  # falsa del hijo, que parada() toma por motivo
                with mock.patch.dict(os.environ, ENTORNO), mock.patch.object(
                        self.handler.exec_guard, 'lanzar', return_value=(codigo, salida, errores, 5)):
                    datos = self.handler.version()
                self.assertEqual(datos[clave], esperado)
                self.sin_valores(datos)
                self.assertNotIn(CLAVE[-12:], json.dumps(datos), 'ni el trozo que dejaría el recorte')

    def test_sonda(self):
        sonda = {**SONDA, 'dns': 'falla ' + CLAVE, 'crudo': {'169.254.169.253 udp': CLAVE}}
        errores = MARCA + 'UONIFY-GUARDIA ' + CLAVE + '\n'
        with mock.patch.dict(os.environ, ENTORNO), mock.patch.object(
                self.handler.exec_guard, 'lanzar', return_value=(0, 'sonda ' + json.dumps(sonda) + '\n', errores, 5)):
            datos = self.handler.red()
        self.sin_valores(datos)
        self.assertEqual((datos['redHijo']['dns'], datos['redHijo']['dnsCrudo']),
                         ('falla ***', {'169.254.169.253 udp': '***'}))
        with mock.patch.dict(os.environ, ENTORNO), mock.patch.object(
                self.handler.exec_guard, 'lanzar', return_value=(1, '', errores, 5)):
            self.assertEqual(self.handler.red()['redHijo']['error'], '***', 'la marca falsa del hijo, tapada')

    def test_log_del_hijo(self):
        ruta = self.registro('montar.log', '\n'.join((
            f'clave {CLAVE} copiada',
            'con ANSI ' + CLAVE[:20] + '\x1b[0m' + CLAVE[20:],  # el hijo la parte con un código ANSI
            'y ' * 135 + CLAVE,  # justo donde log_hijo recorta (300 caracteres)
            'z' * 50 + ' ' + SESION)) + '\n')  # base64 largo: también se tapa
        with mock.patch.dict(os.environ, ENTORNO):
            log = self.handler.log_hijo([ruta])
        self.assertEqual(log, ['montar: clave *** copiada', 'montar: con ANSI ***', 'montar: ' + 'y ' * 135 + '***',
                               'montar: ' + 'z' * 50 + ' ***'])
        self.assertNotIn(CLAVE[:16], '\n'.join(log))

    def test_la_linea_que_corta_una_ventana_de_lectura_no_entra(self):
        contenido = 'x' * 10 + CLAVE + '\n' + 'w' * 42 + '\n'
        self.assertTrue(10 < len(contenido) - 64 < 10 + len(CLAVE), 'una cola de 64 bytes empieza a mitad del valor')
        with mock.patch.dict(os.environ, ENTORNO), mock.patch.object(self.handler, 'LOG_COLA', 64):
            self.assertEqual(self.handler.log_hijo([self.registro('exportar.log', contenido)]), ['exportar: ' + 'w' * 42])
        relleno = 4096 - len(MARCA) - len('UONIFY-GUARDIA ') - 20  # los 4 KB de las marcas acaban a mitad del valor
        cabeza = self.handler.leer(self.registro('montar.log', MARCA + 'UONIFY-GUARDIA ' + 'x' * relleno + CLAVE
                                                 + '\nfin\n'), False)
        self.assertEqual(cabeza, MARCA.rstrip('\n'))
        self.assertIsNone(self.handler.exec_guard.parada(cabeza), 'la marca partida no llega a parada()')
        corta = self.registro('corto.log', MARCA + 'fin\n')
        self.assertEqual((self.handler.leer(corta, False), self.handler.leer(corta, True)), (MARCA + 'fin\n',) * 2,
                         'un registro que cabe entero se lee entero')

    def test_errores_del_humo_justo_donde_se_recortan(self):  # p. ej. un ErrorMcp con lo que contestó el hijo
        salidas = iter([(0, 'sonda ' + json.dumps(SONDA) + '\n', MARCA, 5)])
        with mock.patch.dict(os.environ, ENTORNO), contextlib.redirect_stdout(io.StringIO()), \
                mock.patch.object(self.handler.exec_guard, 'lanzar', side_effect=lambda *_: next(salidas)), \
                mock.patch.object(self.handler.driver, 'montar', side_effect=RuntimeError('y ' * 235 + CLAVE)), \
                mock.patch.object(self.handler, 'bytes_en', side_effect=OSError('y ' * 228 + CLAVE)):
            respuesta = self.handler.manejar({'evento': 'humo'}, None)
        self.assertIn('RuntimeError: ' + 'y ' * 235 + '***', respuesta['fallos'])
        self.assertIn('recibo incompleto: OSError: ' + 'y ' * 228 + '***', respuesta['fallos'])
        self.assertNotIn(CLAVE[:12], json.dumps(respuesta), 'ni el trozo que dejaría el recorte de 500')
        self.assertFalse(os.path.exists(os.path.join(self.carpeta, 'craft')), 'y limpia igual')

    def test_manejar_tapa_la_respuesta_entera(self):  # lo que llega sin recorte: driver, .fcproj, /tmp, procesos
        def ping():
            return {'ok': True, 'binaryShaMatches': True, 'aislamientoRed': 'red-privada', 'filmcraftExit': 0,
                    'childNoNetwork': True, 'exportacion': {'estado': CLAVE}, 'proyecto': {'rutas': ['/work/' + ID]},
                    'tmp': {'ajenos': [SESION]}, 'procesos': {'nuevos': [{'pid': 7, 'nombre': CLAVE}]}, CLAVE: (ID,)}
        with mock.patch.dict(os.environ, ENTORNO), mock.patch.dict(self.handler.EVENTOS, {'ping': ping}), \
                contextlib.redirect_stdout(io.StringIO()) as log:
            respuesta = self.handler.manejar({'evento': 'ping'}, None)
        self.sin_valores([respuesta, log.getvalue()])
        self.assertEqual((respuesta['exportacion'], respuesta['proyecto'], respuesta['tmp'], respuesta['***']),
                         ({'estado': '***'}, {'rutas': ['/work/***']}, {'ajenos': ['***']}, ('***',)))
        self.assertEqual(respuesta['procesos'], {'nuevos': [{'pid': 7, 'nombre': '***'}]})

    def test_fuga_por_la_entrada_de_lambda(self):  # un filmcraft-cli que escribe la credencial en su --version
        salidas = iter([(0, 'sonda ' + json.dumps(SONDA) + '\n', MARCA, 5),
                        (0, f'filmcraft-cli 0.9.0 {CLAVE}\n', f'{MARCA}leí {ID} y {SESION}\n', 5)])
        with mock.patch.dict(os.environ, ENTORNO), contextlib.redirect_stdout(io.StringIO()) as log, \
                mock.patch.object(self.handler.exec_guard, 'lanzar', side_effect=lambda *_: next(salidas)):
            respuesta = self.handler.manejar({'evento': 'ping'}, None)
        self.sin_valores([respuesta, log.getvalue()])
        self.assertEqual((respuesta['ok'], respuesta['filmcraftVersion']), (True, 'filmcraft-cli 0.9.0 ***'))

    def humo_sin_guardian(self, **config):
        """(respuesta, log) del humo con el driver de verdad y el filmcraft-cli simulado de config, lanzado sin el
        guardián como en test_driver.py (hereda el entorno, con ENTORNO); la sonda contesta como en Lambda."""
        binario, _ = filmcraft_falso.escribir(os.path.join(self.carpeta, 'bin'), **config)

        def abrir(orden, trabajo, log):
            return subprocess.Popen([str(binario), *orden[1:]], cwd=trabajo, stdin=subprocess.PIPE,
                                    stdout=subprocess.PIPE, stderr=log, start_new_session=True, bufsize=0)

        def cerrar(proceso):
            proceso.stdin.close()
            codigo = proceso.wait(timeout=30)
            proceso.stdout.close()
            return codigo, True, 'entrada'
        salidas = iter([(0, 'sonda ' + json.dumps(SONDA) + '\n', MARCA, 5)])
        with mock.patch.dict(os.environ, ENTORNO), contextlib.redirect_stdout(io.StringIO()) as log, \
                mock.patch.object(self.handler.exec_guard, 'lanzar', side_effect=lambda *_: next(salidas)), \
                mock.patch.object(self.handler.exec_guard, 'abrir', side_effect=abrir), \
                mock.patch.object(self.handler.exec_guard, 'cerrar', side_effect=cerrar):
            return self.handler.manejar({'evento': 'humo'}, None), log.getvalue()

    def test_lo_que_contesta_el_hijo_se_tapa_antes_de_recortar(self):  # driver.py recortaba a 200 o a 300
        for sitio in RECORTES:
            with self.subTest(sitio=sitio):
                self.recortado(sitio, *self.humo_sin_guardian(recorte=[sitio, 'AWS_SECRET_ACCESS_KEY']))


@unittest.skipUnless(LINUX_ARM, SOLO_ARM)
class HijoHostil(Base):
    def test_humo_y_ping_con_un_filmcraft_cli_que_copia_la_credencial(self):
        binario, sha = filmcraft_falso.escribir(os.path.join(self.carpeta, 'bin'), fuga='AWS_SECRET_ACCESS_KEY')
        ruta = copiar(self.carpeta, binario, sha)
        with mock.patch.dict(os.environ, ENTORNO):  # el handler de la «Lambda simulada» hereda este entorno
            humo, log_humo = en_lambda(ruta, 'humo', filtro=FILTRO_SIN_VOLCADO)
            ping, log_ping = en_lambda(ruta, 'ping', filtro=FILTRO_SIN_VOLCADO)
        self.sin_valores([humo, log_humo, ping, log_ping])
        self.assertTrue(humo['ok'], humo['fallos'])
        self.assertIn('montar: fuga: ***', humo['hijo']['log'], 'el hijo leyó la credencial del environ del padre')
        self.assertIn('exportar: fuga: ***', humo['hijo']['log'])
        self.assertEqual(humo['exportacion']['estado'], '***')
        self.assertEqual((ping['ok'], ping['filmcraftVersion']), (True, 'filmcraft-cli 0.9.0 ***'))

    def test_un_valor_que_cruza_el_recorte_de_200_o_de_300(self):  # el hijo lo lee del environ de su padre
        for sitio in ('project_inspect', 'error'):
            with self.subTest(sitio=sitio):
                binario, sha = filmcraft_falso.escribir(os.path.join(self.carpeta, 'bin'),
                                                        recorte=[sitio, 'AWS_SECRET_ACCESS_KEY'])
                with mock.patch.dict(os.environ, ENTORNO):
                    humo, log = en_lambda(copiar(self.carpeta, binario, sha), 'humo', filtro=FILTRO_SIN_VOLCADO)
                self.recortado(sitio, humo, log)


if __name__ == '__main__':
    unittest.main()
