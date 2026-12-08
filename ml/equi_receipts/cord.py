"""Convert CORD-v2 labels to the scan-receipt JSON. The rules are explained in ml/README.md."""
import re


def as_list(value):
    if value is None:
        return []
    return value if isinstance(value, list) else [value]


def money(text):
    """Read printed rupiah as a positive amount, or None when there is no amount.

    Rupiah has no cents in practice, so a separator followed by three digits groups
    thousands and one followed by one or two final digits is a decimal part.
    """
    if not isinstance(text, str):
        return None
    text = re.sub(r"\d+([.,]\d+)?\s*%", " ", text)  # "10% 4,000" -> "4,000"
    text = re.sub(r"(?i)\bpb\s?1\b|\brp\.?", " ", text)  # PB1 is the restaurant tax
    match = re.search(r"\d[\d.,\s]*", text)
    if not match:
        return None
    digits = re.sub(r"\s", "", match.group()).rstrip(".,")
    decimal = re.search(r"[.,](\d{1,2})$", digits)
    fraction = 0.0
    if decimal:
        fraction = float("0." + decimal.group(1))
        digits = digits[: decimal.start()]
    return tidy(int(re.sub(r"[.,]", "", digits) or 0) + fraction)


def quantity(text):
    """Read "2", "x2", "2 X", "1.00" or "*3 Pcs". Anything else is 1."""
    match = re.search(r"\d+(?:[.,]\d+)?", text) if isinstance(text, str) else None
    value = float(match.group().replace(",", ".")) if match else 0
    if value <= 0:
        return 1
    return int(value) if value == int(value) else value  # weighed goods keep all their decimals


def tidy(value):
    value = round(value, 2)
    return int(value) if value == int(value) else value


def first(value):
    values = as_list(value)
    return values[0] if values else None


def name_of(entry):
    return " ".join(" ".join(str(n) for n in as_list(entry.get("nm"))).split())


def convert(gt):
    """Return (target, issues). Issues say why a label may not be trustworthy."""
    items, issues, line_discount = [], [], 0

    def add(entry, count):
        line = money(first(entry.get("price")))
        unit = money(first(entry.get("unitprice")))
        if line is None:
            line = (unit or 0) * count
            issues.append("item without a line price")
        price = tidy(line / count)
        if count != int(count) and unit and abs(unit * count - line) <= 0.005 * line:
            price = unit  # weighed goods: the printed price per kilo, free of rounding noise
        items.append({"name": name_of(entry), "price": price, "quantity": count})

    for entry in as_list(gt.get("menu")):
        if not isinstance(entry, dict) or not name_of(entry):
            issues.append("menu entry without a name")
            continue
        price_text = first(entry.get("price"))
        if money(price_text) and re.match(r"\s*-", price_text):
            line_discount += money(price_text)  # a discount printed as an item, e.g. "-Rp 34,363"
            continue
        count = quantity(first(entry.get("cnt")))
        add(entry, count)
        line_discount += sum(money(d) or 0 for d in as_list(entry.get("discountprice")))
        subs = [
            s for s in as_list(entry.get("sub"))
            if isinstance(s, dict) and name_of(s) and money(first(s.get("price")))
        ]
        # Some tills already add the toppings to the line price: 20,000 + 3,000 printed as 23,000.
        unit = money(first(entry.get("unitprice")))
        with_subs = (unit or 0) * count + sum(money(first(s["price"])) for s in subs)
        if unit and with_subs == money(price_text):
            continue
        for sub in subs:
            add(sub, quantity(first(sub.get("cnt"))))

    summary = [s for s in as_list(gt.get("sub_total")) if isinstance(s, dict)]

    def total_of(key):
        return sum(money(v) or 0 for s in summary for v in as_list(s.get(key)))

    # CORD often records one discount both on its line and in the summary.
    bill_discount = total_of("discount_price")
    discount = line_discount if abs(bill_discount - line_discount) <= 1 else bill_discount + line_discount

    item_sum = tidy(sum(i["price"] * i["quantity"] for i in items))
    printed = next((money(first(s.get("subtotal_price"))) for s in summary if s.get("subtotal_price")), None)
    fees = {
        "tax": tidy(total_of("tax_price")),
        "tip": 0,
        "service_charge": tidy(total_of("service_price") + total_of("othersvc_price")),
        "discount": tidy(discount),
    }
    # With line discounts the printed subtotal is usually net, but the app wants it before discounts.
    subtotal = item_sum if line_discount or not printed else printed
    if not items:
        issues.append("no items")

    grand = next((money(first(t.get("total_price"))) for t in as_list(gt.get("total")) if isinstance(t, dict)), None)
    extra = fees["tax"] + fees["service_charge"] - fees["discount"]
    if grand and min(abs(item_sum - grand), abs(item_sum + extra - grand), abs(item_sum - fees["discount"] - grand)) > max(100, 0.01 * grand):
        issues.append("items and fees do not add up to the printed total")
    return {"items": items, "fees": fees, "subtotal": subtotal}, issues
