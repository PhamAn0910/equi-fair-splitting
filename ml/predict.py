"""Run one model over one dataset. Rerun the same command to resume."""
import argparse
import base64
import json
import os
import time
from pathlib import Path

from equi_receipts.contract import PROMPT
from equi_receipts.data import load_dataset, read_jsonl

GEMINI_URL = "https://generativelanguage.googleapis.com/v1beta/models/gemini-3.5-flash:generateContent"
APP_OUTPUT_LIMIT = 2048  # maxOutputTokens in api/scan-receipt.ts


def gemini_predictor():
    """The app's request, except for a higher output cap so that thinking cannot cut the JSON short."""
    import requests

    key = os.environ.get("GEMINI_API_KEY")
    if not key:
        raise SystemExit("Set GEMINI_API_KEY first.")

    def predict(path):
        data = base64.b64encode(Path(path).read_bytes()).decode()
        mime = "image/png" if path.lower().endswith(".png") else "image/jpeg"
        body = {
            "contents": [{"parts": [{"text": PROMPT}, {"inline_data": {"mime_type": mime, "data": data}}]}],
            "generationConfig": {"temperature": 0.1, "maxOutputTokens": 8192, "responseMimeType": "application/json"},
        }
        for attempt in range(6):
            started = time.perf_counter()
            try:
                response = requests.post(GEMINI_URL, headers={"x-goog-api-key": key}, json=body, timeout=180)
            except (requests.ConnectionError, requests.Timeout) as error:
                problem = type(error).__name__
            else:
                seconds = time.perf_counter() - started
                if response.ok:
                    break
                problem = f"HTTP {response.status_code}: {response.text[:300]}"
                if response.status_code != 429 and response.status_code < 500:
                    raise SystemExit(f"Gemini refused the request. {problem}")
            print(f"retrying after {problem}", flush=True)
            time.sleep(min(60, 5 * 2**attempt))
        else:
            raise SystemExit("Gemini kept failing. Run the same command later to resume.")
        reply = response.json()
        candidate = (reply.get("candidates") or [{}])[0]
        parts = candidate.get("content", {}).get("parts", [])
        usage = reply.get("usageMetadata", {})
        tokens = usage.get("candidatesTokenCount", 0) + usage.get("thoughtsTokenCount", 0)
        return {
            "text": "".join(p.get("text", "") for p in parts if not p.get("thought")),
            "seconds": seconds,
            "output_tokens": tokens,
            "over_app_limit": tokens > APP_OUTPUT_LIMIT,
            "finish": candidate.get("finishReason"),
            "model": reply.get("modelVersion"),
        }

    return predict


def qwen_predictor(adapter, max_image_tokens):
    import torch
    from equi_receipts.model import build_inputs, load_base, load_processor

    processor, model = load_processor(), load_base()
    if adapter:
        from peft import PeftModel

        model = PeftModel.from_pretrained(model, adapter)
    model.eval()

    @torch.inference_mode()
    def predict(path):
        started = time.perf_counter()
        inputs, _ = build_inputs(processor, path, max_image_tokens)
        output = model.generate(
            **inputs.to(model.device), max_new_tokens=APP_OUTPUT_LIMIT,
            do_sample=False, temperature=None, top_p=None, top_k=None,
        )
        new = output[0, inputs["input_ids"].shape[1]:]
        return {
            "text": processor.tokenizer.decode(new, skip_special_tokens=True),
            "seconds": time.perf_counter() - started,
            "output_tokens": len(new),
            "max_image_tokens": max_image_tokens,
        }

    return predict


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("model", help="gemini, base, finetuned (the selected run), or a run name such as r16-t768")
    parser.add_argument("data", type=Path, help="for example data/cord/validation")
    parser.add_argument("--runs", type=Path, default=Path("runs"))
    parser.add_argument("--max-image-tokens", type=int, help="only for trying base on validation")
    parser.add_argument("--limit", type=int, help="only the first N receipts, not allowed on a test set")
    args = parser.parse_args()

    is_test = args.data.name == "test"
    if is_test and (args.limit or args.max_image_tokens or args.model not in ("gemini", "base", "finetuned")):
        parser.error("a test set accepts only gemini, base or finetuned, without extra options")
    selected_file = args.runs / "selected.json"
    selected = json.loads(selected_file.read_text()) if selected_file.exists() else None
    if not selected and (args.model == "finetuned" or (is_test and args.model == "base")):
        parser.error("run select_config.py on validation first")

    rows = load_dataset(args.data)[: args.limit]
    # A trial resolution gets its own folder, so its replies never mix with the default ones.
    name = f"base-t{args.max_image_tokens}" if args.model == "base" and args.max_image_tokens else args.model
    out = args.runs / "predictions" / name / f"{args.data.parent.name}-{args.data.name}.jsonl"
    out.parent.mkdir(parents=True, exist_ok=True)
    done = {r["id"] for r in read_jsonl(out)} if out.exists() else set()
    todo = [r for r in rows if r["id"] not in done]
    if not todo:
        print(f"{out} is complete, nothing to do")
        return

    if args.model == "gemini":
        predict = gemini_predictor()
    elif args.model == "base":
        tokens = args.max_image_tokens or (selected["max_image_tokens"] if selected else 768)
        predict = qwen_predictor(None, tokens)
    else:
        run = args.runs / (selected["run"] if args.model == "finetuned" else args.model)
        predict = qwen_predictor(run / "adapter", json.loads((run / "config.json").read_text())["max_image_tokens"])
    if args.model != "gemini":
        predict(todo[0]["image"])  # warm-up, so the first latency is not an outlier

    with open(out, "a", encoding="utf-8") as f:
        for i, row in enumerate(todo, len(done) + 1):
            result = {"id": row["id"], **predict(row["image"])}
            f.write(json.dumps(result, ensure_ascii=False) + "\n")
            f.flush()
            print(f"{i}/{len(rows)} {row['id']} {result['seconds']:.1f}s", flush=True)


if __name__ == "__main__":
    main()
