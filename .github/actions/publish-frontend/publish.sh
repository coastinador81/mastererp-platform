#!/usr/bin/env bash
set -euo pipefail
test -n "${RELEASE_COMPONENT:-}" && test -n "${RELEASE_BUCKET:-}" && test -n "${RELEASE_DISTRIBUTION:-}"
test -n "${RELEASE_DIST_DIRECTORY:-}"
cd "${GITHUB_WORKSPACE}/${RELEASE_DIST_DIRECTORY}"
if [[ ! -f dist/index.html ]]; then
  echo "Missing build entry point: ${RELEASE_DIST_DIRECTORY}/dist/index.html" >&2
  exit 1
fi
test "$(aws sts get-caller-identity --query Account --output text)" = 277352717693
python3 - <<'PY'
import json, os
from datetime import datetime, timezone
from pathlib import Path
release = {"schema_version":"uonify-release-v1","component":os.environ["RELEASE_COMPONENT"],"commit":os.environ["GITHUB_SHA"],"workflow_run_id":os.environ["GITHUB_RUN_ID"],"built_at":datetime.now(timezone.utc).isoformat()}
Path("dist/release.json").write_text(json.dumps(release,separators=(",",":"))+"\n",encoding="utf-8")
PY
aws s3 sync dist/ "s3://${RELEASE_BUCKET}/" --exclude index.html --exclude release.json --cache-control 'public,max-age=31536000,immutable'
aws s3 cp dist/index.html "s3://${RELEASE_BUCKET}/auth/callback" --content-type 'text/html; charset=utf-8' --cache-control 'no-cache,max-age=0,must-revalidate'
aws s3 cp dist/index.html "s3://${RELEASE_BUCKET}/index.html" --content-type 'text/html; charset=utf-8' --cache-control 'no-cache,max-age=0,must-revalidate'
aws s3 cp dist/release.json "s3://${RELEASE_BUCKET}/release.json" --content-type 'application/json; charset=utf-8' --cache-control 'no-cache,max-age=0,must-revalidate'
read -r -a invalidation_paths <<<"${RELEASE_ENTRY_PATHS}"
invalidation="$(aws cloudfront create-invalidation --distribution-id "${RELEASE_DISTRIBUTION}" --paths "${invalidation_paths[@]}" --query Invalidation.Id --output text)"
aws cloudfront wait invalidation-completed --distribution-id "${RELEASE_DISTRIBUTION}" --id "${invalidation}"
cloudfront_domain="$(aws cloudfront get-distribution --id "${RELEASE_DISTRIBUTION}" --query Distribution.DomainName --output text)"
deployed_commit="$(curl --fail --silent --show-error --retry 5 --retry-delay 2 "https://${cloudfront_domain}/release.json?run=${GITHUB_RUN_ID}" | python3 -c 'import json,sys; print(json.load(sys.stdin)["commit"])')"
test "${deployed_commit}" = "${GITHUB_SHA}"
echo "RELEASE_OK component=${RELEASE_COMPONENT} commit=${deployed_commit}"
