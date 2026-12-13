# ScoutFoot

Plateforme de démonstration pour rendre les jeunes talents visibles auprès des recruteurs.
Projet de l'équipe ScoutFoot pour l'International AI4Football Competition (AI4FC'26), Track 3 : AI for Coaching & Decision Support.

**Équipe** : Assia Machkour, Hiba El Gamri, Alae Abroun, Oumayma Sadki.

## Ce que fait le prototype
- **Joueur** : inscription (consentements, tuteur légal si mineur), dépôt d'une vidéo, analyse par vision par ordinateur (YOLOv8n + suivi), statistiques et heatmap, visibilité réglable, suppression du compte.
- **Recruteur** : inscription, recherche avec filtres, recommandation expliquée, comparaison de deux joueurs, sélection, signalement d'intérêt.

## Limites (prototype)
- Profils de démonstration **fictifs**.
- Authentification simplifiée (pas de vérification d'e-mail), base locale SQLite.
- Distances et vitesses **estimées** à partir d'une caméra fixe, non validées par GPS.
- Les comptes de démonstration du code (`recruteur@demo.ma`, `joueur@demo.ma`) sont fictifs.

## Installation (Windows, Python 3.12)
```
py -3.12 -m venv venv
venv\Scripts\activate
pip install -r requirements.txt
streamlit run app.py
```
Ouvrir http://localhost:8501. Les profils fictifs sont générés au premier lancement.

## Données et éthique
Aucune vidéo ni donnée personnelle n'est publiée dans ce dépôt. Toute vidéo analysée doit être filmée avec l'accord du joueur (ou de son tuteur légal s'il est mineur). La décision finale reste toujours humaine.
