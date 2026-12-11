"""Alargar (04-12-2026), opción A del Consultor: promoción del clip GENERADO a input propio.

Base falsa en memoria que solo entiende las sentencias de la promoción, de `_clip_status`, de la lectura del clip
adoptado (089) y de `creative_owned_inputs` (140, con sus dos UNIQUE y su clave primaria); cualquier otra rompe la
prueba. La copia GCS es un puerto falso. Sin red, sin Postgres y sin nube: es red interna, la prueba de verdad
será la del dueño por la interfaz real cuando se cablee.
"""
from contextlib import nullcontext
from types import SimpleNamespace

import psycopg
import pytest

from app.creative_clips_only_clip_promotion import (ClipsOnlyClipPromotionError,
                                                    ClipsOnlyClipPromotionUncertain,
                                                    clips_only_clip_promotion_storage,
                                                    clips_only_promote_generated_clip,
                                                    promoted_clip_asset_id)
from app.creative_clips_only_owned_input import (ClipsOnlyOwnedInputError, clips_only_record_owned_input,
                                                 clips_only_resolve_input_receipts)
from app.creative_google_input_ownership import _receipt_path, bind_google_owned_inputs
from app.creative_provider_adoption_transport import ProviderAdoptionTransportUnknown
from app.creative_storage_contracts import StorageReceipt
from app.creative_video_contracts import VideoRequest
from clips_only_ledger_fake import BUCKET as BUCKET_META, GoogleSession

OWNER = '6f2c1d4e-8a3b-4c5d-9e0f-112233445566'
OTHER = '0b9d6c1a-2e3f-4a5b-8c7d-665544332211'
JOB = '1c2d3e4f-5a6b-4c7d-8e9f-a0b1c2d3e4f5'
ASSET = '9a8b7c6d-5e4f-4a3b-8c2d-1e0f9a8b7c6d'
SHA = 'b' * 64
BUCKET = 'uonify-estudio-pruebas'
SIZE = 4_321_000
SOURCE = StorageReceipt(BUCKET, f'creative/users/{OWNER}/assets/{ASSET}/{SHA}.mp4', 1764000000000001,
                        'video/mp4', SIZE, SHA)


class Rows:
    def __init__(self, rows):
        self.rows = list(rows)

    def fetchone(self):
        return self.rows[0] if self.rows else None

    def fetchall(self):
        return list(self.rows)


class Base:
    """Trabajos, revisiones del 089 e inputs propios del 140 en memoria."""

    def __init__(self):
        self.jobs, self.revisions, self.owned, self.statements = {}, [], [], []

    def database(self):
        return SimpleNamespace(connect=lambda: nullcontext(self))

    def transaction(self):
        return nullcontext()

    def job(self, user_id=OWNER, status='succeeded', job_id=JOB):
        self.jobs[job_id] = {'user_id': user_id, 'status': status}

    def revision(self, receipt=SOURCE, user_id=OWNER, job_id=JOB):
        self.revisions.append({'user_id': user_id, 'source_job_id': job_id, 'kind': 'video',
                               'asset_id': ASSET, 'storage_bucket': receipt.bucket,
                               'storage_name': receipt.name, 'storage_generation': receipt.generation,
                               'mime_type': receipt.mime_type, 'byte_size': receipt.byte_size,
                               'sha256': receipt.sha256})

    def execute(self, sql, params=()):
        text = ' '.join(sql.split())
        self.statements.append((text, params))
        if 'FROM creative_execution_jobs' in text:
            job = self.jobs.get(params[1])
            return Rows([{'status': job['status']}] if job and job['user_id'] == params[0] else [])
        if 'FROM creative_execution_steps' in text or 'FROM creative_execution_confirmations' in text:
            return Rows([])  # Sin generación ni adopción en curso: solo cuenta el estado del trabajo.
        if 'FROM creative_asset_revisions r' in text:
            return Rows(r for r in self.revisions if (r['user_id'], r['source_job_id']) == params)
        if text.startswith('INSERT INTO creative_owned_inputs'):
            return self._insert(params)
        if 'FROM creative_owned_inputs WHERE storage_bucket' in text:
            return Rows(r for r in self.owned if (r['storage_bucket'], r['storage_name'],
                                                  r['storage_generation'], r['user_id']) == params)
        if 'FROM creative_owned_inputs WHERE user_id=%s AND sha256=%s' in text:
            return Rows(r for r in self.owned if (r['user_id'], r['sha256']) == params)
        raise AssertionError('Sentencia no prevista: ' + text)

    def _insert(self, params):
        keys = ('user_id', 'id', 'uonify_project_id', 'sha256', 'kind', 'mime_type', 'byte_size', 'origin',
                'storage_bucket', 'storage_name', 'storage_generation')
        row = dict(zip(keys, params), authorization_state='allowed')
        if any((r['user_id'], r['sha256']) == (row['user_id'], row['sha256']) for r in self.owned):
            return Rows([])  # ON CONFLICT (user_id,sha256) DO NOTHING
        if any((r['storage_bucket'], r['storage_name'], r['storage_generation'])
               == (row['storage_bucket'], row['storage_name'], row['storage_generation'])
               or (r['user_id'], r['id']) == (row['user_id'], row['id']) for r in self.owned):
            raise psycopg.errors.UniqueViolation('duplicado')
        self.owned.append(row)
        return Rows([{'id': row['id']}])


class Copia:
    """Puerto falso de la copia create-only: anota cada llamada y devuelve el recibo del destino."""

    def __init__(self, **cambios):
        self.calls, self.cambios, self.error = [], cambios, None

    def __call__(self, *, source, dest_name):
        self.calls.append((source, dest_name))
        if self.error:
            raise self.error
        values = dict(bucket=source.bucket, name=dest_name, generation=1764000000000777,
                      mime_type=source.mime_type, byte_size=source.byte_size, sha256=source.sha256)
        values.update(self.cambios)
        return StorageReceipt(**values)


@pytest.fixture
def base():
    db = Base()
    db.job()
    db.revision()
    return db


def promover(db, copia, owner=OWNER, job=JOB):
    return clips_only_promote_generated_clip(db.database(), owner_id=owner, job_id=job, copy_create_only=copia)


def test_camino_feliz_copia_create_only_y_registra_video_generado(base):
    copia = Copia()
    asset_id = promover(base, copia)
    assert asset_id == promoted_clip_asset_id(OWNER, SHA)
    (source, dest_name), = copia.calls
    assert source == SOURCE  # generación de ORIGEN fijada: la de la revisión del 089
    assert dest_name == f'creative/users/{OWNER}/assets/{asset_id}/{SHA}.mp4'
    row, = base.owned
    assert (row['kind'], row['origin'], row['authorization_state'], row['mime_type']) == (
        'video', 'generated', 'allowed', 'video/mp4')
    assert (row['id'], row['sha256'], row['byte_size'], row['storage_bucket'], row['storage_name'],
            row['storage_generation']) == (asset_id, SHA, SIZE, BUCKET, dest_name, 1764000000000777)
    assert 'gs://' not in asset_id


def test_segunda_llamada_idempotente_sin_copiar(base):
    copia = Copia()
    primero = promover(base, copia)
    assert promover(base, copia) == primero
    assert len(copia.calls) == 1 and len(base.owned) == 1


def test_trabajo_de_otro_dueno(base):
    copia = Copia()
    with pytest.raises(ClipsOnlyClipPromotionError):
        promover(base, copia, owner=OTHER)
    assert not copia.calls and not base.owned


def test_trabajo_no_listo(base):
    base.job(status='running')
    copia = Copia()
    with pytest.raises(ClipsOnlyClipPromotionError):
        promover(base, copia)
    assert not copia.calls


def test_sin_revision_de_video():
    db = Base()
    db.job()
    copia = Copia()
    with pytest.raises(ClipsOnlyClipPromotionError):
        promover(db, copia)
    assert not copia.calls


def test_mas_de_una_revision(base):
    base.revision()
    with pytest.raises(ClipsOnlyClipPromotionError):
        promover(base, Copia())


def test_origen_que_no_es_mp4():
    db = Base()
    db.job()
    db.revision(StorageReceipt(BUCKET, SOURCE.name, SOURCE.generation, 'image/png', SIZE, SHA))
    with pytest.raises(ClipsOnlyClipPromotionError):
        promover(db, Copia())


@pytest.mark.parametrize('cambio', [{'sha256': 'c' * 64}, {'byte_size': SIZE + 1}, {'bucket': 'otro-bucket'},
                                    {'name': f'creative/users/{OWNER}/assets/{ASSET}/{SHA}.mp4'},
                                    {'generation': 0}, {'mime_type': 'video/quicktime'}])
def test_copia_que_no_coincide_falla_cerrado(base, cambio):
    with pytest.raises(ClipsOnlyClipPromotionError):
        promover(base, Copia(**cambio))
    assert not base.owned


def test_copia_incierta_reintenta_al_mismo_destino(base):
    copia = Copia()
    copia.error = ProviderAdoptionTransportUnknown('gs://no-debe-subir')
    with pytest.raises(ClipsOnlyClipPromotionUncertain) as fallo:
        promover(base, copia)
    assert 'gs://' not in str(fallo.value) and fallo.value.__cause__ is None
    copia.error = None
    promover(base, copia)
    assert copia.calls[0][1] == copia.calls[1][1] and len(base.owned) == 1


def test_mismo_sha_ya_registrado_como_imagen_falla_cerrado(base):
    base.owned.append({'user_id': OWNER, 'id': ASSET, 'sha256': SHA, 'kind': 'image', 'origin': 'upload',
                       'mime_type': 'image/png', 'byte_size': SIZE, 'authorization_state': 'allowed'})
    copia = Copia()
    with pytest.raises(ClipsOnlyClipPromotionError, match='otro tipo'):
        promover(base, copia)
    assert not copia.calls


def test_mismo_sha_revocado_falla_cerrado_sin_copiar(base):
    """MEDIA-1 de REA: un clip retirado no se vuelve a conceder, y el mensaje dice «retiró», no «otro tipo»."""
    base.owned.append({'user_id': OWNER, 'id': ASSET, 'sha256': SHA, 'kind': 'video', 'origin': 'generated',
                       'mime_type': 'video/mp4', 'byte_size': SIZE, 'authorization_state': 'revoked'})
    copia = Copia()
    with pytest.raises(ClipsOnlyClipPromotionError, match='retiró'):
        promover(base, copia)
    assert not copia.calls and len(base.owned) == 1


def test_error_terminal_de_la_copia_no_filtra_la_ruta(base):
    """BAJA-2 de REA: un fallo definitivo del transporte no sube su mensaje (ruta u hash) ni encadena la causa."""
    copia = Copia()
    copia.error = RuntimeError(f'gs://{BUCKET}/creative/users/{OWNER}/assets/x/{SHA}.mp4')
    with pytest.raises(ClipsOnlyClipPromotionError) as fallo:
        promover(base, copia)
    texto = str(fallo.value)
    assert 'gs://' not in texto and SHA not in texto and OWNER not in texto
    assert fallo.value.__cause__ is None and not base.owned


def test_registro_de_imagen_subida_no_cambia(base):
    receipt = StorageReceipt(BUCKET, f'creative/users/{OWNER}/assets/{ASSET}/{SHA}.png', 7, 'image/png', 10, SHA)
    assert clips_only_record_owned_input(base, owner_id=OWNER, asset_id=ASSET, receipt=receipt,
                                         origin='product_photo') == ASSET
    row, = base.owned
    assert (row['kind'], row['origin']) == ('image', 'product_photo')
    with pytest.raises(ClipsOnlyOwnedInputError, match='origin no admitido para un input subido'):
        clips_only_record_owned_input(base, owner_id=OWNER, asset_id=ASSET, receipt=receipt, origin='drive')
    # Imagen GENERADA en el Estudio (plano del storyboard, 10-12): 'generated' solo con PNG o JPEG.
    webp = StorageReceipt(BUCKET, f'creative/users/{OWNER}/assets/{ASSET}/{SHA}.webp', 7, 'image/webp', 10, SHA)
    with pytest.raises(ClipsOnlyOwnedInputError, match='origin no admitido para un input subido'):
        clips_only_record_owned_input(base, owner_id=OWNER, asset_id=ASSET, receipt=webp, origin='generated')


@pytest.mark.parametrize('origin,mime,kind', [('upload', 'video/mp4', 'video'),
                                              ('product_photo', 'video/mp4', 'video'),
                                              ('generated', 'image/png', 'video'),
                                              ('generated', 'video/mp4', 'audio')])
def test_video_solo_con_origen_generado_y_mp4(base, origin, mime, kind):
    receipt = StorageReceipt(BUCKET, SOURCE.name, 7, mime, SIZE, SHA)
    with pytest.raises(ClipsOnlyOwnedInputError):
        clips_only_record_owned_input(base, owner_id=OWNER, asset_id=ASSET, receipt=receipt,
                                      origin=origin, kind=kind)
    assert not base.owned


def test_la_puerta_de_inputs_acepta_el_clip_promovido(base):
    asset_id = promover(base, Copia())
    row, = base.owned
    uri = f"gs://{BUCKET}/{row['storage_name']}"
    manifest = ({'kind': 'video', 'mimeType': 'video/mp4', 'bytes': SIZE, 'sha256': SHA,
                 'uri': uri, 'generation': row['storage_generation']},)
    # Forma Omni (entrada de vídeo por uri): la petición `extend` de Veo es otra pieza; aquí solo la puerta.
    request = VideoRequest('https://example.invalid/omni', 'omni-prueba', 'video', {
        'input': [{'type': 'text', 'text': 'alarga el plano'},
                  {'type': 'video', 'uri': uri, 'mime_type': 'video/mp4'}]}, manifest)
    receipts = clips_only_resolve_input_receipts(base, {'id': OWNER}, None, request)
    assert receipts == (StorageReceipt(BUCKET, row['storage_name'], row['storage_generation'],
                                       'video/mp4', SIZE, SHA),)
    assert _receipt_path(receipts[0], f'creative/users/{OWNER}/assets/')
    binding = bind_google_owned_inputs(request, OWNER, receipts)
    assert binding.snapshot['inputs'][0]['name'] == f'creative/users/{OWNER}/assets/{asset_id}/{SHA}.mp4'
    with pytest.raises(ValueError):  # Otro dueño: el prefijo no casa (nada se relaja).
        bind_google_owned_inputs(request, OTHER, receipts)


def _respuestas(md5_destino='bWQ1LWRlLXBydWViYQ=='):
    """Checksums del ORIGEN (GET), bucket privado (GET) y el rewrite terminado (POST), en ese orden."""
    asset_id = promoted_clip_asset_id(OWNER, SHA)
    resource = {'bucket': BUCKET, 'name': f'creative/users/{OWNER}/assets/{asset_id}/{SHA}.mp4',
                'generation': '1764000000000999', 'size': str(SIZE), 'contentType': 'video/mp4',
                'md5Hash': md5_destino, 'crc32c': 'AAAAAA==', 'metadata': {'sha256': SHA}}
    return ({'crc32c': 'AAAAAA==', 'md5Hash': 'bWQ1LWRlLXBydWViYQ=='}, BUCKET_META,
            {'done': True, 'resource': resource})


def _adaptador(session, owner=OWNER):
    return clips_only_clip_promotion_storage(session=session, token='token-de-prueba', owner_id=owner,
                                             allowed_buckets=(BUCKET,), expected_location='us-central1')


def test_adaptador_real_reescribe_dentro_del_espacio_del_dueno(base):
    session = GoogleSession(*_respuestas())
    asset_id = promover(base, _adaptador(session))
    metodos = [metodo for metodo, _ in session.calls]
    assert metodos == ['GET', 'GET', 'POST'] and '/rewriteTo/b/' in session.calls[2][1]
    row, = base.owned
    assert (row['id'], row['storage_generation']) == (asset_id, 1764000000000999)


def test_adaptador_real_md5_distinto_falla_cerrado(base):
    with pytest.raises(ClipsOnlyClipPromotionError):
        promover(base, _adaptador(GoogleSession(*_respuestas(md5_destino='b3Rybw=='))))
    assert not base.owned


def test_adaptador_real_no_cruza_de_dueno(base):
    session = GoogleSession(*_respuestas())
    with pytest.raises(ClipsOnlyClipPromotionError):
        promover(base, _adaptador(session, owner=OTHER))
    assert 'POST' not in [metodo for metodo, _ in session.calls] and not base.owned


def test_check_de_la_base_falla_cerrado(base, monkeypatch):
    """Condición C2 del Consultor: un CHECK de la base más estricto que Python acaba en error controlado."""
    def rechazo(params):
        raise psycopg.errors.CheckViolation('kind no admitido')
    monkeypatch.setattr(base, '_insert', rechazo)
    receipt = StorageReceipt(BUCKET, f'creative/users/{OWNER}/assets/{ASSET}/{SHA}.mp4', 7, 'video/mp4', SIZE, SHA)
    with pytest.raises(ClipsOnlyOwnedInputError, match='fail-closed'):
        clips_only_record_owned_input(base, owner_id=OWNER, asset_id=ASSET, receipt=receipt,
                                      origin='generated', kind='video')
    assert not base.owned
