# ScoutFoot

Plateforme de démonstration pour rendre les jeunes talents visibles auprès des recruteurs.
Projet de l'équipe ScoutFoot pour l'International AI4Football Competition (AI4FC'26), Track 3 : AI for Coaching & Decision Support.

**Équipe** : Assia Machkour, Hiba El Gamri, Alae Abroun, Oumayma Sadki.

## Ce que fait le prototype
- **Joueur** : inscription (consentements, tuteur légal si mineur), dépôt d'une vidéo, analyse par vision par ordinateur (YOLOv8n + ByteTrack), statistiques, heatmap, trajectoire colorée par vitesse, visibilité réglable, suppression du compte.
- **Recruteur** : inscription, recherche avec filtres, recommandation expliquée, comparaison de deux joueurs, sélection, signalement d'intérêt.
- **Validation** : l'application compare ses mesures (distance, touches de balle) à des mesures réelles et affiche l'erreur.

## Deux modes
- **En ligne** (hébergement gratuit) : tout fonctionne sauf l'analyse vidéo en direct (calcul lourd). Des analyses pré-calculées sur de vraies vidéos (dossier `demo_results`) sont affichées.
- **En local** (ordinateur du stand) : analyse vidéo en direct avec YOLOv8n sur CPU.

## Installation locale (Windows, Python 3.12)
```
py -3.12 -m venv venv
venv\Scripts\activate
pip install -r requirements.txt
pip install -r requirements-video.txt
streamlit run app.py
```
Ouvrir http://localhost:8501. Les profils fictifs sont générés au premier lancement.

## Limites (prototype)
- Profils de démonstration **fictifs**.
- Authentification simplifiée (pas de vérification d'e-mail), base locale SQLite effacée au redémarrage en ligne.
- Distances et vitesses **estimées** à partir d'une caméra fixe, non validées par GPS.
- Les comptes de démonstration du code (`recruteur@demo.ma`, `joueur@demo.ma`) sont fictifs.

## Données et éthique
Aucune vidéo ni donnée personnelle n'est publiée dans ce dépôt. Toute vidéo analysée doit être filmée avec l'accord du joueur (ou de son tuteur légal s'il est mineur). La décision finale reste toujours humaine.
