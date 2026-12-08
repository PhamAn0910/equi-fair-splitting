"""Draw 50 made-up Vietnamese receipts whose labels are known exactly.

uv run --no-project --with pillow --with numpy python ml/vn_testset/make_synthetic.py

The labels come from the same data that is drawn, so no model reads the images. Shops are
invented. This is synthetic data: report it apart from real receipts. Needs the macOS fonts.
"""
import argparse
import io
import json
import random
import shutil
import unicodedata
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

OUT = Path(__file__).resolve().parent.parent / "data" / "vn-synthetic" / "test"
FONTS = Path("/System/Library/Fonts")
PRINTED = [("Supplemental/Arial.ttf", "Supplemental/Arial Bold.ttf"), ("Supplemental/Tahoma.ttf", "Supplemental/Tahoma Bold.ttf"),
           ("Supplemental/Verdana.ttf", "Supplemental/Verdana Bold.ttf"), ("Supplemental/Courier New Bold.ttf",) * 2,
           ("Supplemental/Times New Roman.ttf", "Supplemental/Times New Roman Bold.ttf"), ("Monaco.ttf",) * 2]
WRITTEN = ["Noteworthy.ttc", "Supplemental/ChalkboardSE.ttc", "MarkerFelt.ttc"]
KINDS = ["food"] * 17 + ["cafe"] * 13 + ["market"] * 12 + ["written"] * 8
WIDTH, MARGIN = 720, 36

FOOD = [("Phở bò tái nạm", 65), ("Bún chả Hà Nội", 55), ("Cơm tấm sườn bì chả trứng ốp la", 59), ("Gỏi cuốn tôm thịt", 45),
        ("Bánh xèo miền Tây", 70), ("Lẩu Thái hải sản (nhỏ)", 259), ("Cá lóc kho tộ", 125), ("Rau muống xào tỏi", 49),
        ("Canh chua cá bông lau", 139), ("Ếch xào sả ớt", 115), ("Nem rán", 60), ("Gà nướng muối ớt nửa con", 165),
        ("Cơm trắng", 10), ("Trà đá", 5), ("Bia Sài Gòn lon", 22), ("Nước suối", 12), ("Khăn lạnh", 3), ("Đậu hũ chiên giòn", 42),
        ("Bò lúc lắc khoai tây chiên", 149), ("Nghêu hấp sả", 85), ("Chè khúc bạch", 35), ("Mực một nắng nướng sa tế", 189)]
CAFE = [("Cà phê sữa đá", 29), ("Bạc xỉu", 35), ("Trà sữa trân châu đường đen", 49), ("Trà đào cam sả", 45), ("Sinh tố bơ", 55),
        ("Hồng trà sữa (L)", 42), ("Cacao nóng", 45), ("Trà vải nhiệt đới", 47), ("Nước ép ổi", 39), ("Bánh flan", 25),
        ("Bánh mì que pate", 19), ("Cà phê trứng", 45), ("Trà ô long sữa", 46), ("Sữa chua đánh đá", 35)]
TOPPINGS = [("Trân châu trắng", 8), ("Pudding trứng", 10), ("Thạch dừa", 7), ("Kem cheese", 15), ("Sương sáo", 6)]
FREE = ["Ít đá", "50% đường", "Không đường", "Đá riêng"]
MARKET = [("Sữa tươi ít đường 1L", 36.5), ("Mì gói chua cay 75g", 4.6), ("Trứng gà hộp 10 quả", 32.9), ("Nước mắm 500ml", 41.8),
          ("Khăn giấy rút 3 lớp", 27.5), ("Bột giặt túi 2,7kg", 118), ("Dầu ăn chai 1 lít", 52.9), ("Bánh quy bơ 200g", 45.5),
          ("Gạo thơm túi 5kg", 129), ("Nước rửa chén chanh 750g", 29.9), ("Kem đánh răng 180g", 38.7), ("Đậu hũ non 300g", 11.5)]
WEIGHED = [("Thịt ba rọi heo", 169), ("Cà chua", 29.9), ("Chuối già hương", 24.9), ("Xoài cát", 65), ("Cá basa cắt khúc", 79)]
SHOPS = {"food": ["Quán Cơm Nhà Mẫu", "Bếp Thử Nghiệm", "Nhà Hàng Sen Giả Định"], "cafe": ["Tiệm Trà Giả Lập", "Cà Phê Ví Dụ"],
         "market": ["Siêu Thị Mẫu Thử", "Cửa Hàng Minh Họa"], "written": ["Quán Ăn Ví Dụ", "Tạp Hóa Mẫu"]}


def plain(text):
    text = unicodedata.normalize("NFD", text.replace("đ", "d").replace("Đ", "D"))
    return "".join(c for c in text if not unicodedata.combining(c))


def tidy(value):
    value = round(value, 2)
    return int(value) if value == int(value) else value


def make_receipt(rng, kind):
    """Return (lines, totals, target). A line is (name, quantity, unit, total, note, line discount, is topping)."""
    style = rng.choices([str, str.upper, plain, lambda s: plain(s).upper()], [60, 20, 8, 12])[0] if kind != "written" else str
    lines = []

    def add(name, quantity, unit, total=None, note="", discount=0, topping=False):
        lines.append((style(name), quantity, unit, unit * quantity if total is None else total, style(note), discount, topping))

    if kind in ("food", "written"):
        for name, k in rng.sample(FOOD, rng.randint(2, 6 if kind == "written" else 10)):
            add(name, rng.choice([1, 1, 1, 2, 2, 3, 4]), k * 1000)
    elif kind == "cafe":
        for name, k in rng.sample(CAFE, rng.randint(1, 5)):
            quantity = rng.choice([1, 1, 2, 3])
            drink = "Bánh" not in name
            add(name, quantity, k * 1000, note=rng.choice(FREE) if drink and rng.random() < 0.4 else "")
            if drink and rng.random() < 0.5:
                for topping, t in rng.sample(TOPPINGS, rng.randint(1, 2)):
                    add(topping, quantity, t * 1000, topping=True)
    else:
        for name, k in rng.sample(MARKET, rng.randint(3, 10)):
            quantity, unit = rng.choice([1, 1, 1, 2, 3, 5]), round(k * 1000)
            add(name, quantity, unit, discount=int(round(unit * quantity * 0.1, -2)) if rng.random() < 0.15 else 0)
        for name, k in rng.sample(WEIGHED, rng.randint(0, 2)):
            quantity, unit = rng.randint(180, 1900) / 1000, round(k * 1000)
            add(name, quantity, unit, total=round(unit * quantity / 100) * 100)

    gross = sum(line[3] for line in lines)
    line_discount = sum(line[5] for line in lines)
    bill_discount = service = tax = 0
    totals = []
    subtotal_printed = kind != "written" and rng.random() < 0.8
    if subtotal_printed:
        totals.append((rng.choice(["Tạm tính", "Tiền hàng", "Cộng tiền hàng"]), gross))
    if line_discount:
        totals.append(("Giảm giá sản phẩm", -line_discount))
    elif rng.random() < 0.3:
        percent = rng.choice([5, 10, 15, 20])
        bill_discount = int(round(gross * percent / 100, -3))
        if bill_discount:
            totals.append((f"Giảm giá {percent}%" if kind != "written" else "Bớt", -bill_discount))
    net = gross - line_discount - bill_discount
    if kind == "food" and rng.random() < 0.3:
        service = round(net * 0.05)
        totals.append(("Phí phục vụ 5%", service))
    included = kind == "market" or rng.random() < 0.3
    has_tax = kind == "market" or (kind != "written" and rng.random() < 0.45)
    if has_tax and not included:
        tax = round((net + service) * 0.08)
        totals.append(("Thuế GTGT 8%", tax))
    total = net + service + tax
    totals.append((rng.choice(["Tổng cộng", "Thanh toán", "Tổng tiền"]), total))
    if has_tax and included:
        tax = round(total * 8 / 108)
        totals.append(("(Đã gồm thuế GTGT 8%)", tax))
    if kind != "written" and rng.random() < 0.5:
        paid = -(-total // 100000) * 100000
        totals += [("Tiền khách đưa", paid), ("Tiền thối lại", paid - total)]

    target = {
        "items": [{"name": line[0], "price": tidy(line[3] / line[1]), "quantity": line[1]} for line in lines],
        "fees": {"tax": tax, "tip": 0, "service_charge": service, "discount": line_discount + bill_discount},
        "subtotal": gross,
    }
    return lines, [(style(label), value) for label, value in totals], target


class Paper:
    """A strip of paper that is written from top to bottom."""

    def __init__(self, rng, regular, bold, size, ink, written):
        self.rng, self.ink, self.written, self.size = rng, ink, written, size
        self.fonts = {(b, big): ImageFont.truetype(str(FONTS / (bold if b else regular)), size + 8 * big)
                      for b in (False, True) for big in (False, True)}
        self.image = Image.new("RGB", (WIDTH, 4000), (250, 249, 244))
        self.draw = ImageDraw.Draw(self.image)
        self.y = 40

    def row(self, *cells, bold=False, big=False):
        """Each cell is (text, x, anchor), where anchor is l, m or r."""
        for text, x, anchor in cells:
            dy = self.rng.randint(-4, 4) if self.written else 0
            self.draw.text((x, self.y + dy), text, fill=self.ink, font=self.fonts[bold, big], anchor=anchor + "a")
        self.y += round((self.size + 8 * big) * (1.75 if self.written else 1.45))

    def wrap(self, text, width):
        rows, font = [""], self.fonts[False, False]
        for word in text.split():
            longer = f"{rows[-1]} {word}".strip()
            if rows[-1] and font.getlength(longer) > width:
                rows.append(word)
            else:
                rows[-1] = longer
        return rows

    def rule(self):
        self.y += 6
        for x in range(MARGIN, WIDTH - MARGIN, 12):
            self.draw.line((x, self.y, x + 6, self.y), fill=self.ink, width=2)
        self.y += 12


def draw_receipt(rng, kind, lines, totals):
    written = kind == "written"
    regular, bold = (rng.choice(WRITTEN),) * 2 if written else rng.choice(PRINTED)
    wide = any(f in regular for f in ("Verdana", "Courier", "Monaco"))
    ink = rng.choice([(25, 45, 130), (30, 30, 35)]) if written else (rng.randint(15, 70),) * 3
    paper = Paper(rng, regular, bold, 32 if written else 22 if wide else 26, ink, written)
    comma = rng.random() < 0.4
    short = rng.choice(["thousands", "k", "full"]) if written else "full"
    if any(v % 1000 for v in [line[3] for line in lines] + [t[1] for t in totals]):
        short = "full"

    def money(value):
        if short != "full":
            return f"{value // 1000}{'k' if short == 'k' else ''}"
        return f"{value:,}" if comma else f"{value:,}".replace(",", ".")

    def count(value):
        return str(value) if isinstance(value, int) else f"{value:.3f}".replace(".", "." if comma else ",")

    right, middle = WIDTH - MARGIN, WIDTH // 2
    if written:
        for y in range(40, 4000, 56):
            paper.draw.line((0, y + 44, WIDTH, y + 44), fill=(200, 214, 230), width=2)
    paper.row((rng.choice(SHOPS[kind]).upper(), middle, "m"), bold=True, big=True)
    if not written:
        paper.row((rng.choice(["HÓA ĐƠN BÁN HÀNG", "PHIẾU THANH TOÁN", "HÓA ĐƠN THANH TOÁN"]), middle, "m"), bold=True)
        paper.row((f"Số: {rng.randint(1000, 99999)}", MARGIN, "l"),
                  (f"{rng.randint(1, 28):02d}/{rng.randint(1, 12):02d}/2026 {rng.randint(7, 21):02d}:{rng.randint(0, 59):02d}", right, "r"))
        paper.rule()
    two_rows = not written and (kind == "market" or rng.random() < 0.4)
    if not written and not two_rows:
        paper.row(("Tên món", MARGIN, "l"), ("SL", 385, "m"), ("Đ.Giá", 545, "r"), ("T.Tiền", right, "r"), bold=True)
    for name, quantity, unit, total, note, discount, topping in lines:
        label = f"+ {name}" if topping else name
        if written:
            rows = paper.wrap(f"{quantity} {label}", 500)
            paper.row((rows[0], MARGIN, "l"), (money(total), right, "r"))
            for rest in rows[1:]:
                paper.row((rest, MARGIN + 30, "l"))
        elif two_rows:
            for text in paper.wrap(label, WIDTH - 2 * MARGIN):
                paper.row((text, MARGIN, "l"))
            paper.row((f"{count(quantity)} x {money(unit)}", MARGIN + 40, "l"), (money(total), right, "r"))
        else:
            rows = paper.wrap(label, 310)
            paper.row((rows[0], MARGIN, "l"), (count(quantity), 385, "m"), (money(unit), 545, "r"), (money(total), right, "r"))
            for rest in rows[1:]:
                paper.row((rest, MARGIN, "l"))
        if note:
            paper.row((f"- {note}", MARGIN + 30, "l"))
        if discount:
            paper.row(("Giảm giá", MARGIN + 40, "l"), (f"-{money(discount)}", right, "r"))
    paper.rule()
    for label, value in totals:
        strong = label.lower().startswith(("tổng", "tong", "thanh toán", "thanh toan"))
        text = f"-{money(-value)}" if value < 0 else money(value)
        paper.row((label, MARGIN, "l"), (text, right, "r"), bold=strong, big=strong and not written)
    if not written:
        paper.y += 14
        paper.row(("Cảm ơn quý khách!", middle, "m"))
    return paper.image.crop((0, 0, WIDTH, paper.y + 40))


def photograph(rng, paper, blurry):
    """Imitate a phone photo: fading, creases, a desk, perspective, uneven light, blur and noise."""
    noise = np.random.default_rng(rng.randrange(2**32))
    w, h = paper.size
    pixels = np.asarray(paper, np.float32)
    if rng.random() < 0.4:  # thermal paper fades in vertical bands
        band = np.interp(np.arange(w), np.linspace(0, w, 8), noise.uniform(0.1, 0.6, 8))[None, :, None]
        pixels = pixels + (245 - pixels) * band
    if rng.random() < 0.5:  # creases: a brightness step with a soft shadow
        for _ in range(rng.randint(1, 4)):
            distance = np.arange(h)[:, None] - rng.uniform(0.1, 0.9) * h - rng.uniform(-0.4, 0.4) * np.arange(w)[None, :]
            pixels = pixels * (1 - 0.22 * np.exp(-np.abs(distance) / 9) * (distance > 0))[:, :, None]
    paper = Image.fromarray(pixels.clip(0, 255).astype(np.uint8))

    pad_x, pad_y = rng.randint(50, 200), rng.randint(50, 200)
    size = (w + 2 * pad_x, h + 2 * pad_y)
    grain = noise.normal(0, 12, (size[1], 1, 1)) + noise.normal(0, 4, (size[1], size[0], 1))
    desk = np.array(rng.choice([(150, 110, 75), (90, 90, 95), (185, 170, 150), (60, 45, 38)])) + grain
    desk = Image.fromarray(desk.clip(0, 255).astype(np.uint8)).filter(ImageFilter.GaussianBlur(2))
    corners = [(pad_x + x * w + rng.uniform(-14, 14), pad_y + y * h + rng.uniform(-14, 14)) for x, y in ((0, 0), (1, 0), (1, 1), (0, 1))]
    rows, values = [], []
    for (x, y), (u, v) in zip(corners, ((0, 0), (w, 0), (w, h), (0, h))):
        rows += [[x, y, 1, 0, 0, 0, -u * x, -u * y], [0, 0, 0, x, y, 1, -v * x, -v * y]]
        values += [u, v]
    warp = (size, Image.Transform.PERSPECTIVE, np.linalg.solve(rows, values).tolist(), Image.Resampling.BICUBIC)
    desk.paste(paper.transform(*warp), (0, 0), Image.new("L", paper.size, 255).transform(*warp))
    photo = desk.rotate(rng.uniform(-4, 4), Image.Resampling.BICUBIC, fillcolor=(70, 65, 60))

    photo = photo.filter(ImageFilter.GaussianBlur(rng.uniform(1.8, 2.6) if blurry else rng.uniform(0.3, 0.9)))
    pixels = np.asarray(photo, np.float32)
    light = np.linspace(rng.uniform(0.65, 1), rng.uniform(0.65, 1), size[0])[None, :, None]
    light = light * np.linspace(rng.uniform(0.8, 1), rng.uniform(0.8, 1), size[1])[:, None, None]
    tint = np.array([1, rng.uniform(0.94, 1), rng.uniform(0.82, 1)])
    pixels = pixels * light * tint + noise.normal(0, rng.uniform(2, 8), pixels.shape)
    return Image.fromarray(pixels.clip(0, 255).astype(np.uint8))


def main():
    parser = argparse.ArgumentParser(description="Tạo hóa đơn giả")
    parser.add_argument("--out", type=Path, default=OUT)
    parser.add_argument("--seed", type=int, default=2026)
    args = parser.parse_args()
    shutil.rmtree(args.out / "images", ignore_errors=True)
    (args.out / "images").mkdir(parents=True)
    records = []
    for n, kind in enumerate(KINDS, 1):
        rng = random.Random(args.seed * 1000 + n)
        lines, totals, target = make_receipt(rng, kind)
        blurry = n % 5 == 0
        name = f"syn-{n:03d}"
        buffer = io.BytesIO()
        photograph(rng, draw_receipt(rng, kind, lines, totals), blurry).save(buffer, "JPEG", quality=rng.randint(70, 92))
        (args.out / "images" / f"{name}.jpg").write_bytes(buffer.getvalue())
        flags = {"blurry": blurry, "discount": target["fees"]["discount"] > 0, "handwritten": kind == "written"}
        records.append({"id": name, "image": f"images/{name}.jpg", "target": target, "tags": [t for t, on in flags.items() if on]})
    text = "".join(json.dumps(r, ensure_ascii=False) + "\n" for r in records)
    (args.out / "manifest.jsonl").write_text(text, encoding="utf-8")
    print(f"{len(records)} hóa đơn giả trong {args.out}")


if __name__ == "__main__":
    main()
