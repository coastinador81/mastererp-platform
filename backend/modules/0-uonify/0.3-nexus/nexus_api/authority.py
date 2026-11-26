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

    def start(self, event, company, provider, mode, state_hash, expires_at, key):
        return self._call('start', event, {'company_id': company, 'provider': provider, 'mode': mode,
                          'state_hash': state_hash, 'expires_at': expires_at.isoformat(), 'idempotency_key': key})

    def company(self, event, company):
        return self._call('company', event, {'company_id': company})

    def mark_action(self, event, company, attempt, version, account_ref):
        return self._call('action', event, {'company_id': company, 'attempt_id': attempt,
                          'version': version, 'account_ref': account_ref})


class AuthorityError(RuntimeError):
    def __init__(self, code, message):
        super().__init__(message)
        self.code = code
