"""Analyse d'une vidéo de joueur (caméra FIXE recommandée) : détection, suivi, indicateurs.

Usage :
    python analyze_video.py videos/joueur1.mp4
    python analyze_video.py videos/joueur1.mp4 --track-id 3     # choisir le joueur
Sortie : results/<nom>.json, results/<nom>_heatmap.png, results/<nom>_ids.jpg

Les mesures sont des ESTIMATIONS : l'échelle en mètres est déduite de la taille
du joueur dans l'image (supposé 1,75 m). Sans calibration du terrain, ne pas
présenter ces valeurs comme exactes.
"""
import argparse
import json
from pathlib import Path

import numpy as np

SPRINT_MS = 5.5        # ~20 km/h : seuil de sprint pour joueurs amateurs
SPRINT_MIN_S = 1.0     # durée minimale d'un sprint
MAX_SPEED_MS = 11.0    # au-delà : bruit de suivi, on plafonne
TOUCH_RADIUS = 0.6     # distance balle-pieds, en hauteurs de joueur
TOUCH_GAP_S = 0.4      # deux contacts séparés d'au moins 0,4 s


def _smooth(a, k=3):
    pad = np.pad(a, (k // 2, k // 2), mode="edge")
    return np.convolve(pad, np.ones(k) / k, mode="valid")


def compute_metrics(player: dict, ball: dict, fps_eff: float, player_height_m: float = 1.75) -> dict:
    """player : {n: (x, y_pieds, hauteur_px)}, ball : {n: (x, y)}, n = index d'image échantillonnée."""
    ns = np.array(sorted(player))
    if len(ns) < 5:
        raise ValueError("Joueur suivi sur trop peu d'images (< 5).")
    xs = _smooth(np.array([player[n][0] for n in ns], float))
    ys = _smooth(np.array([player[n][1] for n in ns], float))
    hs = np.array([player[n][2] for n in ns], float)

    dn = np.diff(ns)
    ok = dn <= 3                                   # on ignore les trous trop longs
    scale = player_height_m / ((hs[:-1] + hs[1:]) / 2)
    dist_m = np.hypot(np.diff(xs), np.diff(ys)) * scale
    dt = dn / fps_eff
    speed = np.where(ok, np.minimum(dist_m / dt, MAX_SPEED_MS), np.nan)

    distance = float(np.nansum(np.where(ok, speed * dt, 0)))
    top = float(np.nanpercentile(speed, 98)) if np.isfinite(speed).any() else 0.0
    avg = float(np.nanmean(speed)) if np.isfinite(speed).any() else 0.0

    # Sprints : séries continues au-dessus du seuil pendant >= SPRINT_MIN_S
    sprints, run = 0, 0
    for s, d in zip(speed, dt):
        if np.isfinite(s) and s >= SPRINT_MS:
            run += d
        else:
            if run >= SPRINT_MIN_S:
                sprints += 1
            run = 0
    if run >= SPRINT_MIN_S:
        sprints += 1

    # Touches de balle approximatives : balle très proche des pieds
    contact_t = []
    for n in ns:
        if n in ball:
            bx, by = ball[n]
            x, y, h = player[n]
            if np.hypot(bx - x, by - y) < TOUCH_RADIUS * h:
                contact_t.append(n / fps_eff)
    touches = 0
    last = -1e9
    for t in contact_t:
        if t - last >= TOUCH_GAP_S:
            touches += 1
        last = t

    duration = float((ns[-1] - ns[0]) / fps_eff)
    # Vitesse instantanée au cours du temps (pour le graphique et la trajectoire)
    t_mid = ((ns[:-1] + ns[1:]) / 2.0 - ns[0]) / fps_eff
    trace_t = [round(float(t), 2) for t in t_mid]
    trace_kmh = [round(float(s) * 3.6, 1) if np.isfinite(s) else None for s in speed]
    return {
        "trace_t": trace_t,
        "trace_kmh": trace_kmh,
        "duration_s": round(duration, 1),
        "distance_m": round(distance, 1),
        "avg_speed_kmh": round(avg * 3.6, 1),
        "top_speed_kmh": round(top * 3.6, 1),
        "sprints": sprints,
        "sprints_per_10min": round(sprints / duration * 600, 1) if duration > 0 else 0.0,
        "touches_estimated": touches,
        "touches_per_min": round(touches / duration * 60, 1) if duration > 0 else 0.0,
        "avg_height_px": round(float(np.mean(hs)), 0),
        "frames_tracked": int(len(ns)),
        "xs": xs.tolist(),
        "ys": ys.tolist(),
    }


def quality_warnings(res: dict) -> list:
    """Alertes en français quand la vidéo est probablement mal adaptée à l'analyse."""
    w = []
    n_players = len(res.get("players_detected", []))
    if n_players > 12:
        w.append(f"{n_players} personnes détectées : scène très chargée, le suivi a pu choisir "
                 "le mauvais joueur ou changer de numéro en cours de route.")
    if res.get("duration_s", 0) < 8:
        w.append(f"Joueur suivi pendant seulement {res.get('duration_s', 0)} s : mesures peu fiables.")
    if res.get("frames_tracked", 999) < 60:
        w.append("Joueur suivi sur très peu d'images.")
    h = res.get("avg_height_px")
    if h is not None and h < 90:
        w.append(f"Joueur trop petit dans l'image (environ {int(h)} px de haut) : "
                 "rapprochez la caméra ou zoomez.")
    if res.get("top_speed_kmh", 0) > 36:
        w.append("Vitesse maximale irréaliste : la caméra a probablement bougé.")
    return w


def scout_cmap():
    """Palette ScoutFoot : beige (faible) -> vert -> rouge (intense)."""
    from matplotlib.colors import LinearSegmentedColormap
    return LinearSegmentedColormap.from_list("scoutfoot", ["#F5EFE0", "#2E7D4F", "#C0392B"])


def make_heatmap(xs, ys, background_bgr, out_png):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from scipy.ndimage import gaussian_filter

    h, w = background_bgr.shape[:2]
    grid, _, _ = np.histogram2d(ys, xs, bins=(h // 8, w // 8), range=[[0, h], [0, w]])
    grid = gaussian_filter(grid, sigma=3)
    fig, ax = plt.subplots(figsize=(8, 8 * h / w))
    ax.imshow(background_bgr[:, :, ::-1], extent=[0, w, h, 0])
    ax.imshow(np.ma.masked_less(grid, grid.max() * 0.05), extent=[0, w, h, 0],
              cmap=scout_cmap(), alpha=0.6)
    ax.axis("off")
    fig.savefig(out_png, bbox_inches="tight", dpi=110)
    plt.close(fig)


def make_trajectory(xs, ys, kmh, background_bgr, out_png):
    """Trajectoire du joueur sur l'image, colorée selon la vitesse (km/h)."""
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from matplotlib.collections import LineCollection

    h, w = background_bgr.shape[:2]
    xs, ys = np.asarray(xs, float), np.asarray(ys, float)
    v = np.array([np.nan if s is None else s for s in kmh], float)
    v = np.nan_to_num(v[:len(xs) - 1], nan=0.0)
    pts = np.column_stack([xs, ys]).reshape(-1, 1, 2)
    segs = np.concatenate([pts[:-1], pts[1:]], axis=1)[:len(v)]
    fig, ax = plt.subplots(figsize=(8, 8 * h / w))
    ax.imshow(background_bgr[:, :, ::-1], extent=[0, w, h, 0])
    lc = LineCollection(segs, cmap=scout_cmap(), linewidths=3)
    lc.set_array(v)
    lc.set_clim(0, max(float(v.max()) if len(v) else 1.0, 10.0))
    ax.add_collection(lc)
    cb = fig.colorbar(lc, ax=ax, fraction=0.04, pad=0.02)
    cb.set_label("vitesse (km/h)")
    ax.axis("off")
    fig.savefig(out_png, bbox_inches="tight", dpi=110)
    plt.close(fig)


def analyze(video_path, out_dir="results", track_id=None, stride=2, model_name="yolov8n.pt"):
    import cv2
    from ultralytics import YOLO

    video_path = Path(video_path)
    out = Path(out_dir)
    out.mkdir(exist_ok=True)
    name = video_path.stem

    cap = cv2.VideoCapture(str(video_path))
    fps = cap.get(cv2.CAP_PROP_FPS) or 25.0
    cap.release()
    fps_eff = fps / stride

    model = YOLO(model_name)
    tracks, ball, first_frame = {}, {}, None
    for n, r in enumerate(model.track(source=str(video_path), stream=True, persist=True,
                                      tracker="bytetrack.yaml", classes=[0, 32],
                                      imgsz=640, vid_stride=stride, verbose=False)):
        if first_frame is None:
            first_frame = r.orig_img.copy()
        if n == 10:
            cv2.imwrite(str(out / f"{name}_ids.jpg"), r.plot())
        if r.boxes is None or len(r.boxes) == 0:
            continue
        best_ball = None
        for b in r.boxes:
            cls = int(b.cls[0])
            x1, y1, x2, y2 = b.xyxy[0].tolist()
            if cls == 0 and b.id is not None:
                tracks.setdefault(int(b.id[0]), {})[n] = ((x1 + x2) / 2, y2, max(y2 - y1, 1))
            elif cls == 32:
                conf = float(b.conf[0])
                if best_ball is None or conf > best_ball[0]:
                    best_ball = (conf, ((x1 + x2) / 2, (y1 + y2) / 2))
        if best_ball:
            ball[n] = best_ball[1]

    if not tracks:
        raise RuntimeError("Aucun joueur détecté dans la vidéo.")
    if track_id is None:
        track_id = max(tracks, key=lambda k: len(tracks[k]))   # le joueur le plus présent
    metrics = compute_metrics(tracks[track_id], ball, fps_eff)
    make_heatmap(metrics["xs"], metrics["ys"], first_frame, out / f"{name}_heatmap.png")
    make_trajectory(metrics["xs"], metrics["ys"], metrics["trace_kmh"], first_frame,
                    out / f"{name}_trajectory.png")

    result = {k: v for k, v in metrics.items() if k not in ("xs", "ys")}
    result.update({"video": video_path.name, "track_id": track_id,
                   "players_detected": sorted(tracks),
                   "heatmap": f"{name}_heatmap.png",
                   "trajectory": f"{name}_trajectory.png",
                   "note": "Estimations (échelle déduite de la taille du joueur, caméra fixe supposée)."})
    (out / f"{name}.json").write_text(json.dumps(result, indent=2, ensure_ascii=False))
    return result


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("video")
    ap.add_argument("--track-id", type=int, default=None)
    ap.add_argument("--stride", type=int, default=2)
    a = ap.parse_args()
    try:
        print(json.dumps(analyze(a.video, track_id=a.track_id, stride=a.stride),
                         indent=2, ensure_ascii=False))
    except Exception as e:  # la plateforme lit ce fichier pour afficher l'échec au joueur
        Path("results").mkdir(exist_ok=True)
        (Path("results") / f"{Path(a.video).stem}.error").write_text(f"{type(e).__name__}: {e}")
        raise
