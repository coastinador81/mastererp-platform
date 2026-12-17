"""Estudio paso 4.1 «Elementos» (05-12): GET y POST /api/uony/estudio/elements, condiciones C1-C7 del Consultor.

Offline: base falsa en memoria y GCS falso (tests/estudio_subida_fake.py). La prueba de verdad es la del dueño
por la interfaz real de dev.uonify.com.
"""
import hashlib
from types import SimpleNamespace

import pytest
from fastapi import HTTPException
from fastapi.testclient import TestClient

from app import creative_estudio_elements_routes as elements_routes
from app.creative_clips_only_owned_input import clips_only_record_owned_input
from app.creative_storage_transport import StorageTransportError
from app.google_cloud_provider import CloudError
from app.main import body_limit
from estudio_subida_fake import OTRO, OWNER, ORIGIN, Base, ajustes, jpeg, montar, png

RUTA = '/api/uony/estudio/elements'
PREVIO = '11111111-2222-4333-8444-555555555555'


@pytest.fixture
def base():
    return Base()


def cliente(app):
    return TestClient(app, base_url='http://testserver')


def crear(client, tipo='product', nombre='Taza azul', fotos=None, origen=ORIGIN):
    fotos = [('files', (f'f{i}.jpg', data, mime)) for i, (data, mime) in enumerate(
        fotos if fotos is not None else [(jpeg('a'), 'image/jpeg')])]
    datos = {k: v for k, v in (('type', tipo), ('name', nombre)) if v is not None}
    return client.post(RUTA, data=datos, files=fotos or None, headers={'Origin': origen})


def assert_card_safe(texto):
    for prohibido in ('gs://', 'creative/users', 'uonify-estudio-pruebas', 'sha', 'generation', 'http'):
        assert prohibido not in texto


def sin_cambios(base, gcs):
    assert not base.owned and not base.elements and not base.refs and not gcs.subidas


def test_camino_feliz_una_foto(monkeypatch, base):
    app, gcs = montar(monkeypatch, base)
    r = crear(cliente(app))
    assert r.status_code == 201
    el = r.json()['element']
    assert set(el) == {'id', 'type', 'name', 'photoCount'}
    assert (el['type'], el['name'], el['photoCount']) == ('product', 'Taza azul', 1)
    assert_card_safe(r.text)
    fila, = base.elements
    assert (fila['user_id'], fila['id'], fila['uonify_project_id'], fila['is_real_person'],
            fila['voice_prebuilt_id'], fila['consent_input_id']) == (OWNER, el['id'], None, False, None, None)
    entrada, = base.owned
    assert (entrada['origin'], entrada['kind'], entrada['authorization_state']) == ('upload', 'image', 'allowed')
    assert base.refs == [{'user_id': OWNER, 'element_id': el['id'], 'position': 0, 'input_id': entrada['id']}]
    assert len(gcs.subidas) == 1 and base.abiertas == 0
    # FASE 1 y FASE 3: dos conexiones cortas; ninguna durante la subida (lo comprueba el GCS falso).
    assert base.conexiones == 2


def test_camino_feliz_tres_fotos_en_orden(monkeypatch, base):
    app, gcs = montar(monkeypatch, base)
    fotos = [(jpeg('uno'), 'image/jpeg'), (png('dos'), 'image/png'), (jpeg('tres'), 'image/jpeg')]
    r = crear(cliente(app), tipo='character', nombre='  Lucía  ', fotos=fotos)
    assert r.status_code == 201
    el = r.json()['element']
    assert (el['type'], el['name'], el['photoCount']) == ('character', 'Lucía', 3)
    assert [s.sha256 for s in gcs.subidas] == [o['sha256'] for o in base.owned]
    por_id = {o['id']: o['sha256'] for o in base.owned}
    refs = sorted(base.refs, key=lambda r: r['position'])
    assert [r['position'] for r in refs] == [0, 1, 2]
    assert [por_id[r['input_id']] for r in refs] == [s.sha256 for s in gcs.subidas]
    assert base.elements[0]['is_real_person'] is False


def test_id_efectivo_con_foto_ya_propia(monkeypatch, base):
    """C2: la segunda foto ya era propia (dedupe por sha256) → la referencia liga el id EXISTENTE."""
    repetida = png('ya-subida')
    base.input(id=PREVIO, sha256=hashlib.sha256(repetida).hexdigest())
    app, gcs = montar(monkeypatch, base)
    r = crear(cliente(app), fotos=[(jpeg('nueva'), 'image/jpeg'), (repetida, 'image/png')])
    assert r.status_code == 201 and r.json()['element']['photoCount'] == 2
    refs = sorted(base.refs, key=lambda r: r['position'])
    assert refs[1]['input_id'] == PREVIO
    assert len(base.owned) == 2  # la ya propia no se duplica
    assert PREVIO not in r.text


def test_id_efectivo_revocado_se_rechaza(monkeypatch, base):
    repetida = jpeg('revocada')
    base.input(id=PREVIO, sha256=hashlib.sha256(repetida).hexdigest(), estado='revoked')
    app, gcs = montar(monkeypatch, base)
    r = crear(cliente(app), fotos=[(repetida, 'image/jpeg')])
    assert r.status_code == 400 and r.json()['error'] == 'upload_rejected'
    assert not base.elements and not base.refs and len(base.owned) == 1


def test_fotos_byte_identicas_409_sin_subir(monkeypatch, base):
    app, gcs = montar(monkeypatch, base)
    misma = jpeg('igual')
    r = crear(cliente(app), fotos=[(misma, 'image/jpeg'), (misma, 'image/jpeg')])
    assert r.status_code == 409 and r.json()['error'] == 'element_duplicate_photos'
    sin_cambios(base, gcs)
    assert base.conexiones == 0


def test_mismo_id_efectivo_en_fase_3_revierte_todo(monkeypatch, base):
    """C3 + C4: si dos fotos resuelven al mismo id efectivo, 409 limpio y la txn revierte los inputs."""
    app, gcs = montar(monkeypatch, base)
    vistos = []

    def registrar(c, **kw):
        efectivo = clips_only_record_owned_input(c, **kw)
        vistos.append(efectivo)
        return vistos[0]

    monkeypatch.setattr(elements_routes, 'clips_only_record_owned_input', registrar)
    r = crear(cliente(app), fotos=[(jpeg('x'), 'image/jpeg'), (jpeg('y'), 'image/jpeg')])
    assert r.status_code == 409 and r.json()['error'] == 'element_duplicate_photos'
    assert not base.owned and not base.elements and not base.refs


def test_fallo_al_insertar_referencias_revierte_todo(monkeypatch, base):
    """C4: un fallo en la fase 3 no deja ni inputs ni elemento a medias."""
    base.fallar_referencias = True
    app, gcs = montar(monkeypatch, base)
    r = crear(cliente(app), fotos=[(jpeg('x'), 'image/jpeg'), (jpeg('y'), 'image/jpeg')])
    assert r.status_code == 503
    assert not base.owned and not base.elements and not base.refs
    assert len(gcs.subidas) == 2  # los objetos GCS quedan huérfanos inofensivos


def test_nombre_repetido_409_sin_subir(monkeypatch, base):
    base.elemento(id=PREVIO, name='Taza Azul')
    app, gcs = montar(monkeypatch, base)
    r = crear(cliente(app), nombre='  taza azul ')
    assert r.status_code == 409 and r.json()['error'] == 'element_name_taken'
    assert not gcs.subidas and len(base.elements) == 1 and not base.owned


def test_nombre_de_otro_dueno_no_choca(monkeypatch, base):
    base.elemento(id=PREVIO, name='Taza azul', user_id=OTRO)
    app, gcs = montar(monkeypatch, base)
    assert crear(cliente(app)).status_code == 201


def test_nombre_ocupado_durante_la_subida_409_y_revierte(monkeypatch, base):
    """C6 best-effort: se re-chequea en la fase 3; la carrera entre fases también da 409 limpio."""
    app, gcs = montar(monkeypatch, base)
    gcs.antes = lambda: base.elements or base.elemento(id=PREVIO, name='Taza azul')
    r = crear(cliente(app))
    assert r.status_code == 409 and r.json()['error'] == 'element_name_taken'
    assert [e['id'] for e in base.elements] == [PREVIO] and not base.owned and not base.refs


@pytest.mark.parametrize('tipo,nombre,n_fotos', [
    ('persona', 'Taza', 1), (None, 'Taza', 1), ('product', '', 1), ('product', '   ', 1),
    ('product', None, 1), ('product', 'x' * 121, 1), ('product', 'Taza\nazul', 1),
    ('product', 'Taza', 0), ('product', 'Taza', 4), ('product', 'Taza', 5)])
def test_peticion_invalida_422_sin_conexion(monkeypatch, base, tipo, nombre, n_fotos):
    app, gcs = montar(monkeypatch, base)
    fotos = [(jpeg(f'f{i}'), 'image/jpeg') for i in range(n_fotos)]
    r = crear(cliente(app), tipo=tipo, nombre=nombre, fotos=fotos)
    assert r.status_code == 422 and r.json()['error'] == 'element_invalid'
    assert isinstance(r.json()['message'], str) and r.json()['message']
    sin_cambios(base, gcs)
    assert base.conexiones == 0


def test_nombre_de_120_caracteres_vale(monkeypatch, base):
    app, gcs = montar(monkeypatch, base)
    assert crear(cliente(app), tipo='place', nombre='n' * 120).status_code == 201


def test_estilo_ya_no_se_crea(monkeypatch, base):
    # 11-12-2026 (dueño): Estilo retirado; la luz, el ángulo y la cámara van en la indicación de cada plano.
    app, gcs = montar(monkeypatch, base)
    assert crear(cliente(app), tipo='style', nombre='Noche').status_code == 422


def test_cuerpo_json_422(monkeypatch, base):
    app, gcs = montar(monkeypatch, base)
    r = cliente(app).post(RUTA, json={'type': 'product', 'name': 'Taza'}, headers={'Origin': ORIGIN})
    assert r.status_code == 422 and r.json()['error'] == 'element_invalid'


@pytest.mark.parametrize('data,mime', [(b'GIF89a-xxxx', 'image/gif'), (png('p'), 'image/jpeg'),
                                       (jpeg('j'), 'image/png'), (b'', 'image/jpeg')])
def test_tipo_de_imagen_no_admitido(monkeypatch, base, data, mime):
    app, gcs = montar(monkeypatch, base)
    r = crear(cliente(app), fotos=[(jpeg('buena'), 'image/jpeg'), (data, mime)])
    assert r.status_code == 400 and r.json()['error'] == 'upload_rejected'
    sin_cambios(base, gcs)
    assert base.conexiones == 0


def test_foto_de_mas_de_10_mib_413(monkeypatch, base):
    app, gcs = montar(monkeypatch, base)
    grande = jpeg('g', relleno=10 * 1024 * 1024)
    r = crear(cliente(app), fotos=[(grande, 'image/jpeg')])
    assert r.status_code == 413 and r.json()['error'] == 'upload_too_large'
    sin_cambios(base, gcs)
    assert base.conexiones == 0


def test_sin_allowlist_403(monkeypatch, base):
    app, gcs = montar(monkeypatch, base, settings=ajustes(creative_upload_pilot_user_ids=()))
    r = crear(cliente(app))
    assert r.status_code == 403 and r.json()['error'] == 'pilot_only'
    sin_cambios(base, gcs)


def test_sin_acceso_vigente_no_crea_ni_sube(monkeypatch, base):
    """Mismo acceso que el listado: quien no podría ver sus elementos tampoco los crea (antes de subir)."""
    app, gcs = montar(monkeypatch, base)

    def sin_acceso(_c, _user):
        raise HTTPException(402, detail={'error': 'access_required', 'message': 'Activa tu plan.'})

    monkeypatch.setattr(elements_routes, '_active_user', sin_acceso)
    r = crear(cliente(app))
    assert r.status_code == 402 and r.json()['error'] == 'access_required'
    sin_cambios(base, gcs)


def test_sin_sesion_401(monkeypatch, base):
    app, gcs = montar(monkeypatch, base, sesion=False)
    assert crear(cliente(app)).status_code == 401
    sin_cambios(base, gcs)


def test_origen_ajeno_403(monkeypatch, base):
    app, gcs = montar(monkeypatch, base)
    r = crear(cliente(app), origen='https://malo.example')
    assert r.status_code == 403 and r.json()['error'] == 'invalid_origin'
    assert base.conexiones == 0


@pytest.mark.parametrize('cambio', [{'status': 'pending'}, {'project_check': {'ready': False}},
                                    {'scope': 'openid'}, {'google_subject': 'otro-sujeto'}, None])
def test_conexion_no_lista_409(monkeypatch, base, cambio):
    if cambio is None:
        base.conexion = None
    else:
        base.conexion.update(cambio)
    app, gcs = montar(monkeypatch, base)
    r = crear(cliente(app))
    assert r.status_code == 409 and r.json()['error'] == 'cloud_not_ready'
    sin_cambios(base, gcs)


def test_sin_bucket_503(monkeypatch, base):
    app, gcs = montar(monkeypatch, base, settings=ajustes(creative_output_buckets=()))
    r = crear(cliente(app))
    assert r.status_code == 503 and r.json()['error'] == 'upload_unavailable'


def test_token_no_valido_503(monkeypatch, base):
    base.conexion['refresh_encrypted'] = 'no-es-fernet'
    app, gcs = montar(monkeypatch, base)
    r = crear(cliente(app))
    assert r.status_code == 503 and r.json()['error'] == 'upload_unavailable'
    sin_cambios(base, gcs)


@pytest.mark.parametrize('codigo,status,error', [('reauthorize', 409, 'cloud_not_ready'),
                                                   ('google_unavailable', 503, 'upload_unavailable')])
def test_refresco_de_google_falla_sin_500(monkeypatch, base, codigo, status, error):
    app, gcs = montar(monkeypatch, base)
    app.router.routes.clear()

    def caida(_refresh):
        raise CloudError(codigo)

    app.include_router(elements_routes.routes(ajustes(), base, SimpleNamespace(refresh=caida)))
    r = crear(cliente(app))
    assert r.status_code == status and r.json()['error'] == error
    assert_card_safe(r.text)
    sin_cambios(base, gcs)


def test_fallo_de_gcs_400_generico_sin_filas(monkeypatch, base):
    app, gcs = montar(monkeypatch, base)
    gcs.error = StorageTransportError('El bucket GCS no cumple: gs://uonify-estudio-pruebas/creative/x')
    r = crear(cliente(app), fotos=[(jpeg('x'), 'image/jpeg'), (jpeg('y'), 'image/jpeg')])
    assert r.status_code == 400 and r.json()['error'] == 'upload_rejected'
    assert_card_safe(r.text)
    assert not base.owned and not base.elements and not base.refs


def test_listado_solo_lo_propio_y_card_safe(monkeypatch, base):
    base.input(id=PREVIO, sha256='a' * 64)
    base.elemento(id='22222222-2222-4222-8222-222222222222', name='Zapato', fotos=[PREVIO])
    base.elemento(id='33333333-3333-4333-8333-333333333333', name='Bosque', type='place')
    base.elemento(id='44444444-4444-4444-8444-444444444444', name='Ajeno', user_id=OTRO)
    app, gcs = montar(monkeypatch, base)
    r = cliente(app).get(RUTA)
    assert r.status_code == 200
    assert r.json() == {'elements': [
        {'id': '33333333-3333-4333-8333-333333333333', 'type': 'place', 'name': 'Bosque', 'photoCount': 0},
        {'id': '22222222-2222-4222-8222-222222222222', 'type': 'product', 'name': 'Zapato', 'photoCount': 1}]}
    assert_card_safe(r.text)
    assert PREVIO not in r.text and 'a' * 64 not in r.text and 'Ajeno' not in r.text


def test_listado_tras_crear(monkeypatch, base):
    app, gcs = montar(monkeypatch, base)
    client = cliente(app)
    creado = crear(client, fotos=[(jpeg('1'), 'image/jpeg'), (jpeg('2'), 'image/jpeg')]).json()['element']
    assert client.get(RUTA).json() == {'elements': [creado]}


def test_listado_sin_sesion_401(monkeypatch, base):
    app, gcs = montar(monkeypatch, base, sesion=False)
    assert cliente(app).get(RUTA).status_code == 401


def test_middleware_deja_pasar_25_mib_solo_en_elementos(monkeypatch, base):
    """C1 (bloqueante): ~25 MiB llegan a la ruta de Elementos; el resto de rutas sigue con su tope."""
    app, gcs = montar(monkeypatch, base)
    client = cliente(app)
    fotos = [(jpeg(f'{i}', relleno=8 * 1024 * 1024 + 300_000), 'image/jpeg') for i in range(3)]
    r = crear(client, fotos=fotos)
    assert r.status_code == 201 and r.json()['element']['photoCount'] == 3
    r = client.post('/api/ruta-ajena', content=b'x' * 9000, headers={'Origin': ORIGIN})
    assert r.status_code == 413 and r.json()['error'] == 'body_too_large'
    assert client.post('/api/ruta-ajena', content=b'x' * 100).status_code == 200


def test_middleware_corta_mas_de_32_mib_en_elementos(monkeypatch, base):
    app, gcs = montar(monkeypatch, base)
    r = cliente(app).post(RUTA, content=b'x' * (32 * 1024 * 1024 + 1),
                          headers={'Origin': ORIGIN, 'Content-Type': 'multipart/form-data; boundary=b'})
    assert r.status_code == 413 and r.json()['error'] == 'body_too_large'
    sin_cambios(base, gcs)


def test_topes_de_cuerpo_sin_cambios_salvo_elementos():
    assert body_limit('/api/uony/estudio/elements') == 32 * 1024 * 1024
    assert body_limit('/api/uony/estudio/elements/otra') == 8192
    assert body_limit('/api/uony/estudio/elementsx') == 8192
    assert body_limit('/api/uony/threads/t1/estudio/uploads') == 20 * 1024 * 1024
    assert body_limit('/api/connections/google-drive/upload') == 20 * 1024 * 1024
    assert body_limit('/api/blender-agent/report') == 1572864
    assert body_limit('/api/uony/messages') == 131072
    assert body_limit('/api/billing/stripe/webhook') == 131072
    assert body_limit('/api/products/p1/preparation') == 131072
    assert body_limit('/api/products/p1') == 65536
    assert body_limit('/api/onboarding/terms') == 8192


def test_errores_no_encadenan_la_causa():
    """BAJO-1 de REA: un rechazo lanzado dentro de un except no arrastra la causa interna a los registros."""
    try:
        try:
            raise RuntimeError('gs://bucket/creative/users/x/y.png')
        except RuntimeError:
            elements_routes._fallar(400, 'upload_rejected', 'No se pudo subir una de las fotos.')
    except HTTPException as error:
        assert error.__cause__ is None and error.__suppress_context__ is True


ID_A = '22222222-2222-4222-8222-222222222222'


def test_borrar_elemento_propio(monkeypatch, base):
    base.input(id=PREVIO, sha256='a' * 64)
    base.elemento(id=ID_A, name='Zapato', fotos=[PREVIO])
    app, gcs = montar(monkeypatch, base)
    r = cliente(app).delete(f'{RUTA}/{ID_A}', headers={'Origin': ORIGIN})
    assert r.status_code == 200 and r.json() == {'id': ID_A, 'deleted': True}
    assert not base.elements and not base.refs
    assert base.owned, 'la foto sigue siendo del cliente'


def test_no_se_borra_el_elemento_de_otro(monkeypatch, base):
    base.elemento(id=ID_A, name='Ajeno', user_id=OTRO)
    app, gcs = montar(monkeypatch, base)
    r = cliente(app).delete(f'{RUTA}/{ID_A}', headers={'Origin': ORIGIN})
    assert r.status_code == 404 and len(base.elements) == 1


def test_borrar_desde_otro_origen_403(monkeypatch, base):
    base.elemento(id=ID_A, name='Zapato')
    app, gcs = montar(monkeypatch, base)
    r = cliente(app).delete(f'{RUTA}/{ID_A}', headers={'Origin': 'https://malo.example'})
    assert r.status_code == 403 and len(base.elements) == 1


def test_renombrar_y_cambiar_tipo(monkeypatch, base):
    base.input(id=PREVIO, sha256='a' * 64)
    base.elemento(id=ID_A, name='Zapato', fotos=[PREVIO])
    app, gcs = montar(monkeypatch, base)
    r = cliente(app).patch(f'{RUTA}/{ID_A}', json={'name': ' Bota ', 'type': 'character'},
                           headers={'Origin': ORIGIN})
    assert r.status_code == 200
    assert r.json() == {'element': {'id': ID_A, 'type': 'character', 'name': 'Bota', 'photoCount': 1}}


def test_renombrar_a_un_nombre_ocupado_409(monkeypatch, base):
    base.elemento(id=ID_A, name='Zapato')
    base.elemento(id='33333333-3333-4333-8333-333333333333', name='Bota')
    app, gcs = montar(monkeypatch, base)
    r = cliente(app).patch(f'{RUTA}/{ID_A}', json={'name': 'bota'}, headers={'Origin': ORIGIN})
    assert r.status_code == 409 and base.elements[0]['name'] == 'Zapato'


@pytest.mark.parametrize('cuerpo', [{}, {'type': 'style'}, {'name': ''}, {'name': 'x', 'otro': 1}])
def test_edicion_no_valida_422(monkeypatch, base, cuerpo):
    base.elemento(id=ID_A, name='Zapato')
    app, gcs = montar(monkeypatch, base)
    r = cliente(app).patch(f'{RUTA}/{ID_A}', json=cuerpo, headers={'Origin': ORIGIN})
    assert r.status_code == 422 and base.elements[0]['name'] == 'Zapato'


# Paso 5 del boceto v3 (15-12-2026): voz de los Personajes.
def test_voz_del_personaje_se_guarda_y_se_lista(monkeypatch, base):
    base.elemento(id=ID_A, name='Ana', type='character')
    app, gcs = montar(monkeypatch, base)
    r = cliente(app).patch(f'{RUTA}/{ID_A}', json={'voice': 'Charon'}, headers={'Origin': ORIGIN})
    assert r.status_code == 200 and r.json()['element']['voice'] == 'Charon'
    assert base.elements[0]['voice_prebuilt_id'] == 'Charon'
    listado = cliente(app).get(RUTA).json()['elements']
    assert listado[0]['voice'] == 'Charon'
    r = cliente(app).patch(f'{RUTA}/{ID_A}', json={'voice': None}, headers={'Origin': ORIGIN})
    assert 'voice' not in r.json()['element'] and base.elements[0]['voice_prebuilt_id'] is None


def test_voz_no_admitida_422(monkeypatch, base):
    base.elemento(id=ID_A, name='Ana', type='character')
    app, gcs = montar(monkeypatch, base)
    r = cliente(app).patch(f'{RUTA}/{ID_A}', json={'voice': 'Rachel'}, headers={'Origin': ORIGIN})
    assert r.status_code == 422 and base.elements[0]['voice_prebuilt_id'] is None


def test_al_dejar_de_ser_personaje_pierde_la_voz(monkeypatch, base):
    base.elemento(id=ID_A, name='Ana', type='character')
    base.elements[0]['voice_prebuilt_id'] = 'Kore'
    app, gcs = montar(monkeypatch, base)
    r = cliente(app).patch(f'{RUTA}/{ID_A}', json={'type': 'product'}, headers={'Origin': ORIGIN})
    assert r.status_code == 200 and 'voice' not in r.json()['element']
    assert base.elements[0]['voice_prebuilt_id'] is None
