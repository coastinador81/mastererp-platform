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
COST_REVIEW_OPERATION = 'ecommerce.purchases.orders.cost_review'
COST_ACTIONS = ('actualizar', 'dejar')
MAX_DECISIONS = 200
IDEMPOTENCY_KEY = re.compile(r'[A-Za-z0-9._:-]{1,128}')
SQL_ERRORS = {'42501': (403, 'access_denied'), 'P0002': (404, 'not_found'), '40001': (409, 'stale_version'),
              '55000': (409, 'order_not_completed'), '23505': (409, 'idempotency_conflict'),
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
    match = re.fullmatch(BASE + '/(' + UUID_PATTERN + ')/cost-review', path)
    if match:
        return ('cost_review', uid(match[1])) if method == 'POST' else None
    return None


def _raw_json(event, limit):
    raw = event.get('body') or '{}'
    if event.get('isBase64Encoded'):
        raw = base64.b64decode(raw, validate=True).decode('utf-8')
    if len(raw) > limit:
        raise ValueError()
    return json.loads(raw)


def _cost_review_body(event):
    """{company_id, decisions: [{line_id, action: actualizar|dejar, expected_product_version}]}."""
    body = _raw_json(event, 40000)
    if not isinstance(body, dict) or set(body) != {'company_id', 'decisions'}:
        raise ValueError()
    decisions = body['decisions']
    if not isinstance(decisions, list) or not 1 <= len(decisions) <= MAX_DECISIONS:
        raise ValueError()
    clean, seen = [], set()
    for item in decisions:
        if not isinstance(item, dict) or not {'line_id', 'action'} <= set(item) <= {'line_id', 'action', 'expected_product_version'}:
            raise ValueError()
        line = uid(item['line_id'])
        if line in seen or item['action'] not in COST_ACTIONS:
            raise ValueError()
        seen.add(line)
        version = item.get('expected_product_version')
        if version is not None and (type(version) is not int or not 1 <= version < 9223372036854775807):
            raise ValueError()
        if item['action'] == 'actualizar' and version is None:
            raise ValueError()
        decision = {'line_id': line, 'action': item['action']}
        if version is not None:
            decision['expected_product_version'] = version
        clean.append(decision)
    return {'company_id': body['company_id'], 'decisions': clean}


def _body(event):
    body = _raw_json(event, 4000)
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
        elif kind == 'cost_review':
            if query:
                raise ValueError()
            key = headers.get('idempotency-key') or ''
            if not IDEMPOTENCY_KEY.fullmatch(key):
                raise ValueError()
            body = _cost_review_body(event)
            company = uid(body['company_id'])
            operation = COST_REVIEW_OPERATION
        else:
            allowed = {'company_id', 'limit', 'after'} if kind == 'list' else {'company_id'}
            if set(query) - allowed:
                raise ValueError()
            company = uid(query.get('company_id'))
            limit = int(query.get('limit', '25'))
            if not 1 <= limit <= 100:
                raise ValueError()
            after = uid(query['after']) if query.get('after') else None
        with application_connection(write=kind in ('status', 'cost_review')) as conn:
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
            elif kind == 'cost_review':
                data = conn.run('SELECT ecommerce.purchase_order_cost_apply(:company,:id,CAST(:decisions AS jsonb),:key)',
                                company=company, id=order, decisions=json.dumps(body['decisions']), key=key)[0][0]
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
