"""Génère une base de profils FICTIFS pour la démonstration de ScoutFoot.

Toutes les données sont inventées (noms, âges, statistiques).
Elles doivent toujours être présentées comme "données de démonstration".
"""
import numpy as np
import pandas as pd

rng = np.random.default_rng(42)

FIRST = ["Yassine", "Adam", "Mehdi", "Anas", "Ilyas", "Zakaria", "Omar", "Hamza", "Reda",
         "Amine", "Soufiane", "Badr", "Walid", "Nabil", "Karim", "Ayoub", "Idriss", "Rayan",
         "Marwan", "Tarik"]
LAST = ["Alaoui", "Bennani", "Cherkaoui", "Daoudi", "El Idrissi", "Fassi", "Gharbi", "Haddad",
        "Idrissi", "Jabri", "Kettani", "Lamrani", "Mansouri", "Naciri", "Ouazzani", "Qadiri",
        "Rahmani", "Saidi", "Tazi", "Zniber"]
QUARTIERS = ["Aïn Chock", "Sidi Maarouf", "Hay Hassani", "Derb Sultan", "Fès Médina",
             "Narjiss", "Agdal", "Ben Msik", "Oulfa", "Sidi Moumen"]

# Profil moyen par poste : pace, shooting, passing, dribbling, defending, physical
BASE = {
    "FW": [72, 70, 58, 68, 32, 60],
    "MF": [64, 58, 70, 66, 52, 62],
    "DF": [60, 36, 55, 48, 70, 70],
}
COLS = ["pace", "shooting", "passing", "dribbling", "defending", "physical"]


def make(n=40):
    rows = []
    positions = rng.choice(list(BASE), size=n, p=[0.35, 0.40, 0.25])
    used = set()
    for i, pos in enumerate(positions):
        while True:
            name = f"{rng.choice(FIRST)} {rng.choice(LAST)}"
            if name not in used:
                used.add(name)
                break
        attrs = np.clip(rng.normal(BASE[pos], 11), 25, 97).round().astype(int)
        pace = attrs[0]
        rows.append({
            "id": i + 1,
            "name": name,
            "position": pos,
            "age": int(rng.integers(15, 23)),
            "quartier": rng.choice(QUARTIERS),
            **dict(zip(COLS, attrs)),
            "top_speed_kmh": round(float(18 + pace * 0.17 + rng.normal(0, 1.2)), 1),
            "sprints_per_min": round(float(np.clip(rng.normal(0.4 + pace / 55, 0.4), 0.1, 4)), 2),
            "touches_per_min": round(float(np.clip(rng.normal(8 + attrs[2] / 4, 4), 3, 35)), 1),
            "source": "DEMO (fictif)",
        })
    return pd.DataFrame(rows)


if __name__ == "__main__":
    df = make(40)
    df.to_csv("players_demo_v2.csv", index=False)
    print(df.head(), f"\n{len(df)} joueurs fictifs écrits dans players_demo_v2.csv")
