"""Base falsa del motor 090 para las pruebas de la lectura por cotización (paso 5 del vídeo desde texto, ronda 2).

Guarda en memoria sesiones, cotizaciones, trabajos, pasos, intentos y confirmaciones, y solo entiende las sentencias de
la ruta GET …/quotes/{quoteId}/job, de la lectura (creative_clips_only_clip_status) y del journal y el coordinador
cuando el runner de adopción registra un resultado: cualquier otra rompe la prueba. La recuperación de un lease
caducado es una réplica de su regla (`lease_expired`). Google y Cloud Storage también son falsos. Es red interna: la
prueba de verdad es la del dueño por la interfaz real.
"""
from contextlib import nullcontext
from types import SimpleNamespace
from uuid import uuid4

from app.creative_execution_coordinator import CreativeAttemptClaim, mark_failed
from app.creative_google_adoption_runner import AdoptionContext
from app.creative_google_generation_authority import GoogleGenerationAuthority, GoogleGenerationFence
from app.creative_price_table import price_table_sha256
from app.security import digest

HASH = 'a' * 64
VEO_PROJECT = 'uonify-757ec8c3ab3245ffa45d'
VEO_MODEL = 'veo-3.1-fast-generate-001'
OPERATION = (f'projects/{VEO_PROJECT}/locations/us-central1/publishers/google/'
             f'models/{VEO_MODEL}/operations/texto-1')
PREFIX = 'gs://uonify-estudio-pruebas/clips/'
BUCKET = {'name': 'uonify-estudio-pruebas', 'location': 'US-CENTRAL1', 'versioning': {'enabled': True},
          'iamConfiguration': {'uniformBucketLevelAccess': {'enabled': True}, 'publicAccessPrevention': 'enforced'}}


def new_id():
    return str(uuid4())


class Rows:
    def __init__(self, rows):
        self.rows = list(rows)

    def fetchone(self):
        return self.rows[0] if self.rows else None

    def fetchall(self):
        return list(self.rows)


class Ledger:
    """Una cuenta con sus cotizaciones y trabajos. `statements` guarda cada sentencia con sus parámetros."""

    def __init__(self):
        self.sessions, self.quotes, self.jobs, self.steps = {}, {}, {}, {}
        self.attempts, self.confirmations, self.statements = [], [], []
        self.connections = 0

    def database(self):
        def connect():
            self.connections += 1
            return nullcontext(self)
        return SimpleNamespace(connect=connect)

    # -- Lo que dejan el turno (cotización), authorize, confirmations y el worker ---------------------------------
    def login(self, user):
        token = 'sesion-' + new_id()
        self.sessions[digest(token)] = user
        return token

    def quote(self, user, thread_id, expires_at, table=None):
        quote_id = new_id()
        self.quotes[quote_id] = {'id': quote_id, 'user_id': user['id'], 'thread_id': thread_id,
                                 'expires_at': expires_at,
                                 'quote_snapshot': {'costs': [{'priceTableSha256': table or price_table_sha256()}]}}
        return quote_id

    def authorize(self, quote_id):
        """Aprobación y trabajo admitido: la generación en cola y la adopción retenida hasta que la generación acabe."""
        job_id = new_id()
        self.jobs[job_id] = {'id': job_id, 'user_id': self.quotes[quote_id]['user_id'], 'quote_id': quote_id,
                             'status': 'queued', 'error_code': None, 'lease_token': None}
        for kind, status in (('google_generation', 'queued'), ('storage_adopt', 'held')):
            step_id = new_id()
            self.steps[step_id] = {'job_id': job_id, 'step_id': step_id, 'kind': kind, 'status': status,
                                   'error_code': None, 'lease_token': None,
                                   'provider_call': kind == 'google_generation'}
        return job_id

    def confirm(self, job_id, confirmed_at, source='client_explicit'):
        self.confirmations.append({'user_id': self.jobs[job_id]['user_id'], 'job_id': job_id, 'source': source,
                                   'confirmed_at': confirmed_at})

    def step(self, job_id, kind):
        (step,) = [step for step in self.steps.values() if step['job_id'] == job_id and step['kind'] == kind]
        return step

    def _attempt(self, step, **values):
        attempt = {'user_id': self.jobs[step['job_id']]['user_id'], 'job_id': step['job_id'],
                   'step_id': step['step_id'], 'id': new_id(), 'error_code': None, 'admission_sha256': HASH,
                   'claim_set_sha256': HASH, 'provider_started_at': None, 'provider_returned_at': None,
                   'attempt_no': 1 + sum(item['step_id'] == step['step_id'] for item in self.attempts), **values}
        self.attempts.append(attempt)
        return attempt

    def generated(self, job_id, at):
        """El único POST a Veo salió y volvió (vídeo pedido y cobrado): la adopción pasa a la cola."""
        generation = self.step(job_id, 'google_generation')
        self._attempt(generation, status='succeeded', lease_token=None, fence_epoch=1,
                      provider_started_at=at, provider_returned_at=at)
        generation['status'] = 'succeeded'
        self.step(job_id, 'storage_adopt')['status'] = 'queued'

    def claim_adoption(self, job_id):
        """Lo que hace claim_creative_step con la adopción en cola: un intento nuevo en marcha, con su lease."""
        step, job = self.step(job_id, 'storage_adopt'), self.jobs[job_id]
        assert step['status'] == 'queued' and job['status'] == 'queued'
        lease = new_id()
        attempt = self._attempt(step, status='running', lease_token=lease)
        attempt['fence_epoch'] = attempt['attempt_no']
        step.update(status='running', lease_token=lease)
        job.update(status='running', lease_token=lease)
        return CreativeAttemptClaim(attempt['user_id'], job_id, step['step_id'], attempt['id'], attempt['attempt_no'],
                                    lease, attempt['fence_epoch'], 'storage_adopt', False, HASH, HASH)

    def lease_expired(self, job_id, max_claims=3):
        """Lo que hace recover_expired_creative_attempts (coordinador; max_claims=3 por defecto) con la adopción cuyo
        lease caducó sin resultado, como tras un 'pending' del runner: sin POST propio, el intento queda
        pre_provider_interrupted y el paso vuelve a la cola; en el tope, claim_limit_reached con el mark_failed de
        verdad. Réplica de su regla: la base falsa no entiende el SQL de la recuperación."""
        step = self.step(job_id, 'storage_adopt')
        (attempt,) = [item for item in self.attempts
                      if item['step_id'] == step['step_id'] and item['status'] == 'running']
        if attempt['attempt_no'] >= max_claims:
            mark_failed(self, attempt, 'claim_limit_reached')
            return
        attempt.update(status='cancelled', error_code='pre_provider_interrupted', lease_token=None)
        step.update(status='queued', error_code=None, lease_token=None)
        self.jobs[job_id].update(status='queued', error_code=None, lease_token=None)

    def adoption_codes(self, job_id):
        step = self.step(job_id, 'storage_adopt')
        return [(item['status'], item['error_code']) for item in self.attempts if item['step_id'] == step['step_id']]

    def quote_row(self, quote_id):
        quote = self.quotes[quote_id]
        return {key: quote[key] for key in ('id', 'expires_at', 'quote_snapshot')}

    # -- SQL -------------------------------------------------------------------------------------------------------
    def execute(self, sql, params=()):
        text, params = ' '.join(sql.split()), tuple(params)
        self.statements.append((text, params))
        for prefix, handler in _HANDLERS:
            if text.startswith(prefix):
                return Rows(handler(self, *params) or ())
        raise AssertionError('SQL inesperada: ' + text)

    def _session(self, token_hash):
        user = self.sessions.get(token_hash)
        return [user] if user else []

    def _quote(self, user_id, quote_id, thread_id=None):  # Sin hilo en el WHERE, no filtra por hilo.
        quote = self.quotes.get(quote_id)
        if quote and quote['user_id'] == user_id and thread_id in (None, quote['thread_id']):
            return [self.quote_row(quote_id)]

    def _job_of_quote(self, user_id, quote_id):
        return [{'id': job['id']} for job in self.jobs.values()
                if job['user_id'] == user_id and job['quote_id'] == quote_id]

    def _mine(self, user_id, job_id, kind=None):
        assert self.jobs[job_id]['user_id'] == user_id, 'Lectura de un trabajo de otro usuario.'
        return [step for step in self.steps.values() if step['job_id'] == job_id and kind in (None, step['kind'])]

    def _job_status(self, user_id, job_id):
        job = self.jobs.get(job_id)
        return [{'status': job['status']}] if job and job['user_id'] == user_id else []

    def _job_created_at(self, user_id, job_id):
        # Sin fecha en el trabajo, la lectura no lo declara atascado (`stalled`); un test la fija si lo necesita.
        job = self.jobs.get(job_id)
        return [{'created_at': job.get('created_at')}] if job and job['user_id'] == user_id else []

    def _generated(self, user_id, job_id):
        steps = {step['step_id'] for step in self._mine(user_id, job_id, 'google_generation')
                 if step['status'] == 'succeeded'}
        if any(item['step_id'] in steps and item['status'] == 'succeeded' and item['provider_started_at']
               for item in self.attempts):
            return [{'?column?': 1}]

    def _adopt_status(self, user_id, job_id):
        return [{'status': step['status']} for step in self._mine(user_id, job_id, 'storage_adopt')]

    def _confirmation(self, user_id, job_id):
        rows = sorted((item for item in self.confirmations if (item['user_id'], item['job_id']) == (user_id, job_id)),
                      key=lambda item: item['confirmed_at'], reverse=True)
        return [{'source': item['source'], 'confirmed_at': item['confirmed_at']} for item in rows[:1]]

    def _adopt_codes(self, user_id, job_id):
        steps = {step['step_id'] for step in self._mine(user_id, job_id, 'storage_adopt')}
        return [{'error_code': item['error_code']} for item in self.attempts if item['step_id'] in steps]

    def _seed(self, user_id, attempt_id):
        return [{'job_id': item['job_id'], 'step_id': item['step_id']} for item in self.attempts
                if (item['user_id'], item['id']) == (user_id, attempt_id)]

    def _lock(self, *params):
        return [{'?column?': 1}]

    def _lease(self, user_id, attempt_id, lease_token, fence_epoch):
        rows = []
        for item in self.attempts:
            if ((item['user_id'], item['id'], item['status'], item['lease_token'], item['fence_epoch'])
                    == (user_id, attempt_id, 'running', lease_token, fence_epoch)):
                step, job = self.steps[item['step_id']], self.jobs[item['job_id']]
                rows.append({**item, 'step_status': step['status'], 'job_status': job['status'], 'graph_snapshot': {},
                             'kind': step['kind'], 'step_provider_call': step['provider_call'],
                             'step_lease': step['lease_token'], 'job_lease': job['lease_token']})
        return rows

    def _end_attempt(self, status, code, user_id, job_id, step_id, attempt_no):
        (item,) = [item for item in self.attempts
                   if (item['user_id'], item['job_id'], item['step_id'], item['attempt_no'])
                   == (user_id, job_id, step_id, attempt_no)]
        item.update(status=status, error_code=code, lease_token=None)

    def _attempt_failed(self, *params):  # coordinator._mark_failed
        self._end_attempt('failed', *params)

    def _attempt_cancelled(self, *params):  # journal._retry: se reencola el paso
        self._end_attempt('cancelled', *params)

    def _step_failed(self, code, user_id, job_id, step_id):
        self._mine(user_id, job_id)
        self.steps[step_id].update(status='failed', error_code=code, lease_token=None)

    def _steps_blocked(self, user_id, job_id):
        for step in self._mine(user_id, job_id):
            if step['status'] in ('held', 'queued'):
                step.update(status='cancelled', error_code='blocked_by_failed')

    def _job_failed(self, code, user_id, job_id):
        self._mine(user_id, job_id)
        self.jobs[job_id].update(status='failed', error_code=code, lease_token=None)

    def _step_requeued(self, user_id, job_id, step_id):
        self._mine(user_id, job_id)
        self.steps[step_id].update(status='queued', error_code=None, lease_token=None)

    def _job_requeued(self, user_id, job_id):
        self._mine(user_id, job_id)
        self.jobs[job_id].update(status='queued', error_code=None, lease_token=None)


_HANDLERS = (
    ('SELECT users.* FROM users JOIN sessions', Ledger._session),
    ('SELECT id, expires_at, quote_snapshot FROM creative_execution_quotes', Ledger._quote),
    ('SELECT j.id FROM creative_execution_approvals a', Ledger._job_of_quote),
    ('SELECT status FROM creative_execution_jobs', Ledger._job_status),
    ('SELECT created_at FROM creative_execution_jobs', Ledger._job_created_at),
    ('SELECT 1 FROM creative_execution_steps g JOIN creative_execution_attempts a', Ledger._generated),
    ("SELECT status FROM creative_execution_steps WHERE user_id=%s AND job_id=%s AND kind='storage_adopt'",
     Ledger._adopt_status),
    ('SELECT source, confirmed_at FROM creative_execution_confirmations', Ledger._confirmation),
    ('SELECT a.error_code FROM creative_execution_attempts a', Ledger._adopt_codes),
    ('SELECT job_id,step_id FROM creative_execution_attempts', Ledger._seed),
    ('SELECT 1 FROM creative_execution_jobs WHERE', Ledger._lock),
    ('SELECT 1 FROM creative_execution_steps WHERE', Ledger._lock),
    ('SELECT a.*,s.status AS step_status', Ledger._lease),
    ("UPDATE creative_execution_attempts SET status='failed'", Ledger._attempt_failed),
    ("UPDATE creative_execution_attempts SET status='cancelled'", Ledger._attempt_cancelled),
    ("UPDATE creative_execution_steps SET status='failed'", Ledger._step_failed),
    ("UPDATE creative_execution_steps SET status='cancelled'", Ledger._steps_blocked),
    ("UPDATE creative_execution_steps SET status='queued'", Ledger._step_requeued),
    ("UPDATE creative_execution_jobs SET status='failed'", Ledger._job_failed),
    ("UPDATE creative_execution_jobs SET status='queued'", Ledger._job_requeued),
)


class Response:
    def __init__(self, body, status_code=200):
        self.body, self.status_code = body, status_code

    def json(self):
        if isinstance(self.body, Exception):
            raise self.body
        return self.body

    def close(self):
        pass


class GoogleSession:
    """Vertex y Cloud Storage, falsos: contestan en orden lo que da la prueba (un cuerpo, una Response o una excepción
    de red) y anotan cada llamada. Sin respuesta, rompen la prueba."""

    def __init__(self, *answers):
        self.answers, self.calls = list(answers), []

    def request(self, method, url, **options):
        self.calls.append((method, url.split('?')[0]))
        answer = self.answers.pop(0)
        if isinstance(answer, Exception):
            raise answer
        return answer if isinstance(answer, Response) else Response(answer)


class AdoptionLoader:
    """El context_loader de la adopción, falso: autoridad, fence y contexto salen del claim, como en clips-only."""

    def __init__(self, *, started_at=None, token='token-de-prueba'):
        self.started_at, self.token = started_at, token
        self.operation_id, self.approval_id, self.asset_id = new_id(), new_id(), new_id()

    def load(self, c, claim):
        authority = GoogleGenerationAuthority(
            owner_user_id=claim.user_id, uonify_project_id=None, google_project=VEO_PROJECT,
            google_location='us-central1', model=VEO_MODEL, job_id=claim.job_id, source_step_id=claim.step_id,
            operation_id=self.operation_id, request_sha256=HASH, approval_id=self.approval_id, quote_sha256=HASH,
            binding_sha256=HASH, costs_snapshot_sha256=HASH, admission_sha256=claim.admission_sha256,
            claim_set_sha256=claim.claim_set_sha256, execution_graph_sha256=HASH)
        fence = GoogleGenerationFence(claim.attempt_id, claim.attempt_no, claim.lease_token, claim.fence_epoch)
        return authority, fence, AdoptionContext(
            project=VEO_PROJECT, model=VEO_MODEL, operation_name=OPERATION, token=self.token,
            expected_output_prefix=PREFIX, expected_location='us-central1', asset_id=self.asset_id,
            owner_project_id=None, revision=1, parent_provider_started_at=self.started_at)
