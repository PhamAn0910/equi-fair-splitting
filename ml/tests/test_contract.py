import re
from pathlib import Path

import pytest

from equi_receipts.contract import PROMPT, parse_response

API = Path(__file__).parents[2] / "api" / "scan-receipt.ts"


@pytest.mark.skipif(not API.exists(), reason="the app source is not next to ml/")
def test_prompt_matches_the_app():
    source = API.read_text(encoding="utf-8")
    assert re.search(r"const PROMPT_TEXT = `(.*?)`;", source, re.S).group(1) == PROMPT


def test_accepts_fenced_json_and_string_numbers():
    text = '```json\n{"items": [{"name": "Tea", "price": "2.5", "quantity": "2"}], "fees": {"tax": null}}\n```'
    receipt, error = parse_response(text)
    assert error is None
    assert receipt == {
        "items": [{"name": "Tea", "price": 2.5, "quantity": 2.0}],
        "fees": {"tax": 0, "tip": 0, "service_charge": 0, "discount": 0},
        "subtotal": 5.0,
    }


@pytest.mark.parametrize("text", ["", "sorry", '{"items": [', '{"items": {}, "fees": {}}', '{"items": [1], "fees": {}}', '{"items": []}'])
def test_rejects_bad_replies(text):
    receipt, error = parse_response(text)
    assert receipt is None and error


@pytest.mark.parametrize("quantity, expected", [('"abc"', 1), ("null", 1), ("0", 0), ("0.5", 0.5), ('"2 pcs"', 2)])
def test_quantity_follows_the_app(quantity, expected):
    receipt, _ = parse_response('{"items": [{"name": "A", "price": 1, "quantity": %s}], "fees": {}}' % quantity)
    assert receipt["items"][0]["quantity"] == expected
