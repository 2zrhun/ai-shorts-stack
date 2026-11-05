"""Configuration lue depuis les variables d'environnement (voir .env.example)."""
import os
from pathlib import Path


def _bool(name: str, default: bool = False) -> bool:
    return os.getenv(name, str(default)).strip().lower() in {"1", "true", "yes", "on"}


DATA_DIR = Path(os.getenv("DATA_DIR", "/data"))
JOBS_DIR = DATA_DIR / "jobs"
MUSIC_DIR = DATA_DIR / "music"
TOPICS_FILE = DATA_DIR / "topics.txt"
HISTORY_FILE = DATA_DIR / "history.txt"
PROMPTS_DIR = Path(os.getenv("PROMPTS_DIR", "/app/prompts"))

# --- Contenu ---
LANGUAGE = os.getenv("CONTENT_LANGUAGE", "français")
DOMAINS = [d.strip() for d in os.getenv("DOMAINS", "").split(",") if d.strip()]
DEFAULT_SCENES = int(os.getenv("SCENES_PER_VIDEO", "5"))

# --- LLM (Claude Code CLI, abonnement Claude via CLAUDE_CODE_OAUTH_TOKEN) ---
CLAUDE_BIN = os.getenv("CLAUDE_BIN", "claude")
CLAUDE_MODEL = os.getenv("CLAUDE_MODEL", "sonnet")
CLAUDE_TIMEOUT = int(os.getenv("CLAUDE_TIMEOUT", "300"))

# --- Source des visuels ---
# auto     : Claude choisit pour chaque plan entre vidéo libre de droits (stock) et image IA animée
# stock    : uniquement Pexels / Pixabay
# ai_image : uniquement images IA animées (effet Ken Burns)
# ai_video : vraie vidéo IA (Wan 2.2) via AI_VIDEO_BACKEND
VISUAL_MODE = os.getenv("VISUAL_MODE", "auto")
AI_VIDEO_BACKEND = os.getenv("AI_VIDEO_BACKEND", "comfyui")  # comfyui | kaggle

# --- Vidéos libres de droits ---
PEXELS_API_KEY = os.getenv("PEXELS_API_KEY", "")
PIXABAY_API_KEY = os.getenv("PIXABAY_API_KEY", "")
PEXELS_API = os.getenv("PEXELS_API", "https://api.pexels.com").rstrip("/")
PIXABAY_API = os.getenv("PIXABAY_API", "https://pixabay.com/api").rstrip("/")
USED_STOCK_FILE = DATA_DIR / "used_stock.txt"

# --- Images IA (essayées dans l'ordre) ---
IMAGE_PROVIDERS = [p.strip() for p in os.getenv("IMAGE_PROVIDERS", "cloudflare,pollinations,local").split(",") if p.strip()]
CF_ACCOUNT_ID = os.getenv("CF_ACCOUNT_ID", "")
CF_API_TOKEN = os.getenv("CF_API_TOKEN", "")
CF_API = os.getenv("CF_API", "https://api.cloudflare.com/client/v4").rstrip("/")
CF_IMAGE_MODEL = os.getenv("CF_IMAGE_MODEL", "@cf/black-forest-labs/flux-1-schnell")
POLLINATIONS_URL = os.getenv("POLLINATIONS_URL", "https://image.pollinations.ai").rstrip("/")
LOCAL_IMAGEGEN_URL = os.getenv("LOCAL_IMAGEGEN_URL", "http://imagegen:8001").rstrip("/")

# --- Kaggle (vidéo IA gratuite par lots) ---
KAGGLE_DIR = DATA_DIR / "kaggle"
KAGGLE_WIDTH = int(os.getenv("KAGGLE_WIDTH", "480"))
KAGGLE_HEIGHT = int(os.getenv("KAGGLE_HEIGHT", "832"))
KAGGLE_FRAMES = int(os.getenv("KAGGLE_FRAMES", "81"))

# --- Vidéo (ComfyUI + Wan 2.2 TI2V 5B) ---
COMFYUI_URL = os.getenv("COMFYUI_URL", "http://comfyui:8188").rstrip("/")
WAN_UNET = os.getenv("WAN_UNET", "wan2.2_ti2v_5B_fp16.safetensors")
WAN_TEXT_ENCODER = os.getenv("WAN_TEXT_ENCODER", "umt5_xxl_fp8_e4m3fn_scaled.safetensors")
WAN_VAE = os.getenv("WAN_VAE", "wan2.2_vae.safetensors")
WAN_WIDTH = int(os.getenv("WAN_WIDTH", "704"))
WAN_HEIGHT = int(os.getenv("WAN_HEIGHT", "1280"))
WAN_FRAMES = int(os.getenv("WAN_FRAMES", "121"))  # 121 images à 24 i/s = ~5 s
WAN_FPS = int(os.getenv("WAN_FPS", "24"))
WAN_STEPS = int(os.getenv("WAN_STEPS", "20"))
WAN_CFG = float(os.getenv("WAN_CFG", "5"))
COMFY_TIMEOUT = int(os.getenv("COMFY_TIMEOUT", "1800"))  # par plan

# --- Voix (Kokoro-FastAPI) ---
TTS_URL = os.getenv("TTS_URL", "http://kokoro:8880").rstrip("/")
TTS_VOICE = os.getenv("TTS_VOICE", "ff_siwis")
TTS_SPEED = float(os.getenv("TTS_SPEED", "1.05"))

# --- Montage ---
OUT_W, OUT_H, OUT_FPS = 1080, 1920, 30
SUBTITLES = os.getenv("SUBTITLES", "whisper")  # whisper | simple | off
WHISPER_MODEL = os.getenv("WHISPER_MODEL", "small")
SUB_FONT = os.getenv("SUB_FONT", "DejaVu Sans")
MUSIC_VOLUME = float(os.getenv("MUSIC_VOLUME", "0.12"))

# --- Publication (Postiz auto-hébergé) ---
POSTIZ_URL = os.getenv("POSTIZ_URL", "").rstrip("/")  # ex: http://host.docker.internal:4007/api
POSTIZ_API_KEY = os.getenv("POSTIZ_API_KEY", "")
TIKTOK_PRIVACY = os.getenv("TIKTOK_PRIVACY", "PUBLIC_TO_EVERYONE")
TIKTOK_METHOD = os.getenv("TIKTOK_METHOD", "DIRECT_POST")
YOUTUBE_VISIBILITY = os.getenv("YOUTUBE_VISIBILITY", "public")

# --- Mode test (sans GPU / sans Claude / sans TTS) ---
MOCK_LLM = _bool("MOCK_LLM")
MOCK_VIDEO = _bool("MOCK_VIDEO")      # plans ComfyUI factices
MOCK_VISUALS = _bool("MOCK_VISUALS")  # vidéos stock et images IA factices
MOCK_TTS = _bool("MOCK_TTS")
