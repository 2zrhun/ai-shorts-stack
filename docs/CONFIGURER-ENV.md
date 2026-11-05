# Remplir le fichier `.env` étape par étape (Windows)

> **Ne colle jamais tes clés dans un chat** : écris-les seulement dans `.env`, qui est exclu de Git.

## 0. Créer et ouvrir le fichier
```powershell
cd C:\Users\2zrhun\Desktop\ai-shorts-stack
copy .env.example .env
notepad .env
```

## 1. Claude : `CLAUDE_CODE_OAUTH_TOKEN`
Docker Desktop doit être lancé.
```powershell
docker compose run --rm worker claude setup-token
```
La première fois, l'image se construit en quelques minutes. Ensuite, ouvre le lien affiché et connecte-toi à ton compte Claude. Le terminal affiche un jeton : colle-le après `CLAUDE_CODE_OAUTH_TOKEN=`.

## 2. Telegram : `TELEGRAM_BOT_TOKEN` et `TELEGRAM_CHAT_ID`
1. Dans Telegram, cherche **@BotFather**, envoie `/newbot`, puis donne un nom et un identifiant qui finit par `bot`.
2. Il te répond avec un jeton du type `7123456789:AAH…`. Mets-le dans `TELEGRAM_BOT_TOKEN=`.
3. **Ouvre ton nouveau bot et appuie sur Démarrer (/start).** Sans ça, il ne peut pas t'écrire.
4. Écris à **@userinfobot** : il te donne ton `Id`, un nombre. Mets-le dans `TELEGRAM_CHAT_ID=`.

## 3. Pexels : `PEXELS_API_KEY`
Crée un compte gratuit sur https://www.pexels.com/api/, puis *Your API Key* : remplis le formulaire (projet personnel) et copie la clé.

## 4. Pixabay : `PIXABAY_API_KEY` (facultatif, conseillé)
Crée un compte sur https://pixabay.com, puis va sur https://pixabay.com/api/docs/. Une fois connecté, la clé s'affiche dans *Parameters*, à la ligne `key`.

## 5. Cloudflare Workers AI : `CF_ACCOUNT_ID` et `CF_API_TOKEN`
1. Crée un compte gratuit sur https://dash.cloudflare.com
2. Ouvre *AI → Workers AI*, puis *Use REST API*. L'identifiant de compte y est affiché, et il apparaît aussi dans l'adresse de la page, juste après `dash.cloudflare.com/`. Mets-le dans `CF_ACCOUNT_ID=`.
3. Sur la même page, *Create a Workers AI API Token*. Copie le jeton tout de suite, il ne s'affiche qu'une fois. Mets-le dans `CF_API_TOKEN=`.

## 6. Adresse de n8n pour ton téléphone : `N8N_PUBLIC_URL`
```powershell
ipconfig
```
Repère l'**adresse IPv4** (par exemple `192.168.1.42`), puis écris `N8N_PUBLIC_URL=http://192.168.1.42:5678/`. Ton téléphone doit être sur le même Wi-Fi que le PC, et le port 5678 doit être autorisé dans le pare-feu Windows.

## 7. À laisser pour plus tard
- `POSTIZ_API_KEY` : seulement quand Postiz sera installé (publication). Sans lui, tout fonctionne jusqu'à l'aperçu Telegram.
- Les lignes `WAN_…` et `COMFY…` ne servent pas sans carte NVIDIA.
- Garde `VISUAL_MODE=auto` et `AI_VIDEO_BACKEND=kaggle`.

## 8. À personnaliser
- `DOMAINS="…"` : tes thèmes, séparés par des virgules.
- `SCHEDULE_CRON="0 10 * * *"` : l'heure de la vidéo du jour.
- `SCENES_PER_VIDEO=5` : environ 25 à 35 secondes de vidéo.

## 9. Premier lancement
1. **Test sans clés** : mets `MOCK_LLM=true`, `MOCK_VISUALS=true` et `MOCK_TTS=true`, puis :
   ```powershell
   docker compose up -d --build
   powershell -ExecutionPolicy Bypass -File scripts\setup-n8n.ps1
   ```
   Ouvre http://localhost:5678, crée ton compte n8n, puis *Execute workflow*. Une vidéo de test doit arriver sur Telegram en quelques minutes.
2. **En réel** : remets les trois `MOCK_…` à `false`, puis `docker compose up -d`.
