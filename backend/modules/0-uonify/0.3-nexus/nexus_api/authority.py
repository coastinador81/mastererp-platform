import json


class AuthorityClient:
    def __init__(self, function_name, invoker=None):
        if invoker is None:
            import boto3
            invoker = boto3.client('lambda')
        self.function_name = function_name
        self.invoker = invoker

    def _call(self, command, event, values):
        payload = json.dumps({'command': command, 'event': event, 'values': values}).encode()
        response = self.invoker.invoke(FunctionName=self.function_name, InvocationType='RequestResponse', Payload=payload)
        value = json.loads(response['Payload'].read())
        if response.get('FunctionError') or not isinstance(value, dict) or value.get('ok') is not True:
            error = value.get('error', {}) if isinstance(value, dict) else {}
            raise AuthorityError(error.get('code', 'authority_failed'), error.get('message', 'NEXUS authority failed'))
        return value['value']

    def paypal(self, event, action, **values):
        return self._call('paypal_connection_' + action, event, values)

    def paypal_payment(self, event, action, **values):
        return self._call('paypal_payment_' + action, event, values)

    def paypal_event(self, action, **values):
        return self._call('paypal_event_' + action, {}, values)

    def start(self, event, company, provider, mode, state_hash, expires_at, key):
        return self._call('start', event, {'company_id': company, 'provider': provider, 'mode': mode,
                          'state_hash': state_hash, 'expires_at': expires_at.isoformat(), 'idempotency_key': key})

    def company(self, event, company):
        return self._call('company', event, {'company_id': company})

    def connection(self, event, company, provider):
        return self._call('connection', event, {'company_id': company, 'provider': provider})

    def resume(self, event, company, provider, state_hash, expires_at, key):
        return self._call('resume', event, {'company_id': company, 'provider': provider,
                          'state_hash': state_hash, 'expires_at': expires_at.isoformat(),
                          'idempotency_key': key})

    def disconnect_context(self, event, company, provider):
        return self._call('disconnect_context', event, {'company_id': company, 'provider': provider})

    def disconnect(self, event, company, provider, version, key):
        return self._call('disconnect', event, {'company_id': company, 'provider': provider,
                          'version': version, 'idempotency_key': key})

    def mark_action(self, event, company, attempt, version, account_ref):
        return self._call('action', event, {'company_id': company, 'attempt_id': attempt,
                          'version': version, 'account_ref': account_ref})

    def resolve(self, event, company, state_hash):
        return self._call('resolve', event, {'company_id': company, 'state_hash': state_hash})

    def complete(self, event, company, state_hash, status):
        return self._call('complete', event, {'company_id': company, 'state_hash': state_hash, **status})

    def webhook(self, account_ref, event_id, event_type, created_at, status):
        return self._call('webhook', {}, {'account_ref': account_ref, 'event_id': event_id,
                          'event_type': event_type, 'created_at': created_at, **status})

    def checkout_start(self, event, domain, order_id, key):
        return self._call('checkout_start', event, {'domain': domain, 'order_id': str(order_id),
                          'idempotency_key': key})

    def checkout_attach(self, event, attempt_id, session_id):
        return self._call('checkout_attach', event, {'attempt_id': str(attempt_id), 'session_id': session_id})

    def checkout_webhook(self, payment):
        return self._call('checkout_webhook', {}, payment)

    def checkout_status(self, event, order_id):
        return self._call('checkout_status', event, {'order_id': str(order_id)})


class AuthorityError(RuntimeError):
    def __init__(self, code, message):
        super().__init__(message)
        self.code = code
