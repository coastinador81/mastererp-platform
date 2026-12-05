"""/api/uony/threads/{thread_id}/estudio/uploads tras extraer la FASE 1 al helper compartido (05-12).

Condición C5 del Consultor: la extracción no cambia la conducta de /uploads (VIVA). Mismas respuestas, mismos
códigos, mismo origin 'product_photo', mismo id efectivo y mismas fronteras de fase (ninguna conexión durante la
subida GCS). Offline: base falsa y GCS falso (tests/estudio_subida_fake.py).
"""
import hashlib

import pytest
from fastapi.testclient import TestClient

from estudio_subida_fake import ORIGIN, OWNER, Base, ajustes, jpeg, montar, png

RUTA = '/api/uony/threads/hilo-1/estudio/uploads'
PREVIO = '11111111-2222-4333-8444-555555555555'


@pytest.fixture
def base():
    return Base()


def subir(app, data=None, mime='image/jpeg', origen=ORIGIN):
    data = jpeg('foto') if data is None else data
    return TestClient(app).post(RUTA, files={'file': ('foto', data, mime)}, headers={'Origin': origen})


def test_camino_feliz_mismo_contrato(monkeypatch, base):
    app, gcs = montar(monkeypatch, base)
    data = png('producto')
    r = subir(app, data, 'image/png')
    assert r.status_code == 200
    fila, = base.owned
    assert r.json() == {'assetId': fila['id'], 'mimeType': 'image/png', 'byteSize': len(data)}
    assert (fila['user_id'], fila['origin'], fila['kind'], fila['sha256']) == (
        OWNER, 'product_photo', 'image', hashlib.sha256(data).hexdigest())
    assert 'gs://' not in r.text and fila['sha256'] not in r.text
    # FASE 1 y FASE 3 en conexiones cortas distintas; ninguna durante la subida (lo comprueba el GCS falso).
    assert base.conexiones == 2 and base.abiertas == 0 and len(gcs.subidas) == 1


def test_resubida_devuelve_id_efectivo(monkeypatch, base):
    data = jpeg('ya-propia')
    base.input(id=PREVIO, sha256=hashlib.sha256(data).hexdigest())
    app, gcs = montar(monkeypatch, base)
    r = subir(app, data)
    assert r.status_code == 200 and r.json()['assetId'] == PREVIO and len(base.owned) == 1


def test_imagen_grande_413_sin_conexion(monkeypatch, base):
    app, gcs = montar(monkeypatch, base)
    r = subir(app, jpeg('g', relleno=10 * 1024 * 1024))
    assert r.status_code == 413
    assert r.json() == {'error': 'upload_too_large', 'message': 'La imagen supera el tamaño máximo.'}
    assert base.conexiones == 0 and not gcs.subidas


def test_sin_allowlist_403(monkeypatch, base):
    app, gcs = montar(monkeypatch, base, settings=ajustes(creative_upload_pilot_user_ids=()))
    r = subir(app)
    assert r.status_code == 403
    assert r.json() == {'error': 'pilot_only', 'message': 'La subida no está disponible para tu cuenta.'}
    assert not gcs.subidas


def test_conexion_no_lista_409(monkeypatch, base):
    base.conexion['status'] = 'pending'
    app, gcs = montar(monkeypatch, base)
    r = subir(app)
    assert r.status_code == 409
    assert r.json() == {'error': 'cloud_not_ready', 'message': 'Conecta tu Google Cloud para subir.'}


def test_sin_bucket_503(monkeypatch, base):
    app, gcs = montar(monkeypatch, base, settings=ajustes(creative_output_location='europe-west1'))
    r = subir(app)
    assert r.status_code == 503
    assert r.json() == {'error': 'upload_unavailable', 'message': 'La subida no está disponible ahora.'}


def test_tipo_no_admitido_400(monkeypatch, base):
    app, gcs = montar(monkeypatch, base)
    r = subir(app, b'GIF89a-xxxx', 'image/gif')
    assert r.status_code == 400
    assert r.json() == {'error': 'upload_rejected', 'message': 'No se pudo subir la imagen.'}
    assert not base.owned and not gcs.subidas


def test_origen_ajeno_403(monkeypatch, base):
    app, gcs = montar(monkeypatch, base)
    r = subir(app, origen='https://malo.example')
    assert r.status_code == 403 and r.json()['error'] == 'invalid_origin'
    assert base.conexiones == 0


def test_sin_sesion_401(monkeypatch, base):
    app, gcs = montar(monkeypatch, base, sesion=False)
    assert subir(app).status_code == 401 and not gcs.subidas
