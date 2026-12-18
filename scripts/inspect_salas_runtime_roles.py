"""Invoke metadata-only checks through each real Lambda role; never activates traffic."""
import argparse
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path

from inspect_salas_cutover import ACCOUNT, REGION, COMPANY, FUNCTIONS


def inspect(session, plan):
    if session.client('sts').get_caller_identity()['Account'] != ACCOUNT:
        raise ValueError('Wrong AWS account')
    expected = {}
    for stack in plan['stacks']:
        for logical, config in json.loads((Path(stack['folder']) / 'functions.json').read_text()).items():
            expected[config['function_name']] = config['code_sha256']
    client = session.client('lambda')
    results = []
    for suffix in FUNCTIONS:
        name = 'mastererp-dev-' + suffix
        config = client.get_function_configuration(FunctionName=name)
        if config.get('LastUpdateStatus') != 'Successful' or config['CodeSha256'] != expected.get(name):
            raise ValueError(name + ': published code differs from the reviewed target plan')
        response = client.invoke(FunctionName=name, InvocationType='RequestResponse',
            Payload=json.dumps({'action': 'standard.storage.probe', 'company_id': COMPANY}).encode())
        result = json.loads(response['Payload'].read())
        if (response.get('FunctionError') or not isinstance(result, dict) or result.get('read_only') is not True
                or result.get('function') != name or result.get('company_id') != COMPANY
                or any(result.get(field) != plan['target'][field]
                       for field in ('table_arn', 'resource_set_id', 'binding_version'))):
            result = {'status': 'FAILED', 'code': 'probe_unavailable'}
        results.append({'function': name, 'code_sha256': config['CodeSha256'], 'result': result})
        print(name, result['status'], flush=True)
    access = all(row['result'].get('get_and_condition_check') is True
                 and row['result'].get('source_collation_available') is True for row in results)
    isolation = all(row['result'].get('other_partition_denied') is True for row in results)
    return {'schema_version': 'salas-runtime-role-checks-v1', 'read_only': True,
            'account_id': ACCOUNT, 'region': REGION, 'company_id': COMPANY,
            'checked_at': datetime.now(timezone.utc).isoformat(), 'functions': results,
            'ACCESS': 'PASSED' if access else 'FAILED', 'ISOLATION': 'PASSED' if isolation else 'FAILED',
            'runtime_activation': False}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--profile', default='andrea_madriz_mastererp')
    parser.add_argument('--plan', required=True, type=Path)
    parser.add_argument('--output', required=True, type=Path)
    args = parser.parse_args()
    plan = json.loads(args.plan.read_text())
    if plan.get('schema_version') != 'salas-operational-target-plan-v1':
        raise ValueError('Reviewed operational target plan required')
    import boto3
    result = inspect(boto3.Session(profile_name=args.profile, region_name=REGION), plan)
    args.output.mkdir(mode=0o700, parents=True, exist_ok=False)
    blob = json.dumps(result, sort_keys=True, indent=2).encode()
    (args.output / 'checks.json').write_bytes(blob)
    receipt_ref = str((args.output / 'checks.json').resolve())
    digest = hashlib.sha256(blob).hexdigest()
    for kind in ('ACCESS', 'ISOLATION'):
        (args.output / (kind + '.json')).write_text(json.dumps({
            'status': result[kind], 'sha256': digest, 'receipt_ref': receipt_ref}, indent=2))
    if any(result[kind] != 'PASSED' for kind in ('ACCESS', 'ISOLATION')):
        raise SystemExit('Runtime checks failed; no activation or passing receipts were fabricated')


if __name__ == '__main__':
    main()
