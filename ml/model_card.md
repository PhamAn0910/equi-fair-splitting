---
base_model: Qwen/Qwen3-VL-4B-Instruct
library_name: peft
license: apache-2.0
datasets:
  - naver-clova-ix/cord-v2
tags: [receipt, vision-language, qlora]
---

# Qwen3-VL-4B receipt reader (QLoRA adapter)

Reads a receipt photo and returns JSON with `items`, `fees` and `subtotal`. Trained for the bill-splitting app Equi.

- **Training data:** CORD-v2 train (Indonesian receipts, CC BY 4.0, by NAVER CLOVA), with labels converted to the Equi schema. No Equi user images.
- **Prompt:** use `prompt.txt` from this repository word for word.
- **Limits:** trained on Indonesian receipts only. Check the amounts before splitting a bill. CORD has no tips, so `tip` is untested.

## Results

Replace this line with `runs/results.md` before uploading.
