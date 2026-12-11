"""Session-bound, expiring proofs and durable fencing for an external IAM operation."""
from datetime import datetime, timezone
from uuid import uuid4
from fastapi import HTTPException
from . import mastererp_store as erp
from .security import SESSION_COOKIE, digest

ACTIVE = ('google', 'native', 'ready', 'applying', 'uncertain')


def reject(code='identity_link_conflict', status=409):
    raise HTTPException(status, detail={'error': code, 'message': {
        'identity_link_disabled': 'La verificación aún no está disponible para tu cuenta.',
        'identity_link_expired': 'La verificación ha caducado. Empieza de nuevo.',
        'identity_link_conflict': 'El vínculo necesita revisión. No se ha cambiado ninguna cuenta local.',
    }.get(code, 'No se pudo completar la verificación. Vuelve a intentarlo.')})


def session_hash(request):
    return digest(request.cookies.get(SESSION_COOKIE, ''))


def load(connection, user, request, *, attempt_id=None, lock=False):
    query = '''SELECT * FROM erp_identity_link_attempts
        WHERE user_id=%s AND session_hash=%s'''
    params = [user['id'], session_hash(request)]
    if attempt_id is not None:
        query += ' AND id=%s'
        params.append(attempt_id)
    query += ' ORDER BY created_at DESC LIMIT 1' + (' FOR UPDATE' if lock else '')
    return connection.execute(query, params).fetchone()


def fresh(row):
    return bool(row and row['expires_at'] > datetime.now(timezone.utc))


def binding(connection, user, row):
    current = erp.load(connection, user['id'])
    if (not current or current['issuer'] != row['cognito_issuer']
            or current['cognito_sub'] != row['cognito_sub'] or current['status'] != 'connected'):
        reject()
    return current


def start(connection, user, request, config, browser, service, state, nonce, verifier):
    # require_user holds the owner row lock, serialising starts for this account.
    rows = connection.execute('''SELECT status FROM erp_identity_link_attempts
        WHERE user_id=%s AND status IN ('applying','uncertain')''', (user['id'],)).fetchall()
    if rows:
        reject()
    connection.execute('''UPDATE erp_identity_link_attempts SET status='cancelled',
        state_hash=NULL,nonce=NULL,verifier_encrypted=NULL,updated_at=now()
        WHERE user_id=%s AND status IN ('google','native','ready')''', (user['id'],))
    current = erp.load(connection, user['id'])
    if current and current['issuer'] != config.issuer:
        reject()
    attempt_id = uuid4()
    connection.execute('''INSERT INTO erp_identity_link_attempts
        (id,user_id,session_hash,browser_hash,google_subject,google_email,cognito_issuer,
         expected_cognito_sub,service,status,state_hash,nonce,verifier_encrypted,expires_at)
        VALUES(%s,%s,%s,%s,%s,%s,%s,%s,%s,'google',%s,%s,%s,now()+interval '10 minutes')''',
        (attempt_id,user['id'],session_hash(request),digest(browser),user['google_subject'],user['email'],
         config.issuer,current['cognito_sub'] if current else None,service,digest(state),nonce,verifier))
    return attempt_id


def consume(connection, user, request, state, browser, stage):
    return connection.execute('''UPDATE erp_identity_link_attempts SET state_hash=NULL,updated_at=now()
        WHERE user_id=%s AND session_hash=%s AND browser_hash=%s AND state_hash=%s
        AND status=%s AND expires_at>now() RETURNING *''',
        (user['id'],session_hash(request),digest(browser),digest(state),stage)).fetchone()


def fail(connection, attempt_id, code):
    connection.execute('''UPDATE erp_identity_link_attempts SET status='failed',error_code=%s,
        state_hash=NULL,nonce=NULL,verifier_encrypted=NULL,updated_at=now()
        WHERE id=%s AND status IN ('google','native','ready')''', (code,attempt_id))


def reserve(connection, user, request, attempt_id):
    row = load(connection, user, request, attempt_id=attempt_id, lock=True)
    if not row:
        reject('identity_link_expired')
    if row['status'] == 'linked':
        return row, None
    if row['status'] not in ('ready','applying','uncertain'):
        reject()
    if row['status'] == 'ready' and not fresh(row):
        reject('identity_link_expired')
    if row['lease_until'] and row['lease_until'] > datetime.now(timezone.utc):
        return row, None
    binding(connection, user, row)
    lease = uuid4()
    connection.execute('''UPDATE erp_identity_link_attempts SET status='applying',lease_token=%s,
        lease_until=now()+interval '180 seconds',updated_at=now() WHERE id=%s''', (lease,row['id']))
    return row, lease


def finish(connection, attempt_id, lease, status, code=None):
    connection.execute('''UPDATE erp_identity_link_attempts SET status=%s,error_code=%s,
        lease_token=NULL,lease_until=NULL,state_hash=NULL,nonce=NULL,verifier_encrypted=NULL,updated_at=now()
        WHERE id=%s AND status='applying' AND lease_token=%s''', (status,code,attempt_id,lease))


def public(row):
    if row is None:
        return {'status': 'idle'}
    status = row['status']
    if status in ('google','native','ready') and not fresh(row):
        status = 'expired'
    return {'attemptId': str(row['id']), 'status': status,
            'googleEmail': row['google_email'], 'mastererpEmail': row['cognito_email'],
            'error': row['error_code'], 'expiresAt': row['expires_at'].isoformat()}
