"""Explicit authority commands; provider credentials never enter SQL."""
import json

CONNECTION = {'start', 'read', 'context', 'complete', 'disconnect'}
PAYMENT = {'start', 'context', 'attach', 'status'}
EVENTS = {'capture', 'context', 'revoke'}


def operation(command):
    for prefix, allowed, namespace in (
        ('paypal_connection_', CONNECTION, 'connection'),
        ('paypal_payment_', PAYMENT, 'payment'),
        ('paypal_event_', EVENTS, 'webhook'),
    ):
        if command.startswith(prefix) and command[len(prefix):] in allowed:
            return 'integrations.paypal.' + namespace + ('.' + command[len(prefix):] if namespace != 'webhook' else '')
    raise ValueError('Unsupported PayPal authority command')


def execute(connection, command, values):
    operation(command)
    values = dict(values)
    if command.startswith('paypal_connection_'):
        action = command.removeprefix('paypal_connection_')
        query, args = 'SELECT integraciones.paypal_conexion(%s,%s::jsonb) value', (action, json.dumps(values))
    elif command.startswith('paypal_payment_'):
        action = command.removeprefix('paypal_payment_')
        claims = values.pop('_claims')
        values.update(issuer=claims['iss'], subject=claims['sub'])
        query, args = 'SELECT integraciones.paypal_pago(%s,%s::jsonb) value', (action, json.dumps(values))
    else:
        action = command.removeprefix('paypal_event_')
        if action == 'revoke':
            query = 'SELECT integraciones.paypal_conexion_revocar(%s,%s,%s::timestamptz) value'
            args = (values['merchant_id'], values['event_id'], values['created_at'])
        else:
            function = {'capture': 'paypal_captura_aplicar', 'context': 'paypal_evento_contexto'}[action]
            query, args = 'SELECT integraciones.' + function + '(%s::jsonb) value', (json.dumps(values),)
    return connection.execute(query, args).fetchone()['value']
