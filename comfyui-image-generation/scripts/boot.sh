#!/usr/bin/env bash
set -euo pipefail
mkdir -p /tmp/comfy-batch
cd /tmp/comfy-batch
python - <<'PY'
import hashlib
import tarfile
from pathlib import Path
from urllib.request import urlretrieve

commit = "72212fef660bcd7d9702fa52011d089c027a64d8"
archive = Path("comfyui.tar.gz")
urlretrieve("https://codeload.github.com/Comfy-Org/ComfyUI/tar.gz/" + commit, archive)
if hashlib.sha256(archive.read_bytes()).hexdigest() != "96fcd5f372a67d304532e010860e8d0db12e67851a904cd6ad4e84f97adaa36f":
    raise ValueError("ComfyUI source checksum mismatch")
with tarfile.open(archive) as tar:
    tar.extractall()
PY
cd ComfyUI-72212fef660bcd7d9702fa52011d089c027a64d8
python -m pip install --disable-pip-version-check --no-cache-dir -r requirements.txt \
  'torch==2.8.0' 'torchvision==0.23.0' 'torchaudio==2.8.0' 'transformers==4.56.2' \
  'huggingface-hub==0.34.4' 'boto3==1.38.46' 'numpy==1.26.4' 'kornia==0.8.1' 'spandrel==0.4.1'
exec python /recipe/worker.py
