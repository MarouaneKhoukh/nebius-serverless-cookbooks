"""Rebuild the bundled held-out slice. Requires pyarrow and the pinned shards."""
import argparse
from collections import Counter
import gzip
import hashlib
import json
from pathlib import Path
import re

import pyarrow.parquet as pq

REVISION = "0df3cf37f2abefb380370cfb02eabea2a35ae782"
DOMAIN = re.compile(r"weather|forecast|dictionary|calculator|math|cooking|time server|time mcp|mytime|calendar|airbnb|tourism|travel|food tracker|steam statistics|boardgame|pokémon|pokemon|figma|pinterest|mediawiki|music|lyrics|transit|book search|unit converter|korea tour|bus route", re.I)
COLUMNS = ["uuid", "question", "subset_name", "messages", "available_tools", "target_tools", "metadata"]


def select(row):
    if row["subset_name"] != "single-turn-original":
        return
    servers = json.loads(row["metadata"])["mcp_servers"]
    if len(servers) != 1 or not DOMAIN.search(servers[0]["server_name"]):
        return
    targets = row["target_tools"].strip()
    if not targets or "," in targets:
        return
    messages = json.loads(row["messages"])
    names = {m["function_call"]["name"] for m in messages if m.get("function_call")}
    if len(names) != 1:
        return
    gold = names.pop()
    if gold != targets and not gold.endswith("-" + targets):
        return
    tools = [{"name": t["function"]["name"], "description": (t["function"].get("description") or "")[:300]}
             for t in json.loads(row["available_tools"])]
    menu = {t["name"] for t in tools}
    if not 2 <= len(menu) <= 24 or len(menu) != len(tools) or gold not in menu:
        return
    question = row["question"].strip()
    if not question or len(question) > 2000 or gold.casefold() in question.casefold():
        return
    tools.sort(key=lambda t: hashlib.sha256((row["uuid"] + t["name"]).encode()).hexdigest())
    return dict(id=row["uuid"], request=question, tools=tools, expected=gold,
                server=servers[0]["server_name"])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("shards", type=Path, nargs="+")
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    unique = {}
    for path in sorted(args.shards):
        for batch in pq.ParquetFile(path).iter_batches(columns=COLUMNS, batch_size=128):
            for row in batch.to_pylist():
                case = select(row)
                if case:
                    unique.setdefault(" ".join(case["request"].casefold().split()), case)
    cases = sorted(unique.values(), key=lambda x: x["id"])[:2000]
    if not cases:
        raise SystemExit("No matching cases")
    raw = "".join(json.dumps(c, ensure_ascii=False) + "\n" for c in cases).encode()
    args.output.write_bytes(gzip.compress(raw, mtime=0))
    print(len(cases), "cases,", len(Counter(c["server"] for c in cases)), "server labels; sha256 of JSONL:", hashlib.sha256(raw).hexdigest())


if __name__ == "__main__":
    main()
