"""QLoRA fine-tuning on CORD train. Rerun the same command to resume after a disconnect."""
import argparse
import json
import math
import random
import time
from pathlib import Path

import torch
from peft import (
    LoraConfig, get_peft_model, get_peft_model_state_dict, prepare_model_for_kbit_training, set_peft_model_state_dict,
)

from equi_receipts.contract import target_text
from equi_receipts.data import load_dataset
from equi_receipts.model import build_inputs, load_base, load_processor

# Language layers only: the vision encoder keeps its pretrained weights.
TARGETS = r".*language_model.*\.(q_proj|k_proj|v_proj|o_proj|gate_proj|up_proj|down_proj)"


def lora_config(config):
    return LoraConfig(
        r=config["rank"], lora_alpha=config["alpha"], lora_dropout=config["dropout"],
        target_modules=TARGETS, task_type="CAUSAL_LM",
    )


def answer_loss(model, inputs, answer_length):
    """Cross-entropy on the answer only. Skipping the other logits saves gigabytes on a T4."""
    logits = model(**inputs, logits_to_keep=answer_length + 1, use_cache=False).logits[0, :-1].float()
    return torch.nn.functional.cross_entropy(logits, inputs["input_ids"][0, -answer_length:])


def checkpoint_files(out):
    return [out / "checkpoint-0.pt", out / "checkpoint-1.pt"]


def load_checkpoint(out):
    """The newest readable checkpoint, or None. A disconnect can leave one of the two files incomplete."""
    found = []
    for path in checkpoint_files(out):
        if path.exists() and path.stat().st_size:
            try:
                found.append(torch.load(path, map_location="cpu"))
            except Exception as error:
                print(f"skipping {path}: {error}")
    return max(found, key=lambda state: state["step"], default=None)


def save_checkpoint(out, model, state, slot):
    """Overwrite one of two files in turn. Deleting would fill the Google Drive trash, which counts as used space."""
    torch.save({**state, "adapter": get_peft_model_state_dict(model)}, checkpoint_files(out)[slot])


def train(model, processor, rows, config, out, resume=None, checkpoint_every=25):
    """model is a PEFT model, already holding the adapter weights of resume if that is given."""
    device = next(model.parameters()).device
    cuda = device.type == "cuda"
    params = [p for p in model.parameters() if p.requires_grad]
    group = config["accumulation"]
    per_epoch = math.ceil(len(rows) / group)
    total = per_epoch * config["epochs"]
    warmup = max(1, total // 20)
    optimizer = torch.optim.AdamW(params, lr=config["learning_rate"], weight_decay=0.01)
    schedule = torch.optim.lr_scheduler.LambdaLR(
        optimizer,
        lambda s: min((s + 1) / warmup, 0.5 * (1 + math.cos(math.pi * max(0, s - warmup) / max(1, total - warmup)))),
    )
    scaler = torch.amp.GradScaler(device.type, enabled=cuda)
    step = 0
    if resume:
        step = resume["step"]
        optimizer.load_state_dict(resume["optimizer"])
        schedule.load_state_dict(resume["schedule"])
        scaler.load_state_dict(resume["scaler"])
        print(f"resuming at step {step}/{total}")

    model.train()
    skipped_in_a_row = 0
    while step < total:
        epoch, position = divmod(step, per_epoch)
        order = random.Random(config["seed"] + epoch).sample(range(len(rows)), len(rows))
        batch = order[position * group : (position + 1) * group]
        started, loss_sum = time.time(), 0.0
        for index in batch:
            inputs, length = build_inputs(
                processor, rows[index]["image"], config["max_image_tokens"], target_text(rows[index]["target"])
            )
            with torch.autocast(device.type, dtype=torch.float16, enabled=cuda):
                loss = answer_loss(model, inputs.to(device), length)
            if not torch.isfinite(loss):
                raise FloatingPointError(f"loss is {loss.item()} on {rows[index]['id']}")
            scaler.scale(loss / len(batch)).backward()
            loss_sum += loss.item()
        scaler.unscale_(optimizer)
        norm = torch.nn.utils.clip_grad_norm_(params, 1.0)
        # GradScaler skips a step whose gradients overflowed. A long run of them means training is stuck.
        skipped_in_a_row = 0 if torch.isfinite(norm) else skipped_in_a_row + 1
        if skipped_in_a_row >= 20:
            raise FloatingPointError("gradients overflowed 20 steps in a row")
        scaler.step(optimizer)
        scaler.update()
        optimizer.zero_grad(set_to_none=True)
        schedule.step()
        step += 1

        log = {
            "step": step, "of": total, "loss": round(loss_sum / len(batch), 4), "grad_norm": round(float(norm), 3),
            "seconds": round(time.time() - started, 1),
            "peak_gb": round(torch.cuda.max_memory_allocated() / 1e9, 2) if cuda else None,
        }
        print(json.dumps(log), flush=True)
        with open(out / "log.jsonl", "a") as f:
            f.write(json.dumps(log) + "\n")
        if step % checkpoint_every == 0 and step < total:
            save_checkpoint(out, model, {
                "step": step, "optimizer": optimizer.state_dict(),
                "schedule": schedule.state_dict(), "scaler": scaler.state_dict(),
            }, slot=step // checkpoint_every % 2)
    model.save_pretrained(out / "adapter")
    for path in checkpoint_files(out):
        if path.exists():
            path.write_bytes(b"")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("config", type=Path, help="for example configs/r16-t768.json")
    parser.add_argument("--data", default="data/cord/train")
    parser.add_argument("--runs", type=Path, default=Path("runs"))
    args = parser.parse_args()

    config = json.loads(args.config.read_text())
    out = args.runs / args.config.stem
    if (out / "adapter").exists():
        print(f"{out / 'adapter'} already exists, nothing to do")
        return
    out.mkdir(parents=True, exist_ok=True)
    (out / "config.json").write_text(json.dumps(config, indent=2))

    torch.manual_seed(config["seed"])
    base = load_base()
    base = prepare_model_for_kbit_training(base, gradient_checkpointing_kwargs={"use_reentrant": False})
    model = get_peft_model(base, lora_config(config))
    resume = load_checkpoint(out)
    if resume:
        set_peft_model_state_dict(model, resume["adapter"])
        print(f"resuming after step {resume['step']}")
    model.print_trainable_parameters()
    train(model, load_processor(), load_dataset(args.data), config, out, resume)


if __name__ == "__main__":
    main()
