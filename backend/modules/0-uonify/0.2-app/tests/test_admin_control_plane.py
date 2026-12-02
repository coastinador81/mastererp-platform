import json
import socket
import threading
from datetime import datetime

import pydantic
import pytest
from fastapi import HTTPException

from app.admin_control_plane import (AssessmentBody, DecisionBody, _plan_decision_detail,
                                      _plan_decision_payload, _profile, _project_installation)
from app.admin_security import require_capability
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


# --- Contrato 2b sin huella en el navegador (encargo del CEO 02-12, autorizado por Andrea) ---
# El navegador no recibe ninguna huella y no la devuelve: la huella y la versión salen del plan
# PERSISTIDO. La idempotencia y el 409 de «plan ya decidido» los gobierna MasterERP
# (ver 1.1-tenant-onboarding/tests/test_deployment_control.py); aquí se fija la parte del borde.

def _persisted_plan(**changes):
    # plan_version (inmutable, 7) y versión OPTIMISTA (3) deliberadamente distintos: la consola manda
    # la optimista (optimisticVersion), así que comparar con plan_version sería el error que detectó el CEO.
    value = dict(id='00000000-0000-4000-8000-00000000000a', plan_version=7,
                 manifest_sha256='a' * 64, status='AWAITING_APPROVAL', version=3,
                 profile='STANDARD_SERVERLESS')
    value.update(changes)
    return value


def _remote_installation(plan):
    return {'installation': {'id': '00000000-0000-4000-8000-000000000001', 'installation_ref': 'ref-1',
                             'environment': 'DEV', 'region': 'eu-west-1', 'status': 'AWAITING_APPROVAL',
                             'version': 2},
            'assessments': [], 'deployment_runs': [],
            'plans': [{**plan, 'created_at': datetime(2026, 1, 1)}]}


def _local_installation():
    return {'nexus_connection_ref': 'nx-1', 'account_label': 'Cuenta', 'region': 'eu-west-1',
            'connection_status': 'OK', 'checked_at': None}


def test_la_respuesta_de_la_consola_no_lleva_ninguna_huella():
    projected = _project_installation(_remote_installation(_persisted_plan()), _local_installation())
    assert projected['plans'] and 'manifestSha256' not in projected['plans'][0]
    assert 'a' * 64 not in json.dumps(projected)


def test_la_decision_no_acepta_la_huella_del_navegador():
    # StrictBody(extra='forbid'): un planSha256 enviado por el navegador se rechaza (422 en la API).
    with pytest.raises(pydantic.ValidationError):
        DecisionBody(decision='APPROVED', reason='Motivo suficiente', version=1, planSha256='a' * 64)
    assert DecisionBody(decision='APPROVED', reason='Motivo suficiente', version=1).version == 1


def test_la_huella_y_la_version_optimista_salen_del_plan_persistido():
    # La versión optimista correcta (3) vale; la huella sale del plan persistido.
    payload = _plan_decision_payload(_persisted_plan(manifest_sha256='b' * 64), True, 'APPROVED', 'Motivo', 3)
    assert payload == {'decision': 'APPROVED', 'reason': 'Motivo', 'plan_sha256': 'b' * 64}


def test_version_optimista_vieja_devuelve_409():
    with pytest.raises(HTTPException) as error:
        _plan_decision_payload(_persisted_plan(version=4), True, 'APPROVED', 'Motivo', 3)
    assert error.value.status_code == 409 and error.value.detail['error'] == 'plan_version_conflict'


def test_un_plan_version_distinto_de_la_optimista_no_da_409():
    # El plan_version (aquí 99) no interviene en la comparación: con la optimista correcta (3) NO hay 409.
    payload = _plan_decision_payload(_persisted_plan(plan_version=99), True, 'APPROVED', 'Motivo', 3)
    assert payload['plan_sha256'] == 'a' * 64


def test_plan_obsoleto_hay_version_mas_reciente_devuelve_409():
    with pytest.raises(HTTPException) as error:
        _plan_decision_payload(_persisted_plan(status='AWAITING_APPROVAL'), False, 'APPROVED', 'Motivo', 3)
    assert error.value.status_code == 409 and error.value.detail['error'] == 'plan_superseded'


def test_plan_ya_decidido_lo_resuelve_masererp_idempotencia_intacta():
    # Un plan ya decidido (no AWAITING) no lo bloquea el borde aunque no sea el vigente: se reenvía
    # a MasterERP con la huella persistida, que repite idempotente o devuelve 409 si cambia la decisión.
    payload = _plan_decision_payload(_persisted_plan(status='APPROVED'), False, 'APPROVED', 'Motivo', 3)
    assert payload['plan_sha256'] == 'a' * 64


def test_autorizacion_por_capacidad_intacta():
    require_capability({'role': 'superadmin'}, 'customers.provisioningApprove')  # no lanza
    for rol in ('operaciones', 'soporte', 'finanzas'):
        with pytest.raises(HTTPException) as error:
            require_capability({'role': rol}, 'customers.provisioningApprove')
        assert error.value.status_code == 403


@pytest.mark.parametrize('huella', [None, '', 'a' * 63, 'A' * 64, 'g' * 64])
def test_la_huella_almacenada_invalida_falla_cerrado(huella):
    # Verificación server-side: huella persistida ausente, corta o en mayúsculas → 503, sin llamar a MasterERP.
    with pytest.raises(HTTPException) as error:
        _plan_decision_payload(_persisted_plan(manifest_sha256=huella), True, 'APPROVED', 'Motivo', 3)
    assert error.value.status_code == 503 and error.value.detail['error'] == 'plan_hash_invalid'


def test_la_huella_almacenada_valida_pasa():
    # Una huella buena (64 hex en minúscula) sí pasa y se reenvía tal cual.
    payload = _plan_decision_payload(_persisted_plan(manifest_sha256='c' * 64), True, 'APPROVED', 'Motivo', 3)
    assert payload['plan_sha256'] == 'c' * 64


def test_el_detalle_de_auditoria_dice_el_plan_sin_huella():
    detalle = _plan_decision_detail('APPROVED', '00000000-0000-4000-8000-00000000000a', 7)
    assert detalle == 'APPROVED · plan 00000000-0000-4000-8000-00000000000a · versión 7'
    assert 'a' * 64 not in detalle  # la huella no entra en la bitácora de la consola
