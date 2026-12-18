import io
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import Mock

import inspect_salas_cutover as audit


class CutoverTests(unittest.TestCase):
    def session(self):
        context = {'status': 'succeeded', 'read_only': True, 'tenant_id': audit.TENANT,
                   'company_id': audit.COMPANY, 'database_collation': 'en_US.UTF-8', 'bindings': []}
        sts, functions, ddb = Mock(), Mock(), Mock()
        sts.get_caller_identity.return_value = {'Account': audit.ACCOUNT}
        functions.invoke.return_value = {'Payload': io.BytesIO(json.dumps(context).encode())}
        functions.get_function_configuration.return_value = {
            'FunctionName': 'example', 'CodeSha256': 'hash', 'RevisionId': 'revision'}
        ddb.query.return_value = {'Items': [
            {'PK': {'S': audit.PARTITION}, 'SK': {'S': 'MIGRATION#MANIFEST'},
             'status': {'S': 'VERIFIED'}},
            {'PK': {'S': audit.PARTITION}, 'SK': {'S': 'SNAPSHOT#test#id'},
             'record': {'M': {'price': {'N': '1.0'}}}}]}
        session = Mock()
        session.client.side_effect = lambda name: {'sts': sts, 'lambda': functions, 'dynamodb': ddb}[name]
        return session, sts, functions, ddb

    def test_scoped_snapshot_numeric_parity_and_missing_binding(self):
        session, _, functions, ddb = self.session()
        row = dict(ddb.query.return_value['Items'][1])
        row['record'] = {'M': {'price': {'N': '1.00'}}}
        with tempfile.TemporaryDirectory() as folder:
            snapshot = Path(folder) / 'staging.jsonl'
            snapshot.write_text(json.dumps({'Item': row}) + '\n')
            result = audit.inspect(session, snapshot)
        self.assertEqual(result['snapshot_comparison'], {
            'expected': 1, 'actual': 1, 'missing': 0, 'extra': 0, 'different': 0})
        self.assertFalse(result['cutover_certified'])
        self.assertIn('Exactly one canonical binding is required', result['configuration_blockers'])
        self.assertEqual(ddb.query.call_args.kwargs['ExpressionAttributeValues'],
                         {':pk': {'S': audit.PARTITION}})
        allowed = {'invoke', 'get_function_configuration'}
        self.assertTrue(all(call[0] in allowed for call in functions.method_calls))
        self.assertTrue(all(call[0] == 'query' for call in ddb.method_calls))

    def test_wrong_account_stops_before_invocation(self):
        session, sts, functions, _ = self.session()
        sts.get_caller_identity.return_value = {'Account': '000000000000'}
        with self.assertRaisesRegex(ValueError, 'Wrong AWS account'):
            audit.inspect(session, None)
        functions.invoke.assert_not_called()

    def test_lambda_function_error_is_not_success(self):
        session, _, functions, ddb = self.session()
        functions.invoke.return_value['FunctionError'] = 'Unhandled'
        with self.assertRaisesRegex(ValueError, 'inspection failed'):
            audit.inspect(session, None)
        ddb.query.assert_not_called()


if __name__ == '__main__':
    unittest.main()
