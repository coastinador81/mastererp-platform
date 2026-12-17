"""Select one operational Orders repository after canonical authentication."""
import os
from uuid import UUID

from standard_serverless.admin import AdminContext
from standard_serverless.control_plane import ControlPlane
from standard_serverless.routing import registry_from_environment, resolve_target, open_store
from .dynamo_repository import DynamoOrdersRepository
from .repository import OrdersRepository


def repository_for(connection, actor, tenant, company, correlation):
    company = str(UUID(str(company)))
    target = resolve_target(connection, tenant, company, registry_from_environment(),
        account=os.environ.get('STANDARD_AWS_ACCOUNT_ID'),
        environment=os.environ.get('STANDARD_ENVIRONMENT', 'DEV'), region=os.environ.get('AWS_REGION'))
    if target is None:
        return OrdersRepository(connection), False
    import boto3
    storage = open_store(boto3.client('dynamodb', region_name=target.region), target)
    plane = ControlPlane(connection, actor, tenant, company)
    context = AdminContext(storage, actor, correlation, plane.permission)
    return DynamoOrdersRepository(context, plane.names, plane.finance), True
