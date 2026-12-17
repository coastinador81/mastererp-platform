#!/usr/bin/env python3
"""Run preparation transactions against disposable, loopback-only DynamoDB Local."""
import json
import argparse
import os
from pathlib import Path
import subprocess
import sys
import time
import boto3
from botocore.config import Config
from botocore.exceptions import ConnectionClosedError, EndpointConnectionError, ReadTimeoutError


ROOT = Path(__file__).resolve().parents[1]
IMAGE = 'amazon/dynamodb-local@sha256:1856c05cc66a0e49dc1099e483ad2851477eeebe2135250ac11a1d1227db54b1'


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--snapshot-staging', type=Path,
                        help='Optional private staging JSONL for read-only compatibility in the local container')
    args = parser.parse_args()
    if args.snapshot_staging and not args.snapshot_staging.is_file():
        parser.error('Snapshot staging file does not exist')
    container = subprocess.check_output(
        ['docker', 'run', '--rm', '-d', '--publish', '127.0.0.1::8000', IMAGE,
         '-jar', 'DynamoDBLocal.jar', '-inMemory', '-sharedDb'], text=True).strip()
    try:
        ports = json.loads(subprocess.check_output(['docker', 'inspect', '--format',
                           '{{json .NetworkSettings.Ports}}', container], text=True))
        port = int(ports['8000/tcp'][0]['HostPort'])
        client = boto3.client('dynamodb', endpoint_url=f'http://127.0.0.1:{port}',
            region_name='us-west-1', aws_access_key_id='local', aws_secret_access_key='local',
            config=Config(retries={'max_attempts': 0}, connect_timeout=1, read_timeout=1))
        for attempt in range(60):
            try:
                client.list_tables(Limit=1)
                break
            except (ConnectionClosedError, EndpointConnectionError, ReadTimeoutError):
                time.sleep(.5)
        else:
            raise RuntimeError('DynamoDB Local did not start')
        client.close()
        env = dict(os.environ)
        env['STANDARD_DYNAMO_LOCAL_ENDPOINT'] = f'http://127.0.0.1:{port}'
        if args.snapshot_staging:
            env['STANDARD_DYNAMO_LOCAL_SNAPSHOT'] = str(args.snapshot_staging.resolve())
        else:
            env.pop('STANDARD_DYNAMO_LOCAL_SNAPSHOT', None)
        inherited_path = env.get('PYTHONPATH', '')
        env['PYTHONPATH'] = os.pathsep.join(str(ROOT / path) for path in [
            'backend/shared/standard-serverless', 'backend/shared/tenant-security',
            'backend/modules/2.1-inventory/2.1.3-preparation',
            'backend/modules/2.1-inventory/2.1.1-inventory',
            'backend/modules/2.3-ecommerce/2.3.1-orders',
            'backend/modules/2.3-ecommerce/2.3.2-stores',
            'backend/modules/0-uonify/0.3-nexus']) + (os.pathsep + inherited_path if inherited_path else '')
        journal = subprocess.run([sys.executable, '-m', 'unittest', 'discover', '-s',
            'backend/shared/standard-serverless/tests', '-p', 'test_journal_local.py', '-v'],
            cwd=ROOT, env=env, check=False)
        if journal.returncode:
            return journal.returncode
        return subprocess.run([sys.executable, '-m', 'unittest', 'discover', '-s',
            'backend/modules/2.1-inventory/2.1.3-preparation/tests', '-v'],
            cwd=ROOT, env=env, check=False).returncode
    finally:
        subprocess.run(['docker', 'stop', container], stdout=subprocess.DEVNULL, check=True)


if __name__ == '__main__':
    sys.exit(main())
