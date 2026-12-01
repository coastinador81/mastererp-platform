"""S3-triggered expense recognition. No SQL, fiscal actions or content logging."""
import json
import logging
import math
import os
import re
from urllib.parse import unquote_plus

import boto3
from botocore.config import Config
from botocore.exceptions import ClientError

LOG = logging.getLogger(__name__)
LOG.setLevel(logging.INFO)
UUID = r'[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}'
JOB = re.compile(r'invoice-recognition/requests/tenants/('+UUID+r')/companies/('+UUID+r')/orders/('+UUID+r')/('+UUID+r')[.]json')
NAME = re.compile(UUID+r'_[A-Za-z0-9._-]{1,120}')
def normalized(text):
    import unicodedata
    return re.sub(r'[^a-z0-9]+',' ',unicodedata.normalize('NFKD',text.lower()).encode('ascii','ignore').decode()).strip()


FIELDS = {
 'supplier':('proveedor','nombre del proveedor','razon social del proveedor','emisor','vendor','supplier'),
 'supplier_tax_id':('rif proveedor','rif del proveedor','rif emisor','nif proveedor','supplier tax id'),
 'supplier_address':('direccion proveedor','direccion del proveedor','direccion emisor','supplier address'),
 'invoice_number':('factura','n factura','no factura','nro factura','numero de factura','numero factura','invoice number','invoice no'),
 'invoice_date':('fecha','fecha emision','fecha de emision','fecha factura','invoice date'),
 'due_date':('vencimiento','fecha de vencimiento','due date'),
 'currency':('moneda','currency'), 'subtotal':('subtotal','sub total'),
 'tax':('iva','impuesto','impuestos','total impuestos','tax'),
 'total':('total','total a pagar','monto total','grand total'),
 'amount_due':('saldo pendiente','importe pendiente','amount due'), 'discount':('descuento','discount')}
LINES = {'description':('descripcion','producto','detalle','concepto','item','description'),
 'quantity':('cantidad','cant','qty','quantity'), 'unit_price':('precio','precio unitario','p unit','unit price'),
 'total':('total','importe','monto','amount')}


def normalize(response):
    blocks = {b['Id']:b for b in response.get('Blocks',[]) if 'Id' in b}
    def children(block,kind='CHILD'):
        return [blocks[i] for rel in block.get('Relationships',[]) if rel.get('Type')==kind for i in rel.get('Ids',[]) if i in blocks]
    def text(block):
        return ' '.join(str(word.get('Text','')) for word in children(block) if word.get('BlockType')=='WORD').strip()
    def confidence(block):
        values = [word['Confidence'] for word in children(block) if isinstance(word.get('Confidence'),(int,float)) and math.isfinite(word['Confidence'])]
        return round(min(values),2) if values else None
    fields,lines = {},[]
    # Product table headings must not become summary values (e.g. line Total).
    item_words = set()
    for table in (b for b in blocks.values() if b.get('BlockType')=='TABLE'):
        cells = [c for c in children(table) if c.get('BlockType')=='CELL']
        headers = {normalized(text(c)) for c in cells if c.get('RowIndex',0)<=3}
        if any(value in LINES['description'] for value in headers) and any(value in LINES['quantity'] for value in headers):
            item_words.update(word['Id'] for cell in cells for word in children(cell) if 'Id' in word)
    for block in blocks.values():
        if block.get('BlockType')!='KEY_VALUE_SET' or 'KEY' not in block.get('EntityTypes',[]):continue
        if any(word.get('Id') in item_words for word in children(block)):continue
        label = text(block)
        name = next((name for name,aliases in FIELDS.items() if normalized(label) in aliases),None)
        if not name:continue
        values = children(block,'VALUE')
        if not values:continue
        value = ' '.join(text(v) for v in values).strip()
        scores = [confidence(v) for v in values if confidence(v) is not None]
        candidate = {'value':value[:2000],'confidence':min(scores) if scores else None,'label':label[:200]}
        if name not in fields:fields[name]=candidate
        elif fields[name].get('ambiguous') or fields[name]['value']!=candidate['value']:
            alternatives = fields[name].get('alternatives',[fields[name]])
            if candidate['value'] not in [v['value'] for v in alternatives]:alternatives=(alternatives+[candidate])[:10]
            fields[name]={'value':'','confidence':None,'ambiguous':True,'alternatives':alternatives}
        elif (candidate['confidence'] or 0)>(fields[name]['confidence'] or 0):fields[name]=candidate
    for table in (b for b in blocks.values() if b.get('BlockType')=='TABLE'):
        rows = {}
        for cell in children(table):
            if cell.get('BlockType')=='CELL':rows.setdefault(cell.get('RowIndex',0),{})[cell.get('ColumnIndex',0)] = cell
        columns,header = {},None
        for index,cells in sorted(rows.items())[:3]:
            columns = {col:next((key for key,aliases in LINES.items() if normalized(text(cell)) in aliases),None) for col,cell in cells.items()}
            columns = {col:key for col,key in columns.items() if key}
            if len(set(columns.values()))>=2 and 'description' in columns.values():header=index;break
        if header is None:continue
        for index,cells in sorted(rows.items()):
            if index<=header:continue
            line = {key:{'value':text(cells[col])[:2000],'confidence':confidence(cells[col])} for col,key in columns.items() if col in cells}
            if any(value['value'] for value in line.values()):lines.append(line)
    return [{'fields':fields,'lines':lines[:200],'truncated':len(lines)>200}]


def process(record,s3,textract,bucket):
    if record.get('eventSource')!='aws:s3' or not record.get('eventName','').startswith('ObjectCreated:'):
        raise ValueError('Invalid event source')
    source = record['s3']
    if source['bucket']['name']!=bucket:raise ValueError('Invalid bucket')
    key = unquote_plus(source['object']['key'])
    match = JOB.fullmatch(key)
    if not match:raise ValueError('Invalid job key')
    tenant,company,order,job = match.groups()
    result_key = f'invoice-recognition/results/tenants/{tenant}/companies/{company}/orders/{order}/{job}.json'
    # At-least-once S3 notifications must not repeat completed work sequentially.
    try:
        s3.head_object(Bucket=bucket,Key=result_key)
        return {'job_id':job,'status':'already_processed'}
    except ClientError as error:
        if error.response.get('Error',{}).get('Code') not in ('403','404','NoSuchKey'):raise
    result = {'job_id':job,'status':'failed','provider':'amazon_textract','requires_review':True,'documents':[]}
    try:
        version = source['object'].get('versionId')
        if not version or version=='null':raise ValueError('Versioned request required')
        obj = s3.get_object(Bucket=bucket,Key=key,VersionId=version)
        try:
            raw = obj['Body'].read(8193)
        finally:obj['Body'].close()
        if len(raw)>8192:raise ValueError('Oversized request')
        request = json.loads(raw)
        expected = {'job_id','tenant_id','company_id','order_id','actor_id','object'}
        if set(request)!=expected or (request['job_id'],request['tenant_id'],request['company_id'],request['order_id'])!=(job,tenant,company,order):
            raise ValueError('Request scope mismatch')
        if not NAME.fullmatch(request['object']) or not re.fullmatch(UUID,request['actor_id']):raise ValueError('Invalid request')
        invoice_key = f'tenants/{tenant}/companies/{company}/purchase-invoices/orders/{order}/'+request['object']
        head = s3.head_object(Bucket=bucket,Key=invoice_key)
        if not 1<=head['ContentLength']<=10485760 or head.get('ContentType') not in ('application/pdf','image/png','image/jpeg'):
            raise ValueError('Unsupported document')
        invoice_version = head.get('VersionId')
        if not invoice_version or invoice_version=='null':raise ValueError('Versioned invoice required')
        response = textract.analyze_document(FeatureTypes=['FORMS','TABLES'],Document={'S3Object':{'Bucket':bucket,'Name':invoice_key,'Version':invoice_version}})
        result.update(status='succeeded',documents=normalize(response),source_version=invoice_version,
                      pages=response.get('DocumentMetadata',{}).get('Pages'),model_version=response.get('AnalyzeDocumentModelVersion'),method='forms_tables')
    except ClientError as error:
        code = error.response.get('Error',{}).get('Code','unknown')
        result['error'] = {'UnsupportedDocumentException':'unsupported_document','DocumentTooLargeException':'document_too_large',
            'BadDocumentException':'unreadable_document','InvalidS3ObjectException':'source_unavailable',
            'AccessDeniedException':'service_access_denied','ProvisionedThroughputExceededException':'service_busy',
            'ThrottlingException':'service_busy'}.get(code,'recognition_failed')
        LOG.info(json.dumps({'job_id':job,'result':'failed','error_type':code}))
    except (ValueError,TypeError,KeyError,UnicodeError):
        result['error'] = 'invalid_document_or_request'
    try:
        s3.put_object(Bucket=bucket,Key=result_key,Body=json.dumps(result,allow_nan=False).encode(),ContentType='application/json',
                      CacheControl='no-store',ServerSideEncryption='AES256',IfNoneMatch='*')
    except ClientError as error:
        if error.response.get('Error',{}).get('Code') not in ('PreconditionFailed','412'):raise
    LOG.info(json.dumps({'job_id':job,'tenant':tenant,'company':company,'result':result['status']}))
    return {'job_id':job,'status':result['status']}


def lambda_handler(event,context):
    records = event.get('Records')
    if not isinstance(records,list) or not 1<=len(records)<=10:raise ValueError('S3 event required')
    region = os.environ['AWS_REGION']
    cfg = Config(connect_timeout=3,read_timeout=40,retries={'max_attempts':2,'mode':'standard'})
    s3,textract = boto3.client('s3',config=cfg),boto3.client('textract',region_name=region,config=cfg)
    return {'jobs':[process(record,s3,textract,os.environ['INVOICE_FILES_BUCKET']) for record in records]}
