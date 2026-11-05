"""Vidéos libres de droits : Pexels puis Pixabay (API gratuites, usage commercial autorisé)."""
import logging
import random
import subprocess
import threading
from pathlib import Path

import requests

from . import config

log = logging.getLogger("stock")
_lock = threading.Lock()


class StockError(RuntimeError):
    pass


def _used() -> set[str]:
    f = config.USED_STOCK_FILE
    return set(f.read_text().split()) if f.exists() else set()


def _mark_used(key: str) -> None:
    with _lock, config.USED_STOCK_FILE.open("a") as f:
        f.write(key + "\n")


def _pexels(query: str, min_dur: float) -> list[dict]:
    if not config.PEXELS_API_KEY:
        return []
    r = requests.get(f"{config.PEXELS_API}/videos/search",
                     params={"query": query, "orientation": "portrait", "size": "medium", "per_page": 20},
                     headers={"Authorization": config.PEXELS_API_KEY}, timeout=30)
    if r.status_code != 200:
        log.warning("Pexels %s : %s", r.status_code, r.text[:200])
        return []
    out = []
    for v in r.json().get("videos", []):
        files = [f for f in v.get("video_files", [])
                 if f.get("file_type") == "video/mp4" and f.get("link") and f.get("height")]
        if not files:
            continue
        # fichier le plus proche de 1920 px de haut, en évitant la 4K inutilement lourde
        best = min(files, key=lambda f: abs(min(f["height"], f["width"] * 16 / 9) - 1920))
        out.append({"key": f"pexels:{v['id']}", "url": best["link"], "duration": v.get("duration", 0),
                    "portrait": best["height"] >= best["width"]})
    return out


def _pixabay(query: str, min_dur: float) -> list[dict]:
    if not config.PIXABAY_API_KEY:
        return []
    r = requests.get(f"{config.PIXABAY_API}/videos/",
                     params={"key": config.PIXABAY_API_KEY, "q": query[:100], "per_page": 20,
                             "safesearch": "true"}, timeout=30)
    if r.status_code != 200:
        log.warning("Pixabay %s : %s", r.status_code, r.text[:200])
        return []
    out = []
    for h in r.json().get("hits", []):
        vids = h.get("videos", {})
        best = vids.get("large") or vids.get("medium")
        if not best or not best.get("url"):
            continue
        out.append({"key": f"pixabay:{h['id']}", "url": best["url"], "duration": h.get("duration", 0),
                    "portrait": best.get("height", 0) >= best.get("width", 1)})
    return out


def find_clip(query: str, min_dur: float, out_path: Path) -> Path:
    """Télécharge un clip correspondant à `query`, jamais utilisé auparavant."""
    if config.MOCK_VISUALS:
        return _mock(out_path, min_dur)
    if not (config.PEXELS_API_KEY or config.PIXABAY_API_KEY):
        raise StockError("Aucune clé PEXELS_API_KEY / PIXABAY_API_KEY configurée.")

    used = _used()
    queries = [query] + ([" ".join(query.split()[:2])] if len(query.split()) > 2 else [])
    for q in queries:
        candidates = [c for c in _pexels(q, min_dur) + _pixabay(q, min_dur) if c["key"] not in used]
        if not candidates:
            continue
        # priorité : vertical, assez long ; puis le plus long
        candidates.sort(key=lambda c: (c["portrait"], c["duration"] >= min_dur, c["duration"]), reverse=True)
        pick = random.choice(candidates[:3])
        with requests.get(pick["url"], stream=True, timeout=120) as r:
            r.raise_for_status()
            with out_path.open("wb") as f:
                for chunk in r.iter_content(1 << 20):
                    f.write(chunk)
        _mark_used(pick["key"])
        log.info("Stock « %s » -> %s", q, pick["key"])
        return out_path
    raise StockError(f"Aucune vidéo libre de droits trouvée pour « {query} ».")


def _mock(out_path: Path, dur: float) -> Path:
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-f", "lavfi",
                    "-i", f"testsrc2=s=1080x1920:r=30:d={max(dur, 3):.2f}",
                    "-c:v", "libx264", "-pix_fmt", "yuv420p", str(out_path)], check=True)
    return out_path
