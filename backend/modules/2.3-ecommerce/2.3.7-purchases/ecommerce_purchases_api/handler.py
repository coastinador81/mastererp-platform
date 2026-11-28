"""Ecommerce purchase orders adapter. PostgreSQL (ecommerce.* functions) owns authorization."""
import base64
import json
import logging
import os
import re
from uuid import UUID, uuid4
from tenant_security.identity_access import authenticated_identity, application_connection, _set_actor, AccessError
from tenant_security.foundation_access import audit_result

LOG = logging.getLogger(__name__)
LOG.setLevel(logging.INFO)
BASE = '/v1/ecommerce/purchases/orders'
ORDER_STATUSES = ('borrador', 'enviada', 'recibida', 'aprobada', 'transito', 'recepcion', 'completada')
UUID_PATTERN = '[0-9a-fA-F-]{36}'
STATUS_OPERATION = 'ecommerce.purchases.orders.estado'
READ_OPERATION = 'ecommerce.purchases.orders.read'
SQL_ERRORS = {'42501': (403, 'access_denied'), 'P0002': (404, 'not_found'), '40001': (409, 'stale_version'),
              '22023': (400, 'invalid_request'), '22P02': (400, 'invalid_request'), '23514': (400, 'invalid_request')}


def response(status, body):
    return {'statusCode': status, 'headers': {'Content-Type': 'application/json', 'Cache-Control': 'no-store'},
            'body': json.dumps(body, default=str)}


def uid(value):
    if not isinstance(value, str):
        raise ValueError()
    return str(UUID(value))


def _route(method, path):
    if path == BASE:
        return ('list', None) if method == 'GET' else None
    match = re.fullmatch(BASE + '/(' + UUID_PATTERN + ')', path)
    if match:
        return ('detail', uid(match[1])) if method == 'GET' else None
    match = re.fullmatch(BASE + '/(' + UUID_PATTERN + ')/estado', path)
    if match:
        return ('status', uid(match[1])) if method == 'PATCH' else None
    return None


def _body(event):
    raw = event.get('body') or '{}'
    if event.get('isBase64Encoded'):
        raw = base64.b64decode(raw, validate=True).decode('utf-8')
    if len(raw) > 4000:
        raise ValueError()
    body = json.loads(raw)
    if not isinstance(body, dict) or not {'company_id', 'estado'} <= set(body) <= {'company_id', 'estado', 'estado_version'}:
        raise ValueError()
    if body['estado'] not in ORDER_STATUSES:
        raise ValueError()
    version = body.get('estado_version')
    if version is not None and (type(version) is not int or not 0 <= version < 9223372036854775807):
        raise ValueError()
    return body


def handle(event, context):
    correlation = str(uuid4())
    actor = tenant = company = None
    operation = READ_OPERATION
    try:
        method = event.get('requestContext', {}).get('http', {}).get('method', '')
        route = _route(method, event.get('rawPath', ''))
        if route is None:
            return response(404, {'error': 'route_not_found', 'correlation_id': correlation})
        kind, order = route
        issuer, subject = authenticated_identity(event, os.environ.get('REQUIRED_API_SCOPE', 'mastererp-dev/identity.spaces.read'))
        headers = {k.lower(): v for k, v in (event.get('headers') or {}).items()}
        tenant = uid(headers.get('x-mastererp-tenant-id'))
        query = event.get('queryStringParameters') or {}
        limit, after, body = 25, None, None
        if kind == 'status':
            if query:
                raise ValueError()
            body = _body(event)
            company = uid(body['company_id'])
            operation = STATUS_OPERATION
        else:
            allowed = {'company_id', 'limit', 'after'} if kind == 'list' else {'company_id'}
            if set(query) - allowed:
                raise ValueError()
            company = uid(query.get('company_id'))
            limit = int(query.get('limit', '25'))
            if not 1 <= limit <= 100:
                raise ValueError()
            after = uid(query['after']) if query.get('after') else None
        with application_connection(write=kind == 'status') as conn:
            actor = _set_actor(conn, issuer, subject)
            conn.run("SELECT set_config('app.current_tenant_id',:tenant,true), "
                     "set_config('app.current_company_id',:company,true), set_config('app.current_branch_id','',true), "
                     "set_config('app.current_operation',:operation,true), set_config('app.correlation_id',:correlation,true)",
                     tenant=tenant, company=company, operation=operation, correlation=correlation)
            if kind == 'list':
                rows = conn.run('SELECT ecommerce.purchase_order_list(:company,:limit,:after)',
                                company=company, limit=limit + 1, after=after)[0][0]
                data = {'items': rows[:limit], 'next_cursor': rows[limit - 1]['id'] if len(rows) > limit else None}
            elif kind == 'detail':
                data = conn.run('SELECT ecommerce.purchase_order_read(:company,:id)', company=company, id=order)[0][0]
            else:
                data = conn.run('SELECT ecommerce.purchase_order_status_change(:company,:id,:estado,:version)',
                                company=company, id=order, estado=body['estado'], version=body.get('estado_version'))[0][0]
        audit_result(LOG, actor_id=actor, tenant_id=tenant, company_id=company, operation=operation, result='succeeded', correlation_id=correlation)
        return response(200, {'data': data, 'correlation_id': correlation})
    except AccessError as error:
        status, code = error.status, error.code
    except (ValueError, TypeError, KeyError, UnicodeError):
        status, code = 400, 'invalid_request'
    except Exception as error:
        detail = error.args[0] if error.args and isinstance(error.args[0], dict) else {}
        # Fixed SQLSTATE only; never emit database DETAIL, queries, payloads or credentials.
        hint = type(error).__name__
        text = ' '.join(str(x) for x in error.args if not isinstance(x, dict)).lower()
        if 'timeout' in text or 'timed out' in text: hint += ':timeout'
        elif 'ssl' in text or 'certificate' in text: hint += ':ssl'
        elif 'password' in text or 'authenticat' in text or 'scram' in text: hint += ':auth'
        elif 'name or service' in text or 'could not translate' in text or 'not known' in text: hint += ':dns'
        elif 'refused' in text or 'unreachable' in text or 'network' in text: hint += ':network'
        elif 'secret' in text or 'accessdenied' in hint.lower() or 'recognized by the server' in text: hint += ':secret'
        LOG.info(json.dumps({'event': 'ecommerce_purchase_failure', 'sqlstate': detail.get('C', 'unknown'), 'error_type': hint, 'correlation_id': correlation}))
        status, code = SQL_ERRORS.get(detail.get('C'), (503, 'service_unavailable'))
    audit_result(LOG, actor_id=actor, tenant_id=tenant, company_id=company, operation=operation,
                 result='denied' if status in (401, 403) else 'failed', correlation_id=correlation)
    return response(status, {'error': code, 'correlation_id': correlation})
