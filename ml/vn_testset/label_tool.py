"""Local tool to redact and label receipts for the Vietnamese test set.

uv run --no-project --with pillow --with pillow-heif python ml/vn_testset/label_tool.py

Photos are read from <data-dir>/raw. Saving burns the black boxes into the pixels and writes
a metadata-free JPEG plus a manifest line to <data-dir>/test. No model is involved, because
labels suggested by a compared model would bias the test.
"""
import argparse
import hashlib
import io
import json
import math
import os
import re
import subprocess
import sys
import threading
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

from PIL import Image, ImageCms, ImageDraw, ImageOps
from pillow_heif import register_heif_opener

from validate import DATA_DIR, FEES, GOAL, TAGS, check_record, clean_name, is_number, read_manifest

register_heif_opener()
PHOTO_TYPES = {".jpg", ".jpeg", ".png", ".webp", ".heic", ".heif"}
MAX_BODY = 1_000_000


class UserError(Exception):
    """A problem to show in the page."""


def load_photo(path, rotation=0):
    """Open a photo upright, in sRGB, as bare pixels. Rotation is clockwise."""
    with Image.open(path) as source:
        image = ImageOps.exif_transpose(source)
    profile = image.info.get("icc_profile")
    if profile and image.mode == "RGB":  # iPhones shoot in Display P3
        try:
            image = ImageCms.profileToProfile(image, io.BytesIO(profile), ImageCms.createProfile("sRGB"))
        except ImageCms.PyCMSError:
            pass
    if image.has_transparency_data:
        image = image.convert("RGBA")
        image = Image.alpha_composite(Image.new("RGBA", image.size, "white"), image)
    image = image.convert("RGB").rotate(-rotation, expand=True)
    bare = Image.new("RGB", image.size)
    bare.paste(image)
    return bare


def burn(image, boxes):
    """Paint boxes, given as [x, y, width, height] fractions, rounding outwards."""
    draw = ImageDraw.Draw(image)
    width, height = image.size
    for x, y, w, h in boxes:
        corners = (math.floor(x * width), math.floor(y * height), math.ceil((x + w) * width), math.ceil((y + h) * height))
        draw.rectangle(corners, fill="black")
    return image


def jpeg(image, quality):
    buffer = io.BytesIO()
    image.save(buffer, "JPEG", quality=quality)
    return buffer.getvalue()


def write_atomic(path, data):
    # The leading dot keeps a leftover temporary file out of the photo list.
    temporary = path.with_name(f".{path.name}.tmp")
    temporary.write_bytes(data)
    os.replace(temporary, path)


def build_target(form):
    """Turn the form into the scan-receipt JSON. Each item comes with its line total."""
    items = []
    for n, row in enumerate(form["items"], 1):
        name, quantity, line = clean_name(row["name"]), row["quantity"], row["line_total"]
        if not name or not is_number(quantity) or quantity <= 0 or not is_number(line) or line < 0:
            raise UserError(f"Món {n}: cần có tên, số lượng lớn hơn 0 và thành tiền")
        price = round(line / quantity, 2)
        items.append({"name": name, "price": int(price) if price == int(price) else price, "quantity": quantity})
    subtotal = form["subtotal"]
    if subtotal is None:
        subtotal = sum(row["line_total"] for row in form["items"])
    return {"items": items, "fees": {k: form["fees"][k] for k in FEES}, "subtotal": subtotal}


class Store:
    """Files on disk. raw/index.json remembers which photo became which receipt, and its boxes."""

    def __init__(self, data_dir):
        self.raw, self.test = data_dir / "raw", data_dir / "test"
        self.index_path = self.raw / "index.json"
        self.lock = threading.RLock()
        self.digests = {}
        self.raw.mkdir(parents=True, exist_ok=True)
        (self.test / "images").mkdir(parents=True, exist_ok=True)

    def index(self):
        return json.loads(self.index_path.read_text()) if self.index_path.exists() else {}

    def photos(self):
        """Map content hash to path, so a photo copied twice shows up once."""
        found = {}
        for path in sorted(self.raw.iterdir()):
            if path.suffix.lower() in PHOTO_TYPES and not path.name.startswith("."):
                stat = path.stat()
                key = (path, stat.st_mtime_ns, stat.st_size)
                if key not in self.digests:
                    self.digests[key] = hashlib.sha256(path.read_bytes()).hexdigest()
                found.setdefault(self.digests[key], path)
        return found

    def state(self):
        with self.lock:
            records, index = {r["id"]: r for r in read_manifest(self.test)}, self.index()
        entries = []
        for digest, path in self.photos().items():
            known = index.get(digest, {})
            entries.append({"key": digest, "name": path.name, "record": records.pop(known.get("id"), None),
                            "boxes": known.get("boxes", []), "rotation": known.get("rotation", 0)})
        # Receipts whose original photo was deleted can still be corrected.
        for record in records.values():
            entries.append({"key": record["id"], "name": "(đã xóa ảnh gốc)", "record": record, "boxes": [], "rotation": 0})
        return {"entries": entries, "goal": GOAL, "raw": str(self.raw)}

    def source(self, key):
        redacted = re.fullmatch(r"vn-\d{3,}", key)
        path = self.test / "images" / f"{key}.jpg" if redacted else self.photos().get(key)
        if not path or not path.is_file():
            raise UserError("Không tìm thấy ảnh này, hãy tải lại danh sách")
        return path

    def write(self, records, index):
        records = sorted(records, key=lambda r: int(r["id"][3:]))
        lines = "".join(json.dumps(r, ensure_ascii=False) + "\n" for r in records)
        write_atomic(self.test / "manifest.jsonl", lines.encode())
        write_atomic(self.index_path, json.dumps(index, indent=1).encode())

    def save(self, form):
        key, boxes, rotation = form["key"], form["boxes"], form["rotation"]
        if form.get("confirmed") is not True:
            raise UserError("Hãy tick ô xác nhận đã che hết thông tin cá nhân")
        if rotation not in (0, 90, 180, 270) or any(
            len(b) != 4 or not all(is_number(v) and -0.001 <= v <= 1.001 for v in b) for b in boxes
        ):
            raise UserError("Ô che hoặc góc xoay không hợp lệ")
        with self.lock:
            source, records, index = self.source(key), read_manifest(self.test), self.index()
            from_raw = not key.startswith("vn-")
            receipt_id = index.get(key, {}).get("id") if from_raw else key
            if not receipt_id:
                used = [r["id"] for r in records] + [v["id"] for v in index.values()]
                receipt_id = f"vn-{max((int(i[3:]) for i in used), default=0) + 1:03d}"
            record = {"id": receipt_id, "image": f"images/{receipt_id}.jpg", "target": build_target(form),
                      "tags": [t for t in TAGS if t in form["tags"]]}
            errors, warnings = check_record(record)
            if errors:
                raise UserError("\n".join(errors))
            # An already redacted image is re-encoded only when it actually changes.
            if from_raw or boxes or rotation:
                write_atomic(self.test / record["image"], jpeg(burn(load_photo(source, rotation), boxes), 92))
            if from_raw:
                index[key] = {"id": receipt_id, "boxes": boxes, "rotation": rotation}
            self.write([r for r in records if r["id"] != receipt_id] + [record], index)
        return {"id": receipt_id, "warnings": warnings}

    def delete(self, receipt_id):
        with self.lock:
            records = read_manifest(self.test)
            kept = [r for r in records if r["id"] != receipt_id]
            if len(kept) == len(records):
                raise UserError("Không có hóa đơn này")
            self.write(kept, {k: v for k, v in self.index().items() if v["id"] != receipt_id})
            (self.test / "images" / f"{receipt_id}.jpg").unlink(missing_ok=True)
        return {"id": receipt_id}


def make_handler(store, port):
    hosts = {f"127.0.0.1:{port}", f"localhost:{port}"}
    policy = "default-src 'self'; script-src 'unsafe-inline'; style-src 'unsafe-inline'; frame-ancestors 'none'"

    class Handler(BaseHTTPRequestHandler):
        def reply(self, status, body, kind="application/json"):
            if not isinstance(body, bytes):
                body = json.dumps(body, ensure_ascii=False).encode()
            self.send_response(status)
            self.send_header("Content-Type", kind)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("Content-Security-Policy", policy)
            self.end_headers()
            self.wfile.write(body)

        def guarded(self, action):
            # Other websites open in the same browser must not reach the photos.
            origin = self.headers.get("Origin")
            if self.headers.get("Host") not in hosts or (origin and urlparse(origin).netloc not in hosts):
                return self.reply(403, {"error": "Forbidden"})
            try:
                status, *answer = action()
            except UserError as error:
                status, answer = 400, [{"error": str(error)}]
            except OSError as error:
                status, answer = 400, [{"error": f"Không đọc hoặc ghi được file: {error}"}]
            except (KeyError, TypeError, ValueError, AttributeError) as error:
                status, answer = 400, [{"error": f"Dữ liệu không hợp lệ: {error!r}"}]
            self.reply(status, *answer)

        def do_GET(self):
            self.guarded(self.get)

        def do_POST(self):
            self.guarded(self.post)

        def get(self):
            url = urlparse(self.path)
            query = {k: v[0] for k, v in parse_qs(url.query).items()}
            if url.path == "/":
                return 200, Path(__file__).with_name("label_tool.html").read_bytes(), "text/html; charset=utf-8"
            if url.path == "/api/state":
                return 200, store.state()
            if url.path == "/api/photo":
                image = load_photo(store.source(query["key"]), int(query["rotation"]))
                return 200, jpeg(image, 88), "image/jpeg"
            return 404, {"error": "Not found"}

        def post(self):
            length = int(self.headers.get("Content-Length") or 0)
            if self.headers.get("Content-Type") != "application/json" or not 0 < length <= MAX_BODY:
                raise UserError("Yêu cầu không hợp lệ")
            form = json.loads(self.rfile.read(length))
            if self.path == "/api/save":
                return 200, store.save(form)
            if self.path == "/api/delete":
                return 200, store.delete(form["id"])
            return 404, {"error": "Not found"}

        def log_message(self, *args):
            pass

    return Handler


def tracked_by_git(data_dir):
    """True when data_dir is in a git repository that does not ignore the photos."""
    paths = ["raw/x.jpg", "test/images/x.jpg"]
    try:
        result = subprocess.run(["git", "check-ignore", *paths], cwd=data_dir, capture_output=True, text=True)
    except FileNotFoundError:
        return False
    # Exit code 128 means data_dir is not in a repository.
    return result.returncode in (0, 1) and len(result.stdout.splitlines()) < len(paths)


def main():
    parser = argparse.ArgumentParser(description="Che thông tin cá nhân và gán nhãn hóa đơn")
    parser.add_argument("--data-dir", type=Path, default=DATA_DIR)
    parser.add_argument("--port", type=int, default=8765)
    parser.add_argument("--no-browser", action="store_true")
    args = parser.parse_args()
    args.data_dir.mkdir(parents=True, exist_ok=True)
    if tracked_by_git(args.data_dir):
        sys.exit(f"Dừng lại: git chưa bỏ qua {args.data_dir}, ảnh có thể bị đưa lên repo công khai.")
    store, url = Store(args.data_dir.resolve()), f"http://127.0.0.1:{args.port}"
    try:
        server = ThreadingHTTPServer(("127.0.0.1", args.port), make_handler(store, args.port))
    except OSError:
        sys.exit(f"Cổng {args.port} đang bận. Có thể công cụ đã chạy sẵn tại {url}")
    print(f"Đặt ảnh vào: {store.raw}\nMở: {url}\nDừng: Ctrl+C", flush=True)
    if not args.no_browser:
        webbrowser.open(url)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print()


if __name__ == "__main__":
    main()
