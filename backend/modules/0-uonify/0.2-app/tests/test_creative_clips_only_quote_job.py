"""Paso 5 del vídeo desde texto, ronda 2: la ruta GET …/quotes/{quoteId}/job y sus estados (hallazgos B5, H4 y H1).

La ruta de verdad con TestClient (sesión por cookie, lista piloto, hilo dedicado y la cotización atada al usuario y al
hilo) sobre la base falsa del motor 090 (clips_only_ledger_fake). Es red interna: la prueba de verdad es la del dueño
por la interfaz real.
"""
import ast
import inspect
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace
from urllib.parse import quote as escape

import pytest
import requests
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app import creative_clips_only_bootstrap as bootstrap
from app import creative_clips_only_clip_status as clip_status
from app import creative_clips_only_gate as gate
from app import creative_clips_only_quote_route as quote_route
from app import creative_google_adoption_runner as runner
from app import run_clips_only_worker
from app.creative_clips_only_clip_status import QUOTE_JOB_STATES
from app.creative_clips_only_confirmation import CONFIRMATION_SOURCE
from app.creative_provider_storage_import import ProviderStorageImportUnknown
from app.security import SESSION_COOKIE
from clips_only_ledger_fake import Ledger
from test_creative_adoption_video_proof import VIDEO, adopt, done, generated_job, raising

NOW = datetime(2026, 12, 1, 12, 0, tzinfo=timezone.utc)
USER = {'id': '6f2c1d4e-8a3b-4c5d-9e0f-112233445566', 'google_subject': 'google-subject-dueno'}
OTHER = {'id': '0b9d6c1a-2e3f-4a5b-8c7d-665544332211', 'google_subject': 'google-subject-otro'}
THREAD = 'estudio-clip:thread-1'
NOT_FOUND = {'error': 'status_not_found', 'message': 'No se encontró el clip.'}


class _Clock(datetime):
    @classmethod
    def now(cls, tz=None):
        return NOW


@pytest.fixture
def get(monkeypatch):
    """GET de la tarjeta: la ruta real con el reloj fijo; `user=None` va sin sesión."""
    monkeypatch.setattr(quote_route, 'datetime', _Clock)

    def get(ledger, quote_id, *, user=USER, thread=THREAD, pilot=(USER['id'], OTHER['id'])):
        app = FastAPI()
        app.include_router(quote_route.routes(
            SimpleNamespace(origin='http://testserver', creative_upload_pilot_user_ids=pilot), ledger.database()))
        client = TestClient(app)
        if user:
            client.cookies.set(SESSION_COOKIE, ledger.login(user))
        # Como la web: el hilo va con encodeURIComponent (':' pasa a %3A).
        return client.get(f'/api/uony/threads/{escape(thread, safe="")}/creative-clips/quotes/{quote_id}/job')
    return get


def test_outside_the_pilot_it_is_403_before_reading_any_quote(get):
    ledger = Ledger()
    quote = ledger.quote(USER, THREAD, NOW + timedelta(hours=1))
    response = get(ledger, quote, pilot=(OTHER['id'],))
    assert response.status_code == 403
    assert response.json()['detail'] == {'error': 'pilot_only',
                                         'message': 'El Estudio no está disponible para tu cuenta.'}
    assert [text.split(' FROM ')[1].split()[0] for text, _ in ledger.statements] == ['users']


@pytest.mark.parametrize('thread,quote_id', (('thread-1', None), (THREAD, 'no-es-un-uuid'), (THREAD, '123')),
                         ids=('hilo_del_chat', 'texto', 'numero'))
def test_without_the_estudio_prefix_or_with_a_quote_that_is_not_a_uuid_it_is_404_without_opening_the_base(
        get, thread, quote_id):
    ledger = Ledger()
    quote = ledger.quote(USER, THREAD, NOW + timedelta(hours=1))
    response = get(ledger, quote_id or quote, thread=thread)
    assert response.status_code == 404 and response.json()['detail'] == NOT_FOUND
    assert ledger.connections == 0


def test_the_read_is_bound_to_the_session_user_and_to_the_thread(get):
    ledger = Ledger()
    quote = ledger.quote(USER, THREAD, NOW + timedelta(hours=1))
    other_thread = 'estudio-clip:thread-2'
    assert get(ledger, quote, user=None).status_code == 401
    for response in (get(ledger, quote, thread=other_thread), get(ledger, quote, user=OTHER)):
        assert response.status_code == 404 and response.json()['detail'] == NOT_FOUND
    response = get(ledger, quote.upper())
    assert response.status_code == 200 and response.json() == {'quoteId': quote, 'status': 'quoted'}
    # La sesión pone el usuario y la ruta el hilo; el trabajo se busca con el mismo usuario.
    assert [params for text, params in ledger.statements if 'FROM creative_execution_quotes' in text] == [
        (USER['id'], quote, other_thread), (OTHER['id'], quote, THREAD), (USER['id'], quote, THREAD)]
    assert [params for text, params in ledger.statements if 'FROM creative_execution_approvals' in text] == [
        (USER['id'], quote)]


def test_without_a_job_the_quote_says_if_crear_can_still_approve_it(get):
    ledger = Ledger()
    current = ledger.quote(USER, THREAD, NOW + timedelta(minutes=1))
    late = ledger.quote(USER, THREAD, NOW)
    other_table = ledger.quote(USER, THREAD, NOW + timedelta(hours=1), table='0' * 64)
    assert get(ledger, current).json() == {'quoteId': current, 'status': 'quoted'}
    assert get(ledger, late).json() == {'quoteId': late, 'status': 'expired'}
    assert get(ledger, other_table).json() == {'quoteId': other_table, 'status': 'expired'}


H4 = (  # Vigencia de la cotización, confirmación (hace cuántos minutos y de quién) → estado.
    (timedelta(hours=1), None, CONFIRMATION_SOURCE, 'unconfirmed'),        # «Crear» repite authorize y confirma.
    (timedelta(0), None, CONFIRMATION_SOURCE, 'expired'),                  # Caducada: authorize daría 400.
    (-timedelta(hours=2), None, CONFIRMATION_SOURCE, 'expired'),
    (timedelta(hours=1), 59, CONFIRMATION_SOURCE, 'queued'),
    (timedelta(hours=1), 60, CONFIRMATION_SOURCE, 'queued'),               # La hora justa aún abre el gate.
    (timedelta(hours=1), 61, CONFIRMATION_SOURCE, 'failed'),               # Ya no la abre ni se renueva.
    (-timedelta(hours=2), 61, CONFIRMATION_SOURCE, 'failed'),              # Hubo confirmación: manda ella.
    (timedelta(hours=1), 5, 'model', 'failed'),                            # Sin el clic, el gate nunca abre.
    (timedelta(hours=1), -1, CONFIRMATION_SOURCE, 'unconfirmed'),          # Futura: aún no vale, no ha caducado.
    (-timedelta(minutes=1), -1, CONFIRMATION_SOURCE, 'expired'),
)


@pytest.mark.parametrize('expires,minutes,source,expected', H4)
def test_an_authorized_job_that_was_never_dispatched_says_whether_crear_still_works(
        get, expires, minutes, source, expected):
    ledger = Ledger()
    quote = ledger.quote(USER, THREAD, NOW + expires)
    job = ledger.authorize(quote)
    if minutes is not None:
        ledger.confirm(job, NOW - timedelta(minutes=minutes), source)
    response = get(ledger, quote)
    assert response.status_code == 200 and response.json()['status'] in QUOTE_JOB_STATES
    # `expired` nunca lleva jobId (la web de la tarjeta lo rechazaría); con trabajo, el resto siempre.
    assert response.json() == ({'quoteId': quote, 'status': 'expired'} if expected == 'expired'
                               else {'quoteId': quote, 'status': expected, 'jobId': job})
    assert all(text.startswith('SELECT ') for text, _ in ledger.statements)


@pytest.mark.parametrize('change,expected', (
    ({'status': 'running'}, 'creating'),
    ({'status': 'unknown'}, 'creating'),
    ({'status': 'failed'}, 'failed'),
    ({'status': 'cancelled'}, 'failed'),
    ({'status': 'succeeded'}, 'ready'),
    (None, 'generated_delivery_pending'),
))
def test_the_other_job_states_keep_their_meaning(get, change, expected):
    ledger = Ledger()
    quote = ledger.quote(USER, THREAD, NOW - timedelta(hours=1))  # Con trabajo en marcha, la caducidad ya no cuenta.
    job = ledger.authorize(quote)
    ledger.confirm(job, NOW - timedelta(hours=2))
    if change:
        ledger.jobs[job].update(change)
    else:
        ledger.generated(job, NOW - timedelta(hours=2))
    assert get(ledger, quote).json() == {'quoteId': quote, 'status': expected, 'jobId': job}


@pytest.mark.parametrize('age,expected', ((timedelta(minutes=20), 'creating'), (timedelta(hours=3), 'stalled')))
def test_a_job_creating_for_hours_reads_as_stalled(get, age, expected):
    """Boceto v3 (11-12-2026): la Biblioteca no promete «te aviso al terminar» de un trabajo atascado."""
    ledger = Ledger()
    quote = ledger.quote(USER, THREAD, NOW - timedelta(hours=1))
    job = ledger.authorize(quote)
    ledger.confirm(job, NOW - timedelta(minutes=30))
    ledger.jobs[job].update({'status': 'running', 'created_at': NOW - age})
    assert get(ledger, quote).json() == {'quoteId': quote, 'status': expected, 'jobId': job}


@pytest.mark.parametrize('google,expected', ((done(response={}), 'google_no_video'),
                                             (done(response={'videos': [VIDEO]}), 'generated_delivery_failed')),
                         ids=('google_sin_videos', 'video_localizado'))
def test_after_the_real_runner_the_route_only_says_the_video_exists_with_the_proof(get, monkeypatch, google, expected):
    monkeypatch.setattr(runner, 'import_generated_video_once', raising(ProviderStorageImportUnknown('sin GCS')))
    ledger = Ledger()
    quote, job = generated_job(ledger)
    adopt(ledger, job, google)  # Hasta el tope de intentos: claim_limit_reached en los dos casos.
    assert ledger.step(job, 'storage_adopt')['error_code'] == 'claim_limit_reached'
    assert get(ledger, quote).json() == {'quoteId': quote, 'status': expected, 'jobId': job}


def _worker_adoption_attempts():
    """El tope de intentos con que el worker arma la adopción (build_clips_only_real_handlers, F9(d))."""
    tree = ast.parse(inspect.getsource(bootstrap.build_clips_only_real_handlers))
    (value,) = [keyword.value.value for node in ast.walk(tree)
                if isinstance(node, ast.Call) and getattr(node.func, 'id', None) == 'GoogleAdoptionClaimHandler'
                for keyword in node.keywords if keyword.arg == 'max_attempts']
    return value


@pytest.mark.parametrize('cap', ('runner', 'worker'))
def test_without_network_to_google_the_route_never_says_that_google_gave_no_video(get, cap):
    """H1: la consulta de la operación se queda sin red en cada vuelta y el journal la reencola hasta
    claim_limit_reached, con el tope del runner y con el del worker. No hay prueba de que Google no diera el vídeo, y el
    operador aún puede recuperarlo (requeue_failed_internal_step): la tarjeta sigue «Guardado pendiente», con
    «Comprobar de nuevo», nunca «Sin vídeo»."""
    attempts = 3 if cap == 'runner' else _worker_adoption_attempts()
    ledger = Ledger()
    quote, job = generated_job(ledger)
    adopt(ledger, job, requests.ConnectionError('sin red'), attempts=attempts)
    assert ledger.adoption_codes(job) == ([('cancelled', 'veo_poll_network')] * (attempts - 1)
                                          + [('failed', 'claim_limit_reached')])
    assert ledger.step(job, 'storage_adopt')['error_code'] == 'claim_limit_reached'
    response = get(ledger, quote)
    assert response.status_code == 200
    assert response.json() == {'quoteId': quote, 'status': 'generated_delivery_failed', 'jobId': job}


def test_the_confirmation_window_and_source_are_the_ones_of_the_gate_that_spends():
    """El 090 abre el gasto con el gate que arma build_clips_only_real_handlers (run_clips_only_worker no cambia la
    ventana): la lectura usa la misma, y la misma fuente que escribe confirmations."""
    window = inspect.signature(bootstrap.build_clips_only_real_handlers).parameters['gate_max_age'].default
    assert clip_status._CONFIRMATION_MAX_AGE == window == gate._DEFAULT_MAX_AGE == timedelta(hours=1)
    assert 'gate_max_age' not in inspect.getsource(run_clips_only_worker)
    assert CONFIRMATION_SOURCE == gate._CLIENT_SOURCE == 'client_explicit'
