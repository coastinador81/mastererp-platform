"""Ida y vuelta del prefijo de salida Veo (condición del Consultor, 01-12-2026).

El storageUri que sale en el POST predictLongRunning de google_generation es EXACTAMENTE el ctx.expected_output_prefix
que hidrata el ClipsOnlyAdoptionLoader real del paso storage_adopt: op-scoped y único por intento. Piezas REALES:
claim_creative_step (INSERT del intento), ClipsOnlyContextLoader + _assemble_inputs del reader,
run_google_generation_once -> envelope v2 -> dispatch gate -> dispatch_once (inyección del storageUri),
ClipsOnlyAdoptionLoader.load, poll_veo_once, select_staged_video_output, run_google_adoption_once y adopt_from_staging.
Falsos: BD, Google y GCS. Un prefijo que no es el despachado falla cerrado por la vía que ya existe
(adoption_context_invalid), sin consultar a Google, y la tarjeta no dice «Sin vídeo». Con los tipos de psycopg
(uuid.UUID en users.id, request_operation_id y el id del intento) la ida y la vuelta siguen casando, y por el camino
legítimo el loader real deja consultar a Google (run_google_adoption_once) y listar el prefijo (adopt_from_staging)."""
from contextlib import nullcontext
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace
from urllib.parse import quote as url_quote
from uuid import NAMESPACE_URL, UUID, uuid4, uuid5

import pytest

import app.creative_execution_coordinator as coordinator
import app.creative_execution_rehydration as rehydration
import app.creative_google_dispatch_gate as dispatch_gate
import app.creative_google_envelope_v2 as envelope
import app.creative_google_generation_caller as caller
import app.creative_google_adoption_runner as runner
from app import creative_clips_only_clip_status as clip_status
from app.creative_adoption_reasons import video_absent, video_located
from app.creative_clips_only_adoption_loader import (ClipsOnlyAdoptionLoader,
                                                     ClipsOnlyAdoptionLoaderError)
from app.creative_clips_only_context_loader import ClipsOnlyContextLoader
from app.creative_clips_only_reader import ClipsOnlyLiveParts, _assemble_inputs
from app.creative_envelope_journal import _handle_receipt
from app.creative_provider_staging_list import select_staged_video_output
from app.creative_request_fingerprint import fingerprint, request_snapshot
from app.creative_veo_recovery import poll_veo_once
from app.creative_video_contracts import veo_request
from clips_only_ledger_fake import AdoptionLoader, GoogleSession, Ledger

HASH = 'a' * 64
PROJECT = 'uonify-757ec8c3ab3245ffa45d'
MODEL = 'veo-3.1-fast-generate-001'
BUCKET = 'uonify-estudio-pruebas'
BUCKET_META = {'name': BUCKET, 'location': 'US-CENTRAL1', 'versioning': {'enabled': True},
               'iamConfiguration': {'uniformBucketLevelAccess': {'enabled': True},
                                    'publicAccessPrevention': 'enforced'}}
OP_NAME = (f'projects/{PROJECT}/locations/us-central1/publishers/google/models/{MODEL}'
           f'/operations/1234567890123456789')
CLIP = '7364051092746829107/sample_0.mp4'   # forma del clip entregado: <dígitos>/sample_0.mp4


class Response:
    def __init__(self, status, body):
        self.status_code, self.body = status, body

    def json(self):
        return self.body

    def close(self):
        pass


class Session:
    def __init__(self, *answers):
        self.answers, self.calls = list(answers), []

    def request(self, method, url, **options):
        self.calls.append((method, url, options))
        return self.answers.pop(0)

    def close(self):
        pass


class NoGoogle:
    def __init__(self):
        self.calls = []

    def request(self, *a, **k):
        self.calls.append(a)
        raise AssertionError('no debe consultar a Google')


class Rows:
    def __init__(self, rows):
        self.rows = list(rows)

    def fetchone(self):
        return self.rows[0] if self.rows else None

    def fetchall(self):
        return list(self.rows)


class World:
    """Un job clips-only (google_generation -> storage_adopt) con su BD falsa mínima."""

    def __init__(self, settings, *, previous_attempts=0):
        self.settings = settings
        self.owner, self.job_id, self.gen_step, self.adopt_step = (str(uuid4()) for _ in range(4))
        self.operation_id, self.approval_id, self.quote_id = (str(uuid4()) for _ in range(3))
        self.previous_attempts = previous_attempts
        self.request = veo_request(PROJECT, MODEL, 'Una taza de café humeante sobre una mesa', duration_seconds=8)
        self.request_sha = fingerprint(self.request).sha256
        self.inserted = None          # fila que INSERTa claim_creative_step (el intento de la generación)
        self.parent_receipt = None    # recibo que persiste checkpoint_provider_returned

    def claim_connection(self):
        world = self

        class C:
            def execute(self, sql, params=()):
                if 'SELECT u.* FROM creative_execution_jobs' in sql or sql.lstrip().startswith('SELECT * FROM users'):
                    return Rows([{'id': world.owner, 'deletion_requested_at': None}])
                if 'SELECT j.*,s.step_id' in sql:
                    return Rows([{'id': world.job_id, 'step_id': world.gen_step, 'ordinal': 1,
                                  'kind': 'google_generation', 'depends_on': [], 'provider_call': True,
                                  'request_operation_id': world.operation_id, 'admission_id': str(uuid4()),
                                  'admission_sha256': HASH, 'input_claim_set_sha256': HASH,
                                  'input_claims': [], 'uonify_project_id': None, 'edit_recipe': None,
                                  'google_project_id': PROJECT}])
                if 'SELECT step_id,status' in sql:
                    return Rows([])
                if 'coalesce(max(attempt_no),0)' in sql:
                    return Rows([{'n': world.previous_attempts}])
                if 'INSERT INTO creative_execution_attempts' in sql:
                    (_u, _j, _s, attempt_id, attempt_no, *_rest) = params
                    world.inserted = {'id': attempt_id, 'attempt_no': attempt_no,
                                      'claim_lease_token': params[9], 'fence_epoch': params[13],
                                      'output_prefix': params[14]}
                    return Rows([{'lease_until': datetime.now(timezone.utc) + timedelta(seconds=90)}])
                if 'UPDATE creative_execution_steps' in sql or 'UPDATE creative_execution_jobs' in sql:
                    return Rows([{'ok': True}])
                raise AssertionError('SQL inesperada en el claim: ' + sql[:80])
        return C()

    def adoption_connection(self, *, parent_prefix=None):
        world = self

        class C:
            def execute(self, sql, params=()):
                if sql.lstrip().startswith('SELECT * FROM users'):
                    return Rows([{'id': world.owner, 'google_subject': 'google-sub-1'}])
                if 'FROM creative_execution_attempts' in sql and "status='succeeded'" in sql:
                    return Rows([{'id': world.inserted['id'],
                                  'output_prefix': parent_prefix or world.inserted['output_prefix'],
                                  'result_receipt': world.parent_receipt,
                                  'provider_started_at': datetime.now(timezone.utc) - timedelta(minutes=2)}])
                if 'FROM creative_execution_quotes' in sql:
                    return Rows([{'google_project_id': PROJECT, 'uonify_project_id': None,
                                  'quote_sha256': HASH, 'binding_sha256': HASH,
                                  'costs_snapshot_sha256': HASH}])
                raise AssertionError('SQL inesperada en la adopción: ' + sql[:80])
        return C()

    def restored(self, *, parent_operation=None):
        snapshot = request_snapshot(self.request)
        operation = {'operationId': self.operation_id, 'model': MODEL, 'endpoint': self.request.endpoint,
                     'requestSha256': self.request_sha, 'requestSnapshot': snapshot}
        gen = SimpleNamespace(step_id=self.gen_step, kind='google_generation',
                              request_operation_id=parent_operation or self.operation_id,
                              payload={'operation': operation, 'requestSnapshot': snapshot})
        adopt = SimpleNamespace(step_id=self.adopt_step, kind='storage_adopt',
                                request_operation_id=self.operation_id,
                                payload={'operationId': self.operation_id, 'requestSha256': self.request_sha,
                                         'sourceStepId': self.gen_step})
        return SimpleNamespace(job_id=self.job_id, approval_id=self.approval_id, quote_id=self.quote_id,
                               execution_graph_sha256=HASH, steps=(gen, adopt))

    def adopt_claim(self):
        return coordinator.CreativeAttemptClaim(
            self.owner, self.job_id, self.adopt_step, str(uuid4()), 1, str(uuid4()), 1,
            'storage_adopt', False, HASH, HASH)


class FakeJournal:
    def __init__(self):
        self.events = []

    def __getattr__(self, name):
        def record(*args, **kwargs):
            self.events.append((name, kwargs))
        return record


@pytest.fixture
def settings(monkeypatch):
    monkeypatch.setattr(coordinator, '_rollout_users', lambda s, a: ('x',))
    monkeypatch.setattr(coordinator, 'revalidate_admission_claims', lambda *a, **k: None)
    monkeypatch.setattr(coordinator, '_claim_snapshot', lambda c, o, r: ([], HASH))
    return SimpleNamespace(creative_execution_pilot_user_ids=(), creative_output_buckets=(BUCKET,),
                           creative_output_location='us-central1')


def _claim(world):
    claim = coordinator.claim_creative_step(world.claim_connection(), world.settings, 'w-1')
    assert claim.kind == 'google_generation' and claim.attempt_id == str(world.inserted['id'])
    return claim


def _dispatch(world, monkeypatch, claim):
    """La ida: context_loader real -> run_google_generation_once real -> POST capturado."""
    journal = FakeJournal()
    monkeypatch.setattr(caller, 'CreativeExecutionEnvelopeJournal', lambda *a, **k: journal)
    monkeypatch.setattr(envelope, 'validate_handoff_inputs', lambda *a, **k: None)
    monkeypatch.setattr(envelope, 'accepted_google_generation_handoff',
                        lambda *a, **k: SimpleNamespace(sha256='b' * 64))
    monkeypatch.setattr(dispatch_gate, 'require_current_preflight', lambda *a, **k: None)

    class Reader:  # read() sin BD: _assemble_inputs es la pieza pura del reader
        def read(self, c, cl, token_provider, now):
            live = ClipsOnlyLiveParts(catalog=None, preflight=SimpleNamespace(project=PROJECT),
                                      preflight_receipt=None, input_binding=None, output_bucket=BUCKET,
                                      allowed_buckets=(BUCKET,), allowed_output_buckets=(BUCKET,),
                                      identity=SimpleNamespace())
            return _assemble_inputs(
                cl, request=world.request, operation_id=world.operation_id, request_sha256=world.request_sha,
                approval_id=world.approval_id, execution_graph_sha256=HASH,
                quote_row={'uonify_project_id': None, 'google_project_id': PROJECT, 'quote_sha256': HASH,
                           'binding_sha256': HASH, 'costs_snapshot_sha256': HASH,
                           'limits_snapshot': {'maxDurationSeconds': 8, 'resolution': '720p'}},
                attempt_row=dict(world.inserted), live=live)

    loader = ClipsOnlyContextLoader(reader=Reader(), token_provider_factory=lambda: (lambda identity: 'tok'))
    session = Session(Response(200, {'permissions': ['storage.objects.create']}),
                      Response(200, {'name': OP_NAME}))
    result = caller.run_google_generation_once(
        SimpleNamespace(connect=lambda: nullcontext(object())), world.settings, claim,
        context_loader=loader, session=session, now=datetime.now(timezone.utc),
        gate_decider=lambda cl, sha: True)
    posts = [call for call in session.calls if call[0] == 'POST']
    assert len(posts) == 1 and posts[0][1].endswith(':predictLongRunning')
    returned = [kw for name, kw in journal.events if name == 'record_provider_returned']
    assert result.state == 'accepted' and returned[0]['provider_operation'] == OP_NAME
    world.parent_receipt = _handle_receipt('accepted', OP_NAME)   # lo que persiste checkpoint_provider_returned
    return posts[0][2]['json']['parameters']['storageUri']


def _adopt_ctx(world, monkeypatch, *, parent_operation=None, **kw):
    monkeypatch.setattr(rehydration, 'rehydrate_admitted_execution',
                        lambda *a, **k: world.restored(parent_operation=parent_operation))
    loader = ClipsOnlyAdoptionLoader(token_provider_factory=lambda: (lambda identity: 'tok'))
    return loader.load(world.adoption_connection(**kw), world.adopt_claim())


def _ready(monkeypatch, settings):
    world = World(settings)
    claim = _claim(world)
    _dispatch(world, monkeypatch, claim)
    return world, claim


def _other(world, claim, what):
    swap = {'attempt': (claim.attempt_id, str(uuid4())),
            'operation': (world.operation_id, str(uuid4())),
            'owner': (world.owner, str(uuid4())),
            'form': ('/provider/', '/provider/extra/')}[what]
    return world.inserted['output_prefix'].replace(*swap)


def test_storageuri_despachado_es_el_expected_output_prefix_de_la_adopcion(monkeypatch, settings):
    world = World(settings)
    claim = _claim(world)
    storage_uri = _dispatch(world, monkeypatch, claim)
    _authority, _fence, ctx = _adopt_ctx(world, monkeypatch)
    assert storage_uri == world.inserted['output_prefix'] == ctx.expected_output_prefix
    assert storage_uri == (f'gs://{BUCKET}/creative/staging/google/{world.owner}/{claim.attempt_id}'
                           f'/provider/{world.operation_id}/')
    assert ctx.operation_name == OP_NAME
    done = {'name': OP_NAME, 'done': True, 'response': {'raiMediaFilteredCount': 0, 'videos': [
        {'gcsUri': storage_uri + CLIP, 'mimeType': 'video/mp4'}]}}
    poll = poll_veo_once(ctx.project, ctx.model, ctx.operation_name, ctx.token,
                         Session(Response(200, done)), ctx.expected_output_prefix)
    assert poll.status == 'completed' and poll.outputs[0].uri == storage_uri + CLIP   # no output_invalid
    listing = {'items': [{'name': storage_uri[len(f'gs://{BUCKET}/'):] + CLIP, 'bucket': BUCKET}]}
    staged = select_staged_video_output(ctx.expected_output_prefix, ctx.token,
                                        Session(Response(200, BUCKET_META), Response(200, listing)),
                                        expected_location=ctx.expected_location)
    assert staged.uri == storage_uri + CLIP


def test_cada_intento_tiene_su_propio_prefijo_y_la_adopcion_no_acepta_otro(monkeypatch, settings):
    first = World(settings)
    _claim(first)
    second = World(settings, previous_attempts=1)            # mismo paso, 2.º intento (p. ej., tras un 429)
    second.owner, second.job_id, second.gen_step, second.operation_id = (
        first.owner, first.job_id, first.gen_step, first.operation_id)
    second_claim = _claim(second)
    assert second_claim.attempt_no == 2
    assert second.inserted['output_prefix'] != first.inserted['output_prefix']
    attempt_2 = str(uuid5(NAMESPACE_URL, f'uonify:creative-attempt:{first.job_id}:{first.gen_step}:2'))
    assert f'/{attempt_2}/provider/{first.operation_id}/' in second.inserted['output_prefix']
    storage_uri = _dispatch(second, monkeypatch, second_claim)
    assert _adopt_ctx(second, monkeypatch)[2].expected_output_prefix == storage_uri
    with pytest.raises(ClipsOnlyAdoptionLoaderError):
        _adopt_ctx(second, monkeypatch, parent_prefix=first.inserted['output_prefix'])


@pytest.mark.parametrize('what', ['attempt', 'operation', 'owner', 'form'])
def test_la_adopcion_rechaza_un_prefijo_que_no_es_el_despachado(monkeypatch, settings, what):
    world, claim = _ready(monkeypatch, settings)
    with pytest.raises(ClipsOnlyAdoptionLoaderError):
        _adopt_ctx(world, monkeypatch, parent_prefix=_other(world, claim, what))


def test_la_adopcion_rechaza_un_padre_que_liga_otra_operacion(monkeypatch, settings):
    world, _claim_ = _ready(monkeypatch, settings)
    with pytest.raises(ClipsOnlyAdoptionLoaderError):
        _adopt_ctx(world, monkeypatch, parent_operation=str(uuid4()))


@pytest.mark.parametrize('recovery', [False, True])
def test_el_rechazo_va_por_adoption_context_invalid_sin_consultar_a_google(monkeypatch, settings, recovery):
    world, claim = _ready(monkeypatch, settings)
    monkeypatch.setattr(rehydration, 'rehydrate_admitted_execution', lambda *a, **k: world.restored())
    marked = []
    monkeypatch.setattr(runner, 'assert_lease', lambda c, cl: {'claim': cl})
    monkeypatch.setattr(runner, 'mark_failed', lambda c, row, code: marked.append(code))
    bad = world.adoption_connection(parent_prefix=_other(world, claim, 'attempt'))
    database = SimpleNamespace(connect=lambda: nullcontext(bad))
    session = NoGoogle()
    loader = ClipsOnlyAdoptionLoader(token_provider_factory=lambda: (lambda identity: 'tok'))
    if recovery:   # recuperación por staging (recover_clip_from_staging_cli): mismo loader, mismo camino
        outcome = runner.adopt_from_staging(database, settings, world.adopt_claim(), context_loader=loader,
                                            session=session, clock=lambda: datetime.now(timezone.utc))
    else:
        outcome = runner.run_google_adoption_once(database, settings, world.adopt_claim(),
                                                  context_loader=loader, session=session)
    assert outcome.state == 'failed' and outcome.reasons == ('adoption_context_invalid',)
    assert marked == ['adoption_context_invalid'] and session.calls == []
    assert not video_absent('adoption_context_invalid') and not video_located('adoption_context_invalid')


class _LoaderQueAfirma(AdoptionLoader):
    def load(self, c, claim):
        raise ClipsOnlyAdoptionLoaderError('El prefijo del intento padre no es el storageUri de su despacho.')


@pytest.mark.parametrize('recovery', [False, True])
def test_la_tarjeta_queda_en_guardado_pendiente_y_nunca_dice_sin_video(recovery):
    """Runner, journal, coordinador y lectura de la tarjeta reales sobre la base 090 falsa de las pruebas."""
    now = datetime(2026, 12, 1, 12, 0, tzinfo=timezone.utc)
    user = {'id': '6f2c1d4e-8a3b-4c5d-9e0f-112233445566', 'google_subject': 'google-subject-dueno'}
    ledger = Ledger()
    quote = ledger.quote(user, 'estudio-clip:thread-1', now + timedelta(hours=20))
    job = ledger.authorize(quote)
    ledger.confirm(job, now - timedelta(minutes=10))
    ledger.generated(job, now - timedelta(minutes=9))
    if recovery:
        outcome = runner.adopt_from_staging(ledger.database(), None, ledger.claim_adoption(job),
                                            context_loader=_LoaderQueAfirma(), session=GoogleSession(),
                                            clock=lambda: now)
    else:
        outcome = runner.run_google_adoption_once(ledger.database(), None, ledger.claim_adoption(job),
                                                  context_loader=_LoaderQueAfirma(), session=GoogleSession())
    assert outcome.reasons == ('adoption_context_invalid',)
    assert ledger.adoption_codes(job) == [('failed', 'adoption_context_invalid')]
    status = clip_status.quote_job_status(ledger, user, ledger.quote_row(quote), now)['status']
    assert status == 'generated_delivery_failed'


def test_los_tipos_de_psycopg_no_dan_un_falso_positivo(monkeypatch, settings):
    """psycopg devuelve uuid.UUID en users.id, request_operation_id y el id del intento; claim_creative_step y el
    loader los pasan por str(), así que la ida y la vuelta siguen casando y la afirmación no frena el clip."""
    world = World(settings)
    owner, operation = UUID(world.owner), UUID(world.operation_id)
    untyped, typed = world.claim_connection, set()

    def claim_connection():
        inner = untyped()

        class C:
            def execute(self, sql, params=()):
                rows = inner.execute(sql, params)
                for row in rows.rows:
                    if isinstance(row, dict) and row.get('id') == world.owner:
                        row['id'] = owner
                        typed.add('users.id')
                    if isinstance(row, dict) and row.get('request_operation_id') == world.operation_id:
                        row['request_operation_id'] = operation
                        typed.add('request_operation_id')
                return rows
        return C()
    world.claim_connection = claim_connection
    claim = _claim(world)
    assert typed == {'users.id', 'request_operation_id'} and claim.user_id == world.owner
    assert isinstance(world.inserted['id'], UUID)      # el id del intento: el que lee la adopción, como de la BD
    storage_uri = _dispatch(world, monkeypatch, claim)
    _authority, _fence, ctx = _adopt_ctx(world, monkeypatch)
    assert storage_uri == world.inserted['output_prefix'] == ctx.expected_output_prefix


def test_camino_legitimo_el_loader_real_consulta_a_google_y_lista_el_prefijo(monkeypatch, settings):
    """Con el loader REAL, run_google_adoption_once llega a consultar la operación a Google y adopt_from_staging
    llega a listar EXACTAMENTE el prefijo despachado: la afirmación no frena el clip legítimo."""
    world = World(settings)
    storage_uri = _dispatch(world, monkeypatch, _claim(world))
    monkeypatch.setattr(rehydration, 'rehydrate_admitted_execution', lambda *a, **k: world.restored())
    monkeypatch.setattr(runner, 'CreativeExecutionEnvelopeJournal', lambda *a, **k: FakeJournal())
    loader = ClipsOnlyAdoptionLoader(token_provider_factory=lambda: (lambda identity: 'tok'))
    database = SimpleNamespace(connect=lambda: nullcontext(world.adoption_connection()))
    poll = Session(Response(200, {'name': OP_NAME}))                  # LRO en curso: sin done
    outcome = runner.run_google_adoption_once(database, settings, world.adopt_claim(), context_loader=loader,
                                              session=poll)
    assert outcome.state == 'pending' and len(poll.calls) == 1
    assert poll.calls[0][0] == 'POST' and poll.calls[0][2]['json'] == {'operationName': OP_NAME}
    staging = Session(Response(200, BUCKET_META), Response(200, {'items': []}))
    outcome = runner.adopt_from_staging(database, settings, world.adopt_claim(), context_loader=loader,
                                        session=staging, clock=lambda: datetime.now(timezone.utc))
    assert outcome.state == 'pending' and len(staging.calls) == 2
    listed = url_quote(storage_uri[len(f'gs://{BUCKET}/'):], safe='')
    assert f'?prefix={listed}&' in staging.calls[1][1]
