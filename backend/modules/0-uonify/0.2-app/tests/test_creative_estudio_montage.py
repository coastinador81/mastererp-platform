"""Montaje del Estudio (11-12-2026): plan → contrato real de la Lambda, medidas, herramienta, ruta y ejecución."""
import importlib.util
import json
import struct
from dataclasses import replace
import zlib
from hashlib import sha256
from pathlib import Path
from types import SimpleNamespace
from uuid import uuid4

import pytest

from app import creative_estudio_montage_plan as plan
from app import creative_estudio_montage_runner as runner
from app.creative_estudio_media_probe import MediaProbeError, probe
from app.creative_estudio_montage_route import STALE_SECONDS, view
from app.creative_estudio_montage_tool import (MontageTools, montage_card, montage_reply, parse_montage_brief)

_CONTRATO = Path(__file__).resolve().parents[1] / 'lambdas' / 'uonify-dev-montaje' / 'contrato.py'
_spec = importlib.util.spec_from_file_location('contrato_montaje', _CONTRATO)
contrato = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(contrato)

HOST = f'https://{contrato.HOST_CUBO}'


def _piece(kind, seconds=None, ext=None, width=1280, height=720):
    return plan.MontagePiece(str(uuid4()), kind, sha256(kind.encode() + uuid4().bytes).hexdigest(), 1000,
                             ext or {'video': 'mp4', 'image': 'png'}.get(kind, 'mp3'), seconds, width, height)


def _event(pieces):
    gets = {p.asset_id: f'{HOST}/ejecuciones/estudio/x/{p.asset_id}?X-Amz-Signature=a' for p in pieces}
    puts = {path: f'{HOST}/ejecuciones/estudio/x/out/{path.rsplit("/", 1)[-1]}?X-Amz-Signature=b'
            for path in (plan.OUTPUT, plan.PROJECT, plan.RECEIPT)}
    return plan.montage_event(tuple(pieces), job_id=str(uuid4()), dispatch_id=str(uuid4()),
                              attempt_id=str(uuid4()), get_urls=gets, put_urls=puts)


def test_the_event_passes_the_real_lambda_contract_with_clips_image_voice_and_music():
    pieces = [_piece('video', 8.0), _piece('image'), _piece('video', 8.0), _piece('voice', 6.0), _piece('music', 30.0)]
    event, total = _event(pieces)
    assert contrato.validar(event) is event
    assert total == 19.0
    places = [c['params'] for c in event['controlDocument']['commands'] if c['id'] == 'timeline.place']
    assert [(p['track'], p['seconds']) for p in places] == [('V1', 0.0), ('V1', 8.0), ('V1', 11.0), ('A1', 0.0),
                                                            ('A2', 0.0)]
    assert places[-1]['duration'] == 19 * plan.TICKS            # la música se corta al final del vídeo
    gain = next(c for c in event['controlDocument']['commands'] if c['id'] == 'clip.audioGain')
    assert gain['params']['db'] == plan.MUSIC_DB_WITH_VOICE


def test_a_single_clip_is_a_valid_montage_and_a_vertical_clip_sets_a_vertical_canvas():
    event, total = _event([_piece('video', 8.0, width=720, height=1280)])
    contrato.validar(event)
    sequence = event['controlDocument']['commands'][0]['params']
    assert (sequence['width'], sequence['height'], total) == (720, 1280, 8.0)


@pytest.mark.parametrize('pieces', [
    [], [_piece('voice', 5.0)], [_piece('video', 8.0), _piece('music', 30.0), _piece('music', 30.0)],
    [_piece('video', None)], [_piece('video', 100.0), _piece('video', 100.0)],
])
def test_invalid_montages_fail_closed(pieces):
    with pytest.raises(plan.MontagePlanError):
        _event(pieces)


# --- Medidas --------------------------------------------------------------------------------------------------

def _png(width, height):
    def chunk(kind, data):
        return struct.pack('>I', len(data)) + kind + data + struct.pack('>I', zlib.crc32(kind + data))
    return b'\x89PNG\r\n\x1a\n' + chunk(b'IHDR', struct.pack('>IIBBBBB', width, height, 8, 2, 0, 0, 0)) + chunk(
        b'IEND', b'')


def _mp4(seconds, width, height):
    mvhd = b'\x00' * 4 + b'\x00' * 8 + struct.pack('>II', 1000, int(seconds * 1000)) + b'\x00' * 80
    tkhd = b'\x00' * 76 + struct.pack('>II', width << 16, height << 16)
    box = lambda kind, data: struct.pack('>I', 8 + len(data)) + kind + data  # noqa: E731
    return box(b'ftyp', b'isom') + box(b'moov', box(b'mvhd', mvhd) + box(b'trak', box(b'tkhd', tkhd)))


def test_probe_measures_mp4_mp3_and_images():
    assert probe('video/mp4', _mp4(8, 1280, 720)) == probe('video/mp4', _mp4(8, 1280, 720))
    measured = probe('video/mp4', _mp4(8, 1280, 720))
    assert (measured.seconds, measured.width, measured.height) == (8.0, 1280, 720)
    frame = bytes.fromhex('fffb9064') + b'\x00' * 413               # MPEG-1 Layer III, 128 kbps, 44,1 kHz
    assert probe('audio/mpeg', frame * 100).seconds == pytest.approx(100 * 1152 / 44100, rel=1e-6)
    assert probe('image/png', _png(720, 1280)).height == 1280
    for mime, data in (('video/mp4', b'nada'), ('audio/mpeg', b'\x00' * 50), ('image/png', b'xx'),
                       ('text/plain', b'hola')):
        with pytest.raises(MediaProbeError):
            probe(mime, data)


# --- Herramienta y tarjeta ------------------------------------------------------------------------------------

def test_the_brief_accepts_only_ready_piece_numbers_and_spanish_card_text():
    brief = parse_montage_brief({'pieces': [3, 1, 4], 'titleEs': 'Anuncio del reloj', 'summaryEs': 'Tres planos con voz y música.'})
    assert brief.pieces == (3, 1, 4)
    for bad in ({'pieces': [], 'titleEs': 'Tít', 'summaryEs': 'Resumen válido'},
                {'pieces': [1, 1], 'titleEs': 'Título', 'summaryEs': 'Resumen válido'},
                {'pieces': [13], 'titleEs': 'Título', 'summaryEs': 'Resumen válido'},
                {'pieces': [True], 'titleEs': 'Título', 'summaryEs': 'Resumen válido'},
                {'pieces': [1], 'titleEs': 'Título', 'summaryEs': 'Resumen válido', 'extra': 1}):
        with pytest.raises(ValueError):
            parse_montage_brief(bad)


def test_the_tool_is_closed_until_enabled_and_only_in_writing():
    tools = MontageTools('hilo-1', store=SimpleNamespace())
    args = {'pieces': [1], 'titleEs': 'Montaje', 'summaryEs': 'Un plano con música.'}
    assert tools.call(args, written=False)['error'] == 'written_only'
    assert tools.call(args, written=True)['error'] == 'pilot_only'
    tools.enable(SimpleNamespace(creative_upload_pilot_user_ids=('u1',)), {'id': 'u1'})
    assert tools.call(args, written=True)['prepared'] is True
    assert tools.call({**args, 'pieces': [2]}, written=True)['error'] == 'one_piece'


def test_the_card_is_card_safe_free_and_carries_only_an_opaque_token():
    pieces = [{'order': 1, 'kind': 'video', 'jobId': str(uuid4())}, {'order': 2, 'kind': 'music', 'jobId': str(uuid4())}]
    montage_id = str(uuid4())
    card = montage_card('estudio-clip:hilo-1', montage_id, 'Anuncio', 'Un plano con música.', pieces)
    # Regla de la base (uony_estudio_card_valid): maxEur y quoteId van juntos, los dos o ninguno.
    assert card['maxEur'] == '0' and card['quoteId'] == montage_id and card['meta']['format'] == 'Montaje'
    assert all(piece['jobId'] not in json.dumps(card) for piece in pieces)
    assert 'no tiene coste' in montage_reply('Un plano con música', pieces)
    # 17-12: la pieza de una escena se nombra por su escena; la que no tiene escena sigue «Pieza N».
    named = [{**pieces[0], 'label': 'Escena 2 · Detalle de la esfera'}, pieces[1]]
    scenes = montage_card('estudio-clip:hilo-1', montage_id, 'Anuncio', 'Un plano con música.', named)['scenes']
    assert [s['subtitle'] for s in scenes] == ['Escena 2 · Detalle de la esfera', 'Pieza 2']


# --- Estado y ejecución ---------------------------------------------------------------------------------------

def test_a_lost_run_is_reported_as_failed_so_it_can_be_retried():
    assert view({'state': 'running', 'updatedAt': 0})['state'] == 'failed'
    import time
    assert view({'state': 'running', 'updatedAt': time.time()})['state'] == 'running'
    assert STALE_SECONDS > 15 * 60


class _Store:
    def __init__(self, record):
        self.record = record

    def get(self, _id):
        return dict(self.record)

    def update(self, _id, **changes):
        self.record.update(changes)
        return dict(self.record)

    def release(self, _id):
        self.released = True


class _S3:
    def __init__(self, output):
        self.objects, self.output = {}, output

    def put_object(self, Bucket, Key, Body):
        assert Bucket == runner.BUCKET and Key.startswith(runner.PREFIX + '/')
        self.objects[Key] = Body

    def generate_presigned_url(self, op, Params, ExpiresIn):
        return f'https://{contrato.HOST_CUBO}/{Params["Key"]}?X-Amz-Signature={op}'

    def get_object(self, Bucket, Key):
        assert Key.endswith('/out/final.mp4')
        return {'Body': SimpleNamespace(read=lambda _n: self.output)}


class _Lambda:
    def __init__(self, ok=True):
        self.ok, self.events = ok, []

    def invoke(self, FunctionName, Payload):
        event = json.loads(Payload)
        contrato.validar(event)
        self.events.append(event)
        body = json.dumps({'ok': self.ok, 'estado': 'completed' if self.ok else 'failed'}).encode()
        return {'Payload': SimpleNamespace(read=lambda: body)}


class _Session:
    """Google Cloud Storage falso: create-only (ifGenerationMatch=0) como el de verdad."""

    def __init__(self, taken=(), status=None):
        self.taken, self.status, self.uploads = set(taken), status, []

    def post(self, url, params, headers, data, timeout):
        self.uploads.append((url, params['name'], headers['Content-Type'], len(data)))
        assert params['ifGenerationMatch'] == '0' and headers['Authorization'] == 'Bearer c'
        if self.status:
            return SimpleNamespace(status_code=self.status)
        if params['name'] in self.taken:
            return SimpleNamespace(status_code=412)
        return SimpleNamespace(status_code=200, json=lambda: {'name': params['name'], 'generation': '77'})


def _adopted(monkeypatch, files):
    from app.creative_storage_contracts import StorageReceipt
    adopted = []
    for (kind, mime, data) in files:
        receipt = StorageReceipt('bucket-cliente', f'obj/{uuid4()}', 1, mime, len(data), sha256(data).hexdigest())
        adopted.append(({'kind': kind, 'jobId': str(uuid4())}, SimpleNamespace(receipt=receipt, asset_id=str(uuid4()))))
    by_name = {found.receipt.name: data for (_p, found), (_k, _m, data) in zip(adopted, files)}
    monkeypatch.setattr(runner, 'download_verified', lambda receipt, token, session: by_name[receipt.name])
    return adopted


def test_run_montage_uploads_measured_pieces_invokes_the_engine_and_saves_to_the_client_cloud(monkeypatch):
    frame = bytes.fromhex('fffb9064') + b'\x00' * 413
    adopted = _adopted(monkeypatch, [('video', 'video/mp4', _mp4(8, 1280, 720)), ('image', 'image/png', _png(1280, 720)),
                                     ('music', 'audio/mpeg', frame * 1200)])
    monkeypatch.setattr(runner, 'today', lambda: '2026-12-16')
    pieces = [piece for piece, _found in adopted]
    store, s3, lam = _Store({'id': str(uuid4()), 'title': 'Anuncio del reloj', 'pieces': pieces}), _S3(b'mp4' * 10), _Lambda()
    session = _Session(taken={'montaje/anuncio-del-reloj_2026-12-16.mp4'})
    result = runner.run_montage(record=store.record, adopted=adopted, cloud_token='c',
                                store=store, session=session, clients=(s3, lam))
    assert len(s3.objects) == 3 and len(lam.events) == 1
    assert result['seconds'] == 11.0
    assert result['cloud'] == {'bucket': 'bucket-cliente', 'name': 'montaje/anuncio-del-reloj_2026-12-16-2.mp4',
                               'generation': '77', 'size': 30}
    assert [u[1] for u in session.uploads] == ['montaje/anuncio-del-reloj_2026-12-16.mp4',
                                              'montaje/anuncio-del-reloj_2026-12-16-2.mp4']
    assert '/b/bucket-cliente/o' in session.uploads[0][0] and store.record['state'] == 'delivering'
    assert store.record['progress'] == {'piece': 3, 'of': 3, 'kind': 'music'}
    assert store.record['pieces'] == pieces  # el avance no pisa la lista de piezas del montaje
    assert {'piece': 3, 'pieces': 3, 'pieceKind': 'music'}.items() <= view(store.record).items()


def test_a_cloud_that_refuses_the_upload_asks_to_reconnect(monkeypatch):
    adopted = _adopted(monkeypatch, [('video', 'video/mp4', _mp4(8, 1280, 720))])
    store = _Store({'id': str(uuid4()), 'title': 'X'})
    with pytest.raises(runner.MontageRunError) as raised:
        runner.run_montage(record=store.record, adopted=adopted, cloud_token='c', store=store,
                           session=_Session(status=403), clients=(_S3(b'mp4'), _Lambda()))
    assert raised.value.code == 'reconnect'


def test_an_engine_failure_is_reported_without_delivering(monkeypatch):
    adopted = _adopted(monkeypatch, [('video', 'video/mp4', _mp4(8, 1280, 720))])
    store, session = _Store({'id': str(uuid4()), 'title': 'X'}), _Session()
    with pytest.raises(runner.MontageRunError):
        runner.run_montage(record=store.record, adopted=adopted, cloud_token='c',
                           store=store, session=session, clients=(_S3(b''), _Lambda(ok=False)))
    assert session.uploads == []


def test_a_ready_montage_in_the_cloud_offers_its_media_and_folder():
    saved = {'bucket': 'b-cliente', 'name': 'montaje/x_2026-12-16.mp4', 'generation': '1', 'project': 'p-1'}
    shown = view({'state': 'ready', 'cloud': saved, 'seconds': 12})
    assert shown['hasMedia'] is True and shown['fileId'] is None
    assert shown['folderUrl'] == 'https://console.cloud.google.com/storage/browser/b-cliente/montaje?project=p-1'
    assert view({'state': 'ready', 'fileId': 'drive1'})['hasMedia'] is False
    running = view({'state': 'running', 'updatedAt': 9e12, 'pieces': [{'kind': 'video'}],
                    'progress': {'piece': 1, 'of': 2, 'kind': 'video'}})
    assert (running['piece'], running['pieces'], running['pieceKind']) == (1, 2, 'video')


def test_a_piece_whose_drive_copy_is_pending_can_still_be_montaged():
    from app import creative_estudio_montage_tool as tool
    assert {'ready', 'generated_delivery_pending', 'generated_delivery_failed'} == set(tool._USABLE)


def test_montage_reply_wording():
    from app.creative_estudio_montage_tool import montage_reply
    one = montage_reply('Reloj', [{'kind': 'video'}])
    two = montage_reply('Reloj', [{'kind': 'image'}, {'kind': 'video'}, {'kind': 'music'}])
    assert 'Un solo plano.' in one and 'Uno' not in one
    assert 'Une 2 planos seguidos con la música debajo.' in two


def test_recortar_places_only_the_chosen_span_and_passes_the_lambda_contract():
    # Paso 7 (15-12-2026): una escena recortada de 2 s a 6,5 s entra con sourceIn/sourceOut y dura 4,5 s.
    first = _piece('video', 8.0)
    cut = replace(_piece('video', 8.0), trim_in=2.0, trim_out=6.5)
    event, total = _event([first, cut])
    assert contrato.validar(event) is event
    assert total == 12.5
    places = [c['params'] for c in event['controlDocument']['commands'] if c['id'] == 'timeline.place']
    assert 'sourceIn' not in places[0]
    assert (places[1]['seconds'], places[1]['sourceIn'], places[1]['sourceOut']) == (8.0, 2 * plan.TICKS,
                                                                                     round(6.5 * plan.TICKS))
    assert places[1]['duration'] == places[1]['sourceOut'] - places[1]['sourceIn']


def test_a_trim_beyond_the_clip_is_clamped_and_a_too_short_one_fails_closed():
    long_cut = replace(_piece('video', 6.0), trim_in=1.0, trim_out=9.0)
    _event_, total = _event([long_cut])
    assert total == 5.0
    with pytest.raises(plan.MontagePlanError):
        _event([replace(_piece('video', 6.0), trim_in=5.8, trim_out=6.0)])
