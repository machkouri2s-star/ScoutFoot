"""Base SQLite et authentification simplifiée de ScoutFoot (PROTOTYPE).

Les mots de passe sont hachés (PBKDF2 + sel). Ce n'est pas une sécurité de production :
pas de vérification d'e-mail, pas de limitation d'essais, base locale.
"""
import hashlib
import secrets
import sqlite3
from contextlib import contextmanager
from datetime import datetime
from pathlib import Path

BASE = Path(__file__).resolve().parent
DB_PATH = BASE / "scoutfoot.db"

DEMO_RECRUITER = ("recruteur@demo.ma", "demo1234")
DEMO_PLAYER = ("joueur@demo.ma", "demo1234")


@contextmanager
def _db():
    c = sqlite3.connect(DB_PATH)
    c.row_factory = sqlite3.Row
    try:
        yield c
        c.commit()
    finally:
        c.close()


def _now():
    return datetime.now().strftime("%Y-%m-%d %H:%M")


def hash_pw(pw, salt=None):
    salt = salt or secrets.token_hex(8)
    h = hashlib.pbkdf2_hmac("sha256", pw.encode(), salt.encode(), 100_000).hex()
    return f"{salt}${h}"


def check_pw(pw, stored):
    salt = stored.split("$", 1)[0]
    return secrets.compare_digest(hash_pw(pw, salt), stored)


def init():
    with _db() as c:
        c.executescript("""
        CREATE TABLE IF NOT EXISTS users(
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            role TEXT NOT NULL, name TEXT NOT NULL, email TEXT UNIQUE NOT NULL, pw TEXT NOT NULL,
            organisation TEXT, age INTEGER, position TEXT, quartier TEXT, guardian_email TEXT,
            visible INTEGER DEFAULT 1, consent_at TEXT, created_at TEXT);
        CREATE TABLE IF NOT EXISTS analyses(
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            player_id INTEGER NOT NULL, stem TEXT NOT NULL, video TEXT, created_at TEXT);
        CREATE TABLE IF NOT EXISTS shortlist(
            recruiter_id INTEGER, player_id INTEGER, PRIMARY KEY(recruiter_id, player_id));
        CREATE TABLE IF NOT EXISTS interests(
            recruiter_id INTEGER, player_id INTEGER, created_at TEXT,
            PRIMARY KEY(recruiter_id, player_id));
        """)
    # comptes de démonstration (accès rapide pour le jury)
    if login(*DEMO_RECRUITER) is None:
        create_user("recruiter", "Recruteur Démo", DEMO_RECRUITER[0], DEMO_RECRUITER[1],
                    organisation="Académie Démo (fictive)")
    if login(*DEMO_PLAYER) is None:
        create_user("player", "Joueur Démo", DEMO_PLAYER[0], DEMO_PLAYER[1],
                    age=19, position="MF", quartier="Aïn Chock", visible=0)


def create_user(role, name, email, password, organisation=None, age=None, position=None,
                quartier=None, guardian_email=None, visible=1):
    """Retourne l'id du nouvel utilisateur, ou None si l'e-mail existe déjà."""
    try:
        with _db() as c:
            cur = c.execute(
                "INSERT INTO users(role,name,email,pw,organisation,age,position,quartier,"
                "guardian_email,visible,consent_at,created_at) VALUES(?,?,?,?,?,?,?,?,?,?,?,?)",
                (role, name.strip(), email.strip().lower(), hash_pw(password), organisation,
                 age, position, (quartier or "").strip(), guardian_email, int(visible),
                 _now(), _now()))
            return cur.lastrowid
    except sqlite3.IntegrityError:
        return None


def login(email, password):
    with _db() as c:
        row = c.execute("SELECT * FROM users WHERE email=?", (email.strip().lower(),)).fetchone()
    if row and check_pw(password, row["pw"]):
        return dict(row)
    return None


def get_user(uid):
    with _db() as c:
        row = c.execute("SELECT * FROM users WHERE id=?", (uid,)).fetchone()
    return dict(row) if row else None


def list_visible_players():
    with _db() as c:
        rows = c.execute("SELECT * FROM users WHERE role='player' AND visible=1").fetchall()
    return [dict(r) for r in rows]


def set_visible(uid, visible):
    with _db() as c:
        c.execute("UPDATE users SET visible=? WHERE id=?", (int(visible), uid))


def add_analysis(player_id, stem, video):
    with _db() as c:
        c.execute("INSERT INTO analyses(player_id,stem,video,created_at) VALUES(?,?,?,?)",
                  (player_id, stem, video, _now()))


def list_analyses(player_id):
    with _db() as c:
        rows = c.execute("SELECT * FROM analyses WHERE player_id=? ORDER BY id DESC",
                         (player_id,)).fetchall()
    return [dict(r) for r in rows]


def toggle_shortlist(recruiter_id, player_id):
    """player_id : positif = joueur réel, négatif = profil de démonstration."""
    with _db() as c:
        ex = c.execute("SELECT 1 FROM shortlist WHERE recruiter_id=? AND player_id=?",
                       (recruiter_id, player_id)).fetchone()
        if ex:
            c.execute("DELETE FROM shortlist WHERE recruiter_id=? AND player_id=?",
                      (recruiter_id, player_id))
            return False
        c.execute("INSERT INTO shortlist VALUES(?,?)", (recruiter_id, player_id))
        return True


def shortlist_ids(recruiter_id):
    with _db() as c:
        rows = c.execute("SELECT player_id FROM shortlist WHERE recruiter_id=?",
                         (recruiter_id,)).fetchall()
    return [r["player_id"] for r in rows]


def add_interest(recruiter_id, player_id):
    with _db() as c:
        c.execute("INSERT OR IGNORE INTO interests VALUES(?,?,?)",
                  (recruiter_id, player_id, _now()))


def has_interest(recruiter_id, player_id):
    with _db() as c:
        return c.execute("SELECT 1 FROM interests WHERE recruiter_id=? AND player_id=?",
                         (recruiter_id, player_id)).fetchone() is not None


def interests_for_player(player_id):
    with _db() as c:
        rows = c.execute(
            "SELECT u.name, u.organisation, i.created_at FROM interests i "
            "JOIN users u ON u.id=i.recruiter_id WHERE i.player_id=? ORDER BY i.created_at DESC",
            (player_id,)).fetchall()
    return [dict(r) for r in rows]


def delete_user(uid):
    """Supprime le compte et toutes ses données. Retourne les stems d'analyses (fichiers à effacer)."""
    stems = [a["stem"] for a in list_analyses(uid)]
    with _db() as c:
        c.execute("DELETE FROM analyses WHERE player_id=?", (uid,))
        c.execute("DELETE FROM shortlist WHERE player_id=? OR recruiter_id=?", (uid, uid))
        c.execute("DELETE FROM interests WHERE player_id=? OR recruiter_id=?", (uid, uid))
        c.execute("DELETE FROM users WHERE id=?", (uid,))
    return stems
