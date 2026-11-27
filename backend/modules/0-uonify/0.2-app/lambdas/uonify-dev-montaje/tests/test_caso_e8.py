"""Pruebas de E8 en medida/caso.py (F2, I1b-1a): RECIBO y el resumen se escriben, provisionales, antes de lanzar el
criterio, y otra vez al acabar, para que un paso vencido no deje el artefacto sin recibo. Con el caso C0 de punta a
punta y los falsos de test_caso.py (sin AWS ni red), y un criterio falso que mira qué hay escrito cuando lo llaman:
- el provisional lleva el montaje, el MP4 bajado, ok false y el criterio «sin acabar», y ninguna URL;
- lo que el recibo ya lleva antes del criterio pasa por cubo.limpio también en el provisional: un aviso con una URL
  firmada del caso y otra http:// cualquiera sale tapado («***» y «<url>») en RECIBO y en el resumen;
- al acabar, el final sustituye al provisional en RECIBO y en el resumen (lo de antes en el resumen se queda);
- si el paso muere mientras corre el criterio, queda el provisional;
- si el provisional no se puede escribir, el criterio corre igual y el recibo lo avisa;
- (Decisión B) en R1 y R1n2, de punta a punta, el provisional (lo que ve el criterio al lanzarse) y el final llevan
  el prerregistro del modelo de color (prerregistroColor: los tripletes, la tolerancia, la regla, la parada y el
  convenio de casos.MODELO_COLOR), y nada más cambia; en C0, A1, A2 y K1, el recibo tiene las claves de 47a91fd;
- (I1b-2a) en R2c, igual, con el prerregistro de SEP-1 (prerregistroSeparabilidad: casos.SEPARABILIDAD['R2c'], con
  PRUEBA_PREVIA), el α (alfa: ALFA_18 y ALFA_MOTIVO) y el previo de las fuentes que preparar dejó en plan.json
  (separabilidadFuente); ningún otro caso los lleva;
- (#59) un caso puerta (K1) con el MP4 de más de MAX_BAJAR no se baja, su criterio no corre y el caso FALLA; en C0
  (dato), solo el aviso; y sin el MP4 en las subidas del recibo, K1 FALLA igual y C0 no cambia.
"""
import contextlib
import io
import json
import os
import pathlib
import shutil
import tempfile
import unittest
from unittest import mock

from test_caso import RUN, Base, LambdaMontaje, caso
from test_documento_a import PREVIO, vectores_falsos

import casos  # noqa: E402  (medida/ ya está en sys.path: test_caso)

PASA = {'caso': 'C0', 'veredicto': 'PASA', 'puerta': False, 'fallan': [], 'avisoEntrega': [], 'ci': [], 'datos': {},
        'esperado': {}}
# Las claves del recibo en 47a91fd, antes de la Decisión B: las mismas en C0, A1, A2, R1 y R1n2.
CLAVES = {'accion', 'avisos', 'caso', 'corte', 'criterio', 'descripcion', 'estado', 'fallos', 'invocacion', 'montaje',
          'mp4Runner', 'ok', 'pistas', 'prefijo', 'reciboCubo', 'report', 'reportCampos', 'subidaEntradas'}
PROVISIONAL, FINAL = CLAVES | {'provisional'}, CLAVES | {'cancelacion'}
CON_PRERREGISTRO = ('R1', 'R1n2')
SEPARABILIDAD = {'prerregistroSeparabilidad', 'alfa', 'separabilidadFuente'}  # I1b-2a: R2c


class Muerto(BaseException):
    """Lo que hace el runner al vencer el paso: el proceso muere sin pasar por ningún except Exception."""


class ReciboAntesDelCriterio(Base):
    def setUp(self):
        super().setUp()
        self.recibo_en = os.path.join(self.medida, 'medida', 'recibo.json')
        self.resumen_en = os.path.join(self.medida, 'resumen.md')
        self.addCleanup(caso.RESUMEN.clear)
        self.vistos = []

    def criterio(self, caso_, carpeta):
        """El criterio falso: anota RECIBO y el resumen tal como están cuando lo lanzan."""
        self.vistos.append((json.loads(pathlib.Path(self.recibo_en).read_text(encoding='utf-8')),
                            pathlib.Path(self.resumen_en).read_text(encoding='utf-8')))
        return PASA

    def correr(self, criterio, previo='', nombre='C0', carpeta=None):
        pathlib.Path(self.resumen_en).write_text(previo, encoding='utf-8')
        salida = io.StringIO()
        variables = {**RUN, 'RECIBO': self.recibo_en, 'GITHUB_STEP_SUMMARY': self.resumen_en}
        clientes = {'lam': LambdaMontaje(self), 's3': self.s3, 'logs': self.logs, 'marca': self.marca,
                    'criterio': criterio}
        with mock.patch.dict(os.environ, variables), contextlib.redirect_stdout(salida), \
                mock.patch.object(caso.signal, 'signal'), \
                mock.patch.object(caso.funcion, 'SHA256_BINARIO', self.handler.SHA256_BINARIO):
            codigo = caso.main(['caso.py', 'correr', nombre, carpeta or self.caso], clientes)
        return codigo, salida.getvalue()

    def carpeta_de(self, nombre):
        """La carpeta del caso: la de C0 (Base) o una nueva con los vectores falsos de test_documento_a y plan.json."""
        if nombre == 'C0':
            return self.caso
        carpeta = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, carpeta, True)
        vectores_falsos(carpeta, nombre)
        with contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(caso.main(['caso.py', 'preparar', nombre, carpeta]), 0)
        return carpeta

    def leer(self):
        return (json.loads(pathlib.Path(self.recibo_en).read_text(encoding='utf-8')),
                pathlib.Path(self.resumen_en).read_text(encoding='utf-8'))

    def sin_urls(self, *textos):
        for texto in textos:
            for prohibido in ('https://', 'http://', 'X-Amz-Signature=', 'X-Amz-Credential=',
                              *[x for e in self.s3.emitidas for x in e]):
                self.assertNotIn(prohibido, texto)

    def test_provisional_antes_y_final_despues(self):
        codigo, salida = self.correr(self.criterio, previo='### Herramienta de medida (caché en 1 s)\n')
        self.assertEqual(len(self.vistos), 1)
        provisional, resumen = self.vistos[0]
        self.assertEqual((provisional['provisional'], provisional['ok'], provisional['estado']), (True, False, 'completed'))
        self.assertEqual(provisional['criterio'], {'error': caso.EN_CURSO})
        self.assertTrue(provisional['mp4Runner']['bajado'] and provisional['mp4Runner']['sha256Igual'])
        self.assertTrue(provisional['montaje']['requestId'] and provisional['invocacion']['statusCode'] == 200)
        self.assertIn('- Criterio: no corrió (sin acabar: recibo provisional', resumen)
        self.assertTrue(resumen.startswith('### Herramienta de medida (caché en 1 s)\n### Caso C0'))
        final, resumen = self.leer()
        self.assertEqual((codigo, final, final['ok']), (0, json.loads(salida), True))
        self.assertNotIn('provisional', final)
        self.assertEqual(final['criterio']['veredicto'], 'PASA')
        self.assertEqual(resumen.count('### Caso C0'), 1, 'el final sustituye al provisional')
        self.assertTrue(resumen.startswith('### Herramienta de medida (caché en 1 s)\n### Caso C0'), 'lo de antes queda')
        self.assertNotIn('sin acabar', resumen)
        self.assertIn('**PASA**', resumen)
        self.sin_urls(json.dumps(provisional), self.vistos[0][1], salida, resumen)

    def test_lo_de_antes_del_criterio_va_limpio_al_provisional(self):
        real, limpio = caso.comprobar_mp4, 'un aviso con la URL *** y con <url>'

        def comprobar_mp4(*argumentos):  # el último paso antes del criterio; el recibo es su último argumento
            real(*argumentos)
            argumentos[-1]['avisos'].append(f'un aviso con la URL {self.s3.emitidas[0][0]} y con '
                                            'http://ejemplo.invalid/a?b=c')
        with mock.patch.object(caso, 'comprobar_mp4', comprobar_mp4):
            codigo, salida = self.correr(self.criterio)
        provisional, resumen = self.vistos[0]
        self.assertIn(limpio, provisional['avisos'], 'la URL firmada, tapada («***»); la otra, «<url>»')
        self.assertIn(f'- Aviso: {limpio}', resumen)
        self.sin_urls(json.dumps(provisional), resumen)
        final, resumen = self.leer()
        self.assertEqual((codigo, final['ok'], final['criterio']['veredicto'], final['avisos']),
                         (0, True, 'PASA', [limpio]))
        self.sin_urls(salida, json.dumps(final), resumen)

    def test_si_el_paso_muere_queda_el_provisional(self):
        def criterio(caso_, carpeta):
            self.criterio(caso_, carpeta)
            raise Muerto()
        with self.assertRaises(Muerto):
            self.correr(criterio)
        recibo, resumen = self.leer()
        self.assertEqual(recibo, self.vistos[0][0])
        self.assertEqual((recibo['provisional'], recibo['ok'], recibo['criterio']), (True, False, {'error': caso.EN_CURSO}))
        self.assertEqual(resumen, self.vistos[0][1])
        self.sin_urls(resumen, json.dumps(recibo))

    def test_sin_provisional_el_criterio_corre_igual(self):
        real = caso.publicar

        def publicar(recibo, provisional_=False):
            if provisional_:
                raise OSError('sin sitio en el disco')
            return real(recibo, provisional_)
        with mock.patch.object(caso, 'publicar', publicar):
            codigo, salida = self.correr(lambda caso_, carpeta: PASA)
        final = json.loads(salida)
        self.assertEqual((codigo, final['criterio']['veredicto']), (0, 'PASA'))
        self.assertIn('el recibo provisional no se escribió: OSError: sin sitio en el disco', final['avisos'])
        self.assertEqual(self.leer()[1].count('### Caso C0'), 1)

    def test_prerregistro_del_modelo_de_color_antes_del_criterio(self):
        """Decisión B: en R1 y R1n2, el prerregistro va en el provisional, antes de correr el criterio, y en el final;
        en C0, A1, A2 y K1 (que no lo lleva), nada cambia."""
        esperado = json.loads(json.dumps(casos.MODELO_COLOR['R1']))
        self.assertEqual(esperado['modelos']['BT.601'], [[10.0, -7.4], [-4.3, 0.8], [-11.5, 7.4]])
        for nombre in ('C0', 'A1', 'A2', 'R1', 'R1n2', 'K1', 'R2c'):
            with self.subTest(caso=nombre):
                codigo, salida = self.correr(self.criterio, nombre=nombre, carpeta=self.carpeta_de(nombre))
                (provisional, resumen), (final, _) = self.vistos[-1], self.leer()
                self.assertEqual((codigo, final, provisional['provisional'], provisional['caso']),
                                 (0, json.loads(salida), True, nombre))
                extra = ({'prerregistroColor'} if nombre in CON_PRERREGISTRO else set()) | (
                    SEPARABILIDAD if nombre == 'R2c' else set())
                self.assertEqual((set(provisional), set(final)), (PROVISIONAL | extra, FINAL | extra),
                                 'nada más cambia')
                if 'prerregistroColor' in extra:
                    self.assertEqual((provisional['prerregistroColor'], final['prerregistroColor']),
                                     (esperado, esperado))
                    self.assertIn('"prerregistroColor"', resumen, 'también en el resumen provisional')
                else:
                    self.assertNotIn('prerregistroColor', resumen)
                if nombre != 'R2c':
                    self.assertFalse(SEPARABILIDAD & set(final), 'solo en los casos de casos.SEPARABILIDAD')
                    continue
                sep = json.loads(json.dumps(casos.SEPARABILIDAD['R2c']))
                alfa = {'valor': 0.8, 'motivo': casos.ALFA_MOTIVO}
                for r in (provisional, final):
                    self.assertEqual((r['prerregistroSeparabilidad'], r['alfa'], r['separabilidadFuente']),
                                     (sep, alfa, PREVIO), 'desde que se crea: en el provisional y en el final')
                self.assertEqual(sep['siguiente'], casos.PRUEBA_PREVIA)
                for clave in ('"prerregistroSeparabilidad"', '"alfa"', '"separabilidadFuente"'):
                    self.assertIn(clave, resumen, 'también en el resumen provisional')

    def test_sin_criterio_no_hay_provisional(self):
        llamadas = []
        real = caso.publicar
        with mock.patch.object(caso, 'publicar', lambda r, p=False: (llamadas.append(p), real(r, p))[1]):
            codigo, _ = self.correr(None)
        self.assertEqual((codigo, llamadas), (0, [False]), 'como en I4: solo el final')

    def test_un_caso_puerta_sin_el_mp4_bajado_falla(self):
        """(#59) K1 es puerta y su FSIZE (832 MiB) pasa de MAX_BAJAR: con un MP4 de MAX_BAJAR justo, se baja y el
        criterio corre; con un byte más, no se baja, el criterio no corre y el caso FALLA (antes salía ok y con 0).
        En C0, que es un dato, solo queda el aviso de siempre."""
        for nombre, bytes_, salida_, llamado in (('K1', caso.MAX_BAJAR, 0, ['K1']), ('K1', caso.MAX_BAJAR + 1, 1, []),
                                                 ('C0', caso.MAX_BAJAR + 1, 0, [])):
            with self.subTest(caso=nombre, bytes_=bytes_):
                llamados, fallo = [], (f'el criterio no corrió: el MP4 pasa de 512 MiB y no se baja (en {nombre} el '
                                       'criterio es puerta)')
                self.s3.tamanos[f'ejecuciones/77-1/{nombre}/salidas/final.mp4'] = bytes_
                codigo, salida = self.correr(lambda c_, d: (llamados.append(c_), {**PASA, 'caso': c_})[1],
                                             nombre=nombre, carpeta=self.carpeta_de(nombre))
                final, resumen = self.leer()
                self.assertEqual((codigo, final, llamados), (salida_, json.loads(salida), llamado))
                self.assertEqual(final['mp4Runner']['bajado'], bytes_ <= caso.MAX_BAJAR)
                if salida_:
                    self.assertEqual((final['ok'], final['fallos'], 'criterio' in final), (False, [fallo], False))
                    self.assertIn(fallo, resumen)
                else:
                    self.assertEqual((final['ok'], final['fallos']), (True, []))
                if bytes_ > caso.MAX_BAJAR:
                    self.assertIn('el MP4 pasa de 512 MiB: no se baja; queda el mp4_check estructural de la Lambda',
                                  final['avisos'])

    def test_un_caso_puerta_sin_el_mp4_en_el_recibo_falla(self):
        """(#59) Si el recibo de la Lambda acaba en completed sin el MP4 en sus subidas, comprobar_mp4 vuelve sin
        bajarlo: en K1, que es puerta, el criterio no corre y el caso FALLA; en C0, nada cambia."""
        real = caso.comprobar_mp4

        def sin_mp4(c, plan, base, montaje, carpeta, recibo):
            (montaje.get('subidas') or {}).pop('mp4', None)
            return real(c, plan, base, montaje, carpeta, recibo)
        for nombre, salida_ in (('K1', 1), ('C0', 0)):
            with self.subTest(caso=nombre):
                llamados = []
                with mock.patch.object(caso, 'comprobar_mp4', sin_mp4):
                    codigo, salida = self.correr(lambda c_, d: (llamados.append(c_), {**PASA, 'caso': c_})[1],
                                                 nombre=nombre, carpeta=self.carpeta_de(nombre))
                final = json.loads(salida)
                self.assertEqual((codigo, llamados, 'mp4Runner' in final), (salida_, [], False))
                self.assertEqual(final['fallos'], [f'el criterio no corrió: el MP4 no se bajó (en {nombre} el criterio '
                                                   'es puerta)'] if salida_ else [])


if __name__ == '__main__':
    unittest.main()
