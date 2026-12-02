# Receipt extraction benchmark

Thirty held-out JPEGs contain fictional purchases across five rendering conditions. Each route received the same pixels. The test ran on an Ubuntu 24.04 GitHub-hosted CPU runner with Tesseract Vietnamese + English OCR. Both model runs used llama.cpp b6800 with Q8_0 weights, one inference slot and three model threads. The model was loaded before timing. Each document was processed once per route. See the [original training and evaluation run](https://github.com/phatnguyen196-solverboiz/paper-tally/actions/runs/46847936978).

| Route | Item name F1 | Qty F1 | Unit price F1 | Line total F1 | Payable exact | Document exact | p95 seconds | Mean seconds |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| OCR + rules | .9239 | .9239 | .9239 | .9239 | 29/30 | 24/30 | 0.270 | 0.240 |
| OCR + base model | .9239 | .9239 | .9239 | .9239 | 0/30 | 0/30 | 1.354 | 1.178 |
| OCR + tuned model | .9239 | .9239 | .9239 | .9239 | 12/30 | 10/30 | 1.357 | 1.155 |

The four F1 values coincide on this test. Numeric fields are keyed by product name, and OCR name errors affect all four scores. The models share the same numeric parser. Fine-tuning improved final-total selection over the original model. The explicit final-total labels in this template family favor the rule-based classifier.

The six rule-based document misses included a silent accent error on the creased image `test-009.jpg`. OCR returned “Tra sen” for “Trà sen” while every amount matched. Five other unsuccessful documents drew review flags. The direct-vision skill trial in the main README is a separate single example and has no aggregate score.

## Time and cost for 10,000 receipts

At the measured mean durations, one warm worker would take about **0.67 hours** with rules, **3.27 hours** with the base model and **3.21 hours** with the tuned model. At an illustrative **USD 0.10 per worker-hour**, those times correspond to **USD 0.07**, **0.33** and **0.32** per 10,000 receipts. These are extrapolations from 30 images. They exclude cold starts, storage, training and human review. Supply your own worker-hour price for a deployment estimate. The local extraction paths incur zero per-call API charges.

## Inspect or reproduce

[Results by condition](results.json), [training history](training.json) and [image IDs with expected outputs](targets.json) are versioned. The [evaluation download](https://github.com/phatnguyen196-solverboiz/paper-tally/releases/download/v1.0.0/paper-tally-evaluation.zip) contains all 30 original test images, line roles, OCR text, timings and per-image predictions for all three routes. The release includes SHA-256 checksums.

To compare a commercial provider or another agent on the same photos, collect one UTF-8 JSONL record per image with the following fields. This scorer runs offline.

| Field | Content |
| --- | --- |
| `image` | Released filename, e.g. `test-000.jpg`. |
| `output` | Object following the skill's receipt and review-flags contract. |
| `seconds` | Full request latency for this image, including retries. |
| `cost_usd` | Optional actual provider cost for this image, including retries. Supply a value for every record to estimate cost per 10,000. |

Run `python -m paper_tally.score_external predictions.jsonl` from the repository root. Supply all 30 IDs once. For a failed extraction, submit an empty item list, the known currency or null, a null total and a review flag describing the failure. The scorer rejects missing IDs and duplicates. Commercial-provider accuracy, latency and pricing were not measured in this release.
