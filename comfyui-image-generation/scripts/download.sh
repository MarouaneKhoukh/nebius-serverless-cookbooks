#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
: "${RUN_ROOT:?Set the completed run prefix}" "${NEBIUS_REGION:?Set the bucket region}"
dest="${1:-results}"
mkdir -p "$dest/images"
stage=$(mktemp -d "$dest/.download.XXXXXX")
trap 'rm -rf "$stage"' EXIT
mkdir -p "$stage/images"
aws_storage=(aws --region "$NEBIUS_REGION" --endpoint-url "https://storage.${NEBIUS_REGION}.nebius.cloud" s3 cp --only-show-errors)
"${aws_storage[@]}" "${RUN_ROOT%/}/manifest.json" "$stage/manifest.json"
python3 - "$stage/manifest.json" <<'PY' > "$stage/.image-list"
import json, sys
from pathlib import Path
cases = json.loads(Path("prompts.json").read_text())
manifest = json.loads(Path(sys.argv[1]).read_text())
actual = [(row["id"], row["file"], row["prompt"], row["seed"]) for row in manifest["images"]]
expected = [(c["id"], "images/" + c["id"] + ".png", c["prompt"], c["seed"]) for c in cases]
if actual != expected:
    raise ValueError("Manifest does not match prompts.json")
for _, filename, _, _ in actual:
    print(filename)
PY
while IFS= read -r image; do
  "${aws_storage[@]}" "${RUN_ROOT%/}/$image" "$stage/$image"
done < "$stage/.image-list"
python3 - "$stage" <<'PY'
import hashlib, json, struct, sys
from pathlib import Path
root = Path(sys.argv[1])
for item in json.loads((root / "manifest.json").read_text())["images"]:
    data = (root / item["file"]).read_bytes()
    if data[:8] != b"\x89PNG\r\n\x1a\n" or struct.unpack(">II", data[16:24]) != (512, 512):
        raise ValueError("Invalid PNG dimensions: " + item["file"])
    if hashlib.sha256(data).hexdigest() != item["sha256"]:
        raise ValueError("Checksum mismatch: " + item["file"])
    print(f"{item['file']} 512 × 512  {item['sha256']}")
PY
while IFS= read -r image; do
  mv "$stage/$image" "$dest/$image"
done < "$stage/.image-list"
mv "$stage/manifest.json" "$dest/manifest.json"
