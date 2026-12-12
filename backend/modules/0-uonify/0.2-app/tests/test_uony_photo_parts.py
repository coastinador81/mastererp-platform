"""Uony ve las fotos que el cliente adjunta con el «+» (12-12-2026)."""
from datetime import timedelta

from google.genai import types

from app.uony_photo_parts import attach_photos, attached_count
from tests.test_creative_estudio_photos import NOW, USER, _Conn, _row


class _Tool:
    def __init__(self, enabled=True):
        self.enabled = enabled


def _history(text):
    return [{'role': 'model', 'parts': [{'text': 'Hola'}]}, {'role': 'user', 'parts': [{'text': text}]}]


def test_the_note_says_how_many_photos():
    assert attached_count('Mira. Te he adjuntado 1 foto de mi producto.') == 1
    assert attached_count('Te he adjuntado 3 fotos de mi producto. ¿Qué ves?') == 3
    assert attached_count('Te he adjuntado 40 fotos de mi producto.') == 6
    assert attached_count('¿Qué ves en mi foto?') == 0


def test_the_last_photos_reach_gemini_as_images_with_their_number():
    history = _history('¿Qué ves? Te he adjuntado 2 fotos de mi producto.')
    assert attach_photos(_Conn([_row(1), _row(2), _row(3)]), USER, history, _Tool(), now=NOW) == 2
    parts = history[-1]['parts']
    assert 'nº 2, nº 3' in parts[1]['text']
    content = types.Content.model_validate(history[-1])
    uris = [part.file_data.file_uri for part in content.parts if part.file_data]
    assert uris == ['gs://uonify-bucket/creative/users/u/in/2.jpg', 'gs://uonify-bucket/creative/users/u/in/3.jpg']
    assert all(part.file_data.mime_type == 'image/jpeg' for part in content.parts if part.file_data)


def test_nothing_is_added_without_note_pilot_or_recent_photos():
    rows = [_row(1)]
    plain = _history('¿Qué tal?')
    assert attach_photos(_Conn(rows), USER, plain, _Tool(), now=NOW) == 0 and len(plain[-1]['parts']) == 1
    closed = _history('Te he adjuntado 1 foto de mi producto.')
    assert attach_photos(_Conn(rows), USER, closed, _Tool(enabled=False), now=NOW) == 0
    old = _history('Te he adjuntado 1 foto de mi producto.')
    assert attach_photos(_Conn(rows), USER, old, _Tool(), now=NOW + timedelta(hours=2)) == 0
    assert len(old[-1]['parts']) == 1
