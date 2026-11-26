"""Pruebas de la revisión de I1a (F2) sobre medida/criterio.py y medida/sondas.py, sin ffmpeg: los MP4 malos que
la revisión vio pasar en A2, cada uno con su arreglo. Todas fallan sin él.
- AU-4 sobre el PCM puesto en su sitio por el pts (sondas.pcm con aresample): un audio que llega tarde solo por sus
  marcas de tiempo (un edit list vacío) también se ve.
- AU-4 con 1 fotograma y 2 ms como mucho (antes, 10 ms): 46 ms falla y 38 ms pasa; la deriva va a los datos.
- AU-7: ni huecos ni ráfagas en los cortes (la envolvente de 2 ms a ±25 ms), como pide F2-4 («sin clics»).
- CI-7 mira también cada fotograma (blackframe): blackdetect no ve un negro en el último.
La autoprueba (medida/autoprueba.py) hace los mismos defectos con ffmpeg de verdad, en la herramienta.
"""
import array
import os
import pathlib
import struct
import sys
import tempfile
import unittest
from unittest import mock

from apoyo import AQUI

if str(AQUI / 'medida') not in sys.path:
    sys.path.insert(0, str(AQUI / 'medida'))
import casos  # noqa: E402
import criterio  # noqa: E402
import sondas  # noqa: E402
from test_criterio import SondasFalsas, buenas, fallan, probe, tono  # noqa: E402

BLACKFRAME = ('[Parsed_blackframe_0 @ 0x1] frame:575 pblack:100 pts:294400 t:23.958333 type:P last_keyframe:528\n'
              '[Parsed_blackframe_0 @ 0x1] frame:576 pblack:99 pts:294912 t:24.000000 type:P last_keyframe:528\n')


def capturar(salida, codigo=0):
    """Un sondas.correr falso: apunta cada argv y devuelve (codigo, salida, errores)."""
    vistos = []

    def correr(argv, binario=False, plazo=None):
        vistos.append(argv)
        return (codigo, salida, '') if binario else (codigo, '', salida)
    return vistos, correr


def medir(sondas_falsas):
    with tempfile.TemporaryDirectory() as carpeta:
        mp4 = os.path.join(carpeta, 'final.mp4')
        pathlib.Path(mp4).write_bytes(b'mp4')
        fuentes = [os.path.join(carpeta, f'clip{n}.mp4') for n in (1, 2, 3)]
        for fuente in fuentes:
            pathlib.Path(fuente).write_bytes(fuente.encode())
        criterio.CENTROIDES.clear()
        return criterio.medir('A2', mp4, fuentes, carpeta, sondas_falsas)


class SondasConHueco(SondasFalsas):
    """Un montaje de A2 que no quita el priming del AAC: 1024 muestras de silencio al empezar los clips 2 y 3 (y su
    audio, 21 ms tarde y cortado a 8 s)."""

    def __init__(self, hueco=1024, rafaga=False):
        super().__init__()
        sonido = tono(440, -18.0, 8)
        for clip in casos.CLIPS_3X8[1:]:
            resto = tono(clip['hz'], clip['dbfs'], 8)[:384000 - hueco]
            if rafaga:  # +20 dB en sus 2 primeros ms
                resto = array.array('h', (v * 10 for v in resto[:96])) + resto[96:]
            sonido += array.array('h', [0] * hueco) + resto
        self.sonido = sonido


class PcmPorPts(unittest.TestCase):
    def test_el_pcm_pone_cada_muestra_en_su_sitio_por_el_pts(self):
        vistos, falso = capturar(struct.pack('<4h', 1, -1, 2, -2))
        with mock.patch.object(sondas, 'correr', falso):
            izquierda, derecha = sondas.pcm('x.mp4')
        argv = vistos[0]
        self.assertEqual(argv[argv.index('-af') + 1], 'aresample=async=1:min_hard_comp=1000:first_pts=0',
                         'rellena el principio y los saltos de marcas con silencio y quita lo que va antes del 0')
        self.assertLess(argv.index('-af'), argv.index('-ac'))
        self.assertEqual(argv[argv.index('-map') + 1], '0:a:0')
        self.assertEqual((list(izquierda), list(derecha)), ([1, 2], [-1, -2]))
        vistos, falso = capturar(b'', codigo=1)
        with mock.patch.object(sondas, 'correr', falso):
            self.assertIsNone(sondas.pcm('x.mp4'))


class Sincronia(unittest.TestCase):
    def test_un_fotograma_y_2_ms_como_mucho(self):
        for desfase, pasa in ((0.046, False), (0.038, True), (0.048, False), (-0.046, False), (-0.038, True),
                              (1 / 24 + 0.0019, True), (1 / 24 + 0.0021, False)):
            for corte in (0, 1):
                m = buenas('A2')
                m['audio']['cortes'][corte] += desfase
                self.assertEqual(fallan('A2', m), [] if pasa else ['AU-4'], (desfase, corte))

    def test_la_deriva_va_a_los_datos(self):
        m = buenas('A2')
        m['audio']['cortes'] = [8.024, 16.048]  # 0,3 %: 24 ms en el corte 1 y 48 en el 2
        v = criterio.veredicto('A2', m)
        self.assertEqual(v['fallan'], ['AU-4'], 'el corte 2 ya se pasa de 1 fotograma y 2 ms')
        self.assertEqual(v['datos']['derivaAV'], {'ppm': 3000, 'finMs': 72.0}, 'a ese ritmo, 72 ms al final')
        self.assertEqual(criterio.veredicto('A2', buenas('A2'))['datos']['derivaAV'], {'ppm': 0, 'finMs': 0.0})
        m['audio']['cortes'] = [None, 16.048]
        self.assertIsNone(criterio.veredicto('A2', m)['datos']['derivaAV'], 'con un solo corte medido no hay deriva')
        self.assertIsNone(criterio.veredicto('C0', buenas('C0'))['datos']['derivaAV'])


class Envolvente(unittest.TestCase):
    def test_un_corte_limpio_un_hueco_y_una_rafaga(self):
        limpio = tono(440, -18.0, 1.0) + tono(660, -24.0, 1.0)  # ciclos enteros: un corte limpio en 1,0 s
        minimo, maximo = criterio.envolvente(limpio, 0.975, 1.025)
        self.assertGreater(minimo, casos.eficaz(-24.0) - 1.5)
        self.assertLess(maximo, casos.eficaz(-18.0) + 1.5)
        hueco = limpio[:48000] + array.array('h', [0] * 1008) + limpio[49008:]  # 21 ms de silencio
        self.assertEqual(criterio.envolvente(hueco, 0.975, 1.025)[0], float('-inf'))
        rafaga = limpio[:48000] + array.array('h', (v * 10 for v in limpio[48000:48096])) + limpio[48096:]
        self.assertGreater(criterio.envolvente(rafaga, 0.975, 1.025)[1], casos.eficaz(-18.0) + 3, '+20 dB en 2 ms')
        self.assertIsNone(criterio.envolvente(limpio, 1.98, 2.03), 'se sale del audio')
        self.assertIsNone(criterio.envolvente(limpio, -0.01, 0.02))

    def test_au7_con_un_hueco_o_una_rafaga_y_sus_bordes(self):
        e = buenas('A2')['audio']['envolventes']
        piso, techo = min(e[0]['esperado']) - 10, max(e[1]['esperado']) + 3
        for (k, canal, cual), valor, pasa in (((0, 'L', 0), float('-inf'), False), ((1, 'R', 1), -10.0, False),
                                              ((0, 'R', 0), piso, True), ((0, 'R', 0), piso - 0.01, False),
                                              ((1, 'L', 1), techo, True), ((1, 'L', 1), techo + 0.01, False)):
            m = buenas('A2')
            m['audio']['envolventes'][k][canal][cual] = valor  # [mínimo, máximo] del canal en el corte k
            self.assertEqual(fallan('A2', m), [] if pasa else ['AU-7'], (k, canal, cual, valor))
        for cambiar in (lambda m: m['audio']['envolventes'][0].update(L=None),  # el tramo se sale del audio
                        lambda m: m['audio']['envolventes'].pop(),  # falta un corte
                        lambda m: m['audio'].pop('envolventes')):
            m = buenas('A2')
            cambiar(m)
            self.assertEqual(fallan('A2', m), ['AU-7'])
        for caso, motivo in (('A1', 'el caso no lleva tonos'), ('C0', 'sin cortes')):
            au7 = next(x for x in criterio.veredicto(caso, buenas(caso))['ci'] if x['id'] == 'AU-7')
            self.assertEqual((au7['estado'], au7['motivo']), ('NO_APLICA', motivo))

    def test_medir_ve_el_hueco_del_priming_y_la_rafaga_en_el_corte(self):
        for sondas_falsas, motivo in ((SondasConHueco(), 'hueco del priming'),
                                      (SondasConHueco(hueco=0, rafaga=True), 'ráfaga de +20 dB')):
            m = medir(sondas_falsas)
            v = criterio.veredicto('A2', m)
            self.assertEqual(v['fallan'], ['AU-7'], motivo)
            au4 = next(x for x in v['ci'] if x['id'] == 'AU-4')
            self.assertTrue(all(abs(d) < 0.01 for d in au4['medido']), (motivo, au4['medido']))
            for x, (_, primero) in zip(m['audio']['envolventes'], casos.cortes('A2')):
                self.assertLessEqual(x['desde'], primero / 24 - 0.025, 'desde 25 ms antes del corte')
                self.assertGreaterEqual(x['hasta'], primero / 24 + 0.025)
        self.assertEqual(criterio.veredicto('A2', medir(SondasConHueco(hueco=0)))['fallan'], [], 'sin hueco pasa')

    def test_un_hueco_en_un_solo_canal(self):
        class SoloDerecha(SondasFalsas):
            def pcm(self, mp4):
                return SondasFalsas().sonido, SondasConHueco().sonido
        m = medir(SoloDerecha())
        self.assertEqual(criterio.veredicto('A2', m)['fallan'], ['AU-7'])
        self.assertEqual([x['R'][0] for x in m['audio']['envolventes']], [float('-inf')] * 2)
        self.assertTrue(all(x['L'][0] > -40 for x in m['audio']['envolventes']), 'el izquierdo, limpio')

    def test_la_ventana_va_de_un_corte_al_otro(self):
        senal = tono(440, -18.0, 9)
        pareja = casos.tramos_de_audio('A2')[:2]
        for corte, desde, hasta in ((8.04, 7.975, 8.065), (7.96, 7.935, 8.025), (None, 7.975, 8.025)):
            x = criterio.junto_al_corte(senal, senal, corte, 8.0, pareja)  # corte del audio y el previsto del vídeo
            self.assertEqual((x['desde'], x['hasta']), (desde, hasta), corte)
            self.assertEqual(x['esperado'], [-21.01, -27.01])


class NegroAlFinal(unittest.TestCase):
    def test_blackframe_en_cada_fotograma_con_el_umbral_de_blackdetect(self):
        self.assertEqual(sondas.leer_cuadros_negros(BLACKFRAME), [575, 576])
        self.assertEqual(sondas.leer_cuadros_negros('frame:3 pblack:12 type:I last_keyframe:0\n'), [3])
        self.assertEqual(sondas.leer_cuadros_negros(''), [])
        vistos, falso = capturar(BLACKFRAME)
        with mock.patch.object(sondas, 'correr', falso):
            self.assertEqual(sondas.cuadros_negros('x.mp4'), [575, 576])
        argv = vistos[0]
        self.assertEqual(argv[argv.index('-vf') + 1], 'blackframe=amount=98:threshold=38')
        self.assertEqual(argv[argv.index('-map') + 1], '0:v:0')
        vistos, falso = capturar('', codigo=1)
        with mock.patch.object(sondas, 'correr', falso):
            self.assertIsNone(sondas.cuadros_negros('x.mp4'))

    def test_ci7_ve_el_negro_del_ultimo_fotograma(self):
        m = buenas('A2')
        m['cuadrosNegros'] = [575]  # blackdetect no lo ve: el tramo dura 0 s
        v = criterio.veredicto('A2', m)
        self.assertEqual(v['fallan'], ['CI-7'])
        ci7 = next(x for x in v['ci'] if x['id'] == 'CI-7')
        self.assertEqual(ci7['medido'], {'blackdetect': [], 'cuadrosNegros': [575]})
        m = buenas('A2')
        m['probe'] = probe(577, '24.041667')  # 577 fotogramas (CI-4 los admite) con el último negro
        m['cuadrosNegros'] = [576]
        self.assertEqual(fallan('A2', m), ['CI-7'])
        m['cuadrosNegros'] = None
        ci7 = next(x for x in criterio.veredicto('A2', m)['ci'] if x['id'] == 'CI-7')
        self.assertEqual((ci7['estado'], ci7['motivo']), ('FALLA', 'blackdetect o blackframe no corrió'))

    def test_medir_pasa_cada_fotograma_por_blackframe(self):
        class ConNegroAlFinal(SondasFalsas):
            def cuadros_negros(self, mp4):
                return [575]
        self.assertEqual(criterio.veredicto('A2', medir(ConNegroAlFinal()))['fallan'], ['CI-7'])


if __name__ == '__main__':
    unittest.main()
