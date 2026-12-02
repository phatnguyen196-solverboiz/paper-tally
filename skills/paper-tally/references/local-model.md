# Local extraction options

With a vision-capable agent, open the receipt and use the bundled validator on the extracted JSON. A local OCR route is available when Python 3.10+, Tesseract 5, and both `vie` and `eng` appear in `tesseract --list-langs`. On Ubuntu the packages are `tesseract-ocr` and `tesseract-ocr-vie`.

From the installed skill folder:

```sh
python scripts/receipt.py receipt.jpg --rules
python scripts/receipt.py --text transcript.txt
python scripts/validate.py draft.json
```

For a learned row classifier, download `paper-tally-q8.gguf` from the [model release](https://github.com/phatnguyen196-solverboiz/paper-tally/releases/tag/v1.0.0). With llama.cpp installed, start the server on your loopback interface:

```sh
llama-server -m paper-tally-q8.gguf --host 127.0.0.1 --port 8080 -c 512
python scripts/receipt.py receipt.jpg --server http://127.0.0.1:8080
```

The classifier receives OCR text one row at a time. Its grammar permits three labels: item, final payable total, or other. The Python assembler copies field values. Read flagged lines against the source. Transcript and direct-vision modes work independently of model installation.
