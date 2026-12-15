"""Piezas falsas compartidas por las pruebas offline de la subida del Estudio (/uploads y Elementos 4.1).

Base en memoria que solo entiende las sentencias de la FASE 1 (conexión Cloud), de creative_owned_inputs (140, con
sus dos UNIQUE y su clave primaria), de creative_elements y de creative_element_references (con su PK, su UNIQUE y
su FK a los inputs propios); cualquier otra rompe la prueba. Cada `connect()` es una transacción: si sale con
excepción, la base vuelve a como estaba (como psycopg al revertir). La subida GCS es un puerto falso que comprueba
que NO hay ninguna conexión abierta mientras «viaja por la red». Sin red, sin Postgres y sin nube.
"""
import copy
from contextlib import contextmanager, nullcontext
from types import SimpleNamespace

import psycopg
from cryptography.fernet import Fernet
from fastapi import FastAPI, HTTPException
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse

from app import creative_clips_only_uploader as uploader
from app import creative_estudio_elements_routes as elements_routes
from app import creative_estudio_upload_phases as phases
from app.creative_clips_only_upload_route import routes as upload_routes
from app.creative_storage_contracts import StorageReceipt
from app.google_cloud_provider import SCOPE
from app.main import private_responses

OWNER = '6f2c1d4e-8a3b-4c5d-9e0f-112233445566'
OTRO = '0b9d6c1a-2e3f-4a5b-8c7d-665544332211'
SUBJECT = 'google-sujeto-prueba'
ORIGIN = 'https://dev.uonify.com'
BUCKET = 'uonify-estudio-pruebas'
KEY = Fernet.generate_key()


class Rows:
    def __init__(self, rows):
        self.rows = list(rows)

    def fetchone(self):
        return self.rows[0] if self.rows else None

    def fetchall(self):
        return list(self.rows)


class Base:
    """Conexión Cloud, inputs propios, elementos y referencias en memoria."""

    def __init__(self):
        self.owned, self.elements, self.refs = [], [], []
        self.abiertas = self.conexiones = 0
        self.fallar_referencias = False
        self.conexion = {'user_id': OWNER, 'google_subject': SUBJECT, 'project_id': 'proyecto-piloto',
                         'status': 'connected', 'project_check': {'ready': True}, 'scope': SCOPE,
                         'refresh_encrypted': Fernet(KEY).encrypt(b'refresh-de-prueba').decode()}

    @contextmanager
    def connect(self):
        foto = copy.deepcopy((self.owned, self.elements, self.refs))
        self.abiertas += 1
        self.conexiones += 1
        try:
            yield self
        except BaseException:
            self.owned, self.elements, self.refs = foto
            raise
        finally:
            self.abiertas -= 1

    def transaction(self):
        return nullcontext()

    def execute(self, sql, params=()):
        text = ' '.join(sql.split())
        if 'FROM google_cloud_connections' in text:
            fila = self.conexion
            return Rows([dict(fila)] if fila and fila['user_id'] == params[0] else [])
        if text.startswith('INSERT INTO creative_owned_inputs'):
            return self._insert_input(params)
        if 'FROM creative_owned_inputs WHERE storage_bucket' in text:
            return Rows(r for r in self.owned if (r['storage_bucket'], r['storage_name'],
                                                  r['storage_generation'], r['user_id']) == params)
        if 'FROM creative_owned_inputs WHERE user_id=%s AND sha256=%s' in text:
            return Rows(r for r in self.owned if (r['user_id'], r['sha256']) == params)
        if text.startswith('SELECT kind,authorization_state FROM creative_owned_inputs'):
            return Rows(r for r in self.owned if (r['user_id'], r['id']) == params)
        if text.startswith('SELECT 1 FROM creative_elements'):
            owner, nombre = params
            return Rows([{'?column?': 1}] if any(
                e['user_id'] == owner and e['name'].strip().lower() == nombre.strip().lower()
                for e in self.elements) else [])
        if text.startswith('INSERT INTO creative_elements'):
            return self._insert_element(text, params)
        if text.startswith('INSERT INTO creative_element_references'):
            return self._insert_ref(params)
        if 'FROM creative_elements e LEFT JOIN creative_element_references r' in text:
            return self._listar(params[0])
        if text.startswith('SELECT id,type,name,voice_prebuilt_id FROM creative_elements WHERE user_id=%s AND id=%s'):
            return Rows(e for e in self.elements if (e['user_id'], e['id']) == params)
        if text.startswith('DELETE FROM creative_element_references'):
            self.refs = [r for r in self.refs if (r['user_id'], r['element_id']) != params]
            return Rows([])
        if text.startswith('DELETE FROM creative_elements'):
            self.elements = [e for e in self.elements if (e['user_id'], e['id']) != params]
            return Rows([])
        if text.startswith('UPDATE creative_elements SET name=%s,type=%s,voice_prebuilt_id=%s'):
            for e in self.elements:
                if (e['user_id'], e['id']) == params[3:]:
                    e['name'], e['type'], e['voice_prebuilt_id'] = params[0], params[1], params[2]
            return Rows([])
        if text.startswith('SELECT count(*) AS n FROM creative_element_references'):
            return Rows([{'n': sum((r['user_id'], r['element_id']) == params for r in self.refs)}])
        raise AssertionError('Sentencia no prevista: ' + text)

    def input(self, *, id, sha256, user_id=OWNER, origin='product_photo', kind='image', estado='allowed'):
        self.owned.append({'user_id': user_id, 'id': id, 'uonify_project_id': None, 'sha256': sha256,
                           'kind': kind, 'mime_type': 'image/jpeg', 'byte_size': 10, 'origin': origin,
                           'storage_bucket': BUCKET, 'storage_name': f'creative/users/{user_id}/assets/{id}/x',
                           'storage_generation': 1, 'authorization_state': estado})

    def elemento(self, *, id, name, type='product', user_id=OWNER, fotos=()):
        self.elements.append({'user_id': user_id, 'id': id, 'uonify_project_id': None, 'type': type,
                              'name': name, 'voice_prebuilt_id': None, 'is_real_person': False,
                              'consent_input_id': None})
        for pos, input_id in enumerate(fotos):
            self.refs.append({'user_id': user_id, 'element_id': id, 'position': pos, 'input_id': input_id})

    def _insert_input(self, params):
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

    def _insert_element(self, text, params):
        # La sentencia fija en SQL lo que 4.1 exige (C7): global, sin voz, sin persona real ni consentimiento.
        assert 'VALUES (%s,%s,NULL,%s,%s,NULL,false,NULL)' in text
        user_id, id, type, name = params
        assert type in ('character', 'product', 'place', 'style') and 1 <= len(name.strip()) <= 120
        if any((e['user_id'], e['id']) == (user_id, id) for e in self.elements):
            raise psycopg.errors.UniqueViolation('duplicado')
        self.elements.append({'user_id': user_id, 'id': id, 'uonify_project_id': None, 'type': type,
                              'name': name, 'voice_prebuilt_id': None, 'is_real_person': False,
                              'consent_input_id': None})
        return Rows([])

    def _insert_ref(self, params):
        if self.fallar_referencias:
            raise psycopg.errors.OperationalError('caída simulada')
        user_id, element_id, position, input_id = params
        if not any((e['user_id'], e['id']) == (user_id, element_id) for e in self.elements):
            raise psycopg.errors.ForeignKeyViolation('sin elemento')
        if not any((r['user_id'], r['id']) == (user_id, input_id) for r in self.owned):
            raise psycopg.errors.ForeignKeyViolation('sin input propio')
        if any((r['user_id'], r['element_id']) == (user_id, element_id)
               and (r['position'] == position or r['input_id'] == input_id) for r in self.refs):
            raise psycopg.errors.UniqueViolation('referencia duplicada')
        self.refs.append({'user_id': user_id, 'element_id': element_id, 'position': position,
                          'input_id': input_id})
        return Rows([])

    def _listar(self, user_id):
        propios = sorted((e for e in self.elements if e['user_id'] == user_id),
                         key=lambda e: (e['name'], e['id']))
        return Rows({'id': e['id'], 'type': e['type'], 'name': e['name'],
                     'voice_prebuilt_id': e.get('voice_prebuilt_id'), 'photo_count': sum(1 for r in self.refs if (r['user_id'], r['element_id'])
                                        == (user_id, e['id']))} for e in propios)


class Gcs:
    """Puerto falso de upload_once/upload_resumable_once: devuelve el recibo del objeto esperado."""

    def __init__(self, base):
        self.base, self.subidas, self.error, self.antes = base, [], None, None

    def __call__(self, request, token, session, *, expected_location):
        assert self.base.abiertas == 0, 'conexión a la base retenida durante la subida GCS'
        assert token == 'token-de-prueba' and expected_location == 'us-central1'
        if self.antes:
            self.antes()
        if self.error:
            raise self.error
        self.subidas.append(request.expected)
        e = request.expected
        return StorageReceipt(e.bucket, e.name, 1764000000000000 + len(self.subidas), e.mime_type,
                              e.byte_size, e.sha256)


def ajustes(**cambios):
    valores = dict(origin=ORIGIN, encryption_key=KEY, creative_upload_pilot_user_ids=(OWNER,),
                   creative_output_buckets=(BUCKET,), creative_output_location='us-central1')
    valores.update(cambios)
    return SimpleNamespace(**valores)


def montar(monkeypatch, base, settings=None, sesion=True):
    """App mínima con /uploads, Elementos, una ruta ajena y el middleware y los manejadores de main.py."""
    owner = {'id': OWNER, 'google_subject': SUBJECT}

    def usuario(_c, _request):
        if not sesion:
            raise HTTPException(401, detail={'error': 'session_required', 'message': 'Inicia sesión.'})
        return dict(owner)

    monkeypatch.setattr(phases, 'require_user', usuario)
    monkeypatch.setattr(elements_routes, 'require_user', usuario)
    monkeypatch.setattr(elements_routes, '_active_user', lambda _c, user: user)
    gcs = Gcs(base)
    monkeypatch.setattr(uploader, 'upload_once', gcs)
    monkeypatch.setattr(uploader, 'upload_resumable_once', gcs)
    settings = settings or ajustes()
    cloud = SimpleNamespace(refresh=lambda refresh: 'token-de-prueba' if refresh == 'refresh-de-prueba' else '')
    app = FastAPI()
    app.include_router(upload_routes(settings, base, cloud))
    app.include_router(elements_routes.routes(settings, base, cloud))

    @app.post('/api/ruta-ajena')
    def ajena():
        return {'ok': True}

    app.middleware('http')(private_responses)

    @app.exception_handler(HTTPException)
    async def http_error(request, error):
        body = error.detail if isinstance(error.detail, dict) else {'error': 'request_error',
                                                                    'message': 'No se pudo completar.'}
        return JSONResponse(body, status_code=error.status_code)

    @app.exception_handler(RequestValidationError)
    async def validation_error(request, error):
        return JSONResponse({'error': 'invalid_request', 'message': 'Revisa los datos enviados.'}, status_code=400)

    @app.exception_handler(psycopg.Error)
    async def database_error(request, error):
        return JSONResponse({'error': 'database_unavailable', 'message': 'Inténtalo de nuevo.'}, status_code=503)

    return app, gcs


def jpeg(semilla, relleno=0):
    return b'\xff\xd8\xff\xe0' + semilla.encode() + b'\x00' * relleno


def png(semilla):
    return b'\x89PNG\r\n\x1a\n' + semilla.encode()
