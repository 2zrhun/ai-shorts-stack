#!/usr/bin/env bash
# Indique quelle configuration utiliser selon la carte graphique.
if ! command -v nvidia-smi >/dev/null 2>&1; then
  echo "❌ Aucune carte NVIDIA détectée (ou pilote absent)."
  echo "   → Lance la stack sans le profil gpu et mets COMFYUI_URL vers un ComfyUI distant (GPU loué)."
  exit 0
fi
nvidia-smi --query-gpu=name,memory.total,driver_version --format=csv,noheader | while IFS=, read -r name mem drv; do
  vram=$(echo "$mem" | grep -o '[0-9]*' | head -1)
  echo "GPU : $name | VRAM : $mem | pilote : $drv"
  if [ "$vram" -ge 20000 ]; then
    echo "✅ Excellent : garde les réglages par défaut (704x1280, 121 images)."
  elif [ "$vram" -ge 12000 ]; then
    echo "✅ OK : réglages par défaut ; si erreur de mémoire, passe en 480x832 / 81 images."
  elif [ "$vram" -ge 8000 ]; then
    echo "⚠️  Juste : mets WAN_WIDTH=480 WAN_HEIGHT=832 WAN_FRAMES=81 et COMFY_ARGS=--lowvram."
  else
    echo "❌ Trop peu de VRAM pour Wan 2.2 en local : utilise un GPU loué (COMFYUI_URL)."
  fi
done
if docker info 2>/dev/null | grep -qi nvidia; then
  echo "✅ Docker voit le runtime NVIDIA."
else
  echo "⚠️  Installe le NVIDIA Container Toolkit pour que Docker accède au GPU :"
  echo "   https://docs.nvidia.com/datacenter/cloud-native/container-toolkit/latest/install-guide.html"
fi
