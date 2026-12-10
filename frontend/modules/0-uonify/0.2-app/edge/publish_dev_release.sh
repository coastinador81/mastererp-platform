#!/usr/bin/env bash
set -euo pipefail

repo=eticayservicios/mastererp-platform
cd "$(dirname "${BASH_SOURCE[0]}")/.."

case "${1:-}:$#" in
  prepare:3)
    run=$2
    release=$3
    [[ "$run" =~ ^[0-9]+$ ]]
    commit=$(git rev-parse HEAD)

    gh api "repos/$repo/actions/runs/$run" | jq -e --arg commit "$commit" '
      .path == ".github/workflows/uonify-web-ci.yml" and .event == "push"
      and .head_branch == "dev" and .conclusion == "success" and .head_sha == $commit
    ' >/dev/null || { echo 'Usa el checkout exacto de un push a dev con CI web exitosa.' >&2; exit 1; }

    artifact=$(gh api "repos/$repo/actions/runs/$run/artifacts?name=uonify-web-dist" |
      jq -er '.artifacts | map(select(.name == "uonify-web-dist" and (.expired | not)))
        | if length == 1 then .[0] else error("Se requiere un artefacto web vigente") end')
    artifact_id=$(jq -er '.id | numbers' <<<"$artifact")
    expected_digest=$(jq -er '.digest | select(test("^sha256:[0-9a-f]{64}$"))' <<<"$artifact")
    mkdir -- "$release"
    gh api "repos/$repo/actions/artifacts/$artifact_id/zip" > "$release/web.zip"
    actual_digest=$(sha256sum "$release/web.zip" | cut -d ' ' -f 1)
    [[ "sha256:$actual_digest" == "$expected_digest" ]] || { echo 'El digest del ZIP no coincide.' >&2; exit 1; }
    unzip -q "$release/web.zip" -d "$release"
    jq -e --arg commit "$commit" --arg run "$run" '
      .commit == $commit and (.ejecucion | split("/")[0]) == $run
      and .origen.evento == "push" and .origen.ref == "refs/heads/dev"
      and (.puerta.test_gate | split("/") | length == 2 and .[0] == .[1] and (.[0] | tonumber) > 0)
    ' "$release/ficha.json" >/dev/null
    (cd "$release" && sha256sum --strict -c dist.sha256 >/dev/null)
    export GATE_DIST="$release/dist" GATE_FRONT_SRC="$PWD/src"
    export GATE_BACKEND_SRC="$PWD/../../../../backend/modules/0-uonify/0.2-app/app"
    export GATE_ACORN="$PWD/node_modules/acorn"
    if ! node edge/build_gate.mjs --dist "$GATE_DIST" --root-gated --check; then
      node edge/build_gate.mjs --dist "$GATE_DIST" --root-gated --write
      bash edge/gate-fingerprint-only.sh || { echo 'La puerta cambia más que la huella generada.' >&2; exit 1; }
    fi
    node edge/build_gate.mjs --dist "$GATE_DIST" --root-gated --check
    node edge/test_gate.mjs
    printf '%s\n' "$commit" > "$release/verified"
    ;;
  plan:2|apply:2)
    release=$2
    [[ "$(cat "$release/verified")" == "$(git rev-parse HEAD)" ]]
    dist="$release/dist"
    if [[ "$1" == plan ]]; then
      node edge/upload_dist.mjs --dist "$dist"
      node edge/upload_dist.mjs --dist "$dist" --root
      node edge/deploy_edge.mjs legal
    else
      node edge/upload_dist.mjs --dist "$dist" --apply
      # prepare ya ejecutó el banco sobre este mismo checkout y artefacto.
      node edge/deploy_edge.mjs functions --apply --skip-bench
      node edge/deploy_edge.mjs publish --apply
      node edge/upload_dist.mjs --dist "$dist" --root --apply
      node edge/deploy_edge.mjs legal --apply
      node edge/deploy_edge.mjs verify --base-url https://ai-dev.uonify.com --http-url http://ai-dev.uonify.com
    fi
    ;;
  *)
    echo 'Uso: publish_dev_release.sh prepare RUN DIRECTORIO | plan DIRECTORIO | apply DIRECTORIO' >&2
    exit 64
    ;;
esac
