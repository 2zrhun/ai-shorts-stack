"""API du worker : n8n crée des jobs, récupère les vidéos prêtes, puis demande la publication."""
import json
import logging
import os
import queue
import threading
import time
import traceback
import uuid
from datetime import datetime, timedelta, timezone
from pathlib import Path

from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse, HTMLResponse
from pydantic import BaseModel, Field

from . import comfy, config, images, kaggle, llm, publish, render, stock, tts

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
log = logging.getLogger("worker")

app = FastAPI(title="AI Shorts worker")
_queue: "queue.Queue[str]" = queue.Queue()
_lock = threading.Lock()


class JobRequest(BaseModel):
    topic: str | None = Field(None, description="Sujet imposé. Vide = prochain sujet de topics.txt, sinon choisi par Claude.")
    domain: str | None = None
    scenes: int | None = Field(None, ge=2, le=10)
    style: str = "cinematic documentary style, natural lighting, rich colors, shallow depth of field"


class ProductJobRequest(BaseModel):
    product_name: str = Field(..., description="Nom du produit")
    product_description: str = Field("", description="Description courte du produit")
    product_price: str = Field("", description="Prix du produit")
    scenes: int | None = Field(4, ge=2, le=6)
    style: str = "close-up product photography, natural lighting, clean background, hands holding product"


class PublishRequest(BaseModel):
    platforms: list[str] = ["tiktok", "youtube", "instagram"]
    when: str | None = Field(None, description="Date ISO 8601 pour programmer ; vide = maintenant.")


# ---------- état des jobs (un fichier JSON par job) ----------

def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _job_path(job_id: str) -> Path:
    if "/" in job_id or ".." in job_id:
        raise HTTPException(400, "Identifiant invalide")
    return config.JOBS_DIR / job_id / "job.json"


def load_job(job_id: str) -> dict:
    p = _job_path(job_id)
    if not p.exists():
        raise HTTPException(404, "Job introuvable")
    return json.loads(p.read_text())


def save_job(job: dict) -> None:
    with _lock:
        job["updated_at"] = _now()
        p = _job_path(job["id"])
        p.parent.mkdir(parents=True, exist_ok=True)
        tmp = p.with_suffix(".tmp")
        tmp.write_text(json.dumps(job, ensure_ascii=False, indent=2))
        tmp.replace(p)


def all_jobs() -> list[dict]:
    return [json.loads(p.read_text()) for p in sorted(config.JOBS_DIR.glob("*/job.json"))]


def enqueue(job: dict) -> None:
    job.update(status="queued", step="en attente")
    save_job(job)
    _queue.put(job["id"])


def _history() -> list[str]:
    return config.HISTORY_FILE.read_text().splitlines() if config.HISTORY_FILE.exists() else []


def _next_topic_from_file() -> tuple[str | None, str | None]:
    """Prend la première ligne de topics.txt (format : `domaine | sujet` ou `sujet`)."""
    with _lock:
        if not config.TOPICS_FILE.exists():
            return None, None
        lines = config.TOPICS_FILE.read_text(encoding="utf-8").splitlines()
        for i, line in enumerate(lines):
            if line.strip() and not line.lstrip().startswith("#"):
                config.TOPICS_FILE.write_text("\n".join(lines[:i] + lines[i + 1:]) + "\n", encoding="utf-8")
                if "|" in line:
                    domain, topic = (s.strip() for s in line.split("|", 1))
                    return topic, domain
                return line.strip(), None
    return None, None


# ---------- visuels ----------

def scene_kind(scene: dict) -> str:
    mode = config.VISUAL_MODE
    if mode in {"stock", "ai_image", "ai_video"}:
        return mode
    return scene.get("visual_type") if scene.get("visual_type") in {"stock", "ai_image"} else "stock"


def _stock_or_image(kind: str, scene: dict, i: int, dur: float, job_dir: Path) -> tuple[Path, str]:
    """Plan en vidéo libre de droits ou en image animée, l'un servant de secours à l'autre."""
    clip = job_dir / f"clip_{i:02d}.part.mp4"
    order = ["stock", "ai_image"] if kind == "stock" else ["ai_image", "stock"]
    errors = []
    for source in order:
        try:
            if source == "stock":
                stock.find_clip(scene.get("stock_query") or scene["visual_prompt"][:60], dur, clip)
            else:
                img = images.generate(scene["visual_prompt"], job_dir / f"image_{i:02d}.png")
                images.ken_burns(img, dur, clip, variant=i)
            clip.replace(job_dir / f"clip_{i:02d}.mp4")
            return clip, source
        except (stock.StockError, images.ImageError) as e:
            log.warning("Plan %d : %s impossible (%s)", i + 1, source, e)
            errors.append(str(e))
    raise RuntimeError(f"Plan {i + 1} : aucun visuel possible. " + " | ".join(errors))


# ---------- auto-publish (limite quotidienne anti-ban) ----------

MAX_DAILY_PUBLISH = int(os.getenv("MAX_DAILY_PUBLISH", "4"))

def _publications_today() -> int:
    today = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    count = 0
    for job in all_jobs():
        pub = job.get("published", {})
        if isinstance(pub, dict) and pub.get("at", "").startswith(today):
            count += 1
    return count


def _can_publish_today() -> bool:
    return _publications_today() < MAX_DAILY_PUBLISH


PUBLISH_HOURS = [int(h) for h in os.getenv("PUBLISH_HOURS", "9,11,13,15,17").split(",")]


def _next_publish_slot() -> str:
    """Trouve le prochain créneau de publication disponible (heures définies dans PUBLISH_HOURS)."""
    tz_name = os.getenv("TZ", "Europe/Paris")
    try:
        import zoneinfo
        tz = zoneinfo.ZoneInfo(tz_name)
    except Exception:
        tz = timezone.utc
    now = datetime.now(tz)
    today = now.date()

    # Compter les publications déjà programmées par créneau
    taken_slots: set[str] = set()
    for job in all_jobs():
        pub = job.get("published", {})
        if isinstance(pub, dict) and pub.get("scheduled_for"):
            taken_slots.add(pub["scheduled_for"][:16])  # "YYYY-MM-DDTHH:MM"

    # Chercher le prochain créneau libre aujourd'hui puis demain
    for day_offset in range(2):
        day = today + timedelta(days=day_offset)
        for hour in PUBLISH_HOURS:
            slot = datetime(day.year, day.month, day.day, hour, 0, tzinfo=tz)
            if slot <= now:
                continue
            slot_key = slot.isoformat()[:16]
            if slot_key not in taken_slots:
                return slot.astimezone(timezone.utc).isoformat().replace("+00:00", "Z")

    # Fallback: publier dans 1h
    return (now + timedelta(hours=1)).astimezone(timezone.utc).isoformat().replace("+00:00", "Z")


def _auto_publish(job: dict) -> None:
    try:
        platforms = [p.strip() for p in os.getenv("PUBLISH_PLATFORMS", "youtube").split(",") if p.strip()]
        video_path = config.JOBS_DIR / job["id"] / job["video"]
        scheduled_for = _next_publish_slot()
        result = publish.publish(video_path, job["script"], platforms, when=scheduled_for)
        job["published"] = {"at": _now(), "scheduled_for": scheduled_for, **result}
        job.update(status="done", step=f"programmé pour {scheduled_for[:16]}")
        save_job(job)
        log.info("[%s] programmé sur %s pour %s", job["id"], platforms, scheduled_for)
    except Exception as e:
        log.error("[%s] auto-publish échoué: %s", job["id"], e)
        job["step"] = f"approuvé, publication échouée: {str(e)[:200]}"
        save_job(job)


# ---------- pipeline (reprenable : chaque étape déjà faite est sautée) ----------

def run_job(job: dict) -> None:
    job_dir = config.JOBS_DIR / job["id"]

    def step(name: str, progress: int) -> None:
        job.update(status="running", step=name, progress=progress)
        save_job(job)
        log.info("[%s] %s", job["id"], name)

    history = _history()
    if not job.get("topic"):
        step("choix du sujet", 2)
        topic, domain = _next_topic_from_file()
        if not topic:
            picked = llm.pick_topic(history)
            topic, domain = picked["topic"], picked["domain"]
        job["topic"], job["domain"] = topic, job.get("domain") or domain

    if not job.get("script"):
        step("écriture du script (Claude)", 5)
        if job.get("product"):
            p = job["product"]
            job["script"] = llm.write_product_script(
                p["name"], p.get("description", ""), p.get("price", ""),
                job["scenes"], job["style"], history)
        else:
            job["script"] = llm.write_script(job["topic"], job.get("domain") or "", job["scenes"],
                                             job["style"], history)
        save_job(job)
    scenes = job["script"]["scenes"]
    n = len(scenes)

    voices = []
    for i, scene in enumerate(scenes):
        v = job_dir / f"voice_{i:02d}.wav"
        if not v.exists():
            step(f"voix off {i + 1}/{n} (Kokoro)", 10 + int(10 * i / n))
            tts.synthesize(scene["narration"], v)
        voices.append(v)

    clips, sources, kaggle_wanted = [], job.get("sources_used") or [None] * n, []
    for i, scene in enumerate(scenes):
        clip = job_dir / f"clip_{i:02d}.mp4"
        clips.append(clip)
        if clip.exists():
            continue
        dur = render.duration(voices[i]) + render.PAD_AFTER
        kind = scene_kind(scene)
        step(f"visuel {i + 1}/{n} ({kind})", 20 + int(65 * i / n))
        if kind == "ai_video" and config.AI_VIDEO_BACKEND == "kaggle":
            kaggle_wanted.append({"index": i, "prompt": scene["visual_prompt"]})
            sources[i] = "kaggle"
        elif kind == "ai_video":
            for attempt in range(2):
                try:
                    part = job_dir / f"clip_{i:02d}.part.mp4"
                    comfy.generate_clip(scene["visual_prompt"], part, label=f"plan {i + 1}")
                    part.replace(clip)
                    break
                except comfy.ComfyError:
                    if attempt == 1:
                        raise
            sources[i] = "comfyui"
        else:
            _, sources[i] = _stock_or_image(kind, scene, i, dur, job_dir)
    job["sources_used"] = sources

    if kaggle_wanted:
        job.update(status="waiting_gpu", step=f"{len(kaggle_wanted)} plan(s) à générer sur Kaggle",
                   kaggle_pending=kaggle_wanted, kaggle_notified=False)
        save_job(job)
        log.info("[%s] en attente de Kaggle (%d plans)", job["id"], len(kaggle_wanted))
        return

    step("montage + sous-titres (FFmpeg)", 90)
    final = render.assemble(job_dir, scenes, clips, voices)

    with _lock, config.HISTORY_FILE.open("a", encoding="utf-8") as f:
        f.write(job["topic"].replace("\n", " ") + "\n")
    job.pop("kaggle_pending", None)
    job.update(status="done", step="terminé", progress=100, video=final.name,
               duration=round(render.duration(final), 1), review_sent=False)
    save_job(job)

    # --- Agent review automatique ---
    if os.getenv("AUTO_REVIEW", "true").lower() in {"1", "true", "yes"}:
        step("review automatique (Claude)", 100)
        try:
            review = llm.review_script(job["script"], job.get("domain", ""))
            job["review"] = review
            save_job(job)
            if review["verdict"] == "approve":
                log.info("[%s] auto-review: APPROUVÉ (scores: %s)",
                         job["id"], {k: review[k] for k in ["accroche", "exactitude", "rythme", "engagement", "titre", "risque_ban"]})
                job.update(status="done", step="approuvé par l'agent")
                save_job(job)
                if _can_publish_today():
                    _auto_publish(job)
                else:
                    job.update(step="approuvé, en attente de publication")
                    save_job(job)
                    log.info("[%s] limite quotidienne atteinte, en attente de publication", job["id"])
            else:
                log.info("[%s] auto-review: REJETÉ — %s", job["id"], review.get("feedback", ""))
                job.update(status="rejected", step=f"rejeté par l'agent: {review.get('feedback', '')[:200]}")
                save_job(job)
        except Exception as e:
            log.warning("[%s] auto-review échoué, en attente manuelle: %s", job["id"], e)


MAX_RETRIES = int(os.getenv("MAX_RETRIES", "3"))
RETRY_DELAY = int(os.getenv("RETRY_DELAY", "30"))


def _worker_loop() -> None:
    while True:
        job_id = _queue.get()
        job = load_job(job_id)
        if job.get("published"):
            log.info("[%s] deja publie, skip", job_id)
            _queue.task_done()
            continue
        retries = job.get("retries", 0)
        started = time.time()
        try:
            run_job(job)
            log.info("[%s] étape terminée en %.0f s (%s)", job_id, time.time() - started, job["status"])
        except Exception as e:  # noqa: BLE001
            retries += 1
            job["retries"] = retries
            if retries < MAX_RETRIES:
                log.warning("[%s] échec (tentative %d/%d), retry dans %ds : %s",
                            job_id, retries, MAX_RETRIES, RETRY_DELAY, e)
                job.update(status="running", step=f"retry {retries}/{MAX_RETRIES} après erreur: {str(e)[:100]}")
                job.pop("error", None)
                save_job(job)
                time.sleep(RETRY_DELAY)
                _queue.put(job_id)
            else:
                log.error("[%s] échec définitif après %d tentatives : %s", job_id, retries, traceback.format_exc())
                job.update(status="failed", error=str(e)[:2000], failure_notified=False)
                save_job(job)
        finally:
            _queue.task_done()


@app.on_event("startup")
def _startup() -> None:
    for d in (config.JOBS_DIR, config.MUSIC_DIR, config.KAGGLE_DIR):
        d.mkdir(parents=True, exist_ok=True)
    Path(os.environ.get("HOME", "/data/home")).mkdir(parents=True, exist_ok=True)
    # Les jobs interrompus par un redémarrage sont remis en file (sauf si déjà publiés ou rejetés).
    for job in all_jobs():
        if job.get("published") or job.get("status") in {"rejected", "done", "failed"}:
            continue
        if job.get("status") in {"queued", "running"}:
            enqueue(job)
    threading.Thread(target=_worker_loop, daemon=True).start()


# ---------- routes ----------

@app.get("/health")
def health() -> dict:
    return {"ok": True, "queue": _queue.qsize(), "visual_mode": config.VISUAL_MODE,
            "mock": {"llm": config.MOCK_LLM, "video": config.MOCK_VIDEO,
                     "visuals": config.MOCK_VISUALS, "tts": config.MOCK_TTS}}


@app.post("/jobs")
def create_job(req: JobRequest) -> dict:
    job = {
        "id": datetime.now().strftime("%Y%m%d-%H%M%S-") + uuid.uuid4().hex[:6],
        "created_at": _now(), "progress": 0,
        "topic": (req.topic or "").strip() or None, "domain": req.domain,
        "scenes": req.scenes or config.DEFAULT_SCENES, "style": req.style,
    }
    enqueue(job)
    return job


@app.post("/jobs/product")
def create_product_job(req: ProductJobRequest) -> dict:
    job = {
        "id": datetime.now().strftime("%Y%m%d-%H%M%S-") + uuid.uuid4().hex[:6],
        "created_at": _now(), "progress": 0,
        "topic": req.product_name, "domain": "product_review",
        "product": {"name": req.product_name, "description": req.product_description, "price": req.product_price},
        "scenes": req.scenes or 4, "style": req.style,
    }
    enqueue(job)
    return job


@app.get("/jobs")
def list_jobs(status: str | None = None) -> list[dict]:
    keys = ("id", "status", "step", "topic", "created_at", "updated_at", "video", "published")
    return [{k: j.get(k) for k in keys} for j in all_jobs() if not status or j.get("status") == status]


@app.post("/jobs/claim")
def claim() -> dict:
    """Donne à n8n UNE chose à traiter, par priorité : échec à signaler, lot Kaggle, vidéo à valider."""
    with _lock:
        jobs = [json.loads(p.read_text()) for p in sorted(config.JOBS_DIR.glob("*/job.json"))]
    for job in jobs:
        if job.get("status") == "failed" and job.get("failure_notified") is False:
            job["failure_notified"] = True
            save_job(job)
            return {"kind": "failed", **job}
    waiting = [j for j in jobs if j.get("status") == "waiting_gpu"]
    fresh = [j for j in waiting if not j.get("kaggle_notified")]
    if fresh:
        for j in fresh:
            j["kaggle_notified"] = True
            save_job(j)
        return {"kind": "kaggle", "jobs": len(waiting),
                "scenes": sum(len(j.get("kaggle_pending", [])) for j in waiting)}
    for job in jobs:
        if job.get("status") == "done" and job.get("review_sent") is False:
            job["review_sent"] = True
            save_job(job)
            return {"kind": "review", **job}
    return {"kind": "none"}


@app.get("/jobs/{job_id}")
def get_job(job_id: str) -> dict:
    return load_job(job_id)


@app.post("/jobs/{job_id}/retry")
def retry_job(job_id: str) -> dict:
    """Relance un job échoué (les étapes déjà faites sont conservées)."""
    job = load_job(job_id)
    job.pop("error", None)
    enqueue(job)
    return job


@app.post("/jobs/{job_id}/review-again")
def review_again(job_id: str) -> dict:
    job = load_job(job_id)
    if job.get("status") != "done":
        raise HTTPException(409, "Vidéo pas prête")
    job["review_sent"] = False
    save_job(job)
    return {"ok": True}


@app.get("/jobs/{job_id}/video")
def get_video(job_id: str):
    job = load_job(job_id)
    if job.get("status") != "done":
        raise HTTPException(409, f"Vidéo pas prête (statut : {job.get('status')})")
    return FileResponse(config.JOBS_DIR / job_id / job["video"], media_type="video/mp4",
                        filename=f"{job_id}.mp4")


@app.post("/jobs/{job_id}/publish")
def publish_job(job_id: str, req: PublishRequest) -> dict:
    job = load_job(job_id)
    if job.get("status") != "done":
        raise HTTPException(409, f"Vidéo pas prête (statut : {job.get('status')})")
    try:
        result = publish.publish(config.JOBS_DIR / job_id / job["video"], job["script"], req.platforms, req.when)
    except publish.PublishError as e:
        raise HTTPException(502, str(e)) from e
    job["published"] = {"at": _now(), **result}
    save_job(job)
    return job["published"]


@app.get("/integrations")
def integrations() -> list[dict]:
    try:
        return publish.list_integrations()
    except publish.PublishError as e:
        raise HTTPException(502, str(e)) from e


kaggle.register(app, all_jobs=all_jobs, save_job=save_job, enqueue=enqueue)


# ---------- page de validation ----------

_REVIEW_HTML = """<!DOCTYPE html>
<html lang="fr">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>AI Shorts · Validation</title>
<style>
*{box-sizing:border-box;margin:0;padding:0}
body{background:#0f0f0f;color:#fff;font-family:system-ui,sans-serif;padding:1rem;max-width:520px;margin:0 auto}
h1{font-size:1.1rem;color:#888;margin-bottom:1.25rem;text-align:center;padding-top:.5rem}
.empty{text-align:center;color:#444;padding:4rem 1rem;font-size:.95rem}
.card{background:#1a1a1a;border-radius:14px;margin-bottom:1.5rem;overflow:hidden}
video{width:100%;max-height:65vh;background:#000;display:block}
.info{padding:1rem}
.topic{font-size:1rem;font-weight:600;margin-bottom:.35rem}
.caption{font-size:.82rem;color:#bbb;margin-bottom:.3rem}
.tags{font-size:.78rem;color:#666;margin-bottom:1rem}
.actions{display:flex;gap:.6rem}
button{flex:1;padding:.7rem;border:none;border-radius:9px;font-size:.95rem;font-weight:700;cursor:pointer;transition:opacity .15s}
.ok{background:#22c55e;color:#fff}
.ko{background:#ef4444;color:#fff}
button:disabled{opacity:.4;cursor:default}
.msg{margin-top:.6rem;font-size:.8rem;text-align:center;min-height:1.1rem}
.green{color:#22c55e}.red{color:#ef4444}
</style>
</head>
<body>
<h1>AI Shorts · Validation</h1>
<div id="app"><p class="empty">Chargement…</p></div>
<script>
async function load(){
  const r=await fetch('/jobs');const jobs=await r.json();
  const pending=jobs.filter(j=>j.status==='done'&&!j.published);
  const app=document.getElementById('app');
  if(!pending.length){app.innerHTML='<p class="empty">Aucune vidéo en attente ✓</p>';return;}
  app.innerHTML=pending.map(j=>`
<div class="card" id="c${j.id}">
  <video src="/jobs/${j.id}/video" controls playsinline preload="metadata"></video>
  <div class="info">
    <div class="topic">${j.topic||j.id}</div>
    <div class="actions">
      <button class="ok" onclick="act('${j.id}','approve',this)">✅ Publier</button>
      <button class="ko" onclick="act('${j.id}','reject',this)">❌ Rejeter</button>
    </div>
    <div class="msg" id="m${j.id}"></div>
  </div>
</div>`).join('');
}
async function act(id,action,btn){
  const card=document.getElementById('c'+id);
  card.querySelectorAll('button').forEach(b=>b.disabled=true);
  const msg=document.getElementById('m'+id);
  msg.textContent=action==='approve'?'Publication en cours…':'Rejet…';
  try{
    const r=await fetch('/jobs/'+id+'/'+action,{method:'POST',headers:{'content-type':'application/json'},body:'{}'});
    if(r.ok){
      msg.className='msg green';
      msg.textContent=action==='approve'?'✅ Publié !':'🗑️ Rejeté.';
      setTimeout(()=>card.remove(),2000);
    }else{
      const e=await r.json().catch(()=>({}));
      msg.className='msg red';msg.textContent='❌ '+(e.detail||'Erreur');
      card.querySelectorAll('button').forEach(b=>b.disabled=false);
    }
  }catch(e){
    msg.className='msg red';msg.textContent='❌ Connexion impossible';
    card.querySelectorAll('button').forEach(b=>b.disabled=false);
  }
}
load();
</script>
</body>
</html>"""


@app.get("/review", response_class=HTMLResponse)
def review_page():
    return _REVIEW_HTML


@app.post("/jobs/{job_id}/approve")
def approve_job(job_id: str) -> dict:
    platforms = [p.strip() for p in os.getenv("PUBLISH_PLATFORMS", "youtube").split(",") if p.strip()]
    return publish_job(job_id, PublishRequest(platforms=platforms))


@app.post("/jobs/{job_id}/reject")
def reject_job(job_id: str) -> dict:
    job = load_job(job_id)
    job.update(status="rejected", step="rejeté")
    save_job(job)
    return {"ok": True}
