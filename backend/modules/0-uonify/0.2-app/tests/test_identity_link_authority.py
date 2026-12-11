"""Cognito API contract and read-before-retry; all SDK calls are simulated."""
import json
from types import SimpleNamespace
import pytest
from botocore.exceptions import ClientError, ReadTimeoutError
from pydantic import ValidationError
from uuid import UUID, uuid4
from app.identity_link_authority import CognitoLinkAuthority, LinkConflict, LinkUncertain
from app.identity_link_routes import AttemptBody
from app import identity_link_host
from app.mastererp_control import ControlPlaneUnavailable

ISSUER = 'https://cognito-idp.us-west-1.amazonaws.com/us-west-1_example'
ROW = {'cognito_issuer':ISSUER,'cognito_sub':'native-sub','cognito_username':'native-user','google_subject':'google-sub'}


def test_attempt_accepts_json_uuid_string_and_converts_it_to_uuid():
    reference = str(uuid4())
    body = AttemptBody.model_validate({'attemptId':reference})
    assert body.attemptId == UUID(reference)


@pytest.mark.parametrize('payload', [
    {}, {'attemptId':'invalid'}, {'attemptId':123}, {'attemptId':None},
    {'attemptId':str(uuid4()),'cognito_sub':'browser-selected-target'},
])
def test_attempt_rejects_invalid_references_and_extra_fields(payload):
    with pytest.raises(ValidationError):
        AttemptBody.model_validate(payload)


def test_runtime_uses_the_host_socket_without_aws_credentials(monkeypatch):
    calls = []
    def send(method, path, **kwargs):
        calls.append((method, path, kwargs))
        return 200, {'Enabled': True}
    monkeypatch.setattr(identity_link_host, 'request', send)
    client = identity_link_host.HostCognitoClient('pool', 'owner')
    assert client.admin_get_user(UserPoolId='pool', Username='native')['Enabled']
    assert calls == [('POST', '/v1/identity-links/google/read', {
        'admin_id': 'owner', 'payload': {'username': 'native'}})]
    with pytest.raises(ValueError):
        client.admin_get_user(UserPoolId='another-pool', Username='native')
    assert len(calls) == 1


def test_host_apply_uses_only_fixed_google_and_native_fields(monkeypatch):
    calls = []
    monkeypatch.setattr(identity_link_host, 'request', lambda *args, **kwargs: (calls.append((args,kwargs)) or (200, {})))
    client = identity_link_host.HostCognitoClient('pool', 'owner')
    client.admin_link_provider_for_user(UserPoolId='pool',
        DestinationUser={'ProviderName':'Cognito','ProviderAttributeValue':'native'},
        SourceUser={'ProviderName':'Google','ProviderAttributeName':'Cognito_Subject','ProviderAttributeValue':'google'})
    assert calls == [(('POST','/v1/identity-links/google/apply'), {
        'admin_id':'owner','payload':{'username':'native','google_subject':'google'}})]


def test_host_transport_failure_is_never_treated_as_success(monkeypatch):
    monkeypatch.setattr(identity_link_host, 'request', lambda *args, **kwargs: (503, {}))
    with pytest.raises(ControlPlaneUnavailable):
        identity_link_host.HostCognitoClient('pool','owner').admin_get_user(UserPoolId='pool',Username='native')


class Client:
    def __init__(self):
        self.google = None
        self.source_exists = False
        self.writes = []
        self.timeout = False
        self.status = 'CONFIRMED'

    def admin_get_user(self, **request):
        assert request['UserPoolId'] == 'us-west-1_example'
        if request['Username'] != 'native-user':
            if self.source_exists:
                return {'Enabled':True,'UserStatus':'EXTERNAL_PROVIDER'}
            raise ClientError({'Error':{'Code':'UserNotFoundException'}},'AdminGetUser')
        attrs = [{'Name':'sub','Value':'native-sub'}]
        if self.google:
            attrs.append({'Name':'identities','Value':json.dumps([{'providerName':'Google','userId':self.google}])})
        return {'Enabled':True,'UserStatus':self.status,'UserAttributes':attrs}

    def admin_link_provider_for_user(self, **request):
        self.writes.append(request)
        self.google = request['SourceUser']['ProviderAttributeValue']
        if self.timeout:
            self.timeout = False
            raise ReadTimeoutError(endpoint_url='https://cognito.example.test')


def authority(client):
    return CognitoLinkAuthority(SimpleNamespace(issuer=ISSUER),client=client)


def test_exact_link_contract_and_repeated_confirmation_is_read_only():
    client = Client()
    service = authority(client)
    service.ensure_link(ROW,allow_write=True)
    assert client.writes == [{
        'UserPoolId':'us-west-1_example',
        'DestinationUser':{'ProviderName':'Cognito','ProviderAttributeValue':'native-user'},
        'SourceUser':{'ProviderName':'Google','ProviderAttributeName':'Cognito_Subject','ProviderAttributeValue':'google-sub'},
    }]
    service.ensure_link(ROW,allow_write=True)
    assert len(client.writes) == 1


def test_separately_created_google_profile_is_never_deleted_or_merged():
    client = Client()
    client.source_exists = True
    with pytest.raises(LinkConflict,match='federated_profile_exists'):
        authority(client).ensure_link(ROW,allow_write=True)
    assert client.writes == []


def test_timeout_after_remote_success_is_reconciled_without_another_write():
    client = Client()
    client.timeout = True
    service = authority(client)
    with pytest.raises(LinkUncertain):
        service.ensure_link(ROW,allow_write=True)
    service.ensure_link(ROW,allow_write=False)
    assert len(client.writes) == 1


def test_expired_proofs_allow_only_reconciliation():
    client = Client()
    with pytest.raises(LinkUncertain,match='proof_expired'):
        authority(client).ensure_link(ROW,allow_write=False)
    assert client.writes == []


@pytest.mark.parametrize('changed', ['native-subject','google-subject','issuer'])
def test_identity_mismatch_cannot_write(changed):
    client = Client()
    row = dict(ROW)
    if changed == 'native-subject': row['cognito_sub'] = 'another-native'
    if changed == 'google-subject': client.google = 'another-google'
    if changed == 'issuer': row['cognito_issuer'] = 'https://other.example.test/pool'
    with pytest.raises(LinkConflict):
        authority(client).ensure_link(row,allow_write=True)
    assert client.writes == []


def test_destination_must_be_an_enabled_confirmed_native_account():
    client = Client()
    client.status = 'EXTERNAL_PROVIDER'
    with pytest.raises(LinkConflict,match='native_account_required'):
        authority(client).ensure_link(ROW,allow_write=True)
    assert client.writes == []
