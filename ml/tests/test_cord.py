import pytest

from equi_receipts.cord import convert, money, quantity


@pytest.mark.parametrize("text, expected", [
    ("22,500", 22500), ("22.500", 22500), ("22,500.00", 22500), ("22.500,00", 22500), ("1.126.510", 1126510),
    ("Rp 9 736", 9736), ("Rp. 27.000", 27000), ("@ 5909", 5909), ("1,200-", 1200), ("(1.000)", 1000), ("78,400)", 78400),
    ("10% 4,000", 4000), ("Pb1 10% 4,000", 4000), ("0.00", 0), ("10.00%", None), ("Discount (15%)", None), ("-", None), (None, None),
])
def test_money(text, expected):
    assert money(text) == expected


@pytest.mark.parametrize("text, expected", [
    ("2", 2), ("x2", 2), ("2 X", 2), ("1.00", 1), ("1.000", 1), ("*3 Pcs", 3), ("0,545", 0.545), ("TRIPPLE CHEESE", 1), ("0", 1), (None, 1),
])
def test_quantity(text, expected):
    assert quantity(text) == expected


def test_price_is_per_unit_and_fees_are_positive():
    target, issues = convert({
        "menu": [{"nm": "Nasi", "cnt": "2", "price": "50,000"}, {"nm": "Teh", "price": "8,000", "sub": {"nm": "Less ice"}}],
        "sub_total": {"subtotal_price": "58,000", "discount_price": "-8,000", "service_price": "2,500", "tax_price": "5,250"},
        "total": {"total_price": "57,750"},
    })
    assert target == {
        "items": [{"name": "Nasi", "price": 25000, "quantity": 2}, {"name": "Teh", "price": 8000, "quantity": 1}],
        "fees": {"tax": 5250, "tip": 0, "service_charge": 2500, "discount": 8000},
        "subtotal": 58000,
    }
    assert issues == []


def test_discount_on_the_line_and_in_the_summary_counts_once():
    target, issues = convert({
        "menu": {"nm": "Choco Devil", "cnt": "4", "discountprice": "-9,545", "price": "63,636"},
        "sub_total": {"subtotal_price": "63,636", "discount_price": "-9,545", "tax_price": "5,409"},
        "total": {"total_price": "59,500"},
    })
    assert target["fees"]["discount"] == 9545
    assert issues == []


def test_discount_printed_as_an_item_becomes_a_fee():
    target, _ = convert({"menu": [{"nm": "Tea", "price": "Rp 29,090"}, {"nm": "Discount 15%", "price": "-Rp 4,363"}],
                         "sub_total": {"subtotal_price": "24,727"}})
    assert [i["name"] for i in target["items"]] == ["Tea"]
    assert target["fees"]["discount"] == 4363
    assert target["subtotal"] == 29090


def test_priced_toppings():
    topping = {"nm": "Bubbles", "price": "3,000"}
    separate, _ = convert({"menu": {"nm": "Tea", "unitprice": "20,000", "price": "20,000", "sub": topping}})
    included, _ = convert({"menu": {"nm": "Tea", "unitprice": "@20,000", "price": "23,000", "sub": topping}})
    assert [(i["name"], i["price"]) for i in separate["items"]] == [("Tea", 20000), ("Bubbles", 3000)]
    assert [(i["name"], i["price"]) for i in included["items"]] == [("Tea", 23000)]


def test_labels_that_do_not_add_up_are_flagged():
    _, issues = convert({"menu": {"nm": "A", "price": "43,000"}, "total": {"total_price": "18,000"}})
    assert issues == ["items and fees do not add up to the printed total"]
