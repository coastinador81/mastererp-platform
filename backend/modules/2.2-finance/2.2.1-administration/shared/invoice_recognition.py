"""Signed, checksum-bound S3 job requests. Does not contact S3 or Textract from VPC."""
import base64
import hashlib
import json
from uuid import uuid4


def authorize_job(s3,bucket,tenant,company,order,actor,object_name=None,job_id=None):
    job_id = job_id or str(uuid4())
    scope = f'tenants/{tenant}/companies/{company}/orders/{order}/{job_id}.json'
    result_key = 'invoice-recognition/results/'+scope
    data = {'job_id':job_id,'result_url':s3.generate_presigned_url('get_object',Params={
        'Bucket':bucket,'Key':result_key,'ResponseCacheControl':'no-store'},ExpiresIn=120),'expires_in':120}
    if object_name is not None:
        payload = json.dumps({'job_id':job_id,'tenant_id':tenant,'company_id':company,'order_id':order,
                              'actor_id':str(actor),'object':object_name},sort_keys=True,separators=(',',':'))
        raw = payload.encode()
        checksum = base64.b64encode(hashlib.sha256(raw).digest()).decode()
        data.update(request_body=payload,request_headers={'Content-Type':'application/json','x-amz-checksum-sha256':checksum,
                    'x-amz-server-side-encryption':'AES256','If-None-Match':'*'},request_url=s3.generate_presigned_url('put_object',Params={
            'Bucket':bucket,'Key':'invoice-recognition/requests/'+scope,'ContentLength':len(raw),'ContentType':'application/json',
            'ChecksumSHA256':checksum,'ServerSideEncryption':'AES256','IfNoneMatch':'*'},ExpiresIn=300))
    return data
