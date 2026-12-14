#!/usr/bin/env bash
set -euo pipefail
export AWS_DEFAULT_REGION=us-west-1 AWS_REGION=us-west-1 AWS_PAGER=''
stack=mastererp-dev-catalog
api=qx8nmypdhi
fn=mastererp-dev-products
route='POST /v1/catalog/categories/images/upload-request'
root=$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)
source_dir="$root/backend/modules/2.3-ecommerce/2.3.4-catalog/2.3.4.1-products/lambdas/mastererp-dev-products"
case "${1:-}" in
  package)
    out=$2
    mkdir -p "$out"
    python3 -m pip install --no-compile --platform manylinux_2_34_aarch64 \
      --platform manylinux_2_28_aarch64 --platform manylinux2014_aarch64 \
      --implementation cp --python-version 3.12 --abi cp312 --only-binary=:all: \
      --target "$out/deps" -r "$source_dir/requirements-package.txt"
    python3 "$source_dir/package.py" "$out/products.zip" --dependencies "$out/deps"
    unzip -tq "$out/products.zip"
    ;;
  deploy)
    out=$2
    infra=$3
    sha=$4
    [[ "$sha" =~ ^[0-9a-f]{40}$ ]]
    [[ $(aws sts get-caller-identity --query Account --output text) == 277352717693 ]]
    staged_route=$(aws cloudformation describe-stack-resource --stack-name "$stack" \
      --logical-resource-id ProductsIntegration --query 'StackResourceDetail.PhysicalResourceId' --output text)
    [[ "$staged_route" =~ ^[a-z0-9]+$ && "$staged_route" != None ]]
    verify_route() {
      aws apigatewayv2 get-routes --api-id "$api" --output json |
        jq -e --arg route "$route" --arg target "integrations/$staged_route" \
          'any(.Items[]; .RouteKey == $route and .AuthorizationType == "JWT" and .Target == $target)' >/dev/null
    }
    hash=$(openssl dgst -sha256 -binary "$out/products.zip" | openssl base64 -A)
    lambda_hash() {
      aws lambda get-function-configuration --function-name "$fn" --query CodeSha256 --output text
    }
    aws cloudformation get-template --stack-name "$stack" --template-stage Original \
      --query TemplateBody --output json > "$out/template.json"
    aws cloudformation describe-stacks --stack-name "$stack" \
      --query 'Stacks[0].Parameters' --output json > "$out/parameters.json"
    python3 "$root/scripts/catalog_change_set.py" prepare "$out/template.json" \
      "$infra/modules/2.3-ecommerce/2.3.4-catalog/2.3.4.1-products/resources.yml" \
      "$out/parameters.json" "$out" "$sha"
    if [[ $(lambda_hash) == "$hash" ]] && verify_route &&
       jq -e 'if type=="string" then fromjson else . end | .Resources | has("CategoriesImageUploadRoute") and has("CategoriesImageUploadPermission")' "$out/template.json" >/dev/null; then
      echo 'Catálogo al día · código y ruta JWT verificados.' >> "$GITHUB_STEP_SUMMARY"
      exit 0
    fi
    bucket=$(jq -er '.[] | select(.ParameterKey=="ArtifactBucket") | .ParameterValue' "$out/parameters.json")
    key="releases/products/$sha.zip"
    template_key="releases/products/$sha/catalog-template.json"
    aws s3 cp "$out/products.zip" "s3://$bucket/$key" --only-show-errors
    aws s3 cp "$out/catalog-template.json" "s3://$bucket/$template_key" --only-show-errors
    change=$(aws cloudformation create-change-set --stack-name "$stack" \
      --change-set-name "category-images-${GITHUB_RUN_ID}-${GITHUB_RUN_ATTEMPT}" --change-set-type UPDATE \
      --template-url "https://s3.us-west-1.amazonaws.com/$bucket/$template_key" \
      --parameters "file://$out/catalog-parameters.json" \
      --capabilities CAPABILITY_IAM CAPABILITY_NAMED_IAM --query Id --output text)
    if ! aws cloudformation wait change-set-create-complete --change-set-name "$change"; then
      aws cloudformation describe-change-set --change-set-name "$change" --query StatusReason --output text >&2
      exit 1
    fi
    aws cloudformation describe-change-set --change-set-name "$change" --output json > "$out/plan.json"
    python3 "$root/scripts/catalog_change_set.py" validate "$out/plan.json"
    aws cloudformation execute-change-set --change-set-name "$change"
    printf 'Catálogo · change set ejecutado (%s). Verificación en curso.\n' "$change" >> "$GITHUB_STEP_SUMMARY"
    aws cloudformation wait stack-update-complete --stack-name "$stack"
    test "$(lambda_hash)" = "$hash"
    verify_route
    printf 'Catálogo verificado · Lambda y ruta JWT · commit %s\n' "$sha" >> "$GITHUB_STEP_SUMMARY"
    ;;
  *) echo 'Uso: deploy_catalog_dev.sh package OUT | deploy OUT INFRA SHA' >&2; exit 64 ;;
esac
