"""Finance suggestion adapter; PostgreSQL owns permissions, locks and approval."""
import base64
import json
import logging
import os
import re
import traceback
from uuid import uuid4
from parties import response, uid
from tenant_security.identity_access import authenticated_identity, application_connection, _set_actor, AccessError
from tenant_security.foundation_access import audit_result

LOG = logging.getLogger(__name__)
LOG.setLevel(logging.INFO)


def handle(event, context):
    correlation = str(uuid4())
    actor = tenant = company = None
    operation = 'administration.purchase.suggestion.read'
    try:
        issuer, subject = authenticated_identity(event, os.environ.get('REQUIRED_API_SCOPE', 'mastererp-dev/identity.spaces.read'))
        path = event.get('rawPath', '')
        match = re.fullmatch(r'/v1/administration/compras/sugerencias(?:/([0-9a-fA-F-]{36})(/aprobar)?)?', path)
        method = event.get('requestContext', {}).get('http', {}).get('method', '')
        if not match or method not in ('GET', 'POST', 'PATCH', 'DELETE'):
            return response(404, {'error': 'route_not_found', 'correlation_id': correlation})
        headers = {k.lower(): v for k, v in (event.get('headers') or {}).items()}
        tenant = uid(headers.get('x-mastererp-tenant-id'))
        identifier = uid(match[1]) if match[1] else None
        approval = bool(match[2])
        if approval and method != 'POST' or method in ('PATCH', 'DELETE') and not identifier:
            raise ValueError()
        if method == 'POST' and identifier and not approval:
            raise ValueError()
        query = event.get('queryStringParameters') or {}
        body = {}
        write = method != 'GET'
        if write:
            raw = event.get('body') or '{}'
            if event.get('isBase64Encoded'):
                raw = base64.b64decode(raw, validate=True).decode('utf-8')
            if len(raw) > 60000 or query:
                raise ValueError()
            body = json.loads(raw)
            if not isinstance(body, dict) or set(body) - {'company_id', 'version', 'payload'}:
                raise ValueError()
            company = uid(body.get('company_id'))
            payload = body.get('payload', {})
            if not isinstance(payload, dict):
                raise ValueError()
            if identifier and (type(body.get('version')) is not int or not 1<=body['version']<9223372036854775807):
                raise ValueError()
            if not identifier and 'version' in body:
                raise ValueError()
            key = headers.get('idempotency-key')
            if not isinstance(key, str) or not re.fullmatch(r'[A-Za-z0-9._:-]{1,128}', key):
                raise ValueError()
            action = 'approve' if approval else 'cancel' if method == 'DELETE' else 'update' if method == 'PATCH' else 'create'
            operation = 'administration.purchase.suggestion.' + action
        else:
            if set(query) - {'company_id', 'limit', 'after'}:
                raise ValueError()
            company = uid(query.get('company_id'))
        with application_connection(write=write) as conn:
            actor = _set_actor(conn, issuer, subject)
            conn.run("SELECT set_config('app.current_tenant_id',:tenant,true), "
                     "set_config('app.current_company_id',:company,true), set_config('app.current_branch_id','',true), "
                     "set_config('app.current_operation',:operation,true), set_config('app.correlation_id',:correlation,true)",
                     tenant=tenant, company=company, operation=operation, correlation=correlation)
            if write:
                data = conn.run('SELECT administracion.sugerencia_compra_comando(:company,:action,:id,:version,:key,CAST(:payload AS jsonb))',
                                company=company, action=action, id=identifier, version=body.get('version'), key=key,
                                payload=json.dumps(payload))[0][0]
                status = 201 if action == 'create' and not data['replayed'] else 200
            else:
                limit = int(query.get('limit', '25'))
                if not 1 <= limit <= 100:
                    raise ValueError()
                after = uid(query['after']) if query.get('after') else None
                data = conn.run('SELECT administracion.sugerencias_compra_leer(:company,:id,:limit,:after)',
                                company=company, id=identifier, limit=limit + 1, after=after)[0][0]
                if identifier is None:
                    data = {'items': data[:limit], 'next_cursor': data[limit-1]['id'] if len(data) > limit else None}
                status = 200
        audit_result(LOG, actor_id=actor, tenant_id=tenant, company_id=company,
                     operation=operation, result='succeeded', correlation_id=correlation)
        return response(status, {'data': data, 'correlation_id': correlation})
    except AccessError as error:
        status, code = error.status, error.code
    except (ValueError, TypeError, KeyError, UnicodeError):
        status, code = 400, 'invalid_request'
    except Exception as error:
        details = error.args[0] if error.args and isinstance(error.args[0], dict) else {}
        LOG.error(json.dumps({'correlation_id':correlation,'error_type':type(error).__name__,
                              'sqlstate':str(details.get('C','unknown'))[:5],
                              'frames':[{'function':f.name,'line':f.lineno} for f in traceback.extract_tb(error.__traceback__)]}))
        status, code = {'42501': (403, 'forbidden'), 'P0002': (404, 'not_found'),
                        '23505': (409, 'idempotency_conflict'), '40001': (409, 'stale_version'),
                        '55000': (409, 'already_decided'), '22023': (400, 'invalid_suggestion'),
                        '22007': (400, 'invalid_date'), '22008': (400, 'invalid_date'), '22P02': (400, 'invalid_identifier'), '22003': (400, 'invalid_number'), '23514': (400, 'invalid_suggestion'),
                        '23503': (409, 'invalid_reference')}.get(details.get('C'), (500, 'internal_error'))
    audit_result(LOG, actor_id=actor, tenant_id=tenant, company_id=company,
                 operation=operation, result='denied' if status == 403 else 'failed', correlation_id=correlation)
    return response(status, {'error': code, 'correlation_id': correlation})
