#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
: "${NEBIUS_REGION:?Set the bucket region}" "${RUN_ROOT:?Set your private run prefix}"
digest=$(python3 -c 'import hashlib;print(hashlib.sha256(open("data/cases.jsonl.gz","rb").read()).hexdigest())')
aws --region "$NEBIUS_REGION" --endpoint-url "https://storage.${NEBIUS_REGION}.nebius.cloud" s3 cp data/cases.jsonl.gz "${RUN_ROOT%/}/inputs/$digest.jsonl.gz" --only-show-errors
