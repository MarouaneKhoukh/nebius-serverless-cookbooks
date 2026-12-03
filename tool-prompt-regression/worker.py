"""Run both prompts on the same cases. The single writer checkpoints one paired batch at a time."""
import gzip
import hashlib
import json
import os
from pathlib import Path
import time
from urllib.parse import urlsplit

MODEL = "Qwen/Qwen3-4B-Instruct-2507"
REV = "cdbee75f17c01a7cc42f958dc650907174af0554"
IMAGE = "vllm/vllm-openai:v0.19.1"
BATCH = 32
VARIANTS = ("current", "candidate")
HERE = Path(__file__).resolve().parent


def sha(data):
    return hashlib.sha256(data).hexdigest()


def lines(rows):
    return "".join(json.dumps(row, ensure_ascii=False) + "\n" for row in rows).encode()


def conversation(case, instruction):
    payload = {"request": case["request"], "tools": [
        {"number": i, **tool} for i, tool in enumerate(case["tools"], start=1)]}
    return [{"role": "system", "content": instruction}, {"role": "user", "content": json.dumps(payload, ensure_ascii=False)}]


def decode(case, text):
    token = text.strip()
    for i, tool in enumerate(case["tools"], start=1):
        if token == str(i):
            return tool["name"]
    return None


class Storage:
    def __init__(self, uri):
        import boto3
        target = urlsplit(uri)
        if target.scheme != "s3" or not target.netloc or not target.path.strip("/"):
            raise ValueError("RUN_ROOT must include an S3 bucket and a recipe-specific prefix")
        self.client = boto3.client("s3", endpoint_url=os.environ["S3_ENDPOINT_URL"])
        self.bucket = target.netloc
        self.prefix = target.path.strip("/") + "/"

    def get(self, key):
        from botocore.exceptions import ClientError
        try:
            return self.client.get_object(Bucket=self.bucket, Key=self.prefix + key)["Body"].read()
        except ClientError as exc:
            code = exc.response["Error"]["Code"]
            if code in ("NoSuchKey", "404", "NotFound"):
                return None
            raise RuntimeError(f"Object Storage read failed ({code})") from None

    def put(self, key, value):
        self.client.put_object(Bucket=self.bucket, Key=self.prefix + key, Body=value)


def validate_batch(rows, cases):
    if [row["id"] for row in rows] != [c["id"] for c in cases]:
        raise ValueError("Saved batch IDs differ from the input")
    for row, case in zip(rows, cases):
        for variant in VARIANTS:
            if row[variant]["tool"] != decode(case, row[variant]["raw"]):
                raise ValueError("Saved tool differs from the model response")


def evaluate(cases, prompts, store, signature, predictor_factory):
    manifest = json.dumps(signature, sort_keys=True).encode()
    saved = store.get("run.json")
    if saved is None:
        store.put("run.json", manifest)
    elif saved != manifest:
        raise ValueError("Data, prompts, model, or worker changed. Choose a new output prefix.")
    predictor = None
    all_rows = []
    reused = 0
    for start in range(0, len(cases), BATCH):
        batch = cases[start:start + BATCH]
        key = f"batches/{start:06}.jsonl"
        checkpoint = store.get(key)
        if checkpoint is not None:
            rows = [json.loads(line) for line in checkpoint.splitlines()]
            validate_batch(rows, batch)
            reused += len(rows)
        else:
            if predictor is None:
                predictor = predictor_factory()
            rows = [{"id": c["id"]} for c in batch]
            for variant in VARIANTS:
                answers = predictor([conversation(c, prompts[variant]) for c in batch])
                for row, case, answer in zip(rows, batch, answers, strict=True):
                    row[variant] = {"raw": answer, "tool": decode(case, answer)}
            validate_batch(rows, batch)
            store.put(key, lines(rows))
        all_rows.extend(rows)
        print(f"{len(all_rows)}/{len(cases)} paired cases saved ({reused} reused)", flush=True)
    for variant in VARIANTS:
        store.put(variant + ".jsonl", lines({"id": row["id"], **row[variant]} for row in all_rows))
    return {"paired": len(cases), "new": len(cases) - reused, "reused": reused}


def load_qwen():
    from vllm import LLM, SamplingParams
    model = LLM(model=MODEL, revision=REV, tokenizer_revision=REV, dtype="bfloat16",
                max_model_len=8192, max_num_seqs=16, gpu_memory_utilization=0.8, seed=42)
    params = SamplingParams(temperature=0, max_tokens=8, seed=42)
    def predict(messages):
        return [r.outputs[0].text for r in model.chat(messages, sampling_params=params, use_tqdm=False)]
    return predict


def main():
    started = time.monotonic()
    store = Storage(os.environ["RUN_ROOT"])
    expected = os.environ["INPUT_SHA256"]
    compressed = store.get("inputs/" + expected + ".jsonl.gz")
    if compressed is None or sha(compressed) != expected:
        raise ValueError("Upload the exact input file before running the Job")
    cases = [json.loads(line) for line in gzip.decompress(compressed).splitlines()]
    if not cases or len({r["id"] for r in cases}) != len(cases):
        raise ValueError("Expected distinct input IDs")
    prompts = {v: (HERE / "prompts" / (v + ".txt")).read_text().strip() for v in VARIANTS}
    signature = dict(input=expected, model=MODEL, revision=REV, image=IMAGE, worker=sha(Path(__file__).read_bytes()),
                     prompts=prompts, batch=BATCH)
    result = evaluate(cases, prompts, store, signature, load_qwen)
    result["worker_seconds"] = round(time.monotonic() - started, 2)
    store.put("finished.json", json.dumps(result).encode())
    print(json.dumps(result), flush=True)


if __name__ == "__main__":
    main()
