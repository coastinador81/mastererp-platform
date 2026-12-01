"""Paso 5 del vídeo desde texto, ronda 2: la tarjeta no dice «Tu vídeo se creó» de un vídeo que Google no dio (M1), ni
«Sin vídeo» de uno pagado que puede existir y recuperarse (H1): `google_no_video` solo con la prueba de que no lo dio.

Las pruebas pasan por el código que escribe cada motivo (el runner de adopción y, en las de punta a punta, el journal y
el coordinador de verdad), con Google, Cloud Storage y la base del motor 090 falsos (clips_only_ledger_fake), y después
por la lectura por cotización. Es red interna: la prueba de verdad es la del dueño por la interfaz real.
"""
import ast
import inspect
from contextlib import nullcontext
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace

import pytest
import requests

from app import creative_adoption_reasons as reasons
from app import creative_clips_only_clip_status as clip_status
from app import creative_execution_coordinator as coordinator
from app import creative_google_adoption_runner as runner
from app.creative_adoption_reasons import (STAGING_ABSENT_PAST_DEADLINE, VEO_POLL_OUTPUT_INVALID, VEO_RESULT_FAILED,
                                           video_absent, video_located)
from app.creative_clips_only_token_provider import ClipsOnlyTokenError
from app.creative_envelope_journal import (AdoptionRevisionConflict, CreativeExecutionEnvelopeJournal,
                                           EnvelopeJournalError)
from app.creative_execution_coordinator import CreativeAttemptClaim
from app.creative_provider_adoption_transport import (ProviderAdoptionTransportConflict,
                                                      ProviderAdoptionTransportError,
                                                      ProviderAdoptionTransportUnknown)
from app.creative_provider_storage_import import ProviderStorageImportError, ProviderStorageImportUnknown
from app.creative_storage_contracts import StorageReceipt
from app.creative_storage_transport import StorageTransportError
from clips_only_ledger_fake import (BUCKET, HASH, OPERATION, PREFIX, AdoptionLoader, GoogleSession, Ledger,
                                    Response, new_id)

NOW = datetime(2026, 12, 1, 12, 0, tzinfo=timezone.utc)
USER = {'id': '6f2c1d4e-8a3b-4c5d-9e0f-112233445566', 'google_subject': 'google-subject-dueno'}
THREAD = 'estudio-clip:thread-1'
VIDEO = {'mimeType': 'video/mp4', 'gcsUri': PREFIX + 'sample_0.mp4'}


def done(**body):
    return {'name': OPERATION, 'done': True, **body}


def generated_job(ledger):
    """Cotización autorizada y confirmada cuyo único POST a Veo salió (y se cobra): la adopción espera en la cola."""
    quote = ledger.quote(USER, THREAD, NOW + timedelta(hours=20))
    job = ledger.authorize(quote)
    ledger.confirm(job, NOW - timedelta(minutes=10))
    ledger.generated(job, NOW - timedelta(minutes=9))
    return quote, job


def adopt(ledger, job, *answers, attempts=3):
    """El worker reclama la adopción y corre el runner de verdad hasta que el paso sale de la cola. Cada vuelta hace
    una sola consulta de la operación, nunca otra generación: la respuesta de su vuelta o, después, la última."""
    outcomes = []
    while ledger.step(job, 'storage_adopt')['status'] == 'queued':
        session = GoogleSession(answers[min(len(outcomes), len(answers) - 1)])
        outcomes.append(runner.run_google_adoption_once(
            ledger.database(), None, ledger.claim_adoption(job), context_loader=AdoptionLoader(),
            session=session, max_attempts=attempts))
        ((method, url),) = session.calls
        assert method == 'POST' and url.endswith(':fetchPredictOperation')
    return outcomes


def card(ledger, quote):
    return clip_status.quote_job_status(ledger, USER, ledger.quote_row(quote), NOW)


@pytest.mark.parametrize('google', (done(response={}), done(response={'videos': []}), done(),
                                    done(response={'raiMediaFilteredCount': 0, 'videos': []})),
                         ids=('respuesta_vacia', 'lista_vacia', 'sin_respuesta', 'filtro_a_cero'))
def test_google_done_without_videos_is_google_no_video_and_never_a_saved_video(google):
    ledger = Ledger()
    quote, job = generated_job(ledger)
    outcomes = adopt(ledger, job, google)
    # Sin filtro RAI ni error, veo_completed_uris lo rechaza y el journal lo reencola hasta el tope de intentos.
    assert [outcome.reasons for outcome in outcomes] == [(VEO_POLL_OUTPUT_INVALID,)] * 3
    assert ledger.adoption_codes(job) == ([('cancelled', VEO_POLL_OUTPUT_INVALID)] * 2
                                          + [('failed', 'claim_limit_reached')])
    # La ruta vieja (jobs/{jobId}/status) sigue diciendo entrega fallida; la tarjeta del chat, no.
    assert clip_status._clip_status(ledger, USER, job, NOW) == 'generated_delivery_failed'
    assert card(ledger, quote) == {'quoteId': quote, 'status': 'google_no_video', 'jobId': job}


def test_a_finished_operation_without_videos_stays_proven_when_the_next_polls_get_no_answer():
    """Una operación terminada no cambia: la prueba queda en el intento que la vio, aunque los siguientes se queden sin
    red y el último solo guarde claim_limit_reached."""
    ledger = Ledger()
    quote, job = generated_job(ledger)
    adopt(ledger, job, done(response={'videos': []}), requests.ConnectionError('sin red'))
    assert ledger.adoption_codes(job) == [('cancelled', VEO_POLL_OUTPUT_INVALID), ('cancelled', 'veo_poll_network'),
                                          ('failed', 'claim_limit_reached')]
    assert card(ledger, quote) == {'quoteId': quote, 'status': 'google_no_video', 'jobId': job}


# H1 (ronda 2): sin respuesta de Google no hay prueba en ningún sentido. El coordinador da esos finales por recuperables
# (_REQUEUEABLE_ADOPTION_ERRORS, requeue_failed_internal_step), así que la tarjeta no dice «Sin vídeo»: sigue
# generated_delivery_failed («Guardado pendiente», con «Comprobar de nuevo») hasta que decidan el dueño y REA.
@pytest.mark.parametrize('google,reason', ((requests.ConnectionError('sin red'), 'veo_poll_network'),
                                           (Response({}, 503), 'veo_poll_http_503'),
                                           (Response({}, 404), 'veo_operation_not_found')),
                         ids=('sin_red', 'google_503', 'operacion_404'))
def test_a_poll_without_an_answer_never_says_that_google_gave_no_video(google, reason):
    ledger = Ledger()
    quote, job = generated_job(ledger)
    adopt(ledger, job, google)
    assert ledger.adoption_codes(job) == [('cancelled', reason)] * 2 + [('failed', 'claim_limit_reached')]
    assert card(ledger, quote) == {'quoteId': quote, 'status': 'generated_delivery_failed', 'jobId': job}


class TokenDown(AdoptionLoader):
    def load(self, c, claim):
        raise ClipsOnlyTokenError('No se pudo renovar el token del cliente.')


def test_a_token_that_could_not_be_renewed_never_says_that_google_gave_no_video():
    ledger = Ledger()
    quote, job = generated_job(ledger)
    outcome = runner.run_google_adoption_once(ledger.database(), None, ledger.claim_adoption(job),
                                              context_loader=TokenDown(), session=GoogleSession())
    assert outcome.reasons == ('adoption_context_unknown',)
    assert ledger.adoption_codes(job) == [('failed', 'adoption_context_unknown')]
    assert card(ledger, quote) == {'quoteId': quote, 'status': 'generated_delivery_failed', 'jobId': job}


def test_a_slow_render_that_runs_out_of_claims_never_says_that_google_gave_no_video():
    """El runner devuelve 'pending' sin escribir nada; el lease caduca y la recuperación lo reencola hasta su tope."""
    ledger = Ledger()
    quote, job = generated_job(ledger)
    while ledger.step(job, 'storage_adopt')['status'] == 'queued':
        outcome = runner.run_google_adoption_once(
            ledger.database(), None, ledger.claim_adoption(job), context_loader=AdoptionLoader(),
            session=GoogleSession({'name': OPERATION}))  # En curso: Google omite `done`.
        assert outcome.state == 'pending'
        ledger.lease_expired(job)
    assert ledger.adoption_codes(job) == ([('cancelled', 'pre_provider_interrupted')] * 2
                                          + [('failed', 'claim_limit_reached')])
    assert card(ledger, quote) == {'quoteId': quote, 'status': 'generated_delivery_failed', 'jobId': job}


def test_a_video_located_later_by_the_staging_recovery_wins_over_an_earlier_finish_without_videos():
    ledger = Ledger()
    quote, job = generated_job(ledger)
    adopt(ledger, job, done(response={'videos': []}))
    # El operador la reencola (requeue_failed_internal_step: claim_limit_reached es recuperable) y la recuperación por
    # staging encuentra dos clips bajo el prefijo: hay vídeo, aunque no adopte ninguno al azar.
    ledger.step(job, 'storage_adopt').update(status='queued', error_code=None)
    ledger.jobs[job].update(status='queued', error_code=None)
    two = {'items': [{'name': 'clips/sample_0.mp4'}, {'name': 'clips/1/sample_0.mp4'}]}
    runner.adopt_from_staging(ledger.database(), None, ledger.claim_adoption(job), session=GoogleSession(BUCKET, two),
                              context_loader=AdoptionLoader(started_at=NOW - timedelta(minutes=11)), clock=lambda: NOW)
    assert ledger.adoption_codes(job)[-1] == ('failed', 'staging_ambiguous')
    assert card(ledger, quote) == {'quoteId': quote, 'status': 'generated_delivery_failed', 'jobId': job}


@pytest.mark.parametrize('minutes,outcome_state,expected', ((11, 'failed', 'google_no_video'),
                                                            (5, 'pending', 'generated_delivery_pending')),
                         ids=('pasada_la_ventana', 'dentro_de_la_ventana'))
def test_staging_without_the_clip_is_google_no_video_only_after_the_render_window(minutes, outcome_state, expected):
    ledger = Ledger()
    quote, job = generated_job(ledger)
    session = GoogleSession(BUCKET, {'items': [{'name': 'clips/otro.json', 'bucket': BUCKET['name']}]})
    outcome = runner.adopt_from_staging(
        ledger.database(), None, ledger.claim_adoption(job), session=session, clock=lambda: NOW,
        context_loader=AdoptionLoader(started_at=NOW - timedelta(minutes=minutes)))
    assert outcome.state == outcome_state and [method for method, _ in session.calls] == ['GET', 'GET']
    if outcome_state == 'failed':
        assert ledger.adoption_codes(job) == [('failed', STAGING_ABSENT_PAST_DEADLINE)]
        assert clip_status._clip_status(ledger, USER, job, NOW) == 'generated_delivery_failed'
    assert card(ledger, quote) == {'quoteId': quote, 'status': expected, 'jobId': job}


@pytest.mark.parametrize('google', (
    done(response={'raiMediaFilteredCount': 1, 'raiMediaFilteredReasons': ['Filtro de contenido de prueba']}),
    done(error={'code': 3, 'status': 'INVALID_ARGUMENT'}),
), ids=('filtro_rai', 'error_de_la_operacion'))
def test_rai_or_an_operation_error_is_recorded_once_and_read_as_google_no_video(google):
    ledger = Ledger()
    quote, job = generated_job(ledger)
    (outcome,) = adopt(ledger, job, google)
    assert outcome.state == 'failed' and ledger.adoption_codes(job) == [('failed', VEO_RESULT_FAILED)]
    assert card(ledger, quote) == {'quoteId': quote, 'status': 'google_no_video', 'jobId': job}


def test_a_located_video_that_could_not_be_saved_stays_generated_delivery_failed(monkeypatch):
    monkeypatch.setattr(runner, 'import_generated_video_once', raising(ProviderStorageImportUnknown('sin GCS')))
    ledger = Ledger()
    quote, job = generated_job(ledger)
    adopt(ledger, job, done(response={'videos': [VIDEO]}))
    assert ledger.adoption_codes(job) == ([('cancelled', 'provider_import_unknown')] * 2
                                          + [('failed', 'claim_limit_reached')])
    assert card(ledger, quote) == {'quoteId': quote, 'status': 'generated_delivery_failed', 'jobId': job}


# Cada rama del runner, con un journal que anota el motivo tal como lo guarda (_code) y si antes marcó la adopción.
NO_BASE = SimpleNamespace(connect=nullcontext)
CLAIM = CreativeAttemptClaim(USER['id'], new_id(), new_id(), new_id(), 1, new_id(), 1, 'storage_adopt', False,
                             HASH, HASH)
RECEIPT = StorageReceipt(BUCKET['name'], 'creative/users/u/assets/a/clip.mp4', 1, 'video/mp4', 10, 'b' * 64)


def raising(error):
    def call(*args, **kwargs):
        raise error
    return call


def returning(value):
    return lambda *args, **kwargs: value


def recording_journal(recorded, finalize_error=None):
    class Journal:
        asset_draft_resolver = None

        def __init__(self, database, settings, *, kind, max_attempts):
            assert kind == 'storage_adopt'

        def record_adopting(self, authority, fence):
            recorded.append('adopting')

        def record_unknown(self, authority, fence, *, reason, detail=None):
            recorded.append(CreativeExecutionEnvelopeJournal._code(reason, detail))

        record_failed = record_unknown

        def record_succeeded(self, authority, fence, *, storage_receipts):
            raise finalize_error
    return Journal


def rejected_by_gcs():
    error = ProviderAdoptionTransportError('GCS rechazó la copia.')
    error.http_status, error.gcs_reason, error.gcs_location, error.gcs_location_type = 403, 'forbidden', None, None
    return error


AFTER_LOCATING = {  # El motivo que queda y qué falla después de tener el vídeo de Google bajo el prefijo.
    'provider_import_unknown': {'import': raising(ProviderStorageImportUnknown('x'))},
    'provider_object_invalid': {'import': raising(ProviderStorageImportError('x'))},
    'import_bucket_unknown': {'import': raising(StorageTransportError('x'))},
    'import_input_invalid': {'import': raising(ValueError('x'))},
    'adoption_request_invalid': {'request': raising(ValueError('x'))},
    'adoption_destination_conflict': {'adopt': raising(ProviderAdoptionTransportConflict('x'))},
    'adoption_unknown': {'adopt': raising(ProviderAdoptionTransportUnknown('x'))},
    'adoption_rejected:http_403:forbidden': {'adopt': raising(rejected_by_gcs())},
    'adoption_bucket_unknown': {'adopt': raising(StorageTransportError('x'))},
    'adoption_input_invalid': {'adopt': raising(ValueError('x'))},
    'adoption_unverifiable': {'adopt': returning(None)},
    'adoption_revision_conflict': {'finalize': AdoptionRevisionConflict('x')},
    'adoption_finalize_invalid': {'finalize': EnvelopeJournalError('x')},
}


@pytest.mark.parametrize('expected', sorted(AFTER_LOCATING))
def test_every_reason_written_after_locating_the_video_proves_it_exists(monkeypatch, expected):
    case, recorded = AFTER_LOCATING[expected], []
    monkeypatch.setattr(runner, 'CreativeExecutionEnvelopeJournal', recording_journal(recorded, case.get('finalize')))
    monkeypatch.setattr(runner, 'import_generated_video_once', case.get('import', returning(object())))
    monkeypatch.setattr(runner, 'provider_video_adoption_request', case.get('request', returning(object())))
    monkeypatch.setattr(runner, 'adopt_provider_video_once', case.get('adopt', returning(RECEIPT)))
    runner.run_google_adoption_once(NO_BASE, None, CLAIM, context_loader=AdoptionLoader(),
                                    session=GoogleSession(done(response={'videos': [VIDEO]})))
    assert recorded == ['adopting', expected] and video_located(expected) and not video_absent(expected)


BEFORE_LOCATING = {  # El motivo que queda, lo que contesta Google a la consulta y si prueba que no dio el vídeo.
    'veo_operation_not_found': (Response({}, 404), False),
    'veo_poll_http_500': (Response({}, 500), False),
    'veo_poll_network': (requests.ConnectionError('sin red'), False),
    'veo_poll_json': (Response(ValueError('no es JSON')), False),
    'veo_poll_name_mismatch:form_other:done_1': ({'name': 'operations/otra', 'done': True}, False),
    'veo_poll_input_invalid': (None, False),  # Sin token: no llega a consultar.
    VEO_POLL_OUTPUT_INVALID: (done(response={'videos': []}), True),
    VEO_RESULT_FAILED: (done(response={'raiMediaFilteredCount': 1}), True),
}


@pytest.mark.parametrize('expected', sorted(BEFORE_LOCATING))
def test_before_locating_the_video_only_a_finished_operation_proves_that_google_gave_none(monkeypatch, expected):
    recorded, (google, absent) = [], BEFORE_LOCATING[expected]
    monkeypatch.setattr(runner, 'CreativeExecutionEnvelopeJournal', recording_journal(recorded))
    loader = AdoptionLoader(token='') if expected == 'veo_poll_input_invalid' else AdoptionLoader()
    runner.run_google_adoption_once(NO_BASE, None, CLAIM, context_loader=loader, session=GoogleSession(google))
    assert recorded == [expected] and not video_located(expected) and video_absent(expected) is absent


@pytest.mark.parametrize('answers,expected,located', (
    ((Response({}, 503),), 'staging_list_unknown', False),
    ((BUCKET, Response({}, 400)), 'staging_list_invalid', False),
    ((BUCKET, {'items': [{'name': 'clips/sample_0.mp4'}, {'name': 'clips/1/sample_0.mp4'}]}),
     'staging_ambiguous', True),
), ids=('bucket_sin_verificar', 'listado_rechazado', 'dos_clips'))
def test_the_staging_recovery_only_proves_a_video_when_it_lists_one(monkeypatch, answers, expected, located):
    recorded = []
    monkeypatch.setattr(runner, 'CreativeExecutionEnvelopeJournal', recording_journal(recorded))
    runner.adopt_from_staging(NO_BASE, None, CLAIM, context_loader=AdoptionLoader(started_at=NOW),
                              session=GoogleSession(*answers), clock=lambda: NOW)
    assert recorded == [expected] and video_located(expected) is located and not video_absent(expected)


def test_every_reason_after_locating_the_video_is_a_shared_constant_that_proves_it():
    """Una rama nueva de _import_adopt_record tiene que registrar una constante de VIDEO_LOCATED_REASONS."""
    tree = ast.parse(inspect.getsource(runner))
    (function,) = [node for node in ast.walk(tree)
                   if isinstance(node, ast.FunctionDef) and node.name == '_import_adopt_record']
    values = [keyword.value for node in ast.walk(function) if isinstance(node, ast.Call)
              for keyword in node.keywords if keyword.arg == 'reason']
    assert len(values) >= 13 and all(isinstance(value, ast.Name) for value in values)
    names = {value.id for value in values} - {'label'}
    assert all(getattr(runner, name) == getattr(reasons, name) and video_located(getattr(reasons, name))
               for name in names)
    (label,) = [node.value for node in ast.walk(function) if isinstance(node, ast.Assign)
                and [target.id for target in node.targets if isinstance(target, ast.Name)] == ['label']]
    assert isinstance(label, ast.Name) and label.id == 'ADOPTION_REJECTED'


def test_the_runner_records_each_proof_by_its_shared_constant_and_never_copies_its_text():
    tree = ast.parse(inspect.getsource(runner))
    texts = {node.value for node in ast.walk(tree) if isinstance(node, ast.Constant) and isinstance(node.value, str)}
    assert not texts & (reasons.NO_VIDEO_REASONS | reasons.VIDEO_LOCATED_REASONS)
    used = {node.id for node in ast.walk(tree) if isinstance(node, ast.Name)}
    names = ('VEO_RESULT_FAILED', 'VEO_POLL_OUTPUT_INVALID', 'STAGING_ABSENT_PAST_DEADLINE')
    assert all(name in used and getattr(runner, name) == getattr(reasons, name) for name in names)
    assert reasons.NO_VIDEO_REASONS == {getattr(reasons, name) for name in names}


def test_the_proofs_survive_the_journal_cut_and_nothing_else_counts():
    assert video_located(CreativeExecutionEnvelopeJournal._code('adoption_rejected:http_400:' + 'x' * 200, None))
    for code in reasons.NO_VIDEO_REASONS:  # El journal guarda el motivo sin el detalle.
        assert video_absent(CreativeExecutionEnvelopeJournal._code(code, 'detalle')) and not video_located(code)
    for code in (None, '', 'claim_limit_reached', 'pre_provider_interrupted', 'admission_invalid',
                 'adoption_context_unknown', 'adoption_context_invalid', 'adoption_rejected_x', 'veo_poll_network',
                 'veo_poll_http_503', 'veo_operation_not_found', 'staging_list_unknown', 'staging_list_invalid'):
        assert not video_located(code) and not video_absent(code)


def test_nothing_the_coordinator_can_still_recover_reads_as_no_video():
    """Lo que el coordinador reencola, o deja reencolar al operador, no prueba que Google no diera el vídeo: la tarjeta
    no dice «Sin vídeo» de un clip pagado que aún se puede entregar (H1)."""
    recoverable = (*coordinator._REQUEUEABLE_ADOPTION_ERRORS, 'pre_provider_interrupted')
    assert 'claim_limit_reached' in recoverable and not any(video_absent(code) for code in recoverable)
