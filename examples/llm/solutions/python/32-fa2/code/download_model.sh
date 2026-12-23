#!/bin/sh
# Downloads nanochat-d20, a model with 561 million weights that was trained with
# https://github.com/karpathy/nanochat. You need curl and python3.
#
# It goes to ~/.cache/opencrafters/models. Set OPENCRAFTERS_MODELS to use
# another directory (also when you run the tests).
set -e
dir="${OPENCRAFTERS_MODELS:-$HOME/.cache/opencrafters/models}/nanochat-d20"
url="https://huggingface.co/nanochat-students/nanochat-d20/resolve/2c8093277a59773232c04144e296e7995f06233d"
mkdir -p "$dir"

for file in config.json tokenizer.json model.safetensors; do
  if [ ! -f "$dir/$file" ]; then
    echo "Downloading $file"
    # Continues where an interrupted download stopped.
    curl -fL -C - -o "$dir/$file.part" "$url/$file"
    mv "$dir/$file.part" "$dir/$file"
  fi
done

# tokenizer.json spells the bytes of a token with an alphabet of its own. This
# writes them in hexadecimal instead, one token per line.
python3 - "$dir" <<'PYTHON'
import json, os, sys

directory = sys.argv[1]
with open(os.path.join(directory, "tokenizer.json"), encoding="utf-8") as f:
    data = json.load(f)
visible = [*range(33, 127), *range(161, 173), *range(174, 256)]
hidden = [b for b in range(256) if b not in visible]
byte = {chr(b): b for b in visible} | {chr(256 + i): b for i, b in enumerate(hidden)}
tokens = sorted(data["model"]["vocab"], key=data["model"]["vocab"].get)
with open(os.path.join(directory, "special_tokens.json"), "w") as f:
    json.dump({t["content"]: t["id"] for t in data["added_tokens"]}, f, indent=2)
with open(os.path.join(directory, "tokenizer.txt"), "w") as f:
    f.writelines(bytes(byte[c] for c in token).hex() + "\n" for token in tokens)
PYTHON
echo "The model is in $dir"
