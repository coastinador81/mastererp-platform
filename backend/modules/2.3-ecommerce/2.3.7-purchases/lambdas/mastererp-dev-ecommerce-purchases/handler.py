"""Lambda entry point; package root must include ecommerce_purchases_api and tenant_security."""
from ecommerce_purchases_api.handler import handle


def lambda_handler(event, context):
    return handle(event, context)
