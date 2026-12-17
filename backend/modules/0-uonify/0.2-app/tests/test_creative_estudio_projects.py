"""Estudio · proyectos con escenas (11-12-2026): tablas, API y herramientas de Uony, sobre PostgreSQL real.

Usa el fixture `environment` (esquema desechable con toda la cadena de migraciones). Las cotizaciones de prueba se
insertan con session_replication_role=replica para no montar todo el motor 090: el estado de cada pieza se finge
con quote_job_status. La prueba de verdad es la de la interfaz real de ai-dev.
"""
from datetime import datetime, timedelta, timezone
from uuid import uuid4

import pytest
from psycopg.types.json import Jsonb

from app import creative_estudio_projects as store
from app.creative_estudio_project_tool import EstudioProjectTools, pop_scene, with_scene_params
from app.creative_estudio_projects import ProjectError

HEX = 'a' * 64
THREAD = 'hilo-chat-1'


def _user(c):
    uid = uuid4()
    c.execute('INSERT INTO users(id,google_subject,email,display_name) VALUES(%s,%s,%s,%s)',
              (uid, f'sub-{uid}', f'{uid}@example.test', 'Persona'))
    return {'id': uid}


def _element(c, user, name, kind='character'):
    eid = uuid4()
    c.execute('''INSERT INTO creative_elements (user_id,id,uonify_project_id,type,name,voice_prebuilt_id,
        is_real_person,consent_input_id) VALUES (%s,%s,NULL,%s,%s,NULL,false,NULL)''',
              (user['id'], eid, kind, name))
    return eid


def _quote(c, user):
    qid, now = uuid4(), datetime.now(timezone.utc)
    c.execute("SET LOCAL session_replication_role = replica")
    c.execute('''INSERT INTO creative_execution_quotes (id,user_id,issue_request_id,plan_id,thread_id,google_subject,
        google_project_id,plan_revision,source_plan_sha256,execution_snapshot_sha256,edit_recipe_sha256,
        input_manifest_sha256,request_group_sha256,limits_sha256,binding_sha256,costs_snapshot_sha256,quote_sha256,
        source_plan_snapshot,execution_snapshot,edit_recipe,input_manifest,limits_snapshot,quote_snapshot,
        max_total_usd,currency,created_at,expires_at)
        VALUES (%s,%s,%s,%s,%s,'s','p',1,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,1,'USD',%s,%s)''',
              (qid, user['id'], uuid4(), uuid4(), 'estudio-clip:' + THREAD, *[HEX] * 9,
               Jsonb({}), Jsonb({}), Jsonb({}), Jsonb([]), Jsonb({}), Jsonb({}), now, now + timedelta(hours=1)))
    c.execute("SET LOCAL session_replication_role = origin")
    return qid


@pytest.fixture
def db(environment):
    _config, _provider, database = environment
    database.migrate()
    store.ensure_schema(database)
    return database


@pytest.fixture
def estados(monkeypatch):
    status = {}
    monkeypatch.setattr(store, 'quote_job_status',
                        lambda c, user, row, now: {'quoteId': str(row['id']), 'status': status.get(str(row['id']), 'quoted')})
    return status


def test_proyecto_con_escenas_versiones_y_estados(db, estados):
    with db.connect() as c:
        user = _user(c)
        ana = _element(c, user, 'Ana')
        lampara = _element(c, user, 'Lámpara de mesa', 'product')
        uid = str(user['id'])
        scenes = [store.scene_fields(c, uid, {'title': 'Atardecer', 'direction': 'Ana enciende la lámpara',
                                              'durationSec': 8, 'elements': ['@Ana', '@LámparaDeMesa']}),
                  store.scene_fields(c, uid, {'title': 'Detalle', 'elements': [str(lampara)]}),
                  store.scene_fields(c, uid, {'title': 'Salón', 'durationSec': 6})]
        pid = store.create_project(c, uid, THREAD, store.project_fields({'title': 'Vídeo para la ficha',
                                                                         'productLabel': 'Lámparas'}), scenes)
        detail = store.project_detail(c, user, pid)
        assert (detail['sceneCount'], detail['durationSec'], detail['state']) == (3, 22, 'borrador')
        assert [e['name'] for e in detail['elements']] == ['Ana', 'Lámpara de mesa']
        s1, s2, s3 = detail['scenes']
        assert s1['elements'][0] == {'id': str(ana), 'type': 'character', 'name': 'Ana'}
        assert s1['state'] == 'pendiente' and s1['current'] is None

        img, v1, v2 = _quote(c, user), _quote(c, user), _quote(c, user)
        store.link_piece(c, uid, s1['id'], img, 'imagen')
        estados[str(img)] = 'ready'
        assert store.project_detail(c, user, pid)['scenes'][0]['state'] == 'imagen_lista'
        store.link_piece(c, uid, s1['id'], v1, 'video')
        estados[str(v1)] = 'running'
        d = store.project_detail(c, user, pid)
        assert d['state'] == 'creandose' and d['progress'] == {'done': 0, 'total': 3, 'creatingScene': 1}
        assert d['scenes'][0]['current']['threadId'] == THREAD
        store.link_piece(c, uid, s1['id'], v2, 'video')  # nueva versión: pasa a ser la elegida
        estados[str(v2)] = 'ready'
        d = store.project_detail(c, user, pid)
        chosen = [v['quoteId'] for v in d['scenes'][0]['versions'] if v['chosen']]
        assert chosen == [str(img), str(v2)] and d['progress']['done'] == 1
        store.choose_version(c, uid, pid, s1['id'], v1)
        assert store.project_detail(c, user, pid)['scenes'][0]['current']['quoteId'] == str(v1)

        store.reorder_scenes(c, uid, pid, [s3['id'], s1['id'], s2['id']])
        assert [s['title'] for s in store.project_detail(c, user, pid)['scenes']] == ['Salón', 'Atardecer', 'Detalle']
        store.delete_scene(c, uid, pid, s3['id'])
        assert [s['position'] for s in store.project_detail(c, user, pid)['scenes']] == [1, 2]
        store.add_scene(c, uid, pid, store.scene_fields(c, uid, {'title': 'Cierre'}), position=1)
        assert [s['title'] for s in store.project_detail(c, user, pid)['scenes']] == ['Cierre', 'Atardecer', 'Detalle']
        assert [p['title'] for p in store.list_projects(c, user)] == ['Vídeo para la ficha']
        store.delete_project(c, uid, pid)
        assert store.list_projects(c, user) == []


def test_ajeno_y_validacion(db, estados):
    with db.connect() as c:
        user, other = _user(c), _user(c)
        foreign = _element(c, other, 'Ana')
        uid = str(user['id'])
        pid = store.create_project(c, uid, THREAD, store.project_fields({'title': 'Mío'}))
        with pytest.raises(ProjectError) as error:
            store.project_detail(c, other, pid)
        assert error.value.code == 'project_not_found'
        with pytest.raises(ProjectError) as error:
            store.scene_fields(c, uid, {'title': 'X', 'elements': [str(foreign)]})
        assert error.value.code == 'element_not_found'
        with pytest.raises(ProjectError):
            store.scene_fields(c, uid, {'title': 'X', 'durationSec': 7})
        with pytest.raises(ProjectError):
            store.project_fields({'title': 'X', 'aspect': '4:3'})
        with pytest.raises(ProjectError):
            store.create_project(c, uid, 'estudio-clip:' + THREAD, {'title': 'X'})


def test_herramientas_de_uony_guardan_en_commit_y_enlazan_la_pieza(db, estados):
    with db.connect() as c:
        user = _user(c)
        _element(c, user, '@KheledAutomatic', 'product')  # en ai-dev el nombre guarda la @
    settings = type('S', (), {'creative_upload_pilot_user_ids': (str(user['id']),)})()
    tools = EstudioProjectTools(db, user, THREAD)
    assert tools.call('get_estudio_projects', {})['error'] == 'not_available'
    tools.enable(settings, user)
    result = tools.call('save_estudio_project', {
        'title': 'Reloj', 'aspectRatio': '16:9', 'scenes': [
            {'title': 'Muñeca', 'direction': 'Primer plano del reloj al sol', 'elements': ['@KheledAutomatic']},
            {'title': 'Esfera', 'direction': 'Macro de la esfera', 'durationSec': 6}]})
    assert result['prepared'] and result['projectNumber'] == 1 and result['durationSec'] == 14
    assert tools.call('get_estudio_projects', {})['count'] == 0  # nada escrito hasta finish()
    with db.connect() as c:
        tools.commit(c, user)
    tools = EstudioProjectTools(db, user, THREAD)
    tools.enable(settings, user)
    read = tools.call('get_estudio_projects', {})
    assert read['projects'][0]['scenes'][0]['elements'] == ['@KheledAutomatic']
    assert tools.call('use_estudio_scene', {'projectNumber': 1, 'scene': 9})['error'] == 'scene_not_found'
    used = tools.call('use_estudio_scene', {'projectNumber': 1, 'scene': 2})
    assert used['ok'] and used['aspectRatio'] == '16:9' and used['durationSec'] == 6
    assert tools.call('edit_estudio_scene', {'projectNumber': 1, 'scene': 1, 'durationSec': 4})['prepared']
    with db.connect() as c:
        quote = _quote(c, user)
        tools.commit(c, user, piece_kind='imagen', quote_id=str(quote))
        from app.creative_estudio_montage_tool import _scene_label
        assert _scene_label(c, user, quote) == 'Escena 2 · Esfera'  # la tarjeta de montaje la nombra así
        # El montaje que prepara Uony con escenas de un proyecto queda en ese proyecto (como «Unir»).
        from uuid import uuid4
        from app.creative_estudio_montage_tool import link_to_project
        montage = str(uuid4())
        link_to_project(c, user, montage, [{'kind': 'video', 'quoteId': str(quote)}, {'kind': 'music'}])
        assert str(c.execute('SELECT montage_id FROM creative_estudio_projects WHERE user_id=%s',
                             (str(user['id']),)).fetchone()['montage_id']) == montage
        link_to_project(c, user, str(uuid4()), [{'kind': 'video', 'quoteId': str(uuid4())}])  # ajena: no toca nada
        assert str(c.execute('SELECT montage_id FROM creative_estudio_projects WHERE user_id=%s',
                             (str(user['id']),)).fetchone()['montage_id']) == montage
    tools = EstudioProjectTools(db, user, THREAD)
    tools.enable(settings, user)
    scenes = tools.call('get_estudio_projects', {})['projects'][0]['scenes']
    assert scenes[0]['durationSec'] == 4
    assert scenes[1]['state'] == 'pieza esperando que el cliente pulse «Crear»'
    assert tools.call('save_estudio_project', {'title': 'X', 'aspectRatio': '16:9', 'scenes': [
        {'title': 'Y', 'direction': 'Z', 'elements': ['@NoExiste']}]})['error'] == 'element_not_found'


def test_la_escena_va_en_la_misma_llamada_de_la_pieza():
    from app.blender_tools import BusinessTools
    from app.creative_estudio_shot_video import TOOL_NAME as SHOT
    from app.creative_text_image_tool import TOOL_NAME as IMAGE
    names = {d['name']: d for d in BusinessTools.declarations}
    for tool in (IMAGE, SHOT):
        props = names[tool]['parameters']['properties']
        assert {'projectNumber', 'scene'} <= set(props)
        assert not {'projectNumber', 'scene'} & set(names[tool]['parameters']['required'])
    assert 'use_estudio_scene' not in names  # una sola llamada: ADK rechaza lotes con dos preparaciones
    assert pop_scene({'subject': 'x'}) == ({'subject': 'x'}, None)
    assert pop_scene({'subject': 'x', 'projectNumber': 1, 'scene': 2}) == (
        {'subject': 'x'}, {'projectNumber': 1, 'scene': 2})
    original = {'name': 'p', 'parameters': {'type': 'OBJECT', 'properties': {'a': {}}, 'required': ['a']}}
    with_scene_params(original)
    assert set(original['parameters']['properties']) == {'a'}
