# Where the requests come from

The bundled file is a derived evaluation slice of [Agent-Ark/Toucan-1.5M](https://huggingface.co/datasets/Agent-Ark/Toucan-1.5M/tree/0df3cf37f2abefb380370cfb02eabea2a35ae782/Kimi-K2), licensed under [Apache 2.0](LICENSE). Toucan uses model-generated requests and tool-use trajectories. The reference is the recorded tool name, so an alternative sensible tool can still receive a zero.

We selected 2,000 distinct requests from the first six Kimi-K2 shards. Each has one MCP server, one intended tool matching the tool observed in the trajectory, and a menu of distinct choices. The bundled slice spans 30 server labels and 100 reference tool names. We kept everyday tasks such as calendar, travel and weather lookups. The selectors only see the question and the menu. Each request has a stable menu order, shared by both prompts. We shorten descriptions to 300 characters. This is a slice for comparing prompts, with no claim that the upstream examples were excluded from model training.

To reproduce the slice, run from the recipe folder in Bash. PyArrow is needed only for this optional step.

```bash
python3 -m venv .venv
.venv/bin/pip install pyarrow==26.0.1
mkdir -p source-shards
revision=0df3cf37f2abefb380370cfb02eabea2a35ae782
for i in 0 1 2 3 4 5; do
  file="train-0000${i}-of-00040.parquet"
  curl -fL "https://huggingface.co/datasets/Agent-Ark/Toucan-1.5M/resolve/$revision/Kimi-K2/$file" -o "source-shards/$file"
done
.venv/bin/python scripts/select_cases.py source-shards/*.parquet --output rebuilt.jsonl.gz
```

The SHA-256 of the **decompressed JSONL** is `48d97b664fff2b8b7d80e1be0fd0b19cbca455258d70e8e2487235e8c0abe75c`. Only the compact slice is needed to run the cookbook.
