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

    def execute(self, sql, params):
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
