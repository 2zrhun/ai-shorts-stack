"""Génère worker/kaggle/ai-shorts-kaggle.ipynb (notebook Kaggle de génération vidéo par lots).

Usage : python3 scripts/build_kaggle_notebook.py
"""
import json
from pathlib import Path

INTRO = """# AI Shorts — vidéo IA gratuite (Wan 2.2) sur GPU Kaggle

1. Réglages du notebook (panneau de droite) : **Accelerator = GPU T4 x2** (ou P100) et **Internet = On**.
2. **Add Input → Upload** : envoie le `batch.zip` téléchargé depuis `http://localhost:8000/kaggle`.
3. **Run All**. Compte 5 à 15 minutes par plan. Le premier lancement télécharge ~17 Go de modèles.
4. Onglet **Output** : télécharge `clips.zip` et renvoie-le sur `http://localhost:8000/kaggle`.

Quota gratuit Kaggle : environ 30 h de GPU par semaine, sessions de 12 h maximum."""

SETUP = r'''# 1) Installation de ComfyUI (hors /kaggle/working pour ne pas alourdir la sortie)
import os, subprocess, sys
COMFY = "/tmp/ComfyUI"
if not os.path.exists(COMFY):
    subprocess.run(["git", "clone", "--depth", "1", "--branch", "v0.44.0",
                    "https://github.com/comfyanonymous/ComfyUI", COMFY], check=True)
    # PyTorch est déjà installé sur Kaggle : on ne le réinstalle pas
    reqs = [l for l in open(f"{COMFY}/requirements.txt").read().splitlines()
            if l.strip() and not l.startswith(("torch", "torchvision", "torchaudio"))]
    subprocess.run([sys.executable, "-m", "pip", "install", "-q", *reqs], check=True)
print("ComfyUI prêt")'''

MODELS = r'''# 2) Modèles Wan 2.2 TI2V 5B (~17 Go)
import os, subprocess
HF = "https://huggingface.co/Comfy-Org"
FILES = {
    "diffusion_models/wan2.2_ti2v_5B_fp16.safetensors":
        f"{HF}/Wan_2.2_ComfyUI_Repackaged/resolve/main/split_files/diffusion_models/wan2.2_ti2v_5B_fp16.safetensors",
    "vae/wan2.2_vae.safetensors":
        f"{HF}/Wan_2.2_ComfyUI_Repackaged/resolve/main/split_files/vae/wan2.2_vae.safetensors",
    "text_encoders/umt5_xxl_fp8_e4m3fn_scaled.safetensors":
        f"{HF}/Wan_2.1_ComfyUI_repackaged/resolve/main/split_files/text_encoders/umt5_xxl_fp8_e4m3fn_scaled.safetensors",
}
for rel, url in FILES.items():
    dest = f"/tmp/ComfyUI/models/{rel}"
    if not os.path.exists(dest):
        os.makedirs(os.path.dirname(dest), exist_ok=True)
        print("Téléchargement", rel)
        subprocess.run(["wget", "-q", "-O", dest + ".part", url], check=True)
        os.rename(dest + ".part", dest)
print("Modèles prêts")'''

SERVER = r'''# 3) Démarrage du serveur ComfyUI en arrière-plan
import subprocess, time, requests
COMFY_URL = "http://127.0.0.1:8188"
server = subprocess.Popen([sys.executable, "main.py", "--listen", "127.0.0.1", "--port", "8188"],
                          cwd="/tmp/ComfyUI", stdout=open("/tmp/comfy.log", "w"), stderr=subprocess.STDOUT)
for _ in range(180):
    try:
        if requests.get(f"{COMFY_URL}/system_stats", timeout=2).ok:
            break
    except requests.RequestException:
        time.sleep(2)
else:
    print(open("/tmp/comfy.log").read()[-3000:])
    raise RuntimeError("ComfyUI ne démarre pas")
print("ComfyUI en ligne")'''

GENERATE = r'''# 4) Génération des plans du lot
import glob, json, os, time, zipfile, requests
COMFY_URL = globals().get("COMFY_URL", "http://127.0.0.1:8188")
INPUT_ROOT = globals().get("INPUT_ROOT", "/kaggle/input")
OUT = globals().get("OUT", "/kaggle/working")
MAX_HOURS = 11.0  # marge avant la limite de 12 h de session
NEG = ("blurry, low quality, worst quality, jpeg artifacts, static, still image, overexposed, subtitles, text, "
       "watermark, logo, deformed, disfigured, extra fingers, bad hands, bad face, messy background")

def find_batch():
    hits = glob.glob(f"{INPUT_ROOT}/**/batch.json", recursive=True)
    if not hits:
        for z in glob.glob(f"{INPUT_ROOT}/**/batch.zip", recursive=True):
            zipfile.ZipFile(z).extractall("/tmp/batch")
        hits = glob.glob("/tmp/batch/**/batch.json", recursive=True)
    if not hits:
        raise FileNotFoundError("batch.json introuvable : ajoute batch.zip avec « Add Input → Upload ».")
    return sorted(hits, key=os.path.getmtime)[-1]

def workflow(it):
    return {
        "37": {"class_type": "UNETLoader", "inputs": {"unet_name": "wan2.2_ti2v_5B_fp16.safetensors", "weight_dtype": "default"}},
        "38": {"class_type": "CLIPLoader", "inputs": {"clip_name": "umt5_xxl_fp8_e4m3fn_scaled.safetensors", "type": "wan", "device": "default"}},
        "39": {"class_type": "VAELoader", "inputs": {"vae_name": "wan2.2_vae.safetensors"}},
        "48": {"class_type": "ModelSamplingSD3", "inputs": {"shift": 8, "model": ["37", 0]}},
        "6": {"class_type": "CLIPTextEncode", "inputs": {"text": it["prompt"], "clip": ["38", 0]}},
        "7": {"class_type": "CLIPTextEncode", "inputs": {"text": NEG, "clip": ["38", 0]}},
        "55": {"class_type": "Wan22ImageToVideoLatent", "inputs": {"width": it["width"], "height": it["height"],
               "length": it["frames"], "batch_size": 1, "vae": ["39", 0]}},
        "3": {"class_type": "KSampler", "inputs": {"seed": it["seed"], "steps": it["steps"], "cfg": it["cfg"],
              "sampler_name": "uni_pc", "scheduler": "simple", "denoise": 1, "model": ["48", 0],
              "positive": ["6", 0], "negative": ["7", 0], "latent_image": ["55", 0]}},
        "8": {"class_type": "VAEDecode", "inputs": {"samples": ["3", 0], "vae": ["39", 0]}},
        "57": {"class_type": "CreateVideo", "inputs": {"fps": 24, "images": ["8", 0]}},
        "58": {"class_type": "SaveVideo", "inputs": {"filename_prefix": "shorts/" + it["id"], "format": "auto",
               "codec": "auto", "video": ["57", 0]}},
    }

def find_video(outputs):
    for node_out in outputs.values():
        for items in node_out.values():
            if isinstance(items, list):
                for x in items:
                    if isinstance(x, dict) and str(x.get("filename", "")).lower().endswith((".mp4", ".webm")):
                        return x
    return None

def render(it):
    r = requests.post(f"{COMFY_URL}/prompt", json={"prompt": workflow(it)}, timeout=60)
    r.raise_for_status()
    pid = r.json()["prompt_id"]
    while True:
        time.sleep(5)
        entry = requests.get(f"{COMFY_URL}/history/{pid}", timeout=30).json().get(pid)
        if not entry:
            continue
        if entry.get("status", {}).get("status_str") == "error":
            raise RuntimeError(entry["status"].get("messages"))
        v = find_video(entry.get("outputs", {}))
        if v:
            return requests.get(f"{COMFY_URL}/view", params={"filename": v["filename"],
                                "subfolder": v.get("subfolder", ""), "type": v.get("type", "output")},
                                timeout=300).content

items = json.load(open(find_batch()))
clips_dir = f"{OUT}/clips"
os.makedirs(clips_dir, exist_ok=True)
start = time.time()
for n, it in enumerate(items, 1):
    dest = f"{clips_dir}/{it['id']}.mp4"
    if os.path.exists(dest):
        continue
    if (time.time() - start) / 3600 > MAX_HOURS:
        print("⏱ Limite de temps proche : relance le notebook pour finir le lot.")
        break
    t = time.time()
    try:
        open(dest, "wb").write(render(it))
        print(f"✅ {n}/{len(items)} {it['id']} ({time.time() - t:.0f} s)")
    except Exception as e:
        print(f"❌ {n}/{len(items)} {it['id']} : {e}")

with zipfile.ZipFile(f"{OUT}/clips.zip", "w") as z:
    for f in sorted(glob.glob(f"{clips_dir}/*.mp4")):
        z.write(f, os.path.basename(f))
print(f"📦 {OUT}/clips.zip prêt ({len(glob.glob(clips_dir + '/*.mp4'))} plans) : télécharge-le dans l'onglet Output.")'''


def cell(kind, src):
    c = {"cell_type": kind, "metadata": {}, "source": src.splitlines(keepends=True)}
    if kind == "code":
        c.update(execution_count=None, outputs=[])
    return c


nb = {
    "nbformat": 4, "nbformat_minor": 5,
    "metadata": {"kernelspec": {"name": "python3", "display_name": "Python 3", "language": "python"},
                 "language_info": {"name": "python"},
                 "kaggle": {"accelerator": "nvidiaTeslaT4", "isInternetEnabled": True, "isGpuEnabled": True}},
    "cells": [cell("markdown", INTRO), cell("code", SETUP), cell("code", MODELS),
              cell("code", SERVER), cell("code", GENERATE)],
}
out = Path(__file__).resolve().parent.parent / "worker" / "kaggle" / "ai-shorts-kaggle.ipynb"
out.parent.mkdir(parents=True, exist_ok=True)
out.write_text(json.dumps(nb, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
print(f"Écrit : {out}")
