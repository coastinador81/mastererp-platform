#!/usr/bin/env python3
"""Read-only Salas cutover inventory. Never activates bindings or changes AWS."""
import argparse
import json
from decimal import Decimal
from pathlib import Path


ACCOUNT = '277352717693'
REGION = 'us-west-1'
TENANT = '672a0493-5912-4a0d-8059-476f3289d631'
COMPANY = '8eea4288-9bfb-4968-87a4-b04ccc4203c4'
TABLE = 'mastererp-dev-salascorreia-staging-20261216-operations'
PARTITION = f'TENANT#{TENANT}#COMPANY#{COMPANY}'
FUNCTIONS = ('ecommerce', 'orders', 'inventory', 'nodes', 'preparation',
             'products', 'categories', 'attributes', 'brands', 'nexus-authority',
             'routes', 'drivers', 'delivery-methods')


def normalize(value):
    """DynamoDB numeric strings may differ while representing the same number."""
    if isinstance(value, dict):
        if set(value) == {'N'}:
            return {'N': Decimal(value['N'])}
        return {key: normalize(item) for key, item in value.items()}
    if isinstance(value, list):
        return [normalize(item) for item in value]
    return value


def inspect(session, snapshot):
    if session.client('sts').get_caller_identity()['Account'] != ACCOUNT:
        raise ValueError('Wrong AWS account')
    response = session.client('lambda').invoke(
        FunctionName='mastererp-dev-database-migrator', InvocationType='RequestResponse',
        Payload=json.dumps({'action': 'inspect_storefront_runtime_context',
                            'domain': 'salascorreia.pt', 'expected_tenant_id': TENANT}).encode())
    context = json.loads(response['Payload'].read())
    if response.get('FunctionError') or context.get('status') != 'succeeded':
        raise ValueError('Runtime context inspection failed')
    if (context.get('read_only') is not True or context.get('tenant_id') != TENANT
            or context.get('company_id') != COMPANY):
        raise ValueError('Runtime context scope mismatch')
    ddb = session.client('dynamodb')
    rows = {}
    request = {'TableName': TABLE, 'ConsistentRead': True,
               'KeyConditionExpression': '#pk = :pk',
               'ExpressionAttributeNames': {'#pk': 'PK'},
               'ExpressionAttributeValues': {':pk': {'S': PARTITION}}}
    while True:
        page = ddb.query(**request)
        for row in page.get('Items', []):
            rows[row['SK']['S']] = row
        if not page.get('LastEvaluatedKey'):
            break
        request['ExclusiveStartKey'] = page['LastEvaluatedKey']
    marker = rows.get('MIGRATION#MANIFEST', {})
    runtime = rows.get('RUNTIME#STATE', {})
    blockers = []
    bindings = context.get('bindings', [])
    binding = bindings[0] if len(bindings) == 1 else None
    if not binding:
        blockers.append('Exactly one canonical binding is required')
    elif any(binding.get(key) != 'ACTIVE' for key in
             ('binding_status', 'resource_status', 'installation_status')):
        blockers.append('Canonical binding, resource and installation must be ACTIVE')
    if binding and (binding.get('profile') != 'STANDARD_SERVERLESS'
                    or binding.get('environment') != 'DEV' or binding.get('region') != REGION):
        blockers.append('Canonical profile, environment or region differs from the target')
    if marker.get('status', {}).get('S') != 'VERIFIED':
        blockers.append('Snapshot manifest is not VERIFIED')
    if (not binding or runtime.get('status', {}).get('S') != 'ACTIVE'
            or runtime.get('resource_set_id', {}).get('S') != binding.get('resource_set_id')
            or runtime.get('binding_version', {}).get('N') != str(binding.get('binding_version'))):
        blockers.append('DynamoDB runtime does not match an active canonical binding')
    comparison = None
    if snapshot:
        expected = {}
        for line in snapshot.read_text().splitlines():
            row = json.loads(line)['Item']
            key = row['SK']['S']
            if row['PK']['S'] != PARTITION or key in expected:
                raise ValueError('Snapshot contains another scope or duplicate key')
            expected[key] = row
        if not expected:
            raise ValueError('Snapshot is empty')
        actual = {key: row for key, row in rows.items() if key.startswith('SNAPSHOT#')}
        comparison = {'expected': len(expected), 'actual': len(actual),
                      'missing': len(expected.keys() - actual.keys()),
                      'extra': len(actual.keys() - expected.keys()),
                      'different': sum(normalize(expected[key]) != normalize(actual[key])
                                       for key in expected.keys() & actual.keys())}
        if any(comparison[key] for key in ('missing', 'extra', 'different')):
            blockers.append('Stored rows differ from the supplied snapshot')
    else:
        blockers.append('Snapshot row comparison was not requested')
    functions, stripe_modes = [], {}
    client = session.client('lambda')
    for name in FUNCTIONS:
        config = client.get_function_configuration(FunctionName=f'mastererp-dev-{name}')
        env = config.get('Environment', {}).get('Variables', {})
        if name in ('ecommerce', 'nexus-authority'):
            stripe_modes[name] = env.get('NEXUS_STRIPE_MODE', 'test')
        try:
            target = json.loads(env.get('STANDARD_OPERATIONAL_TARGETS', '{}')).get(COMPANY)
        except (ValueError, AttributeError):
            target = None
        expected_target = None if not binding else {
            'tenant_id': TENANT, 'resource_set_id': binding.get('resource_set_id'),
            'resource_ref': binding.get('resource_ref'),
            'binding_version': binding.get('binding_version'),
            'table_arn': f'arn:aws:dynamodb:{REGION}:{ACCOUNT}:table/{TABLE}'}
        matches = (expected_target is not None and target == expected_target
                   and env.get('STANDARD_AWS_ACCOUNT_ID') == ACCOUNT
                   and env.get('STANDARD_ENVIRONMENT') == 'DEV'
                   and (name == 'nexus-authority'
                        or env.get('STANDARD_SOURCE_COLLATION') == context.get('database_collation'))
                   and config.get('State') == 'Active'
                   and config.get('LastUpdateStatus') == 'Successful')
        functions.append({'function': config['FunctionName'], 'code_sha256': config['CodeSha256'],
                          'revision_id': config['RevisionId'], 'target_matches': matches})
        if not matches:
            blockers.append(f'{name} deployment configuration is incomplete')
        if env.get('STANDARD_STORAGE_PROTOCOL') != 'standard-journal-v1':
            blockers.append(f'{name} journal protocol is not configured')
    connector = client.get_function_configuration(FunctionName='mastererp-dev-nexus')
    stripe_modes['nexus'] = connector.get('Environment', {}).get('Variables', {}).get('NEXUS_STRIPE_MODE', 'test')
    if len(set(stripe_modes.values())) != 1 or next(iter(stripe_modes.values())) not in ('test', 'live'):
        blockers.append('Ecommerce, NEXUS connector and authority Stripe modes differ or are invalid')
    return {'read_only': True, 'domain': 'salascorreia.pt', 'context': context,
            'stored_rows': sum(key.startswith('SNAPSHOT#') for key in rows),
            'snapshot_status': marker.get('status', {}).get('S'),
            'snapshot_comparison': comparison, 'functions': functions,
            'stripe_modes': stripe_modes,
            'configuration_blockers': blockers,
            'cutover_certified': False,
            'remaining_acceptance': ['Lambda locale availability and ordering parity',
                'Real-role DynamoDB connectivity', 'Remaining operational flow compatibility',
                'Final write freeze and source reconciliation',
                'Backup restore and rollback after writes', 'Authenticated end-to-end acceptance']}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--profile', required=True)
    parser.add_argument('--snapshot-staging', type=Path)
    args = parser.parse_args()
    import boto3
    report = inspect(boto3.Session(profile_name=args.profile, region_name=REGION), args.snapshot_staging)
    print(json.dumps(report, indent=2))


if __name__ == '__main__':
    main()
