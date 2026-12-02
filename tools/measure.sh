#!/usr/bin/env bash
set -euo pipefail
tag=b6800
git clone --quiet --depth 1 --branch "$tag" https://github.com/ggml-org/llama.cpp runs/llama
curl -fsSL --retry 3 "https://github.com/ggml-org/llama.cpp/releases/download/$tag/llama-$tag-bin-ubuntu-x64.zip" -o runs/runtime.zip
echo '1acbf4a98ef27642f09b121def84144dde77b773f1dd6bfd6f131a370c81f7cf  runs/runtime.zip' | sha256sum -c
unzip -q runs/runtime.zip -d runs/runtime
server=$(find runs/runtime -type f -name llama-server -print -quit)
chmod +x "$server"
export LD_LIBRARY_PATH="$(dirname "$server"):${LD_LIBRARY_PATH:-}"
python -m paper_tally.evaluate rules
for variant in base tuned; do
  src=runs/base
  if [[ "$variant" == tuned ]]; then src=runs/merged; fi
  python runs/llama/convert_hf_to_gguf.py "$src" --outfile "runs/$variant.gguf" --outtype q8_0
  "$server" -m "runs/$variant.gguf" --host 127.0.0.1 --port 8080 -c 512 -t 3 -np 1 > "runs/server-$variant.log" 2>&1 &
  pid=$!
  trap 'kill "$pid" 2>/dev/null || true' EXIT
  for i in {1..90}; do
    if curl -fsS http://127.0.0.1:8080/health >/dev/null 2>&1; then break; fi
    if ! kill -0 "$pid" 2>/dev/null; then cat "runs/server-$variant.log"; exit 1; fi
    sleep 1
  done
  python -m paper_tally.evaluate "$variant"
  kill "$pid"; wait "$pid" || true
  trap - EXIT
done
sha256sum runs/tuned.gguf runs/adapter.safetensors > runs/SHA256SUMS
