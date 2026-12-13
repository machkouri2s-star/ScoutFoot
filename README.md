# ScoutFoot : plateforme de démonstration (AI4FC'26, Track 3)

## Lancer
```
venv\Scripts\activate
streamlit run app.py
```
Ouvrir http://localhost:8501

## Comptes
- Inscription joueur et inscription recruteur depuis le menu de gauche.
- Accès rapide pour la démo (page « Connexion ») : boutons « recruteur (démo) » et « joueur (démo) ».
  Comptes : recruteur@demo.ma / demo1234 et joueur@demo.ma / demo1234.

## Parcours
- **Joueur** : inscription (consentements, tuteur légal si mineur) -> dépose une vidéo ->
  analyse en arrière-plan (1 à 5 min) -> statistiques, heatmap, alertes de qualité ->
  voit les recruteurs intéressés -> peut masquer son profil ou supprimer son compte.
- **Recruteur** : inscription -> recherche avec filtres -> fiche avec recommandation expliquée ->
  comparaison de deux joueurs -> sélection -> « signaler mon intérêt » (notifie le joueur).

## Fichiers
- app.py : l'application
- db.py : base SQLite (scoutfoot.db, créée toute seule), mots de passe hachés
- scoring.py : indice vidéo et recommandations (règles lisibles)
- analyze_video.py : détection et suivi YOLOv8n, indicateurs
- generate_data.py : profils fictifs (players_demo_v2.csv)

## Pour repartir de zéro avant la démo
Supprimer `scoutfoot.db`, `results\` et `videos\` (sauvegarder avant si besoin).

## Limites à dire au jury
Prototype : authentification simplifiée, pas de vérification d'e-mail, base locale, profils fictifs,
indicateurs vidéo estimés. Phase 2 : hébergement sécurisé, pilote avec une académie.
