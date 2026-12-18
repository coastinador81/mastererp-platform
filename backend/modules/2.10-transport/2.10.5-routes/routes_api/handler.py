import logging
from typing import Any
from uuid import UUID,uuid4
from tenant_security.auth import resolve_auth
from tenant_security.http import HttpError,api_response,parse_body
from .repository import RoutesRepository
from .dynamo_repository import DynamoRoutesRepository
from standard_serverless.control_plane import operational_context
from standard_serverless.http import parse_body_exact, standard_response, standard_error
from standard_serverless.store import StorageConflict, StorageNotActive
logger=logging.getLogger(__name__)
def _h(e,n):return{k.lower():v for k,v in(e.get('headers')or{}).items()}.get(n.lower())
def _failure(x):
 message=str(x);specific={'Delivery outside allowed radius':(409,'delivery_outside_radius'),'Driver route is not active':(409,'route_not_active'),'Order is not on driver route':(409,'order_not_on_route'),'Valid GPS evidence required':(400,'invalid_gps'),'Failure reason required':(400,'failure_reason_required')}
 if message in specific:return specific[message]
 return{'22023':(400,'invalid_request'),'23505':(409,'conflict'),'23514':(409,'invalid_state'),'40001':(409,'stale_version'),'42501':(403,'forbidden'),'P0002':(404,'not_found')}.get(getattr(x,'sqlstate',None),(500,'internal_error'))
def _request(e,r,body_parser=parse_body):
 h=e.get('requestContext',{}).get('http',{});m=h.get('method','GET').upper();path=h.get('path','');p=e.get('pathParameters')or{};company=p.get('company_id');rid=p.get('route_id');order=p.get('order_id')
 UUID(company or '');
 if rid:UUID(rid)
 if order:UUID(order)
 if m=='GET'and path.endswith('/driver-route'):return 200,r.driver_route(company)
 if m=='POST'and path.endswith('/driver-route/start'):return 200,r.start_driver_route(company)
 if m=='GET'and rid:return 200,r.get(company,rid)
 if m=='GET':
  q=e.get('queryStringParameters')or{}
  try:limit=int(q.get('limit',50));offset=int(q.get('offset',0))
  except(ValueError,TypeError):raise HttpError(400,'limit or offset is invalid',code='invalid_request')from None
  if not 1<=limit<=100 or offset<0:raise HttpError(400,'limit or offset is invalid',code='invalid_request')
  return 200,r.list(company,q.get('status'),q.get('query'),limit,offset)
 b=body_parser(e)
 if m=='POST'and path.endswith('/archive'):
  if not isinstance(b.get('version'),int)or not isinstance(b.get('reason'),str)or not 3<=len(b['reason'].strip())<=300:raise HttpError(400,'version and archive reason are required',code='invalid_request')
  return 200,r.archive(company,rid,b)
 if m=='POST'and not rid:
  key=_h(e,'idempotency-key')
  if not{'node_id','date','order_ids'}<=b.keys()or not key:raise HttpError(400,'node_id, date, order_ids and Idempotency-Key required',code='invalid_request')
  return 201,r.create(company,b,key)
 if m=='PUT'and path.endswith('/driver'):return 200,r.assign(company,rid,b)
 if m=='POST'and path.endswith('/transitions'):return 200,r.transition(company,rid,b)
 if m=='POST'and'/driver-deliveries/'in path:
  if b.get('status')not in('DELIVERED','FAILED')or not isinstance(b.get('evidence'),dict):raise HttpError(400,'status and evidence are required',code='invalid_request')
  if b['status']=='FAILED'and(not isinstance(b['evidence'].get('reason'),str)or not 1<=len(b['evidence']['reason'].strip())<=500):raise HttpError(400,'Failure reason is required',code='failure_reason_required')
  return 200,r.deliver(company,rid,order,b)
 if m=='POST'and order:return 200,r.stop(company,rid,order,b)
 raise HttpError(404,'Route not found',code='not_found')
def lambda_handler(e:dict[str,Any],context:Any):
 from standard_serverless.probe import storage_probe
 probe = storage_probe(e, context)
 if probe is not None:
     return probe
 from tenant_security.db import db_connection
 cid=_h(e,'x-correlation-id')or str(uuid4())
 try:
  claims=e.get('requestContext',{}).get('authorizer',{}).get('jwt',{}).get('claims');tenant=_h(e,'x-tenant-id')
  if not isinstance(claims,dict)or not claims.get('iss')or not claims.get('sub'):raise HttpError(401,'Verified JWT claims are required',code='unauthorized')
  try:UUID(tenant or '')
  except ValueError:raise HttpError(400,'Valid X-Tenant-Id is required',code='invalid_request')from None
  h=e.get('requestContext',{}).get('http',{});m=h.get('method','GET').upper();path=h.get('path','');op='transport.routes.start'if path.endswith('/driver-route/start')else'transport.deliveries.execute'if path.endswith('/driver-route')or'/driver-deliveries/'in path else'operations.routes.read'if m=='GET'else'operations.routes.archive'if path.endswith('/archive')else'operations.routes.create'if m=='POST'and'/stops/'not in path and not path.endswith('/transitions')else'operations.routes.assign'if m=='PUT'else'operations.routes.transition'if path.endswith('/transitions')else'operations.routes.stop.complete'
  with db_connection(tenant_id=tenant,correlation_id=cid,operation=op) as c:
   a=resolve_auth(e,c,verified_claims=claims)
   c.execute("SELECT set_config('app.current_user_id',%s,true)",(str(a.user_id),))
   company=(e.get('pathParameters') or {}).get('company_id')
   binding=operational_context(c,a.user_id,tenant,company,cid)
   repo=RoutesRepository(c) if binding is None else DynamoRoutesRepository(binding[0])
   status,body=_request(e,repo,parse_body if binding is None else parse_body_exact)
  return api_response(status,body) if binding is None else standard_response(status,body)
 except (PermissionError,StorageConflict,StorageNotActive) as x:return standard_error(x,cid)
 except HttpError as x:return api_response(x.status,{'error':{'code':x.code,'message':x.message},'correlation_id':cid})
 except (ValueError,TypeError):return api_response(400,{'error':{'code':'invalid_request','message':'Invalid route request'},'correlation_id':cid})
 except Exception as x:
  logger.exception('Route request failed correlation_id=%s',cid)
  status,code=_failure(x);return api_response(status,{'error':{'code':code,'message':'Route request failed'},'correlation_id':cid})
