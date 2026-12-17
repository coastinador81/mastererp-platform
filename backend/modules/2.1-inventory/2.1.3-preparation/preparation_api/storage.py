from standard_serverless.control_plane import operational_context
from .dynamo_repository import DynamoPreparationRepository
from .repository import PreparationRepository


def repository_for(connection, actor, tenant, company, correlation):
    selected = operational_context(connection, actor, tenant, company, correlation)
    if selected is None:
        return PreparationRepository(connection), False
    return DynamoPreparationRepository(selected[0]), True
