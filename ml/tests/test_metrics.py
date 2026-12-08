import copy

import pytest

from equi_receipts.metrics import interval, score_receipt, summarize

GOLD = {
    "items": [{"name": "Phở bò", "price": 65000, "quantity": 2}, {"name": "Trà đá", "price": 5000, "quantity": 1}],
    "fees": {"tax": 10800, "tip": 0, "service_charge": 0, "discount": 0},
    "subtotal": 135000,
}


def changed(edit):
    pred = copy.deepcopy(GOLD)
    edit(pred)
    return score_receipt(GOLD, pred)


def test_perfect_prediction():
    score = changed(lambda p: p["items"].reverse())
    assert score["perfect"] and score["fixes"] == 0 and score["tp_strict"] == 2
    assert score["manual"] == 6  # 2 names, 2 prices, 1 quantity above 1, 1 fee


def test_invalid_json_costs_as_much_as_typing_everything():
    score = score_receipt(GOLD, None)
    assert score["fixes"] == score["manual"] and not score["perfect"] and not score["fees"]


def test_lost_diacritics_fail_the_exact_match():
    score = changed(lambda p: p["items"][0].update(name="Pho bo"))
    assert score["tp_strict"] == 1 and score["fixes"] == 1 and not score["perfect"]


def test_case_and_punctuation_do_not_matter():
    assert changed(lambda p: p["items"][0].update(name="PHỞ-BÒ ."))["perfect"]


def test_thousands_separator_error():
    score = changed(lambda p: p["items"][0].update(price=65))
    assert score["tp_lenient"] == 1 and score["fixes"] == 1


def test_missing_and_extra_items():
    assert changed(lambda p: p["items"].pop(0))["fixes"] == 3
    assert changed(lambda p: p["items"].append({"name": "Tổng", "price": 1, "quantity": 1}))["fixes"] == 1


def test_either_subtotal_definition_is_accepted():
    gold = copy.deepcopy(GOLD) | {"subtotal": 120000}
    assert score_receipt(gold, gold)["subtotal"] and score_receipt(gold, GOLD)["subtotal"]
    assert not score_receipt(gold, copy.deepcopy(GOLD) | {"subtotal": 1})["subtotal"]


def test_summary_and_interval():
    summary = summarize([changed(lambda p: None), score_receipt(GOLD, None)], resamples=2000)
    assert summary["item_f1_strict"][0] == pytest.approx(2 * 2 / (4 + 2))
    assert summary["fixes_vs_typing"][0] == pytest.approx(0.5)
    assert interval(summary["valid_json"][1]) == (0, 1)
