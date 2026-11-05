"""Génération d'un plan vidéo avec ComfyUI + Wan 2.2 TI2V 5B (texte -> vidéo).

Le graphe reprend le modèle officiel `video_wan2_2_5B_ti2v` de ComfyUI,
converti au format API.
"""
import random
import subprocess
import time
import uuid
from pathlib import Path

import requests

from . import config

NEGATIVE = (
    "blurry, low quality, worst quality, jpeg artifacts, static, still image, overexposed, "
    "subtitles, text, watermark, logo, deformed, disfigured, extra fingers, bad hands, bad face, "
    "fused fingers, messy background, three legs, crowd, walking backwards"
)


class ComfyError(RuntimeError):
    pass


def build_workflow(prompt: str, seed: int, prefix: str) -> dict:
    return {
        "37": {"class_type": "UNETLoader",
               "inputs": {"unet_name": config.WAN_UNET, "weight_dtype": "default"}},
        "38": {"class_type": "CLIPLoader",
               "inputs": {"clip_name": config.WAN_TEXT_ENCODER, "type": "wan", "device": "default"}},
        "39": {"class_type": "VAELoader", "inputs": {"vae_name": config.WAN_VAE}},
        "48": {"class_type": "ModelSamplingSD3", "inputs": {"shift": 8, "model": ["37", 0]}},
        "6": {"class_type": "CLIPTextEncode", "inputs": {"text": prompt, "clip": ["38", 0]}},
        "7": {"class_type": "CLIPTextEncode", "inputs": {"text": NEGATIVE, "clip": ["38", 0]}},
        "55": {"class_type": "Wan22ImageToVideoLatent",
               "inputs": {"width": config.WAN_WIDTH, "height": config.WAN_HEIGHT,
                          "length": config.WAN_FRAMES, "batch_size": 1, "vae": ["39", 0]}},
        "3": {"class_type": "KSampler",
              "inputs": {"seed": seed, "steps": config.WAN_STEPS, "cfg": config.WAN_CFG,
                         "sampler_name": "uni_pc", "scheduler": "simple", "denoise": 1,
                         "model": ["48", 0], "positive": ["6", 0], "negative": ["7", 0],
                         "latent_image": ["55", 0]}},
        "8": {"class_type": "VAEDecode", "inputs": {"samples": ["3", 0], "vae": ["39", 0]}},
        "57": {"class_type": "CreateVideo", "inputs": {"fps": config.WAN_FPS, "images": ["8", 0]}},
        "58": {"class_type": "SaveVideo",
               "inputs": {"filename_prefix": prefix, "format": "auto", "codec": "auto",
                          "video": ["57", 0]}},
    }


def _find_video(outputs: dict) -> dict | None:
    for node_out in outputs.values():
        for items in node_out.values():
            if not isinstance(items, list):
                continue
            for item in items:
                if isinstance(item, dict) and str(item.get("filename", "")).lower().endswith(
                        (".mp4", ".webm", ".mov")):
                    return item
    return None


def generate_clip(prompt: str, out_path: Path, label: str = "") -> Path:
    if config.MOCK_VIDEO:
        return _mock_clip(out_path, label or prompt[:30])

    full_prompt = f"{prompt} Vertical 9:16 composition, cinematic, high detail, smooth motion."
    workflow = build_workflow(full_prompt, random.randint(1, 2**48), f"shorts/{uuid.uuid4().hex[:8]}")
    r = requests.post(f"{config.COMFYUI_URL}/prompt",
                      json={"prompt": workflow, "client_id": "ai-shorts-worker"}, timeout=60)
    if r.status_code != 200:
        raise ComfyError(f"ComfyUI a refusé le workflow ({r.status_code}) : {r.text[:800]}")
    prompt_id = r.json()["prompt_id"]

    deadline = time.time() + config.COMFY_TIMEOUT
    while time.time() < deadline:
        time.sleep(5)
        h = requests.get(f"{config.COMFYUI_URL}/history/{prompt_id}", timeout=30)
        h.raise_for_status()
        entry = h.json().get(prompt_id)
        if not entry:
            continue
        status = entry.get("status", {})
        if status.get("status_str") == "error":
            raise ComfyError(f"Erreur ComfyUI : {status.get('messages')}")
        video = _find_video(entry.get("outputs", {}))
        if video:
            v = requests.get(f"{config.COMFYUI_URL}/view",
                             params={"filename": video["filename"],
                                     "subfolder": video.get("subfolder", ""),
                                     "type": video.get("type", "output")},
                             timeout=300)
            v.raise_for_status()
            out_path.write_bytes(v.content)
            return out_path
        if status.get("completed"):
            raise ComfyError("ComfyUI a terminé sans produire de vidéo.")
    raise ComfyError(f"Délai dépassé ({config.COMFY_TIMEOUT} s) pour la génération du plan.")


def _mock_clip(out_path: Path, label: str) -> Path:
    """Plan de test coloré (aucun GPU nécessaire)."""
    color = random.choice(["0x1f6feb", "0x8957e5", "0x2da44e", "0xbf8700", "0xcf222e"])
    dur = config.WAN_FRAMES / config.WAN_FPS
    subprocess.run(
        ["ffmpeg", "-y", "-loglevel", "error",
         "-f", "lavfi", "-i", f"color=c={color}:s={config.WAN_WIDTH}x{config.WAN_HEIGHT}:r={config.WAN_FPS}:d={dur}",
         "-f", "lavfi", "-i", f"testsrc2=s=300x300:r={config.WAN_FPS}:d={dur}",
         "-filter_complex", "[0][1]overlay=(W-w)/2:(H-h)/2",
         "-c:v", "libx264", "-pix_fmt", "yuv420p", str(out_path)],
        check=True,
    )
    return out_path
