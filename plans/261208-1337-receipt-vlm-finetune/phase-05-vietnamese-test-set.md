---
title: "Phase 5: Vietnamese test set"
status: in-progress
---

# Phase 5: Vietnamese test set

Runs in its own session and owns only `ml/vn_testset/`.

## Steps

1. Labelling guide in Vietnamese that follows the decisions in `plan.md`.
2. A local tool to redact personal data, strip EXIF and enter labels.
3. A validator for the shared dataset format.
4. A generator for 50 synthetic receipts in `ml/data/vn-synthetic/test/`.
5. Pick about 30 readable photos at random from MC-OCR 2021 and record their image ids.
6. Cover personal data, let Claude draft the labels, and have the user check every receipt.

## Success Criteria

- [x] The tool, the validator and the 50 synthetic receipts are ready.
- [ ] About 30 real receipts pass the validator, with personal data removed and no Equi user images.
- [ ] Labels are finished before any model runs on this set.
