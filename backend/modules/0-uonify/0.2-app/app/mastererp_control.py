"""Server-only transport to the host SigV4 signer; credentials never enter Docker."""
import json
import os
import socket
from urllib.parse import quote


class ControlPlaneUnavailable(Exception):
    pass


def request(method: str, path: str, *, admin_id: str, tenant_id: str | None = None, payload=None):
    if not path.startswith('/v1/') or '..' in path:
        raise ValueError('invalid_control_path')
    message = json.dumps({'method': method, 'path': path, 'tenant_id': tenant_id,
                          'admin_id': admin_id, 'body': payload}, separators=(',', ':'))
    if len(message) > 512_000:
        raise ValueError('control_request_too_large')
    socket_path = os.environ.get('MASTERERP_CONTROL_SOCKET', '/run/uonify-control/control.sock')
    try:
        with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as client:
            client.settimeout(30); client.connect(socket_path)
            client.sendall(message.encode() + b'\n')
            raw = b''
            while b'\n' not in raw:
                chunk = client.recv(65536)
                if not chunk:
                    break
                raw += chunk
                if len(raw) > 2_000_000:
                    raise ControlPlaneUnavailable('control_response_too_large')
    except (OSError, socket.timeout) as error:
        raise ControlPlaneUnavailable('control_plane_unavailable') from error
    try:
        response = json.loads(raw.split(b'\n', 1)[0])
        return int(response['status']), response['body']
    except (ValueError, TypeError, KeyError, json.JSONDecodeError) as error:
        raise ControlPlaneUnavailable('invalid_control_response') from error


def installation_path(installation_id: str, suffix: str = '') -> str:
    return '/v1/installations/' + quote(installation_id, safe='') + suffix
