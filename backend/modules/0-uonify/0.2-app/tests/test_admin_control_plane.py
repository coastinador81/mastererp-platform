import json
import socket
import threading
from datetime import datetime
from types import SimpleNamespace

import pydantic
import pytest
from fastapi import FastAPI, HTTPException
from fastapi.testclient import TestClient

import app.admin_control_plane as acp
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
# PERSISTIDO. Al decidir, la base sube la versión optimista (trigger guard_plan_approval_state), así
# que repetir con la versión vieja da 409 plan_version_conflict en la fachada; la rama idempotente de
# MasterERP solo se alcanza con la versión aún vigente (dos clics simultáneos). Aquí se fija el borde.

def _persisted_plan(**changes):
    # plan_version (inmutable, 7) y versión OPTIMISTA (3) deliberadamente distintos: la consola manda
    # la optimista (optimisticVersion), así que comparar con plan_version sería el error que detectó el CEO.
    value = dict(id='00000000-0000-4000-8000-00000000000a', plan_version=7,
                 manifest_sha256='a' * 64, status='AWAITING_APPROVAL', version=3,
                 profile='STANDARD_SERVERLESS')
    value.update(changes)
    return value


def _remote_installation(*plans):
    return {'installation': {'id': '00000000-0000-4000-8000-000000000001', 'installation_ref': 'ref-1',
                             'environment': 'DEV', 'region': 'eu-west-1', 'status': 'AWAITING_APPROVAL',
                             'version': 2},
            'assessments': [], 'deployment_runs': [],
            'plans': [{**plan, 'created_at': '2026-01-01T00:00:00+00:00'} for plan in plans]}


def _local_installation():
    return {'nexus_connection_ref': 'nx-1', 'account_label': 'Cuenta', 'region': 'eu-west-1',
            'connection_status': 'OK', 'checked_at': None}


def test_la_respuesta_de_la_consola_no_lleva_ninguna_huella():
    projected = _project_installation(_remote_installation(_persisted_plan()), _local_installation())
    assert projected['plans'] and 'manifestSha256' not in projected['plans'][0]
    assert 'a' * 64 not in json.dumps(projected)


def test_la_decision_no_acepta_la_huella_del_navegador():
    # StrictBody(extra='forbid'): un planSha256 enviado por el navegador se rechaza con 400 invalid_request en la API real (main.py:167).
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


def test_repetir_la_decision_con_la_version_vieja_da_409():
    # La base sube la versión optimista al decidir; repetir con la vieja (3) no coincide con la
    # persistida (4) → 409 plan_version_conflict en la fachada (no se alcanza la rama idempotente).
    with pytest.raises(HTTPException) as error:
        _plan_decision_payload(_persisted_plan(status='APPROVED', version=4), True, 'APPROVED', 'Motivo', 3)
    assert error.value.status_code == 409 and error.value.detail['error'] == 'plan_version_conflict'


def test_misma_version_optimista_y_awaiting_pasa():
    payload = _plan_decision_payload(_persisted_plan(status='AWAITING_APPROVAL', version=3), True, 'APPROVED', 'Motivo', 3)
    assert payload == {'decision': 'APPROVED', 'reason': 'Motivo', 'plan_sha256': 'a' * 64}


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


# --- Hueco del plan obsoleto: GET y decisión con la MISMA regla (encargo del CEO 02-12) ---
# La proyección marca 'SUPERSEDED' el AWAITING que ya no es el vigente, así la consola no ofrece un
# plan que la decisión rechazaría con 409. Vigencia por plan_version máximo, sin fiarse del orden.

def _plan(sufijo, plan_version, status, optimista=1):
    return _persisted_plan(id='00000000-0000-4000-8000-00000000000' + sufijo,
                           plan_version=plan_version, status=status, version=optimista)


def test_un_awaiting_que_no_es_el_vigente_se_proyecta_superseded():
    proyectado = _project_installation(_remote_installation(_plan('b', 2, 'APPROVED'),
                                                            _plan('a', 1, 'AWAITING_APPROVAL')), _local_installation())
    assert {p['version']: p['status'] for p in proyectado['plans']} == {2: 'APPROVED', 1: 'SUPERSEDED'}


def test_de_dos_awaiting_solo_el_de_version_maxima_sigue_pendiente():
    proyectado = _project_installation(_remote_installation(_plan('b', 2, 'AWAITING_APPROVAL'),
                                                            _plan('a', 1, 'AWAITING_APPROVAL')), _local_installation())
    assert {p['version']: p['status'] for p in proyectado['plans']} == {2: 'AWAITING_APPROVAL', 1: 'SUPERSEDED'}


def test_la_vigencia_proyectada_no_depende_del_orden_de_masererp():
    v2, v1 = _plan('b', 2, 'AWAITING_APPROVAL'), _plan('a', 1, 'AWAITING_APPROVAL')
    directo = _project_installation(_remote_installation(v2, v1), _local_installation())['plans']
    inverso = _project_installation(_remote_installation(v1, v2), _local_installation())['plans']
    esperado = {2: 'AWAITING_APPROVAL', 1: 'SUPERSEDED'}
    assert {p['version']: p['status'] for p in directo} == esperado
    assert {p['version']: p['status'] for p in inverso} == esperado


# --- Pruebas de la ruta POST .../plans/{id}/decision y de _locate_plan (encargo del CEO 02-12) ---
# Sin Postgres: FastAPI + TestClient con el router de routes(settings, database); una BD falsa
# (connect() como context manager; execute() devuelve filas dict con fetchone/fetchall) y monkeypatch
# en el módulo de require_origin, require_admin, audit y _remote. require_capability es el REAL.

_PLAN_ID = '00000000-0000-4000-8000-00000000000a'


class _Result:
    def __init__(self, rows): self._rows = rows
    def fetchone(self): return self._rows[0] if self._rows else None
    def fetchall(self): return list(self._rows)


class _FakeConnection:
    def __init__(self, binding, installation_ids):
        self._binding, self._installation_ids = binding, installation_ids

    def execute(self, sql, params=()):
        if 'admin_customer_control_bindings' in sql:
            return _Result([self._binding] if self._binding else [])
        if 'admin_customer_installations' in sql:
            return _Result([{'installation_id': iid} for iid in self._installation_ids])
        return _Result([])

    def __enter__(self): return self
    def __exit__(self, *exc): return False


class _FakeDatabase:
    def __init__(self, binding, installation_ids):
        self._binding, self._installation_ids = binding, installation_ids

    def connect(self):
        return _FakeConnection(self._binding, self._installation_ids)


def _error(response):
    body = response.json()
    if 'error' in body:
        return body['error']
    detail = body.get('detail')
    return detail.get('error') if isinstance(detail, dict) else None


def _client(monkeypatch, *, role, installation_ids, remotes, capture):
    binding = {'customer_id': 'cli-1', 'tenant_id': 'ten-1', 'company_id': 'comp-1'}
    monkeypatch.setattr(acp, 'require_origin', lambda incoming, origin: None)
    monkeypatch.setattr(acp, 'require_admin', lambda connection, incoming: {'id': 'adm-1', 'role': role})
    monkeypatch.setattr(acp, 'audit',
                        lambda connection, admin, action, **kw: capture.setdefault('audit', []).append((action, kw)))

    def fake_remote(method, path, binding_, admin_, payload=None):
        capture.setdefault('calls', []).append((method, path))  # GET y POST, para fijar «ni una llamada»
        if method == 'POST':
            capture.setdefault('post', []).append((path, payload))
            return {}
        for iid, inst in remotes.items():
            if iid in path:
                return inst
        return {'plans': []}

    monkeypatch.setattr(acp, '_remote', fake_remote)
    application = FastAPI()
    application.include_router(acp.routes(SimpleNamespace(origin='https://dev'),
                                          _FakeDatabase(binding, installation_ids)))
    return TestClient(application)


def _decide(client, body):
    return client.post('/api/admin/customers/cli-1/control-plane/plans/' + _PLAN_ID + '/decision', json=body)


def test_ruta_plan_que_no_pertenece_al_cliente_da_404_sin_llamar_a_masererp(monkeypatch):
    capture = {}
    ajeno = _persisted_plan(id='00000000-0000-4000-8000-0000000000ff')
    client = _client(monkeypatch, role='superadmin', installation_ids=['inst-uno'],
                     remotes={'inst-uno': _remote_installation(ajeno)}, capture=capture)
    response = _decide(client, {'decision': 'APPROVED', 'reason': 'Motivo', 'version': 3})
    assert response.status_code == 404 and _error(response) == 'plan_not_found'
    assert 'post' not in capture  # no se llamó al POST de MasterERP


def test_ruta_encuentra_el_plan_en_la_segunda_instalacion_vigente_por_version_maxima(monkeypatch):
    capture = {}
    objetivo = _persisted_plan(id=_PLAN_ID, plan_version=5, version=3, manifest_sha256='d' * 64)
    vieja = _persisted_plan(id='00000000-0000-4000-8000-0000000000e1', plan_version=2, version=9)
    # El objetivo (plan_version 5, el máximo) va DESPUÉS de la vieja: vigente por máximo, no por orden.
    client = _client(monkeypatch, role='superadmin', installation_ids=['inst-uno', 'inst-dos'],
                     remotes={'inst-uno': _remote_installation(_persisted_plan(id='00000000-0000-4000-8000-0000000000aa')),
                              'inst-dos': _remote_installation(vieja, objetivo)}, capture=capture)
    response = _decide(client, {'decision': 'APPROVED', 'reason': 'Motivo', 'version': 3})
    assert response.status_code == 200
    assert capture['post'][0][1] == {'decision': 'APPROVED', 'reason': 'Motivo', 'plan_sha256': 'd' * 64}


def test_ruta_rol_con_review_pero_sin_approve_da_403_sin_tocar_masererp(monkeypatch):
    # 'operaciones' tiene customers.provisioningReview pero NO provisioningApprove: la ruta pide Approve.
    capture = {}
    client = _client(monkeypatch, role='operaciones', installation_ids=['inst-uno'],
                     remotes={'inst-uno': _remote_installation(_persisted_plan(id=_PLAN_ID))}, capture=capture)
    response = _decide(client, {'decision': 'APPROVED', 'reason': 'Motivo', 'version': 3})
    assert response.status_code == 403
    assert 'calls' not in capture  # ni un GET ni un POST a MasterERP antes del 403


def test_ruta_caso_bueno_envia_huella_persistida_y_audita_sin_huella(monkeypatch):
    capture = {}
    objetivo = _persisted_plan(id=_PLAN_ID, plan_version=7, version=3, manifest_sha256='e' * 64)
    client = _client(monkeypatch, role='superadmin', installation_ids=['inst-uno'],
                     remotes={'inst-uno': _remote_installation(objetivo)}, capture=capture)
    response = _decide(client, {'decision': 'APPROVED', 'reason': 'Motivo', 'version': 3})
    assert response.status_code == 200 and response.json() == {'ok': True}
    assert capture['post'][0][1] == {'decision': 'APPROVED', 'reason': 'Motivo', 'plan_sha256': 'e' * 64}
    accion, kw = capture['audit'][0]
    assert accion == 'customer.provisioning.plan_decision'
    assert kw['detail'] == 'APPROVED · plan ' + _PLAN_ID + ' · versión 7'
    assert 'e' * 64 not in kw['detail']


def test_ruta_rechaza_el_cuerpo_con_planSha256(monkeypatch):
    # StrictBody(extra='forbid'): en esta app de prueba sale 422; en la API real main.py:167 lo
    # convierte en 400 invalid_request.
    capture = {}
    client = _client(monkeypatch, role='superadmin', installation_ids=['inst-uno'],
                     remotes={'inst-uno': _remote_installation(_persisted_plan(id=_PLAN_ID))}, capture=capture)
    response = _decide(client, {'decision': 'APPROVED', 'reason': 'Motivo', 'version': 3, 'planSha256': 'a' * 64})
    assert response.status_code == 422
    assert 'post' not in capture


# --- Cierre del riesgo del plan ya decidido (encargo del CEO 02-12, última ronda) ---
# Orden en la decisión: versión optimista → plan_already_decided (status ≠ AWAITING) → plan_superseded
# (AWAITING no vigente) → huella. Así un plan ya decidido NO llega a MasterERP y no revive la instalación.

def test_ruta_awaiting_no_vigente_da_409_plan_superseded_sin_post(monkeypatch):
    # [v2 AWAITING, v1 AWAITING], decisión sobre v1 con su versión correcta → superseded, sin POST.
    capture = {}
    v2 = _persisted_plan(id='00000000-0000-4000-8000-0000000000b2', plan_version=2, version=8)
    v1 = _persisted_plan(id=_PLAN_ID, plan_version=1, version=3)
    client = _client(monkeypatch, role='superadmin', installation_ids=['inst-uno'],
                     remotes={'inst-uno': _remote_installation(v2, v1)}, capture=capture)
    response = _decide(client, {'decision': 'APPROVED', 'reason': 'Motivo', 'version': 3})
    assert response.status_code == 409 and _error(response) == 'plan_superseded'
    assert 'post' not in capture


def test_ruta_vigente_en_medio_de_la_lista_200_y_post(monkeypatch):
    # Objetivo = plan_version máximo pero EN MEDIO [v1, objetivo, v2]: caen las mutaciones plans[0] y plans[-1].
    capture = {}
    v1 = _persisted_plan(id='00000000-0000-4000-8000-0000000000c1', plan_version=1, version=5)
    objetivo = _persisted_plan(id=_PLAN_ID, plan_version=3, version=3, manifest_sha256='d' * 64)
    v2 = _persisted_plan(id='00000000-0000-4000-8000-0000000000c2', plan_version=2, version=6)
    client = _client(monkeypatch, role='superadmin', installation_ids=['inst-uno'],
                     remotes={'inst-uno': _remote_installation(v1, objetivo, v2)}, capture=capture)
    response = _decide(client, {'decision': 'APPROVED', 'reason': 'Motivo', 'version': 3})
    assert response.status_code == 200
    assert capture['post'][0][1] == {'decision': 'APPROVED', 'reason': 'Motivo', 'plan_sha256': 'd' * 64}


def test_ruta_vigente_ya_aprobado_da_409_plan_already_decided_sin_post(monkeypatch):
    capture = {}
    objetivo = _persisted_plan(id=_PLAN_ID, plan_version=4, version=3, status='APPROVED')  # vigente y ya decidido
    client = _client(monkeypatch, role='superadmin', installation_ids=['inst-uno'],
                     remotes={'inst-uno': _remote_installation(objetivo)}, capture=capture)
    response = _decide(client, {'decision': 'APPROVED', 'reason': 'Motivo', 'version': 3})
    assert response.status_code == 409 and _error(response) == 'plan_already_decided'
    assert 'post' not in capture


def test_ruta_no_vigente_ya_aprobado_da_409_plan_already_decided_sin_post(monkeypatch):
    # Ya decidido y NO vigente: already_decided va ANTES que superseded, y sin POST (no revive la instalación).
    capture = {}
    vigente = _persisted_plan(id='00000000-0000-4000-8000-0000000000d9', plan_version=5, version=1)
    objetivo = _persisted_plan(id=_PLAN_ID, plan_version=2, version=3, status='APPROVED')
    client = _client(monkeypatch, role='superadmin', installation_ids=['inst-uno'],
                     remotes={'inst-uno': _remote_installation(vigente, objetivo)}, capture=capture)
    response = _decide(client, {'decision': 'APPROVED', 'reason': 'Motivo', 'version': 3})
    assert response.status_code == 409 and _error(response) == 'plan_already_decided'
    assert 'post' not in capture


def test_un_plan_decidido_no_vigente_conserva_su_status_no_superseded():
    # Proyección: un APPROVED no vigente se queda APPROVED (solo los AWAITING no vigentes son SUPERSEDED).
    proyectado = _project_installation(_remote_installation(_plan('b', 2, 'AWAITING_APPROVAL'),
                                                            _plan('a', 1, 'APPROVED')), _local_installation())
    assert {p['version']: p['status'] for p in proyectado['plans']} == {2: 'AWAITING_APPROVAL', 1: 'APPROVED'}


def test_remote_json_timestamps_are_projected_without_datetime_methods():
    remote = _remote_installation(_persisted_plan())
    remote['deployment_runs'] = [
        {'id': 'run-1', 'plan_id': 'plan-1', 'attempt': 1, 'operation_mode': 'ADOPT_EXISTING',
         'status': 'QUEUED', 'created_at': '2026-12-17T12:00:00+00:00',
         'finished_at': None, 'error_code': None},
        {'id': 'run-2', 'plan_id': 'plan-1', 'attempt': 2, 'operation_mode': 'ADOPT_EXISTING',
         'status': 'SUCCEEDED', 'created_at': '2026-12-17T12:01:00+00:00',
         'finished_at': '2026-12-17T12:02:00+00:00', 'error_code': None},
    ]
    local = _local_installation()
    local['checked_at'] = datetime(2026, 12, 17, 12)
    projected = _project_installation(remote, local)
    assert projected['plans'][0]['createdAt'] == '2026-01-01T00:00:00+00:00'
    assert projected['runs'][0]['createdAt'] == '2026-12-17T12:00:00+00:00'
    assert projected['runs'][0]['finishedAt'] is None
    assert projected['runs'][1]['finishedAt'] == '2026-12-17T12:02:00+00:00'
    assert projected['connection']['checkedAt'] == '2026-12-17T12:00:00'
    json.dumps(projected)
