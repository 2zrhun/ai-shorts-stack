"""Voix off avec Kokoro-FastAPI (API compatible OpenAI /v1/audio/speech)."""
import subprocess
from pathlib import Path

import requests

from . import config


def synthesize(text: str, out_path: Path) -> Path:
    if config.MOCK_TTS:
        # Silence d'une durée réaliste (~0,38 s par mot) pour les tests.
        dur = max(2.0, 0.38 * len(text.split()))
        subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-f", "lavfi",
                        "-i", "anullsrc=r=24000:cl=mono", "-t", f"{dur:.2f}", str(out_path)], check=True)
        return out_path
    r = requests.post(
        f"{config.TTS_URL}/v1/audio/speech",
        json={"model": "kokoro", "input": text, "voice": config.TTS_VOICE,
              "response_format": "wav", "speed": config.TTS_SPEED},
        timeout=300,
    )
    if r.status_code != 200:
        raise RuntimeError(f"Kokoro TTS a échoué ({r.status_code}) : {r.text[:500]}")
    out_path.write_bytes(r.content)
    return out_path
