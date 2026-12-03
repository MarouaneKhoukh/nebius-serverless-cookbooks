#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
: "${NEBIUS_PROJECT_ID:?Set the project ID}" "${NEBIUS_SUBNET_ID:?Set the subnet ID}"
: "${SPOT_PRICING_POLICY_ID:?A capped pricing policy is required}" "${S3_SECRET_ID:?Set the SecretStash reference}"
: "${NEBIUS_REGION:?Set the bucket region}" "${RUN_ROOT:?Set the private output prefix}"
: "${GPU_PLATFORM:?Select a supported one-GPU platform}" "${GPU_PRESET:?Select its preset}" "${JOB_NAME:?Use a new Job name}"
case "${1:-}" in --dry-run|--async) ;; *) echo "Usage: bash scripts/submit.sh --dry-run or --async" >&2; exit 2 ;; esac
if [[ $# != 1 ]]; then exit 2; fi
digest=$(python3 -c 'import hashlib; print(hashlib.sha256(open("data/cases.jsonl.gz","rb").read()).hexdigest())')
nebius ai job create --parent-id "$NEBIUS_PROJECT_ID" --name "$JOB_NAME" \
  --image vllm/vllm-openai:v0.19.1 --platform "$GPU_PLATFORM" --preset "$GPU_PRESET" \
  --preemptible --spot-pricing-policy-id "$SPOT_PRICING_POLICY_ID" \
  --subnet-id "$NEBIUS_SUBNET_ID" --disk-size 100Gi --shm-size 8Gi --timeout 1h --restart-policy never \
  --container-command bash --args '/recipe/boot.sh' \
  --inject-file scripts/boot.sh:/recipe/boot.sh --inject-file worker.py:/recipe/worker.py \
  --inject-file prompts/current.txt:/recipe/prompts/current.txt --inject-file prompts/candidate.txt:/recipe/prompts/candidate.txt \
  --env "AWS_DEFAULT_REGION=$NEBIUS_REGION" --env "S3_ENDPOINT_URL=https://storage.${NEBIUS_REGION}.nebius.cloud" \
  --env "RUN_ROOT=$RUN_ROOT" --env "INPUT_SHA256=$digest" --env PYTHONUNBUFFERED=1 \
  --env-secret "AWS_ACCESS_KEY_ID=$S3_SECRET_ID" --env-secret "AWS_SECRET_ACCESS_KEY=$S3_SECRET_ID" "$1"
