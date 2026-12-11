#!/usr/bin/env bash
set -euo pipefail
# Esa prueba (src/modules/catalog/__tests__/sampleProduct.test.ts) mide 3 GLB y 1 MP4 que, por la regla
# de la media de más de 1 MiB, no están en git. Se omite solo ella; que la prueba distinga esa media va
# en su propio PR, que quita esta omisión.
grep -qF "'$SIN_MEDIA'" src/modules/catalog/__tests__/sampleProduct.test.ts \
  || { echo "::error::Ya no hay una prueba con ese nombre: quitar la omisión de este workflow"; exit 1; }
echo "::warning::Se omite «$SIN_MEDIA»: lee media que no está en git (media-fuera-de-git.sha256)."
resultado="$RUNNER_TEMP/vitest.json"
# 2 vCPU: sin --maxWorkers, Vitest 5 usaría un solo proceso (núcleos - 1).
npm run test -- --maxWorkers=2 --testNamePattern "^(?!.*$SIN_MEDIA)" --reporter=default --reporter=json \
  --outputFile.json="$resultado"
# Sin pasar, exactamente 2, cada una en su fichero: esta y la e2e que solo corre con una URL viva (it.skipIf).
jq -e --arg m "$SIN_MEDIA" --arg e "$E2E" '.success and .numFailedTests == 0 and .numPassedTests > 0
  and ([.testResults[] | (.name | sub("^.*/0\\.2-app/"; "")) as $f | .assertionResults[]
        | select(.status != "passed") | [$f, .title]] | sort)
    == ([["src/modules/catalog/__tests__/sampleProduct.test.ts", $m],
         ["src/modules/workspace/__tests__/conversationCards.contract.e2e.test.ts", $e]] | sort)' \
  "$resultado" >/dev/null \
  || { echo "::error::Vitest: las pruebas omitidas o fallidas no son exactamente las 2 previstas"; exit 1; }
