---
title: "Fine-tune a receipt-reading VLM for Equi"
description: "QLoRA fine-tune of Qwen3-VL-4B on CORD-v2 to emit the scan-receipt JSON, compared fairly with the base model and Gemini 3.5 Flash."
status: in-progress
priority: P2
effort: 3d
branch: fix
tags: [feature, experimental, ml, api]
blockedBy: []
blocks: []
created: 2026-12-08
---

# Fine-tune a receipt-reading VLM for Equi

## Outcome

A results table comparing three models (Qwen3-VL-4B base, Qwen3-VL-4B + our adapter, Gemini 3.5 Flash) on two test sets (CORD-v2 test, about 30 real Vietnamese receipts), reproducible by someone else from `ml/README.md`.

## Constraints

- Every model gets the current `PROMPT_TEXT` from `api/scan-receipt.ts` and is parsed by the same code.
- Training fits a Colab T4 (16 GB): 4-bit NF4, fp16, capped image pixels.
- Configurations are chosen on validation only. Each model runs once on each test set.
- No Equi user images. Vietnamese receipts are test-only and have personal data removed.
- The GitHub repository is public, so datasets, photos, predictions and keys stay out of git.

## Non-goals

- Changing the production prompt, or hosting the model.
- Training on Vietnamese receipts.

## Decisions

| Topic | Decision | Evidence or reason |
|---|---|---|
| Unit price | Line price divided by quantity | Rule 1 of the prompt |
| Priced sub-items | Become separate items; unpriced or zero-price modifiers are dropped | On train+validation the sum matches the printed total with them in 19 of 23 receipts, without them in 3 |
| Line discounts | Go to `fees.discount` as a positive number | Prices are gross in 28 of 35 receipts, and the app subtracts `discount` from the item sum |
| Subtotal | Printed subtotal, else the item sum. Scoring accepts either | The prompt defines it both ways, and the two differ in about 9% of receipts |
| Tax already inside prices | Keep the printed tax | The prompt asks for it. In 24 of 385 taxed receipts the app would then add tax twice, which is a product issue outside this plan |
| Primary metric | Strict item F1: normalized name, quantity and price all right | A lenient F1 (name similarity of at least 0.8) is reported beside it |
| Gemini output cap | 8192 tokens, with thinking left at its default | The app caps output at 2048. We record how many replies would exceed that instead of scoring truncation as reading errors |
| Real Vietnamese set | About 30 random readable photos from MC-OCR 2021, labels drafted by Claude and checked by the user | Confirmed by the user on 2026-12-08 in place of 50 self-collected receipts. The licence is unclear, so only the source and image ids are shared |
| Synthetic Vietnamese set | 50 generated receipts in a separate secondary table | Never merged with real photos, and not used for training, selection or the error review |
| Order of work | CORD and synthetic run first; the real photos are added later | Collecting real receipts should not block training |
| Base model | Same 4-bit weights and same pixel cap as the selected adapter | Isolates the effect of fine-tuning |

## Phases

| # | Phase | Status | Depends on | Owns |
|---|-------|--------|------------|------|
| 1 | [Data and label conversion](./phase-01-data-and-label-conversion.md) | Done | — | `ml/equi_receipts/{contract,cord}.py`, `ml/prepare_cord.py` |
| 2 | [Baselines and prediction](./phase-02-baselines-and-prediction.md) | Code done, not run | 1 | `ml/predict.py` |
| 3 | [QLoRA training](./phase-03-qlora-training.md) | Code done, CPU-tested only | 1 | `ml/train.py`, `ml/select_config.py`, `ml/configs/` |
| 4 | [Evaluation and error analysis](./phase-04-evaluation-and-error-analysis.md) | Code done, needs predictions | 1 | `ml/equi_receipts/metrics.py`, `ml/evaluate.py`, `ml/error_analysis.py` |
| 5 | [Vietnamese test set](./phase-05-vietnamese-test-set.md) | In progress (separate session) | — (separate session) | `ml/vn_testset/` |
| 6 | [Colab runs and publication](./phase-06-colab-runs-and-publication.md) | Pending | 2–5 | `ml/colab.ipynb`, `ml/README.md` |
| 7 | [App integration behind a flag (optional)](./phase-07-app-integration-behind-a-flag.md) | Pending | 6 | `api/scan-receipt.ts` |

## Dataset format shared by all phases

`ml/data/<name>/<split>/manifest.jsonl`, with images beside it in `images/`. One line per receipt:

```json
{"id": "vn-001", "image": "images/vn-001.jpg", "target": {"items": [{"name": "Phở bò", "price": 65000, "quantity": 2}], "fees": {"tax": 0, "tip": 0, "service_charge": 0, "discount": 0}, "subtotal": 130000}, "tags": []}
```

## Success Criteria

- [ ] One table has all three models on both test sets, with 95% bootstrap intervals.
- [x] Duplicate images across CORD splits are found and removed from train before training.
- [ ] 30 wrong receipts are reviewed and grouped by cause.
- [ ] Someone else can rerun everything from `ml/README.md`.
- [ ] The adapter is on Hugging Face.
