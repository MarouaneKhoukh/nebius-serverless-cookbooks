"""Run the bundled ComfyUI API graph once for each prompt and save each PNG to S3."""
import copy
import hashlib
import io
import json
import os
import re
import subprocess
import sys
import time
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.parse import urlsplit
from urllib.request import Request, urlopen

RECIPE = Path(__file__).resolve().parent
COMFY_REVISION = "72212fef660bcd7d9702fa52011d089c027a64d8"
MODEL = "stabilityai/sdxl-turbo"
MODEL_REVISION = "71153311d3dbb46851df1931d3ca6e939de83304"
MODEL_FILE = "sd_xl_turbo_1.0_fp16.safetensors"
MODEL_SHA256 = "e869ac7d6942cb327d68d5ed83a40447aadf20e0c3358d98b2cc9e270db0da26"
BASE_URL = "http://127.0.0.1:8188"


def make_graphs(template, prompts):
    if not prompts:
        raise ValueError("At least one prompt is required")
    graphs = {}
    for case in prompts:
        name, seed, prompt = case["id"], case["seed"], case["prompt"]
        if not re.fullmatch(r"[a-z0-9][a-z0-9-]{0,63}", name) or name in graphs:
            raise ValueError(f"Invalid or duplicate prompt ID: {name}")
        if type(seed) is not int or not 0 <= seed < 2**64 or not isinstance(prompt, str) or not prompt.strip():
            raise ValueError(f"Invalid seed or prompt for {name}")
        graph = copy.deepcopy(template)
        graph["6"]["inputs"]["text"] = prompt
        graph["13"]["inputs"]["noise_seed"] = seed
        graph["27"]["inputs"]["filename_prefix"] = name
        graphs[name] = graph
    return graphs


def fingerprint(graph):
    encoded = json.dumps([COMFY_REVISION, MODEL_SHA256, graph], separators=(",", ":"), sort_keys=True)
    return hashlib.sha256(encoded.encode()).hexdigest()


def inspect_png(data, graph):
    from PIL import Image

    with Image.open(io.BytesIO(data)) as im:
        im.load()
        if im.format != "PNG" or im.size != (512, 512):
            raise ValueError("Expected a 512 × 512 PNG")
        if json.loads(im.info["prompt"]) != graph:
            raise ValueError("PNG embeds a different ComfyUI prompt graph")
    return hashlib.sha256(data).hexdigest()


def install_model():
    from huggingface_hub import hf_hub_download

    checkpoint = Path("models/checkpoints/SDXL-TURBO") / MODEL_FILE
    cache = hf_hub_download(repo_id=MODEL, revision=MODEL_REVISION, filename=MODEL_FILE)
    digest = hashlib.sha256()
    with open(cache, "rb") as stored:
        for chunk in iter(lambda: stored.read(8 * 1024 * 1024), b""):
            digest.update(chunk)
    if digest.hexdigest() != MODEL_SHA256:
        raise ValueError("Model checksum mismatch")
    checkpoint.parent.mkdir(parents=True, exist_ok=True)
    checkpoint.unlink(missing_ok=True)
    checkpoint.symlink_to(Path(cache).resolve())


def api(path, payload=None):
    body = json.dumps(payload).encode() if payload is not None else None
    request = Request(BASE_URL + path, data=body, headers={"Content-Type": "application/json"})
    try:
        with urlopen(request, timeout=15) as response:
            return json.load(response)
    except HTTPError as exc:
        raise RuntimeError(f"ComfyUI {path} returned {exc.code}: {exc.read().decode()[:2000]}") from exc


def check_process(process):
    if process.poll() is not None:
        raise RuntimeError(f"ComfyUI exited with status {process.returncode}")


def wait_ready(process):
    for _ in range(180):
        check_process(process)
        try:
            api("/system_stats")
            return
        except URLError:
            time.sleep(1)
    raise TimeoutError("ComfyUI startup exceeded three minutes")


def render(graph, process, output):
    prompt_id = api("/prompt", {"prompt": graph})["prompt_id"]
    for _ in range(600):
        check_process(process)
        entry = api("/history/" + prompt_id).get(prompt_id)
        if entry:
            if entry["status"]["status_str"] != "success":
                raise RuntimeError(f"ComfyUI execution failed: {entry['status']['messages']}")
            images = entry["outputs"]["27"]["images"]
            if len(images) != 1 or images[0]["type"] != "output":
                raise ValueError("Expected one saved ComfyUI output")
            result = output / images[0]["subfolder"] / images[0]["filename"]
            return result.read_bytes()
        time.sleep(1)
    raise TimeoutError("ComfyUI did not finish this image within ten minutes")


def saved_result(s3, bucket, key, graph):
    try:
        obj = s3.get_object(Bucket=bucket, Key=key)
    except s3.exceptions.ClientError as exc:
        if exc.response["Error"]["Code"] in ("NoSuchKey", "404"):
            return None
        raise
    with obj["Body"] as body:
        data = body.read()
    if obj["Metadata"].get("graph") != fingerprint(graph):
        raise ValueError(f"Different graph or model at {key}. Choose a new RUN_ROOT.")
    digest = inspect_png(data, graph)
    if obj["Metadata"].get("sha256") != digest:
        raise ValueError(f"PNG checksum mismatch at {key}")
    return digest


def main():
    import boto3

    root = urlsplit(os.environ["RUN_ROOT"])
    prefix = root.path.strip("/")
    if root.scheme != "s3" or not root.netloc or not prefix or root.query or root.fragment:
        raise ValueError("RUN_ROOT must be s3://bucket/nonempty-prefix")
    s3 = boto3.client("s3", endpoint_url=os.environ["S3_ENDPOINT_URL"])
    template = json.loads((RECIPE / "workflow-api.json").read_text())
    graphs = make_graphs(template, json.loads((RECIPE / "prompts.json").read_text()))
    output = Path("/tmp/comfy-batch/output")
    rows = []
    process = None
    try:
        for name, graph in graphs.items():
            relpath = f"images/{name}.png"
            key = f"{prefix}/{relpath}"
            digest = saved_result(s3, root.netloc, key, graph)
            reused = digest is not None
            if not reused:
                if process is None:
                    install_model()
                    output.mkdir(parents=True, exist_ok=True)
                    process = subprocess.Popen([sys.executable, "main.py", "--listen", "127.0.0.1",
                                                "--port", "8188", "--disable-auto-launch",
                                                "--disable-all-custom-nodes", "--output-directory", str(output)])
                    wait_ready(process)
                data = render(graph, process, output)
                digest = inspect_png(data, graph)
                s3.put_object(Bucket=root.netloc, Key=key, Body=data, ContentType="image/png",
                              Metadata={"graph": fingerprint(graph), "sha256": digest})
            rows.append({"id": name, "file": relpath, "seed": graph["13"]["inputs"]["noise_seed"],
                         "prompt": graph["6"]["inputs"]["text"], "sha256": digest, "reused": reused})
            print(f"{'Reused' if reused else 'Saved'} {relpath} {digest}", flush=True)
    finally:
        if process is not None:
            process.terminate()
            process.wait(timeout=30)
    manifest = {"model": MODEL, "revision": MODEL_REVISION, "comfyui_revision": COMFY_REVISION, "images": rows}
    s3.put_object(Bucket=root.netloc, Key=f"{prefix}/manifest.json",
                  Body=json.dumps(manifest, indent=2).encode(), ContentType="application/json")
    print(f"Completed {len(rows)} images, reused {sum(r['reused'] for r in rows)}", flush=True)


if __name__ == "__main__":
    main()
