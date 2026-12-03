"""Génération des textes avec Claude Code en mode non interactif (`claude -p`).

L'authentification utilise l'abonnement Claude via CLAUDE_CODE_OAUTH_TOKEN
(généré avec `claude setup-token`), ou une clé ANTHROPIC_API_KEY si définie.
"""
import json
import random
import re
import subprocess

from . import config

SCRIPT_SCHEMA = {
    "type": "object",
    "properties": {
        "title": {"type": "string"},
        "scenes": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "narration": {"type": "string"},
                    "visual_type": {"type": "string", "enum": ["stock", "ai_image"]},
                    "stock_query": {"type": "string"},
                    "visual_prompt": {"type": "string"},
                },
                "required": ["narration", "visual_type", "stock_query", "visual_prompt"],
            },
        },
        "caption": {"type": "string"},
        "hashtags": {"type": "array", "items": {"type": "string"}},
        "sources": {"type": "array", "items": {"type": "string"}},
    },
    "required": ["title", "scenes", "caption", "hashtags", "sources"],
}

TOPIC_SCHEMA = {
    "type": "object",
    "properties": {"domain": {"type": "string"}, "topic": {"type": "string"}},
    "required": ["domain", "topic"],
}


class LLMError(RuntimeError):
    pass


def _extract_json(text: str) -> dict:
    text = text.strip()
    fenced = re.search(r"```(?:json)?\s*(\{.*\})\s*```", text, re.S)
    if fenced:
        text = fenced.group(1)
    start, end = text.find("{"), text.rfind("}")
    if start == -1 or end == -1:
        raise LLMError(f"Pas de JSON dans la réponse : {text[:300]}")
    return json.loads(text[start : end + 1])


def ask_json(prompt: str, schema: dict) -> dict:
    cmd = [
        config.CLAUDE_BIN, "-p", prompt + "\n\nRéponds uniquement avec l'objet JSON demandé.",
        "--output-format", "json",
        "--json-schema", json.dumps(schema),
        "--tools", "",
        "--model", config.CLAUDE_MODEL,
    ]
    try:
        proc = subprocess.run(cmd, capture_output=True, text=True, timeout=config.CLAUDE_TIMEOUT)
    except FileNotFoundError as e:
        raise LLMError("Le CLI `claude` est introuvable dans le conteneur worker.") from e
    except subprocess.TimeoutExpired as e:
        raise LLMError(f"Claude n'a pas répondu en {config.CLAUDE_TIMEOUT} s.") from e
    if proc.returncode != 0:
        raise LLMError(f"claude a échoué ({proc.returncode}) : {(proc.stderr or proc.stdout)[-800:]}")
    try:
        envelope = json.loads(proc.stdout)
    except json.JSONDecodeError:
        return _extract_json(proc.stdout)
    if envelope.get("is_error"):
        raise LLMError(f"Erreur Claude : {envelope.get('result')}")
    if isinstance(envelope.get("structured_output"), dict):
        return envelope["structured_output"]
    return _extract_json(str(envelope.get("result", "")))


def _render(name: str, **values) -> str:
    template = (config.PROMPTS_DIR / name).read_text(encoding="utf-8")
    for key, value in values.items():
        template = template.replace("{" + key + "}", str(value))
    return template


def pick_topic(history: list[str]) -> dict:
    domains = config.DOMAINS or ["culture générale", "sciences", "histoire", "animaux", "espace"]
    if config.MOCK_LLM:
        return {"domain": random.choice(domains), "topic": f"Sujet de test n°{random.randint(1, 9999)}"}
    return ask_json(
        _render("topic.md", language=config.LANGUAGE, domains=", ".join(domains),
                history="\n".join(f"- {h}" for h in history[-50:]) or "(aucun)"),
        TOPIC_SCHEMA,
    )


VISUAL_RULES = {
    "auto": ("Pour chaque plan, choisis \"visual_type\" : \"stock\" si le plan peut être illustré par une "
             "vraie vidéo courante qu'on trouve dans une banque d'images (nature, animaux, villes, mer, espace, "
             "sport, gestes du quotidien) ; \"ai_image\" si le plan montre quelque chose d'imaginaire, "
             "d'historique, de futuriste ou de trop précis pour une banque de vidéos."),
    "stock": "Mets toujours \"visual_type\" à \"stock\".",
    "ai_image": "Mets toujours \"visual_type\" à \"ai_image\".",
    "ai_video": "Mets toujours \"visual_type\" à \"ai_image\" (le plan sera généré en vidéo IA).",
}


def write_script(topic: str, domain: str, scenes: int, style: str, history: list[str]) -> dict:
    if config.MOCK_LLM:
        return {
            "title": f"[TEST] {topic}",
            "scenes": [
                {"narration": f"Ceci est la phrase numéro {i + 1} de la vidéo de test sur {topic}.",
                 "visual_type": "stock" if i % 2 == 0 else "ai_image",
                 "stock_query": "ocean waves", "visual_prompt": f"test scene {i + 1}"}
                for i in range(scenes)
            ],
            "caption": "Vidéo de test générée en mode MOCK.",
            "hashtags": ["test", "ia"],
            "sources": [],
        }
    script = ask_json(
        _render("script.md", topic=topic, domain=domain or "général", language=config.LANGUAGE,
                scenes=scenes, style=style,
                visual_rules=VISUAL_RULES.get(config.VISUAL_MODE, VISUAL_RULES["auto"]),
                history="\n".join(f"- {h}" for h in history[-30:]) or "(aucun)"),
        SCRIPT_SCHEMA,
    )
    if not script.get("scenes"):
        raise LLMError("Le script ne contient aucun plan.")
    return script


REVIEW_SCHEMA = {
    "type": "object",
    "properties": {
        "accroche": {"type": "integer"},
        "exactitude": {"type": "integer"},
        "rythme": {"type": "integer"},
        "engagement": {"type": "integer"},
        "titre": {"type": "integer"},
        "risque_ban": {"type": "integer"},
        "verdict": {"type": "string", "enum": ["approve", "reject"]},
        "feedback": {"type": "string"},
    },
    "required": ["accroche", "exactitude", "rythme", "engagement", "titre", "risque_ban", "verdict", "feedback"],
}


def write_product_script(product_name: str, product_description: str, product_price: str,
                         scenes: int, style: str, history: list[str]) -> dict:
    if config.MOCK_LLM:
        return {
            "title": f"[TEST] {product_name}",
            "scenes": [
                {"narration": f"Plan {i + 1} review de {product_name}.",
                 "visual_type": "ai_image",
                 "stock_query": "product review hands", "visual_prompt": f"product scene {i + 1}"}
                for i in range(scenes)
            ],
            "caption": "Review produit test.", "hashtags": ["tiktokmademebuyit", "tiktokshop"],
            "sources": [],
        }
    return ask_json(
        _render("product_review.md", product_name=product_name,
                product_description=product_description, product_price=product_price,
                language=config.LANGUAGE, scenes=scenes, style=style,
                history="\n".join(f"- {h}" for h in history[-30:]) or "(aucun)"),
        SCRIPT_SCHEMA,
    )


def review_script(script: dict, domain: str) -> dict:
    if config.MOCK_LLM:
        return {"accroche": 8, "exactitude": 8, "rythme": 8, "engagement": 8,
                "titre": 8, "risque_ban": 10, "verdict": "approve", "feedback": "Mock OK"}
    narrations = "\n".join(f"  Plan {i+1}: {s['narration']}" for i, s in enumerate(script["scenes"]))
    hashtags = ", ".join(script.get("hashtags", []))
    return ask_json(
        _render("review.md",
                title=script["title"], domain=domain or "général",
                scenes_count=len(script["scenes"]), narrations=narrations,
                caption=script.get("caption", ""), hashtags=hashtags),
        REVIEW_SCHEMA,
    )
