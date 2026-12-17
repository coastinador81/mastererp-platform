"""Alta incremental: cada paso se confirma en una transacción de la cuenta autenticada."""
from typing import Literal
from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, ConfigDict, Field
from psycopg.types.json import Jsonb
from .security import SESSION_COOKIE, digest, require_origin

# Las mismas que CONSENT_DOCUMENTS de la web (src/modules/auth/model/legal.ts): el paso «Condiciones» envía las tres
# y aquí se exige el trío exacto. Lo comprueba la web en src/modules/auth/__tests__/consentVersionsContract.test.ts.
DOCUMENTS = {'terms': '2026-12-04', 'privacy': '2026-11-09', 'ai-third-party': '2026-09-26'}


class StrictBody(BaseModel):
    model_config = ConfigDict(extra='forbid', str_strip_whitespace=True, strict=True)


class Acceptance(StrictBody):
    id: Literal['terms', 'privacy', 'ai-third-party']
    version: str = Field(max_length=32)


class TermsBody(StrictBody):
    # En el alta van los tres; al volver a aceptar, basta con los caducados (Legal, 07-12-2026).
    consents: list[Acceptance] = Field(min_length=1, max_length=3)


class PersonalBody(StrictBody):
    firstName: str = Field(min_length=1, max_length=60)
    lastName: str = Field(min_length=1, max_length=90)
    ageRange: Literal['18-24', '25-34', '35-44', '45-54', '55+']


class WorkBody(StrictBody):
    role: Literal['brand', 'seller', 'agency', 'operations', 'professional', 'other']
    companySize: Literal['1', '2-10', '11-50', '51-200', '201+']
    company: str = Field(default='', max_length=100)
    primaryGoal: Literal['catalog', 'operations', 'integrations', 'agents', 'explore']
    source: Literal['', 'search', 'social', 'referral', 'event', 'partner', 'other'] = ''


def outdated_consents(accepted):
    """Documentos cuya versión vigente no ha aceptado el usuario, con la última que aceptó."""
    return [{'id': key, 'version': version, 'acceptedVersion': accepted.get(key)}
            for key, version in DOCUMENTS.items() if accepted.get(key) != version]


def profile_required(status, message, state):
    """El alta no está completa. outdated dice qué documentos hay que volver a aceptar (o [])."""
    return HTTPException(status, detail={'error': 'profile_required', 'message': message,
                                         'outdated': state['outdated']})


def onboarding_state(connection, user):
    saved = connection.execute('SELECT data FROM onboarding_profiles WHERE user_id=%s', (user['id'],)).fetchone()
    data = saved['data'] if saved else {}
    rows = connection.execute('''SELECT document_id, version, accepted_at FROM consent_acceptances
        WHERE user_id=%s ORDER BY accepted_at, document_id''', (user['id'],)).fetchall()
    consents = [{'id': row['document_id'], 'version': row['version'], 'acceptedAt': row['accepted_at'].isoformat()} for row in rows]
    accepted = {row['id']: row['version'] for row in consents}
    outdated = outdated_consents(accepted)
    step = ('terms' if outdated else
            'you' if not data.get('ageRange') else 'work' if not data.get('role') else 'pending')
    profile = {**data, 'email': user['email']} if data else None
    return {'profile': profile, 'profileComplete': bool(user.get('onboarding_completed_at')) and step == 'pending', 'ageConfirmedAdult': bool(data.get('ageRange')),
            'onboarding': {'step': step}, 'onboardingStage': 'profile', 'consents': consents,
            'outdated': outdated}


_READ_METHODS = frozenset({'GET', 'HEAD'})


def require_user(connection, request, allow_deleting=False):
    token = request.cookies.get(SESSION_COOKIE, '')
    user = None
    if token and len(token) <= 256:
        # 17-12-2026 (pruebas de ai-dev): con FOR UPDATE, cada lectura de la pantalla esperaba a la anterior del
        # mismo usuario (12 GET a la vez = 12 en fila, ~200 ms cada una; Estudio abría con 40 y tardaba 3-9 s).
        # Las lecturas (GET/HEAD) ya no bloquean la fila del usuario; lo que escribe sigue igual que antes.
        lock = '' if getattr(request, 'method', None) in _READ_METHODS else ' FOR UPDATE OF users'
        user = connection.execute('''SELECT users.* FROM users JOIN sessions ON users.id=sessions.user_id
            WHERE token_hash=%s AND expires_at>now()''' + lock, (digest(token),)).fetchone()
    if not user:
        raise HTTPException(401, detail={'error': 'session_required', 'message': 'Vuelve a iniciar sesión para guardar tus datos.'})
    if user.get('deletion_requested_at') and not allow_deleting:
        raise HTTPException(409, detail={'error': 'account_deletion_pending',
            'message': 'La eliminación de tu cuenta está pendiente. Retómala desde Cuenta para terminar.'})
    return user


def routes(settings, database):
    router = APIRouter(prefix='/api/onboarding')

    def save(request, step, body):
        require_origin(request, settings.origin)
        with database.connect() as connection:
            user = require_user(connection, request)
            current = onboarding_state(connection, user)
            if step == 'terms':
                provided = {item.id: item.version for item in body.consents}
                if len(provided) != len(body.consents) or any(DOCUMENTS[key] != version for key, version in provided.items()):
                    raise HTTPException(409, detail={'error': 'consent_version', 'message': 'Las condiciones han cambiado. Recarga la página para revisarlas.'})
                # Consentimiento específico: se exigen los caducados. Uno ya vigente no crea otra fila
                # (la clave es usuario, documento y versión).
                if any(item['id'] not in provided for item in current['outdated']):
                    raise HTTPException(409, detail={'error': 'consent_required', 'outdated': current['outdated'],
                        'message': 'Acepta los documentos que han cambiado para continuar.'})
                for key in provided:
                    connection.execute('''INSERT INTO consent_acceptances (user_id, document_id, version)
                        VALUES (%s,%s,%s) ON CONFLICT DO NOTHING''', (user['id'], key, DOCUMENTS[key]))
            else:
                if current['onboarding']['step'] == 'terms' or (step == 'work' and current['onboarding']['step'] == 'you'):
                    raise HTTPException(409, detail={'error': 'previous_step_required', 'message': 'Completa antes el paso anterior del alta.'})
                connection.execute('''INSERT INTO onboarding_profiles (user_id, data) VALUES (%s,%s)
                    ON CONFLICT (user_id) DO UPDATE SET data=onboarding_profiles.data || EXCLUDED.data,
                    updated_at=now()''', (user['id'], Jsonb(body.model_dump())))
            result = onboarding_state(connection, user)
            connection.execute('UPDATE users SET onboarding_step=%s, updated_at=now() WHERE id=%s',
                               (result['onboarding']['step'], user['id']))
        return result

    @router.post('/complete')
    def complete(request: Request):
        from .access import workspace_access
        from .onboarding_setup import require_setup_ready
        require_origin(request, settings.origin)
        with database.connect() as connection:
            user = require_user(connection, request)
            if workspace_access(connection, user)['status'] != 'allowed':
                raise HTTPException(403, detail={'error':'access_required','message':'Completa tu perfil y confirma tu suscripción antes de entrar.'})
            if not user.get('onboarding_completed_at'):
                require_setup_ready(connection,user)
            user = connection.execute("UPDATE users SET onboarding_completed_at=coalesce(onboarding_completed_at,now()), updated_at=now() WHERE id=%s RETURNING *", (user['id'],)).fetchone()
            return onboarding_state(connection, user)

    @router.post('/terms')
    def terms(body: TermsBody, request: Request):
        return save(request, 'terms', body)

    @router.post('/you')
    def personal(body: PersonalBody, request: Request):
        return save(request, 'you', body)

    @router.post('/work')
    def work(body: WorkBody, request: Request):
        return save(request, 'work', body)

    return router
