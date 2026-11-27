from types import SimpleNamespace

import pytest

from app.admin_email import EmailDeliveryError, send_admin_code


class Ses:
    def __init__(self, failure=False):
        self.failure = failure
        self.calls = []

    def send_email(self, **values):
        if self.failure: raise RuntimeError('provider detail must remain hidden')
        self.calls.append(values)


def settings(tmp_path, **changes):
    access, secret = tmp_path / 'access', tmp_path / 'secret'
    access.write_text('access-key'); secret.write_text('secret-key')
    values = {'admin_email_transport': 'ses',
              'admin_email_from': 'Uonify <acceso-dev@uonify.com>',
              'admin_email_region': 'eu-west-1',
              'admin_email_access_key_file': str(access),
              'admin_email_secret_key_file': str(secret)}
    values.update(changes)
    return SimpleNamespace(**values)


def test_ses_message_has_only_expected_recipient_and_content(tmp_path):
    ses = Ses()
    send_admin_code(settings(tmp_path), 'andrea@uonify.com', '123456', ses_client=ses)
    call = ses.calls[0]
    assert call['FromEmailAddress'] == 'Uonify <acceso-dev@uonify.com>'
    assert call['Destination'] == {'ToAddresses': ['andrea@uonify.com']}
    assert '123456' in call['Content']['Simple']['Body']['Text']['Data']


def test_provider_failure_is_sanitized(tmp_path):
    with pytest.raises(EmailDeliveryError) as raised:
        send_admin_code(settings(tmp_path), 'andrea@uonify.com', '123456', ses_client=Ses(True))
    assert str(raised.value) == 'email delivery unavailable'


def test_unknown_transport_fails_closed(tmp_path):
    with pytest.raises(EmailDeliveryError):
        send_admin_code(settings(tmp_path, admin_email_transport='unknown'), 'andrea@uonify.com', '123456')
