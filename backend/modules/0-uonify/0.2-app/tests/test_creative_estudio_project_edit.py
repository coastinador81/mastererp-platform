"""Estudio · paso 7 (15-12-2026): Alargar, Recortar, Voz y música y Unir sobre un proyecto, en PostgreSQL real.

Las piezas se fingen como en test_creative_estudio_projects (cotizaciones con session_replication_role=replica) y su
estado, tipo y adopción se sustituyen: lo que se prueba es la lógica del proyecto y el montaje que se guarda.
"""
from types import SimpleNamespace

import pytest

from app import creative_estudio_project_edit as edit
from app import creative_estudio_projects as store
from app.creative_estudio_projects import ProjectError
from test_creative_estudio_projects import THREAD, _quote, _user, db, estados  # noqa: F401 (fixtures)

MIME = {'video': 'video/mp4', 'image': 'image/png', 'voice': 'audio/mpeg', 'music': 'audio/mpeg'}


class _Store:
    def __init__(self):
        self.records = {}

    def put(self, record):
        self.records[record['id']] = record


@pytest.fixture
def piezas(monkeypatch, estados):
    """quoteId → (tipo, listo). Por defecto un vídeo listo."""
    kinds = {}

    def status(c, user, row, now):
        ready = kinds.get(str(row['id']), ('video', True))[1]
        return {'quoteId': str(row['id']), 'status': 'ready' if ready else 'creating',
                'jobId': 'job-' + str(row['id'])[:8] if ready else None}

    monkeypatch.setattr(edit, 'quote_job_status', status)
    monkeypatch.setattr(store, 'quote_job_status', status)
    monkeypatch.setattr(edit, '_piece_kind', lambda snapshot: snapshot.get('kind', 'video'))
    original = edit._quote

    def quote(c, user_id, quote_id):
        row = dict(original(c, user_id, quote_id))
        row['quote_snapshot'] = {'kind': kinds.get(str(row['id']), ('video', True))[0]}
        return row

    monkeypatch.setattr(edit, '_quote', quote)
    monkeypatch.setattr(edit, 'clips_only_resolve_adopted_clip', lambda c, user_id, job_id: SimpleNamespace(
        receipt=SimpleNamespace(mime_type=MIME[next(k for q, (k, _r) in kinds.items() if job_id == 'job-' + q[:8])
                                               if any(job_id == 'job-' + q[:8] for q in kinds) else 'video'])))
    return kinds


def _project(c, user, scenes=2):
    uid = str(user['id'])
    return store.create_project(c, uid, THREAD, store.project_fields({'title': 'Anuncio del reloj'}),
                                [store.scene_fields(c, uid, {'title': f'Plano {n}'}) for n in range(1, scenes + 1)])


def test_alargar_recortar_voz_musica_y_unir(db, piezas):
    with db.connect() as c:
        user = _user(c)
        uid = str(user['id'])
        pid = _project(c, user)
        detail = store.project_detail(c, user, pid)
        first, second = detail['scenes']
        clip1, clip2, extra, voice, music = (_quote(c, user) for _ in range(5))
        piezas.update({str(clip1): ('video', True), str(clip2): ('video', True), str(extra): ('image', True),
                       str(voice): ('voice', True), str(music): ('music', True)})
        store.link_piece(c, uid, first['id'], clip1, 'video')
        store.link_piece(c, uid, second['id'], clip2, 'video')

        # Alargar: una imagen lista de la Biblioteca entra como tercera escena, ya elegida.
        edit.extend_with_piece(c, user, pid, {'quoteId': str(extra), 'title': 'Cierre con el logo'})
        detail = store.project_detail(c, user, pid)
        assert [s['title'] for s in detail['scenes']] == ['Plano 1', 'Plano 2', 'Cierre con el logo']
        assert detail['scenes'][2]['current']['kind'] == 'imagen'

        # Recortar la escena 2: de 1,5 s a 6 s.
        store.update_scene(c, uid, pid, second['id'],
                           store.scene_fields(c, uid, {'trim': {'inSec': 1.5, 'outSec': 6}}, partial=True))
        # Voz y música.
        edit.set_audio(c, user, pid, {'voiceQuoteId': str(voice), 'musicQuoteId': str(music)})
        detail = store.project_detail(c, user, pid)
        assert detail['scenes'][1]['trim'] == {'inSec': 1.5, 'outSec': 6.0}
        scenes = detail['scenes']
        assert detail['durationSec'] == scenes[0]['durationSec'] + 4.5 + scenes[2]['durationSec']
        assert (detail['voiceQuoteId'], detail['musicQuoteId']) == (str(voice), str(music))

        # Unir: un montaje con las 3 escenas en orden, el recorte, la voz y la música.
        montages = _Store()
        montage_id = edit.prepare_project_montage(c, user, pid, montages)
        record = montages.records[montage_id]
        assert [(p['kind'], p.get('trim')) for p in record['pieces']] == [
            ('video', None), ('video', [1.5, 6.0]), ('image', None), ('voice', None), ('music', None)]
        assert (record['userId'], record['state'], record['title']) == (uid, 'plan', 'Anuncio del reloj')
        assert store.project_detail(c, user, pid)['montageId'] == montage_id

        # Quitar el recorte y la música.
        store.update_scene(c, uid, pid, second['id'], store.scene_fields(c, uid, {'trim': None}, partial=True))
        edit.set_audio(c, user, pid, {'musicQuoteId': None})
        detail = store.project_detail(c, user, pid)
        assert detail['scenes'][1]['trim'] is None and detail['musicQuoteId'] is None
        assert detail['voiceQuoteId'] == str(voice)


def test_unir_exige_todas_las_escenas_listas_y_las_piezas_correctas(db, piezas):
    with db.connect() as c:
        user = _user(c)
        uid = str(user['id'])
        pid = _project(c, user)
        first = store.project_detail(c, user, pid)['scenes'][0]
        clip, creating, music = (_quote(c, user) for _ in range(3))
        piezas.update({str(clip): ('video', True), str(creating): ('video', False), str(music): ('music', True)})
        store.link_piece(c, uid, first['id'], clip, 'video')
        with pytest.raises(ProjectError) as error:
            edit.prepare_project_montage(c, user, pid, _Store())
        assert error.value.code == 'scene_not_ready' and 'escena 2' in error.value.message
        with pytest.raises(ProjectError) as error:
            edit.extend_with_piece(c, user, pid, {'quoteId': str(creating)})
        assert error.value.code == 'piece_not_ready'
        with pytest.raises(ProjectError) as error:
            edit.extend_with_piece(c, user, pid, {'quoteId': str(music)})
        assert error.value.code == 'piece_invalid'
        with pytest.raises(ProjectError) as error:
            edit.set_audio(c, user, pid, {'voiceQuoteId': str(music)})
        assert error.value.code == 'piece_invalid'
        other = _user(c)
        with pytest.raises(ProjectError) as error:
            edit.extend_with_piece(c, other, pid, {'quoteId': str(clip)})
        assert error.value.code == 'project_not_found'


@pytest.mark.parametrize('trim', [{'inSec': 3, 'outSec': 3.2}, {'inSec': -1, 'outSec': 4}, {'inSec': 2},
                                  {'inSec': True, 'outSec': 4}, 'todo', {'inSec': 0, 'outSec': 601}])
def test_recortes_no_validos(trim):
    with pytest.raises(ProjectError):
        store.trim_fields(trim)
