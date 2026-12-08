"""Estudio paso 4.1 «Elementos» (07-12): GET /api/uony/estudio/elements/{id}/photos/{pos} — VER la foto.

Offline: base falsa en memoria (reusa tests/estudio_subida_fake.py), GCS y token simulados. La prueba de verdad
es la del dueño por la interfaz real de dev.uonify.com. Cubre el diseño del Consultor (D1-D8), las condiciones de
Ciberseguridad (C-CARVE, C-THUMB) y las de capacidad A1/A2, más el nit (a) de REA.
"""
import io
import time
from types import SimpleNamespace

import pytest
from fastapi import FastAPI, HTTPException
from fastapi.responses import JSONResponse
from fastapi.testclient import TestClient
from PIL import Image

from app import creative_estudio_element_photos_routes as photos
from app.creative_storage_transport import StorageTransportConflict, StorageTransportError
from app.google_cloud_provider import CloudError
from app.main import private_responses
from estudio_subida_fake import BUCKET, OTRO, OWNER, SUBJECT, Base, Rows, ajustes

ELEMENTO = '22222222-2222-4222-8222-222222222222'
INPUT = '33333333-3333-4333-8333-333333333333'
GEN = 1764000000000001
SHA = 'a' * 64
PROYECTO = 'proyecto-piloto'
BASE_URL = f'/api/uony/estudio/elements/{ELEMENTO}/photos'
CLAVE = (OWNER, PROYECTO)  # clave de caché de token: (owner_id, proyecto de la conexión) — nota (a) de REA


class BaseFotos(Base):
    """Añade a la base falsa las tres SELECT de resolución de la ruta de lectura (elemento, referencia, input)."""

    def execute(self, sql, params=()):
        text = ' '.join(sql.split())
        if text.startswith('SELECT id FROM creative_elements WHERE user_id=%s AND id=%s'):
            owner, eid = params
            return Rows([{'id': e['id']} for e in self.elements if (e['user_id'], e['id']) == (owner, eid)][:1])
        if text.startswith('SELECT input_id FROM creative_element_references'):
            owner, eid, pos = params
            return Rows([{'input_id': r['input_id']} for r in self.refs
                         if (r['user_id'], r['element_id'], r['position']) == (owner, eid, pos)][:1])
        if text.startswith('SELECT sha256,storage_bucket'):
            owner, iid = params
            return Rows([dict(o) for o in self.owned if (o['user_id'], o['id']) == (owner, iid)][:1])
        return super().execute(sql, params)


@pytest.fixture(autouse=True)
def _cache_limpia():
    # La caché de token es estado de módulo: se limpia entre pruebas para no contaminar.
    photos._tokens.clear()
    yield
    photos._tokens.clear()


@pytest.fixture
def base():
    return BaseFotos()


def foto(base, *, element_id=ELEMENTO, input_id=INPUT, pos=0, owner=OWNER, mime='image/jpeg',
         sha=SHA, generation=GEN, byte_size=1234, kind='image', estado='allowed', bucket=BUCKET,
         name=None):
    if not any((e['id'], e['user_id']) == (element_id, owner) for e in base.elements):
        base.elements.append({'user_id': owner, 'id': element_id, 'uonify_project_id': None, 'type': 'product',
                              'name': 'Foto', 'voice_prebuilt_id': None, 'is_real_person': False,
                              'consent_input_id': None})
    base.owned.append({'user_id': owner, 'id': input_id, 'uonify_project_id': None, 'sha256': sha, 'kind': kind,
                       'mime_type': mime, 'byte_size': byte_size, 'origin': 'upload', 'storage_bucket': bucket,
                       'storage_name': name or f'creative/users/{owner}/assets/{input_id}/{sha}.jpg',
                       'storage_generation': generation, 'authorization_state': estado})
    base.refs.append({'user_id': owner, 'element_id': element_id, 'position': pos, 'input_id': input_id})


def montar(monkeypatch, base, *, settings=None, owner_id=OWNER, sesion=True, descarga=None, refresh=None):
    """App mínima con la ruta de fotos, el middleware y el manejador de HTTPException de main.py. GCS (descarga)
    y el refresco de token simulados; ambos comprueban que NO hay conexión a la base abierta mientras viajan
    por la red (A2: la txn y su FOR UPDATE se sueltan antes)."""
    owner = {'id': owner_id, 'google_subject': SUBJECT}
    ctx = SimpleNamespace(refresh=0, descargas=0, ultimo_token=None, ultimo_receipt=None)

    def usuario(_c, _request):
        if not sesion:
            raise HTTPException(401, detail={'error': 'session_required', 'message': 'Inicia sesión.'})
        return dict(owner)

    def _refresh(r):
        assert base.abiertas == 0, 'conexión a la base retenida durante el POST de token'
        ctx.refresh += 1
        if refresh is not None:
            return refresh(r)
        return 'token-de-prueba' if r == 'refresh-de-prueba' else ''

    def _descarga(receipt, token, session):
        assert base.abiertas == 0, 'conexión a la base retenida durante la descarga GCS'
        ctx.descargas += 1
        ctx.ultimo_token, ctx.ultimo_receipt = token, receipt
        return (descarga or (lambda rec, tok: b'IMGDATA'))(receipt, token)

    monkeypatch.setattr(photos, 'require_user', usuario)
    monkeypatch.setattr(photos, '_active_user', lambda _c, user: user)
    monkeypatch.setattr(photos, 'download_verified', _descarga)
    settings = settings or ajustes()
    cloud = SimpleNamespace(refresh=_refresh)
    app = FastAPI()
    app.include_router(photos.routes(settings, base, cloud))
    app.middleware('http')(private_responses)

    @app.exception_handler(HTTPException)
    async def http_error(request, error):
        body = error.detail if isinstance(error.detail, dict) else {'error': 'request_error',
                                                                    'message': 'No se pudo completar.'}
        return JSONResponse(body, status_code=error.status_code)

    ctx.settings = settings
    return TestClient(app, base_url='http://testserver'), ctx


def _imagen(formato, ancho, alto):
    buf = io.BytesIO()
    modo = 'RGBA' if formato == 'PNG' else 'RGB'
    Image.new(modo, (ancho, alto), (120, 60, 30) + ((255,) if modo == 'RGBA' else ())).save(buf, format=formato)
    return buf.getvalue()


def assert_card_safe(respuesta):
    texto = respuesta.text + ' ' + ' '.join(f'{k}:{v}' for k, v in respuesta.headers.items())
    for prohibido in ('gs://', 'creative/users', BUCKET, SHA, str(GEN), PROYECTO, 'storage'):
        assert prohibido not in texto


# --- Camino feliz, caché y card-safe ---------------------------------------------------------------

def test_camino_feliz_imagen_completa(monkeypatch, base):
    foto(base)
    client, ctx = montar(monkeypatch, base)
    r = client.get(f'{BASE_URL}/0')
    assert r.status_code == 200
    assert r.content == b'IMGDATA'  # la completa NO pasa por Pillow: devuelve los bytes tal cual
    assert r.headers['content-type'] == 'image/jpeg'
    assert r.headers['content-disposition'] == 'inline; filename="foto.jpg"'
    assert r.headers['cache-control'] == 'private, max-age=86400, immutable'
    assert r.headers['x-content-type-options'] == 'nosniff'
    assert r.headers['x-frame-options'] == 'DENY'
    assert r.headers['referrer-policy'] == 'no-referrer'
    assert r.headers['etag'].startswith('"') and r.headers['etag'].endswith('"')
    assert_card_safe(r)
    assert ctx.ultimo_token == 'token-de-prueba' and ctx.refresh == 1


def test_etag_opaco_no_filtra_sha_ni_generacion(monkeypatch, base):
    foto(base)
    client, _ = montar(monkeypatch, base)
    etag = client.get(f'{BASE_URL}/0').headers['etag']
    # El ETag es un HMAC opaco: no revela el sha, la generación ni gs:// (la diferencia thumb/full va en test_thumb).
    assert SHA not in etag and str(GEN) not in etag and 'gs://' not in etag


def test_png_sirve_como_png(monkeypatch, base):
    foto(base, mime='image/png')
    client, _ = montar(monkeypatch, base, descarga=lambda rec, tok: b'PNGBYTES')
    r = client.get(f'{BASE_URL}/0')
    assert r.status_code == 200 and r.headers['content-type'] == 'image/png'
    assert r.headers['content-disposition'] == 'inline; filename="foto.png"'


def test_receipt_se_construye_del_owned(monkeypatch, base):
    foto(base, byte_size=4321)
    client, ctx = montar(monkeypatch, base)
    client.get(f'{BASE_URL}/0')
    rec = ctx.ultimo_receipt
    assert (rec.bucket, rec.generation, rec.byte_size, rec.sha256, rec.mime_type) == (
        BUCKET, GEN, 4321, SHA, 'image/jpeg')


# --- If-None-Match / 304 (solo tras autorizar) -----------------------------------------------------

def test_304_con_if_none_match(monkeypatch, base):
    foto(base)
    client, ctx = montar(monkeypatch, base)
    etag = client.get(f'{BASE_URL}/0').headers['etag']
    r = client.get(f'{BASE_URL}/0', headers={'If-None-Match': etag})
    assert r.status_code == 304 and not r.content
    assert r.headers['etag'] == etag and r.headers['cache-control'] == 'private, max-age=86400, immutable'
    assert ctx.descargas == 1  # el 304 NO relee GCS


def test_etag_de_otra_cuenta_no_cortocircuita_autorizacion(monkeypatch, base):
    # El elemento es de OTRO; presentamos un ETag "válido" calculado para él. La autorización (user_id de
    # sesión) va ANTES del 304: tiene que dar 404, nunca 304.
    foto(base, owner=OTRO)
    client, ctx = montar(monkeypatch, base)
    etag = photos._etag(ajustes(), INPUT, GEN, 'full')
    r = client.get(f'{BASE_URL}/0', headers={'If-None-Match': etag})
    assert r.status_code == 404 and r.json()['error'] == 'element_not_found'
    assert ctx.descargas == 0


# --- Anti-IDOR (D4): siempre por user_id de sesión, fail-closed 404 --------------------------------

def test_elemento_de_otra_cuenta_404(monkeypatch, base):
    foto(base, owner=OTRO)
    client, ctx = montar(monkeypatch, base)
    r = client.get(f'{BASE_URL}/0')
    assert r.status_code == 404 and r.json()['error'] == 'element_not_found'
    assert ctx.descargas == 0 and ctx.refresh == 0


def test_posicion_vacia_404(monkeypatch, base):
    foto(base, pos=0)
    client, ctx = montar(monkeypatch, base)
    r = client.get(f'{BASE_URL}/1')
    assert r.status_code == 404 and r.json()['error'] == 'photo_not_found'
    assert ctx.descargas == 0


@pytest.mark.parametrize('pos', [3, 5, -1])
def test_posicion_fuera_de_rango_404(monkeypatch, base, pos):
    foto(base)
    client, _ = montar(monkeypatch, base)
    r = client.get(f'{BASE_URL}/{pos}')
    assert r.status_code == 404 and r.json()['error'] == 'photo_not_found'


def test_input_revocado_404(monkeypatch, base):
    foto(base, estado='revoked')
    client, _ = montar(monkeypatch, base)
    assert client.get(f'{BASE_URL}/0').json()['error'] == 'photo_not_found'


def test_input_no_imagen_404(monkeypatch, base):
    foto(base, kind='video', mime='image/jpeg')
    client, _ = montar(monkeypatch, base)
    assert client.get(f'{BASE_URL}/0').status_code == 404


def test_elemento_uuid_invalido_404(monkeypatch, base):
    foto(base)
    client, _ = montar(monkeypatch, base)
    r = client.get('/api/uony/estudio/elements/no-es-uuid/photos/0')
    assert r.status_code == 404 and r.json()['error'] == 'element_not_found'


# --- Piloto (D8), sesión, conexión (D5) ------------------------------------------------------------

def test_piloto_403_antes_que_la_propiedad(monkeypatch, base):
    # Sin elemento en la base: si la propiedad fuese antes, daría 404; el piloto fail-closed da 403.
    client, ctx = montar(monkeypatch, base, settings=ajustes(creative_upload_pilot_user_ids=()))
    r = client.get(f'{BASE_URL}/0')
    assert r.status_code == 403 and r.json()['error'] == 'pilot_only'
    assert ctx.descargas == 0 and ctx.refresh == 0


def test_sin_sesion_401(monkeypatch, base):
    foto(base)
    client, _ = montar(monkeypatch, base, sesion=False)
    assert client.get(f'{BASE_URL}/0').status_code == 401


@pytest.mark.parametrize('cambio', [{'status': 'pending'}, {'project_check': {'ready': False}},
                                    {'scope': 'openid'}, None])
def test_conexion_no_lista_409_sin_token(monkeypatch, base, cambio):
    foto(base)
    if cambio is None:
        base.conexion = None
    else:
        base.conexion.update(cambio)
    client, ctx = montar(monkeypatch, base)
    r = client.get(f'{BASE_URL}/0')
    assert r.status_code == 409 and r.json()['error'] == 'cloud_not_ready'
    assert ctx.refresh == 0 and ctx.descargas == 0  # no se pide token con la conexión no lista


def test_invalid_grant_409_y_olvida_token(monkeypatch, base):
    foto(base)
    photos._tokens[CLAVE] = ('token-viejo', time.monotonic() - 1)  # entrada caducada: fuerza el refresh

    def reauth(_r):
        raise CloudError('reauthorize')

    client, _ = montar(monkeypatch, base, refresh=reauth)
    r = client.get(f'{BASE_URL}/0')
    assert r.status_code == 409 and r.json()['error'] == 'cloud_not_ready'
    assert CLAVE not in photos._tokens  # olvidó el token de la caché


# --- Integridad (download_verified): sha/tamaño, 503 sin bytes, olvida el token --------------------

@pytest.mark.parametrize('error', [StorageTransportConflict('sha/tamaño no casan'),
                                   StorageTransportError('No se pudo descargar')])
def test_descarga_falla_503_sin_bytes(monkeypatch, base, error):
    foto(base)

    def caida(rec, tok):
        raise error

    client, ctx = montar(monkeypatch, base, descarga=caida)
    photos._tokens[CLAVE] = ('token-de-prueba', time.monotonic() + 9999)
    r = client.get(f'{BASE_URL}/0')
    assert r.status_code == 503 and r.json()['error'] == 'photo_unavailable'
    assert r.headers['content-type'].startswith('application/json')  # error JSON, no bytes de imagen
    assert CLAVE not in photos._tokens  # un token que no sirvió no se reutiliza
    assert_card_safe(r)


# --- Caché de token por (usuario, proyecto) (A2 + nota (a) de REA) ---------------------------------

def test_token_se_cachea_por_peticion(monkeypatch, base):
    foto(base)
    client, ctx = montar(monkeypatch, base)
    assert client.get(f'{BASE_URL}/0').status_code == 200
    assert client.get(f'{BASE_URL}/0').status_code == 200
    assert ctx.refresh == 1 and ctx.descargas == 2  # el 2.º reutiliza el token; sí relee la foto


def test_token_de_otro_usuario_no_se_reutiliza(monkeypatch, base):
    foto(base)
    otra = (OTRO, PROYECTO)
    photos._tokens[otra] = ('token-de-OTRO', time.monotonic() + 9999)
    client, ctx = montar(monkeypatch, base)  # sesión = OWNER
    client.get(f'{BASE_URL}/0')
    assert ctx.ultimo_token == 'token-de-prueba'  # OWNER nunca recibe el token de OTRO
    assert photos._tokens[otra] == ('token-de-OTRO', photos._tokens[otra][1])  # el de OTRO, intacto
    assert photos._tokens[CLAVE][0] == 'token-de-prueba'  # el de OWNER, su propio token


def test_token_caducado_se_renueva(monkeypatch, base):
    foto(base)
    photos._tokens[CLAVE] = ('token-viejo', time.monotonic() - 1)  # caducado
    client, ctx = montar(monkeypatch, base)
    client.get(f'{BASE_URL}/0')
    assert ctx.ultimo_token == 'token-de-prueba' and ctx.refresh == 1


def test_token_valido_en_cache_no_evita_el_409_de_conexion(monkeypatch, base):
    # Hueco (3) de REA: con un token VÁLIDO en caché, si la conexión deja de estar lista, la respuesta es 409
    # y NO se usa la caché (la conexión se re-valida ANTES de mirar el token). No se sirve ni un byte.
    foto(base)
    photos._tokens[CLAVE] = ('token-valido-en-cache', time.monotonic() + 9999)
    base.conexion.update({'project_check': {'ready': False}})
    client, ctx = montar(monkeypatch, base)
    r = client.get(f'{BASE_URL}/0')
    assert r.status_code == 409 and r.json()['error'] == 'cloud_not_ready'
    assert ctx.descargas == 0 and ctx.refresh == 0  # ni descarga ni refresh: no se tocó la caché
    assert photos._tokens[CLAVE][0] == 'token-valido-en-cache'  # la entrada sigue ahí, sin consumirse


def test_cambio_de_proyecto_no_reutiliza_el_token(monkeypatch, base):
    # Hueco (3) de REA: cambiar la conexión a otro proyecto dentro del TTL NO reutiliza el token del proyecto
    # viejo; la clave de caché cambia con el project_id, así que se pide un token nuevo para el proyecto nuevo.
    foto(base)
    emitidos = []

    def refresh(_r):
        emitidos.append(f'token-{len(emitidos) + 1}')
        return emitidos[-1]

    client, ctx = montar(monkeypatch, base, refresh=refresh)
    client.get(f'{BASE_URL}/0')  # proyecto 'proyecto-piloto'
    assert ctx.ultimo_token == 'token-1' and ctx.refresh == 1
    base.conexion.update({'project_id': 'proyecto-nuevo'})  # reconexión a otro proyecto
    client.get(f'{BASE_URL}/0')
    assert ctx.ultimo_token == 'token-2' and ctx.refresh == 2  # token NUEVO, no el cacheado del viejo
    assert photos._tokens[CLAVE][0] == 'token-1'  # el del proyecto viejo sigue bajo su propia clave
    assert photos._tokens[(OWNER, 'proyecto-nuevo')][0] == 'token-2'  # el nuevo, bajo la clave nueva


# --- Miniatura (D7 / C-THUMB / A1): Pillow real ----------------------------------------------------

def test_thumb_jpeg_grande_se_reduce(monkeypatch, base):
    foto(base, mime='image/jpeg')
    grande = _imagen('JPEG', 4000, 3000)  # 12M px (< 25M) — draft decodifica ya reducido
    client, _ = montar(monkeypatch, base, descarga=lambda rec, tok: grande)
    r = client.get(f'{BASE_URL}/0?variant=thumb')
    assert r.status_code == 200 and r.headers['content-type'] == 'image/jpeg'
    with Image.open(io.BytesIO(r.content)) as img:
        assert max(img.size) <= photos.THUMB_LADO and img.format == 'JPEG'


def test_thumb_png_pequeno(monkeypatch, base):
    foto(base, mime='image/png')
    pequeno = _imagen('PNG', 800, 600)
    client, _ = montar(monkeypatch, base, descarga=lambda rec, tok: pequeno)
    r = client.get(f'{BASE_URL}/0?variant=thumb')
    assert r.status_code == 200 and r.headers['content-type'] == 'image/png'
    with Image.open(io.BytesIO(r.content)) as img:
        assert max(img.size) <= photos.THUMB_LADO and img.format == 'PNG'


def test_thumb_png_demasiado_grande_503(monkeypatch, base):
    foto(base, mime='image/png')
    enorme = _imagen('PNG', 4000, 3200)  # 12.8M px: pasa el techo 25M pero supera el tope PNG de 12M
    client, _ = montar(monkeypatch, base, descarga=lambda rec, tok: enorme)
    r = client.get(f'{BASE_URL}/0?variant=thumb')
    assert r.status_code == 503 and r.json()['error'] == 'photo_unavailable'


def test_thumb_etag_distinto_de_la_completa(monkeypatch, base):
    foto(base, mime='image/jpeg')
    img = _imagen('JPEG', 600, 400)
    client, _ = montar(monkeypatch, base, descarga=lambda rec, tok: img)
    full = client.get(f'{BASE_URL}/0').headers['etag']
    thumb = client.get(f'{BASE_URL}/0?variant=thumb').headers['etag']
    assert full != thumb


def test_completa_no_decodifica_bytes_no_imagen(monkeypatch, base):
    # Sin variante, unos bytes que NO son imagen válida se devuelven tal cual: la completa no pasa por Pillow.
    foto(base)
    client, _ = montar(monkeypatch, base, descarga=lambda rec, tok: b'\xff\xd8\xffNO-ES-JPEG')
    r = client.get(f'{BASE_URL}/0')
    assert r.status_code == 200 and r.content == b'\xff\xd8\xffNO-ES-JPEG'
