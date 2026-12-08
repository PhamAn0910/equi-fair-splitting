# Receipt model: fine-tune and comparison

Can a small open model read receipts for Equi as well as Gemini? This folder fine-tunes Qwen3-VL-4B-Instruct with QLoRA to write the JSON that `api/scan-receipt.ts` expects, then compares three models with the same prompt and the same parser:

- Qwen3-VL-4B as released
- Qwen3-VL-4B with our adapter
- Gemini 3.5 Flash, which the app uses today

## Results

Not run yet. Paste `runs/results.md` and the output of `python error_analysis.py count` here.

## Run it

You need a Google account for Colab (T4 GPU) and a Gemini API key. Open [`colab.ipynb`](colab.ipynb) in Colab and run the cells from top to bottom. Everything that matters is saved to Google Drive, so after a disconnect you can run the cells again.

The same steps on your own machine with an NVIDIA GPU of 16 GB or more, from this folder, after installing PyTorch:

```bash
pip install -r requirements.txt
python prepare_cord.py

for run in r8-t768 r16-t768 r16-t1280; do
  python train.py configs/$run.json
  python predict.py $run data/cord/validation
done
python select_config.py r8-t768 r16-t768 r16-t1280

export GEMINI_API_KEY=...
for model in base finetuned gemini; do
  python predict.py $model data/cord/test
  python predict.py $model data/vn/test
  python predict.py $model data/vn-synthetic/test
done
python evaluate.py

python error_analysis.py build   # then fill in the cause column
python error_analysis.py count
```

If a Vietnamese set is missing, skip its `predict.py` line. `evaluate.py` then leaves that table out and says so. Run the error review once the real photos are in; it does not use the synthetic set.

Tests need no GPU: `python -m pytest tests`.

## Data

**CORD-v2** (CC BY 4.0) has 1,000 Indonesian receipts split 800/100/100. `prepare_cord.py` downloads a pinned revision, converts the labels and writes `data/cord/report.json`. Test keeps all 100 receipts.

CORD repeats photos across its splits, so receipts that also appear in a more protected split are removed:

| Split | Original | Same photo in a protected split | Same label, different photo | Labels that do not add up | Kept |
|---|---|---|---|---|---|
| train | 800 | 27 (14 of them in test) | 8 | 15 | 750 |
| validation | 100 | 1 | 1 | kept | 98 |
| test | 100 | kept | kept | kept | 100 |

**Vietnamese receipts, real photos** (`data/vn/test`, in preparation) will be about 30 readable phone photos picked at random from [MC-OCR 2021](https://doi.org/10.1109/RIVF51545.2021.9642077). The original goal was 50 receipts collected for this project, so expect wider intervals. MC-OCR has no item labels: Claude drafts them and a person checks every receipt against the photo. Claude is not one of the compared models, but a checker can still miss a draft's mistake. Personal data is covered before any model sees a photo; [`vn_testset/GUIDE.md`](vn_testset/GUIDE.md) has the rules.

The licence of MC-OCR is unclear, so its photos are not redistributed here. To rebuild this set, get MC-OCR from its source and use the image ids that will be listed here.

**Vietnamese receipts, synthetic** (`data/vn-synthetic/test`) are 50 images drawn by `vn_testset/make_synthetic.py`, which needs macOS fonts. Their labels are exact, but the blur and the handwriting are simulated. They get their own secondary table, and its intervals only describe this generator. Draw no conclusions about real photos from it.

Both Vietnamese sets are only for testing, never for training or for choosing a configuration. Each is frozen before the first model runs on it. No Equi user images are used anywhere.

### How labels are converted

- `price` is the line price divided by the quantity, as the prompt asks. Weighed goods keep the printed price per kilo.
- Toppings with a price become items, unless the line price already includes them. Free ones are dropped.
- Discounts go to `fees.discount` as a positive number, whether they were printed on a line, as an item or in the summary.
- `subtotal` is the printed subtotal. It is the item sum when none is printed or when there are line discounts.
- Tax is copied as printed, even when the prices already include it.

## How the comparison stays fair

- **Same input.** Every model gets `equi_receipts/prompt.txt`. A test fails if it differs from the app's prompt.
- **Choices use validation only.** `select_config.py` picks the run with the best exact item F1 and refuses to change it once that model has seen a test set.
- **One pass per test set.** `predict.py` never repeats a receipt it has already answered.
- **Only the adapter differs between the two Qwen rows.** Both use the same 4-bit weights and image size.
- **Gemini is not cut short.** The app allows 2,048 output tokens, and Gemini's thinking counts towards them. We allow 8,192 and report how many replies went over the app's limit.

Keep these limits in mind when reading the table:

- CORD's own labels are not perfect. It labelled 28 photos twice, and the two labels agree on 91.5% of items by exact F1 and on 86% of whole receipts. All amounts agree; the differences are in item names. Scores near those values are close to the ceiling.
- Fine-tuning also teaches CORD's labelling habits, which the other two models never saw. The real Vietnamese photos are the better guide to how Equi would behave.
- Gemini gets the full image, while Qwen gets at most 768 or 1,280 image tokens.
- Latency compares a T4 with a network call to Google, so it describes the two setups rather than the models.

## Metrics

| Metric | Meaning |
|---|---|
| Valid JSON | The reply contains an object with an `items` list and a `fees` object |
| Item F1, exact | Name, quantity and price are all right. Case, spaces and punctuation in names are ignored; diacritics count |
| Item F1, similar name | The same, but the name only needs to be 80% similar |
| Subtotal correct | Matches the printed subtotal or the item sum, because the prompt defines it both ways |
| Tax and fees correct | All four fees are right. Many receipts have no fees, so a second row covers only those that do |
| Whole receipt correct | Every item exact, nothing extra, subtotal and fees right |
| Fields to fix | Fields to correct, type or delete, divided by the fields to type by hand. Below 100% saves work |

Amounts may differ by 1 rupiah or dong. Intervals come from 10,000 bootstrap resamples of receipts.

## Publish the adapter

Copy the results into `model_card.md` first, then put your Hugging Face name and the selected run in these commands:

```bash
hf auth login
cp model_card.md runs/r16-t768/adapter/README.md
cp equi_receipts/prompt.txt runs/r16-t768/adapter/
hf upload YOUR_NAME/qwen3-vl-4b-equi-receipts runs/r16-t768/adapter
```
