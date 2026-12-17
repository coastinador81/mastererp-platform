"""Skills de Uony (17-12-2026): formato SKILL.md, Configuración → Skills, «/nombre» y la skill activa del hilo.

La prueba de verdad es la de la interfaz real de ai-dev; aquí, el formato, la API sobre PostgreSQL y lo que Uony
recibe en su instrucción.
"""
import io
import zipfile
from uuid import uuid4

import pytest

from conftest import client_for
from test_google_cloud import Cloud
from test_uony import Agent, ready
from app import uony_skills as skills
from app.uony_skill_tool import SkillTools
from app.uony_provider import request_payload

SKILL = '''---
name: ficha-corta
title: Ficha corta
description: Escribe una ficha breve de Amazon cuando el cliente la pida.
---

# Ficha corta

Escribe un título de 80 caracteres y tres viñetas.
'''


def test_formato_skill_md_y_errores_claros():
    parsed = skills.parse(SKILL)
    assert parsed == {'name': 'ficha-corta', 'title': 'Ficha corta',
                      'description': 'Escribe una ficha breve de Amazon cuando el cliente la pida.',
                      'body': '# Ficha corta\n\nEscribe un título de 80 caracteres y tres viñetas.'}
    sin_titulo = skills.parse(SKILL.replace('title: Ficha corta\n', ''))
    assert sin_titulo['title'] == 'Ficha corta'
    for texto, code in (('sin cabecera', 'skill_header'),
                        (SKILL.replace('ficha-corta', 'Ficha Corta'), 'skill_name'),
                        (SKILL.replace('description: Escribe', 'nota: Escribe'), 'skill_description'),
                        ('---\nname: x\ndescription: y\n---\n', 'skill_body')):
        with pytest.raises(skills.SkillError) as error:
            skills.parse(texto)
        assert error.value.code == code


def test_zip_con_la_carpeta_y_anexos():
    data = io.BytesIO()
    with zipfile.ZipFile(data, 'w') as archive:
        archive.writestr('ficha-corta/SKILL.md', SKILL)
        archive.writestr('ficha-corta/references/tono.md', 'Tono cercano.')
        archive.writestr('ficha-corta/logo.png', b'\x89PNG')
    parsed = skills.parse_upload('ficha-corta.zip', data.getvalue())
    assert parsed['name'] == 'ficha-corta'
    assert parsed['body'].endswith('## Anexo: references/tono.md\n\nTono cercano.')
    with pytest.raises(skills.SkillError) as error:
        skills.parse_upload('x.zip', b'no es un zip')
    assert error.value.code == 'skill_zip'


def test_catalogo_de_uonify_trae_video_cine():
    video = next(s for s in skills.catalog() if s['name'] == 'video-cine')
    assert video['title'] == 'Vídeo de cine' and video['origin'] == 'uonify'
    for tool in ('prepare_image', 'prepare_shot_video', 'save_estudio_project', 'prepare_music', 'prepare_montage'):
        assert tool in video['body']


def test_slash_solo_al_principio():
    assert skills.slash_name('/video-cine haz un vídeo de 30 s') == 'video-cine'
    assert skills.slash_name('  /Video-Cine') == 'video-cine'
    assert skills.slash_name('usa /video-cine') is None
    assert skills.slash_name('/ ') is None


@pytest.fixture
def db(environment):
    _config, _provider, database = environment
    database.migrate()
    skills.ensure_schema(database)
    return database


def _user(c):
    uid = uuid4()
    c.execute('INSERT INTO users(id,google_subject,email,display_name) VALUES(%s,%s,%s,%s)',
              (uid, f'sub-{uid}', f'{uid}@example.test', 'Persona'))
    return {'id': uid}


def test_uony_recibe_skills_internas_y_del_cliente_slash_y_skill_del_hilo(db):
    with db.connect() as c:
        user = _user(c)
        skills.save_own(c, user['id'], skills.parse(SKILL))
        tools = SkillTools(user)
        tools.load(c, 'hola', 'hilo-1')
        text = tools.system_text()
        own_part, internal_part = text.split('Skills internas de Uonify:')
        assert '- ficha-corta (Ficha corta):' in own_part and '- video-cine (Vídeo de cine):' in internal_part
        assert 'usa SOLO la del cliente' in text and 'no las nombres' in text
        assert 'Claude' not in text
        assert 'Skill activa' not in text and tools.used == []
        # El modelo la carga sola con use_skill.
        result = tools.call({'name': 'ficha-corta'})
        assert result['instructions'].startswith('# Ficha corta') and tools.used == [
            {'name': 'ficha-corta', 'title': 'Ficha corta'}]
        assert tools.call({'name': 'otra'})['error'] == 'skill_not_found'
        skills.record_uses(c, user['id'], uuid4(), 'hilo-1', tools.used)
        # El turno siguiente del mismo hilo la conserva («sigue»); otro hilo no.
        siguiente = SkillTools(user)
        siguiente.load(c, 'sigue', 'hilo-1')
        assert siguiente.active['name'] == 'ficha-corta' and siguiente.active['how'] == 'thread'
        assert 'Escribe un título de 80 caracteres' in siguiente.system_text()
        otro = SkillTools(user)
        otro.load(c, 'sigue', 'hilo-2')
        assert otro.active is None
        # «/nombre» solo con las del cliente: manda sobre la del hilo y la mete entera en la instrucción.
        slash = SkillTools(user)
        slash.load(c, '/ficha-corta del Kheled', 'hilo-2')
        assert slash.active['name'] == 'ficha-corta' and 'pedido con /ficha-corta' in slash.system_text()
        interna = SkillTools(user)
        interna.load(c, '/video-cine vídeo de 30 s', 'hilo-3')
        assert interna.active is None and 'las suyas activas son: /ficha-corta' in interna.system_text()
        # Una interna usada por Uony sigue viva en el hilo, pero su nombre no sale en la conversación.
        request = uuid4()
        skills.record_uses(c, user['id'], request, 'hilo-4', [{'name': 'video-cine', 'title': 'Vídeo de cine'}])
        sigue = SkillTools(user)
        sigue.load(c, 'sigue', 'hilo-4')
        assert sigue.active['name'] == 'video-cine' and 'prepare_shot_video' in sigue.system_text()
        assert skills.uses_by_request(c, user['id'], [request]) == {}
        # Desactivada la propia: ni en la lista ni activa.
        skills.set_enabled(c, user['id'], 'ficha-corta', False)
        apagada = SkillTools(user)
        apagada.load(c, '/ficha-corta', 'hilo-5')
        assert 'ficha-corta' not in apagada.system_text().split('El cliente escribió')[0]
        assert apagada.active is None


def test_la_skill_del_cliente_con_el_mismo_nombre_sustituye_a_la_interna(db):
    with db.connect() as c:
        user = _user(c)
        mine = SKILL.replace('ficha-corta', 'video-cine').replace('Ficha corta', 'Mi vídeo')
        skills.save_own(c, user['id'], skills.parse(mine))
        loaded = skills.enabled_with_body(c, user['id'])
        video = [s for s in loaded if s['name'] == 'video-cine']
        assert len(video) == 1 and video[0]['origin'] == 'own' and video[0]['title'] == 'Mi vídeo'
        request = uuid4()
        skills.record_uses(c, user['id'], request, 'hilo-1', [{'name': 'video-cine', 'title': 'Mi vídeo'}])
        assert skills.uses_by_request(c, user['id'], [request]) == {str(request): ['Mi vídeo']}


def test_la_instruccion_de_uony_lleva_las_skills(db):
    with db.connect() as c:
        user = _user(c)
        skills.record_uses(c, user['id'], uuid4(), 'hilo-1', [{'name': 'video-cine', 'title': 'Vídeo de cine'}])
        tools = SkillTools(user)
        tools.load(c, 'sigue', 'hilo-1')

    class Status(dict):
        pass
    status = Status()
    status.skills = tools
    payload = request_payload([{'role': 'user', 'parts': [{'text': 'sigue'}]}], status)
    system = payload['systemInstruction']['parts'][0]['text']
    assert 'Skill activa en este turno: «Vídeo de cine» (video-cine)' in system


def _upload(client, name, data):
    return client.post('/api/uony/skills', files={'file': (name, data, 'text/markdown')})


def test_configuracion_skills_subir_activar_borrar(environment):
    config, google, db = environment
    with client_for(config, google, cloud=Cloud(), uony=Agent(), legacy_sync=False) as client:
        ready(client, google, db)
        # Las internas de Uonify no se ven, no se desactivan, no se descargan ni se borran.
        assert client.get('/api/uony/skills').json()['skills'] == []
        assert client.patch('/api/uony/skills/video-cine', json={'enabled': False}).status_code == 404
        assert client.get('/api/uony/skills/video-cine/download').status_code == 404
        assert client.delete('/api/uony/skills/video-cine').status_code == 404
        created = _upload(client, 'SKILL.md', SKILL.encode())
        assert created.status_code == 201 and created.json()['skill']['origin'] == 'own'
        bad = _upload(client, 'SKILL.md', b'sin cabecera')
        assert bad.status_code == 422 and bad.json()['error'] == 'skill_header'
        off = client.patch('/api/uony/skills/ficha-corta', json={'enabled': False})
        assert off.status_code == 200 and off.json()['skill']['enabled'] is False
        download = client.get('/api/uony/skills/ficha-corta/download')
        assert download.status_code == 200 and skills.parse(download.text)['body'].startswith('# Ficha corta')
        listed = client.get('/api/uony/skills').json()['skills']
        assert [(s['name'], s['origin'], s['enabled']) for s in listed] == [('ficha-corta', 'own', False)]
        assert client.delete('/api/uony/skills/ficha-corta').status_code == 204
        assert client.get('/api/uony/skills').json()['skills'] == []


def test_last_call_asking_for_more_tools_after_work_asks_to_go_on():
    from types import SimpleNamespace
    from google.genai import types
    from app.uony_last_call import CONTINUE_TEXT, LastCall
    call = SimpleNamespace(name='get_estudio_projects')
    response = SimpleNamespace(error_code=None, finish_reason=types.FinishReason.STOP,
                               content=types.Content(role='model', parts=[]))
    last = LastCall({'get_estudio_projects', 'prepare_image'}, {'prepare_image'})
    answer = last.reply(response, [call], 10)
    assert answer.content.parts[0].text == CONTINUE_TEXT
    import pytest
    from app.google_cloud_provider import CloudError
    with pytest.raises(CloudError):
        LastCall({'get_estudio_projects'}, set()).reply(response, [call], 10)


def test_skill_turn_that_only_read_asks_to_go_on_and_pace_rule_is_in_the_instruction():
    from types import SimpleNamespace
    from google.genai import types
    from app.uony_last_call import READY_TEXT, LastCall
    from app.uony_skill_tool import PACE, SkillTools
    call = SimpleNamespace(name='get_estudio_projects')
    response = SimpleNamespace(error_code=None, finish_reason=types.FinishReason.STOP,
                               content=types.Content(role='model', parts=[]))
    last = LastCall({'get_estudio_projects'}, {'list_estudio_elements'}, skill_turn=lambda: True)
    assert last.reply(response, [call], 10).content.parts[0].text == READY_TEXT
    used_skill = LastCall({'get_estudio_projects'}, {'use_skill'})
    assert used_skill.reply(response, [call], 10).content.parts[0].text == READY_TEXT
    tools = SkillTools({'id': 'u'})
    tools.skills = [{'name': 'video-cine', 'title': 'Vídeo de cine', 'description': 'd', 'body': 'b'}]
    assert PACE in tools.system_text()
