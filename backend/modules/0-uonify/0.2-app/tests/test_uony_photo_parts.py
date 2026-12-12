"""Uony ve las fotos que el cliente adjunta con el «+» (12-12-2026): van por id, no por fecha."""
from uuid import UUID

import pytest
from google.genai import types
from pydantic import ValidationError

from app.uony_photo_parts import attach_photos
from app.uony_routes import Message
from tests.test_creative_estudio_photos import USER, _row


class _Conn:
    """creative_owned_inputs falso: la consulta por ids y la lista numerada del Estudio."""

    def __init__(self, rows):
        self.rows, self.seen = rows, []

    def transaction(self):
        from contextlib import nullcontext
        return nullcontext()

    def execute(self, sql, params=()):
        if 'creative_estudio_photo_seen(user_id, input_id) VALUES' in sql:
            self.seen.append(params[1])
            return None
        if 'creative_owned_inputs' not in sql:
            return None
        if 'id = ANY' in sql:
            rows = [r for r in self.rows if r['id'] in params[1]]
        else:
            rows = sorted(self.rows, key=lambda r: r['created_at'], reverse=True)[:params[2]]
        return type('R', (), {'fetchall': lambda _self: rows})()


class _Tool:
    def __init__(self, enabled=True):
        self.enabled = enabled


def _history(text='¿Qué ves? (Te he adjuntado 1 foto de mi producto.)'):
    return [{'role': 'model', 'parts': [{'text': 'Hola'}]}, {'role': 'user', 'parts': [{'text': text}]}]


def _id(n):
    return _row(n)['id']


def test_the_attached_photos_reach_gemini_as_images_with_their_number():
    history = _history()
    added = attach_photos(_Conn([_row(1), _row(2), _row(3)]), USER, history, _Tool(), [UUID(_id(3)), UUID(_id(1))])
    assert added == 2
    assert 'nº 3, nº 1' in history[-1]['parts'][1]['text']
    content = types.Content.model_validate(history[-1])
    uris = [part.file_data.file_uri for part in content.parts if part.file_data]
    assert uris == ['gs://uonify-bucket/creative/users/u/in/3.jpg', 'gs://uonify-bucket/creative/users/u/in/1.jpg']
    assert all(part.file_data.mime_type == 'image/jpeg' for part in content.parts if part.file_data)


def test_an_old_photo_uploaded_again_is_seen_too():
    """Re-subir una foto ya subida devuelve el id existente (dedupe por contenido), aunque sea antigua."""
    history = _history()
    conn = _Conn([_row(1), _row(2)])
    assert attach_photos(conn, USER, history, _Tool(), [_id(1)]) == 1
    # 12-12: queda apuntada como vuelta a adjuntar, para que cuente como reciente y tenga número.
    assert conn.seen == [_id(1)]


def test_nothing_is_added_without_ids_pilot_or_own_photo():
    plain = _history('¿Qué tal?')
    assert attach_photos(_Conn([_row(1)]), USER, plain, _Tool(), []) == 0 and len(plain[-1]['parts']) == 1
    closed = _history()
    assert attach_photos(_Conn([_row(1)]), USER, closed, _Tool(enabled=False), [_id(1)]) == 0
    foreign = _history()
    assert attach_photos(_Conn([_row(1)]), USER, foreign, _Tool(), ['00000000-0000-4000-8000-000000000099']) == 0
    assert len(foreign[-1]['parts']) == 1


def test_the_message_accepts_up_to_six_photo_ids():
    base = {'requestId': '00000000-0000-4000-8000-000000000001', 'threadId': 't1', 'text': 'Hola'}
    assert Message.model_validate(base).photoIds == []
    body = Message.model_validate({**base, 'photoIds': [_id(1)]})
    assert body.model_dump(mode='json')['photoIds'] == [_id(1)]
    with pytest.raises(ValidationError):
        Message.model_validate({**base, 'photoIds': [_id(1)] * 7})
