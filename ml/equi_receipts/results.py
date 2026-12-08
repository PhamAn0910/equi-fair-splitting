from .contract import parse_response
from .data import load_dataset, read_jsonl
from .metrics import score_receipt


def load_results(runs, model, data):
    """Join a dataset with one model's predictions and score every receipt."""
    path = runs / "predictions" / model / f"{data.parent.name}-{data.name}.jsonl"
    if not path.exists():
        raise SystemExit(f"Missing {path}. Run: python predict.py {model} {data}")
    predictions = {p["id"]: p for p in read_jsonl(path)}
    rows = load_dataset(data)
    missing = [r["id"] for r in rows if r["id"] not in predictions]
    if missing:
        raise SystemExit(f"{path} lacks {len(missing)} receipts. Run: python predict.py {model} {data}")
    results = []
    for row in rows:
        reply = predictions[row["id"]]
        parsed, error = parse_response(reply["text"])
        results.append(row | {"reply": reply, "parsed": parsed, "error": error, "score": score_receipt(row["target"], parsed)})
    return results
