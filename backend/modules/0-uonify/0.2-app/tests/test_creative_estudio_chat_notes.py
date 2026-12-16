"""Estudio (16-12-2026): al unir un proyecto, Uony lo dice en la conversación y deja allí el vídeo unido."""
from app import creative_estudio_chat_notes as notes
from app import creative_estudio_project_edit as edit
from app import creative_estudio_projects as store
from test_creative_estudio_project_edit import _project, _Store, piezas  # noqa: F401 (fixtures)
from test_creative_estudio_projects import _quote, _user, db, estados  # noqa: F401 (fixtures)


def _ready_project(c, user, piezas):
    uid = str(user['id'])
    pid = _project(c, user)
    clips = []
    for scene in store.project_detail(c, user, pid)['scenes']:
        clip = _quote(c, user)
        piezas[str(clip)] = ('video', True)
        store.link_piece(c, uid, scene['id'], clip, 'video')
        clips.append(clip)
    voice = _quote(c, user)
    piezas[str(voice)] = ('voice', True)
    edit.set_audio(c, user, pid, {'voiceQuoteId': str(voice)})
    return pid, clips


def test_unir_deja_el_aviso_en_la_conversacion_abierta(db, piezas):
    notes.ensure_schema(db)
    with db.connect() as c:
        user = _user(c)
        c.execute("INSERT INTO uony_threads(user_id,id,title) VALUES(%s,'chat-abierto','Estudio')", (user['id'],))
        pid, clips = _ready_project(c, user, piezas)
        montage_id = edit.prepare_project_montage(c, user, pid, _Store(), 'estudio-clip:chat-abierto')
        [(thread, _at, message)] = notes.history(c, user)
        assert thread == 'chat-abierto'
        assert message['role'] == 'assistant'
        assert message['text'] == 'Estoy uniendo tus escenas de «Anuncio del reloj». Te dejo aquí el vídeo en cuanto esté.'
        card = message['estudioMontage']
        assert (card['montageId'], card['title'], card['withAudio']) == (montage_id, 'Anuncio del reloj', True)
        assert card['scenes'] == [{'title': 'Plano 1', 'kind': 'video', 'jobId': 'job-' + str(clips[0])[:8]},
                                  {'title': 'Plano 2', 'kind': 'video', 'jobId': 'job-' + str(clips[1])[:8]}]

    notes.settle(db, user, montage_id, 'ready')
    with db.connect() as c:
        [(_t, _a, message)] = notes.history(c, user)
        assert message['text'] == 'Ya he unido las escenas de «Anuncio del reloj». Aquí tienes el vídeo.'
        c.execute("UPDATE uony_threads SET deleted_at=now() WHERE user_id=%s AND id='chat-abierto'", (user['id'],))
        assert notes.history(c, user) == []


def test_sin_conversacion_valida_no_hay_aviso(db, piezas):
    notes.ensure_schema(db)
    with db.connect() as c:
        user = _user(c)
        other = _user(c)
        c.execute("INSERT INTO uony_threads(user_id,id,title) VALUES(%s,'ajeno','Otro')", (other['id'],))
        pid, _clips = _ready_project(c, user, piezas)
        edit.prepare_project_montage(c, user, pid, _Store(), 'ajeno')
        assert notes.history(c, user) == []


def test_textos_del_aviso():
    assert notes.text_of('X', 'failed').startswith('No he podido unir las escenas de «X»')
    assert notes.text_of('X', 'running').startswith('Estoy uniendo tus escenas de «X»')
