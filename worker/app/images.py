"""Images IA gratuites, animées ensuite avec un effet Ken Burns (zoom / panoramique).

Fournisseurs essayés dans l'ordre de IMAGE_PROVIDERS :
- cloudflare   : Workers AI (FLUX.1 schnell), quota gratuit quotidien
- pollinations : API publique gratuite, sans clé
- local        : service `imagegen` (SD-Turbo sur le processeur, aucun GPU requis)
"""
import base64
import logging
import random
import subprocess
from pathlib import Path
from urllib.parse import quote

import requests

from . import config

log = logging.getLogger("images")
STYLE_SUFFIX = ", vertical composition, highly detailed, cinematic lighting, no text, no watermark"


class ImageError(RuntimeError):
    pass


def _cloudflare(prompt: str, seed: int) -> bytes:
    if not (config.CF_ACCOUNT_ID and config.CF_API_TOKEN):
        raise ImageError("CF_ACCOUNT_ID / CF_API_TOKEN absents")
    r = requests.post(f"{config.CF_API}/accounts/{config.CF_ACCOUNT_ID}/ai/run/{config.CF_IMAGE_MODEL}",
                      headers={"Authorization": f"Bearer {config.CF_API_TOKEN}"},
                      json={"prompt": prompt, "steps": 4}, timeout=120)
    if r.status_code != 200:
        raise ImageError(f"Cloudflare {r.status_code} : {r.text[:200]}")
    data = r.json()
    img = (data.get("result") or {}).get("image")
    if not img:
        raise ImageError(f"Cloudflare : réponse sans image ({str(data)[:200]})")
    return base64.b64decode(img)


def _pollinations(prompt: str, seed: int) -> bytes:
    import re
    import time
    for attempt in range(3):
        r = requests.get(f"{config.POLLINATIONS_URL}/prompt/{quote(prompt[:900])}",
                         params={"width": 768, "height": 1344, "seed": seed, "nologo": "true"}, timeout=180)
        if r.status_code == 402:
            match = re.search(r"Retry after (\d+)s", r.text)
            wait = int(match.group(1)) + 3 if match else 50
            log.info("Pollinations rate limit, attente %ds (tentative %d/3)...", wait, attempt + 1)
            time.sleep(wait)
            continue
        if r.status_code != 200 or not r.headers.get("content-type", "").startswith("image"):
            raise ImageError(f"Pollinations {r.status_code} : {r.text[:200]}")
        return r.content
    raise ImageError("Pollinations : limite de taux persistante après 3 tentatives")


def _local(prompt: str, seed: int) -> bytes:
    r = requests.post(f"{config.LOCAL_IMAGEGEN_URL}/generate",
                      json={"prompt": prompt, "seed": seed, "width": 512, "height": 896}, timeout=600)
    if r.status_code != 200:
        raise ImageError(f"imagegen local {r.status_code} : {r.text[:200]}")
    return r.content


PROVIDERS = {"cloudflare": _cloudflare, "pollinations": _pollinations, "local": _local}


def generate(prompt: str, out_path: Path) -> Path:
    if config.MOCK_VISUALS:
        color = random.choice(["0x264653", "0x2a9d8f", "0xe9c46a", "0xf4a261", "0xe76f51"])
        subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-f", "lavfi",
                        "-i", f"color=c={color}:s=768x1344", "-vf",
                        "drawgrid=w=96:h=96:t=4:c=white@0.5", "-frames:v", "1", str(out_path)], check=True)
        return out_path
    errors = []
    seed = random.randint(1, 2**31 - 1)
    for name in config.IMAGE_PROVIDERS:
        fn = PROVIDERS.get(name)
        if not fn:
            continue
        try:
            data = fn(prompt + STYLE_SUFFIX, seed)
            if len(data) < 1000:
                raise ImageError("image vide")
            out_path.write_bytes(data)
            log.info("Image générée via %s", name)
            return out_path
        except (ImageError, requests.RequestException) as e:
            log.warning("Image : %s indisponible (%s)", name, e)
            errors.append(f"{name}: {e}")
    raise ImageError("Aucun fournisseur d'images n'a répondu : " + " | ".join(errors))


def ken_burns(image: Path, duration: float, out_path: Path, variant: int = 0) -> Path:
    """Anime une image fixe : zoom avant, zoom arrière ou panoramique (1080x1920, 30 i/s)."""
    fps = config.OUT_FPS
    frames = max(int(duration * fps) + 1, 2)
    step = 0.18 / frames  # amplitude totale de zoom ~18 %
    moves = [
        (f"1+{step}*on", "iw/2-(iw/zoom/2)", "ih/2-(ih/zoom/2)"),               # zoom avant
        (f"1.18-{step}*on", "iw/2-(iw/zoom/2)", "ih/2-(ih/zoom/2)"),            # zoom arrière
        ("1.15", f"(iw-iw/zoom)*on/{frames}", "ih/2-(ih/zoom/2)"),              # panoramique ->
        ("1.15", f"(iw-iw/zoom)*(1-on/{frames})", "ih/2-(ih/zoom/2)"),          # panoramique <-
    ]
    z, x, y = moves[variant % len(moves)]
    vf = (f"scale=2160:3840:force_original_aspect_ratio=increase,crop=2160:3840,"
          f"zoompan=z='{z}':x='{x}':y='{y}':d={frames}:s={config.OUT_W}x{config.OUT_H}:fps={fps},"
          f"format=yuv420p")
    proc = subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-loop", "1", "-i", str(image),
                           "-vf", vf, "-frames:v", str(frames), "-c:v", "libx264", "-preset", "medium",
                           "-crf", "20", str(out_path)], capture_output=True, text=True)
    if proc.returncode != 0:
        raise RuntimeError(f"ffmpeg (Ken Burns) a échoué : {proc.stderr[-800:]}")
    return out_path
