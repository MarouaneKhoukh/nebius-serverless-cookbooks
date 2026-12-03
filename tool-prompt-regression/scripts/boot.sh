#!/usr/bin/env bash
set -euo pipefail
python3 -c 'import boto3' || python3 -m pip install --disable-pip-version-check boto3==1.38.46
exec python3 /recipe/worker.py
