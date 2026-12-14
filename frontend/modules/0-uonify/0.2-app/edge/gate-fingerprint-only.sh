#!/usr/bin/env bash
# A generated fingerprint may change independently of the reviewed edge policy.
set -euo pipefail
gate=edge/gate-default.js
status=$(git status --porcelain --untracked-files=all -- "$gate" edge/public-pages)
[[ "$status" != *$'\n'* && "$status" == " M "*"$gate" ]] || exit 1
[[ "$(git diff --numstat HEAD -- "$gate" | cut -f1,2)" == "$(printf '1\t1')" ]] || exit 1
pattern='^[+-]// BEGIN GENERATED .* · dist [0-9a-f]{16}$'
edits=$(git diff -U0 HEAD -- "$gate" | grep -E '^[+-][^+-]')
[[ $(printf '%s\n' "$edits" | grep -Ec "$pattern") == 2 ]]
grep -Fxq 'var ROOT_PUBLIC = false;' "$gate"
grep -Fxq 'var LEGAL_NOJS = true;' "$gate"
