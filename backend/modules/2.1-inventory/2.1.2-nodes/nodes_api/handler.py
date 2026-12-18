from decimal import Decimal
import logging
import re
from typing import Any
from uuid import UUID,uuid4
from tenant_security.auth import resolve_auth
from tenant_security.http import HttpError,api_response,parse_body
from .repository import NodesRepository
from .dynamo_repository import DynamoNodesRepository
from standard_serverless.control_plane import operational_context
from standard_serverless.collation import configured_sort_key
from standard_serverless.http import parse_body_exact, standard_response, standard_error
from standard_serverless.store import StorageConflict, StorageNotActive

LOGGER=logging.getLogger(__name__)
LOGGER.setLevel(logging.INFO)

def _validate_location(payload):
    if 'location' not in payload:
        return
    location=payload['location']
    latitude=location.get('latitude') if isinstance(location,dict) else None
    longitude=location.get('longitude') if isinstance(location,dict) else None
    address=location.get('address') if isinstance(location,dict) else None
    if (not isinstance(location,dict) or not isinstance(address,str) or not 5<=len(address.strip())<=500
            or isinstance(latitude,bool) or not isinstance(latitude,(int,float,Decimal)) or not -90<=latitude<=90
            or isinstance(longitude,bool) or not isinstance(longitude,(int,float,Decimal)) or not -180<=longitude<=180):
        raise HttpError(400,'A valid geocoded node location is required',code='invalid_location')

def _validate_working_hours(payload):
    present = [key in payload for key in ('opening_time','closing_time')]
    if not any(present):
        return
    opening,closing=payload.get('opening_time'),payload.get('closing_time')
    if (not all(present) or not isinstance(opening,str) or not isinstance(closing,str)
            or not re.fullmatch(r'\d{2}:\d{2}',opening) or not re.fullmatch(r'\d{2}:\d{2}',closing)
            or not '00:00'<=opening<='23:59' or not '00:00'<=closing<='23:59' or opening>=closing):
        raise HttpError(400,'Opening and closing times must define a valid same-day operating schedule',code='invalid_working_hours')

def _header(event,name): return {k.lower():v for k,v in (event.get('headers') or {}).items()}.get(name.lower())
def _claims(event):
    claims=event.get('requestContext',{}).get('authorizer',{}).get('jwt',{}).get('claims')
    if not isinstance(claims,dict) or not claims.get('iss') or not claims.get('sub'): raise HttpError(401,'Verified JWT claims are required',code='unauthorized')
    return claims
def _request(event,repo,body_parser=parse_body):
    http=event.get('requestContext',{}).get('http',{});method=http.get('method',event.get('httpMethod','GET')).upper();params=event.get('pathParameters') or {};company=params.get('company_id');node=params.get('node_id')
    if not company: raise HttpError(400,'company_id is required',code='invalid_request')
    UUID(company)
    if node: UUID(node)
    if method=='GET' and node:return 200,repo.get(company,node)
    if method=='GET':
        query=event.get('queryStringParameters') or {};limit=int(query.get('limit',50))
        if not 1<=limit<=100:raise HttpError(400,'Invalid limit',code='invalid_request')
        return 200,{'items':repo.list(company,query.get('status'),limit)}
    payload=body_parser(event)
    if method=='POST' and not node:
        required={'code','name','branch_type','country_code'}
        if not required<=payload.keys() or not all(isinstance(payload[key],str) and payload[key].strip() for key in required):
            raise HttpError(400,'code, name, branch_type and country_code are required',code='invalid_request')
        _validate_location(payload)
        _validate_working_hours(payload)
        key=_header(event,'idempotency-key')
        if not isinstance(key,str) or not 1<=len(key)<=128:raise HttpError(400,'A valid Idempotency-Key is required',code='invalid_request')
        return 201,repo.create(company,payload,key)
    if method=='PUT' and node:
        _validate_location(payload)
        _validate_working_hours(payload)
        return 200,repo.configure(company,node,payload)
    if method=='POST' and node and http.get('path','').endswith('/transitions'):
        if not {'version','status','reason'}<=payload.keys():raise HttpError(400,'version, status and reason are required',code='invalid_request')
        return 200,repo.transition(company,node,payload)
    if method=='POST' and node and http.get('path','').endswith('/archive'):
        if not isinstance(payload.get('version'),int) or not isinstance(payload.get('reason'),str) or not 3<=len(payload['reason'].strip())<=500:
            raise HttpError(400,'version and archive reason are required',code='invalid_request')
        return 200,repo.archive(company,node,payload)
    if method=='POST' and node and http.get('path','').endswith('/restore'):
        if not isinstance(payload.get('version'),int) or not isinstance(payload.get('reason'),str) or not 3<=len(payload['reason'].strip())<=500:
            raise HttpError(400,'version and restore reason are required',code='invalid_request')
        return 200,repo.restore(company,node,payload)
    if method=='DELETE' and node:
        if not isinstance(payload.get('version'),int):raise HttpError(400,'version is required',code='invalid_request')
        return 200,repo.delete(company,node,payload)
    raise HttpError(404,'Route not found',code='not_found')
def _sql_error(error):
    status,code={'22023':(400,'invalid_request'),'23503':(409,'referenced_node'),'23505':(409,'conflict'),'23514':(409,'invalid_transition'),'40001':(409,'stale_version'),'42501':(403,'forbidden'),'P0002':(404,'not_found')}.get(getattr(error,'sqlstate',None),(500,'internal_error'))
    return HttpError(status,'Node request could not be completed',code=code)
def lambda_handler(event:dict[str,Any],context:Any):
    from standard_serverless.probe import storage_probe
    probe = storage_probe(event, context)
    if probe is not None:
        return probe
    from tenant_security.db import db_connection
    correlation=_header(event,'x-correlation-id') or str(uuid4())
    try:
        claims=_claims(event);tenant=_header(event,'x-tenant-id');UUID(tenant or '')
        http=event.get('requestContext',{}).get('http',{});method=http.get('method','GET').upper();path=http.get('path','');operation='operations.nodes.read' if method=='GET' else 'operations.nodes.archive' if path.endswith('/archive') else 'operations.nodes.restore' if path.endswith('/restore') else 'operations.nodes.delete' if method=='DELETE' else 'operations.nodes.transition' if path.endswith('/transitions') else 'operations.nodes.create' if method=='POST' else 'operations.nodes.configure'
        with db_connection(tenant_id=tenant,correlation_id=correlation,operation=operation) as connection:
            auth=resolve_auth(event,connection,verified_claims=claims);connection.execute("SELECT set_config('app.current_user_id',%s,true)",(str(auth.user_id),));company=(event.get('pathParameters') or {}).get('company_id');UUID(company or '')
            binding=operational_context(connection,auth.user_id,str(UUID(tenant)),company,correlation)
            repo=NodesRepository(connection) if binding is None else DynamoNodesRepository(binding[0],configured_sort_key())
            status,body=_request(event,repo,parse_body_exact if binding is not None else parse_body)
        return api_response(status,body) if binding is None else standard_response(status,body)
    except (PermissionError,StorageConflict,StorageNotActive) as error:return standard_error(error,correlation)
    except HttpError as error:return api_response(error.status,{'error':{'code':error.code,'message':error.message},'correlation_id':correlation})
    except (ValueError,TypeError):return api_response(400,{'error':{'code':'invalid_request','message':'Invalid request values'},'correlation_id':correlation})
    except Exception as error:
        LOGGER.exception('nodes_failed correlation_id=%s sqlstate=%s',correlation,getattr(error,'sqlstate',None))
        mapped=_sql_error(error);return api_response(mapped.status,{'error':{'code':mapped.code,'message':mapped.message},'correlation_id':correlation})
