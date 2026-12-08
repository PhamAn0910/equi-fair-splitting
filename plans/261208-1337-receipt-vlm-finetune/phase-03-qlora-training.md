---
title: "Phase 3: QLoRA training"
status: in-progress
---

# Phase 3: QLoRA training

## Steps

1. Three configurations: rank 8 at 768 image tokens, rank 16 at 768, rank 16 at 1280. One Qwen3-VL image token covers 32×32 pixels.
2. LoRA on the language layers only. Batch size 1, gradient accumulation 8, gradient checkpointing, fp16. Loss on the JSON answer only.
3. Checkpoints go to Google Drive and training resumes from them.
4. `select_config.py` picks the highest strict item F1 on validation and writes `runs/selected.json`.

## Success Criteria

- [x] A CPU smoke test with a tiny random Qwen3-VL trains, saves, reloads and generates.
- [x] The label mask decodes to exactly the target JSON plus the end token.

## Risk

fp16 may produce NaN, and the larger resolution may not fit. Training stops on a non-finite loss, and peak memory is logged.
