"""Build a review sheet of 30 wrong receipts, then count the causes a person filled in."""
import argparse
import csv
import html
import json
import os
import random
import unicodedata
from collections import Counter
from pathlib import Path

from equi_receipts.metrics import compare_items, name_key, same_money
from equi_receipts.results import load_results

CAUSES = ("blurry", "diacritics", "separator", "discount", "other")
STYLE = (
    "body{font:14px system-ui}section{display:flex;gap:16px;border-top:1px solid #999;padding:16px 0}"
    "img{max-width:420px;max-height:900px;object-fit:contain}pre{white-space:pre-wrap;flex:1}"
)


def plain(name):
    text = unicodedata.normalize("NFD", name_key(name).replace("đ", "d"))
    return "".join(c for c in text if not unicodedata.combining(c))


def hints(row):
    """Guess causes from the JSON alone. Only a person looking at the photo can judge blur."""
    found = ["blurry"] if "blurry" in row["tags"] else []
    if row["parsed"] is None:
        return found + [row["error"]]
    gold, pred = row["target"], row["parsed"]
    pairs = [(g, p) for g in gold["items"] for p in pred["items"]]
    if any(plain(g["name"]) == plain(p["name"]) and name_key(g["name"]) != name_key(p["name"]) for g, p in pairs):
        found.append("diacritics")
    amounts = [(g["price"], p["price"]) for g, p in pairs if compare_items(g, p)[0] >= 0.8]
    amounts.append((gold["subtotal"], pred["subtotal"]))
    if any(a and b and any(abs(a / b / f - 1) < 1e-6 for f in (1000, 100, 0.01, 0.001)) for a, b in amounts):
        found.append("separator")
    if not same_money(gold["fees"]["discount"], pred["fees"]["discount"]):
        found.append("discount")
    return found


def as_html(value):
    return html.escape(json.dumps(value, ensure_ascii=False, indent=1))


def build(args, folder):
    sheet = folder / "review.csv"
    if sheet.exists():
        raise SystemExit(f"{sheet} already exists. Delete it to start the review again.")
    rng = random.Random(0)
    wrong = []
    for data in args.data:
        rows = [r for r in load_results(args.runs, args.model, data) if not r["score"]["perfect"]]
        wrong.append(rng.sample(rows, len(rows)))
    # Take turns between the datasets, so a small one is not crowded out.
    turns = range(max(map(len, wrong)))
    picked = [rows[i] for i in turns for rows in wrong if i < len(rows)][: args.count]

    folder.mkdir(parents=True, exist_ok=True)
    with open(sheet, "w", newline="", encoding="utf-8") as f:
        writer = csv.writer(f)
        writer.writerow(["id", "hints", "cause", "note"])
        writer.writerows([r["id"], ", ".join(hints(r)), "", ""] for r in picked)

    page = [f"<!doctype html><meta charset=utf-8><title>Wrong receipts</title><style>{STYLE}</style>"]
    for r in picked:
        actual = as_html(r["parsed"]) if r["parsed"] else html.escape(f"{r['error']}\n{r['reply']['text']}")
        image = html.escape(os.path.relpath(r["image"], folder.resolve()))
        page.append(
            f"<h2>{html.escape(r['id'])}: {html.escape(', '.join(hints(r)) or 'no hint')}</h2>"
            f'<section><img src="{image}"><pre>Expected\n{as_html(r["target"])}</pre><pre>Model\n{actual}</pre></section>'
        )
    (folder / "review.html").write_text("\n".join(page), encoding="utf-8")
    print(f"{len(picked)} receipts. Open {folder / 'review.html'}, then fill the cause column of {sheet} with: {', '.join(CAUSES)}")


def count(folder):
    with open(folder / "review.csv", encoding="utf-8") as f:
        rows = list(csv.DictReader(f))
    bad = [r["id"] for r in rows if r["cause"].strip() not in CAUSES]
    if bad:
        raise SystemExit(f"Fill the cause column with one of {', '.join(CAUSES)}. Still open: {', '.join(bad)}")
    print("| Cause | Receipts |\n|---|---|")
    for cause, n in Counter(r["cause"].strip() for r in rows).most_common():
        print(f"| {cause} | {n} |")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=["build", "count"])
    parser.add_argument("--model", default="finetuned")
    parser.add_argument("--data", nargs="+", type=Path, default=[Path("data/cord/test"), Path("data/vn/test")])
    parser.add_argument("--runs", type=Path, default=Path("runs"))
    parser.add_argument("--count", type=int, default=30)
    args = parser.parse_args()
    folder = args.runs / "errors" / args.model
    if args.action == "build":
        build(args, folder)
    else:
        count(folder)


if __name__ == "__main__":
    main()
