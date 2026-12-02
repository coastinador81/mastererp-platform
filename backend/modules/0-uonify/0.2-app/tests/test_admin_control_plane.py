import json
import socket
import threading

import pytest

from app.admin_control_plane import AssessmentBody, _profile
from app.mastererp_control import ControlPlaneUnavailable, request


def assessment(**changes):
    value = dict(installationId='00000000-0000-4000-8000-000000000001',
                 companyId='00000000-0000-4000-8000-000000000002', monthlyOrders=1_000,
                 catalogSkus=5_000, stores=1, nodes=1, requiresFinance=False,
                 relationalReporting=False)
    value.update(changes)
    return AssessmentBody(**value)


def test_profile_is_calculated_server_side():
    assert _profile(assessment()) == 'STANDARD_SERVERLESS'
    assert _profile(assessment(monthlyOrders=50_000)) == 'STANDARD_SERVERLESS'
    assert _profile(assessment(monthlyOrders=50_001)) == 'SCALE_RELATIONAL'
    assert _profile(assessment(requiresFinance=True)) == 'SCALE_RELATIONAL'


def test_socket_transport_sends_context_without_aws_credentials(tmp_path, monkeypatch):
    path = tmp_path / 'control.sock'; received = {}
    server = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM); server.bind(str(path)); server.listen(1)
    def serve():
        connection, _ = server.accept()
        with connection:
            raw = b''
            while b'\n' not in raw: raw += connection.recv(65536)
            received.update(json.loads(raw))
            connection.sendall(b'{"status":200,"body":{"ok":true}}\n')
        server.close()
    thread = threading.Thread(target=serve); thread.start()
    monkeypatch.setenv('MASTERERP_CONTROL_SOCKET', str(path))
    status, body = request('GET', '/v1/installations/00000000-0000-4000-8000-000000000001',
                           tenant_id='00000000-0000-4000-8000-000000000002',
                           admin_id='00000000-0000-4000-8000-000000000003')
    thread.join(2)
    assert (status, body) == (200, {'ok': True})
    assert received['tenant_id'].endswith('0002') and received['admin_id'].endswith('0003')
    assert 'authorization' not in received and 'token' not in received


def test_socket_transport_fails_closed(monkeypatch):
    monkeypatch.setenv('MASTERERP_CONTROL_SOCKET', '/tmp/does-not-exist/control.sock')
    with pytest.raises(ControlPlaneUnavailable):
        request('GET', '/v1/installations/00000000-0000-4000-8000-000000000001',
                tenant_id='00000000-0000-4000-8000-000000000002',
                admin_id='00000000-0000-4000-8000-000000000003')
