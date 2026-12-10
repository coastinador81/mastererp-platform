"""Narrow Cognito operations for a server-verified linking intent; no account creation/deletion."""
import json
from urllib.parse import urlsplit
from botocore.exceptions import BotoCoreError, ClientError
from botocore.config import Config


class LinkConflict(Exception):
    pass


class LinkUncertain(Exception):
    pass


class CognitoLinkAuthority:
    def __init__(self, config, client=None):
        parts = urlsplit(config.issuer)
        pool = parts.path.removeprefix('/')
        region = pool.split('_', 1)[0]
        if parts.scheme != 'https' or parts.hostname != f'cognito-idp.{region}.amazonaws.com' or '/' in pool:
            raise ValueError('Invalid Cognito issuer')
        self.issuer, self.pool, self.region, self._client = config.issuer, pool, region, client

    @property
    def client(self):
        if self._client is None:
            import boto3
            self._client = boto3.client('cognito-idp', region_name=self.region,
                config=Config(connect_timeout=3, read_timeout=5, retries={'total_max_attempts': 1}))
        return self._client

    def get(self, username):
        try:
            return self.client.admin_get_user(UserPoolId=self.pool, Username=username)
        except ClientError as error:
            if error.response.get('Error', {}).get('Code') == 'UserNotFoundException':
                return None
            raise

    def linked(self, target, row):
        if not target or not target.get('Enabled') or target.get('UserStatus') != 'CONFIRMED':
            raise LinkConflict('native_account_required')
        attributes = {item['Name']: item['Value'] for item in target.get('UserAttributes', [])}
        if attributes.get('sub') != row['cognito_sub']:
            raise LinkConflict('identity_changed')
        try:
            identities = json.loads(attributes.get('identities', '[]'))
        except (ValueError, TypeError):
            raise LinkConflict('identity_changed') from None
        if not isinstance(identities, list):
            raise LinkConflict('identity_changed')
        google = [item for item in identities if isinstance(item, dict) and item.get('providerName') == 'Google']
        if google and (len(google) != 1 or google[0].get('userId') != row['google_subject']):
            raise LinkConflict('different_google_account')
        return len(google) == 1

    def ensure_link(self, row, *, allow_write):
        if row['cognito_issuer'] != self.issuer:
            raise LinkConflict('identity_changed')
        try:
            if self.linked(self.get(row['cognito_username']), row):
                return  # Reconciliation after success, timeout or a repeated confirmation.
            if not allow_write:
                raise LinkUncertain('proof_expired')
            # Never delete or merge a separately created federated profile.
            for prefix in ('Google_', 'google_'):
                if self.get(prefix + row['google_subject']) is not None:
                    raise LinkConflict('federated_profile_exists')
            self.client.admin_link_provider_for_user(
                UserPoolId=self.pool,
                DestinationUser={'ProviderName': 'Cognito', 'ProviderAttributeValue': row['cognito_username']},
                SourceUser={'ProviderName': 'Google', 'ProviderAttributeName': 'Cognito_Subject',
                            'ProviderAttributeValue': row['google_subject']})
            if not self.linked(self.get(row['cognito_username']), row):
                raise LinkUncertain('verification_pending')
        except (BotoCoreError, ClientError):
            # Don't leak response bodies, identifiers or credentials. Don't claim
            # failure when a write might have succeeded remotely.
            raise LinkUncertain('provider_unavailable') from None
