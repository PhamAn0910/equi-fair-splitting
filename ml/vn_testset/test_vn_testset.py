"""uv run --no-project --with pillow --with pillow-heif --with pytest pytest ml/vn_testset -q

Everything here uses generated images in a temporary folder, never the real test set.
"""
import json
import shutil
import subprocess
import sys
import threading
import unicodedata
from http.client import HTTPConnection
from http.server import ThreadingHTTPServer
from pathlib import Path

import pytest
from PIL import Image, ImageCms, ImageDraw

sys.path.insert(0, str(Path(__file__).parent))
from label_tool import Store, UserError, load_photo, make_handler, tracked_by_git  # noqa: E402
from validate import jpeg_metadata, validate  # noqa: E402

SECRET_BOX = [0.1, 0.1, 0.4, 0.1]  # covers the red patch of fake_photo once it is upright


def fake_photo(path, orientation=1, shade=0):
    """A 400x600 "receipt" with a red patch standing for personal data, plus GPS metadata."""
    image = Image.new("RGB", (400, 600), "white")
    draw = ImageDraw.Draw(image)
    draw.rectangle((50, 70, 190, 110), fill="red")
    for row in range(8):
        draw.rectangle((40, 200 + row * 40, 100 + (row * 37 + shade) % 250, 215 + row * 40), fill="black")
    if orientation == 6:  # stored sideways, as phones do
        image = image.rotate(90, expand=True)
    exif = Image.Exif()
    exif[0x0112] = orientation
    exif[0x010F] = "SecretPhone"
    exif.get_ifd(0x8825)[1] = "N"
    profile = ImageCms.ImageCmsProfile(ImageCms.createProfile("sRGB")).tobytes()
    image.save(path, quality=95, exif=exif, icc_profile=profile)


def form(key, **changes):
    items = [
        {"name": "Phở bò  tái", "quantity": 2, "line_total": 130000},
        {"name": unicodedata.normalize("NFD", "Thịt xay"), "quantity": 0.356, "line_total": 49800},
    ]
    fees = {"tax": 0, "tip": 0, "service_charge": 0, "discount": 10000}
    return {"key": key, "items": items, "fees": fees, "subtotal": None, "tags": ["discount"],
            "boxes": [SECRET_BOX], "rotation": 0, "confirmed": True} | changes


@pytest.fixture
def store(tmp_path):
    store = Store(tmp_path)
    fake_photo(store.raw / "a.jpg", orientation=6)
    return store


def key_of(store, name):
    return next(e["key"] for e in store.state()["entries"] if e["name"] == name)


def is_red(pixel):
    return pixel[0] > 150 and pixel[1] < 100


def test_saved_receipt_is_redacted_upright_clean_and_valid(store):
    saved = store.save(form(key_of(store, "a.jpg")))
    assert saved == {"id": "vn-001", "warnings": []}
    path = store.test / "images/vn-001.jpg"
    with Image.open(path) as image:
        assert image.size == (400, 600)
        assert not image.getexif() and "icc_profile" not in image.info
        pixels = image.convert("RGB")
    assert not any(is_red(pixels.getpixel((x, y))) for x in range(400) for y in range(600))
    assert max(pixels.getpixel((120, 90))) < 10
    assert b"SecretPhone" not in path.read_bytes()

    record = json.loads((store.test / "manifest.jsonl").read_text())
    assert record["target"] == {
        "items": [
            {"name": "Phở bò tái", "price": 65000, "quantity": 2},
            {"name": "Thịt xay", "price": 139887.64, "quantity": 0.356},
        ],
        "fees": {"tax": 0, "tip": 0, "service_charge": 0, "discount": 10000},
        "subtotal": 179800,
    }
    assert validate(store.test)[1:] == ([], [])


def test_save_refuses_unconfirmed_and_invalid_labels(store):
    key = key_of(store, "a.jpg")
    fees = {"tax": 0, "tip": 0, "service_charge": 0, "discount": -5}
    for changes in ({"confirmed": False}, {"items": []}, {"boxes": [[0, 0, 5, 1]]}, {"fees": fees}):
        with pytest.raises(UserError):
            store.save(form(key, **changes))
    assert not (store.test / "manifest.jsonl").exists()
    assert not list((store.test / "images").iterdir())


def test_photo_keeps_its_id_and_stays_editable_without_the_original(store):
    key = key_of(store, "a.jpg")
    store.save(form(key))
    store.save(form(key, tags=["blurry", "discount"]))
    (store.raw / "a.jpg").unlink()
    before = (store.test / "images/vn-001.jpg").read_bytes()
    store.save(form("vn-001", boxes=[], subtotal=179800))
    [entry] = store.state()["entries"]
    assert entry["record"]["tags"] == ["discount"]
    assert (store.test / "images/vn-001.jpg").read_bytes() == before

    fake_photo(store.raw / "b.jpg", shade=90)
    assert store.save(form(key_of(store, "b.jpg")))["id"] == "vn-002"
    store.delete("vn-001")
    records, errors, _ = validate(store.test)
    assert [r["id"] for r in records] == ["vn-002"] and not errors


@pytest.mark.skipif(not shutil.which("sips"), reason="needs the macOS HEIC encoder")
def test_apple_heic_is_not_rotated_twice(tmp_path):
    fake_photo(tmp_path / "x.jpg", orientation=6)
    command = ["sips", "-s", "format", "heic", tmp_path / "x.jpg", "--out", tmp_path / "x.heic"]
    subprocess.run(command, check=True, capture_output=True)
    upright = load_photo(tmp_path / "x.heic")
    assert upright.size == (400, 600) and is_red(upright.getpixel((120, 90)))


def test_validator_reports_each_problem(store):
    store.save(form(key_of(store, "a.jpg")))
    images, manifest = store.test / "images", store.test / "manifest.jsonl"
    good = json.loads(manifest.read_text())

    def problems(*records):
        manifest.write_text("".join(json.dumps(r) + "\n" for r in records))
        _, errors, warnings = validate(store.test)
        return " | ".join(errors), " | ".join(warnings)

    assert "id bị dùng 2 lần" in problems(good, good)[0]
    second = good | {"id": "vn-002", "image": "images/vn-002.jpg"}
    assert "thiếu ảnh" in problems(good, second)[0]
    shutil.copy(images / "vn-001.jpg", images / "vn-002.jpg")
    errors, warnings = problems(good, second)
    assert "ảnh trùng" in errors and "nhãn giống hệt" in warnings
    assert "không có trong manifest" in problems(good)[0]
    with Image.open(images / "vn-001.jpg") as image:
        image.resize((300, 450)).save(images / "vn-002.jpg")
    errors, warnings = problems(good, second)
    assert not errors and "gần giống" in warnings
    fake_photo(images / "vn-002.jpg")
    assert "APP1" in problems(good, second)[0]
    (images / "vn-002.jpg").unlink()

    assert "khác subtotal" in problems(good | {"target": good["target"] | {"subtotal": 170000}})[1]
    assert "đúng các trường" in problems({"id": "vn-001"})[0]
    item = {"name": "Phở", "price": "65.000", "quantity": 1}
    assert "giá phải" in problems(good | {"target": good["target"] | {"items": [item]}})[0]
    assert "dữ liệu thừa" in jpeg_metadata((images / "vn-001.jpg").read_bytes() + b"video")[0]


def test_server_rejects_other_websites(store):
    server = ThreadingHTTPServer(("127.0.0.1", 0), None)
    port = server.server_port
    server.RequestHandlerClass = make_handler(store, port)
    threading.Thread(target=server.serve_forever, daemon=True).start()

    def status(**headers):
        connection = HTTPConnection("127.0.0.1", port)
        connection.request("GET", "/api/state", headers=headers)
        return connection.getresponse().status

    try:
        assert status() == 200
        assert status(Host="evil.example") == 403
        assert status(Origin="https://evil.example") == 403
    finally:
        server.shutdown()
        server.server_close()


def test_refuses_a_folder_that_git_would_track(tmp_path):
    assert not tracked_by_git(tmp_path)
    subprocess.run(["git", "init", "-q", tmp_path], check=True)
    assert tracked_by_git(tmp_path)
    (tmp_path / ".gitignore").write_text("raw/\n")
    assert tracked_by_git(tmp_path)
    (tmp_path / ".gitignore").write_text("raw/\ntest/\n")
    assert not tracked_by_git(tmp_path)
