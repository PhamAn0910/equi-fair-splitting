"""Check the Vietnamese test set: schema, ids, images, metadata and duplicates.

uv run --no-project --with pillow python ml/vn_testset/validate.py
"""
import argparse
import hashlib
import json
import math
import re
import sys
import unicodedata
from collections import Counter
from itertools import combinations
from pathlib import Path

from PIL import Image

DATA_DIR = Path(__file__).resolve().parent.parent / "data" / "vn"
FEES = ("tax", "tip", "service_charge", "discount")
TAGS = ("blurry", "discount", "handwritten")
GOAL = 50
NEAR_DUPLICATE_BITS = 12  # out of 256


def is_number(value):
    return isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value)


def clean_name(name):
    return " ".join(unicodedata.normalize("NFC", name).split())


def vnd(value):
    return f"{round(value):,}".replace(",", ".") + "đ"


def check_record(record):
    """Return (errors, warnings) for one manifest line, without looking at its image."""
    if not isinstance(record, dict) or set(record) != {"id", "image", "target", "tags"}:
        return ["phải có đúng các trường id, image, target, tags"], []
    errors, warnings = [], []
    if not isinstance(record["id"], str) or not re.fullmatch(r"(vn|syn)-\d{3,}", record["id"]):
        errors.append("id phải có dạng vn-001 hoặc syn-001")
    if record["image"] != f"images/{record['id']}.jpg":
        errors.append("image phải là images/<id>.jpg")
    tags = record["tags"]
    tags_ok = isinstance(tags, list) and all(t in TAGS for t in tags) and len(tags) == len(set(tags))
    if not tags_ok:
        errors.append(f"tags chỉ gồm {', '.join(TAGS)}, không lặp")

    target = record["target"]
    if not isinstance(target, dict) or set(target) != {"items", "fees", "subtotal"}:
        return errors + ["target phải có đúng items, fees, subtotal"], warnings
    items, fees, subtotal = target["items"], target["fees"], target["subtotal"]

    items_ok = isinstance(items, list) and bool(items)
    if not items_ok:
        errors.append("chưa có món nào")
    for n, item in enumerate(items if items_ok else [], 1):
        if not isinstance(item, dict) or set(item) != {"name", "price", "quantity"}:
            errors.append(f"món {n}: phải có đúng name, price, quantity")
            items_ok = False
            continue
        name, price, quantity = item["name"], item["price"], item["quantity"]
        if not isinstance(name, str) or not name or name != clean_name(name):
            errors.append(f"món {n}: tên trống, thừa khoảng trắng hoặc không phải Unicode NFC")
        if not is_number(price) or price < 0 or not is_number(quantity) or quantity <= 0:
            errors.append(f"món {n}: giá phải từ 0 trở lên và số lượng phải lớn hơn 0")
            items_ok = False
        elif price == 0:
            warnings.append(f"món {n}: giá 0đ (chỉ giữ nếu là món tặng in thành dòng riêng)")
        elif price * quantity < 999.5:
            warnings.append(f"món {n}: thành tiền chỉ {vnd(price * quantity)}, có thiếu 000 không?")

    if not isinstance(fees, dict) or set(fees) != set(FEES):
        errors.append(f"fees phải có đúng {', '.join(FEES)}")
    elif any(not is_number(v) or v < 0 for v in fees.values()):
        errors.append("các khoản phí phải là số từ 0 trở lên (giảm giá cũng ghi số dương)")
    elif tags_ok and bool(fees["discount"]) != ("discount" in tags):
        warnings.append("nhãn discount không khớp với số tiền giảm giá")

    if not is_number(subtotal) or subtotal <= 0:
        errors.append("subtotal phải lớn hơn 0")
    elif items_ok:
        total = sum(i["price"] * i["quantity"] for i in items)
        # Unit prices are rounded to 2 decimals, so allow that much drift.
        if abs(total - subtotal) > 1 + 0.005 * sum(i["quantity"] for i in items):
            warnings.append(f"tổng các món {vnd(total)} khác subtotal {vnd(subtotal)}")
    return errors, warnings


def jpeg_metadata(data):
    """Describe whatever a JPEG carries besides the picture. An empty list means clean."""
    if data[:2] != b"\xff\xd8":
        return ["không phải file JPEG"]
    found, pos = [], 2
    while pos + 4 <= len(data) and data[pos] == 0xFF:
        marker, length = data[pos + 1], int.from_bytes(data[pos + 2 : pos + 4], "big")
        if marker == 0xE0 and length != 16:  # a plain JFIF header without a thumbnail is 16 bytes
            found.append("APP0 có dữ liệu lạ")
        elif 0xE1 <= marker <= 0xEF:
            found.append(f"còn metadata APP{marker - 0xE0} (EXIF, XMP, ICC...)")
        elif marker == 0xFE:
            found.append("còn comment trong ảnh")
        pos += 2 + length
        if marker == 0xDA:  # pixel data runs up to the end marker
            if data.find(b"\xff\xd9", pos) != len(data) - 2:
                found.append("thiếu phần cuối hoặc có dữ liệu thừa sau ảnh")
            return found
    return found + ["cấu trúc JPEG bị hỏng"]


def fingerprint(image):
    """256-bit difference hash, stable under re-encoding and resizing."""
    px = image.convert("L").resize((17, 16), Image.Resampling.LANCZOS).tobytes()
    return sum((px[r * 17 + c] > px[r * 17 + c + 1]) << (r * 16 + c) for r in range(16) for c in range(16))


def read_manifest(test_dir):
    path = test_dir / "manifest.jsonl"
    if not path.exists():
        return []
    return [json.loads(line) for line in path.read_text(encoding="utf-8").split("\n") if line.strip()]


def validate(test_dir):
    """Return (records, errors, warnings) for the whole split."""
    try:
        records = read_manifest(test_dir)
    except ValueError as error:
        return [], [f"manifest.jsonl không đọc được: {error}"], []
    if not records:
        return [], [f"chưa có hóa đơn nào trong {test_dir / 'manifest.jsonl'}"], []
    errors, warnings = [], []
    pixels, hashes, targets, listed = {}, {}, {}, set()
    ids = Counter(str(r["id"]) for r in records if isinstance(r, dict) and "id" in r)
    errors += [f"{i}: id bị dùng {n} lần" for i, n in ids.items() if n > 1]

    for line, record in enumerate(records, 1):
        label = f"dòng {line}"
        if isinstance(record, dict) and "id" in record:
            label += f" ({record['id']})"
        bad, odd = check_record(record)
        errors += [f"{label}: {e}" for e in bad]
        warnings += [f"{label}: {w}" for w in odd]
        if not isinstance(record, dict):
            continue
        content = json.dumps(record.get("target"), sort_keys=True)
        if content in targets:
            warnings.append(f"{label}: nhãn giống hệt {targets[content]}, có phải cùng một hóa đơn không?")
        targets.setdefault(content, label)

        name = record.get("image")
        if not isinstance(name, str) or not re.fullmatch(r"images/[\w-]+\.jpg", name):
            continue  # check_record has reported it
        listed.add(Path(name).name)
        path = test_dir / name
        if not path.is_file():
            errors.append(f"{label}: thiếu ảnh {name}")
            continue
        errors += [f"{label}: {m}" for m in jpeg_metadata(path.read_bytes())]
        try:
            with Image.open(path) as image:
                rgb = image.convert("RGB")
        except OSError:
            errors.append(f"{label}: không mở được ảnh")
            continue
        digest = hashlib.sha256(repr(rgb.size).encode() + rgb.tobytes()).hexdigest()
        if digest in pixels:
            errors.append(f"{label}: ảnh trùng với {pixels[digest]}")
        else:
            pixels[digest] = label
            hashes[label] = fingerprint(rgb)

    for (a, x), (b, y) in combinations(hashes.items(), 2):
        if (x ^ y).bit_count() <= NEAR_DUPLICATE_BITS:
            warnings.append(f"{b}: ảnh gần giống {a}, hãy xem có phải chụp trùng không")
    folder = test_dir / "images"
    for path in sorted(folder.iterdir()) if folder.is_dir() else []:
        if path.name not in listed and path.name != ".DS_Store":
            errors.append(f"images/{path.name}: không có trong manifest, có thể là ảnh chưa che")
    return records, errors, warnings


def main():
    parser = argparse.ArgumentParser(description="Kiểm tra bộ hóa đơn Việt Nam")
    parser.add_argument("--data-dir", type=Path, default=DATA_DIR)
    records, errors, warnings = validate(parser.parse_args().data_dir / "test")
    for warning in warnings:
        print(f"CẢNH BÁO  {warning}")
    for error in errors:
        print(f"LỖI       {error}")
    print(f"\n{len(records)}/{GOAL} hóa đơn, {len(errors)} lỗi, {len(warnings)} cảnh báo")
    if not errors:
        tags = Counter(t for r in records for t in r["tags"])
        print("Nhãn: " + ", ".join(f"{t} {tags[t]}" for t in TAGS))
    print("CHƯA ĐẠT" if errors else "ĐẠT")
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main())
