---
title: "Phase 1: Data and label conversion"
status: done
---

# Phase 1: Data and label conversion

## Steps

1. `contract.py`: the prompt snapshot, the response parser and a port of `processAIResponse`. A test fails if the snapshot differs from `api/scan-receipt.ts`.
2. `cord.py`: parse printed money (`22,500`, `22.500`, `22,500.00`, `Rp 9 736`, `1,200-`, `(1.000)`) and convert CORD labels using the decisions in `plan.md`.
3. `prepare_cord.py`: download the pinned dataset revision one shard at a time, write manifests, and report duplicates across splits (perceptual hash, then identical labels). Drop them from train, and from validation when they also appear in test. Never change test.

## Success Criteria

- [x] Unit tests cover each money format seen in train and validation.
- [x] The duplicate report comes from the real images of all 1,000 receipts.

## Finding

Copies of one photo are at most 9 of 256 hash bits apart and often carry different labels, so the photo alone decides. The next closest pair is beyond the 24-bit threshold.
