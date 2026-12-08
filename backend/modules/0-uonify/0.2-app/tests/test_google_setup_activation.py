"""«Preparar este proyecto» (H2, dueño 07-12-2026): Uony sigue en el proyecto activo hasta «Listo».

Condiciones de REA (REA-H2-PREPARAR-PROYECTO-20261207):
1) ninguno de los cuatro sitios que escribían la conexión (elegir proyecto, revisar, el reintento y
   configure) la cambia mientras se prepara otro proyecto, y el reintento ya no aborta en falso;
2) el paso a activo solo ocurre al pasar la prueba de IA o al elegir a propósito un proyecto ya
   preparado; una relectura, la rama verified de una relectura o un GET nunca activan;
3) si el cliente elige otro proyecto a mitad, el anterior ya no se activa;
4) project_check existe en dos tablas y cada consulta nombra la suya.
Google es siempre falso: ninguna prueba habla con un proveedor real.
"""
import ast
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from threading import Event
from conftest import client_for
from test_google_setup import SetupCloud, BASE, body, start
from test_google_setup_recovery import retry

A, B, C = 'customer-project', 'second-project', 'third-project'
APP = Path(__file__).resolve().parents[1] / 'app'


class Projects(SetupCloud):
    def __init__(self):
        super().__init__()
        for identifier, name, number in ((B, 'Segundo proyecto', '22222'), (C, 'Tercer proyecto', '33333')):
            self.saved[identifier] = {'id': identifier, 'name': name, 'resource': 'projects/' + number}

    def projects(self, token):
        return list(self.saved.values())


def active(db):
    with db.connect() as c:
        return c.execute('SELECT project_id,project_name,project_check FROM google_cloud_connections').fetchone()


def stored(db, operation_id):
    with db.connect() as c:
        return c.execute('SELECT * FROM google_setup_operations WHERE id=%s', (operation_id,)).fetchone()


def prepare(client, project, **values):
    response = client.post(BASE + '/setup', json=body(projectId=project, **values))
    assert response.status_code == 200, response.text
    return response.json()


def ready_on_a(client, google, cloud, db):
    """Cuenta dada de alta con A preparado y activo, tras una sola prueba de IA."""
    start(client, google, cloud)
    first = prepare(client, A)
    assert first['operation']['status'] == 'ready' and first['connection']['projectId'] == A
    assert active(db)['project_check']['ready'] is True and cloud.probes == 1
    return active(db)


def test_preparar_otro_proyecto_no_cambia_el_activo_hasta_listo_y_si_falla_sigue_en_el_anterior(environment):
    config, google, db = environment
    cloud = Projects()
    with client_for(config, google, cloud=cloud) as client:
        before = ready_on_a(client, google, cloud, db)
        # Elegir B en la lista solo lo consulta: devuelve sus comprobaciones y no toca la conexión.
        chosen = client.put(BASE + '/project', json={'projectId': B})
        assert chosen.status_code == 200, chosen.text
        listed = chosen.json()['candidate']
        assert listed['projectId'] == B and listed['projectName'] == 'Segundo proyecto'
        assert listed['checks']['ready'] is False and listed['prepared'] is False
        assert chosen.json()['connection']['projectId'] == A and active(db) == before
        # configure prepara B hasta la prueba de IA y guarda sus comprobaciones en la operación.
        request = body(projectId=B, modelTestConsent=False)
        waiting = client.post(BASE + '/setup', json=request).json()
        assert waiting['operation']['projectId'] == B and waiting['operation']['step'] == 'model'
        assert waiting['operation']['status'] == 'action_required'
        assert waiting['connection']['projectId'] == A and active(db) == before
        assert stored(db, request['requestId'])['project_check']['ready'] is True
        # Chat, voz y Estudio siguen leyendo A; la tarjeta ve B como preparación en curso.
        state = client.get('/api/onboarding/setup').json()
        assert state['cloud']['projectId'] == A and state['aiReady'] is True
        assert state['cloud']['operation']['projectId'] == B
        services = client.get('/api/uony/services').json()
        assert services['projectId'] == A and services['projectReady'] is True
        # Revisar la conexión de B (sin generar) tampoco lo activa.
        reviewed = client.post(BASE + '/setup/' + request['requestId'] + '/diagnostics')
        assert reviewed.status_code == 200, reviewed.text
        assert reviewed.json()['connection']['projectId'] == A and active(db) == before
        assert cloud.probes == 1
        # La prueba de IA de B falla: Uony se queda en A, sin nada que deshacer.
        cloud.probe_error = 'permission_denied'
        failed = client.post(BASE + '/setup', json={'requestId': request['requestId'], 'modelTestConsent': True}).json()
        assert failed['operation']['modelTest'] == 'failed' and failed['connection']['projectId'] == A
        assert active(db) == before and cloud.probes == 2
        assert client.get('/api/onboarding/setup').json()['aiReady'] is True


def test_el_reintento_prepara_su_proyecto_sin_abortar_y_lo_activa_solo_al_pasar(environment):
    config, google, db = environment
    cloud = Projects()
    with client_for(config, google, cloud=cloud) as client:
        before = ready_on_a(client, google, cloud, db)
        cloud.probe_error = 'google_unavailable'
        uncertain = prepare(client, B)['operation']
        assert uncertain['modelTest'] == 'unknown' and active(db) == before
        cloud.probe_error = None
        # Antes, el reintento exigía que la conexión ya apuntase a B: con A activo abortaba en falso.
        again = client.post(BASE + '/setup', json=retry(uncertain))
        assert again.status_code == 200, again.text
        operation = again.json()['operation']
        assert operation['status'] == 'ready' and operation['retryOf'] == uncertain['id']
        assert again.json()['connection']['projectId'] == B and active(db)['project_id'] == B
        assert active(db)['project_check'] == stored(db, operation['id'])['project_check']
        assert cloud.probes == 3


def test_releer_nunca_activa_y_elegir_a_proposito_uno_ya_preparado_activa_sin_otra_prueba(environment):
    config, google, db = environment
    cloud = Projects()
    with client_for(config, google, cloud=cloud) as client:
        ready_on_a(client, google, cloud, db)
        first_b = body(projectId=B)
        assert client.post(BASE + '/setup', json=first_b).json()['connection']['projectId'] == B
        assert prepare(client, C)['connection']['projectId'] == C
        assert cloud.probes == 3
        # Relecturas de la operación de B, que ya está en 'passed': ninguna devuelve Uony a B.
        reread = client.post(BASE + '/setup', json={'requestId': first_b['requestId']}).json()
        assert reread['operation']['status'] == 'ready' and reread['connection']['projectId'] == C
        assert client.get(BASE + '/setup').json()['connection']['projectId'] == C
        stale = client.post(BASE + '/setup/' + first_b['requestId'] + '/diagnostics')
        assert stale.status_code == 409 and stale.json()['error'] == 'setup_project_changed'
        assert stale.json()['message'] == 'Empezaste otra preparación después de esta. Continúa con la más reciente.'
        listed = client.put(BASE + '/project', json={'projectId': B}).json()
        assert listed['candidate']['prepared'] is True and listed['connection']['projectId'] == C
        assert active(db)['project_id'] == C and cloud.probes == 3
        # Elegir B a propósito (operación nueva): ya está preparado, así que se activa al momento,
        # sin otra prueba de pago y sin pedir de nuevo el consentimiento de la prueba.
        chosen = prepare(client, B, modelTestConsent=False)
        assert chosen['operation']['status'] == 'ready' and chosen['operation']['modelTest'] == 'passed'
        assert chosen['connection']['projectId'] == B and active(db)['project_check']['ready'] is True
        assert cloud.probes == 3


def test_si_elige_otro_proyecto_a_mitad_el_anterior_termina_pero_no_se_activa(environment):
    config, google, db = environment
    cloud = Projects()
    with client_for(config, google, cloud=cloud) as client:
        ready_on_a(client, google, cloud, db)
        paused = body(projectId=B, modelTestConsent=False)
        assert client.post(BASE + '/setup', json=paused).json()['operation']['status'] == 'action_required'
        # El cliente cambia de idea: C es ahora su selección vigente y se activa al pasar su prueba.
        assert prepare(client, C)['connection']['projectId'] == C
        # Retomar B completa su prueba (B queda preparado), pero ya no es lo que el cliente eligió.
        late = client.post(BASE + '/setup', json={'requestId': paused['requestId'], 'modelTestConsent': True}).json()
        assert late['operation']['status'] == 'ready' and late['operation']['modelTest'] == 'passed'
        assert late['connection']['projectId'] == C and active(db)['project_id'] == C
        assert cloud.probes == 3


def test_dos_elecciones_seguidas_se_hacen_en_orden_y_gana_la_ultima(environment):
    config, google, db = environment
    cloud = Projects()
    with client_for(config, google, cloud=cloud) as client:
        ready_on_a(client, google, cloud, db)
        entered, release = Event(), Event()
        actual = cloud.probe_model
        def waiting(*args):
            entered.set()
            assert release.wait(5)
            return actual(*args)
        cloud.probe_model = waiting
        with ThreadPoolExecutor(max_workers=2) as pool:
            first = pool.submit(client.post, BASE + '/setup', json=body(projectId=B))
            assert entered.wait(5)
            # Elegir C mientras B hace su prueba: espera a que B termine y no se mezcla con ella.
            second = pool.submit(client.post, BASE + '/setup', json=body(projectId=C))
            release.set()
            assert first.result(timeout=10).json()['connection']['projectId'] == B
            assert second.result(timeout=10).json()['connection']['projectId'] == C
        assert active(db)['project_id'] == C and cloud.probes == 3


def sql_texts():
    for path in sorted(APP.rglob('*.py')):
        for node in ast.walk(ast.parse(path.read_text(encoding='utf-8'))):
            if isinstance(node, ast.Constant) and isinstance(node.value, str):
                text = ' '.join(node.value.split())
                if text.split(' ', 1)[0].upper() in ('SELECT', 'UPDATE', 'INSERT', 'DELETE', 'WITH'):
                    yield path.name, text


def test_cada_consulta_de_project_check_nombra_su_tabla_y_nunca_mezcla_las_dos():
    texts = list(sql_texts())
    assert len(texts) > 100
    for name, text in texts:
        assert not ('google_setup_operations' in text and 'google_cloud_connections' in text), (name, text)
        if 'project_check' in text:
            assert 'google_setup_operations' in text or 'google_cloud_connections' in text, (name, text)
    # El único que cambia el proyecto activo es el paso a activo (el alta OAuth solo lo conserva o lo vacía).
    writers = [(name, text) for name, text in texts if text.startswith('UPDATE google_cloud_connections')
               and ('project_id=' in text.split(' WHERE ')[0] or 'project_check=' in text.split(' WHERE ')[0])]
    assert [name for name, _ in writers] == ['google_setup_activation.py']
