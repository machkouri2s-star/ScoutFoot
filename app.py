"""ScoutFoot : plateforme de démonstration (joueurs + recruteurs).

Lancer avec :  streamlit run app.py
"""
import importlib.util
import json
import os
import shutil
import subprocess
import sys
import time
from datetime import datetime
from pathlib import Path

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

import db
from analyze_video import SPRINT_MS, quality_warnings
from scoring import (ATTRS, IND, IND_LABELS, LABELS_FR, VIDEO_BOUNDS, VIDEO_WEIGHTS, WEIGHTS,
                     add_scores, enrich_result, recommend, recommend_candidate, video_index)

BASE = Path(__file__).resolve().parent
RESULTS = BASE / "results"
VIDEOS = BASE / "videos"
VALIDATION = BASE / "validation.csv"
VAL_COLS = ["video", "true_distance_m", "est_distance_m", "dist_err_pct", "true_touches", "est_touches"]

st.set_page_config(page_title="ScoutFoot", page_icon="⚽", layout="wide")
db.init()

# ----------------------------------------------------------------------------- thème : blanc, beige, vert, touche de rouge
VERT, VERT_FONCE, BEIGE, ROUGE = "#2E7D4F", "#1F5A38", "#F5EFE0", "#C0392B"
PALETTE = [VERT, ROUGE, "#C9B99A", VERT_FONCE]   # couleurs des graphiques
st.markdown(f"""
<style>
h1, h2, h3 {{ color: {VERT_FONCE}; }}
h1 {{ border-bottom: 3px solid {ROUGE}; padding-bottom: 6px; }}
[data-testid="stSidebar"] {{ background-color: {BEIGE}; border-right: 1px solid #E3D9BF; }}
.stButton > button, .stFormSubmitButton > button {{
    background-color: {VERT}; color: #FFFFFF; border: none; border-radius: 8px; }}
.stButton > button:hover, .stFormSubmitButton > button:hover {{
    background-color: {ROUGE}; color: #FFFFFF; }}
.stButton > button:disabled {{ background-color: #CFC6AE; color: #FFFFFF; }}
[data-testid="stMetric"] {{
    background-color: {BEIGE}; border-left: 4px solid {ROUGE};
    padding: 10px 14px; border-radius: 8px; }}
[data-testid="stExpander"] {{ background-color: #FFFFFF; border: 1px solid #E3D9BF; border-radius: 8px; }}
[data-testid="stForm"] {{ background-color: {BEIGE}; border: 1px solid #E3D9BF; border-radius: 10px; }}
</style>
""", unsafe_allow_html=True)

# Sur l'ordinateur du stand, le moteur vidéo (ultralytics) est installé : analyse en direct possible.
# Sur la version en ligne (hébergement gratuit), il est absent : on affiche des analyses pré-calculées.
VIDEO_ENGINE = importlib.util.find_spec("ultralytics") is not None


@st.cache_resource
def seed_demo():
    """Version en ligne : charge les analyses pré-calculées du dossier demo_results
    (vraies vidéos, avec consentement) dans le compte joueur de démonstration."""
    src = BASE / "demo_results"
    if not src.exists():
        return False
    demo = db.login(*db.DEMO_PLAYER)
    if not demo or db.list_analyses(demo["id"]):
        return False
    RESULTS.mkdir(exist_ok=True)
    for j in sorted(src.glob("*.json")):
        for f in src.glob(f"{j.stem}*"):
            shutil.copy(f, RESULTS / f.name)
        res = json.loads(j.read_text())
        db.add_analysis(demo["id"], j.stem, res.get("video", j.stem))
        db.set_visible(demo["id"], 1)
    if (src / "validation.csv").exists() and not VALIDATION.exists():
        shutil.copy(src / "validation.csv", VALIDATION)
    return True


seed_demo()

BANNER = ("⚠️ Prototype : profils de démonstration fictifs, authentification simplifiée. "
          "Les analyses vidéo, elles, sont réelles.")
CONSENT_TEXT = "J'ai l'accord du joueur filmé (ou de son tuteur légal s'il est mineur)."
POSITIONS = ["FW", "MF", "DF"]


# =============================================================================== utilitaires
def hex_rgba(h, a):
    h = h.lstrip("#")
    return f"rgba({int(h[0:2], 16)},{int(h[2:4], 16)},{int(h[4:6], 16)},{a})"


@st.cache_data
def load_demo():
    path = BASE / "players_demo_v2.csv"
    if not path.exists():
        import generate_data
        generate_data.make(40).to_csv(path, index=False)
    return add_scores(pd.read_csv(path))


def status(stem):
    if (RESULTS / f"{stem}.json").exists():
        return "terminée"
    if (RESULTS / f"{stem}.error").exists():
        return "échec"
    return "en cours"


def start_analysis(video_path, track_id=None):
    """Lance l'analyse dans un processus séparé : le joueur peut fermer la page."""
    RESULTS.mkdir(exist_ok=True)
    stem = Path(video_path).stem
    for ext in (".json", ".error"):
        (RESULTS / f"{stem}{ext}").unlink(missing_ok=True)
    cmd = [sys.executable, str(BASE / "analyze_video.py"), str(video_path)]
    if track_id:
        cmd += ["--track-id", str(int(track_id))]
    log = open(RESULTS / f"{stem}.log", "w")
    flags = 0x08000000 if os.name == "nt" else 0   # pas de fenêtre noire sous Windows
    subprocess.Popen(cmd, cwd=BASE, stdout=log, stderr=log, creationflags=flags)


def load_result(stem):
    p = RESULTS / f"{stem}.json"
    return enrich_result(json.loads(p.read_text())) if p.exists() else None


def latest_result(pid):
    for a in db.list_analyses(pid):
        r = load_result(a["stem"])
        if r:
            return a["stem"], r
    return None, None


def load_validation():
    if VALIDATION.exists():
        return pd.read_csv(VALIDATION)
    return pd.DataFrame(columns=VAL_COLS)


def save_validation(video, true_d, est_d, true_t, est_t):
    err = abs(est_d - true_d) / true_d * 100 if true_d > 0 else float("nan")
    row = {"video": video, "true_distance_m": true_d, "est_distance_m": est_d,
           "dist_err_pct": round(err, 1), "true_touches": true_t if true_t > 0 else float("nan"),
           "est_touches": est_t}
    df = pd.concat([load_validation(), pd.DataFrame([row])], ignore_index=True)
    df.to_csv(VALIDATION, index=False)


def validation_summary():
    df = load_validation()
    d = df["dist_err_pct"].dropna()
    t = df.dropna(subset=["true_touches"])
    return {"n": len(d), "mae": float(d.mean()) if len(d) else None,
            "nt": len(t),
            "touch_gap": float((t["est_touches"] - t["true_touches"]).abs().mean()) if len(t) else None}


def show_validation_summary():
    s = validation_summary()
    if not s["n"]:
        st.info("Aucune mesure de validation enregistrée pour l'instant.")
        return
    msg = f"**Distance** : erreur moyenne de **{s['mae']:.1f} %** sur {s['n']} mesure(s) de référence."
    if s["nt"]:
        msg += (f"  \n**Touches de balle** : écart moyen de **{s['touch_gap']:.1f}** touche(s) "
                f"par rapport au comptage manuel ({s['nt']} vidéo(s)).")
    st.success(msg)
    st.dataframe(load_validation(), width="stretch", hide_index=True)


def radar_video(items, title=""):
    fig = go.Figure()
    names = [IND_LABELS[k] for k in IND]
    for i, (name, comps) in enumerate(items):
        vals = [comps[k] for k in IND]
        col = PALETTE[i % len(PALETTE)]
        fig.add_trace(go.Scatterpolar(r=vals + vals[:1], theta=names + names[:1],
                                      fill="toself", name=name, line=dict(color=col),
                                      fillcolor=hex_rgba(col, 0.25)))
    fig.update_layout(polar=dict(bgcolor=BEIGE, radialaxis=dict(range=[0, 100])), title=title,
                      height=380, margin=dict(t=50, b=20), paper_bgcolor="rgba(0,0,0,0)")
    return fig


def radar_attrs(row):
    vals = [row[a] for a in ATTRS]
    names = [LABELS_FR[a] for a in ATTRS]
    fig = go.Figure(go.Scatterpolar(r=vals + vals[:1], theta=names + names[:1], fill="toself",
                                    name=row["name"], line=dict(color=VERT),
                                    fillcolor=hex_rgba(VERT, 0.25)))
    fig.update_layout(polar=dict(bgcolor=BEIGE, radialaxis=dict(range=[0, 100])), height=380,
                      margin=dict(t=30, b=20), paper_bgcolor="rgba(0,0,0,0)")
    return fig


def render_result(stem, res, owner=False):
    warns = quality_warnings(res)
    if warns:
        st.warning("**Qualité de l'analyse : attention**\n\n" + "\n".join(f"- {w}" for w in warns))
    else:
        st.success("Qualité de l'analyse : aucun problème détecté.")
    c1, c2 = st.columns(2)
    with c1:
        heat = RESULTS / res.get("heatmap", "")
        if res.get("heatmap") and heat.exists():
            st.image(str(heat), caption="Heatmap de position du joueur suivi")
    with c2:
        vi = video_index(res)
        st.metric("Indice vidéo (expérimental)", f"{vi['index']}/100")
        a, b, c = st.columns(3)
        a.metric("Vitesse max", f"{res['top_speed_kmh']} km/h")
        b.metric("Sprints", res["sprints"])
        c.metric("Touches (approx.)", res["touches_estimated"])
        st.metric("Distance estimée", f"{res['distance_m']} m")
        st.caption(res.get("note", ""))
    traj = RESULTS / res.get("trajectory", "")
    if res.get("trajectory") and traj.exists() and res.get("trace_t"):
        t1, t2 = st.columns(2)
        with t1:
            st.image(str(traj), caption="Trajectoire du joueur, colorée selon la vitesse")
        with t2:
            kmh = pd.Series([None if v is None else v for v in res["trace_kmh"]],
                            dtype=float).rolling(3, center=True, min_periods=1).mean()
            fig = go.Figure(go.Scatter(x=res["trace_t"], y=kmh, mode="lines", name="vitesse",
                                       line=dict(color=VERT)))
            fig.add_hline(y=round(SPRINT_MS * 3.6, 1), line_dash="dash", line_color=ROUGE,
                          annotation_text=f"seuil de sprint ({SPRINT_MS * 3.6:.1f} km/h)")
            fig.update_layout(height=340, xaxis_title="temps (s)", yaxis_title="km/h",
                              title="Vitesse au cours du temps (moyenne mobile sur 3 mesures)",
                              margin=dict(t=50, b=30), plot_bgcolor=BEIGE, paper_bgcolor="rgba(0,0,0,0)")
            st.plotly_chart(fig, width="stretch", key=f"spd_{stem}")
    if owner:
        with st.expander("Validation : comparer avec une mesure réelle"):
            st.caption("Mesurez au mètre ruban la distance réellement parcourue (par exemple entre "
                       "deux plots) et comptez les touches de balle à la main. L'application calcule l'erreur.")
            v1, v2 = st.columns(2)
            td = v1.number_input("Distance réelle parcourue (m)", min_value=0.0, value=20.0,
                                 step=1.0, key=f"td_{stem}")
            tt = v2.number_input("Touches de balle comptées à la main (0 = non compté)",
                                 min_value=0, value=0, step=1, key=f"tt_{stem}")
            st.write(f"Estimé par l'IA : **{res['distance_m']} m** et **{res['touches_estimated']} touches**.")
            if st.button("Enregistrer cette mesure", key=f"sv_{stem}"):
                save_validation(res["video"], float(td), float(res["distance_m"]), int(tt),
                                int(res["touches_estimated"]))
                st.success("Mesure enregistrée.")
            show_validation_summary()
    ids_img = RESULTS / f"{stem}_ids.jpg"
    if owner and ids_img.exists():
        with st.expander("Ce n'est pas le bon joueur ? Choisir un autre numéro"):
            st.image(str(ids_img))
            video_file = VIDEOS / res["video"]
            if video_file.exists() and VIDEO_ENGINE:
                ti = st.number_input("Numéro du joueur à analyser", min_value=1,
                                     value=int(res["track_id"]), step=1, key=f"ti_{stem}")
                if st.button("Relancer l'analyse sur ce joueur", key=f"rerun_{stem}"):
                    start_analysis(video_file, ti)
                    st.rerun()


def build_candidates(include_demo=True):
    rows = []
    for p in db.list_visible_players():
        stem, res = latest_result(p["id"])
        if res is None:
            continue
        rows.append({"ref": f"P{p['id']}", "type": "Réel (vidéo)", "name": p["name"],
                     "position": p["position"] or "?", "age": p["age"], "quartier": p["quartier"],
                     **{k: res[k] for k in IND}, "stem": stem,
                     "qualite": "ok" if not quality_warnings(res) else "à vérifier"})
    if include_demo:
        for _, r in load_demo().iterrows():
            rows.append({"ref": f"D{r['id']}", "type": "Démo (fictif)", "name": r["name"],
                         "position": r["position"], "age": int(r["age"]), "quartier": r["quartier"],
                         **{k: r[k] for k in IND}, "stem": None, "qualite": "—"})
    df = pd.DataFrame(rows)
    if not df.empty:
        df["indice"] = df.apply(lambda r: video_index(r)["index"], axis=1)
    return df


def pid_of(ref):
    return int(ref[1:]) if ref[0] == "P" else -int(ref[1:])


def label_of(r):
    return f"{r['name']} · {r['position']} · {r['age']} ans · {r['type']}"


def show_reco(cands, row):
    rec = recommend_candidate(cands, row)
    st.metric("Indice vidéo (expérimental)", f"{row['indice']}/100",
              f"mieux que {rec['percentile']} % des candidats")
    st.success(f"Recommandation IA : **{rec['label']}**")
    for r in rec["reasons"]:
        st.write(f"- {r}")
    if rec["weak"]:
        st.write("À développer : " + ", ".join(rec["weak"]))
    st.info(f"Suggestion de décision : **{rec['decision']}** "
            "(aide à la décision, la décision finale reste humaine)")


def method_page():
    st.header("Méthode, limites et éthique")
    st.markdown(f"""
**Vidéo** : détection et suivi du joueur (YOLOv8n + ByteTrack), puis calcul d'indicateurs :
heatmap, distance, vitesse, sprints, touches de balle. Ce sont des **estimations** (échelle déduite
de la taille du joueur, caméra fixe supposée), non validées contre une mesure GPS. L'application
signale automatiquement les vidéos mal adaptées.

**Indice vidéo (expérimental)** : moyenne pondérée de 3 indicateurs, chacun ramené de 0 à 100
entre des bornes fixes. Ce n'est pas une vérité : c'est un outil de tri pour gagner du temps.
Comparable seulement entre séances filmées de même type.

**Recommandation** : label selon la position de l'indice parmi les candidats affichés ; les raisons
sont les indicateurs où le joueur dépasse 80 % des candidats.

**Limites** : profils de démonstration fictifs, peu de vidéos testées, qualité de vidéo variable,
authentification simplifiée (prototype).

**Éthique et données** :
- consentement explicite à l'inscription, et rappelé à chaque vidéo ;
- pour un mineur : e-mail et autorisation du tuteur légal obligatoires ;
- visibilité du profil réglable par le joueur à tout moment ;
- le joueur peut supprimer son compte et toutes ses vidéos en un clic ;
- les recruteurs s'engagent à n'utiliser les données que pour le recrutement ;
- conformité visée : loi 09-08 / CNDP ;
- décision finale toujours humaine.

**Phase 2** : hébergement sécurisé, vérification d'e-mail, pilote avec une académie ou un club,
puis caméras fixes sur quelques terrains avec accord des responsables.
""")
    st.subheader("Validation mesurée")
    show_validation_summary()
    st.subheader("Bornes de l'indice vidéo")
    st.dataframe(pd.DataFrame({
        "indicateur": [IND_LABELS[k] for k in IND],
        "0 point": [VIDEO_BOUNDS[k][0] for k in IND],
        "100 points": [VIDEO_BOUNDS[k][1] for k in IND],
        "poids": [VIDEO_WEIGHTS[k] for k in IND]}), width="stretch", hide_index=True)


# =============================================================================== pages publiques
def page_login():
    st.header("Connexion")
    with st.form("login"):
        email = st.text_input("E-mail")
        pw = st.text_input("Mot de passe", type="password")
        ok = st.form_submit_button("Se connecter")
    if ok:
        u = db.login(email, pw)
        if u:
            st.session_state["uid"] = u["id"]
            st.rerun()
        else:
            st.error("E-mail ou mot de passe incorrect.")
    st.divider()
    st.subheader("Accès rapide pour la démonstration")
    c1, c2 = st.columns(2)
    if c1.button("Entrer comme recruteur (démo)"):
        st.session_state["uid"] = db.login(*db.DEMO_RECRUITER)["id"]
        st.rerun()
    if c2.button("Entrer comme joueur (démo)"):
        st.session_state["uid"] = db.login(*db.DEMO_PLAYER)["id"]
        st.rerun()


def page_signup_player():
    st.header("Inscription joueur")
    st.caption("Rendez votre talent visible. Vos vidéos sont analysées par l'IA, vous gardez le contrôle.")
    with st.form("signup_player"):
        name = st.text_input("Nom complet ou pseudonyme")
        email = st.text_input("E-mail")
        c1, c2 = st.columns(2)
        pw = c1.text_input("Mot de passe (6 caractères minimum)", type="password")
        pw2 = c2.text_input("Confirmer le mot de passe", type="password")
        c1, c2, c3 = st.columns(3)
        age = c1.number_input("Âge", 10, 40, 17)
        pos = c2.selectbox("Poste", POSITIONS)
        quartier = c3.text_input("Quartier ou club")
        guardian = st.text_input("E-mail du tuteur légal (obligatoire si moins de 18 ans)")
        c_data = st.checkbox("J'accepte que mes vidéos soient analysées par l'IA (prototype).")
        c_vis = st.checkbox("J'accepte que mon profil et mes statistiques soient visibles par les "
                            "recruteurs inscrits (modifiable à tout moment).")
        c_guard = st.checkbox("Si j'ai moins de 18 ans : mon tuteur légal a donné son autorisation.")
        ok = st.form_submit_button("Créer mon compte joueur")
    if ok:
        err = None
        if not name.strip() or "@" not in email:
            err = "Indiquez un nom et un e-mail valide."
        elif len(pw) < 6 or pw != pw2:
            err = "Mot de passe : 6 caractères minimum, identique dans les deux champs."
        elif not c_data:
            err = "Le consentement à l'analyse de vos vidéos est obligatoire."
        elif age < 18 and ("@" not in guardian or not c_guard):
            err = "Pour un mineur : e-mail du tuteur légal et case d'autorisation obligatoires."
        if err:
            st.error(err)
        else:
            uid = db.create_user("player", name, email, pw, age=int(age), position=pos,
                                 quartier=quartier, guardian_email=guardian.strip() or None,
                                 visible=1 if c_vis else 0)
            if uid is None:
                st.error("Cet e-mail est déjà utilisé.")
            else:
                st.session_state["uid"] = uid
                st.rerun()


def page_signup_recruiter():
    st.header("Inscription recruteur")
    st.caption("Trouvez rapidement les profils que vous cherchez.")
    with st.form("signup_recruiter"):
        name = st.text_input("Nom complet")
        org = st.text_input("Club, académie ou organisation")
        email = st.text_input("E-mail professionnel")
        c1, c2 = st.columns(2)
        pw = c1.text_input("Mot de passe (6 caractères minimum)", type="password")
        pw2 = c2.text_input("Confirmer le mot de passe", type="password")
        commit = st.checkbox("Je m'engage à utiliser les données des joueurs uniquement pour le "
                             "recrutement et à ne pas les partager.")
        ok = st.form_submit_button("Créer mon compte recruteur")
    if ok:
        err = None
        if not name.strip() or not org.strip() or "@" not in email:
            err = "Indiquez votre nom, votre organisation et un e-mail valide."
        elif len(pw) < 6 or pw != pw2:
            err = "Mot de passe : 6 caractères minimum, identique dans les deux champs."
        elif not commit:
            err = "L'engagement d'utilisation des données est obligatoire."
        if err:
            st.error(err)
        else:
            uid = db.create_user("recruiter", name, email, pw, organisation=org.strip())
            if uid is None:
                st.error("Cet e-mail est déjà utilisé.")
            else:
                st.session_state["uid"] = uid
                st.rerun()


# =============================================================================== espace joueur
def player_home(user):
    st.header(f"Mon espace · {user['name']}")
    analyses = db.list_analyses(user["id"])
    if not analyses:
        st.info("Aucune vidéo pour l'instant. Allez dans « Nouvelle vidéo » pour lancer votre première analyse.")
    else:
        st.dataframe(pd.DataFrame([{"date": a["created_at"], "vidéo": a["video"],
                                    "statut": status(a["stem"])} for a in analyses]),
                     width="stretch", hide_index=True)
        for a in analyses:
            if status(a["stem"]) == "échec":
                msg = (RESULTS / f"{a['stem']}.error").read_text()[:300]
                st.error(f"Échec de l'analyse de {a['video']} : {msg}")
        done = [a for a in analyses if status(a["stem"]) == "terminée"]
        if done:
            sel = st.selectbox("Voir une analyse", done,
                               format_func=lambda a: f"{a['created_at']} · {a['video']}")
            render_result(sel["stem"], load_result(sel["stem"]), owner=True)
    st.subheader("Recruteurs intéressés par mon profil")
    ints = db.interests_for_player(user["id"])
    if ints:
        st.dataframe(pd.DataFrame(ints).rename(columns={"name": "Recruteur",
                     "organisation": "Organisation", "created_at": "Date"}),
                     width="stretch", hide_index=True)
    else:
        st.caption("Aucun pour l'instant." if user["visible"] else
                   "Votre profil est masqué : les recruteurs ne peuvent pas le voir.")
    if any(status(a["stem"]) == "en cours" for a in analyses):
        st.info("Analyse en cours (1 à 5 minutes) : cette page s'actualise toute seule.")
        time.sleep(4)
        st.rerun()


def player_upload(user):
    st.header("Nouvelle vidéo")
    if not VIDEO_ENGINE:
        st.info("Version en ligne de démonstration : l'analyse vidéo (calcul lourd) n'y est pas "
                "exécutée. Elle se démontre en direct sur l'ordinateur du stand, et les analyses "
                "affichées dans « Mon espace » ont été calculées à l'avance sur de vraies vidéos.")
        return
    st.markdown("""**Pour de bons résultats** : téléphone **immobile** (posé ou calé), en paysage,
**un seul joueur** visible de la tête aux pieds à 5-10 m de la caméra, 15 à 30 secondes,
bonne lumière, avec dribbles et courses rapides.""")
    ok_consent = st.checkbox(CONSENT_TEXT, key="consent_up")
    up = st.file_uploader("Vidéo", type=["mp4", "mov", "avi"])
    if up and st.button("Lancer l'analyse", disabled=not ok_consent):
        VIDEOS.mkdir(exist_ok=True)
        stem = f"p{user['id']}_{datetime.now().strftime('%Y%m%d_%H%M%S')}"
        target = VIDEOS / f"{stem}{Path(up.name).suffix.lower()}"
        target.write_bytes(up.read())
        db.add_analysis(user["id"], stem, target.name)
        start_analysis(target)
        st.success("Analyse lancée. Retrouvez le résultat dans « Mon espace » (1 à 5 minutes).")
    if up and not ok_consent:
        st.caption("Cochez la case de consentement pour activer l'analyse.")


def player_profile(user):
    st.header("Mon profil")
    st.write(f"**{user['name']}** · {user['position']} · {user['age']} ans · {user['quartier'] or '—'}")
    vis = st.toggle("Mon profil est visible par les recruteurs inscrits", value=bool(user["visible"]))
    if vis != bool(user["visible"]):
        db.set_visible(user["id"], vis)
        st.rerun()
    st.divider()
    st.subheader("Supprimer mon compte et mes données")
    st.caption("Supprime définitivement votre compte, vos vidéos et vos résultats.")
    sure = st.checkbox("Je veux supprimer définitivement mon compte et toutes mes vidéos.")
    if st.button("Supprimer mon compte", disabled=not sure):
        for stem in db.delete_user(user["id"]):
            for f in list(VIDEOS.glob(f"{stem}.*")) + list(RESULTS.glob(f"{stem}*")):
                f.unlink(missing_ok=True)
        st.session_state.pop("uid", None)
        st.rerun()


# =============================================================================== espace recruteur
def candidate_detail(cands, row, user):
    c1, c2 = st.columns(2)
    with c1:
        st.plotly_chart(radar_video([(row["name"], video_index(row)["components"])]),
                        width="stretch", key=f"rd_{row['ref']}")
    with c2:
        show_reco(cands, row)
    if row["type"].startswith("Réel"):
        res = load_result(row["stem"])
        with st.expander("Voir l'analyse vidéo complète"):
            render_result(row["stem"], res)
    else:
        demo = load_demo()
        drow = demo[demo["id"] == int(row["ref"][1:])].iloc[0]
        with st.expander("Attributs détaillés (profil fictif)"):
            st.plotly_chart(radar_attrs(drow), width="stretch", key=f"ra_{row['ref']}")
            rec = recommend(demo, drow)
            st.write(f"Score ScoutFoot : **{drow['score']}/100** · {rec['label']}")
    b1, b2 = st.columns(2)
    pid = pid_of(row["ref"])
    inlist = pid in db.shortlist_ids(user["id"])
    if b1.button("Retirer de ma sélection" if inlist else "Ajouter à ma sélection",
                 key=f"sl_{row['ref']}"):
        db.toggle_shortlist(user["id"], pid)
        st.rerun()
    if row["type"].startswith("Réel"):
        already = db.has_interest(user["id"], pid)
        if b2.button("Intérêt déjà signalé" if already else "Signaler mon intérêt au joueur",
                     key=f"int_{row['ref']}", disabled=already):
            db.add_interest(user["id"], pid)
            st.success("Le joueur verra que votre organisation s'intéresse à son profil.")
            st.rerun()
    else:
        b2.caption("Profil fictif : pas de contact possible.")


def recruiter_search(user):
    st.header("Recherche de joueurs")
    inc = st.checkbox("Inclure les profils de démonstration (fictifs)", value=True)
    cands = build_candidates(inc)
    if cands.empty:
        st.info("Aucun joueur avec une analyse terminée pour l'instant.")
        return
    c1, c2, c3, c4 = st.columns(4)
    pos = c1.multiselect("Poste", POSITIONS, default=POSITIONS)
    age = c2.slider("Âge", 10, 40, (10, 40))
    min_speed = c3.slider("Vitesse max min. (km/h)", 0, 35, 0)
    quartier = c4.multiselect("Quartier", sorted(q for q in cands["quartier"].unique() if q))
    f = cands[cands["position"].isin(pos) & cands["age"].between(*age)
              & (cands["top_speed_kmh"] >= min_speed)]
    if quartier:
        f = f[f["quartier"].isin(quartier)]
    f = f.sort_values("indice", ascending=False)
    st.write(f"{len(f)} profils trouvés")
    show = f[["type", "name", "position", "age", "quartier", "indice", "top_speed_kmh",
              "sprints_per_min", "touches_per_min", "qualite"]].rename(columns={
        "type": "Type", "name": "Nom", "position": "Poste", "age": "Âge", "quartier": "Quartier",
        "indice": "Indice", "top_speed_kmh": "Vitesse max", "sprints_per_min": "Sprints/min",
        "touches_per_min": "Touches/min", "qualite": "Qualité vidéo"})
    st.dataframe(show, width="stretch", hide_index=True)
    if len(f):
        sel = st.selectbox("Voir la fiche", f["ref"],
                           format_func=lambda r: label_of(f[f["ref"] == r].iloc[0]))
        candidate_detail(cands, f[f["ref"] == sel].iloc[0], user)


def recruiter_compare(user):
    st.header("Comparaison de deux joueurs")
    cands = build_candidates(True)
    if len(cands) < 2:
        st.info("Il faut au moins deux profils.")
        return
    refs = cands["ref"].tolist()
    fmt = lambda r: label_of(cands[cands["ref"] == r].iloc[0])
    c1, c2 = st.columns(2)
    ra = c1.selectbox("Joueur A", refs, index=0, format_func=fmt)
    rb = c2.selectbox("Joueur B", refs, index=1, format_func=fmt)
    a = cands[cands["ref"] == ra].iloc[0]
    b = cands[cands["ref"] == rb].iloc[0]
    st.plotly_chart(radar_video([(a["name"], video_index(a)["components"]),
                                 (b["name"], video_index(b)["components"])]), width="stretch")
    c1, c2 = st.columns(2)
    with c1:
        st.markdown(f"**{a['name']}**")
        show_reco(cands, a)
    with c2:
        st.markdown(f"**{b['name']}**")
        show_reco(cands, b)


def recruiter_shortlist(user):
    st.header("Ma sélection")
    ids = db.shortlist_ids(user["id"])
    cands = build_candidates(True)
    mine = cands[cands["ref"].map(pid_of).isin(ids)] if not cands.empty else cands
    if mine.empty:
        st.info("Votre sélection est vide. Ajoutez des joueurs depuis la recherche.")
        return
    st.dataframe(mine[["type", "name", "position", "age", "indice", "top_speed_kmh"]].rename(
        columns={"type": "Type", "name": "Nom", "position": "Poste", "age": "Âge",
                 "indice": "Indice", "top_speed_kmh": "Vitesse max"}),
        width="stretch", hide_index=True)
    for _, r in mine.iterrows():
        if st.button(f"Retirer {r['name']}", key=f"rm_{r['ref']}"):
            db.toggle_shortlist(user["id"], pid_of(r["ref"]))
            st.rerun()


# =============================================================================== routage
st.title("⚽ ScoutFoot")
st.caption("Rendre les talents visibles, aider les coachs à décider vite.")
st.warning(BANNER)
if not VIDEO_ENGINE:
    st.info("Version en ligne de démonstration : n'entrez pas de vraies données personnelles. "
            "Les comptes créés sont effacés à chaque redémarrage du serveur.")

user = db.get_user(st.session_state["uid"]) if "uid" in st.session_state else None
if "uid" in st.session_state and user is None:
    st.session_state.pop("uid")

if user is None:
    page = st.sidebar.radio("Navigation", ["Connexion", "Inscription joueur",
                                           "Inscription recruteur", "Méthode & éthique"])
    {"Connexion": page_login, "Inscription joueur": page_signup_player,
     "Inscription recruteur": page_signup_recruiter, "Méthode & éthique": method_page}[page]()
else:
    role = "Joueur" if user["role"] == "player" else f"Recruteur · {user['organisation']}"
    st.sidebar.write(f"**{user['name']}**\n\n{role}")
    if st.sidebar.button("Se déconnecter"):
        st.session_state.pop("uid", None)
        st.rerun()
    if user["role"] == "player":
        pages = {"Mon espace": player_home, "Nouvelle vidéo": player_upload,
                 "Mon profil": player_profile}
    else:
        pages = {"Recherche": recruiter_search, "Comparaison": recruiter_compare,
                 "Ma sélection": recruiter_shortlist}
    pages["Méthode & éthique"] = lambda *_: method_page()
    page = st.sidebar.radio("Navigation", list(pages))
    pages[page](user)
