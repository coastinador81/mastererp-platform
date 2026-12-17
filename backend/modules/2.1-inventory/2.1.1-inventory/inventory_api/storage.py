from standard_serverless.control_plane import operational_context
from standard_serverless.collation import configured_sort_key
from .dynamo_repository import DynamoInventoryRepository
from .repository import InventoryRepository


def repository_for(connection, actor, tenant, company, correlation):
    selected = operational_context(connection, actor, tenant, company, correlation)
    if selected is None:
        return InventoryRepository(connection), False
    return DynamoInventoryRepository(selected[0], configured_sort_key()), True
