import unittest

from nexus_api.github_connection import (
    GitHubAppConnectionVerifier, GitHubConnectionRejected,
    MASTERERP_REPOSITORIES, REPOSITORY_PERMISSIONS,
)


class Api:
    def __init__(self):
        self.requests = []
        self.installation = {"account": {"login": "customer-org", "type": "Organization"},
                             "suspended_at": None}

    def request(self, method, path, bearer, body):
        self.requests.append((method, path, bearer, body))
        if method == "POST":
            return {"token": "ephemeral-installation-token",
                    "expires_at": "2026-12-03T23:15:00Z"}
        return self.installation


class GitHubAppConnectionVerifierTest(unittest.TestCase):
    def setUp(self):
        self.api = Api()
        self.verifier = GitHubAppConnectionVerifier(
            self.api, lambda: "short-lived-app-jwt")

    def test_verifies_owner_without_exposing_token(self):
        evidence = self.verifier.verify(1234, "customer-org")
        self.assertEqual(evidence.owner, "customer-org")
        self.assertFalse(hasattr(evidence, "token"))
        self.assertEqual(self.api.requests, [
            ("GET", "/app/installations/1234", "short-lived-app-jwt", None)])

    def test_rejects_owner_mismatch(self):
        with self.assertRaisesRegex(GitHubConnectionRejected, "github_owner_mismatch"):
            self.verifier.verify(1234, "other-org")

    def test_rejects_suspended_installation(self):
        self.api.installation["suspended_at"] = "2026-12-03T22:00:00Z"
        with self.assertRaisesRegex(GitHubConnectionRejected, "github_installation_suspended"):
            self.verifier.verify(1234, "customer-org")

    def test_rejects_invalid_installation_id_before_http(self):
        with self.assertRaisesRegex(GitHubConnectionRejected, "invalid_github_installation"):
            self.verifier.verify(True, "customer-org")
        self.assertEqual(self.api.requests, [])

    def test_issues_token_for_exact_four_repositories(self):
        token = self.verifier.issue_mastererp_token(1234, reversed(MASTERERP_REPOSITORIES))
        self.assertEqual(token.repositories, MASTERERP_REPOSITORIES)
        self.assertEqual(self.api.requests[-1], (
            "POST", "/app/installations/1234/access_tokens", "short-lived-app-jwt",
            {"repositories": list(MASTERERP_REPOSITORIES),
             "permissions": REPOSITORY_PERMISSIONS}))

    def test_rejects_subset_superset_and_duplicate_without_http(self):
        for repositories in (
            MASTERERP_REPOSITORIES[:-1],
            MASTERERP_REPOSITORIES + ("other",),
            MASTERERP_REPOSITORIES + (MASTERERP_REPOSITORIES[0],),
        ):
            with self.assertRaisesRegex(GitHubConnectionRejected,
                                        "invalid_mastererp_repository_scope"):
                self.verifier.issue_mastererp_token(1234, repositories)
        self.assertEqual(self.api.requests, [])


if __name__ == "__main__":
    unittest.main()
