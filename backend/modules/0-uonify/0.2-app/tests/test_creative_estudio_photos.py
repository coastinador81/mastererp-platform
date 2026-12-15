"""Fotos del cliente como referencia de la imagen del Estudio (11-12-2026, «como en Flow»)."""
from datetime import datetime, timedelta, timezone

import pytest

from app.creative_estudio_image import EstudioImageError, compile_estudio_text_image
from app.creative_estudio_media import directed_media
from app.creative_estudio_photos import DECLARATION, list_photos_result, photos_by_number
from app.creative_planning import AUDITED_PROJECT
from tests.test_creative_estudio_image_quote import BRIEF

NOW = datetime(2026, 12, 11, 10, 0, tzinfo=timezone.utc)


def _row(n):
    return {'id': f'00000000-0000-4000-8000-00000000000{n}', 'sha256': f'{n}' * 64, 'mime_type': 'image/jpeg',
            'byte_size': 1000 + n, 'storage_bucket': 'uonify-bucket', 'storage_name': f'creative/users/u/in/{n}.jpg',
            'storage_generation': 10 + n, 'created_at': NOW - timedelta(minutes=10 - n)}


class _Conn:
    def __init__(self, rows):
        self.rows, self.sql = rows, []

    def execute(self, sql, params=()):
        if 'creative_owned_inputs' not in sql:  # la tabla de «vuelta a adjuntar» (12-12): sin filas aquí
            return type('R', (), {'fetchall': lambda _self: []})()
        self.sql.append((sql, params))
        rows = sorted(self.rows, key=lambda r: r['created_at'], reverse=True)[:params[2]]
        return type('R', (), {'fetchall': lambda _self: rows})()


USER = {'id': 'u'}


def test_photos_are_numbered_oldest_first_and_card_safe():
    c = _Conn([_row(1), _row(2), _row(3)])
    result = list_photos_result(c, USER)
    assert [p['number'] for p in result['photos']] == [1, 2, 3]
    assert 'gs://' not in str(result) and '1111' not in str(result)
    assert "origin = ANY" in c.sql[0][0] and c.sql[0][1][1] == ['upload', 'product_photo']
    chosen = photos_by_number(c, USER, [3, 1])
    assert [p.asset_id[-1] for p in chosen] == ['3', '1']
    with pytest.raises(ValueError):
        photos_by_number(c, USER, [4])
    assert list_photos_result(_Conn([]), USER)['photos'] == []
    assert DECLARATION['parameters']['properties'] == {}


def test_the_image_with_references_keeps_the_product_and_sends_the_photos():
    photos = photos_by_number(_Conn([_row(1), _row(2)]), USER, [1, 2])
    directed = compile_estudio_text_image({**BRIEF, 'referencePhotos': [1, 2]}, project=AUDITED_PROJECT,
                                          references=tuple(p.reference for p in photos))
    request = directed.request
    parts = request.body['contents'][0]['parts']
    assert [p['fileData']['fileUri'] for p in parts[:2]] == [p.reference.uri for p in photos]
    assert 'keep it exactly identical' in parts[-1]['text']
    assert [item['sha256'] for item in request.input_manifest] == [p.reference.sha256 for p in photos]
    # Sin fotos, la imagen va sin entradas como antes.
    plain = compile_estudio_text_image(BRIEF, project=AUDITED_PROJECT).request
    assert plain.input_manifest == () or plain.input_manifest == []


def test_photos_must_match_the_brief_and_only_images_take_inputs():
    with pytest.raises(EstudioImageError):
        compile_estudio_text_image({**BRIEF, 'referencePhotos': [1]}, project=AUDITED_PROJECT)
    with pytest.raises(Exception):
        compile_estudio_text_image({**BRIEF, 'referencePhotos': [1, 1]}, project=AUDITED_PROJECT)
    with pytest.raises(Exception):
        compile_estudio_text_image({**BRIEF, 'referencePhotos': [15]}, project=AUDITED_PROJECT)


def test_the_maximum_counts_each_reference_photo():
    from app.creative_google_generation_costs import _image_maximum, table_generation_rates
    rates = table_generation_rates(now=datetime.now(timezone.utc))
    photos = photos_by_number(_Conn([_row(1), _row(2), _row(3)]), USER, [1, 2, 3])
    with_photos = compile_estudio_text_image({**BRIEF, 'referencePhotos': [1, 2, 3]}, project=AUDITED_PROJECT,
                                             references=tuple(p.reference for p in photos)).request
    plain = compile_estudio_text_image(BRIEF, project=AUDITED_PROJECT).request
    assert _image_maximum(with_photos, rates)[0] > _image_maximum(plain, rates)[0]


# --- Elementos del Estudio citados con @ (11-12-2026) ---
from app.creative_estudio_photos import element_handle, elements_by_handle, list_elements


class _ElementsConn:
    def __init__(self, elements, refs):
        self.elements, self.refs = elements, refs

    def execute(self, sql, params=()):
        rows = self.refs.get(params[1], []) if 'creative_element_references r' in sql and 'JOIN creative_owned_inputs' in sql \
            else self.elements
        return type('R', (), {'fetchall': lambda _self: rows})()


def _ref(n):
    return {'id': f'in-{n}', 'sha256': f'{n:064x}', 'mime_type': 'image/jpeg', 'byte_size': 100,
            'storage_bucket': 'b', 'storage_name': f'x/{n}.jpg', 'storage_generation': n, 'created_at': None}


def test_element_handle_has_at_and_no_spaces():
    assert element_handle('Kheled Automatic') == '@KheledAutomatic'
    assert element_handle('@KheledAutomatic') == '@KheledAutomatic'


def test_elements_resolve_by_handle_case_and_spaces_insensitive():
    conn = _ElementsConn([{'id': 'e1', 'type': 'product', 'name': 'Kheled Automatic'}],
                         {'e1': [_ref(1), _ref(2), _ref(3)]})
    (element,) = elements_by_handle(conn, {'id': 'u'}, ['@khELEDautomatic'])
    assert element.handle == '@KheledAutomatic' and element.kind == 'Producto u objeto'
    assert [p.asset_id for p in element.photos] == ['in-1', 'in-2', 'in-3']


def test_unknown_or_photoless_element_fails_closed():
    conn = _ElementsConn([{'id': 'e1', 'type': 'place', 'name': 'Playa'}], {'e1': []})
    for handles in (['@Nadie'], ['@Playa']):
        try:
            elements_by_handle(conn, {'id': 'u'}, handles)
        except ValueError:
            continue
        raise AssertionError('debía fallar cerrado')


def test_list_elements_is_card_safe():
    conn = _ElementsConn([{'id': 'e1', 'type': 'character', 'name': 'Ana', 'photos': 2}], {})
    assert list_elements(conn, {'id': 'u'}) == [{'handle': '@Ana', 'type': 'Personaje', 'photos': 2}]


def test_list_elements_brings_the_character_voice_for_uony():
    # Paso 5 (15-12-2026): con la voz del Personaje Uony narra con ella; un producto nunca la trae.
    conn = _ElementsConn([{'id': 'e1', 'type': 'character', 'name': 'Ana', 'photos': 2, 'voice_prebuilt_id': 'Aoede'},
                          {'id': 'e2', 'type': 'product', 'name': 'Reloj', 'photos': 3, 'voice_prebuilt_id': 'Kore'}], {})
    assert list_elements(conn, {'id': 'u'}) == [
        {'handle': '@Ana', 'type': 'Personaje', 'photos': 2, 'voice': 'Aoede'},
        {'handle': '@Reloj', 'type': 'Producto u objeto', 'photos': 3}]
