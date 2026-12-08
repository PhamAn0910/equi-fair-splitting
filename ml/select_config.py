"""Pick the fine-tuned run with the best strict item F1 on validation."""
import argparse
import json
from pathlib import Path

from equi_receipts.metrics import summarize
from equi_receipts.results import load_results


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("candidates", nargs="+", help="run names, for example r8-t768 r16-t768")
    parser.add_argument("--data", type=Path, default=Path("data/cord/validation"))
    parser.add_argument("--runs", type=Path, default=Path("runs"))
    args = parser.parse_args()
    if args.data.name == "test":
        parser.error("never select on a test set")
    if list((args.runs / "predictions").glob("finetuned/*-test.jsonl")):
        parser.error("the selected model has already run on a test set, so the choice is final")

    table = {}
    for run in args.candidates:
        summary = summarize([r["score"] for r in load_results(args.runs, run, args.data)], resamples=1)
        table[run] = {metric: round(value, 4) for metric, (value, _) in summary.items()}
    best = max(table, key=lambda run: table[run]["item_f1_strict"])
    config = json.loads((args.runs / best / "config.json").read_text())
    selected = {"run": best, "max_image_tokens": config["max_image_tokens"], "validation": table}
    (args.runs / "selected.json").write_text(json.dumps(selected, indent=2))
    print(json.dumps(selected, indent=2))


if __name__ == "__main__":
    main()
