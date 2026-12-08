---
title: "Phase 2: Baselines and prediction"
status: in-progress
---

# Phase 2: Baselines and prediction

## Steps

1. `predict.py --model gemini|base|adapter` appends raw text, latency and token counts per receipt, so an interrupted run resumes.
2. On a test split the Qwen models need `runs/selected.json` (Gemini does not depend on it), and a finished test run is not repeated.
3. Gemini reads `GEMINI_API_KEY` from the environment and sends it in a header, never in the URL. API failures are retried; they are never stored as model answers.

## Success Criteria

- [x] All models go through the same prompt and parser.
- [x] Latency is measured per image at batch size 1, after a warm-up for local models.
