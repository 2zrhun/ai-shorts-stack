# Contexte du projet pour Claude

Pipeline auto-hébergé de vidéos courtes (TikTok, YouTube Shorts, Reels). Voir `README.md`.
L'utilisateur parle **français** et tourne sous **Windows + Docker Desktop**, sans carte NVIDIA (puce AMD intégrée de 2 Go). Il veut rester **gratuit au maximum**.

## Architecture
- `worker/` (FastAPI, Python) : `llm.py` (Claude Code CLI `claude -p`, jeton d'abonnement), `stock.py` (Pexels/Pixabay), `images.py` (Cloudflare → Pollinations → local, puis Ken Burns), `kaggle.py` (lots de vidéo IA sur Kaggle), `comfy.py` (Wan 2.2, profil gpu), `tts.py` (Kokoro), `render.py` (FFmpeg + Whisper), `publish.py` (Postiz).
- `n8n/ai-shorts-workflow.json` est **généré** par `scripts/build_workflow.py`. Modifie le script, pas le JSON.
- `worker/kaggle/ai-shorts-kaggle.ipynb` est **généré** par `scripts/build_kaggle_notebook.py`.
- L'approbation Telegram passe par un nœud Wait (webhook GET) avec deux liens. Le « send and wait » natif de n8n ne relançait pas l'exécution en test.

## État actuel
- Tout a été testé avec des faux serveurs (Pexels, Pixabay, Cloudflare, Pollinations, ComfyUI, Telegram, Postiz) et n8n 2.46.6.
- **Jamais testé en réel** : les vraies API, Kokoro, Whisper, la construction des images Docker, Kaggle avec un vrai GPU, et `imagegen` sur CPU.

## Prochaines étapes
1. L'utilisateur remplit `.env` en suivant `docs/CONFIGURER-ENV.md`.
2. Premier lancement en mode MOCK, puis en réel. Corriger ce qui casse (construction Docker, API).
3. Installer Postiz et publier (HTTPS public nécessaire pour TikTok et Instagram : Cloudflare Tunnel).
4. Choisir les domaines et adapter `worker/prompts/script.md`.
