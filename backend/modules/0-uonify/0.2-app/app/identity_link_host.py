"""Restricted Cognito transport through the existing host socket; no AWS credentials in Docker."""
from botocore.exceptions import ClientError
from .mastererp_control import request, ControlPlaneUnavailable

BASE = '/v1/identity-links/google'


class HostCognitoClient:
    def __init__(self, pool, user_id):
        self.pool, self.user_id = pool, str(user_id)

    def call(self, path, body):
        status, result = request('POST', BASE + path, admin_id=self.user_id, payload=body)
        if status == 200:
            return result
        if status == 404:
            raise ClientError({'Error': {'Code': 'UserNotFoundException'}}, 'AdminGetUser')
        raise ControlPlaneUnavailable('identity_link_host_unavailable')

    def admin_get_user(self, *, UserPoolId, Username):
        if UserPoolId != self.pool:
            raise ValueError('invalid_identity_pool')
        return self.call('/read', {'username': Username})

    def admin_link_provider_for_user(self, *, UserPoolId, DestinationUser, SourceUser):
        if (UserPoolId != self.pool or DestinationUser.get('ProviderName') != 'Cognito'
                or SourceUser.get('ProviderName') != 'Google'
                or SourceUser.get('ProviderAttributeName') != 'Cognito_Subject'):
            raise ValueError('invalid_identity_link')
        return self.call('/apply', {
            'username': DestinationUser['ProviderAttributeValue'],
            'google_subject': SourceUser['ProviderAttributeValue'],
        })
