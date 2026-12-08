---
title: "Phase 4: Evaluation and error analysis"
status: in-progress
---

# Phase 4: Evaluation and error analysis

## Steps

1. Metrics: valid JSON rate, strict and lenient item F1, subtotal accuracy, tax/fee accuracy, fully correct receipts, latency p50 and p95, and fields to fix against typing everything.
2. Paired bootstrap over receipts (10,000 resamples), including the differences between the fine-tuned model and the other two.
3. `error_analysis.py` writes a 30-case review sheet with images, expected and actual JSON. A person assigns each case to blurry photo, Vietnamese diacritics, thousands separator, discount or other.

## Success Criteria

- [x] Perfect predictions score 1.0 and cost zero fixes; invalid JSON costs the same as typing everything.
- [ ] Every number in the README table comes from `evaluate.py`.
