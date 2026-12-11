"""Una identidad Google verificada para acceso, Cloud y Drive."""
from fastapi import HTTPException

ACCOUNT_MISMATCH = 'Autoriza Google con la misma cuenta con la que has iniciado sesión en Uonify. Para usar otra, cierra sesión e inicia sesión con ella.'


def same_account(user, subject):
    # El correo puede cambiar; el sub verificado de Google es la identidad estable.
    return bool(user.get('google_subject') and subject and user['google_subject'] == subject)


def authorize_service_account(connection, user, subject):
    """A native Cognito user may consent to its first Google service account.

    This never adds or merges a Cognito authentication identity. require_user's
    owner-row lock serialises first Drive/Cloud consent; existing accounts stay fixed.
    """
    if user.get('google_subject'):
        return same_account(user,subject)
    if not connection.execute('SELECT 1 FROM auth_identities WHERE user_id=%s',(user['id'],)).fetchone():
        return False
    other = connection.execute('SELECT id FROM users WHERE google_subject=%s AND id<>%s',
                               (subject,user['id'])).fetchone()
    if other:
        return False
    connection.execute('UPDATE users SET google_subject=%s WHERE id=%s AND google_subject IS NULL',
                       (subject,user['id']))
    user['google_subject'] = subject
    return True


def connection_matches(user, row):
    return bool(row and same_account(user, row.get('google_subject')) and row.get('status') != 'account_mismatch')


def require_same_connection(user, row):
    if not connection_matches(user, row):
        raise HTTPException(409, detail={'error': 'account_mismatch', 'message': ACCOUNT_MISMATCH})
