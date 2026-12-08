"""Compare the models on the test sets and write runs/results.md and runs/results.json."""
import argparse
import json
from pathlib import Path

import numpy as np

from equi_receipts.metrics import interval, summarize
from equi_receipts.results import load_results

MODELS = {"base": "Qwen3-VL-4B", "finetuned": "Qwen3-VL-4B fine-tuned", "gemini": "Gemini 3.5 Flash"}
DATASETS = {
    "cord": "CORD-v2 test",
    "vn": "Vietnamese receipts, real photos",
    "vn-synthetic": "Vietnamese receipts, synthetic (generated images, secondary)",
}
LABELS = {
    "valid_json": "Valid JSON",
    "item_f1_strict": "Item F1 (exact name, quantity, price)",
    "item_f1_lenient": "Item F1 (similar name)",
    "subtotal_correct": "Subtotal correct",
    "fees_correct": "Tax and fees correct",
    "fees_correct_when_present": "Tax and fees correct, receipts with any",
    "receipt_perfect": "Whole receipt correct",
    "fixes_vs_typing": "Fields to fix vs typing everything (lower is better)",
}


def percent(value, samples):
    low, high = interval(samples)
    return f"{value:.1%} [{low:.1%}, {high:.1%}]"


def evaluate(runs, data):
    results = {m: load_results(runs, m, data) for m in MODELS}
    summaries = {m: summarize([r["score"] for r in rs]) for m, rs in results.items()}
    title = DATASETS.get(data.parent.name, data.parent.name)
    lines = [f"### {title} ({len(results['base'])} receipts)", "", "| Metric | " + " | ".join(MODELS.values()) + " |", "|---" * (len(MODELS) + 1) + "|"]
    for metric, label in LABELS.items():
        lines.append(f"| {label} | " + " | ".join(percent(*summaries[m][metric]) for m in MODELS) + " |")
    seconds = {m: np.percentile([r["reply"]["seconds"] for r in rs], [50, 95]) for m, rs in results.items()}
    lines.append("| Seconds per receipt, p50 / p95 | " + " | ".join(f"{a:.1f} / {b:.1f}" for a, b in seconds.values()) + " |")
    lines += ["", "Difference in exact item F1, paired by receipt:", ""]
    record = {
        m: {k: {"value": v, "ci95": interval(s)} for k, (v, s) in summaries[m].items()} | {"seconds_p50_p95": list(seconds[m])}
        for m in MODELS
    }
    tuned, tuned_samples = summaries["finetuned"]["item_f1_strict"]
    for other in ("base", "gemini"):
        value, samples = summaries[other]["item_f1_strict"]
        low, high = interval(tuned_samples - samples)
        lines.append(f"- Fine-tuned minus {MODELS[other]}: {100 * (tuned - value):+.1f} points [{100 * low:+.1f}, {100 * high:+.1f}]")
        record[f"finetuned_minus_{other}"] = {"value": tuned - value, "ci95": [low, high]}
    over = sum(r["reply"]["over_app_limit"] for r in results["gemini"])
    lines += ["", f"Gemini used more than the app's 2048 output tokens on {over} of {len(results['gemini'])} receipts. The app would have cut those replies short.", ""]
    record["gemini_over_app_limit"] = over
    return lines, record


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("data", nargs="*", type=Path, default=[Path("data") / name / "test" for name in DATASETS])
    parser.add_argument("--runs", type=Path, default=Path("runs"))
    args = parser.parse_args()
    text, records = ["Brackets are 95% bootstrap intervals over receipts.", ""], {}
    for data in args.data:
        if not (data / "manifest.jsonl").exists():
            text += [f"**Not included: {DATASETS.get(data.parent.name, data.parent.name)}.** There is no {data.parent.name}/{data.name}/manifest.jsonl yet.", ""]
            continue
        lines, records[data.parent.name] = evaluate(args.runs, data)
        text += lines
    if not records:
        raise SystemExit("None of the test sets exist. Run prepare_cord.py first.")
    (args.runs / "results.md").write_text("\n".join(text), encoding="utf-8")
    (args.runs / "results.json").write_text(json.dumps(records, indent=2))
    print("\n".join(text))


if __name__ == "__main__":
    main()
