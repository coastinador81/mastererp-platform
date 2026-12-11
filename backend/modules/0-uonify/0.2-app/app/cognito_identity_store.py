"""Cognito issuer/sub own authentication; Google subject is optional, never an email join."""
from uuid import uuid4
from .mastererp_types import ErpError


def resolve(connection, issuer, identity):
    connection.execute('SELECT pg_advisory_xact_lock(hashtextextended(%s,0))',
                       ('uonify-erp:' + issuer + ':' + identity.cognito_subject,))
    owners = connection.execute('''SELECT user_id FROM auth_identities WHERE issuer=%s AND subject=%s
        UNION SELECT user_id FROM erp_connections WHERE issuer=%s AND cognito_sub=%s''',
        (issuer,identity.cognito_subject,issuer,identity.cognito_subject)).fetchall()
    if len(owners) > 1:
        raise ErpError('erp_changed')
    user = None
    if owners:
        user = connection.execute('SELECT * FROM users WHERE id=%s FOR UPDATE',
                                  (owners[0]['user_id'],)).fetchone()
    social = None
    if identity.subject:
        connection.execute('SELECT pg_advisory_xact_lock(hashtextextended(%s,0))',
                           ('uonify-login:' + identity.subject,))
        social = connection.execute('SELECT * FROM users WHERE google_subject=%s FOR UPDATE',
                                    (identity.subject,)).fetchone()
    if user and social and user['id'] != social['id']:
        raise ErpError('erp_changed')
    user = user or social
    if user:
        if user.get('deletion_requested_at'):
            raise ErpError('erp_denied')
        previous = connection.execute('SELECT subject FROM auth_identities WHERE user_id=%s AND issuer=%s',
                                      (user['id'],issuer)).fetchone()
        if previous and previous['subject'] != identity.cognito_subject:
            raise ErpError('erp_changed')
        if identity.subject and user['google_subject'] not in (None,identity.subject):
            raise ErpError('erp_changed')
        if identity.subject and user['google_subject'] is None:
            user = connection.execute('UPDATE users SET google_subject=%s WHERE id=%s RETURNING *',
                                      (identity.subject,user['id'])).fetchone()
    else:
        user = connection.execute('''INSERT INTO users(id,google_subject,email,display_name)
            VALUES(%s,%s,%s,%s) RETURNING *''',
            (uuid4(),identity.subject,identity.email,identity.name)).fetchone()
    connection.execute('''INSERT INTO auth_identities(issuer,subject,user_id) VALUES(%s,%s,%s)
        ON CONFLICT(issuer,subject) DO NOTHING''',(issuer,identity.cognito_subject,user['id']))
    owner = connection.execute('SELECT user_id FROM auth_identities WHERE issuer=%s AND subject=%s',
                               (issuer,identity.cognito_subject)).fetchone()
    if owner['user_id'] != user['id']:
        raise ErpError('erp_changed')
    return user
