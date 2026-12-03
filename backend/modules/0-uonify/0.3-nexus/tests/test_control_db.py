import unittest
import sys
from types import SimpleNamespace
from unittest.mock import Mock, patch

try:
    import boto3  # noqa: F401
except ModuleNotFoundError:
    sys.modules["boto3"] = SimpleNamespace(client=Mock())

try:
    import psycopg  # noqa: F401
except ModuleNotFoundError:
    sys.modules["psycopg"] = SimpleNamespace(connect=Mock())
    sys.modules["psycopg.rows"] = SimpleNamespace(dict_row=object())

from nexus_api.control_db import CONTROL_DATABASE_USER, control_connection


class ControlDatabaseTest(unittest.TestCase):
    @patch("nexus_api.control_db.psycopg.connect")
    @patch("nexus_api.control_db.boto3.client")
    def test_uses_short_lived_iam_token_and_dedicated_role(self, client, connect):
        client.return_value.generate_db_auth_token.return_value = "short-lived-token"
        connection = Mock()
        connection.execute.return_value.fetchone.return_value = {"role": CONTROL_DATABASE_USER}
        connect.return_value = connection
        with patch.dict("os.environ", {"DATABASE_HOST": "db.example", "AWS_REGION": "us-west-1"}):
            with control_connection() as opened:
                self.assertIs(opened, connection)
        client.return_value.generate_db_auth_token.assert_called_once_with(
            DBHostname="db.example", Port=5432, DBUsername=CONTROL_DATABASE_USER,
            Region="us-west-1")
        self.assertEqual(connect.call_args.kwargs["password"], "short-lived-token")
        connection.commit.assert_called_once()


if __name__ == "__main__": unittest.main()
