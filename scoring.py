"""Scores transparents et recommandations expliquées.

Deux outils, tous deux de simples règles lisibles (pas une vérité) :
1. Score à 6 attributs pondérés par poste (profils de démonstration).
2. Indice vidéo : 3 indicateurs mesurés sur vidéo (vitesse max, sprints/min, touches/min),
   normalisés entre des bornes fixes puis pondérés.
"""
import pandas as pd

ATTRS = ["pace", "shooting", "passing", "dribbling", "defending", "physical"]
LABELS_FR = {"pace": "vitesse", "shooting": "tir", "passing": "passes",
             "dribbling": "dribble", "defending": "défense", "physical": "physique"}

WEIGHTS = {
    "FW": {"pace": .25, "shooting": .30, "passing": .10, "dribbling": .25, "defending": .02, "physical": .08},
    "MF": {"pace": .12, "shooting": .12, "passing": .32, "dribbling": .22, "defending": .10, "physical": .12},
    "DF": {"pace": .15, "shooting": .02, "passing": .13, "dribbling": .05, "defending": .45, "physical": .20},
}

# ---- Indice vidéo -----------------------------------------------------------------
IND = ["top_speed_kmh", "sprints_per_min", "touches_per_min"]
IND_LABELS = {"top_speed_kmh": "vitesse max (km/h)", "sprints_per_min": "sprints / min",
              "touches_per_min": "touches / min"}
VIDEO_BOUNDS = {"top_speed_kmh": (12.0, 30.0), "sprints_per_min": (0.0, 5.0),
                "touches_per_min": (0.0, 40.0)}          # valeur -> 0..100 entre ces bornes
VIDEO_WEIGHTS = {"top_speed_kmh": 0.4, "sprints_per_min": 0.3, "touches_per_min": 0.3}


def _norm(v, lo, hi):
    return int(round(max(0.0, min(1.0, (float(v) - lo) / (hi - lo))) * 100))


def video_index(row) -> dict:
    comps = {k: _norm(row[k], *VIDEO_BOUNDS[k]) for k in IND}
    return {"index": int(round(sum(VIDEO_WEIGHTS[k] * comps[k] for k in IND))), "components": comps}


def enrich_result(res: dict) -> dict:
    """Ajoute les indicateurs par minute à un résultat d'analyse (anciens JSON compris)."""
    r = dict(res)
    dur = r.get("duration_s") or 0
    r["sprints_per_min"] = round(r.get("sprints", 0) / dur * 60, 2) if dur else 0.0
    r["touches_per_min"] = round(r.get("touches_estimated", 0) / dur * 60, 1) if dur else 0.0
    return r


def recommend_candidate(cands: pd.DataFrame, row) -> dict:
    """Recommandation expliquée, par rapport à l'ensemble des candidats affichés."""
    reasons, weak = [], []
    for k in IND:
        p = int(round((cands[k] <= row[k]).mean() * 100))
        if p >= 80:
            reasons.append(f"{IND_LABELS[k]} : {row[k]}, supérieur à {p} % des candidats")
        elif p <= 25:
            weak.append(IND_LABELS[k])
    p_idx = int(round((cands["indice"] <= row["indice"]).mean() * 100))
    label = "Haut potentiel" if p_idx >= 90 else "À suivre" if p_idx >= 70 else "Profil standard"
    age = row.get("age") or 99
    if label == "Haut potentiel" and age <= 18:
        decision = "Recrutement académie / essai"
    elif label == "Haut potentiel":
        decision = "Recrutement ou prêt pour évaluation"
    elif label == "À suivre":
        decision = "Suivi + plan de développement"
    else:
        decision = "Plan de développement"
    return {"label": label, "reasons": reasons, "weak": weak, "decision": decision,
            "percentile": p_idx}


# ---- Score à 6 attributs (profils de démonstration) -------------------------------
def add_scores(df: pd.DataFrame) -> pd.DataFrame:
    df = df.copy()
    df["score"] = df.apply(
        lambda r: round(sum(WEIGHTS[r["position"]][a] * r[a] for a in ATTRS), 1), axis=1)
    df["score_pct"] = df.groupby("position")["score"].rank(pct=True).mul(100).round().astype(int)
    return df


def percentile_in_position(df: pd.DataFrame, row, attr: str) -> int:
    same = df[df["position"] == row["position"]][attr]
    return int(round((same <= row[attr]).mean() * 100))


def recommend(df: pd.DataFrame, row) -> dict:
    """Recommandation à 6 attributs (profils de démonstration)."""
    reasons = []
    for a in ATTRS:
        p = percentile_in_position(df, row, a)
        if p >= 85 and WEIGHTS[row["position"]][a] >= 0.10:
            reasons.append(f"{LABELS_FR[a]} : {row[a]}/100, meilleur que {p} % des {row['position']}")
    sp = row["score_pct"]
    label = "Haut potentiel" if sp >= 90 else "À suivre" if sp >= 70 else "Profil standard"
    if label == "Haut potentiel" and row["age"] <= 18:
        decision = "Recrutement académie / essai"
    elif label == "Haut potentiel":
        decision = "Recrutement ou prêt pour évaluation"
    elif label == "À suivre":
        decision = "Suivi + plan de développement"
    else:
        decision = "Plan de développement"
    weak = [LABELS_FR[a] for a in ATTRS
            if percentile_in_position(df, row, a) <= 25 and WEIGHTS[row["position"]][a] >= 0.10]
    return {"label": label, "reasons": reasons, "decision": decision, "weak": weak}
