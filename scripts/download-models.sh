#!/usr/bin/env bash
# Télécharge les modèles Wan 2.2 TI2V 5B pour ComfyUI (~17 Go au total).
set -euo pipefail
cd "$(dirname "$0")/.."
M=data/comfyui/models
mkdir -p "$M/diffusion_models" "$M/text_encoders" "$M/vae"

get() {  # get <url> <destination>
  if [ -s "$2" ]; then echo "✔ déjà présent : $2"; return; fi
  echo "⬇ $2"
  curl -L --fail --retry 5 -C - -o "$2.part" "$1" && mv "$2.part" "$2"
}

HF=https://huggingface.co/Comfy-Org
get "$HF/Wan_2.2_ComfyUI_Repackaged/resolve/main/split_files/diffusion_models/wan2.2_ti2v_5B_fp16.safetensors" \
    "$M/diffusion_models/wan2.2_ti2v_5B_fp16.safetensors"
get "$HF/Wan_2.2_ComfyUI_Repackaged/resolve/main/split_files/vae/wan2.2_vae.safetensors" \
    "$M/vae/wan2.2_vae.safetensors"
get "$HF/Wan_2.1_ComfyUI_repackaged/resolve/main/split_files/text_encoders/umt5_xxl_fp8_e4m3fn_scaled.safetensors" \
    "$M/text_encoders/umt5_xxl_fp8_e4m3fn_scaled.safetensors"
echo "✅ Modèles prêts."
