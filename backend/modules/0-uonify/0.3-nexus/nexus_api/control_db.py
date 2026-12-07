"""Short-lived RDS IAM connection for privileged control-plane operations."""
import os
from contextlib import contextmanager
from pathlib import Path

import boto3
import psycopg
from psycopg.rows import dict_row


CONTROL_DATABASE_USER = "mastererp_control_service"


@contextmanager
def control_connection(*, region=None):
    host = os.environ["DATABASE_HOST"]
    port = int(os.environ.get("DATABASE_PORT", "5432"))
    region = region or os.environ.get("AWS_REGION", "us-west-1")
    token = boto3.client("rds", region_name=region).generate_db_auth_token(
        DBHostname=host, Port=port, DBUsername=CONTROL_DATABASE_USER,
        Region=region)
    certificate = Path(__file__).resolve().parents[4] / "shared/tenant-security/tenant_security/rds-us-west-1-bundle.pem"
    connection = psycopg.connect(
        host=host, port=port, dbname="mastererp", user=CONTROL_DATABASE_USER,
        password=token, sslmode="verify-full", sslrootcert=str(certificate),
        row_factory=dict_row, connect_timeout=5)
    try:
        role = connection.execute("SELECT current_user AS role").fetchone()["role"]
        if role != CONTROL_DATABASE_USER:
            raise RuntimeError("unexpected_control_database_role")
        yield connection
        connection.commit()
    except Exception:
        connection.rollback()
        raise
    finally:
        connection.close()
