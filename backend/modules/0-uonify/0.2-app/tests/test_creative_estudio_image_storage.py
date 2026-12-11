"""Imagen del Estudio: staging en la generación → adopción en storage_adopt, contra un Cloud Storage simulado.

Comprueba la cadena del paso 1 (10-12-2026) sin red ni BD: los bytes que devuelve Nano Banana se suben al staging
del intento con su manifiesto, el paso de generación se cierra SOLO después, y la adopción lee ese manifiesto,
reescribe la imagen a su nombre canónico y la registra con su geometría. También los finales nombrados.
"""
import base64
import json
import re
import zlib
from hashlib import md5, sha256
from types import SimpleNamespace
from urllib.parse import unquote, urlsplit, parse_qs

import pytest

from app.creative_asset_contract import bind_creative_asset
from app.creative_composite_quote import canonical_sha256
from app.creative_google_adoption_runner import AdoptionContext, AdoptionOutcome
from app.creative_google_generation_authority import GoogleGenerationAuthority, GoogleGenerationFence
from app.creative_google_preflight_receipt import GooglePreflightReceipt
from app.creative_google_transport import GoogleDispatchResult
from app.creative_image_contracts import ImageOutput
from app.creative_inline_media_adoption import (INLINE_STAGING_ABSENT, INLINE_STAGING_LIST_INVALID,
                                                adopt_inline_output)
from app.creative_inline_media_staging import (INLINE_STAGING_UNKNOWN, InlineStagingError,
                                               stage_inline_outputs)
from app.creative_storage_contracts import StorageReceipt

BUCKET = 'uonify-out-test'
OWNER = '11111111-1111-4111-8111-111111111111'
ATTEMPT = '22222222-2222-4222-8222-222222222222'
ADOPT_ATTEMPT = '33333333-3333-4333-8333-333333333333'
OPERATION = '44444444-4444-4444-8444-444444444444'
JOB = '55555555-5555-4555-8555-555555555555'
ASSET = '66666666-6666-4666-8666-666666666666'
PREFIX = f'gs://{BUCKET}/creative/staging/google/{OWNER}/{ATTEMPT}/provider/{OPERATION}/'
REQUEST_SHA = 'a' * 64
PNG = b'\x89PNG\r\n\x1a\n' + b'uonify-image-bytes' * 50


def _authority(step='77777777-7777-4777-8777-777777777777'):
    return GoogleGenerationAuthority(
        owner_user_id=OWNER, uonify_project_id=None, google_project='uonify-757ec8c3ab3245ffa45d',
        google_location='global', model='gemini-nano-banana-2.1', job_id=JOB, source_step_id=step,
        operation_id=OPERATION, request_sha256=REQUEST_SHA, approval_id='88888888-8888-4888-8888-888888888888',
        quote_sha256='b' * 64, binding_sha256='c' * 64, costs_snapshot_sha256='d' * 64,
        admission_sha256='e' * 64, claim_set_sha256='f' * 64, execution_graph_sha256='0' * 64)


def _fence(attempt=ATTEMPT):
    return GoogleGenerationFence(attempt_id=attempt, attempt_no=1,
                                 claim_lease_token='99999999-9999-4999-8999-999999999999', fence_epoch=1)


def _result():
    digest = sha256(PNG).hexdigest()
    return GoogleDispatchResult(
        ATTEMPT, REQUEST_SHA, 'completed', None, (ImageOutput('image/png', PNG, digest, 1024, 1024),),
        {'attemptId': ATTEMPT, 'requestSha256': REQUEST_SHA, 'provider': 'google_vertex_ai',
         'state': 'completed', 'providerOperation': None, 'outputSha256': [digest], 'usage': None})


def _preflight():
    snapshot = {'schemaVersion': 1, 'kind': 'preflight-test'}
    return GooglePreflightReceipt(snapshot, canonical_sha256(snapshot))


class _Response:
    def __init__(self, status, payload=None, content=b''):
        self.status_code, self._payload, self.content = status, payload, content

    def json(self):
        if self._payload is None:
            raise ValueError('sin JSON')
        return self._payload

    def close(self):
        pass


class FakeGCS:
    """Cloud Storage mínimo: metadatos del bucket, subida multipart create-only, listado, descarga y rewrite."""

    def __init__(self):
        self.objects, self.generation, self.calls = {}, 1000, []
        self.fail_upload = False

    def _resource(self, name):
        item = self.objects[name]
        data = item['data']
        return {'bucket': BUCKET, 'name': name, 'generation': str(item['generation']), 'size': str(len(data)),
                'contentType': item['contentType'], 'metadata': item['metadata'],
                'md5Hash': base64.b64encode(md5(data).digest()).decode(),
                'crc32c': base64.b64encode(zlib.crc32(data).to_bytes(4, 'big')).decode()}

    def request(self, method, url, headers=None, json=None, data=None, **_):
        self.calls.append((method, url))
        parts = urlsplit(url)
        path, query = unquote(parts.path), parse_qs(parts.query)
        if method == 'GET' and path == f'/storage/v1/b/{BUCKET}':
            return _Response(200, {'name': BUCKET, 'location': 'US-CENTRAL1', 'versioning': {'enabled': True},
                                   'iamConfiguration': {'uniformBucketLevelAccess': {'enabled': True},
                                                        'publicAccessPrevention': 'enforced'}})
        if method == 'POST' and path == f'/upload/storage/v1/b/{BUCKET}/o':
            if self.fail_upload:
                return _Response(403)
            boundary = headers['Content-Type'].split('boundary=')[1].encode()
            chunks = data.split(b'--' + boundary)
            meta = __import__('json').loads(chunks[1].split(b'\r\n\r\n', 1)[1].rstrip(b'\r\n'))
            media = chunks[2].split(b'\r\n\r\n', 1)[1][:-2]
            name = meta['name']
            if name in self.objects:
                return _Response(412)
            self.generation += 1
            self.objects[name] = {'data': media, 'contentType': meta['contentType'],
                                  'metadata': meta.get('metadata', {}), 'generation': self.generation}
            return _Response(200, self._resource(name))
        if method == 'GET' and path == f'/storage/v1/b/{BUCKET}/o':
            prefix = query['prefix'][0]
            return _Response(200, {'items': [self._resource(n) for n in sorted(self.objects)
                                             if n.startswith(prefix)]})
        match = re.fullmatch(rf'/storage/v1/b/{BUCKET}/o/(.+)/rewriteTo/b/{BUCKET}/o/(.+)', path)
        if method == 'POST' and match:
            source, dest = match.group(1), match.group(2)
            if dest in self.objects:
                return _Response(412)
            self.generation += 1
            self.objects[dest] = {**self.objects[source], 'contentType': json['contentType'],
                                  'metadata': json['metadata'], 'generation': self.generation}
            size = len(self.objects[dest]['data'])
            return _Response(200, {'done': True, 'totalBytesRewritten': str(size), 'objectSize': str(size),
                                   'resource': self._resource(dest)})
        match = re.fullmatch(rf'/storage/v1/b/{BUCKET}/o/(.+)', path)
        if method == 'GET' and match and match.group(1) in self.objects:
            name = match.group(1)
            if query.get('alt') == ['media']:
                return _Response(200, content=self.objects[name]['data'])
            return _Response(200, self._resource(name))
        return _Response(404)


class FakeJournal:
    def __init__(self):
        self.events, self.asset_draft_resolver = [], None

    def record_handoff_ready(self, authority, fence, *, handoff_sha256):
        self.events.append(('handoff_ready', handoff_sha256))

    def record_unknown(self, authority, fence, *, reason, detail=None):
        self.events.append(('unknown', getattr(reason, 'value', reason)))

    def record_failed(self, authority, fence, *, reason, detail=None):
        self.events.append(('failed', reason))

    def record_adopting(self, authority, fence):
        self.events.append(('adopting',))

    def record_succeeded(self, authority, fence, *, storage_receipts):
        draft, revision, project = self.asset_draft_resolver(authority, fence, storage_receipts[0])
        # El mismo binding 089 que usa el diario real (identidad bucket+name+generation+sha256 y geometría).
        snapshot = bind_creative_asset(draft, storage_receipts[0], owner_user_id=authority.owner_user_id,
                                       owner_project_id=project, revision=revision,
                                       source_step_id=authority.source_step_id,
                                       execution_graph_sha256=authority.execution_graph_sha256)
        self.events.append(('succeeded', storage_receipts[0], draft, revision, snapshot))


def _ctx():
    return AdoptionContext(project='uonify-757ec8c3ab3245ffa45d', model='gemini-nano-banana-2.1',
                           operation_name='', token='tok', expected_output_prefix=PREFIX,
                           expected_location='US-CENTRAL1', asset_id=ASSET, owner_project_id=None,
                           revision=1, inline=True)


def _outcome(state, reasons=(), receipt=None):
    return AdoptionOutcome(state, tuple(reasons), receipt)


def _stage(gcs, journal):
    return stage_inline_outputs(journal, authority=_authority(), fence=_fence(), result=_result(),
                                output_prefix=PREFIX, preflight_receipt=_preflight(), token='tok', session=gcs)


def test_image_goes_from_generation_staging_to_its_canonical_asset():
    gcs, generation_journal = FakeGCS(), FakeJournal()
    receipts = _stage(gcs, generation_journal)
    digest = sha256(PNG).hexdigest()
    assert receipts[0].name == f'creative/staging/google/{OWNER}/{ATTEMPT}/outputs/0000/0000/{digest}.png'
    # El paso de generación se cierra SOLO con los bytes y el manifiesto ya en staging.
    assert [event[0] for event in generation_journal.events] == ['handoff_ready']
    assert any('/manifest/' in name for name in gcs.objects)

    adopt_journal = FakeJournal()
    outcome = adopt_inline_output(adopt_journal, _authority('aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaaa'),
                                  _fence(ADOPT_ATTEMPT), _ctx(), gcs, _outcome)
    assert outcome.state == 'adopted'
    final = outcome.storage_receipt
    assert isinstance(final, StorageReceipt)
    assert final.name == f'creative/users/{OWNER}/assets/{ASSET}/{digest}.png'
    assert gcs.objects[final.name]['data'] == PNG
    succeeded = adopt_journal.events[-1]
    assert succeeded[0] == 'succeeded' and succeeded[3] == 1
    # La geometría viaja en el manifiesto: el registro 089 la exige para una imagen.
    assert succeeded[2].metadata['widthPixels'] == 1024 and succeeded[2].metadata['kind'] == 'image'
    assert succeeded[4].kind == 'image' and succeeded[4].mime_type == 'image/png'
    # Ni una llamada a Google en la adopción: solo Cloud Storage.
    assert all('aiplatform' not in url for _method, url in gcs.calls)


def test_adoption_without_staging_fails_with_a_named_reason():
    journal = FakeJournal()
    outcome = adopt_inline_output(journal, _authority(), _fence(ADOPT_ATTEMPT), _ctx(), FakeGCS(), _outcome)
    assert outcome.state == 'failed' and outcome.reasons == (INLINE_STAGING_ABSENT,)


def test_adoption_rejects_a_manifest_of_another_request():
    gcs = FakeGCS()
    _stage(gcs, FakeJournal())
    other = _authority()
    other = GoogleGenerationAuthority(**{**other.__dict__, 'request_sha256': '1' * 64})
    journal = FakeJournal()
    outcome = adopt_inline_output(journal, other, _fence(ADOPT_ATTEMPT), _ctx(), gcs, _outcome)
    assert outcome.reasons == (INLINE_STAGING_LIST_INVALID,)
    assert not any(name.startswith('creative/users/') for name in gcs.objects)


def test_a_failed_upload_leaves_the_paid_attempt_to_recovery_and_never_closes_the_step():
    gcs, journal = FakeGCS(), FakeJournal()
    gcs.fail_upload = True
    with pytest.raises(InlineStagingError) as error:
        _stage(gcs, journal)
    assert error.value.reason == INLINE_STAGING_UNKNOWN
    assert journal.events == [('unknown', INLINE_STAGING_UNKNOWN)]
    assert all(method != 'POST' or 'aiplatform' not in url for method, url in gcs.calls)


def test_staging_is_create_only_and_idempotent_by_name():
    gcs = FakeGCS()
    _stage(gcs, FakeJournal())
    before = dict(gcs.objects)
    _stage(gcs, FakeJournal())   # una segunda vuelta reconcilia (412 → GET), no duplica ni sobrescribe
    assert gcs.objects == before


def test_the_image_rewrite_body_has_no_name_like_the_video_one():
    """11-12 en ai-dev: GCS rechazaba el rewrite de la imagen (400) porque el body llevaba `name`."""
    from app.creative_google_staging_adoption import (_create_request,
                                                      validate_google_staging_adoption_request)
    from app.creative_storage_contracts import StorageReceipt
    owner, attempt, asset = ('11111111-1111-4111-8111-111111111111', '22222222-2222-4222-8222-222222222222',
                             '33333333-3333-4333-8333-333333333333')
    digest = 'a' * 64
    source = StorageReceipt('cliente-bucket', f'creative/staging/google/{owner}/{attempt}/outputs/0000/0000/'
                            f'{digest}.png', 7, 'image/png', 100, digest)
    request = _create_request(source, asset_id=asset, role='generated_image', mime_type='image/png',
                              digest=digest, metadata={'kind': 'image'}, lineage={'x': 1})
    assert 'name' not in request.body
    assert request.body == {'contentType': 'image/png', 'cacheControl': 'private, no-store',
                            'metadata': {'sha256': digest}}
    assert f'/rewriteTo/b/cliente-bucket/o/creative%2Fusers%2F{owner}%2Fassets%2F{asset}%2F' in request.endpoint
    validate_google_staging_adoption_request(request)
