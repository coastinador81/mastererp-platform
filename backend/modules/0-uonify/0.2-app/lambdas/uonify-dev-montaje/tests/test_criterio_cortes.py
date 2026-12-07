"""Pruebas de la revisión de I1a (F2) sobre medida/criterio.py, medida/audio.py y medida/sondas.py, sin ffmpeg: los
MP4 malos que la revisión vio pasar en A2, cada uno con su arreglo. Todas fallan sin él.
- AU-4 sobre el PCM puesto en su sitio por el pts (sondas.pcm con aresample): un audio que llega tarde solo por sus
  marcas de tiempo (un edit list vacío) también se ve.
- AU-4 con 1 fotograma y 2 ms como mucho (antes, 10 ms): 46 ms falla y 38 ms pasa. Desde I1a-bis, la deriva es
  puerta (AU-9): un desfase constante de más de 1 fotograma falla también ahí (ronda 3: 1 fotograma exacto, sin los
  2 ms de AU-4, así que entre 41,7 y 43,7 ms falla solo AU-9); un desfase distinto en cada corte, no (ronda 2: la
  deriva sale del ritmo de cada clip, no de la recta de los cortes).
- AU-7: ni huecos ni ráfagas en los cortes (los niveles de 2 ms a ±25 ms), como pide F2-4 («sin clics»); sus
  bordes son escalones, así que también falla AU-8. El suelo solo se suspende en un valle único, monótono y cerrado
  con el eficaz bajo el suelo 5 ms como mucho (ronda 3).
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
import audio  # noqa: E402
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
    audio, 21 ms tarde y cortado a 8 s: el clip 2 acaba a media onda)."""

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
                         'rellena el principio con silencio, quita lo que va antes del 0 y toma el resto seguido')
        self.assertLess(argv.index('-af'), argv.index('-ac'))
        self.assertEqual(argv[argv.index('-map') + 1], '0:a:0')
        self.assertEqual((list(izquierda), list(derecha)), ([1, 2], [-1, -2]))
        vistos, falso = capturar(b'', codigo=1)
        with mock.patch.object(sondas, 'correr', falso):
            self.assertIsNone(sondas.pcm('x.mp4'))


class Sincronia(unittest.TestCase):
    def test_un_fotograma_y_2_ms_como_mucho(self):
        ambas = ['AU-4', 'AU-9']
        for desfase, esperado in ((0.046, ambas), (0.038, []), (0.048, ambas), (-0.046, ambas), (-0.038, []),
                                  (1 / 24 - 0.0001, []), (1 / 24 + 0.0019, ['AU-9']), (1 / 24 + 0.0021, ambas)):
            m = buenas('A2')  # el mismo desfase en los dos cortes: al final sigue ahí (AU-9, 1 fotograma exacto)
            m['audio']['cortes'] = [x + desfase for x in m['audio']['cortes']]
            self.assertEqual(fallan('A2', m), esperado, desfase)
        for cortes, esperado in (([8.038, 16.0], []), ([8.0, 16.038], []), ([8.046, 16.0], ['AU-4'])):
            m = buenas('A2')  # un desfase distinto en cada corte no es una deriva: al final queda el del último
            m['audio']['cortes'] = cortes
            self.assertEqual(fallan('A2', m), esperado, cortes)

    def test_la_deriva_es_puerta_y_dato(self):
        def con(cortes, lento):  # el audio, más lento en cada clip y canal (su tono, más grave)
            m = buenas('A2')
            m['audio']['cortes'] = cortes
            for f in m['audio']['frecuencias']:
                f['fina'] = dict.fromkeys('LR', round(f['esperado'] / lento, 4))
            return m

        def clips(ppm, ms):
            return {'ppm': [ppm] * 3, 'clipMs': [ms] * 3}
        v = criterio.veredicto('A2', con([8.024, 16.048], 1.003))  # 0,3 %: 24 ms en cada clip
        self.assertEqual(v['fallan'], ['AU-4', 'AU-9'], 'el corte 2 ya se pasa de 1 fotograma y 2 ms')
        self.assertEqual(v['datos']['derivaAV'], {**clips(3000, 24.0), 'finMs': 72.0, 'rectaMs': 72.0,
                                                  'canales': dict.fromkeys('LR', {**clips(3000, 24.0), 'finMs': 72.0})},
                         'al final, 48 ms del corte 2 y 24 del clip 3; los dos canales, en los datos')
        v = criterio.veredicto('A2', con([8.020, 16.040], 1.0025))  # 0,25 %: los cortes pasan y el final (60 ms) no
        self.assertEqual((v['fallan'], v['datos']['derivaAV']['finMs']), (['AU-9'], 60.0))
        self.assertEqual(next(x['medido'] for x in v['ci'] if x['id'] == 'AU-9'), v['datos']['derivaAV'])
        self.assertEqual(criterio.veredicto('A2', buenas('A2'))['datos']['derivaAV'],
                         {**clips(0, 0.0), 'finMs': 0.0, 'rectaMs': 0.0,
                          'canales': dict.fromkeys('LR', {**clips(0, 0.0), 'finMs': 0.0})})
        m = buenas('A2')
        m['audio']['cortes'] = [None, 16.048]
        v = criterio.veredicto('A2', m)
        self.assertIsNone(v['datos']['derivaAV'], 'sin el desfase de un corte no hay deriva')
        au9 = next(x for x in v['ci'] if x['id'] == 'AU-9')
        self.assertEqual((au9['estado'], au9['motivo']),
                         ('FALLA', 'sin el desfase de cada corte o sin la frecuencia fina de cada clip'))
        self.assertIsNone(criterio.veredicto('C0', buenas('C0'))['datos']['derivaAV'])


class Envolvente(unittest.TestCase):
    def test_un_corte_limpio_un_hueco_y_una_rafaga(self):
        limpio = tono(440, -18.0, 1.0) + tono(660, -24.0, 1.0)  # ciclos enteros: un corte limpio en 1,0 s
        niveles = audio.serie(limpio, 0.975, 1.025)
        self.assertEqual(len(niveles), 49, '2 ms cada 1 ms en 50 ms')
        self.assertGreater(min(niveles), casos.eficaz(-24.0) - 1.5)
        self.assertLess(max(niveles), casos.eficaz(-18.0) + 1.5)
        hueco = limpio[:48000] + array.array('h', [0] * 1008) + limpio[49008:]  # 21 ms de silencio
        self.assertEqual(min(audio.serie(hueco, 0.975, 1.025)), float('-inf'))
        rafaga = limpio[:48000] + array.array('h', (v * 10 for v in limpio[48000:48096])) + limpio[48096:]
        self.assertGreater(max(audio.serie(rafaga, 0.975, 1.025)), casos.eficaz(-18.0) + 3, '+20 dB en 2 ms')
        self.assertIsNone(audio.serie(limpio, 1.98, 2.03), 'se sale del audio')
        self.assertIsNone(audio.serie(limpio, -0.01, 0.02))

    def test_au7_el_techo_siempre_y_el_suelo_solo_en_un_valle_corto(self):
        menos = float('-inf')
        for k, canal, cambio, pasa, motivo in (
                (0, 'L', {30: menos}, True, 'una ventana muda: 1 ms bajo el suelo'),
                (0, 'R', dict.fromkeys(range(28, 33), menos), True, '5 ms bajo el suelo: el borde cuenta como dentro'),
                (1, 'R', dict.fromkeys(range(28, 34), menos), False, '6 ms bajo el suelo: ya no es un corte seco'),
                (1, 'L', dict.fromkeys(range(15, 40), 'piso'), True, 'sin bajar del suelo no hay valle, por largo'),
                (0, 'L', {20: menos, 30: menos}, False, 'dos valles: no es único'),
                (1, 'L', {29: -50.0, 30: -40.0, 31: -50.0}, False, 'baja, sube y baja: no es monótono'),
                (0, 'R', {0: menos}, False, 'no se ve volver a la banda dentro de la ventana'),
                (1, 'L', {30: 'techo'}, True, 'el borde del techo cuenta como dentro'),
                (1, 'L', {30: 'techo+'}, False, '0,01 dB por encima del techo'),
                (0, 'R', {30: 'piso'}, True, 'en el suelo justo: no baja del suelo')):
            m = buenas('A2')
            y = m['audio']['ventanas'][k]
            for i, valor in cambio.items():
                y['niveles'][canal][i] = {'techo': max(y['esperado']) + 3, 'techo+': max(y['esperado']) + 3.01,
                                          'piso': min(y['esperado']) - 10}.get(valor, valor)
            self.assertEqual(fallan('A2', m), [] if pasa else ['AU-7'], motivo)
            if 'monótono' in motivo:  # y solo por eso: único, cerrado y 5 ms o menos bajo el suelo
                au7 = next(x['medido'] for x in criterio.veredicto('A2', m)['ci'] if x['id'] == 'AU-7')
                valle = au7[k][canal]['valle']
                self.assertEqual((valle['monotono'], valle['unico'], valle['cerrado'], valle['bajoMs'] <= 5),
                                 (False, True, True, True), motivo)
                self.assertEqual([x[c]['valle'] for j, x in enumerate(au7) for c in 'LR' if (j, c) != (k, canal)],
                                 [None] * 3, 'los otros cortes y canales, sin valle')
        for cambiar in (lambda m: m['audio']['ventanas'][0]['niveles'].update(L=None),  # se sale del audio
                        lambda m: m['audio']['ventanas'].pop(),  # falta un corte
                        lambda m: m['audio'].pop('ventanas')):
            m = buenas('A2')
            cambiar(m)
            self.assertIn('AU-7', fallan('A2', m))
        for caso, motivo in (('A1', 'el caso no lleva tonos'), ('C0', 'sin cortes')):
            for ident in ('AU-7', 'AU-8', 'AU-9'):
                x = next(x for x in criterio.veredicto(caso, buenas(caso))['ci'] if x['id'] == ident)
                self.assertEqual((x['estado'], x['motivo']), ('NO_APLICA', motivo), (caso, ident))

    def test_medir_ve_el_hueco_del_priming_y_la_rafaga_en_el_corte(self):
        for sondas_falsas, motivo in ((SondasConHueco(), 'hueco del priming'),
                                      (SondasConHueco(hueco=0, rafaga=True), 'ráfaga de +20 dB')):
            m = medir(sondas_falsas)
            v = criterio.veredicto('A2', m)
            self.assertEqual(v['fallan'], ['AU-7', 'AU-8'], motivo)
            au4 = next(x for x in v['ci'] if x['id'] == 'AU-4')
            self.assertTrue(all(abs(d) < 0.01 for d in au4['medido']), (motivo, au4['medido']))
            for x, (_, primero) in zip(m['audio']['ventanas'], casos.cortes('A2')):
                self.assertLessEqual(x['desde'], primero / 24 - 0.025, 'desde 25 ms antes del corte')
                self.assertGreaterEqual(x['hasta'], primero / 24 + 0.025)
        self.assertEqual(criterio.veredicto('A2', medir(SondasConHueco(hueco=0)))['fallan'], [], 'sin hueco pasa')

    def test_un_hueco_en_un_solo_canal(self):
        class SoloDerecha(SondasFalsas):
            def pcm(self, mp4):
                return SondasFalsas().sonido, SondasConHueco().sonido
        v = criterio.veredicto('A2', medir(SoloDerecha()))
        self.assertEqual(v['fallan'], ['AU-7', 'AU-8'])
        au7 = next(x['medido'] for x in v['ci'] if x['id'] == 'AU-7')
        self.assertEqual([x['R']['min'] for x in au7], [float('-inf')] * 2)
        self.assertTrue(all(x['R']['valle']['bajoMs'] > 15 for x in au7), 'un hueco de 21 ms: unos 20 bajo el suelo')
        self.assertTrue(all(x['L']['min'] > -40 and x['L']['valle'] is None for x in au7), 'el izquierdo, limpio')

    def test_la_ventana_va_de_un_corte_al_otro(self):
        senal = tono(440, -18.0, 9)
        pareja = casos.tramos_de_audio('A2')[:2]
        for corte, desde, hasta in ((8.04, 7.975, 8.065), (7.96, 7.935, 8.025), (None, 7.975, 8.025)):
            x = audio.junto_al_corte(senal, senal, corte, 8.0, pareja)  # corte del audio y el previsto del vídeo
            self.assertEqual((x['desde'], x['hasta']), (desde, hasta), corte)
            self.assertEqual(x['esperado'], [-21.01, -27.01])
            self.assertEqual(len(x['niveles']['L']), round((hasta - desde) * 1000) - 1)
            self.assertAlmostEqual(x['saltoTono'], audio.salto_tono(pareja))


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
