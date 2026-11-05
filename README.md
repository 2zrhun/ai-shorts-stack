# AI Shorts : vidéos automatiques et gratuites pour TikTok, YouTube Shorts et Instagram Reels

Fonctionne sur un **PC Windows sans carte graphique**. Seul le texte utilise ton **abonnement Claude**. Tout le reste est gratuit et auto-hébergé.

```
n8n (planning)
 └─► worker ──► Claude Code : sujet, script, légende, hashtags, choix du visuel de chaque plan
            ──► Visuels (gratuits, avec relais automatique) :
                  1. vidéos libres de droits Pexels / Pixabay  (sujets concrets)
                  2. images IA animées en zoom / panoramique   (sujets imaginaires)
                     Cloudflare Workers AI → Pollinations → ton processeur
                  3. vraie vidéo IA Wan 2.2 par lots sur le GPU gratuit de Kaggle (secours, semi-manuel)
            ──► Kokoro : voix off française
            ──► FFmpeg + Whisper : montage 1080x1920, sous-titres, musique
 └─► Telegram : aperçu de la vidéo + liens ✅ PUBLIER / ❌ REJETER
 └─► Postiz (auto-hébergé) ──► TikTok, YouTube Shorts, Instagram Reels
```

---

## 1. Installation sous Windows

1. Installe **Docker Desktop** (moteur WSL2) et lance-le.
2. Décompresse le dossier `ai-shorts-stack`, ouvre **PowerShell** dans ce dossier, puis :
   ```powershell
   copy .env.example .env
   ```
   ```powershell
   copy data\topics.txt.example data\topics.txt
   ```
3. Ouvre `.env` dans le Bloc-notes et remplis-le (sections 2 à 4 ci-dessous).
4. Lance la stack :
   ```powershell
   docker compose up -d --build
   ```
   Pour générer aussi les images IA sur ton processeur, en dernier secours :
   ```powershell
   docker compose --profile local-images up -d --build
   ```

> Sous Linux, c'est la même chose avec `cp` à la place de `copy`.

## 2. Les clés gratuites

Guide détaillé, étape par étape : [docs/CONFIGURER-ENV.md](docs/CONFIGURER-ENV.md).

| Service | À quoi il sert | Où l'obtenir | Ligne de `.env` |
|---|---|---|---|
| **Claude** (ton abonnement) | Écrire les scripts | `docker compose run --rm worker claude setup-token`, puis suis le lien | `CLAUDE_CODE_OAUTH_TOKEN` |
| **Pexels** | Vidéos libres de droits | pexels.com/api, compte gratuit | `PEXELS_API_KEY` |
| **Pixabay** | Vidéos libres de droits (complément) | pixabay.com/api/docs, compte gratuit | `PIXABAY_API_KEY` |
| **Cloudflare Workers AI** | Images IA (FLUX), quota gratuit chaque jour | dash.cloudflare.com → AI → Workers AI : identifiant de compte et jeton d'API « Workers AI » | `CF_ACCOUNT_ID`, `CF_API_TOKEN` |
| **Telegram** | Aperçu et validation | @BotFather → `/newbot` pour le jeton, @userinfobot pour ton identifiant | `TELEGRAM_BOT_TOKEN`, `TELEGRAM_CHAT_ID` |

Pollinations ne demande pas de clé. Après avoir rempli `.env`, applique les changements :
```powershell
docker compose up -d
```

> La génération des scripts consomme ton quota Claude habituel, environ 2 petites requêtes par vidéo.

## 3. Choisir les visuels (`VISUAL_MODE`)

| Valeur | Résultat |
|---|---|
| `auto` (par défaut) | Claude choisit pour chaque plan : **vidéo réelle** pour le concret (mer, animaux, ville, espace…), **image IA animée** pour l'imaginaire, l'histoire ou le futur |
| `stock` | Uniquement des vidéos Pexels / Pixabay |
| `ai_image` | Uniquement des images IA animées |
| `ai_video` | Vraie vidéo IA (Wan 2.2), sur Kaggle (`AI_VIDEO_BACKEND=kaggle`) |

**Relais automatique :** si aucune vidéo ne correspond, le plan passe en image IA, et inversement. Pour les images, si le quota Cloudflare est épuisé, Pollinations prend le relais, puis ton processeur. Une vidéo ne réutilise jamais un clip déjà employé (la liste est dans `data/used_stock.txt`).

## 4. Vraie vidéo IA gratuite avec Kaggle (secours)

Kaggle offre environ **30 h de GPU par semaine**. Il faut un compte vérifié par téléphone pour activer Internet dans le notebook.

1. Mets `VISUAL_MODE=ai_video` (et `AI_VIDEO_BACKEND=kaggle`), ou lance seulement certaines vidéos dans ce mode.
2. Les vidéos s'arrêtent à l'étape « en attente de GPU », et tu reçois une alerte Telegram.
3. Sur ton PC, ouvre **http://localhost:8000/kaggle** :
   - télécharge `batch.zip` ;
   - la première fois seulement, télécharge le notebook et importe-le sur kaggle.com (*Create → Import Notebook*). Règle *Accelerator = GPU T4 x2* et *Internet = On* ;
   - dans le notebook : *Add Input → Upload* `batch.zip`, puis *Run All* ;
   - à la fin, télécharge `clips.zip` dans l'onglet *Output* et renvoie-le sur la même page.
4. Les vidéos reprennent toutes seules (montage, aperçu Telegram, publication).

Compte 5 à 15 minutes par plan sur une T4. Le premier lancement télécharge environ 17 Go de modèles.

## 5. n8n et Telegram

1. Dans `.env`, mets dans `N8N_PUBLIC_URL` une adresse de n8n que ton téléphone peut ouvrir. En Wi-Fi local, c'est l'IP de ton PC, par exemple `http://192.168.1.50:5678/` (`ipconfig` l'affiche). Autorise le port 5678 dans le pare-feu Windows.
2. Importe et active le workflow :
   ```powershell
   powershell -ExecutionPolicy Bypass -File scripts\setup-n8n.ps1
   ```
3. Ouvre http://localhost:5678 et crée ton compte n8n.

Le workflow **« AI Shorts : génération et publication »** fait deux choses :
- **Chaque jour** (`SCHEDULE_CRON`, 10 h par défaut) : il lance une nouvelle vidéo.
- **Toutes les 5 minutes** (`REVIEW_CRON`) : il traite une seule chose à la fois, dans cet ordre :
  1. un échec, qu'il te signale ;
  2. un lot Kaggle à lancer, qu'il te signale ;
  3. une vidéo prête : il t'envoie l'aperçu sur Telegram, attend ton choix ✅ ou ❌, puis publie.

Pour un essai immédiat : *Execute workflow* dans n8n, ou
```powershell
curl.exe -X POST localhost:8000/jobs -H "content-type: application/json" -d "{}"
```

## 6. Publication avec Postiz

Postiz s'installe avec son docker compose officiel, sur le même PC :
```powershell
git clone https://github.com/gitroomhq/postiz-docker-compose
```
1. Dans ce dossier, lance `docker compose up -d`, puis ouvre http://localhost:4007.
2. Connecte tes comptes. Chaque réseau demande une « app développeur » gratuite, à créer une fois en suivant la doc Postiz :
   - YouTube : Google Cloud ;
   - Instagram : Meta for Developers, avec un **compte Instagram professionnel** ;
   - TikTok : developers.tiktok.com.
3. Dans Postiz, va dans *Settings → Public API* et copie la clé dans `POSTIZ_API_KEY`.
4. Vérifie la connexion :
   ```powershell
   curl.exe localhost:8000/integrations
   ```

**Limites à connaître :**
- TikTok et Instagram téléchargent la vidéo depuis Postiz : Postiz doit être joignable en **HTTPS public**. La solution gratuite est **Cloudflare Tunnel**, avec un nom de domaine à environ 10 € par an.
- Tant que ton app TikTok n'a pas passé l'audit de TikTok, les vidéos sont publiées **en privé**. Pour éviter ça au début, mets `TIKTOK_METHOD=UPLOAD` : la vidéo arrive en brouillon dans ton appli TikTok.
- Le worker coche « contenu IA » pour TikTok. Pour YouTube et Instagram, vérifie le label IA dans leurs applis.

## 7. Au quotidien

- **Sujets** : une ligne par vidéo dans `data/topics.txt`, au format `domaine | sujet`. Quand le fichier est vide, Claude choisit un sujet dans `DOMAINS`, sans reprendre un sujet de `data/history.txt`.
- **Musique** : dépose des MP3 libres de droits dans `data/music/` (par exemple la bibliothèque audio de YouTube ou Pixabay Music).
- **Ton et style** : modifie `worker/prompts/script.md`. Les changements s'appliquent sans redémarrage.
- **Suivre les vidéos** : http://localhost:8000/jobs. Les fichiers sont dans `data/jobs/<id>/`, la vidéo finale est `final.mp4`.
- **Relancer un échec** : `curl.exe -X POST localhost:8000/jobs/<id>/retry`. Les étapes déjà faites sont conservées.
- **Renvoyer un aperçu perdu** : `curl.exe -X POST localhost:8000/jobs/<id>/review-again`.

## 8. Tester sans aucune clé

Dans `.env`, mets `MOCK_LLM=true`, `MOCK_VISUALS=true` et `MOCK_TTS=true`, puis `docker compose up -d`. Le pipeline produit des vidéos de test et envoie les aperçus Telegram. Tu peux ainsi tout régler avant de brancher Claude et les API.

## 9. Avec une carte NVIDIA plus tard

Mets `VISUAL_MODE=ai_video`, `AI_VIDEO_BACKEND=comfyui` et `COMFYUI_URL=http://comfyui:8188`. Lance `scripts/download-models.sh`, puis `docker compose --profile gpu up -d --build`. Tu peux aussi pointer `COMFYUI_URL` vers un ComfyUI loué (RunPod, Vast.ai).

## Dépannage

| Problème | Solution |
|---|---|
| `claude a échoué` | Jeton absent ou expiré : refais `claude setup-token`. |
| `Aucune vidéo libre de droits trouvée` | Normal pour un sujet très précis : le plan passe automatiquement en image IA. |
| `Aucun fournisseur d'images n'a répondu` | Quota Cloudflare épuisé et Pollinations indisponible : lance le profil `local-images`. |
| Les liens Publier / Rejeter ne s'ouvrent pas | `N8N_PUBLIC_URL` doit être joignable depuis ton téléphone (IP locale et pare-feu). |
| `Postiz /posts : 4xx` | Compte déconnecté dans Postiz, ou vidéo inaccessible en HTTPS public. |

Après une modification de `scripts/build_workflow.py` ou `scripts/build_kaggle_notebook.py`, relance-les avec `python scripts\build_workflow.py`, puis réimporte le workflow.
