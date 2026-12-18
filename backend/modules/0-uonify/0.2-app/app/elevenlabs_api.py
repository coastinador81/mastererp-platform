"""Cliente mínimo de la API de ElevenLabs (18-12-2026): voces, clonado instantáneo y voz a partir de texto.

Lo usa el servidor con la cuenta de Uonify (secreto `elevenlabs-api-key`) o con la clave propia que el cliente
conecta en Nexus. Nunca se nombra al proveedor ante el cliente final fuera de Nexus. Los errores no llevan la
clave ni la respuesta cruda del proveedor.
"""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import requests

BASE = 'https://api.elevenlabs.io/v1'
TIMEOUT = (5, 60)
SECRET_FILE = 'elevenlabs-api-key'
# Modelo multilingüe por defecto para voz en off en español.
DEFAULT_TTS_MODEL = 'eleven_multilingual_v2'


class ElevenLabsError(Exception):
    """Fallo del proveedor, sin datos sensibles. `status` es el HTTP de ElevenLabs (0 si no hubo respuesta)."""

    def __init__(self, message: str, status: int = 0, code: str = 'provider_error') -> None:
        super().__init__(message)
        self.status = status
        self.code = code


@dataclass(frozen=True)
class Voice:
    voice_id: str
    name: str
    category: str
    description: str
    preview_url: str | None
    language: str | None

    def public(self) -> dict:
        return {'voiceId': self.voice_id, 'name': self.name, 'category': self.category,
                'description': self.description, 'previewUrl': self.preview_url, 'language': self.language}


def uonify_key(secrets_directory: str) -> str | None:
    """La clave de la cuenta de Uonify, o None si este servidor no la tiene."""
    try:
        value = (Path(secrets_directory) / SECRET_FILE).read_text(encoding='utf-8').strip()
    except OSError:
        return None
    return value or None


def _valid_key(key: str) -> bool:
    return isinstance(key, str) and 20 <= len(key) <= 200 and key.isascii() and key.isprintable() and ' ' not in key


def _call(method: str, path: str, key: str, *, session: requests.Session | None = None, **kwargs):
    if not _valid_key(key):
        raise ElevenLabsError('La clave de ElevenLabs no es válida.', 401, 'key_invalid')
    http = session or requests
    try:
        response = http.request(method, f'{BASE}{path}', headers={'xi-api-key': key, **kwargs.pop('headers', {})},
                                timeout=kwargs.pop('timeout', TIMEOUT), **kwargs)
    except requests.RequestException:
        raise ElevenLabsError('ElevenLabs no ha respondido. Inténtalo en un momento.') from None
    if response.status_code == 401:
        raise ElevenLabsError('ElevenLabs no acepta esa clave.', 401, 'key_invalid')
    if response.status_code == 403:
        raise ElevenLabsError('Esa clave de ElevenLabs no tiene permiso para esto.', 403, 'key_forbidden')
    if response.status_code == 429:
        raise ElevenLabsError('ElevenLabs está ocupado o no quedan créditos. Inténtalo más tarde.', 429, 'busy')
    if response.status_code >= 400:
        code = 'provider_rejected' if response.status_code < 500 else 'provider_error'
        raise ElevenLabsError('ElevenLabs no ha podido hacerlo.', response.status_code, code)
    return response


def subscription(key: str) -> dict:
    """Plan y créditos de la cuenta (sirve también para comprobar la clave)."""
    data = _call('GET', '/user/subscription', key).json()
    if not isinstance(data, dict):
        raise ElevenLabsError('ElevenLabs respondió algo inesperado.')
    used, limit = data.get('character_count'), data.get('character_limit')
    return {'tier': str(data.get('tier') or ''),
            'creditsLeft': (limit - used) if isinstance(used, int) and isinstance(limit, int) else None,
            'canClone': bool(data.get('can_use_instant_voice_cloning', True))}


def _voice(row) -> Voice | None:
    if not isinstance(row, dict) or not isinstance(row.get('voice_id'), str) or not isinstance(row.get('name'), str):
        return None
    labels = row.get('labels') if isinstance(row.get('labels'), dict) else {}
    description = row.get('description') or ', '.join(str(v) for v in labels.values() if isinstance(v, str))
    preview = row.get('preview_url')
    return Voice(row['voice_id'], row['name'][:120], str(row.get('category') or ''), str(description or '')[:200],
                 preview if isinstance(preview, str) and preview.startswith('https://') else None,
                 labels.get('language') if isinstance(labels.get('language'), str) else None)


def voices(key: str) -> list[Voice]:
    """Las voces de la cuenta: las de serie, las añadidas desde la biblioteca y las clonadas."""
    data = _call('GET', '/voices', key).json()
    rows = data.get('voices') if isinstance(data, dict) else None
    if not isinstance(rows, list):
        raise ElevenLabsError('ElevenLabs respondió algo inesperado.')
    found = [voice for voice in map(_voice, rows) if voice is not None]
    return sorted(found, key=lambda v: (v.category != 'cloned', v.category != 'generated', v.name.lower()))


def voice(key: str, voice_id: str) -> Voice:
    if not isinstance(voice_id, str) or not voice_id.isalnum() or len(voice_id) > 64:
        raise ElevenLabsError('Esa voz no existe.', 404, 'voice_not_found')
    try:
        found = _voice(_call('GET', f'/voices/{voice_id}', key).json())
    except ElevenLabsError as exc:
        if exc.status in (400, 404, 422):
            raise ElevenLabsError('Esa voz no existe.', 404, 'voice_not_found') from None
        raise
    if found is None:
        raise ElevenLabsError('Esa voz no existe.', 404, 'voice_not_found')
    return found


def clone_voice(key: str, name: str, samples: list[tuple[str, bytes, str]], description: str = '') -> str:
    """Clonado instantáneo: de 1 a 5 audios (nombre, bytes, mime). Devuelve el voice_id nuevo."""
    files = [('files', (filename, data, mime)) for filename, data, mime in samples]
    form = {'name': name, 'remove_background_noise': 'true'}
    if description:
        form['description'] = description
    data = _call('POST', '/voices/add', key, data=form, files=files, timeout=(5, 120)).json()
    voice_id = data.get('voice_id') if isinstance(data, dict) else None
    if not isinstance(voice_id, str) or not voice_id:
        raise ElevenLabsError('ElevenLabs no devolvió la voz clonada.')
    return voice_id


def delete_voice(key: str, voice_id: str) -> None:
    """Borra una voz clonada de la cuenta. Si ya no existe, no es un error."""
    try:
        _call('DELETE', f'/voices/{voice_id}', key)
    except ElevenLabsError as exc:
        if exc.status not in (400, 404, 422):
            raise


def text_to_speech(key: str, voice_id: str, text: str, *, model: str = DEFAULT_TTS_MODEL) -> bytes:
    """Voz en off en MP3 (44,1 kHz, 128 kbps)."""
    response = _call('POST', f'/text-to-speech/{voice_id}?output_format=mp3_44100_128', key,
                     json={'text': text, 'model_id': model}, headers={'Accept': 'audio/mpeg'}, timeout=(5, 180))
    audio = response.content
    if not audio or not (audio.startswith(b'ID3') or audio[:2] in (b'\xff\xfb', b'\xff\xf3', b'\xff\xf2')):
        raise ElevenLabsError('ElevenLabs no devolvió un audio válido.')
    return audio
