#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
: "${RUN_ROOT:?Set the run prefix}" "${NEBIUS_REGION:?Set the bucket region}"
mkdir -p predictions
stage=$(mktemp -d predictions/download.XXXXXX)
trap 'rm -rf "$stage"' EXIT
for file in finished.json current.jsonl candidate.jsonl; do
  aws --region "$NEBIUS_REGION" --endpoint-url "https://storage.${NEBIUS_REGION}.nebius.cloud" \
    s3 cp "${RUN_ROOT%/}/$file" "$stage/$file" --only-show-errors
done
mv "$stage"/*.json* predictions/
