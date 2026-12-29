#!/usr/bin/env bash
# One-time setup on a rented Linux GPU box (24 GB VRAM, e.g. RTX 3090/4090) with CUDA.
# Installs ComfyUI + the official MiniMax H3 files (Comfy-Org/MiniMax-H3 on Hugging Face),
# then starts ComfyUI on port 8188. Download is ~45 GB; takes 10-20 min on a fast host.
#
#   bash setup.sh            # install + start
#   COMFY_DIR=/workspace/ComfyUI bash setup.sh
#
# Model licence: MiniMax H3 Community License (read it before commercial use):
# https://huggingface.co/MiniMaxAI/MiniMax-H3/blob/main/LICENSE
set -euo pipefail
COMFY_DIR="${COMFY_DIR:-$HOME/ComfyUI}"
HF="https://huggingface.co/Comfy-Org/MiniMax-H3/resolve/main"

if [ ! -d "$COMFY_DIR" ]; then
  git clone --depth 1 https://github.com/comfyanonymous/ComfyUI "$COMFY_DIR"
  pip install -r "$COMFY_DIR/requirements.txt"
fi

get() {  # get <subfolder/file> <models dir>
  local dest="$COMFY_DIR/models/$2/$(basename "$1")"
  mkdir -p "$(dirname "$dest")"
  if [ -s "$dest" ]; then echo "have  $(basename "$1")"; return; fi
  echo "fetch $(basename "$1")"
  curl -fL --retry 5 -C - -o "$dest.part" "$HF/$1" && mv "$dest.part" "$dest"
}
get diffusion_models/minimax_h3_ref2va_pruned_int8_convrot.safetensors diffusion_models
get loras/minimax_h3_ref2v_turbo_4step_v0.1_comfyui_bf16.safetensors  loras
get text_encoders/qwen3vl_32b_minimax_h3_nvfp4_awq.safetensors        text_encoders
get vae/minimax_h3_video_vae_int8_convrot.safetensors                 vae
get vae/minimax_h3_audio_vae_fp32.safetensors                         vae

cd "$COMFY_DIR"
exec python main.py --listen "${COMFY_BIND:-127.0.0.1}" --port 8188
