# GSBspot — Mini-jeux Multijoueurs (Borderspot + Moviespot)

Application web multijoueur temps réel avec rooms privées (codes à 4 lettres, liens d'invitation, scores en direct et anti-triche côté serveur).

## Lancer en local (test sur ton PC)
Double-clique sur `Lancer_GSBspot.bat` ou lance :
```powershell
A:\GSBspot\.venv\Scripts\uvicorn.exe server:app --host 0.0.0.0 --port 8000
```
Puis ouvre `http://localhost:8000` dans deux onglets pour tester une partie à 2 !

## Déployer gratuitement sur Render (pour jouer au lycée)
1. Pousse le dossier `A:\GSBspot` dans un dépôt GitHub (public ou privé).
2. Va sur https://render.com → **New +** → **Blueprint** (ou **Web Service**) → sélectionne ton dépôt GitHub `GSBspot`.
3. Render détecte automatiquement `render.yaml` (`pip install -r requirements.txt` + `uvicorn server:app --host 0.0.0.0 --port $PORT`). Clique **Deploy** : en 2 minutes tu as ton URL `https://gsbspot.onrender.com` prête à partager !
