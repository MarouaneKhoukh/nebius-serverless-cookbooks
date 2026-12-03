"""Compare two tool selectors on exactly the same labelled requests."""
import argparse
import base64
from collections import Counter
import csv
import gzip
from html import escape
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent
VARIANTS = ("current", "candidate")
OUTCOMES = {(True, True): "both correct", (False, False): "both wrong",
            (False, True): "fixed", (True, False): "regressed"}


def keyed(path):
    opener = gzip.open if path.suffix == ".gz" else open
    rows = {}
    with opener(path, "rt", encoding="utf-8") as stream:
        for line in stream:
            row = json.loads(line)
            if row["id"] in rows:
                raise ValueError(f"Duplicate ID in {path.name}: {row['id']}")
            rows[row["id"]] = row
    if not rows:
        raise ValueError(f"Empty file: {path.name}")
    return rows


def score(cases, predictions):
    counts = dict.fromkeys(OUTCOMES.values(), 0)
    invalid = dict.fromkeys(VARIANTS, 0)
    confusions = {v: Counter() for v in VARIANTS}
    details = []
    for variant in VARIANTS:
        if predictions[variant].keys() != cases.keys():
            raise ValueError(f"{variant} must contain exactly one prediction for every input ID")
    for key, case in cases.items():
        expected = case["expected"]
        menu = {tool["name"] for tool in case["tools"]}
        if expected not in menu:
            raise ValueError(f"Reference tool missing from menu for {key}")
        row = {k: case[k] for k in ("id", "server", "request", "expected")}
        for v in VARIANTS:
            tool = predictions[v][key]["tool"]
            if tool is not None and not isinstance(tool, str):
                raise ValueError(f"Malformed prediction in {v} for {key}")
            if tool not in menu:
                invalid[v] += 1
            row[v] = tool or "(invalid)"
            if tool != expected:
                confusions[v][expected, row[v]] += 1
        outcome = OUTCOMES[row["current"] == expected, row["candidate"] == expected]
        counts[outcome] += 1
        details.append(dict(row, outcome=outcome))
    correct = {"current": counts["both correct"] + counts["regressed"],
               "candidate": counts["both correct"] + counts["fixed"]}
    n = len(cases)
    summary = dict(cases=n, correct=correct, accuracy_percent={v: round(100*k/n, 3) for v,k in correct.items()},
                   delta_pp=round(100*(counts["fixed"]-counts["regressed"])/n, 3),
                   outcomes=counts, invalid=invalid,
                   confusions={v: [dict(expected=a, predicted=b, count=k) for (a,b),k in c.most_common()]
                               for v,c in confusions.items()})
    return summary, details


def save(summary, rows, output):
    output.mkdir(parents=True, exist_ok=True)
    (output / "summary.json").write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")
    changes = [r for r in rows if r["current"] != r["candidate"]]
    with (output / "changes.csv").open("w", newline="", encoding="utf-8") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(rows[0]), lineterminator="\n")
        writer.writeheader()
        for r in changes:
            writer.writerow({k: ("'" + v if v.lstrip().startswith(("=", "+", "-", "@")) else v) for k,v in r.items()})
    def cards(subset):
        return "".join("<li><p>" + escape(r["request"]) + "</p><small>Reference: " + escape(r["expected"])
                       + "<br>Current: " + escape(r["current"]) + "<br>Candidate: " + escape(r["candidate"])
                       + "</small></li>" for r in subset)
    logo = base64.b64encode((ROOT / "assets/nebius-logo.svg").read_bytes()).decode()
    html = ['<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">',
            '<title>Tool selection review</title><style>body{font:17px/1.5 system-ui;color:#142633;background:#fbfaf5;margin:0 auto;padding:2rem;max-width:58rem} header{display:flex;align-items:center;gap:1rem;border-bottom:1px solid #ccd2cd;padding:1rem 0}h1,h2{line-height:1.15}li{padding:.5em 0;overflow-wrap:anywhere}p{margin:.3rem 0}small{color:#40545b}</style>',
            f'<header><img width="100" alt="Nebius" src="data:image/svg+xml;base64,{logo}"><small>Powered by Nebius Serverless AI</small></header>',
            '<main><h1>Which tool choices changed?</h1>',
            f'<p>{summary["cases"]:,} requests · exact match against the recorded tool</p>',
            f'<h2>{summary["outcomes"]["fixed"]} fixed · {summary["outcomes"]["regressed"]} regressed</h2>',
            f'<p>Correct tool choices: {summary["correct"]["current"]:,} with the current prompt, {summary["correct"]["candidate"]:,} with the candidate.</p>',
            '<p>' + ' · '.join(f'{k}: {summary["outcomes"][k]:,}' for k in ('both correct', 'both wrong')) + '</p>',
            f'<p>Invalid answers: {summary["invalid"]["current"]} current, {summary["invalid"]["candidate"]} candidate.</p>']
    for outcome, heading in (("regressed","Previously correct, now wrong"),("fixed","Previously wrong, now correct")):
        subset = sorted((r for r in changes if r["outcome"] == outcome),
                        key=lambda r: (r["candidate"] == "(invalid)", len(r["request"])))
        html += [f'<h2>{heading} ({len(subset)})</h2>', '<ol>'+cards(subset)+'</ol>' if subset else '<p>None.</p>']
    for v in VARIANTS:
        html.append('<h2>Most frequent mix-ups · ' + v + '</h2><ol>')
        for c in summary["confusions"][v][:5]:
            html.append('<li>' + escape(c["expected"]) + ' → ' + escape(c["predicted"]) + f' ({c["count"]})</li>')
        html.append('</ol>')
    html += ['</main></html>']
    (output / "report.html").write_text("\n".join(html), encoding="utf-8")


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--cases", type=Path, default=ROOT/"data/cases.jsonl.gz")
    for v in VARIANTS:
        p.add_argument("--"+v, type=Path, required=True)
    p.add_argument("--output", type=Path, default=Path("report"))
    args = p.parse_args()
    summary, rows = score(keyed(args.cases), {v: keyed(getattr(args,v)) for v in VARIANTS})
    save(summary, rows, args.output)
    print(f'{summary["cases"]} requests · {summary["correct"]} correct · {summary["delta_pp"]:+g} percentage points')
    print(f'{summary["outcomes"]}\nOpen {args.output / "report.html"}')


if __name__ == "__main__":
    main()
