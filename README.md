# Paper Tally

Give your agent a Vietnamese shop receipt and ask for the items and the amount paid. Paper Tally extracts the printed names, quantities, unit prices, line totals and final payable amount. It flags unreadable fields and arithmetic disagreements for a second look.

## Install the agent skill

In Codex, ask:

> Use the skill installer to install `skills/paper-tally` from `https://github.com/phatnguyen196-solverboiz/paper-tally`.

Start a new turn or session so the agent can discover the skill. For a manual install, download the [standalone skill ZIP](https://github.com/phatnguyen196-solverboiz/paper-tally/releases/download/v1.0.0/paper-tally-skill.zip) and unpack the complete `paper-tally` folder into your agent's skills directory. The same [skill directory](skills/paper-tally) is available in this repository.

Attach a receipt and try:

> Use $paper-tally on this receipt. Return the original Vietnamese item names and the printed total as JSON. Flag anything you cannot read.

| Input available | How the skill works |
| --- | --- |
| Receipt photo and a vision-capable agent | The agent reads the source pixels and checks the result against the extraction contract. |
| Pasted OCR text | The agent processes the text directly. The bundled CLI also accepts a UTF-8 file. |
| Image and local Tesseract | The CLI uses the Vietnamese and English OCR packs. Rules produce a first draft. |
| Image, Tesseract and the optional fine-tuned model | A local llama.cpp server labels OCR rows. Python parses the amounts and builds the JSON. |

The skill adds no API-key requirement. Vision mode uses the capabilities already available in the host agent. The OCR and model helpers run locally.

## Try it with a sample

The [sample image](examples/workshop-receipt.jpg), [transcript](examples/transcript.txt) and [expected JSON](examples/expected.json) describe the same fictional purchase. From the repository root, use Python 3.10+:

```sh
python skills/paper-tally/scripts/receipt.py --text examples/transcript.txt
python skills/paper-tally/scripts/validate.py examples/expected.json
python -m unittest discover -s tests -v
```

For a harder example, give the agent [this discounted receipt](examples/counter-example.png). In a separate vision-agent trial, the agent preserved both “Trà sen” purchases, kept the obscured “Bánh quế” unit price null and returned the printed 90,000 VND payable after the 3,000 VND discount. [Inspect the checked example output](examples/counter-expected.json).

## Model and evaluation

On **30 held-out synthetic images**, the default local OCR helper read the payable total correctly on **29/30** and matched the complete receipt on **24/30**. Its p95 latency was **0.27 seconds**. The optional tuned model recovered **10/30** documents, so the local helper defaults to rules. [Full benchmark, downloadable test photos and cost estimates](benchmark/README.md) · [Model card](MODEL_CARD.md)

Paper Tally uses OCR to read the characters. A fine-tuned [SmolLM2-135M-Instruct](https://huggingface.co/HuggingFaceTB/SmolLM2-135M-Instruct) decoder reads one OCR row and chooses **item**, **final total**, or **other**. A llama.cpp grammar restricts generation to these three labels. Deterministic code assembles the JSON. The validator supports fractional quantities and partial rows during agent review. The automatic row parser targets a four-column layout with whole-number quantities.

The CPU training reference rounds transformer linear weights to NF4 in blocks of 64 values, then caches dequantized weights in memory. It trains rank-8 LoRA adapters on the last six layers' query and value projections. This simulates 4-bit base weights and uses dense CPU working memory. The tokenizer and token embeddings stay frozen. Validation cross-entropy selects the checkpoint. Merged weights are exported as Q8_0 GGUF for deployment.

The generator creates 64 training, 15 validation and 30 test receipts. Each split has separate merchants, product names and random seeds. Training uses labeled **rendering rows**, validation uses clean rendering rows, and the end-to-end test starts from JPEG pixels. Test receipts cover clean, tilted, dim, blurred and simulated creased images. The template family and vocabulary of financial labels are shared across splits.

To reproduce the training and deployment measurement on a Linux CPU runner, see [the pinned dependencies](requirements-train.txt), [training workflow](.github/workflows/measure.yml) and [evaluation runner](tools/measure.sh). The workflow measures all three routes on identical test images. Name F1 compares a multiset. Numeric-field F1 compares multisets of (name, value), penalizing a value assigned to the wrong item. Document exact match preserves row order. End-to-end latency includes OCR, classification and JSON assembly, with the server already loaded.

## Boundaries

The scope is Vietnamese VND retail receipts. The samples are synthetic. Handwriting, complex VAT invoices, unseen layouts and real merchant documents need separate evaluation. An empty review-flag list means only that the implemented checks passed. Always compare important amounts with the source image.
