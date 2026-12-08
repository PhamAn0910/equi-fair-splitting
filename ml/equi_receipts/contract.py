"""The contract of api/scan-receipt.ts: prompt, JSON parsing and normalization."""
import json
import math
import re
from pathlib import Path

PROMPT = (Path(__file__).parent / "prompt.txt").read_text(encoding="utf-8")
FEES = ("tax", "tip", "service_charge", "discount")


def target_text(target):
    """The exact answer the model is trained to write."""
    return json.dumps(target, ensure_ascii=False, separators=(", ", ": "))


def number(value, default=0.0):
    """parseFloat-like: reads a leading number and returns default for anything else."""
    if isinstance(value, bool):
        return default
    if isinstance(value, str):
        match = re.match(r"\s*[+-]?(\d+\.?\d*|\.\d+)", value)
        value = float(match.group()) if match else default
    if isinstance(value, (int, float)) and math.isfinite(value):
        return float(value)
    return default


def parse_response(text):
    """Return (receipt, None) or (None, reason).

    Finds the JSON object the way callQwen does, so a Markdown fence is accepted for
    every model. Unlike the app, a reply without an items list or a fees object counts as invalid.
    """
    match = re.search(r"\{[\s\S]*\}", text or "")
    if not match:
        return None, "no JSON object"
    try:
        raw = json.loads(match.group())
    except (json.JSONDecodeError, RecursionError):
        return None, "malformed JSON"
    items = raw.get("items")
    if not isinstance(items, list) or not all(isinstance(i, dict) for i in items):
        return None, "items is not a list of objects"
    if not isinstance(raw.get("fees"), dict):
        return None, "fees is not an object"
    return normalize(raw), None


def normalize(raw):
    """Port of processAIResponse."""
    items = [
        {
            "name": str(i.get("name") or "Unknown Item"),
            "price": number(i.get("price")),
            # The app uses a numeric quantity as is, and 1 when a string is not a number.
            "quantity": number(i["quantity"])
            if isinstance(i.get("quantity"), (int, float))
            else float(int(number(i.get("quantity")))) or 1.0,
        }
        for i in raw["items"]
    ]
    fees = {k: number(raw["fees"].get(k)) for k in FEES}
    subtotal = number(raw.get("subtotal")) or items_total(items)
    return {"items": items, "fees": fees, "subtotal": subtotal}


def items_total(items):
    return sum(i["price"] * i["quantity"] for i in items)
