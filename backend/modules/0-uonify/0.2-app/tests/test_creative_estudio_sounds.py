"""Voces y Músicas de Estudio (18-12-2026) y la conexión ElevenLabs de Nexus, sobre PostgreSQL real.

La API de ElevenLabs se finge: la prueba de verdad es la de la interfaz de ai-dev.
"""
from uuid import uuid4

import pytest
import requests
from cryptography.fernet import Fernet

from app import creative_estudio_sounds as sounds
from app import elevenlabs_api as api
from app import elevenlabs_connection as conn


def _user(c):
    uid = uuid4()
    c.execute('INSERT INTO users(id,google_subject,email,display_name) VALUES(%s,%s,%s,%s)',
              (uid, f'sub-{uid}', f'{uid}@example.test', 'Persona'))
    return str(uid)


def _element(c, user_id, name, kind='character'):
    eid = uuid4()
    c.execute('''INSERT INTO creative_elements (user_id,id,uonify_project_id,type,name,voice_prebuilt_id,
        is_real_person,consent_input_id) VALUES (%s,%s,NULL,%s,%s,NULL,false,NULL)''', (user_id, eid, kind, name))
    return str(eid)


@pytest.fixture
def db(environment):
    _config, _provider, database = environment
    database.migrate()
    conn.ensure_schema(database)
    sounds.ensure_schema(database)
    return database


def test_voz_clonada_exige_derechos_y_nombre_unico(db):
    with db.connect() as c:
        uid = _user(c)
        voz = sounds.insert_voice(
            c, uid, sound_id=uuid4(), name=sounds.clean_name('@Voz Dani'), source='clone', account_mode='uonify',
            voice_id='abc123', rights=True)
        assert voz['name'] == 'Voz Dani' and voz['voiceId'] == 'abc123' and voz['source'] == 'clone'
        with pytest.raises(sounds.SoundError) as taken:
            sounds.name_free(c, uid, 'voz dani')
        assert taken.value.code == 'sound_name_taken'
    with pytest.raises(Exception):
        with db.connect() as c:
            sounds.insert_voice(c, uid, sound_id=uuid4(), name='Sin derechos', source='clone',
                                account_mode='uonify', voice_id='x1', rights=False)


def test_voz_de_personaje_y_lista(db):
    with db.connect() as c:
        uid = _user(c)
        ana = _element(c, uid, 'Ana')
        reloj = _element(c, uid, 'Reloj', 'product')
        voz = sounds.insert_voice(c, uid, sound_id=uuid4(), name='Voz Ana', source='library',
                                  account_mode='uonify', voice_id='v1')
        sounds.set_character_voice(c, uid, ana, voz['id'])
        assert sounds.character_voices(c, uid)[ana]['voiceId'] == 'v1'
        assert sounds.list_sounds(c, uid)[0]['characters'] == ['Ana']
        with pytest.raises(sounds.SoundError) as producto:
            sounds.set_character_voice(c, uid, reloj, voz['id'])
        assert producto.value.code == 'element_not_character'
        sounds.set_character_voice(c, uid, ana, None)
        assert sounds.character_voices(c, uid) == {}
        otro = _user(c)
        with pytest.raises(sounds.SoundError):
            sounds.sound_row(c, otro, voz['id'])
        borrada = sounds.delete(c, uid, voz['id'])
        assert borrada['provider_voice_id'] == 'v1' and sounds.list_sounds(c, uid) == []


def test_clave_propia_cifrada_y_respaldo_uonify(db, tmp_path):
    (tmp_path / api.SECRET_FILE).write_text('sk_uonify_' + 'a' * 30)
    settings = type('S', (), {'encryption_key': Fernet.generate_key(), 'secrets_directory': str(tmp_path)})()
    with db.connect() as c:
        uid = _user(c)
        assert conn.account_key(c, settings, uid) == ('uonify', 'sk_uonify_' + 'a' * 30)
        cipher = Fernet(settings.encryption_key).encrypt(b'sk_cliente_' + b'b' * 30).decode()
        c.execute('INSERT INTO uonify_elevenlabs_connections (user_id,key_cipher) VALUES (%s,%s)', (uid, cipher))
        assert conn.account_key(c, settings, uid) == ('own', 'sk_cliente_' + 'b' * 30)
        stored = c.execute('SELECT key_cipher FROM uonify_elevenlabs_connections WHERE user_id=%s', (uid,)).fetchone()
        assert 'sk_cliente' not in stored['key_cipher']


def test_firmas_de_audio():
    assert sounds.audio_sample_ok('audio/mpeg', b'ID3\x04rest')
    assert sounds.audio_sample_ok('audio/wav', b'RIFF....WAVE')
    assert not sounds.audio_sample_ok('audio/mpeg', b'\x89PNG')
    assert not sounds.audio_sample_ok('image/png', b'\x89PNG')


class _Resp:
    def __init__(self, status, payload=None, content=b''):
        self.status_code, self._payload, self.content = status, payload, content

    def json(self):
        return self._payload


def test_cliente_api_sin_filtrar_la_clave(monkeypatch):
    calls = []

    def fake(method, url, headers=None, timeout=None, **kw):
        calls.append((method, url, headers))
        if url.endswith('/voices'):
            return _Resp(200, {'voices': [{'voice_id': 'p1', 'name': 'Roger', 'category': 'premade', 'labels': {}},
                                          {'voice_id': 'c1', 'name': 'Mi voz', 'category': 'cloned', 'labels': {}},
                                          {'bad': 1}]})
        if url.endswith('/user/subscription'):
            return _Resp(401, {})
        return _Resp(200, content=b'ID3audio')

    monkeypatch.setattr(requests, 'request', fake)
    key = 'sk_' + 'c' * 40
    assert [v.voice_id for v in api.voices(key)] == ['c1', 'p1']
    with pytest.raises(api.ElevenLabsError) as bad:
        api.subscription(key)
    assert bad.value.code == 'key_invalid' and key not in str(bad.value)
    assert api.text_to_speech(key, 'c1', 'Hola') == b'ID3audio'
    with pytest.raises(api.ElevenLabsError):
        api.voices('clave corta')
    assert all(h['xi-api-key'] == key for _m, _u, h in calls)
