"""Pruebas de medida/criterio.py, medida/audio.py y medida/sondas.py (F2, I1a) sin ffmpeg (job pruebas): los
lectores con salidas grabadas de ffmpeg y ffprobe 7.1, el análisis de audio y vídeo con señales hechas en Python y
el juicio con medidas sintéticas: unas buenas dan PASA en A2, A1 y C0, y cada defecto da FALLA justo en sus
puertas, con los bordes de cada umbral. La autoprueba con ffmpeg de verdad (autoprueba.py) corre en la
herramienta. Los umbrales y los filtros son los de F0.7 (artifacts/montaje-lambda-20261118/veredictos/
F0.7-revision-videos.json) con los cambios del visto de revision-videos en F2 (F2-audio-gates-revision-videos.json),
copiados aquí a mano para que un cambio en el código no pase sin cambiar también esta prueba. Las puertas nuevas o
cambiadas de I1a-bis (en la ronda 3, AU-7 solo por el eficaz y AU-9 a 1 fotograma exacto, en L y en R) tienen además
su prueba en tests/test_criterio_puertas.py.
"""
import array
import contextlib
import copy
import io
import json
import math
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

EBUR = ('[Parsed_ebur128_0 @ 0xaaaa] t: 23.9 TARGET:-23 LUFS M: -22.1 S: -22.0 I: -22.0 LUFS LRA: 6.0 LU\n'
        '[Parsed_ebur128_0 @ 0xaaaa] Summary:\n\n  Integrated loudness:\n    I:         -22.0 LUFS\n'
        '    Threshold: -32.1 LUFS\n\n  Loudness range:\n    LRA:         6.0 LU\n\n  True peak:\n'
        '    Peak:      -17.9 dBFS\n')
SILENCIO = EBUR.replace('-22.0 LUFS\n    Threshold', '-70.0 LUFS\n    Threshold').replace('-17.9 dBFS', '-inf dBFS')


def tono(hz, dbfs, segundos, desde=0.0):
    amplitud = 32768 * 10 ** (dbfs / 20)
    return array.array('h', (round(amplitud * math.sin(2 * math.pi * hz * (desde + n / 48000)))
                             for n in range(int(segundos * 48000))))


def probe(fotogramas=576, segundos='24.000000', audio=True, **cambios):
    video = {'codec_type': 'video', 'codec_name': 'h264', 'codec_tag_string': 'avc1', 'profile': 'High', 'level': 41,
             'width': 1280, 'height': 720, 'sample_aspect_ratio': '1:1', 'r_frame_rate': '24/1',
             'avg_frame_rate': '24/1', 'nb_read_frames': str(fotogramas), 'duration': segundos, 'pix_fmt': 'yuv420p',
             'tags': {'handler_name': 'VideoHandler'}}
    sonido = {'codec_type': 'audio', 'codec_name': 'aac', 'sample_rate': '48000', 'channels': 2,
              'duration': f'{float(segundos) + 0.01:.6f}', 'tags': {'handler_name': 'SoundHandler'}}
    formato = {'format_name': 'mov,mp4,m4a,3gp,3g2,mj2', 'duration': f'{float(segundos) + 0.01:.6f}',
               'tags': {'major_brand': 'isom', 'encoder': 'FilmCraft 0.9.0'}}
    datos = {'format': formato, 'streams': [video, sonido] if audio else [video]}
    for clave, valor in cambios.items():  # 'v_width': 1024, 'a_sample_rate': '44100', 'f_duration': …
        destino = {'v': video, 'a': sonido, 'f': formato}[clave[0]]
        destino[clave[2:]] = valor
    return datos


def ventana(tramos, k, primero):
    """Una ventana buena en el corte k (AU-7 y AU-8): 25 niveles de cada tono con medio dB de rizado, que es lo que
    da un corte limpio (sin valle), y en cada canal un salto 1,1 veces el del tono más fuerte."""
    pareja = tramos[k:k + 2]
    esperado = [round(casos.eficaz(t[4]), 2) for t in pareja]
    niveles = [esperado[0] + 0.5 * (-1) ** i for i in range(25)] + [esperado[1] - 0.5 * (-1) ** i for i in range(25)]
    tono_ = audio.salto_tono(pareja)
    return {'desde': primero / 24 - 0.025, 'hasta': primero / 24 + 0.025, 'esperado': esperado, 'saltoTono': tono_,
            'niveles': {'L': list(niveles), 'R': list(niveles)}, 'saltos': {'L': 1.1 * tono_, 'R': 1.1 * tono_}}


def buenas(caso):
    """Medidas que el criterio tiene que dar por buenas en el caso."""
    e = casos.esperado(caso)
    m = {'fichero': {'bytes': 1, 'sha256': '0' * 64}, 'probe': probe(e['fotogramas'], f'{e["segundos"]:.6f}'),
         'probeError': None, 'cuadros': [(i % 48 == 0, 'I' if i % 48 == 0 else 'P') for i in range(e['fotogramas'])],
         'ebur128': sondas.leer_ebur128(SILENCIO if e['audio'] == 'silencio' else EBUR), 'negros': [],
         'cuadrosNegros': [], 'congelados': [], 'control': [{'segundos': t, 'extraido': True, 'pblack': 0.0,
                                                             'negro': False} for t in e['control']],
         'integridad': {'codigo': 0, 'errores': ''},
         'cajas': {'lista': [['ftyp', 32], ['free', 8], ['mdat', 1000], ['moov', 500]], 'completo': True,
                   'moov': 'después'}}
    m['md5'] = {'n': e['fotogramas'], 'cortes': {str(i): f'md5-{i}' for a, b in e['cortes'] for i in (a, b)}}
    m['video'] = {'cortes': [b / 24 for _, b in e['cortes']], 'fronteras': [[k + 1, k + 2] for k in
                                                                            range(len(e['cortes']))],
                  'tramos': [[k, 192 * k, 192] for k in range(len(e['cortes']) + 1)], 'sinClip': 0} \
        if e['cortes'] else None
    tramos = casos.tramos_de_audio(caso)
    m['audio'] = {'niveles': [{'nombre': n, 'esperado': round(casos.eficaz(d), 2), 'L': round(casos.eficaz(d), 2),
                               'R': round(casos.eficaz(d), 2)} for n, _, _, _, d in tramos],
                  'frecuencias': [{'nombre': n, 'esperado': hz, 'L': float(hz), 'fina': dict.fromkeys('LR', float(hz))}
                                  for n, _, _, hz, _ in tramos],
                  'cortes': [b / 24 for _, b in e['cortes']] if tramos else [],
                  'ventanas': [ventana(tramos, k, b) for k, (_, b) in enumerate(e['cortes'])] if tramos else []}
    return m


def fallan(caso, m):
    return criterio.veredicto(caso, m)['fallan']


class Literales(unittest.TestCase):
    def test_filtros_y_umbrales_de_f07(self):
        self.assertEqual(sondas.BLACKDETECT, 'blackdetect=d=0.04:pic_th=0.98')
        self.assertEqual(sondas.FREEZEDETECT, 'freezedetect=n=0.001:d=0.08')
        self.assertEqual(sondas.EBUR128, 'ebur128=peak=true')
        self.assertEqual((sondas.NEGRO_PIXEL, sondas.NEGRO_CUADRO), (38, 98.0), '16 + 0,10 × 219 y pic_th 0,98')
        self.assertEqual((audio.LUFS_MINIMO, audio.NIVEL_LU, audio.RESOLUCION_AV, audio.HZ_RELATIVO),
                         (-60.0, 1.0, 0.002, 0.02), 'AU-4: 1 fotograma y 2 ms de resolución, no 10')
        self.assertEqual((audio.VENTANA_ENV, audio.PASO_ENV, audio.RADIO_ENV, audio.HUECO_DB, audio.RAFAGA_DB),
                         (0.002, 0.001, 0.025, 10.0, 3.0), 'AU-7')
        self.assertEqual((audio.VALLE_DB, audio.BAJO_SUELO_MS, audio.MONOTONO_DB), (1.0, 5.0, 0.5),
                         'AU-7: bajo el suelo, 5 ms como mucho, dentro de un valle único, monótono y cerrado')
        for fuera in ('microfundido', 'crestas', 'tono_de', 'LADO', 'SEMICICLO', 'MICROFUNDIDO_MS'):
            self.assertFalse(hasattr(audio, fuera), f'el largo de la rampa no se mide en F2: {fuera}')
        self.assertEqual(audio.NOMBRES['AU-7'], 'Sin huecos ni ráfagas en los cortes (bajo el suelo 5 ms como mucho)')
        self.assertEqual((audio.CLIC_RELACION, audio.MARGEN_DERIVA, audio.SILENCIO_LUFS, audio.SILENCIO_PICO),
                         (2.0, 0.0, -69.95, -80.0), 'AU-8, AU-9 (1 fotograma exacto, sin los 2 ms de AU-4) y AU-6')
        self.assertEqual(sondas.NEGRO_POR_CUADRO, 'blackframe=amount=98:threshold=38')
        self.assertEqual(sondas.PCM_POR_PTS, 'aresample=async=1:min_hard_comp=1000:first_pts=0')
        self.assertEqual(sondas.MUESTRA, 'scale=160:90:flags=bicubic+accurate_rnd+bitexact',
                         'sin el redondeo exacto, en x64 un croma corrido en un entero no sale corrido en ese entero')
        self.assertEqual(list(criterio.NOMBRES),  # desde I1b-2a, SEP-1 (solo en los casos de casos.SEPARABILIDAD)
                         [f'CI-{n}' for n in range(1, 14)] + [f'AU-{n}' for n in range(1, 10)] + ['SEP-1'])
        self.assertEqual(criterio.MARCAS_MP4, ('isom', 'mp41', 'mp42', 'iso2'))
        self.assertEqual(casos.VIDEO_MONTAJE, {'codec': 'h264', 'etiqueta': 'avc1', 'perfil': 'High'})
        self.assertEqual(casos.esperado('A2')['level'], 41, 'el level de 720p24, el de C0 (casos.LEVELS)')
        for prohibido in ('gs://b/x', 'a' * 64, 'projects/p', 'project_id=x', '277352717693', 'veo-3.1', 'gemini-2',
                          'models/x', 'mi prompt', '3 USD', '$4', 'a@b.c', 'SKILL_VERSION', 'SOURCE_SHA256'):
            self.assertTrue(criterio.reglas(prohibido), prohibido)
        for bueno in ('isom', 'isomiso2avc1mp41mp42', 'FilmCraft 0.9.0', 'VideoHandler', '[0][0][0][0]', '512', 'und',
                      'SoundHandler', 'qt  ', 'mp42'):
            self.assertEqual(criterio.reglas(bueno), [], bueno)
        self.assertEqual(criterio.reglas('FilmCraft 0.9.0', criterio.AVISOS), ['motor'], 'el aviso de entrega')

    def test_las_medias_se_toman_con_la_muestra_exacta(self):
        with mock.patch.object(sondas, 'correr', return_value=(1, '', '')) as correr:
            self.assertIsNone(sondas.estadisticas('x.mp4', 'trabajo'))
        orden = correr.call_args.args[0]
        self.assertTrue(orden[orden.index('-vf') + 1].startswith(sondas.MUESTRA + ',signalstats,'), orden)


class Lectores(unittest.TestCase):
    def test_ebur128(self):
        self.assertEqual(sondas.leer_ebur128(EBUR), {'I': -22.0, 'pico': -17.9})
        silencio = sondas.leer_ebur128(SILENCIO)
        self.assertEqual((silencio['I'], silencio['pico']), (-70.0, float('-inf')))
        self.assertIsNone(sondas.leer_ebur128('Error opening input'))

    def test_blackdetect_freezedetect_framemd5_signalstats_y_blackframe(self):
        self.assertEqual(sondas.leer_negros('[blackdetect @ 0x1] black_start:7.916667 black_end:7.958333 '
                                            'black_duration:0.041667\n'), [[7.916667, 7.958333, 0.041667]])
        self.assertEqual(sondas.leer_congelados('[freezedetect @ 0x1] lavfi.freezedetect.freeze_start: 10.416667\n'
                                                '[freezedetect @ 0x1] lavfi.freezedetect.freeze_duration: 0.125\n'),
                         [10.416667])
        md5 = '#format: frame checksums\n#tb 0: 1/24\n#stream#, dts,        pts, duration,     size, hash\n' \
              '0,          0,          0,        1,  1382400, aa11\n0,          1,          1,        1,  1382400, bb22\n'
        self.assertEqual(sondas.leer_framemd5(md5), ['aa11', 'bb22'])
        meta = ('frame:0    pts:0       pts_time:0\nlavfi.signalstats.YAVG=109.7\nlavfi.signalstats.UAVG=95.7\n'
                'lavfi.signalstats.VAVG=218.5\nlavfi.signalstats.YHIGH=200\nlavfi.signalstats.YMIN=16\n'
                'frame:1    pts:1       pts_time:0.0416667\nlavfi.signalstats.UAVG=66\nlavfi.signalstats.VAVG=49.7\n')
        self.assertEqual(sondas.leer_metadatos(meta), [
            {'pts': 0.0, 'YAVG': 109.7, 'UAVG': 95.7, 'VAVG': 218.5, 'YHIGH': 200.0},
            {'pts': 0.0416667, 'UAVG': 66.0, 'VAVG': 49.7}])
        self.assertEqual(sondas.leer_pblack('[Parsed_blackframe_0 @ 0x1] frame:0 pblack:12 pts:0 t:0.0 type:I'), 12.0)
        self.assertIsNone(sondas.leer_pblack(''))

    def test_cajas(self):
        with tempfile.TemporaryDirectory() as carpeta:
            ruta = pathlib.Path(carpeta, 'x.mp4')
            cajas = [struct.pack('>I4s', 16, b'ftyp') + b'isom' * 2, struct.pack('>I4s', 12, b'mdat') + b'\0' * 4,
                     struct.pack('>I4s', 8, b'moov')]
            ruta.write_bytes(b''.join(cajas))
            self.assertEqual(sondas.cajas(str(ruta)), {'lista': [['ftyp', 16], ['mdat', 12], ['moov', 8]],
                                                       'completo': True, 'moov': 'después'})
            ruta.write_bytes(b''.join(cajas) + b'\x00\x00\x00\x40junkjunk\x01')
            self.assertFalse(sondas.cajas(str(ruta))['completo'], 'basura al final')
            ruta.write_bytes(b''.join(cajas)[:30])
            self.assertEqual(sondas.cajas(str(ruta))['completo'], False, 'truncado')
            ruta.write_bytes(cajas[0] + cajas[2] + cajas[1])
            self.assertEqual(sondas.cajas(str(ruta))['moov'], 'antes')


class Analisis(unittest.TestCase):
    def test_nivel_y_frecuencia(self):
        senal = tono(440, -18.0, 1.0)
        self.assertAlmostEqual(audio.nivel_db(senal, 0, len(senal)), casos.eficaz(-18.0), places=1)
        self.assertAlmostEqual(audio.frecuencia(senal, 0, len(senal)), 440, delta=1)
        self.assertEqual(audio.nivel_db(array.array('h', [0] * 100), 0, 100), float('-inf'))

    def test_corte_de_audio_y_salto(self):
        senal = tono(440, -18.0, 1.0) + tono(660, -24.0, 1.0)  # ciclos enteros: sin salto en el corte
        corte = audio.corte_audio(senal, 1.0)
        self.assertAlmostEqual(corte, 1.0, delta=0.003)
        tarde = tono(440, -18.0, 1.0 + 4000 / 48000) + tono(660, -24.0, 1.0)  # el primer tono dura 2 fotogramas más
        self.assertAlmostEqual(audio.corte_audio(tarde, 1.0), 1.0 + 4000 / 48000, delta=0.003,
                               msg='el audio que llega tarde se ve')
        self.assertIsNone(audio.corte_audio(tono(440, -18.0, 2.0), 1.0), 'sin cambio de nivel no hay corte')
        propio = audio.salto_tono(casos.tramos_de_audio('A2')[:2])  # el del tono de 440 Hz a −18 dBFS
        self.assertAlmostEqual(propio, 32768 * 10 ** (-18 / 20) * 2 * math.pi * 440 / 48000, places=6)
        self.assertLess(audio.salto(senal, 0.975, 1.025) / propio, 1.01, 'sin clic: el salto es el del propio tono')
        con_clic = senal[:48000] + array.array('h', [20000]) + senal[48001:]
        self.assertGreater(audio.salto(con_clic, 0.975, 1.025) / propio, 5)
        self.assertIsNone(audio.salto(senal, 1.98, 2.03), 'se sale del audio')

    def test_etiquetas_cortes_y_tramos(self):
        centroides = [(95.7, 218.5), (66.0, 49.7), (218.8, 111.5)]
        cuadros = [{'UAVG': 96, 'VAVG': 218}] * 3 + [{'UAVG': 128, 'VAVG': 128}] + [{'UAVG': 66, 'VAVG': 50}] * 3
        etiquetas = criterio.etiquetar(cuadros, centroides)
        self.assertEqual(etiquetas, [0, 0, 0, None, 1, 1, 1], 'un negro no es de ningún clip')
        self.assertEqual(criterio.corte_video(etiquetas, 0, 3), 3.5, 'con un fotograma sin clip, el punto medio')
        self.assertEqual(criterio.corte_video([0, 0, 1, 1], 0, 2), 2)
        self.assertIsNone(criterio.corte_video([0, 0, 2, 2], 0, 2), 'de 1 a 3 no es el corte de 1 a 2')
        self.assertEqual(criterio.tramos(etiquetas), [[0, 0, 3], [1, 4, 3]])
        tiempos = [{'pts': n / 24} for n in range(8)]
        self.assertAlmostEqual(criterio.instante(tiempos, 3.5, 24), 3.5 / 24, places=5)
        self.assertAlmostEqual(criterio.instante([{'pts': n * 1001 / 24000} for n in range(8)], 2, 24),
                               2 * 1001 / 24000, places=5, msg='con el pts de verdad, no con el índice')
        self.assertIsNone(criterio.instante(tiempos, None, 24))


class SondasFalsas:
    """Lo que darían ffprobe y ffmpeg sobre un buen montaje de A2 (o con el fotograma 192 repetido)."""
    TINTES = [(95.7, 218.5), (66.0, 49.7), (218.8, 111.5)]

    def __init__(self, repetido=False):
        self.repetido = repetido
        sonido = array.array('h')
        for clip in casos.CLIPS_3X8:
            sonido += tono(clip['hz'], clip['dbfs'], 8)
        self.sonido = sonido

    def probe(self, mp4):
        return probe(), None

    def tipos_de_cuadro(self, mp4):
        return [(i % 48 == 0, 'I' if i % 48 == 0 else 'B') for i in range(576)]

    def ebur128(self, mp4):
        return sondas.leer_ebur128(EBUR)

    def negros(self, mp4):
        return []

    def cuadros_negros(self, mp4):
        return []

    def congelados(self, mp4):
        return []

    def md5s(self, mp4):
        return [f'md5-{i}' for i in range(576)]

    def control(self, mp4, segundos, trabajo):
        return {'segundos': segundos, 'extraido': True, 'pblack': 0.0, 'negro': False}

    def integridad(self, mp4):
        return {'codigo': 0, 'errores': ''}

    def cajas(self, mp4):
        return {'lista': [['ftyp', 8], ['mdat', 8], ['moov', 8]], 'completo': True, 'moov': 'después'}

    def estadisticas(self, ruta, trabajo, nombre='croma'):
        if nombre.startswith('fuente'):
            u, v = self.TINTES[int(nombre[-1])]
            return [{'pts': i / 24, 'UAVG': u, 'VAVG': v} for i in range(192)]
        clip = [i // 192 for i in range(576)]
        if self.repetido:
            clip[192] = 0
        return [{'pts': i / 24, 'UAVG': self.TINTES[k][0] + 1, 'VAVG': self.TINTES[k][1] - 1}
                for i, k in enumerate(clip)]

    def pcm(self, mp4):
        return self.sonido, self.sonido


class Medir(unittest.TestCase):
    def test_medir_monta_las_medidas_y_pasa(self):
        with tempfile.TemporaryDirectory() as carpeta:
            mp4 = os.path.join(carpeta, 'final.mp4')
            pathlib.Path(mp4).write_bytes(b'mp4')
            fuentes = [os.path.join(carpeta, f'clip{n}.mp4') for n in (1, 2, 3)]
            for fuente in fuentes:
                pathlib.Path(fuente).write_bytes(fuente.encode())
            criterio.CENTROIDES.clear()
            m = criterio.medir('A2', mp4, fuentes, carpeta, SondasFalsas())
            v = criterio.veredicto('A2', m)
            self.assertEqual((v['veredicto'], v['fallan']), ('PASA', []), v['ci'])
            self.assertEqual((m['video']['cortes'], m['video']['fronteras'], m['video']['sinClip']),
                             ([8.0, 16.0], [[1, 2], [2, 3]], 0))
            self.assertEqual(m['md5']['cortes'], {'191': 'md5-191', '192': 'md5-192', '383': 'md5-383',
                                                  '384': 'md5-384'})
            for corte, esperado in zip(m['audio']['cortes'], (8.0, 16.0)):
                self.assertAlmostEqual(corte, esperado, delta=0.003)
            for nivel in m['audio']['niveles']:
                self.assertAlmostEqual(nivel['L'], nivel['esperado'], delta=0.1)
            self.assertEqual([round(f['L']) for f in m['audio']['frecuencias']], [440, 660, 990])
            for f in m['audio']['frecuencias']:
                for canal in 'LR':
                    self.assertAlmostEqual(f['fina'][canal], f['esperado'], places=3, msg='la frecuencia fina de AU-9')
            au8 = next(x['medido'] for x in v['ci'] if x['id'] == 'AU-8')
            self.assertEqual([(x['L'], x['R']) for x in au8], [(1.0, 1.0)] * 2, 'sin clic: el salto del propio tono')
            au7 = next(x['medido'] for x in v['ci'] if x['id'] == 'AU-7')
            self.assertEqual([sorted(x[c]) for x in au7 for c in 'LR'], [['max', 'min', 'valle']] * 4)
            self.assertEqual([x[c]['valle'] for x in au7 for c in 'LR'], [None] * 4, 'un corte seco no hace valle')
            for x in m['audio']['ventanas']:  # un corte limpio: los niveles, entre los dos tonos ±1 dB
                for canal in 'LR':
                    self.assertGreater(min(x['niveles'][canal]), min(x['esperado']) - 1, x['desde'])
                    self.assertLess(max(x['niveles'][canal]), max(x['esperado']) + 1, x['desde'])
            self.assertEqual(v['datos']['ordenVideo'], [1, 2, 3])
            m = criterio.medir('A2', mp4, fuentes, carpeta, SondasFalsas(repetido=True))
            self.assertEqual(criterio.veredicto('A2', m)['fallan'], ['CI-8'], 'el 192 con el tinte del clip 1')
            self.assertEqual(criterio.medir_video(casos.esperado('A2'), mp4, fuentes[:1], carpeta, SondasFalsas()),
                             {'error': 'sin las fuentes de los clips'})


class Juicio(unittest.TestCase):
    def test_buenas_pasan(self):
        for caso in ('A2', 'A1', 'C0'):
            with self.subTest(caso=caso):
                v = criterio.veredicto(caso, buenas(caso))
                self.assertEqual((v['veredicto'], v['fallan']), ('PASA', []), v['ci'])
                self.assertEqual(v['puerta'], caso != 'C0')
                self.assertEqual(next(x['estado'] for x in v['ci'] if x['id'] == 'CI-5'), 'DATO')
        estados = {x['id']: x['estado'] for x in criterio.veredicto('A1', buenas('A1'))['ci']}
        self.assertEqual([estados[f'AU-{n}'] for n in range(1, 10)], ['NO_APLICA'] * 5 + ['PASA'] + ['NO_APLICA'] * 3)
        estados = {x['id']: x['estado'] for x in criterio.veredicto('C0', buenas('C0'))['ci']}
        self.assertEqual([estados[x] for x in ('CI-8', 'AU-4', 'AU-6', 'AU-7', 'AU-8', 'AU-9')], ['NO_APLICA'] * 6)

    def test_cada_defecto_falla_justo_en_su_puerta(self):
        def con(**cambios):
            return lambda m: m.update(probe=probe(**cambios))

        def poner(ruta, valor):
            def hacer(m):
                destino = m
                for paso in ruta[:-1]:
                    destino = destino[paso]
                destino[ruta[-1]] = valor
            return hacer
        defectos = {
            'sin audio': (con(audio=False), {'CI-1', 'CI-10'}),
            'una pista de más': (lambda m: m['probe']['streams'].append({'codec_type': 'data'}), {'CI-1'}),
            'un MOV': (poner(('probe', 'format', 'tags', 'major_brand'), 'qt  '), {'CI-1'}),
            'sin major_brand': (lambda m: m['probe']['format']['tags'].pop('major_brand'), {'CI-1'}),
            'resolución': (con(v_width=1024, v_height=576), {'CI-2'}),
            'solo la altura': (con(v_height=718), {'CI-2'}),
            'SAR 4:3': (con(v_sample_aspect_ratio='4:3'), {'CI-2'}),
            'ritmo': (con(v_r_frame_rate='24000/1001', v_avg_frame_rate='24000/1001'), {'CI-3'}),
            'ritmo medio variable': (con(v_avg_frame_rate='2875/120'), {'CI-3'}),
            'faltan 2 fotogramas': (con(fotogramas=574, segundos='23.916667'), {'CI-4'}),
            'duración incoherente (CI-5 es un dato)': (con(f_duration='24.062500'), set()),
            'códec': (con(v_codec_name='mpeg4'), {'CI-6'}),
            'avc3 en vez de avc1': (con(v_codec_tag_string='avc3'), {'CI-6'}),
            'perfil Main': (con(v_profile='Main'), {'CI-6'}),
            'level 3.1': (con(v_level=31), {'CI-6'}),
            'negro': (poner(('negros',), [[7.9, 7.94, 0.04]]), {'CI-7'}),
            'blackdetect no corrió': (poner(('negros',), None), {'CI-7'}),
            'congelado': (poner(('congelados',), [10.4]), {'CI-8'}),
            'md5 igual en el corte': (poner(('md5', 'cortes', '192'), 'md5-191'), {'CI-8'}),
            'frontera con otro tinte': (poner(('video', 'fronteras'), [[1, 1], [2, 3]]), {'CI-8'}),
            'control negro': (poner(('control', 2, 'negro'), True), {'CI-9'}),
            'control sin extraer': (poner(('control', 3), {'segundos': 23.5, 'extraido': False, 'pblack': None,
                                                           'negro': None}), {'CI-9'}),
            'audio a 44,1 kHz': (con(a_sample_rate='44100'), {'CI-10'}),
            'audio mono': (con(a_channels=1), {'CI-10'}),
            'sin ebur128': (poner(('ebur128',), None), {'CI-11', 'AU-1', 'AU-2'}),
            'gs:// en un tag': (poner(('probe', 'format', 'tags', 'comment'), 'gs://uonify/x'), {'CI-12'}),
            's3:// en un tag': (poner(('probe', 'format', 'tags', 'comment'), 's3://uonify-dev/x'), {'CI-12'}),
            'sha256 en un tag de pista': (poner(('probe', 'streams', 0, 'tags', 'h'), 'f' * 64), {'CI-12'}),
            'el motor en un tag (solo el aviso)': (poner(('probe', 'streams', 1, 'tags', 'encoder'), 'FilmCraft'),
                                                   set()),
            'errores al decodificar': (poner(('integridad',), {'codigo': 0, 'errores': 'error while decoding'}),
                                       {'CI-13'}),
            'cajas incompletas': (poner(('cajas', 'completo'), False), {'CI-13'}),
            'mudo': (poner(('ebur128',), {'I': -70.0, 'pico': float('-inf')}), {'AU-1', 'AU-2'}),
            'un clip a −2 dB': (poner(('audio', 'niveles', 1, 'L'), round(casos.eficaz(-26.0), 2)), {'AU-3'}),
            'audio 2 fotogramas tarde (y al final)': (poner(('audio', 'cortes'), [8.0833, 16.0833]), {'AU-4', 'AU-9'}),
            'sin corte de audio (ni deriva)': (poner(('audio', 'cortes'), [None, 16.0]), {'AU-4', 'AU-9'}),
            'orden de los tonos': (poner(('audio', 'frecuencias', 1, 'L'), 990.0), {'AU-5'}),
        }
        for nombre, (cambiar, esperado) in defectos.items():
            with self.subTest(defecto=nombre):
                m = copy.deepcopy(buenas('A2'))
                cambiar(m)
                self.assertEqual(set(fallan('A2', m)), esperado)
        m = buenas('A1')
        m['ebur128'] = sondas.leer_ebur128(EBUR)
        self.assertEqual(fallan('A1', m), ['AU-6'], 'A1 con tonos: no es la pista muda de F0.5')

    def test_bordes_de_los_umbrales(self):
        bordes = {  # (cambio, ¿pasa?)
            'CI-4': [(con, True) for con in (575, 577)] + [(con, False) for con in (574, 578)],
        }
        for fotogramas, pasa in bordes['CI-4']:
            m = buenas('A2')
            m['probe'] = probe(fotogramas, f'{fotogramas / 24:.6f}')
            self.assertEqual('CI-4' not in fallan('A2', m), pasa, fotogramas)
        for diferencia, dentro in ((1 / 24, True), (1 / 24 + 0.001, False), (0.0625, False)):
            m = buenas('A2')
            m['probe']['format']['duration'] = f'{24 + diferencia:.6f}'
            ci5 = next(x for x in criterio.veredicto('A2', m)['ci'] if x['id'] == 'CI-5')
            self.assertEqual((ci5['estado'], ci5['medido']['dentro'], fallan('A2', m)), ('DATO', dentro, []),
                             f'CI-5 se anota y nunca falla: {diferencia}')
        for segundos, pasa in (('24.100000', True), ('24.110000', False), ('23.900000', True), ('23.880000', False)):
            m = buenas('A2')
            m['probe']['streams'][1]['duration'] = segundos
            self.assertEqual('CI-10' not in fallan('A2', m), pasa, segundos)
        for desvio, pasa in ((1.0, True), (1.01, False), (-1.0, True)):
            m = buenas('A2')
            m['audio']['niveles'][0]['R'] = m['audio']['niveles'][0]['esperado'] + desvio
            self.assertEqual('AU-3' not in fallan('A2', m), pasa, desvio)
        for desfase, pasa in ((1 / 24 + 0.0019, True), (1 / 24 + 0.0021, False), (-(1 / 24 + 0.0019), True),
                              (-(1 / 24 + 0.0021), False)):
            m = buenas('A2')
            m['audio']['cortes'] = [8.0 + desfase, 16.0]
            self.assertEqual('AU-4' not in fallan('A2', m), pasa, desfase)
        for hz, pasa in ((440 * 1.02, True), (440 * 1.021, False)):
            m = buenas('A2')
            m['audio']['frecuencias'][0]['L'] = hz
            self.assertEqual('AU-5' not in fallan('A2', m), pasa, hz)
        for integrada, pasa in ((-59.9, True), (-60.0, False)):
            m = buenas('A2')
            m['ebur128'] = {'I': integrada, 'pico': -40.0}
            self.assertEqual('AU-1' not in fallan('A2', m), pasa, integrada)
        for integrada, pasa in ((-70.0, True), (-70.1, False), (0.0, True), (0.1, False)):
            m = buenas('A1')
            m['ebur128'] = {'I': integrada, 'pico': float('-inf')}
            self.assertEqual('CI-11' not in fallan('A1', m), pasa, f'un número sano: {integrada}')
        for integrada, pico, pasa in ((-69.9, float('-inf'), False), (-70.0, -80.0, True), (-70.0, -79.9, False),
                                      (-70.0, -88.0, True), (-70.0, None, False)):
            m = buenas('A1')
            m['ebur128'] = {'I': integrada, 'pico': pico}
            self.assertEqual('AU-6' not in fallan('A1', m), pasa, f'AU-6: I {integrada} y pico {pico}')

    def test_un_fichero_que_ffprobe_no_lee_falla_en_todo(self):
        m = buenas('A2')
        m.update(probe=None, probeError='moov atom not found', ebur128=None, negros=None, cuadrosNegros=None,
                 congelados=None, md5=None, integridad={'codigo': 1, 'errores': 'moov atom not found'},
                 video={'error': 'no se puede medir'}, audio=None,
                 control=[{'segundos': t, 'extraido': False, 'pblack': None, 'negro': None}
                          for t in casos.control('A2')])
        m['cajas']['completo'] = False
        self.assertEqual(fallan('A2', m), [f'CI-{n}' for n in range(1, 14) if n != 5]
                         + [f'AU-{n}' for n in range(1, 6)] + ['AU-7', 'AU-8', 'AU-9'])
        motivo = next(x['motivo'] for x in criterio.veredicto('A2', m)['ci'] if x['id'] == 'CI-2')
        self.assertIn('moov atom not found', motivo)

    def test_json_limpio_y_datos(self):
        self.assertEqual(criterio.json_limpio({'a': [float('-inf'), 1.0, {'b': float('nan')}]}),
                         {'a': ['-inf', 1.0, {'b': 'nan'}]})
        datos = criterio.veredicto('A2', buenas('A2'))['datos']
        self.assertEqual((datos['perfil'], datos['level'], datos['gop'], datos['moov'], datos['ordenVideo'],
                          datos['colaAac']), ('High', 41, [48], 'después', [1, 2, 3], 0.01))
        self.assertEqual(datos['udta'], ['encoder', 'major_brand'], 'solo las claves, nunca los valores')
        self.assertNotIn('clics', datos, 'los clics son una puerta (AU-8)')

    def test_main_sin_argumentos_y_fuentes_del_plan(self):
        with contextlib.redirect_stderr(io.StringIO()):
            self.assertEqual(criterio.main(['criterio.py']), 2)
            self.assertEqual(criterio.main(['criterio.py', 'C9', '/tmp']), 2)
        with tempfile.TemporaryDirectory() as carpeta:
            entradas = [{'nombre': f'clip{n}', 'relativePath': f'id{n}-r1.mp4'} for n in (1, 2, 3)]
            pathlib.Path(carpeta, 'plan.json').write_text(json.dumps({'entradas': entradas}), encoding='utf-8')
            self.assertEqual(criterio.fuentes_del_plan('A2', carpeta),
                             [os.path.join(carpeta, 'entradas', f'id{n}-r1.mp4') for n in (1, 2, 3)])


if __name__ == '__main__':
    unittest.main()
