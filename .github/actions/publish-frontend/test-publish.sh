#!/usr/bin/env bash
set -euo pipefail
action_dir="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
fixture="$(mktemp -d)"
trap 'rm -rf "$fixture"' EXIT
mkdir -p "$fixture/repository/app/dist" "$fixture/bin" "$fixture/state"
printf '<!doctype html><title>fixture</title>\n' > "$fixture/repository/app/dist/index.html"
cat > "$fixture/bin/aws" <<'AWS'
#!/usr/bin/env bash
set -euo pipefail
case "$1 $2" in
  'sts get-caller-identity') printf '277352717693\n' ;;
  's3 sync') exit 0 ;;
  's3 cp')
    if [[ "$3" == */release.json && "$4" == s3://* ]]; then
      cp "$3" "$MOCK_STATE/release.json"
    elif [[ "$3" == s3://*/release.json && "$4" == '-' ]]; then
      cat "$MOCK_STATE/release.json"
    fi
    ;;
  'cloudfront create-invalidation') printf 'INV-FIXTURE\n' ;;
  'cloudfront wait') exit 0 ;;
  *) printf 'unexpected aws invocation: %q ' "$@" >&2; printf '\n' >&2; exit 90 ;;
esac
AWS
chmod +x "$fixture/bin/aws"
output="$(PATH="$fixture/bin:$PATH" MOCK_STATE="$fixture/state" GITHUB_WORKSPACE="$fixture/repository" GITHUB_SHA="0123456789abcdef0123456789abcdef01234567" GITHUB_RUN_ID="123" RELEASE_COMPONENT="fixture" RELEASE_BUCKET="fixture-bucket" RELEASE_DISTRIBUTION="FIXTURE" RELEASE_DIST_DIRECTORY="app" RELEASE_ENTRY_PATHS="/ /index.html /release.json" bash "$action_dir/publish.sh")"
grep -q 'RELEASE_OK component=fixture commit=0123456789abcdef0123456789abcdef01234567 invalidation=INV-FIXTURE' <<<"$output"
echo 'PUBLISHER_CONTRACT_OK'
