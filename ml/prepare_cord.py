"""Download CORD-v2, convert its labels and remove images that leak between splits."""
import argparse
import io
import json
from collections import Counter
from pathlib import Path

import numpy as np
import pyarrow.parquet as pq
from huggingface_hub import HfApi, hf_hub_download
from PIL import Image

from equi_receipts.cord import convert

REPO = "naver-clova-ix/cord-v2"
REVISION = "7f0115a4b758a71d6473b8d085751692da2fef98"
SPLITS = ("test", "validation", "train")  # most protected first
SAME_PHOTO = 24  # of 256 dHash bits. Copies in CORD differ by at most 9, unrelated photos by far more.
UNTRUSTED = {"no items", "menu entry without a name", "items and fees do not add up to the printed total"}


def dhash(image):
    pixels = np.asarray(image.convert("L").resize((17, 16), Image.Resampling.LANCZOS), dtype=int)
    return (pixels[:, 1:] > pixels[:, :-1]).ravel()


def process_shard(path, split, out, start):
    rows = []
    for i, row in enumerate(pq.read_table(path).to_pylist(), start):
        image = Image.open(io.BytesIO(row["image"]["bytes"])).convert("RGB")
        gt = json.loads(row["ground_truth"])["gt_parse"]
        target, issues = convert(gt)
        name = f"cord-{split}-{i:04d}"
        image.save(out / split / "images" / f"{name}.jpg", quality=95)
        rows.append({
            "id": name, "split": split, "target": target, "issues": sorted(set(issues)),
            "dhash": dhash(image), "label": json.dumps(gt, sort_keys=True),
        })
    return rows


def find_leaks(rows):
    """Find train and validation receipts that also appear in a split that outranks theirs.

    Copies of one photo often carry slightly different labels, so the photo alone decides.
    Equal labels on different photos are usually the same order at the same shop; they go too.
    """
    leaks = {}
    for rank, split in enumerate(SPLITS[1:], 1):
        protected = [r for r in rows if r["split"] in SPLITS[:rank]]
        hashes = np.array([r["dhash"] for r in protected])
        for row in (r for r in rows if r["split"] == split):
            distances = (hashes != row["dhash"]).sum(1)
            nearest = int(distances.argmin())
            if distances[nearest] <= SAME_PHOTO:
                leaks[row["id"]] = {"matches": protected[nearest]["id"], "reason": "same photo", "distance": int(distances[nearest])}
                continue
            twin = next((r["id"] for r in protected if r["label"] == row["label"]), None)
            if twin:
                leaks[row["id"]] = {"matches": twin, "reason": "same label"}
    return leaks


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, default=Path("data/cord"))
    parser.add_argument("--keep-shards", action="store_true", help="keep the downloaded parquet files")
    args = parser.parse_args()

    files = sorted(f for f in HfApi().list_repo_files(REPO, repo_type="dataset", revision=REVISION) if f.endswith(".parquet"))
    rows = []
    for split in SPLITS:
        (args.out / split / "images").mkdir(parents=True, exist_ok=True)
        count = 0
        for file in (f for f in files if f.startswith(f"data/{split}-")):
            print("processing", file, flush=True)
            shard = Path(hf_hub_download(REPO, file, repo_type="dataset", revision=REVISION, local_dir=args.out / "shards"))
            new = process_shard(shard, split, args.out, count)
            count += len(new)
            rows += new
            if not args.keep_shards:
                shard.unlink()

    leaks = find_leaks(rows)
    dropped = {}
    for split in SPLITS:
        with open(args.out / split / "manifest.jsonl", "w", encoding="utf-8") as f:
            for row in (r for r in rows if r["split"] == split):
                if row["id"] in leaks:
                    dropped[row["id"]] = leaks[row["id"]]["reason"]
                elif split == "train" and UNTRUSTED & set(row["issues"]):
                    dropped[row["id"]] = "untrusted label"
                else:
                    record = {"id": row["id"], "image": f"images/{row['id']}.jpg", "target": row["target"], "tags": row["issues"]}
                    f.write(json.dumps(record, ensure_ascii=False) + "\n")

    total = Counter(r["split"] for r in rows)
    lost = Counter(i.split("-")[1] for i in dropped)
    report = {
        "revision": REVISION,
        "kept": {s: total[s] - lost[s] for s in SPLITS},
        "dropped": Counter(f"{i.split('-')[1]}: {reason}" for i, reason in dropped.items()),
        "leaks": leaks,
        "untrusted_labels": {r["id"]: r["issues"] for r in rows if UNTRUSTED & set(r["issues"])},
    }
    (args.out / "report.json").write_text(json.dumps(report, indent=2, ensure_ascii=False))
    print(json.dumps({k: report[k] for k in ("kept", "dropped")}, indent=2))


if __name__ == "__main__":
    main()
