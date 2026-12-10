"""Opt-in unified Google login; Cognito proves both subjects, never an email join.

The existing users/session and ERP credential stores remain the owners. This
adapter has no IAM privileges and never creates, links or merges Cognito users.
"""
import json
from cryptography.fernet import InvalidToken
from dataclasses import dataclass, replace
from . import mastererp_cognito as cognito, mastererp_store as store
from .mastererp_config import load_mastererp_config
from .mastererp_types import ErpError
from .mastererp_api import spaces
from .mastererp_oauth import resolve_context


@dataclass(repr=False)
class FederatedIdentity:
    subject: str
    email: str
    name: str
    cognito_subject: str
    refresh_token: str
    scope: str
    status: str
    tenant_id: str | None
    company_id: str | None


def google_subject(claims):
    """Only Cognito's signed, unambiguous Google identity claim is accepted."""
    identities = claims.get('identities')
    if isinstance(identities, str):
        try:
            identities = json.loads(identities)
        except ValueError:
            identities = None
    if not isinstance(identities, list) or len(identities) > 5:
        raise ErpError('erp_invalid')
    google = [item for item in identities if isinstance(item, dict)
              and item.get('providerName') == 'Google' and item.get('providerType') == 'Google']
    if len(google) != 1:
        raise ErpError('erp_invalid')
    subject = google[0].get('userId')
    if not isinstance(subject, str) or not 0 < len(subject) <= 255 or subject != subject.strip():
        raise ErpError('erp_invalid')
    return subject


class CognitoGoogleLogin:
    def __init__(self, settings):
        self.settings = settings
        base = load_mastererp_config()
        self.config = replace(base, callback_path='/api/auth/google/callback',
                              scopes=base.scopes + (() if 'profile' in base.scopes else ('profile',)))

    def authorization_url(self, state, nonce, verifier):
        return cognito.authorization_url(self.config, self.settings.origin, state, nonce, verifier,
                                         identity_provider='Google')

    def identity(self, code, nonce, verifier):
        tokens = cognito.exchange(self.config, self.settings.origin, code, verifier)
        try:
            claims = cognito.validated_id_claims(self.config, tokens['id_token'], nonce)
            access = cognito.check_access_token(self.config, tokens['access_token'])
            email = claims.get('email')
            if (access['sub'] != claims['sub'] or claims.get('email_verified') is not True
                    or not isinstance(email, str) or '@' not in email or len(email) > 320):
                raise ErpError('erp_invalid')
            subject = google_subject(claims)
            with cognito.http_client() as http:
                status, tenant, company = resolve_context(
                    tokens['access_token'], None,
                    lambda token, tenant_id=None: spaces(self.config, token, tenant_id, client=http))
            return FederatedIdentity(subject, email, str(claims.get('name', ''))[:200],
                                     claims['sub'], tokens['refresh_token'], access['scope'],
                                     status, tenant, company)
        except Exception:
            cognito.revoke(self.config, tokens['refresh_token'])
            raise

    def persist(self, connection, cipher, identity):
        # Serialise creation by Google subject, including the absent-user case.
        connection.execute('SELECT pg_advisory_xact_lock(hashtextextended(%s,0))',
                           ('uonify-login:' + identity.subject,))
        user = connection.execute('SELECT * FROM users WHERE google_subject=%s FOR UPDATE',
                                  (identity.subject,)).fetchone()
        if user and user.get('deletion_requested_at'):
            raise ErpError('erp_denied')
        if not user:
            from uuid import uuid4
            user = connection.execute('''INSERT INTO users(id,google_subject,email,display_name)
                VALUES(%s,%s,%s,%s) RETURNING *''',
                (uuid4(), identity.subject, identity.email, identity.name)).fetchone()
        current = store.load(connection, user['id'])
        if current and (current['issuer'], current['cognito_sub']) != (self.config.issuer, identity.cognito_subject):
            raise ErpError('erp_changed')
        # Preserve selected context, but all subsequent API calls reauthorise it.
        result = store.save(connection, user['id'], self.config.issuer,
                            {'sub': identity.cognito_subject, 'email': identity.email},
                            cipher.encrypt(identity.refresh_token.encode()).decode(), identity.scope,
                            identity.status,
                            current['tenant_id'] if current and identity.status == 'connected' else identity.tenant_id,
                            current['company_id'] if current and identity.status == 'connected' else identity.company_id)
        if result != identity.status:
            raise ErpError('erp_changed')
        return user

    def discard(self, identity):
        cognito.revoke(self.config, identity.refresh_token)

    def revoke_encrypted(self, cipher, encrypted):
        try:
            refresh = cipher.decrypt(encrypted.encode()).decode()
        except InvalidToken:
            return  # The local session/credential has already been removed.
        cognito.revoke(self.config, refresh)
