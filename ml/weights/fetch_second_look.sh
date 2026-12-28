#!/bin/sh
# The CLIP picture model (MIT, 87 MB) is fetched, not kept in git. The checksum makes sure it is the file we measured.
set -eu
cd "$(dirname "$0")"
file=clip_vit_b16_vision.int8.onnx
sum=44eece4fe5fe4e0359a88268a327adf758633a1aade3917690b952bef1501f96
if ! echo "$sum  $file" | sha256sum -c --status 2>/dev/null; then
  curl -fsSL --retry 5 --retry-all-errors --max-time 240 -o "$file.part" \
    https://huggingface.co/Xenova/clip-vit-base-patch16/resolve/342fdf2f67aded64d138ff074745fb4a5d2bba5f/onnx/vision_model_quantized.onnx
  echo "$sum  $file.part" | sha256sum -c --status || { echo "the downloaded model is not the expected file" >&2; exit 1; }
  mv "$file.part" "$file"
fi
