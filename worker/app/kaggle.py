"""Secours gratuit pour la vraie vidéo IA : génération par lots dans un notebook Kaggle (GPU offert).

Cycle : le worker met les plans en attente -> tu télécharges batch.zip depuis /kaggle
-> tu l'ajoutes au notebook Kaggle et tu cliques « Run All » -> tu renvoies clips.zip sur /kaggle
-> les vidéos concernées reprennent automatiquement (montage, aperçu Telegram, publication).
"""
import html
import io
import json
import random
import zipfile
from pathlib import Path

from fastapi import File, HTTPException, UploadFile
from fastapi.responses import FileResponse, HTMLResponse, Response

from . import config

NOTEBOOK = Path(__file__).resolve().parent.parent / "kaggle" / "ai-shorts-kaggle.ipynb"


def register(app, all_jobs, save_job, enqueue) -> None:
    def waiting() -> list[dict]:
        return [j for j in all_jobs() if j.get("status") == "waiting_gpu"]

    @app.get("/kaggle", response_class=HTMLResponse)
    def kaggle_page() -> str:
        jobs = waiting()
        rows = "".join(
            f"<li><b>{html.escape(j.get('topic') or j['id'])}</b> — {len(j.get('kaggle_pending', []))} plan(s)</li>"
            for j in jobs) or "<li>Aucun plan en attente 🎉</li>"
        total = sum(len(j.get("kaggle_pending", [])) for j in jobs)
        return f"""<!doctype html><html lang="fr"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><title>Lot Kaggle</title>
<style>body{{font-family:system-ui,sans-serif;max-width:720px;margin:2rem auto;padding:0 16px;line-height:1.5}}
a.btn,button{{display:inline-block;padding:.6rem 1rem;border-radius:8px;background:#1f6feb;color:#fff;border:0;
text-decoration:none;font-size:1rem;cursor:pointer}}ol li{{margin:.4rem 0}}</style></head><body>
<h1>Vidéo IA gratuite sur Kaggle</h1>
<p><b>{total}</b> plan(s) en attente dans <b>{len(jobs)}</b> vidéo(s) :</p><ul>{rows}</ul>
<ol>
<li>Télécharge le lot : <a class="btn" href="/kaggle/batch.zip">batch.zip</a></li>
<li>Première fois seulement : télécharge le <a href="/kaggle/notebook.ipynb">notebook</a>, puis sur
kaggle.com : <i>Create → Import Notebook</i>. Dans les réglages du notebook : <i>Accelerator = GPU T4 x2</i>
et <i>Internet = On</i> (compte vérifié par téléphone).</li>
<li>Dans le notebook : <i>Add Input → Upload</i> → envoie <code>batch.zip</code> (nouveau dataset ou nouvelle version).</li>
<li><i>Run All</i>, attends la fin (compte ~5 à 15 min par plan), puis télécharge <code>clips.zip</code>
depuis l'onglet <i>Output</i>.</li>
<li>Renvoie-le ici :
<form action="/kaggle/results" method="post" enctype="multipart/form-data">
<input type="file" name="file" accept=".zip" required> <button>Importer clips.zip</button></form></li>
</ol></body></html>"""

    @app.get("/kaggle/batch.zip")
    def kaggle_batch():
        items = []
        for j in waiting():
            for p in j.get("kaggle_pending", []):
                items.append({"id": f"{j['id']}__{p['index']:02d}",
                              "prompt": p["prompt"] + " Vertical 9:16 composition, cinematic, smooth motion.",
                              "width": config.KAGGLE_WIDTH, "height": config.KAGGLE_HEIGHT,
                              "frames": config.KAGGLE_FRAMES, "steps": config.WAN_STEPS,
                              "cfg": config.WAN_CFG, "seed": random.randint(1, 2**48)})
        if not items:
            raise HTTPException(404, "Aucun plan en attente.")
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w") as z:
            z.writestr("batch.json", json.dumps(items, ensure_ascii=False, indent=1))
        return Response(buf.getvalue(), media_type="application/zip",
                        headers={"Content-Disposition": 'attachment; filename="batch.zip"'})

    @app.get("/kaggle/notebook.ipynb")
    def kaggle_notebook():
        return FileResponse(NOTEBOOK, media_type="application/x-ipynb+json", filename="ai-shorts-kaggle.ipynb")

    @app.post("/kaggle/results", response_class=HTMLResponse)
    async def kaggle_results(file: UploadFile = File(...)) -> str:
        data = await file.read()
        try:
            z = zipfile.ZipFile(io.BytesIO(data))
        except zipfile.BadZipFile as e:
            raise HTTPException(400, "Ce fichier n'est pas un zip.") from e
        jobs = {j["id"]: j for j in waiting()}
        imported, ignored = 0, []
        for name in z.namelist():
            stem = Path(name).stem
            if not name.lower().endswith(".mp4") or "__" not in stem:
                continue
            job_id, idx = stem.rsplit("__", 1)
            job = jobs.get(job_id)
            if not job or not idx.isdigit():
                ignored.append(name)
                continue
            target = config.JOBS_DIR / job_id / f"clip_{int(idx):02d}.mp4"
            target.write_bytes(z.read(name))
            imported += 1
        resumed = []
        for job in jobs.values():
            missing = [p for p in job.get("kaggle_pending", [])
                       if not (config.JOBS_DIR / job["id"] / f"clip_{p['index']:02d}.mp4").exists()]
            job["kaggle_pending"] = missing
            if missing:
                save_job(job)
            else:
                enqueue(job)
                resumed.append(job.get("topic") or job["id"])
        items = "".join(f"<li>{html.escape(t)}</li>" for t in resumed) or "<li>aucune</li>"
        return (f"<!doctype html><meta charset='utf-8'><body style='font-family:system-ui;max-width:720px;"
                f"margin:2rem auto;padding:0 16px'><h1>Import terminé</h1><p>{imported} plan(s) importé(s)"
                f"{', ' + str(len(ignored)) + ' ignoré(s)' if ignored else ''}.</p><p>Vidéos relancées "
                f"(montage puis aperçu Telegram) :</p><ul>{items}</ul><p><a href='/kaggle'>Retour</a></p>")
