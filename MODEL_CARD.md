# Paper Tally row classifier

This optional model routes a Vietnamese receipt's OCR rows to the item parser, the final-payable parser or neither. It consumes text, one line at a time. Run the Q8_0 GGUF using the [local setup](skills/paper-tally/references/local-model.md). For a new receipt, the skill can also use the host agent's vision or its bundled rules.

## Weights and training

The base is [HuggingFaceTB/SmolLM2-135M-Instruct at 12fd25f](https://huggingface.co/HuggingFaceTB/SmolLM2-135M-Instruct/tree/12fd25f77366fa6b3b4b768ec3050bf629380bac). Paper Tally modifies the transformer linear weights through blockwise NF4 rounding, adds rank-8 attention adapters, merges the selected checkpoint and converts it to llama.cpp Q8_0. The model and its derivatives are distributed with the [Apache License 2.0](MODEL-LICENSE.txt). Attribution for the original model belongs to Hugging Face and the SmolLM2 authors.

Training used 867 automatically labeled rendering rows from 64 synthetic documents. The validation split contains 206 rows from 15 documents. The training run used 92,160 trainable parameters and selected step 48 by minimum validation cross-entropy. Clean validation row accuracy rose from 29.6% to 96.6%. The deployment test uses OCR rows, including character recognition and layout errors. The raw adapter uses parameter names from the repository's CPU training implementation. Use the merged GGUF to run inference.

## Deployment evidence

On 30 held-out synthetic receipt images the tuned model selected the correct payable total on 12 and recovered the entire receipt on 10. The bundled rule-based fallback recovered the whole receipt on 24. A learned row label cannot restore a character that OCR missed. The separate [benchmark](benchmark/README.md) includes per-condition results and per-image predictions. The direct-vision agent trial appears in the repository README. No paid provider was evaluated.

This model targets machine-printed Vietnamese shop receipts in VND. Separate validation is needed for handwriting, complex tax invoices, unfamiliar receipt layouts and real-world accuracy. The generator creates fictional purchases and uses no customer receipts.
