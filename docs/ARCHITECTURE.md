# Architecture du pipeline AI Shorts

## Vue d'ensemble

```
┌─────────────────────────────────────────────────────────────────────────┐
│                            ORCHESTRATION                                │
│                                                                         │
│   n8n (port 5678)                                                       │
│   ┌──────────────┐  ┌──────────────┐  ┌──────────────┐                 │
│   │  09:00 CRON  │  │  14:00 CRON  │  │  19:00 CRON  │                 │
│   └──────┬───────┘  └──────┬───────┘  └──────┬───────┘                 │
│          └─────────────────┼─────────────────┘                          │
│                            ▼                                            │
│                    POST /jobs {}                                         │
└────────────────────────────┬────────────────────────────────────────────┘
                             │
                             ▼
┌─────────────────────────────────────────────────────────────────────────┐
│                         WORKER (port 8000)                              │
│                                                                         │
│  ┌─────────────────────────────────────────────────────────────────┐    │
│  │                        PIPELINE VIDÉO                            │    │
│  │                                                                  │    │
│  │  ┌──────────┐    ┌──────────┐    ┌──────────┐    ┌──────────┐  │    │
│  │  │ 1. SUJET │───▶│ 2. SCRIPT│───▶│ 3. VOIX  │───▶│4. VISUELS│  │    │
│  │  │  Claude  │    │  Claude  │    │  Kokoro  │    │ Cloud/AI │  │    │
│  │  └──────────┘    └──────────┘    └──────────┘    └────┬─────┘  │    │
│  │                                                        │        │    │
│  │                                                        ▼        │    │
│  │  ┌──────────┐    ┌──────────────────────────────────────────┐  │    │
│  │  │6. REVIEW │◀───│           5. MONTAGE                     │  │    │
│  │  │  Claude  │    │  FFmpeg + Whisper (sous-titres auto)     │  │    │
│  │  └────┬─────┘    └──────────────────────────────────────────┘  │    │
│  │       │                                                         │    │
│  │       ▼                                                         │    │
│  │  ┌─────────────────────────────────────────┐                   │    │
│  │  │          VERDICT DE L'AGENT              │                   │    │
│  │  │                                          │                   │    │
│  │  │  Notes ≥ 6 et moyenne ≥ 7 ?             │                   │    │
│  │  │  ┌─────────┐          ┌──────────┐      │                   │    │
│  │  │  │   OUI   │          │   NON    │      │                   │    │
│  │  │  └────┬────┘          └────┬─────┘      │                   │    │
│  │  └───────┼────────────────────┼─────────────┘                   │    │
│  └──────────┼────────────────────┼──────────────────────────────────┘    │
│             ▼                    ▼                                       │
│  ┌──────────────────┐  ┌──────────────────┐                             │
│  │  < 4 publiées    │  │   REJETÉ         │                             │
│  │  aujourd'hui ?   │  │   + feedback     │                             │
│  │  ┌────┐  ┌────┐  │  │   visible sur    │                             │
│  │  │OUI │  │NON │  │  │   /review        │                             │
│  │  └──┬─┘  └──┬─┘  │  └──────────────────┘                             │
│  │     │       │     │                                                   │
│  │     ▼       ▼     │                                                   │
│  │  AUTO    ATTENTE  │                                                   │
│  │  PUBLISH  /review │                                                   │
│  └──────┬────────────┘                                                   │
└─────────┼────────────────────────────────────────────────────────────────┘
          │
          ▼
┌─────────────────────────────────────────────────────────────────────────┐
│                         PUBLICATION                                     │
│                                                                         │
│   Worker ──POST /public/v1/upload──▶ Postiz (port 4007)                │
│           ──POST /public/v1/posts──▶   │                                │
│                                        │  Temporal (orchestrator)       │
│                                        ▼                                │
│                              ┌──────────────────┐                       │
│                              │   YouTube API     │                       │
│                              │   (Shorts)        │                       │
│                              └──────────────────┘                       │
│                              ┌──────────────────┐                       │
│                              │   TikTok API     │  (à venir)            │
│                              │                   │                       │
│                              └──────────────────┘                       │
└─────────────────────────────────────────────────────────────────────────┘


## Services Docker

┌─────────────────────────────────────────────────────────┐
│              ai-shorts-stack (docker compose)            │
│                                                          │
│  ┌────────┐   ┌────────┐   ┌────────┐                  │
│  │  n8n   │   │ worker │   │ kokoro │                  │
│  │ :5678  │──▶│ :8000  │──▶│ :8880  │                  │
│  └────────┘   └───┬────┘   └────────┘                  │
│                    │                                     │
│                    │ postiz-network                      │
└────────────────────┼─────────────────────────────────────┘
                     │
                     ▼
┌─────────────────────────────────────────────────────────┐
│          postiz-docker-compose (docker compose)          │
│                                                          │
│  ┌─────────┐  ┌──────────┐  ┌────────┐  ┌───────────┐ │
│  │ postiz  │  │ postgres │  │ redis  │  │ temporal  │ │
│  │  :4007  │  │  :5432   │  │ :6379  │  │  :7233    │ │
│  └─────────┘  └──────────┘  └────────┘  └───────────┘ │
└─────────────────────────────────────────────────────────┘


## APIs externes utilisées

┌─────────────┐  ┌───────────────┐  ┌─────────────────┐
│   Claude    │  │  Cloudflare   │  │  Pollinations   │
│  (scripts,  │  │  Workers AI   │  │   (fallback     │
│   review)   │  │  (images IA)  │  │    images IA)   │
└─────────────┘  └───────────────┘  └─────────────────┘


## Critères de l'agent review

│  Critère       │ Description                              │ Seuil │
│────────────────│──────────────────────────────────────────│───────│
│ Accroche       │ Les 3 premières secondes captent ?       │  ≥ 6  │
│ Exactitude     │ Faits vrais et vérifiables ?             │  ≥ 6  │
│ Rythme         │ Info nouvelle à chaque plan ?            │  ≥ 6  │
│ Engagement     │ Chute qui pousse à interagir ?           │  ≥ 6  │
│ Titre          │ Accrocheur et < 60 caractères ?          │  ≥ 6  │
│ Risque ban     │ Safe pour YouTube ?                      │  ≥ 6  │
│ Moyenne        │ Moyenne des 6 notes                      │  ≥ 7  │

→ APPROUVÉ : toutes les notes ≥ 6 ET moyenne ≥ 7
→ REJETÉ : feedback envoyé, visible sur /review


## Protections anti-ban YouTube

- Max 4 publications / jour (configurable : MAX_DAILY_PUBLISH)
- Publications espacées via cron (09h, 14h, 19h)
- Contenu 100% unique (Claude + historique des sujets traités)
- Agent review vérifie le risque ban avant publication
- Pas de spam de tags, pas de contenu dupliqué


## URLs d'accès

│ Service              │ URL                          │
│──────────────────────│──────────────────────────────│
│ Review vidéos        │ http://localhost:8000/review  │
│ API Worker           │ http://localhost:8000         │
│ n8n (orchestration)  │ http://localhost:5678         │
│ Postiz (publication) │ http://localhost:4007         │
│ YouTube Studio       │ https://studio.youtube.com   │
```
