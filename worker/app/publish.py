"""Publication sur TikTok, YouTube Shorts et Instagram Reels via l'API publique de Postiz."""
from datetime import datetime, timezone
from pathlib import Path

import requests

from . import config

PLATFORM_IDS = {
    "tiktok": {"tiktok"},
    "youtube": {"youtube"},
    "instagram": {"instagram", "instagram-standalone"},
}


class PublishError(RuntimeError):
    pass


def _headers() -> dict:
    if not (config.POSTIZ_URL and config.POSTIZ_API_KEY):
        raise PublishError("POSTIZ_URL et POSTIZ_API_KEY doivent être définis dans .env.")
    return {"Authorization": config.POSTIZ_API_KEY}


def _api(path: str) -> str:
    return f"{config.POSTIZ_URL}/public/v1{path}"


def list_integrations() -> list[dict]:
    r = requests.get(_api("/integrations"), headers=_headers(), timeout=30)
    if r.status_code != 200:
        raise PublishError(f"Postiz /integrations : {r.status_code} {r.text[:300]}")
    return r.json()


def upload(video: Path) -> dict:
    with video.open("rb") as f:
        r = requests.post(_api("/upload"), headers=_headers(),
                          files={"file": (video.name, f, "video/mp4")}, timeout=600)
    if r.status_code not in (200, 201):
        raise PublishError(f"Postiz /upload : {r.status_code} {r.text[:300]}")
    data = r.json()
    return {"id": data["id"], "path": data["path"]}


def _settings(identifier: str, script: dict) -> dict:
    title = script["title"][:90]
    if identifier == "tiktok":
        return {"__type": "tiktok", "title": title, "privacy_level": config.TIKTOK_PRIVACY,
                "duet": False, "stitch": False, "comment": True, "autoAddMusic": "no",
                "brand_content_toggle": False, "brand_organic_toggle": False,
                "video_made_with_ai": True, "content_posting_method": config.TIKTOK_METHOD}
    if identifier == "youtube":
        yt_title = title if len(title) >= 2 else "Short"
        return {"__type": "youtube", "title": yt_title[:100], "type": config.YOUTUBE_VISIBILITY,
                "selfDeclaredMadeForKids": "no", "thumbnail": None,
                "tags": [{"value": t, "label": t} for t in script.get("hashtags", [])[:10]]}
    return {"__type": identifier, "post_type": "post", "is_trial_reel": False, "collaborators": []}


def publish(video: Path, script: dict, platforms: list[str], when: str | None = None) -> dict:
    wanted = set().union(*(PLATFORM_IDS[p] for p in platforms if p in PLATFORM_IDS)) if platforms else set()
    integrations = [i for i in list_integrations()
                    if i.get("identifier") in wanted and not i.get("disabled")]
    if not integrations:
        raise PublishError(f"Aucun compte connecté dans Postiz pour : {', '.join(platforms)}")

    media = upload(video)
    hashtags = " ".join("#" + h.lstrip("#").replace(" ", "") for h in script.get("hashtags", []))
    posts = []
    for integ in integrations:
        content = f"{script['caption']}\n\n{hashtags}".strip()
        if integ["identifier"] == "youtube":
            content += " #Shorts"
        posts.append({
            "integration": {"id": integ["id"]},
            "value": [{"content": content, "image": [{**media, "thumbnailTimestamp": 1000}]}],
            "settings": _settings(integ["identifier"], script),
        })

    body = {
        "type": "schedule" if when else "now",
        "date": when or datetime.now(timezone.utc).isoformat().replace("+00:00", "Z"),
        "shortLink": False,
        "tags": [],
        "posts": posts,
    }
    r = requests.post(_api("/posts"), headers={**_headers(), "Content-Type": "application/json"},
                      json=body, timeout=120)
    if r.status_code not in (200, 201):
        raise PublishError(f"Postiz /posts : {r.status_code} {r.text[:500]}")
    return {"platforms": [i["identifier"] for i in integrations], "media": media, "response": r.json()}
