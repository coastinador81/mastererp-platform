"""Prepare and validate the DEV Catalog CloudFormation update offline."""

import argparse
import json
import re
from pathlib import Path

ROUTE_KEY = 'POST /v1/catalog/categories/images/upload-request'
ROUTE = 'CategoriesImageUploadRoute'
PERMISSION = 'CategoriesImageUploadPermission'
FUNCTION = 'ProductsFunction'
INTEGRATION = 'ProductsIntegration'


def load(path):
    value = json.loads(path.read_text())
    return json.loads(value) if isinstance(value, str) else value


def require(condition, message):
    if not condition:
        raise ValueError(message)


def prepare(template, products, parameters, sha):
    require(re.fullmatch(r'[0-9a-f]{40}', sha), 'Expected a full Platform commit SHA')
    resources = template['Resources']
    code = resources[FUNCTION]['Properties']['Code']
    require(code == {'S3Bucket': {'Ref': 'ArtifactBucket'}, 'S3Key': {'Ref': 'ProductsArtifactKey'}},
            'ProductsFunction code does not use the expected artifact parameters')
    require(resources[INTEGRATION]['Type'] == 'AWS::ApiGatewayV2::Integration',
            'Missing Products integration')
    proposed = products['Resources']
    route = proposed[ROUTE]['Properties']
    permission = proposed[PERMISSION]['Properties']
    require(route['ApiId'] == {'Ref': 'ExistingAdminApiId'}
            and route['RouteKey'] == ROUTE_KEY
            and route['AuthorizationType'] == 'JWT'
            and route['AuthorizerId'] == {'Ref': 'AdminJwtAuthorizerId'}
            and route['Target'] == {'Fn::Join': ['/', ['integrations', {'Ref': 'ProductsIntegration'}]]},
            'Unexpected upload route')
    require(permission['FunctionName'] == {'Ref': FUNCTION}
            and permission['Action'] == 'lambda:InvokeFunction'
            and permission['Principal'] == 'apigateway.amazonaws.com'
            and permission['SourceAccount'] == {'Ref': 'AWS::AccountId'}
            and permission['SourceArn'] == {'Fn::Sub': 'arn:${AWS::Partition}:execute-api:${AWS::Region}:${AWS::AccountId}:${ExistingAdminApiId}/$default/POST/v1/catalog/categories/images/upload-request'},
            'Unexpected upload permission')
    for name, resource_type in ((ROUTE, 'AWS::ApiGatewayV2::Route'), (PERMISSION, 'AWS::Lambda::Permission')):
        require(proposed[name]['Type'] == resource_type, f'Unexpected type for {name}')
        require(name not in resources or resources[name] == proposed[name], f'Existing {name} differs')
        resources[name] = proposed[name]
    require(any(p['ParameterKey'] == 'ProductsArtifactKey' for p in parameters),
            'Missing ProductsArtifactKey')
    key = f'releases/products/{sha}.zip'
    return template, [
        {'ParameterKey': p['ParameterKey'], 'ParameterValue': key}
        if p['ParameterKey'] == 'ProductsArtifactKey'
        else {'ParameterKey': p['ParameterKey'], 'UsePreviousValue': True}
        for p in parameters
    ]


def validate(plan):
    require(plan['StackName'] == 'mastererp-dev-catalog' and plan['Status'] == 'CREATE_COMPLETE'
            and plan['ExecutionStatus'] == 'AVAILABLE', 'Unexpected stack or change set status')
    expected = {
        FUNCTION: ('Modify', 'AWS::Lambda::Function', 'False'),
        INTEGRATION: ('Modify', 'AWS::ApiGatewayV2::Integration', 'False'),
        ROUTE: ('Add', 'AWS::ApiGatewayV2::Route', None),
        PERMISSION: ('Add', 'AWS::Lambda::Permission', None),
    }
    seen = set()
    for entry in plan['Changes']:
        change = entry['ResourceChange']
        name = change['LogicalResourceId']
        require(name not in seen and expected.get(name) == (
            change['Action'], change['ResourceType'], change.get('Replacement')),
            f'Unexpected change to {name}')
        if name == FUNCTION:
            require(change.get('Scope') == ['Properties'], 'Unexpected Lambda change scope')
            details = change.get('Details', [])
            require(details and all(d.get('Target', {}).get('Name') == 'Code' for d in details),
                    'ProductsFunction must change code only')
        if name == INTEGRATION:
            details = change.get('Details', [])
            require(change.get('Scope') == ['Properties'] and len(details) == 1
                    and details[0].get('Target') == {
                        'Attribute': 'Properties',
                        'Name': 'IntegrationUri',
                        'RequiresRecreation': 'Never',
                    }
                    and details[0].get('Evaluation') == 'Dynamic'
                    and details[0].get('ChangeSource') == 'ResourceAttribute'
                    and details[0].get('CausingEntity') == f'{FUNCTION}.Arn',
                    'ProductsIntegration may only follow the existing ProductsFunction ARN reference')
        seen.add(name)
    require(FUNCTION in seen and (ROUTE in seen) == (PERMISSION in seen),
            'Expected Lambda code and, when absent, both upload resources')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest='command', required=True)
    prep = commands.add_parser('prepare')
    for name in ('template', 'products', 'parameters', 'output'):
        prep.add_argument(name, type=Path)
    prep.add_argument('sha')
    commands.add_parser('validate').add_argument('plan', type=Path)
    args = parser.parse_args()
    if args.command == 'validate':
        validate(load(args.plan))
        print('DEV Catalog change set validated.')
        return
    template, parameters = prepare(load(args.template), load(args.products), load(args.parameters), args.sha)
    args.output.mkdir(parents=True, exist_ok=True)
    (args.output / 'catalog-template.json').write_text(json.dumps(template) + '\n')
    (args.output / 'catalog-parameters.json').write_text(json.dumps(parameters) + '\n')


if __name__ == '__main__':
    main()
