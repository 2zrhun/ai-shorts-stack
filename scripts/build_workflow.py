"""Génère n8n/ai-shorts-workflow.json (workflow n8n prêt à importer).

Usage : python3 scripts/build_workflow.py
"""
import json
import uuid
from pathlib import Path

W = "http://worker:8000"
TG_CRED = {"telegramApi": {"id": "aishortsTelegram1", "name": "Telegram Bot (AI Shorts)"}}
JOB = "$('Prochaine tâche').first().json"
STATUS = "$('Prochaine tâche').first().json"


def node(name, type_, version, pos, params, **extra):
    return {"parameters": params, "name": name, "type": f"n8n-nodes-base.{type_}",
            "typeVersion": version, "position": pos,
            "id": str(uuid.uuid5(uuid.NAMESPACE_URL, "ai-shorts/" + name)), **extra}


def esc(expr: str) -> str:
    """Expression n8n qui échappe un texte pour le mode HTML de Telegram."""
    return f"{{{{ String(({expr}) ?? '').replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;') }}}}"


def cond(left, op, right, type_="string"):
    operator = {"type": type_, "operation": op}
    if type_ == "boolean":
        operator["singleValue"] = True
    return {
        "conditions": {
            "options": {"caseSensitive": True, "leftValue": "", "typeValidation": "loose", "version": 2},
            "conditions": [{"id": str(uuid.uuid5(uuid.NAMESPACE_URL, left)), "leftValue": left,
                            "rightValue": right, "operator": operator}],
            "combinator": "and",
        },
        "looseTypeValidation": True,
        "options": {},
    }


def telegram_text(name, pos, text):
    return node(name, "telegram", 1.2, pos,
                {"chatId": "={{ $env.TELEGRAM_CHAT_ID }}", "text": "=" + text,
                 "additionalFields": {"appendAttribution": False, "parse_mode": "HTML",
                                      "disable_web_page_preview": True}},
                credentials=TG_CRED)


PLATFORMS = "$env.PUBLISH_PLATFORMS || 'tiktok,youtube,instagram'"
HASHTAGS = STATUS + ".script.hashtags.map(h => '#' + h).join(' ')"
SOURCES = "(" + STATUS + ".script.sources || []).join(' ; ').slice(0, 500) || '—'"
RESUME = "$execution.resumeUrl + ($execution.resumeUrl.includes('?') ? '&' : '?')"

nodes = [
    # --- Branche 1 : créer une vidéo (planning ou à la main) ---
    node("Chaque jour", "scheduleTrigger", 1.2, [0, 0],
         {"rule": {"interval": [{"field": "cronExpression",
                                 "expression": "={{ $env.SCHEDULE_CRON || '0 10 * * *' }}"}]}}),
    node("Lancer à la main", "manualTrigger", 1, [0, 160], {}),
    node("Créer la vidéo", "httpRequest", 4.2, [240, 80],
         {"method": "POST", "url": f"{W}/jobs", "sendBody": True, "specifyBody": "json",
          "jsonBody": "={}", "options": {}}),

    # --- Branche 2 : toutes les 5 min, traiter UNE vidéo prête / un échec / un lot Kaggle ---
    node("Toutes les 5 min", "scheduleTrigger", 1.2, [0, 400],
         {"rule": {"interval": [{"field": "cronExpression",
                                 "expression": "={{ $env.REVIEW_CRON || '*/5 * * * *' }}"}]}}),
    node("Prochaine tâche", "httpRequest", 4.2, [240, 400],
         {"method": "POST", "url": f"{W}/jobs/claim", "options": {}}),
    node("Vidéo prête ?", "if", 2.2, [480, 400], cond("={{ $json.kind }}", "equals", "review")),
    node("Échec ?", "if", 2.2, [720, 560], cond("={{ $json.kind }}", "equals", "failed")),
    telegram_text("Prévenir de l'échec", [960, 500],
                  f"❌ <b>Échec de la vidéo</b> « {esc('$json.topic')} »\nÉtape : {esc('$json.step')}\n\n"
                  f"<code>{esc('String($json.error).slice(0, 1500)')}</code>\n\n"
                  f"Relancer : <code>curl -XPOST localhost:8000/jobs/{esc('$json.id')}/retry</code>"),
    node("Lot Kaggle ?", "if", 2.2, [960, 700], cond("={{ $json.kind }}", "equals", "kaggle")),
    telegram_text("Prévenir pour Kaggle", [1200, 680],
                  f"🎬 <b>{esc('$json.scenes')} plan(s) vidéo IA</b> attendent le GPU gratuit Kaggle "
                  f"({esc('$json.jobs')} vidéo(s)).\n\nSur ton PC, ouvre <b>http://localhost:8000/kaggle</b> "
                  "et suis les 4 étapes."),
    node("Télécharger la vidéo", "httpRequest", 4.2, [720, 300],
         {"url": f"={W}/jobs/{{{{ {JOB}.id }}}}/video",
          "options": {"response": {"response": {"responseFormat": "file", "outputPropertyName": "data"}}}}),
    node("Envoyer l'aperçu", "telegram", 1.2, [960, 300],
         {"operation": "sendVideo", "chatId": "={{ $env.TELEGRAM_CHAT_ID }}", "binaryData": True,
          "binaryPropertyName": "data",
          "additionalFields": {"parse_mode": "HTML", "caption": (
              f"=<b>{esc(STATUS + '.script.title')}</b>\n\n"
              f"{esc(STATUS + '.script.caption')}\n"
              f"{esc(HASHTAGS)}\n\n"
              f"Sources : {esc(SOURCES)}"
          )}},
         credentials=TG_CRED),
    telegram_text("Demander la validation", [1200, 300],
                  f"Publier « {esc(STATUS + '.script.title')} » sur "
                  f"{esc(PLATFORMS)} ?\n\n"
                  f"👉 <a href=\"{{{{ ({RESUME} + 'approved=true').replace(/&/g, '&amp;') }}}}\">✅ PUBLIER</a>"
                  f"\n\n👉 <a href=\"{{{{ ({RESUME} + 'approved=false').replace(/&/g, '&amp;') }}}}\">❌ REJETER</a>"
                  "\n\n<i>Sans réponse sous 24 h, la vidéo n'est pas publiée.</i>"),
    node("Attendre la réponse", "wait", 1.1, [1440, 300],
         {"resume": "webhook", "httpMethod": "GET", "limitWaitTime": True,
          "limitType": "afterTimeInterval", "resumeAmount": 24, "resumeUnit": "hours",
          "options": {}},
         webhookId="6b1e9a43-1c2d-4e5f-8a7b-9c0d1e2f3a4b"),
    node("Approuvée ?", "if", 2.2, [1680, 300], cond("={{ $json.query?.approved }}", "equals", "true")),
    node("Publier", "httpRequest", 4.2, [1920, 200],
         {"method": "POST", "url": f"={W}/jobs/{{{{ {JOB}.id }}}}/publish", "sendBody": True,
          "specifyBody": "json",
          "jsonBody": "={{ JSON.stringify({ platforms: ($env.PUBLISH_PLATFORMS || 'tiktok,youtube,instagram')"
                      ".split(',').map(s => s.trim()).filter(Boolean) }) }}",
          "options": {"timeout": 600000}},
         onError="continueErrorOutput"),
    telegram_text("Confirmer la publication", [2160, 100],
                  "✅ Publié sur : " + esc("$json.platforms.join(', ')")),
    telegram_text("Signaler l'erreur de publication", [2160, 300],
                  f"⚠️ La publication a échoué : <code>{esc('($json.error?.message || JSON.stringify($json)).slice(0, 1200)')}</code>\n"
                  f"La vidéo reste disponible (job {esc(JOB + '.id')})."),
    telegram_text("Vidéo rejetée", [1920, 420],
                  f"🗑️ Vidéo non publiée (job {esc(JOB + '.id')})."),
]


def link(target, index=0):
    return [{"node": target, "type": "main", "index": index}]


connections = {
    "Chaque jour": {"main": [link("Créer la vidéo")]},
    "Lancer à la main": {"main": [link("Créer la vidéo")]},
    "Toutes les 5 min": {"main": [link("Prochaine tâche")]},
    "Prochaine tâche": {"main": [link("Vidéo prête ?")]},
    "Vidéo prête ?": {"main": [link("Télécharger la vidéo"), link("Échec ?")]},
    "Échec ?": {"main": [link("Prévenir de l'échec"), link("Lot Kaggle ?")]},
    "Lot Kaggle ?": {"main": [link("Prévenir pour Kaggle"), []]},
    "Télécharger la vidéo": {"main": [link("Envoyer l'aperçu")]},
    "Envoyer l'aperçu": {"main": [link("Demander la validation")]},
    "Demander la validation": {"main": [link("Attendre la réponse")]},
    "Attendre la réponse": {"main": [link("Approuvée ?")]},
    "Approuvée ?": {"main": [link("Publier"), link("Vidéo rejetée")]},
    "Publier": {"main": [link("Confirmer la publication"), link("Signaler l'erreur de publication")]},
}

workflow = {
    "id": "aishortsPipeline1",
    "name": "AI Shorts : génération et publication",
    "nodes": nodes,
    "connections": connections,
    "settings": {"executionOrder": "v1", "saveManualExecutions": True},
    "active": False,
    "pinData": {},
}

out = Path(__file__).resolve().parent.parent / "n8n" / "ai-shorts-workflow.json"
out.write_text(json.dumps(workflow, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
print(f"Écrit : {out}")
