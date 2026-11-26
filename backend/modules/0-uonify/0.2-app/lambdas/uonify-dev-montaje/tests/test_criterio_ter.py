"""Pruebas de I1a-ter (F2) sobre medida/criterio.py, medida/audio.py y medida/autoprueba.py, sin ffmpeg: las tres
bajas de puerta de I1a-bis que aprobó revision-videos (artifacts/montaje-lambda-20261118/veredictos/
F2-audio-gates-revision-videos.json, «bajas_i1a_ter»), cada una con su prueba (las de cada baja fallan con I1a-bis;
la del valle no monótono de verdad es de regresión), y las condiciones de su visto en la autoprueba.
- AU-7 («monótono» sobre el ruido): «monótono» se mira sobre los niveles recortados al suelo, max(nivel, suelo); el
  orden de las ventanas bajo el suelo, que es el ruido del AAC (30-45 dB por debajo), no cuenta. Pasan un hueco seco
  con ruido bajo el suelo y un valle con sus ventanas bajo el suelo desordenadas; siguen fallando una subida por
  encima del suelo y el valle no monótono de verdad (−5 dB, −2 dB y hueco). Las pruebas de «cerrado» siguen en
  test_criterio_puertas.py (test_tres_bordes_de_banda y test_valles_que_no_valen).
- AU-9 (finMs del peor canal): al final del fichero, en cada canal, el desfase del último corte más lo que deriva ese
  canal en el último clip; la puerta juzga el peor y los dos van a los datos (canales). Con L y R en sentidos
  opuestos (sintético: un AAC estéreo tiene un solo reloj), el canal que no manda en el clip ya no se escapa.
- AU-4 sin redondeo: compara el desfase crudo, como AU-9 (43,666 ms pasa; comparado a 0,01 ms, 43,67, fallaría); el
  dato sigue a 0,1 ms. Su nombre dice 1 fotograma y 2 ms.
- Los motivos de AU-7 en la autoprueba (casan_motivos y MOTIVOS): en el caso «cerrado», el corte 1 limpio y
  «cerrado» en el corte 2, tolerando «monótono» y nada más; en el no monótono, exactamente «monótono» en los 2.
La autoprueba (medida/autoprueba.py) hace lo mismo con ffmpeg de verdad, y además aísla «cerrado» en el corte 2.
"""
import array
import sys
import unittest

from apoyo import AQUI

if str(AQUI / 'medida') not in sys.path:
    sys.path.insert(0, str(AQUI / 'medida'))
import audio  # noqa: E402
import autoprueba  # noqa: E402
import criterio  # noqa: E402
from test_criterio import buenas, tono  # noqa: E402
from test_criterio_puertas import au7, con, medido  # noqa: E402


def ruido(*tramos):
    """Un hueco con ruido bajo el suelo, como el del AAC: tramos [(muestras, lsb)] seguidos, +lsb y −lsb alternos
    (su eficaz es lsb: ±1 da unos −90 dBFS y ±8, unos −72)."""
    salida = array.array('h')
    for n, lsb in tramos:
        salida += array.array('h', (lsb if i % 2 else -lsb for i in range(n)))
    return salida


def valle(monotono, n, ventanas=None):
    """Lo que tiene que dar audio.valle en un valle único y cerrado con n ventanas seguidas bajo el suelo (n ms) y,
    si no se dice, 4 más sobre él (2 a cada lado)."""
    return {'ventanas': ventanas or n + 4, 'bajoMs': float(n), 'unico': True, 'monotono': monotono, 'cerrado': True}


class MonotonoSobreElSuelo(unittest.TestCase):
    def test_el_orden_de_las_ventanas_bajo_el_suelo_no_cuenta(self):
        esperado = [-21.01, -27.01]  # el suelo, −37,01; el valle, por debajo de −28,01
        piso = min(esperado) - audio.HUECO_DB
        for bajo, monotono, motivo in (
                ([-50.0, -40.0, -50.0], True, 'baja y sube, todo bajo el suelo: antes, «no monótono»'),
                ([-71.3, -66.8, -78.2, -69.5], True, 'el ruido del AAC, desordenado, 30-40 dB bajo el suelo'),
                ([-50.0, piso - 0.9, piso - 0.2, -50.0], True, 'una subida de 0,7 dB, toda bajo el suelo, no cuenta'),
                ([-50.0, -35.0, -50.0], False, 'una subida de 2 dB por encima del suelo sí cuenta'),
                ([-50.0, piso + 0.6, -50.0], False, 'y una de 0,6 dB por encima, entre dos ventanas bajo el suelo'),
                ([-50.0, piso + 0.4, piso + 0.8, piso + 1.2, -60.0], False,
                 'el fondo es la primera ventana en el suelo, no la más honda: tras él sube 1,2 dB de 0,4 en 0,4')):
            niveles = [-21.0] * 10 + [-30.0, -34.0] + bajo + [-33.0, -29.0] + [-27.0] * 10
            bien, resumen = audio.banda(niveles, esperado)
            self.assertEqual((bien, resumen['valle']), (monotono, valle(monotono, len(bajo))), motivo)

    def test_un_hueco_seco_con_ruido_bajo_el_suelo(self):
        # 4 ms de hueco (192 muestras) en el corte, con ruido: 1 ms a ±1, 2 ms a ±8 y 1 ms a ±1. Sus 3 ventanas (unos
        # −75, −72 y −75 dBFS) suben y bajan 3 dB, 35-38 dB bajo el suelo: con I1a-bis fallaba por «monótono».
        senal = tono(440, -18.0, 0.5) + ruido((48, 1), (96, 8), (48, 1)) + tono(660, -24.0, 0.5)
        self.assertEqual([round(x) for x in audio.serie(senal, 0.475, 0.525)[25:28]], [-75, -72, -75])
        bien, resumen = au7(senal)
        self.assertEqual((bien, resumen['valle']), (True, valle(True, 3, ventanas=4)))

    def test_el_valle_no_monotono_de_verdad_sigue_fallando(self):
        # El de la autoprueba: tras el corte, 3 ms a −5 dB, 3 ms a −2 dB y un hueco de 4,5 ms (aquí, con ruido bajo el
        # suelo) y detrás el tono. Antes del fondo sube unos 3 dB por encima del suelo: no es monótono.
        entra = tono(660, -24.0, 0.5)
        for i in range(288):
            entra[i] = round(entra[i] * 10 ** ((-5 if i < 144 else -2) / 20))
        entra[288:504] = ruido((54, 1), (108, 8), (54, 1))
        bien, resumen = au7(tono(440, -18.0, 0.5) + entra)
        self.assertEqual((bien, resumen['valle']), (False, valle(False, 3, ventanas=11)))


class FinDelPeorCanal(unittest.TestCase):
    def test_finms_es_el_peor_de_los_dos_canales(self):
        # 30 ms en el corte 2 y, en el clip 3, un canal a +38 ms y el otro a −39 (los dos, menos de 1 fotograma). En el
        # clip manda el de −39 (el peor |ppm|); al final, el otro acaba a 68 ms y ese a −9. Con I1a-bis, finMs era el
        # del canal que manda en el clip (−9) y AU-9 pasaba.
        for izquierda, derecha, peor, otro in ((1 + 0.038 / 8, 1 - 0.039 / 8, 'L', 'R'),
                                               (1 - 0.039 / 8, 1 + 0.038 / 8, 'R', 'L')):
            v = criterio.veredicto('A2', con([8.0, 16.03], (1, 1, izquierda), (1, 1, derecha)))
            d = v['datos']['derivaAV']
            self.assertEqual(v['fallan'], ['AU-9'], peor)
            self.assertEqual((d['clipMs'][2], d['finMs'], d['canales'][peor]['finMs'], d['canales'][otro]['finMs']),
                             (-39.0, 68.0, 68.0, -9.0), peor)
            self.assertEqual(medido(v, 'AU-9'), d, 'el dato de la puerta')
        # Y en negativo: 30 ms antes en el corte 2, L a −38 ms y R a +39. En el clip manda R (+39); al final, L acaba a
        # −68 ms y R a 9: el peor es L, por su valor absoluto (con el mayor con signo, 9, AU-9 pasaría).
        v = criterio.veredicto('A2', con([8.0, 15.97], (1, 1, 1 - 0.038 / 8), (1, 1, 1 + 0.039 / 8)))
        d = v['datos']['derivaAV']
        self.assertEqual((v['fallan'], d['clipMs'][2], d['finMs'], d['canales']['L']['finMs'],
                          d['canales']['R']['finMs']), (['AU-9'], 39.0, -68.0, -68.0, 9.0), 'en negativo')
        for cortes, esperado, motivo in (([8.0, 16.0], [], 'sin desfase en el corte 2: L a +38 y R a −39 ms'),
                                         ([8.0, 16.0036], [], '41,6 ms en L (en el clip manda R): por debajo'),
                                         ([8.0, 16.0037], ['AU-9'], '41,7 ms en L: por encima de 1 fotograma')):
            v = criterio.veredicto('A2', con(cortes, (1, 1, 1 + 0.038 / 8), (1, 1, 1 - 0.039 / 8)))
            self.assertEqual(v['fallan'], esperado, motivo)


class Au4SinRedondear(unittest.TestCase):
    def test_compara_el_desfase_crudo(self):
        # 1 fotograma y 2 ms son 43,667 ms. Con 43,62 y 43,66 ms crudos AU-4 pasa (con I1a-bis, 43,66 se redondeaba a
        # 43,7 y fallaba), y también con 43,666 (comparado a 0,01 ms, 43,67, fallaría); con 43,67, no. El dato sigue a
        # 0,1 ms. AU-9 falla en todos: al final queda ese desfase, más de 1 fotograma exacto.
        for cortes, esperado in (([8.04362, 16.04366], ['AU-9']), ([8.04362, 16.043666], ['AU-9']),
                                 ([8.04362, 16.04367], ['AU-4', 'AU-9'])):
            m = buenas('A2')
            m['audio']['cortes'] = cortes
            v = criterio.veredicto('A2', m)
            self.assertEqual((v['fallan'], medido(v, 'AU-4')), (esperado, [0.0436, 0.0437]), cortes)
        self.assertEqual(audio.NOMBRES['AU-4'], 'Sincronía A/V de 1 fotograma y 2 ms o menos (en cada corte)')


class MotivosDeLaAutoprueba(unittest.TestCase):
    """casan_motivos con MOTIVOS (por corte, los requeridos y los tolerados), en cada corte y canal (L y R)."""

    def test_cerrado_el_corte_1_limpio_y_cerrado_en_el_2(self):
        esperado, cerrado = autoprueba.MOTIVOS[autoprueba.CERRADO], ['cerrado']
        for medidos, casa, motivo in (
                ([[], [], cerrado, cerrado], True, 'lo que mide la autoprueba'),
                ([[], [], ['cerrado', 'monotono'], ['cerrado', 'monotono']], True, 'y «monótono»: se tolera'),
                ([[], [], ['cerrado', 'monotono'], cerrado], True, '«monótono» en un solo canal'),
                ([[], [], ['monotono'], ['monotono']], False, '«monótono» solo: falta «cerrado»'),
                ([[], [], cerrado, ['monotono']], False, 'falta «cerrado» en R'),
                ([[], [], [], []], False, 'ningún motivo'),
                ([], False, 'sin detalle'), ([[], []], False, 'un solo corte'),
                ([[], [], cerrado, cerrado, [], []], False, 'tres cortes')):
            self.assertEqual(autoprueba.casan_motivos(medidos, esperado), casa, motivo)
        for otro in ('techo', 'unico', 'bajoMs', 'niveles'):  # en el corte 2, ningún otro motivo
            for medidos in ([[], [], sorted(['cerrado', otro]), cerrado], [[], [], cerrado, sorted(['cerrado', otro])],
                            [[], [], [otro], [otro]]):
                self.assertFalse(autoprueba.casan_motivos(medidos, esperado), medidos)
        for otro in ('monotono', 'cerrado', 'techo', 'unico', 'bajoMs', 'niveles'):  # el corte 1, limpio
            for medidos in ([[otro], [], cerrado, cerrado], [[], [otro], cerrado, cerrado]):
                self.assertFalse(autoprueba.casan_motivos(medidos, esperado), medidos)

    def test_no_monotono_exactamente_monotono_en_los_2_cortes(self):
        esperado, monotono = autoprueba.MOTIVOS[autoprueba.NO_MONOTONO], ['monotono']
        for medidos, casa, motivo in (
                ([monotono] * 4, True, 'lo que mide la autoprueba'),
                ([monotono] * 3 + [['cerrado', 'monotono']], False, 'aquí no se tolera nada más'),
                ([['bajoMs', 'monotono']] + [monotono] * 3, False, 'tampoco en el corte 1'),
                ([monotono, monotono, [], []], False, 'falta en el corte 2'),
                ([[], [], monotono, monotono], False, 'falta en el corte 1')):
            self.assertEqual(autoprueba.casan_motivos(medidos, esperado), casa, motivo)

    def test_el_informe_dice_lo_pedido(self):
        self.assertEqual(autoprueba.pedido_motivos(autoprueba.MOTIVOS[autoprueba.CERRADO]),
                         'corte 1: ninguno; corte 2: cerrado (tolera monotono)')
        self.assertEqual(autoprueba.pedido_motivos(autoprueba.MOTIVOS[autoprueba.NO_MONOTONO]),
                         'corte 1: monotono; corte 2: monotono')


if __name__ == '__main__':
    unittest.main()
