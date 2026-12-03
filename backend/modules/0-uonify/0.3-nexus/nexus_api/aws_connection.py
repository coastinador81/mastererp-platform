"""Short-lived AWS connection verification without credential persistence."""
import re
from dataclasses import dataclass
from datetime import datetime, timezone


ROLE_ARN = re.compile(r"^arn:(aws|aws-us-gov):iam::([0-9]{12}):role/[A-Za-z0-9+=,.@_/-]+$")
EXTERNAL_ID = re.compile(r"^[A-Za-z0-9._:-]{32,128}$")
REGION = re.compile(r"^[a-z]{2}(-gov)?-[a-z]+-[0-9]+$")


class AwsConnectionRejected(ValueError):
    pass


@dataclass(frozen=True)
class AwsConnectionEvidence:
    account_id: str
    region: str
    role_arn: str
    principal_arn: str
    verified_at: str
    contract_version: str = "mastererp-cloud-connection-v1"


class AwsConnectionVerifier:
    def __init__(self, sts, assumed_sts_factory, now=None):
        self.sts = sts
        self.assumed_sts_factory = assumed_sts_factory
        self.now = now or (lambda: datetime.now(timezone.utc))

    def verify(self, *, installation_id, account_id, region, role_arn, external_id):
        match = ROLE_ARN.fullmatch(role_arn or "")
        if not match or match.group(2) != account_id or not REGION.fullmatch(region or ""):
            raise AwsConnectionRejected("invalid_aws_connection")
        if not EXTERNAL_ID.fullmatch(external_id or ""):
            raise AwsConnectionRejected("invalid_external_id")
        response = self.sts.assume_role(
            RoleArn=role_arn,
            RoleSessionName="uonify-verify-" + str(installation_id).replace("-", "")[:24],
            ExternalId=external_id,
            DurationSeconds=900,
        )
        credentials = response.get("Credentials") or {}
        if not all(credentials.get(key) for key in
                   ("AccessKeyId", "SecretAccessKey", "SessionToken")):
            raise AwsConnectionRejected("assume_role_incomplete")
        assumed = self.assumed_sts_factory(credentials, region)
        identity = assumed.get_caller_identity()
        if identity.get("Account") != account_id:
            raise AwsConnectionRejected("aws_account_mismatch")
        principal = identity.get("Arn") or ""
        if not principal.startswith(f"arn:{match.group(1)}:sts::{account_id}:assumed-role/"):
            raise AwsConnectionRejected("unexpected_aws_principal")
        return AwsConnectionEvidence(
            account_id=account_id,
            region=region,
            role_arn=role_arn,
            principal_arn=principal,
            verified_at=self.now().isoformat(),
        )
