"""Per-receipt scores and their bootstrap intervals."""
import unicodedata
from difflib import SequenceMatcher

import numpy as np
from scipy.optimize import linear_sum_assignment

from .contract import FEES, items_total

MONEY_TOLERANCE = 1.0  # one rupiah or dong, to absorb rounding in price = line / quantity


def name_key(name):
    """Ignore case, spaces and punctuation, but keep diacritics."""
    text = unicodedata.normalize("NFC", name).casefold()
    return "".join(c for c in text if c.isalnum() or unicodedata.combining(c)) or text.strip()


def same_money(a, b):
    return abs(a - b) <= MONEY_TOLERANCE


def compare_items(gold, pred):
    """Return (name similarity, quantity ok, price ok)."""
    a, b = name_key(gold["name"]), name_key(pred["name"])
    similarity = 1.0 if a == b else min(SequenceMatcher(None, a, b, autojunk=False).ratio(), 0.999)
    quantity = abs(gold["quantity"] - pred["quantity"]) < 0.001
    price = same_money(gold["price"], pred["price"]) or (
        quantity and same_money(gold["price"] * gold["quantity"], pred["price"] * pred["quantity"])
    )
    return similarity, quantity, price


def fields_to_type(item):
    """Name and price, plus quantity when it is not the default of 1."""
    return 2 + (item["quantity"] != 1)


def score_receipt(gold, pred):
    """Score one receipt. pred is None when the reply was not valid JSON."""
    golds = gold["items"]
    preds = pred["items"] if pred else []
    manual = sum(map(fields_to_type, golds)) + sum(gold["fees"][k] != 0 for k in FEES)
    has_fees = any(gold["fees"][k] for k in FEES)
    score = {"valid": pred is not None, "n_gold": len(golds), "n_pred": len(preds), "manual": manual, "has_fees": has_fees}
    if pred is None:
        return score | {"tp_strict": 0, "tp_lenient": 0, "subtotal": False, "fees": False, "perfect": False, "fixes": manual}

    pairs = [[compare_items(g, p) for p in preds] for g in golds]

    def matches(threshold):
        if not golds or not preds:
            return 0
        hit = np.array([[s >= threshold and q and m for s, q, m in row] for row in pairs], dtype=int)
        return int(hit[linear_sum_assignment(-hit)].sum())

    # Cheapest way to repair the item list: edit a matched row, type a missing one, delete an extra one.
    n, m = len(golds), len(preds)
    cost = np.zeros((n + m, n + m))
    for i, g in enumerate(golds):
        cost[i, :m] = [(s < 1) + (not q) + (not p) for s, q, p in pairs[i]]
        cost[i, m:] = fields_to_type(g)
    cost[n:, :m] = 1
    item_fixes = int(cost[linear_sum_assignment(cost)].sum())

    wrong_fees = sum(not same_money(gold["fees"][k], pred["fees"][k]) for k in FEES)
    # The prompt defines the subtotal both as the printed line and as the item sum, so accept either.
    subtotal = any(same_money(pred["subtotal"], s) for s in (gold["subtotal"], items_total(golds)))
    strict = matches(1)
    return score | {
        "tp_strict": strict,
        "tp_lenient": matches(0.8),
        "subtotal": subtotal,
        "fees": wrong_fees == 0,
        "perfect": strict == n == m and wrong_fees == 0 and subtotal,
        "fixes": item_fixes + wrong_fees,
    }


def _ratio(top, bottom):
    return np.divide(top, bottom, out=np.zeros_like(top, dtype=float), where=bottom > 0)


# Each metric is a ratio of sums over receipts, so a resample only needs the two sums.
METRICS = {
    "valid_json": lambda s: (s["valid"], 1),
    "item_f1_strict": lambda s: (2 * s["tp_strict"], s["n_gold"] + s["n_pred"]),
    "item_f1_lenient": lambda s: (2 * s["tp_lenient"], s["n_gold"] + s["n_pred"]),
    "subtotal_correct": lambda s: (s["subtotal"], 1),
    "fees_correct": lambda s: (s["fees"], 1),
    "fees_correct_when_present": lambda s: (s["fees"] and s["has_fees"], s["has_fees"]),
    "receipt_perfect": lambda s: (s["perfect"], 1),
    "fixes_vs_typing": lambda s: (s["fixes"], s["manual"]),
}


def summarize(scores, resamples=10_000, seed=0):
    """Return {metric: (value, bootstrap samples)}. One seed means one set of resamples, so models can be paired."""
    n = len(scores)
    picks = np.random.default_rng(seed).integers(0, n, (resamples, n))
    result = {}
    for metric, parts in METRICS.items():
        top, bottom = np.array([parts(s) for s in scores], dtype=float).T
        value = float(_ratio(top.sum(keepdims=True), bottom.sum(keepdims=True))[0])
        result[metric] = (value, _ratio(top[picks].sum(1), bottom[picks].sum(1)))
    return result


def interval(samples):
    low, high = np.percentile(samples, [2.5, 97.5])
    return float(low), float(high)
