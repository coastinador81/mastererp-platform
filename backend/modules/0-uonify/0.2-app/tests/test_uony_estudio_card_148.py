"""La tarjeta «Para crear» del vídeo desde texto contra lo que admite la migración 148 (H3 y H2 de la revisión).

finish() guarda la tarjeta con su turno en uony_requests.estudio_card, con la restricción uony_estudio_card_allowed
(la función uony_estudio_card_valid de la 148). Si platform guardara una clave o un valor que la 148 no admite, el
UPDATE de finish() fallaría y, con él, el turno entero. Aquí no hay PostgreSQL: las claves, los topes y las regex se
copian tal cual del SQL, y una réplica en Python de la función los aplica. La réplica se comprueba antes con los mismos
casos que la 148 comprueba al aplicarse (su bloque DO).

Fuente, del repo database: d7b8416:modules/0-uonify/0.2-app/migrations/148_uony_requests_estudio_card.sql, con sha256
f4dfdcd5a250d89e673be69eae809743c1061375157a4b8c717062b80572da89. Una migración que cambie uony_estudio_card_valid
obliga a poner al día esta réplica y la huella que cita. Es red interna: la prueba de verdad es la del dueño por la
interfaz real.
"""
import copy
import json
import re
from types import SimpleNamespace
from uuid import uuid4

import pytest

from app import creative_estudio_card as tarjetas
from app.creative_clips_only_plan_bootstrap import estudio_clip_thread_id
from app.creative_clips_only_quote_route import _QUOTE_FAILED, _max_eur
from app.creative_clips_only_text_direction import (ClipsOnlyTextDirectionError, TextVideoBrief,
                                                    parse_text_video_brief, text_video_card_summary)
from app.creative_clips_only_text_quote import _text_plan_card
from app.creative_estudio_agent_tools import _SHA256
from app.creative_estudio_card import EstudioCardError, project_estudio_card, thread_fits_card
from app.creative_text_video_tool import TOOL_NAME
from app.uony_conversation_finish import finish
from test_creative_clips_only_text_quote import BRIEF, USER_ID
from test_creative_text_video_tool import CHAT_THREAD, _TurnConnection, _Worker, context

FUENTE_148 = ('148_uony_requests_estudio_card.sql',
              'sha256 f4dfdcd5a250d89e673be69eae809743c1061375157a4b8c717062b80572da89')

# Las regex de uony_estudio_card_valid, tal cual. En PostgreSQL, `$` es el final del texto y [[:space:]], el espacio.
REGEX_148 = {
    'hex': '[0-9A-Fa-f]{64}',
    'hilo': '^(estudio-clip:)?[A-Za-z0-9_-]{1,80}$',
    'texto': '[^[:space:]]',
    'entero': '^(0|[1-9][0-9]{0,2})$',
    'euros': '^[0-9]{1,6}([.,][0-9]{1,2})?$',
    'uuid': '^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$',
    'duracion': '^[0-9]{1,4}([.][0-9]+)?$',
    'url': '^https://[^[:space:]]+$',
}
RE = {nombre: re.compile(sql.replace('[^[:space:]]', r'[^\s]').replace('$', r'\Z'))
      for nombre, sql in REGEX_148.items()}
# Las claves de cada nivel (los ARRAY de ?& y de - en la función): las obligatorias y todas las que admite.
OBLIGATORIAS = {'raiz': {'kind', 'threadId', 'title'}, 'meta': {'engineLabel'}, 'scenes': {'index', 'title'},
                'tags': {'type', 'label'}, 'items': {'index', 'title', 'state'}}
ADMITIDAS = {
    'raiz': {'kind', 'threadId', 'title', 'version', 'meta', 'scenes', 'items', 'maxEur', 'payer', 'quoteId'},
    'meta': {'format', 'scenes', 'durationSec', 'aspect', 'resolution', 'engineLabel'},
    'scenes': {'index', 'title', 'subtitle', 'tags'},
    'tags': {'type', 'label'},
    'items': {'index', 'title', 'subtitle', 'state', 'durationSec', 'posterUrl', 'playUrl'},
}
TIPOS_DE_ETIQUETA = {'persona', 'producto', 'lugar', 'estilo'}
ESTADOS_DE_ITEM = {'enCola', 'creandose', 'lista', 'fallida', 'incierta', 'entregando', 'entregaPendiente'}
# Topes: char_length de cada texto, elementos de cada lista y el máximo de durationSec.
TOPES = {'title': 160, 'meta.engineLabel': 80, 'meta.texto': 40, 'scenes': 20, 'scenes.title': 120,
         'scenes.subtitle': 200, 'tags': 8, 'tags.label': 80, 'items': 20, 'items.title': 120,
         'items.subtitle': 200, 'items.url': 2048, 'durationSec': 3600}


def _tipo(valor):
    """jsonb_typeof."""
    for tipo, clase in (('boolean', bool), ('number', (int, float)), ('string', str), ('array', list),
                        ('object', dict)):
        if isinstance(valor, clase):
            return tipo
    return 'null' if valor is None else type(valor).__name__


def _texto(valor, tope):
    return _tipo(valor) == 'string' and len(valor) <= tope and RE['texto'].search(valor) is not None


def _numero(valor, regex, tope=None):
    """Un número cuyo texto (->>, como lo escribe JSON) casa con la regex y, si hay tope, no lo pasa."""
    return (_tipo(valor) == 'number' and RE[regex].search(json.dumps(valor)) is not None
            and (tope is None or valor <= tope))


def _objeto(valor, nivel):
    return _tipo(valor) == 'object' and OBLIGATORIAS[nivel] <= set(valor) and not set(valor) - ADMITIDAS[nivel]


def _lista(valor, tope, elemento_ok):
    return _tipo(valor) == 'array' and len(valor) <= tope and all(map(elemento_ok, valor))


def _meta(meta):
    return (_objeto(meta, 'meta') and _texto(meta['engineLabel'], TOPES['meta.engineLabel'])
            and all(clave not in meta or _texto(meta[clave], TOPES['meta.texto'])
                    for clave in ('format', 'aspect', 'resolution'))
            and ('scenes' not in meta or _numero(meta['scenes'], 'entero'))
            and ('durationSec' not in meta or _numero(meta['durationSec'], 'duracion', TOPES['durationSec'])))


def _etiqueta(etiqueta):
    return (_objeto(etiqueta, 'tags') and _tipo(etiqueta['type']) == 'string'
            and etiqueta['type'] in TIPOS_DE_ETIQUETA and _texto(etiqueta['label'], TOPES['tags.label']))


def _escena(escena):
    return (_objeto(escena, 'scenes') and _numero(escena['index'], 'entero')
            and _texto(escena['title'], TOPES['scenes.title'])
            and ('subtitle' not in escena or _texto(escena['subtitle'], TOPES['scenes.subtitle']))
            and ('tags' not in escena or _lista(escena['tags'], TOPES['tags'], _etiqueta)))


def _url(valor):
    return _tipo(valor) == 'string' and len(valor) <= TOPES['items.url'] and RE['url'].search(valor) is not None


def _item(item):
    return (_objeto(item, 'items') and _numero(item['index'], 'entero')
            and _texto(item['title'], TOPES['items.title'])
            and _tipo(item['state']) == 'string' and item['state'] in ESTADOS_DE_ITEM
            and ('subtitle' not in item or _texto(item['subtitle'], TOPES['items.subtitle']))
            and ('durationSec' not in item or _numero(item['durationSec'], 'duracion', TOPES['durationSec']))
            and all(clave not in item or _url(item[clave]) for clave in ('posterUrl', 'playUrl')))


def admite_148(tarjeta, hilo):
    """Réplica de uony_estudio_card_valid(tarjeta, hilo), regla a regla y en el orden de la función."""
    if tarjeta is None:
        return True
    if not _objeto(tarjeta, 'raiz'):
        return False
    texto = json.dumps(tarjeta, ensure_ascii=False)  # tarjeta::text: claves y valores, sin escapar lo que no es ASCII
    if RE['hex'].search(texto) or 'gs://' in texto.lower():
        return False
    precio, cotizacion = tarjeta.get('maxEur'), tarjeta.get('quoteId')
    return (tarjeta['kind'] == 'plan'
            and _tipo(tarjeta['threadId']) == 'string' and tarjeta['threadId'] in (hilo, 'estudio-clip:' + hilo)
            and RE['hilo'].search(tarjeta['threadId']) is not None
            and _texto(tarjeta['title'], TOPES['title'])
            and ('version' not in tarjeta or _numero(tarjeta['version'], 'entero'))
            and (precio is None or (_tipo(precio) == 'string' and RE['euros'].search(precio) is not None))
            and (cotizacion is None or (_tipo(cotizacion) == 'string' and RE['uuid'].search(cotizacion) is not None))
            and (precio is None) == (cotizacion is None)
            and tarjeta.get('payer', 'customer_google_project') == 'customer_google_project'
            and ('meta' not in tarjeta or _meta(tarjeta['meta']))
            and ('scenes' not in tarjeta or _lista(tarjeta['scenes'], TOPES['scenes'], _escena))
            and ('items' not in tarjeta or _lista(tarjeta['items'], TOPES['items'], _item)))


def _niveles(tarjeta):
    """(nivel, claves) de cada objeto de la tarjeta: la raíz, meta, cada escena, cada etiqueta y cada item."""
    yield 'raiz', set(tarjeta)
    if 'meta' in tarjeta:
        yield 'meta', set(tarjeta['meta'])
    for escena in tarjeta.get('scenes', ()):
        yield 'scenes', set(escena)
        for etiqueta in escena.get('tags', ()):
            yield 'tags', set(etiqueta)
    for item in tarjeta.get('items', ()):
        yield 'items', set(item)


def _con(tarjeta, ruta, valor):
    """jsonb_set sobre una copia: pone `valor` en `ruta` (claves e índices)."""
    copia = copy.deepcopy(tarjeta)
    nodo = copia
    for paso in ruta[:-1]:
        nodo = nodo[paso]
    nodo[ruta[-1]] = valor
    return copia


def test_the_replica_agrees_with_the_cases_the_148_checks_when_it_is_applied():
    hilo = 'hilo-de-prueba'
    buena = {'kind': 'plan', 'threadId': 'estudio-clip:' + hilo, 'title': 'Zorro en la nieve',
             'meta': {'format': 'Vídeo rápido', 'scenes': 1, 'durationSec': 8, 'aspect': '16:9',
                      'resolution': '720p', 'engineLabel': 'Vídeo con IA de Google'},
             'scenes': [{'index': 1, 'title': 'Un zorro rojo cruza un bosque nevado al amanecer y se para a mirar '
                                              'a cámara.'}],
             'items': [{'index': 1, 'title': 'Clip', 'state': 'enCola'}],
             'maxEur': '0.82', 'payer': 'customer_google_project', 'quoteId': str(uuid4())}
    completa = {**buena, 'version': 2,
                'scenes': [{'index': 0, 'title': 'El bosque', 'subtitle': 'Al amanecer',
                            'tags': [{'type': 'lugar', 'label': 'Bosque nevado'}]}],
                'items': [{'index': 0, 'title': 'Clip', 'subtitle': 'Plano general', 'state': 'enCola',
                           'durationSec': 7.5, 'posterUrl': 'https://drive.google.com/portada',
                           'playUrl': 'https://drive.google.com/clip'}]}
    def sin(clave):
        return {nombre: valor for nombre, valor in buena.items() if nombre != clave}

    buenas = [buena, {**buena, 'maxEur': None, 'quoteId': None}, sin('items'), {**buena, 'threadId': hilo},
              completa, None]
    malas = [{**buena, 'prompt': 'A red fox trots across the snow'}, {**buena, 'maxUsd': '0.80'},
             {**buena, 'maxEur': '0.80 USD'}, {**buena, 'quoteId': None}, {**buena, 'quoteId': 'cotizacion-1'},
             {**buena, 'payer': 'uonify'}, {**buena, 'kind': 'result'},
             {**buena, 'threadId': 'estudio-clip:otro-hilo'}, {**buena, 'title': 'ab12' * 16},
             {**buena, 'title': '   '}, sin('title'), _con(buena, ('meta', 'model'), 'modelo-interno'),
             _con(buena, ('scenes', 0, 'title'), 'gs://cubo/clip.mp4'), _con(buena, ('scenes', 0, 'index'), 1.5),
             _con(buena, ('items', 0, 'state'), 'creada'),
             _con(completa, ('scenes', 0, 'tags', 0, 'type'), 'marca'),
             _con(completa, ('items', 0, 'playUrl'), 'http://drive.google.com/clip'),
             _con(completa, ('items', 0, 'durationSec'), 3601), [buena]]
    assert (len(buenas), len(malas)) == (6, 19)
    assert [admite_148(tarjeta, hilo) for tarjeta in buenas] == [True] * 6
    assert [admite_148(tarjeta, hilo) for tarjeta in malas] == [False] * 19


def test_the_projection_keeps_no_key_or_state_the_148_rejects_at_any_level():
    proyeccion = {'raiz': tarjetas._COMMON_KEYS + tarjetas._KIND_KEYS['plan'], 'meta': tarjetas._META_KEYS,
                  'scenes': tarjetas._SCENE_KEYS, 'tags': tarjetas._TAG_KEYS, 'items': tarjetas._ITEM_KEYS}
    fuera = {nivel: sorted(set(claves) - ADMITIDAS[nivel]) for nivel, claves in proyeccion.items()}
    assert fuera == {nivel: [] for nivel in ADMITIDAS}, FUENTE_148
    assert set(tarjetas._TAG_TYPES) <= TIPOS_DE_ETIQUETA and set(tarjetas._ITEM_STATES) <= ESTADOS_DE_ITEM


# Los textos más largos que admite el brief (los topes de la interfaz, en unidades UTF-16), con letras fuera de ASCII.
LARGOS = {'titleEs': 'Zorro ' + 'ñ' * 74, 'summaryEs': 'Un zorro ' + 'á' * 111}


def test_the_longest_card_texts_the_brief_admits_are_the_ones_checked_against_the_148():
    textos = text_video_card_summary({**BRIEF, **LARGOS})
    assert (textos.title, textos.summary) == (LARGOS['titleEs'], LARGOS['summaryEs'])
    for campo, texto in LARGOS.items():
        with pytest.raises(ClipsOnlyTextDirectionError) as error:
            parse_text_video_brief({**BRIEF, campo: texto + 'ñ'})
        assert error.value.fields == {campo: 'too_long'}


def _textos_de_la_tarjeta():
    """Los textos en español del brief de las pruebas y los más largos que admite el brief."""
    for textos in ({}, LARGOS):
        yield text_video_card_summary(TextVideoBrief.model_validate({**BRIEF, **textos}))


@pytest.mark.parametrize('precio', ('con_precio', 'sin_precio'))
def test_the_text_video_card_is_what_the_148_admits_at_every_level(precio):
    max_eur, quote_id = (_max_eur('0.80'), str(uuid4())) if precio == 'con_precio' else (None, None)
    for textos in _textos_de_la_tarjeta():
        cruda = _text_plan_card(estudio_clip_thread_id(CHAT_THREAD), textos.title, textos.summary, '16:9',
                                quote_id, max_eur)
        guardada = project_estudio_card(cruda)
        # Con items, como la construye _text_plan_card, y sin items, como la guarda el turno (la proyección los quita).
        assert cruda['items'] and 'items' not in guardada
        for tarjeta in (cruda, guardada):
            niveles = list(_niveles(tarjeta))
            assert [(nivel, sorted(claves - ADMITIDAS[nivel])) for nivel, claves in niveles
                    if claves - ADMITIDAS[nivel]] == [], FUENTE_148
            assert [(nivel, sorted(OBLIGATORIAS[nivel] - claves)) for nivel, claves in niveles
                    if OBLIGATORIAS[nivel] - claves] == [], FUENTE_148
            assert admite_148(tarjeta, CHAT_THREAD), FUENTE_148


def _turno(tools, hilo, reply):
    """finish() con el contexto del turno, sin PostgreSQL: la cotización en memoria y el UPDATE leído por columna."""
    c, job = _TurnConnection(), {'request_id': uuid4(), 'user_id': USER_ID}
    worker = _Worker(c)
    finish(worker, job, SimpleNamespace(threadId=hilo, requestId=job['request_id']), tools, reply, {'calls': 1},
           voice_model='gemini-3.5-flash')
    return c, worker


def test_the_card_the_turn_saves_with_its_real_quote_is_admitted_by_the_148():
    tools = context()
    assert tools.call(TOOL_NAME, BRIEF)['prepared'] is True
    c, worker = _turno(tools, CHAT_THREAD, tools.final_reply)
    card = c.saved['estudio_card']
    assert card['maxEur'] and card['quoteId'] and admite_148(card, CHAT_THREAD), FUENTE_148
    assert worker.queue.closed == [('success', None, None)]


# H2: un hilo con 64 hexadecimales seguidos (en mayúsculas, mezclados o con más de 64) deja la tarjeta fuera de la 148.
HILOS_FUERA = ('ABCDEF0123456789' * 4, 'AbCdEf0123456789' * 4, 'hilo-' + '0123456789abcdef' * 4 + 'a')
SESENTA_Y_TRES = '0123456789abcdef' * 3 + '0123456789ABCDE'


def test_the_card_hash_guard_is_the_leak_one_and_behaves_like_the_148():
    assert (tarjetas._HEX64.pattern, tarjetas._HEX64.flags) == (_SHA256.pattern, _SHA256.flags)
    for texto in (*HILOS_FUERA, SESENTA_Y_TRES, CHAT_THREAD, 'x' + 'F' * 64 + 'x'):
        assert bool(tarjetas._HEX64.search(texto)) == bool(RE['hex'].search(texto))
    # El borde: con 63 seguidos, el hilo cabe en la tarjeta y en la 148, y la herramienta prepara el vídeo.
    assert thread_fits_card(estudio_clip_thread_id(SESENTA_Y_TRES))
    tools = context(thread=SESENTA_Y_TRES)
    assert tools.call(TOOL_NAME, BRIEF)['prepared'] is True
    card = project_estudio_card(_text_plan_card(estudio_clip_thread_id(SESENTA_Y_TRES), BRIEF['titleEs'],
                                                BRIEF['summaryEs'], '16:9', str(uuid4()), '0.82'))
    assert admite_148(card, SESENTA_Y_TRES)


@pytest.mark.parametrize('hilo', HILOS_FUERA, ids=('mayusculas', 'mezcla', 'sesenta_y_cinco'))
def test_a_thread_the_148_rejects_prepares_no_video_and_the_turn_ends_without_an_internal_error(hilo):
    cruda = _text_plan_card(estudio_clip_thread_id(hilo), BRIEF['titleEs'], BRIEF['summaryEs'], '16:9',
                            str(uuid4()), '0.82')
    assert not admite_148(cruda, hilo)
    assert not thread_fits_card(estudio_clip_thread_id(hilo))
    with pytest.raises(EstudioCardError):
        project_estudio_card(cruda)
    # prepare_text_video no prepara nada y contesta con el fallo de siempre: el brief no tiene nada que corregir.
    tools = context(thread=hilo)
    assert tools.call(TOOL_NAME, BRIEF) == _QUOTE_FAILED
    assert tools.text_video.prepared is None and tools.final_reply is None
    # El turno acaba bien, sin cotización ni tarjeta que la base pudiera rechazar en el UPDATE de finish().
    c, worker = _turno(tools, hilo, _QUOTE_FAILED['message'])
    assert c.saved['estudio_card'] is None and c.state['quotes'] == {}
    assert worker.queue.closed == [('success', None, None)]
