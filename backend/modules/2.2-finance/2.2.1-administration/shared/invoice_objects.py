"""Order invoice objects in private S3; existing read-only authorization, no SQL changes."""
import base64
import json
import logging
import os
import re
import unicodedata
from urllib.parse import quote
from uuid import uuid4

import boto3
from botocore.config import Config
from parties import response, uid
from tenant_security.identity_access import authenticated_identity, application_connection, _set_actor, AccessError
from tenant_security.foundation_access import audit_result

LOG = logging.getLogger(__name__)
LOG.setLevel(logging.INFO)
ROUTE = re.compile(r'/v1/administration/compras/ordenes/([0-9a-fA-F-]{36})/archivos-factura(?:/(subida|descarga|reconocimiento|cierre|retirada))?')
OBJECT = re.compile(r'[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}_[A-Za-z0-9._-]{1,120}')


def handle(event, context):
    correlation = str(uuid4())
    actor = tenant = company = None
    operation = 'administration.purchase.invoice_object.read'
    try:
        issuer, subject = authenticated_identity(event, os.environ.get('REQUIRED_API_SCOPE', 'mastererp-dev/identity.spaces.read'))
        match = ROUTE.fullmatch(event.get('rawPath', ''))
        method = event.get('requestContext', {}).get('http', {}).get('method')
        if not match or method not in (('GET','POST') if match[2]=='reconocimiento' else ('POST',) if match[2] in ('subida','cierre','retirada') else ('GET',)):
            return response(404, {'error': 'route_not_found', 'correlation_id': correlation})
        order = uid(match[1])
        headers = {k.lower(): v for k, v in (event.get('headers') or {}).items()}
        tenant = uid(headers.get('x-mastererp-tenant-id'))
        query = event.get('queryStringParameters') or {}
        upload = match[2] == 'subida'
        recognition = match[2] == 'reconocimiento'
        close = match[2] == 'cierre'
        retire = match[2] == 'retirada'
        start_recognition = recognition and method == 'POST'
        close_receipt = close and method == 'POST'
        retire_object = retire and method == 'POST'
        body = {}
        if upload or start_recognition or close_receipt or retire_object:
            operation = ('administration.purchase.invoice_object.retire' if retire_object else
                         'administration.purchase.invoice_object.close' if close_receipt else
                         'administration.purchase.invoice_object.recognize' if start_recognition else
                         'administration.purchase.invoice_object.upload')
            raw = event.get('body') or '{}'
            if event.get('isBase64Encoded'):
                raw = base64.b64decode(raw, validate=True).decode('utf-8')
            if len(raw) > 2048 or query:
                raise ValueError()
            body = json.loads(raw)
            expected_body = ({'company_id','object'} if start_recognition or retire_object else
                             {'company_id','result','version','invoice_validated'} if close_receipt else
                             {'company_id','filename','content_type','size','sha256'})
            if not isinstance(body, dict) or set(body) != expected_body:
                raise ValueError()
            company = uid(body['company_id'])
            if start_recognition and not OBJECT.fullmatch(body.get('object','')):
                raise ValueError()
            if retire_object and not OBJECT.fullmatch(body.get('object','')):
                raise ValueError()
            if close_receipt and (body.get('result') not in ('completada','incompleta') or
                                  type(body.get('version')) is not int or
                                  not 1 <= body['version'] < 9223372036854775807 or
                                  type(body.get('invoice_validated')) is not bool or
                                  (body.get('result') == 'completada' and body.get('invoice_validated') is not True)):
                raise ValueError()
        if upload:
            if type(body['size']) is not int or not 1 <= body['size'] <= 10485760:
                raise ValueError()
            if body['content_type'] not in ('application/pdf','image/png','image/jpeg'):
                raise ValueError()
            if not isinstance(body['filename'],str) or not 1 <= len(body['filename']) <= 180 or re.search(r'[\x00-\x1f\x7f/\\]',body['filename']):
                raise ValueError()
            checksum = base64.b64encode(bytes.fromhex(body['sha256'])).decode('ascii')
            if not re.fullmatch('[0-9a-f]{64}',body['sha256']):
                raise ValueError()
        elif not start_recognition and not close_receipt and not retire_object:
            allowed = {'company_id','job_id'} if recognition else {'company_id','object'} if match[2] == 'descarga' else {'company_id','continuation'}
            if set(query)-allowed:
                raise ValueError()
            company = uid(query.get('company_id'))
            if recognition:
                uid(query.get('job_id'))
            if match[2] == 'descarga' and not OBJECT.fullmatch(query.get('object','')):
                raise ValueError()
            if len(query.get('continuation','')) > 4096:
                raise ValueError()
        # Reuse the existing application secret, issuer+sub mapping, module guard,
        # active membership and PostgreSQL permissions. This authorization check is read-only;
        # the close path opens a separate write transaction below.
        with application_connection() as conn:
            actor = _set_actor(conn, issuer, subject)
            conn.run("SELECT set_config('app.current_tenant_id',:tenant,true), set_config('app.current_company_id',:company,true), "
                     "set_config('app.current_branch_id','',true), set_config('app.current_operation',:operation,true), "
                     "set_config('app.correlation_id',:correlation,true)",tenant=tenant,company=company,operation=operation,correlation=correlation)
            conn.run("SELECT administracion.purchase_read(:company,'orden_compra',:id,1,NULL)",company=company,id=order)
            scope = conn.run("SELECT sucursal_id FROM administracion.documentos WHERE tenant_id=:tenant AND empresa_id=:company AND id=:id AND clase='orden_compra'",tenant=tenant,company=company,id=order)
            if not scope:
                raise AccessError(403,'order_scope_denied')
            if close_receipt:
                authorized = conn.run("SELECT plataforma.has_current_tenant_capability('erp.catalog','catalog.inventory.write',:company,:branch)",company=company,branch=scope[0][0])[0][0] is True
            elif upload or retire_object:
                finance_write = conn.run("SELECT plataforma.has_current_tenant_capability('erp.finance','administration.purchases.write',:company,:branch)",company=company,branch=scope[0][0])[0][0] is True
                inventory_write = conn.run("SELECT plataforma.has_current_tenant_capability('erp.catalog','catalog.inventory.write',:company,:branch)",company=company,branch=scope[0][0])[0][0] is True
                authorized = finance_write or inventory_write
            elif start_recognition:
                authorized = conn.run("SELECT plataforma.has_current_tenant_capability('erp.finance','administration.purchases.write',:company,:branch)",company=company,branch=scope[0][0])[0][0] is True
            else:
                authorized = conn.run("SELECT plataforma.has_current_tenant_capability('erp.finance','administration.purchases.read',:company,:branch)",company=company,branch=scope[0][0])[0][0] is True
            if not authorized:
                raise AccessError(403,'access_denied')
        bucket = os.environ.get('INVOICE_FILES_BUCKET')
        if not bucket and not close_receipt:
            raise AccessError(503,'invoice_storage_not_configured')
        region = os.environ.get('AWS_REGION','us-west-1')
        s3 = boto3.client('s3',region_name=region,endpoint_url=f'https://s3.{region}.amazonaws.com',config=Config(signature_version='s3v4',s3={'addressing_style':'virtual'}))
        prefix = f'tenants/{tenant}/companies/{company}/purchase-invoices/orders/{order}/'
        if close_receipt:
            with application_connection(write=True) as conn:
                actor = _set_actor(conn, issuer, subject)
                conn.run("SELECT set_config('app.current_tenant_id',:tenant,true), set_config('app.current_company_id',:company,true), "
                         "set_config('app.current_branch_id','',true), set_config('app.current_operation',:operation,true), "
                         "set_config('app.correlation_id',:correlation,true)",tenant=tenant,company=company,
                         operation='operations.inventory.receipts.count.close',correlation=correlation)
                data = conn.run("SELECT operaciones.recepcion_conteo_cerrar(:company,:order,:version,:result,:invoice_validated)",
                                company=company,order=order,version=body['version'],result=body['result'],
                                invoice_validated=body['invoice_validated'])[0][0]
        elif retire_object:
            # Sign the browser's DELETE: this Lambda runs in private subnets without
            # an S3 endpoint. The versioned bucket retains the previous object version.
            delete_url = s3.generate_presigned_url('delete_object',
                Params={'Bucket':bucket,'Key':prefix+body['object']},ExpiresIn=120)
            data = {'object':body['object'],'delete_url':delete_url,'method':'DELETE','expires_in':120}
        elif recognition:
            if os.environ.get('INVOICE_RECOGNITION_ENABLED')!='true':
                raise AccessError(503,'recognition_not_configured')
            from invoice_recognition import authorize_job
            data = authorize_job(s3,bucket,tenant,company,order,actor,
                                 object_name=body['object'] if start_recognition else None,
                                 job_id=None if start_recognition else uid(query['job_id']))
        elif upload:
            filename = re.sub('[^A-Za-z0-9._-]','_',unicodedata.normalize('NFKD',body['filename']).encode('ascii','ignore').decode())[:110].strip('._') or 'factura'
            filename += {'application/pdf':'.pdf','image/png':'.png','image/jpeg':'.jpg'}[body['content_type']] if '.' not in filename else ''
            name = str(uuid4())+'_'+filename
            params = {'Bucket':bucket,'Key':prefix+name,'ContentType':body['content_type'],'ContentLength':body['size'],
                      'ChecksumSHA256':checksum,'ServerSideEncryption':'AES256','IfNoneMatch':'*'}
            url = s3.generate_presigned_url('put_object',Params=params,ExpiresIn=300)
            data = {'object':name,'upload_url':url,'method':'PUT','expires_in':300,'headers':{
                'Content-Type':body['content_type'],'x-amz-checksum-sha256':checksum,
                'x-amz-server-side-encryption':'AES256','If-None-Match':'*'}}
        elif match[2] == 'descarga':
            name = query['object']
            data = {'download_url':s3.generate_presigned_url('get_object',Params={'Bucket':bucket,'Key':prefix+name,
                'ResponseContentDisposition':"attachment; filename*=UTF-8''"+quote(name[37:],safe='')},ExpiresIn=120),'expires_in':120}
        else:
            params = {'Bucket':bucket,'Prefix':prefix,'MaxKeys':50}
            if query.get('continuation'):
                params['ContinuationToken'] = query['continuation']
            data = {'listing_url':s3.generate_presigned_url('list_objects_v2',Params=params,ExpiresIn=120),
                    'prefix':prefix,'expires_in':120}
        audit_result(LOG,actor_id=actor,tenant_id=tenant,company_id=company,operation=operation,result='succeeded',correlation_id=correlation)
        result = response(200,{'data':data,'correlation_id':correlation})
        result['headers']['Cache-Control'] = 'no-store'
        return result
    except AccessError as error:
        status, code = error.status, error.code
    except (ValueError,TypeError,KeyError,UnicodeError,AttributeError):
        status, code = 400,'invalid_request'
    except Exception as error:
        detail = error.args[0] if error.args and isinstance(error.args[0],dict) else {}
        status, code = {'42501':(403,'access_denied'),'P0002':(404,'not_found'),'22023':(400,'invalid_request'),
                        '23514':(409,'invalid_state'),'40001':(409,'stale_version')}.get(detail.get('C'),(503,'service_unavailable'))
    audit_result(LOG,actor_id=actor,tenant_id=tenant,company_id=company,operation=operation,
                 result='denied' if status in (401,403) else 'failed',correlation_id=correlation)
    return response(status,{'error':code,'correlation_id':correlation})
