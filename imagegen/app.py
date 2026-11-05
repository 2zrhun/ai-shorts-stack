"""Générateur d'images IA sur processeur (aucun GPU requis), dernier secours gratuit.

Modèle par défaut : stabilityai/sd-turbo (1 à 4 étapes, ~20-60 s par image sur un CPU récent).
Licence : Stability AI Community License (usage commercial autorisé sous 1 M$ de revenus annuels).
"""
import io
import os
import threading

import torch
from diffusers import AutoPipelineForText2Image
from fastapi import FastAPI
from fastapi.responses import Response
from pydantic import BaseModel

MODEL = os.getenv("LOCAL_IMAGE_MODEL", "stabilityai/sd-turbo")
STEPS = int(os.getenv("LOCAL_IMAGE_STEPS", "2"))
torch.set_num_threads(int(os.getenv("LOCAL_IMAGE_THREADS", str(os.cpu_count() or 4))))

app = FastAPI(title="imagegen CPU")
_pipe = None
_lock = threading.Lock()


class Req(BaseModel):
    prompt: str
    seed: int = 0
    width: int = 512
    height: int = 896


def pipe():
    global _pipe
    if _pipe is None:
        _pipe = AutoPipelineForText2Image.from_pretrained(MODEL, torch_dtype=torch.float32)
        _pipe.set_progress_bar_config(disable=True)
    return _pipe


@app.get("/health")
def health():
    return {"ok": True, "model": MODEL, "loaded": _pipe is not None}


@app.post("/generate")
def generate(r: Req):
    w, h = (r.width // 64) * 64, (r.height // 64) * 64
    with _lock:  # une image à la fois : le CPU est déjà saturé
        img = pipe()(prompt=r.prompt, num_inference_steps=STEPS, guidance_scale=0.0, width=w, height=h,
                     generator=torch.Generator().manual_seed(r.seed)).images[0]
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return Response(buf.getvalue(), media_type="image/png")
