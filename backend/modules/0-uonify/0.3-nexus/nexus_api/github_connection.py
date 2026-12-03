"""GitHub App verification and narrowly scoped ephemeral repository tokens."""
import re
from dataclasses import dataclass


OWNER = re.compile(r"^[A-Za-z0-9](?:[A-Za-z0-9-]{0,98}[A-Za-z0-9])?$")
MASTERERP_REPOSITORIES = (
    "mastererp-platform",
    "mastererp-infrastructure",
    "mastererp-database",
    "mastererp-documentation",
)
REPOSITORY_PERMISSIONS = {
    "actions": "write",
    "contents": "write",
    "metadata": "read",
    "workflows": "write",
}


class GitHubConnectionRejected(ValueError):
    pass


@dataclass(frozen=True)
class GitHubConnectionEvidence:
    installation_id: int
    owner: str
    target_type: str
    suspended: bool
    contract_version: str = "mastererp-source-connection-v1"


@dataclass(frozen=True)
class EphemeralGitHubToken:
    token: str
    expires_at: str
    repositories: tuple[str, ...]


class GitHubAppConnectionVerifier:
    def __init__(self, api, app_jwt_provider):
        self.api = api
        self.app_jwt_provider = app_jwt_provider

    def verify(self, installation_id, expected_owner):
        installation_id = self._installation_id(installation_id)
        if not OWNER.fullmatch(expected_owner or ""):
            raise GitHubConnectionRejected("invalid_github_owner")
        value = self.api.request(
            "GET", f"/app/installations/{installation_id}",
            bearer=self.app_jwt_provider(), body=None)
        account = value.get("account") or {}
        owner = account.get("login") or ""
        if owner.casefold() != expected_owner.casefold():
            raise GitHubConnectionRejected("github_owner_mismatch")
        if value.get("suspended_at"):
            raise GitHubConnectionRejected("github_installation_suspended")
        return GitHubConnectionEvidence(
            installation_id=installation_id,
            owner=owner,
            target_type=account.get("type") or "Unknown",
            suspended=False,
        )

    def issue_mastererp_token(self, installation_id, repositories):
        installation_id = self._installation_id(installation_id)
        requested = tuple(repositories or ())
        if len(requested) != len(set(requested)) or set(requested) != set(MASTERERP_REPOSITORIES):
            raise GitHubConnectionRejected("invalid_mastererp_repository_scope")
        value = self.api.request(
            "POST", f"/app/installations/{installation_id}/access_tokens",
            bearer=self.app_jwt_provider(),
            body={"repositories": list(MASTERERP_REPOSITORIES),
                  "permissions": dict(REPOSITORY_PERMISSIONS)})
        token = value.get("token") or ""
        expires_at = value.get("expires_at") or ""
        if not token or not expires_at:
            raise GitHubConnectionRejected("github_token_response_invalid")
        return EphemeralGitHubToken(token, expires_at, MASTERERP_REPOSITORIES)

    @staticmethod
    def _installation_id(value):
        if isinstance(value, bool):
            raise GitHubConnectionRejected("invalid_github_installation")
        try:
            parsed = int(value)
        except (TypeError, ValueError) as error:
            raise GitHubConnectionRejected("invalid_github_installation") from error
        if parsed <= 0:
            raise GitHubConnectionRejected("invalid_github_installation")
        return parsed
