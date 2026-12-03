#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
: "${NEBIUS_PROJECT_ID:?Set the project ID}" "${NEBIUS_SUBNET_ID:?Set the internet-enabled subnet ID}"
: "${SPOT_PRICING_POLICY_ID:?Set a capped H100 pricing policy ID}" "${S3_SECRET_ID:?Set the SecretStash ID}"
: "${NEBIUS_REGION:?Set the bucket region}" "${RUN_ROOT:?Set the private S3 prefix}" "${JOB_NAME:?Set the Job name}"
case "$#:${1:-}" in 1:--dry-run|1:--async) ;; *) echo 'Usage: bash scripts/submit.sh --dry-run|--async' >&2; exit 2 ;; esac
IMAGE=pytorch/pytorch:2.8.0-cuda12.8-cudnn9-runtime@sha256:417bd75df6365104c283ea4c1651fb3530d9eb5a4c2fafa51943cff2a94e6385
nebius ai job create --parent-id "$NEBIUS_PROJECT_ID" --name "$JOB_NAME" \
  --image "$IMAGE" --platform gpu-h100-sxm --preset 1gpu-16vcpu-200gb \
  --preemptible --spot-pricing-policy-id "$SPOT_PRICING_POLICY_ID" --subnet-id "$NEBIUS_SUBNET_ID" \
  --disk-size 100Gi --shm-size 8Gi --timeout 1h --restart-policy never \
  --container-command bash --args /recipe/boot.sh \
  --inject-file scripts/boot.sh:/recipe/boot.sh --inject-file worker.py:/recipe/worker.py \
  --inject-file workflow-api.json:/recipe/workflow-api.json --inject-file prompts.json:/recipe/prompts.json \
  --env "RUN_ROOT=$RUN_ROOT" --env "AWS_DEFAULT_REGION=$NEBIUS_REGION" \
  --env "S3_ENDPOINT_URL=https://storage.${NEBIUS_REGION}.nebius.cloud" --env PYTHONUNBUFFERED=1 \
  --env-secret "AWS_ACCESS_KEY_ID=$S3_SECRET_ID" --env-secret "AWS_SECRET_ACCESS_KEY=$S3_SECRET_ID" "$1"
