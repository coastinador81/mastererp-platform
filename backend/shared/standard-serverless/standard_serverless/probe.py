"""IAM-invoke-only, metadata-only acceptance checks for a configured data plane.

HTTP proxy events never enter this branch. The company target must already be
registered by deployment. The only transaction is a runtime ConditionCheck.
"""
import json
import locale
import os
from uuid import UUID

import boto3
from botocore.config import Config
from botocore.exceptions import ClientError


def storage_probe(event, context):
    if not isinstance(event, dict) or event.get('action') != 'standard.storage.probe':
        return None
    if set(event) != {'action', 'company_id'}:
        return {'status': 'REJECTED', 'code': 'direct_iam_invocation_required'}
    try:
        company = str(UUID(str(event['company_id'])))
        arn = str(context.invoked_function_arn)
        parts = arn.split(':')
        if (len(parts) < 7 or parts[2] != 'lambda' or parts[3] != os.environ.get('AWS_REGION')
                or parts[4] != os.environ.get('STANDARD_AWS_ACCOUNT_ID')):
            raise ValueError('Runtime identity differs')
        targets = json.loads(os.environ['STANDARD_OPERATIONAL_TARGETS'])
        target = targets[company]
        tenant = str(UUID(target['tenant_id']))
        table_arn = target['table_arn']
        prefix = f'arn:{parts[1]}:dynamodb:{parts[3]}:{parts[4]}:table/'
        if not table_arn.startswith(prefix) or '/' in table_arn[len(prefix):]:
            raise ValueError('Invalid target table')
        table = table_arn[len(prefix):]
        key = {'PK': {'S': f'TENANT#{tenant}#COMPANY#{company}'}, 'SK': {'S': 'RUNTIME#STATE'}}
        client = boto3.client('dynamodb', region_name=parts[3], config=Config(
            connect_timeout=2, read_timeout=3, retries={'max_attempts': 0}))
        runtime = client.get_item(TableName=table, Key=key, ConsistentRead=True).get('Item', {})
        if (runtime.get('status', {}).get('S') not in ('FROZEN', 'ACTIVE')
                or runtime.get('resource_set_id', {}).get('S') != target['resource_set_id']
                or runtime.get('binding_version', {}).get('N') != str(target['binding_version'])
                or runtime.get('storage_protocol', {}).get('S') != 'standard-journal-v1'
                or os.environ.get('STANDARD_STORAGE_PROTOCOL') != 'standard-journal-v1'):
            raise ValueError('Runtime has not been staged at the reviewed version')
        client.transact_write_items(TransactItems=[{'ConditionCheck': {
            'TableName': table, 'Key': key,
            'ConditionExpression': '#status=:status AND binding_version=:version AND resource_set_id=:resource',
            'ExpressionAttributeNames': {'#status': 'status'},
            'ExpressionAttributeValues': {':status': runtime['status'], ':version': runtime['binding_version'],
                                          ':resource': runtime['resource_set_id']}}}])
        client.query(TableName=table, ConsistentRead=True, Limit=1,
                     KeyConditionExpression='PK=:pk', ProjectionExpression='PK,SK',
                     ExpressionAttributeValues={':pk': key['PK']})
        denied = False
        try:
            client.get_item(TableName=table, ConsistentRead=True, Key={
                'PK': {'S': 'TENANT#00000000-0000-4000-8000-000000000000#COMPANY#00000000-0000-4000-8000-000000000000'},
                'SK': {'S': 'RUNTIME#STATE'}})
        except ClientError as error:
            denied = error.response.get('Error', {}).get('Code') in ('AccessDeniedException', 'AccessDenied')
        collation = os.environ.get('STANDARD_SOURCE_COLLATION')
        locale_ok = parts[6] == 'mastererp-dev-nexus-authority'
        if collation:
            previous = locale.setlocale(locale.LC_COLLATE)
            try:
                locale.setlocale(locale.LC_COLLATE, collation)
                locale_ok = True
            except locale.Error:
                locale_ok = False
            finally:
                locale.setlocale(locale.LC_COLLATE, previous)
        return {'status': 'PASSED' if denied and locale_ok else 'FAILED', 'read_only': True,
                'function': parts[6], 'company_id': company, 'table_arn': table_arn,
                'resource_set_id': target['resource_set_id'], 'binding_version': target['binding_version'],
                'runtime_status': runtime['status']['S'], 'get_and_condition_check': True,
                'other_partition_denied': denied, 'source_collation_available': locale_ok}
    except Exception:
        # No exception text: SDK errors may contain request details.
        return {'status': 'FAILED', 'read_only': True, 'code': 'storage_or_runtime_acceptance_failed'}
