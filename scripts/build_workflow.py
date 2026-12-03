"""Génère n8n/ai-shorts-workflow.json (workflow n8n prêt à importer).

Usage : python3 scripts/build_workflow.py
"""
import json
import uuid
from pathlib import Path

W = "http://worker:8000"
JOB = "$('Prochaine tâche').first().json"


def node(name, type_, version, pos, params, **extra):
    return {"parameters": params, "name": name, "type": f"n8n-nodes-base.{type_}",
            "typeVersion": version, "position": pos,
            "id": str(uuid.uuid5(uuid.NAMESPACE_URL, "ai-shorts/" + name)), **extra}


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


nodes = [
    # --- Branche 1 : créer une vidéo (planning ou à la main) ---
    node("Chaque jour", "scheduleTrigger", 1.2, [0, 0],
         {"rule": {"interval": [{"field": "cronExpression",
                                 "expression": "={{ $env.SCHEDULE_CRON || '0 10 * * *' }}"}]}}),
    node("Lancer à la main", "manualTrigger", 1, [0, 160], {}),
    node("Compteur batch", "set", 3.4, [240, 80],
         {"assignments": {"assignments": [{"id": "count", "name": "count", "value": "={{ $env.MAX_DAILY_PUBLISH || 5 }}", "type": "number"}]},
          "options": {}}),
    node("Créer la vidéo", "httpRequest", 4.2, [480, 80],
         {"method": "POST", "url": f"{W}/jobs", "sendBody": True, "specifyBody": "json",
          "jsonBody": "={}", "options": {}}),
    node("Décrémenter", "set", 3.4, [720, 80],
         {"assignments": {"assignments": [{"id": "count", "name": "count", "value": "={{ $('Compteur batch').first().json.count - 1 }}", "type": "number"}]},
          "options": {}}),
    node("Encore ?", "if", 2.2, [960, 80], cond("={{ $json.count }}", "largerEqual", "1", "number")),

    # --- Branche 2 : toutes les 5 min, publier automatiquement les vidéos prêtes ---
    node("Toutes les 5 min", "scheduleTrigger", 1.2, [0, 400],
         {"rule": {"interval": [{"field": "cronExpression",
                                 "expression": "={{ $env.REVIEW_CRON || '*/5 * * * *' }}"}]}}),
    node("Prochaine tâche", "httpRequest", 4.2, [240, 400],
         {"method": "POST", "url": f"{W}/jobs/claim", "options": {}}),
    node("Vidéo prête ?", "if", 2.2, [480, 400], cond("={{ $json.kind }}", "equals", "review")),
]


def link(target, index=0):
    return [{"node": target, "type": "main", "index": index}]


connections = {
    "Chaque jour": {"main": [link("Compteur batch")]},
    "Lancer à la main": {"main": [link("Compteur batch")]},
    "Compteur batch": {"main": [link("Créer la vidéo")]},
    "Créer la vidéo": {"main": [link("Décrémenter")]},
    "Décrémenter": {"main": [link("Encore ?")]},
    "Encore ?": {"main": [link("Créer la vidéo"), []]},
    "Toutes les 5 min": {"main": [link("Prochaine tâche")]},
    "Prochaine tâche": {"main": [link("Vidéo prête ?")]},
    "Vidéo prête ?": {"main": [[], []]},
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
