"""Mise à jour des données de l'AFI depuis l'Espace AFI : un export SQL (MariaDB/MySQL) → nouvelle version de la base.

Sécurité et fiabilité :
- le fichier SQL n'est jamais exécuté : on lit seulement les CREATE TABLE et les VALUES, puis on écrit
  nos propres requêtes paramétrées (noms de tables et colonnes limités à [A-Za-z0-9_]) ;
- les colonnes personnelles (promoteur, contrat, investisseur) sont vidées à l'import ;
- la nouvelle base est contrôlée AVANT d'être utilisée : tables et colonnes attendues présentes,
  zones et lots non vides, intégrité SQLite ; sinon la version en service reste inchangée ;
- chaque import crée un nouveau fichier `data/afi_AAAAMMJJ-HHMMSS.db` ; le fichier `data/afi_active.txt`
  désigne la version en service. Revenir en arrière = rebasculer sur une version précédente.
  (Sous Windows, on ne remplace pas un fichier SQLite ouvert : d'où des fichiers versionnés.)
"""
from __future__ import annotations

import datetime as dt
import json
import re
import sqlite3
import threading
from pathlib import Path

from app.config import ROOT, settings

DATA = ROOT / "data"
ACTIVE = DATA / "afi_active.txt"
MAX_BYTES = 80 * 1024 * 1024
GARDER = 5                                   # versions importées conservées (plus la base d'origine)
REQUISES = ("zones", "lots", "lots_kml", "zone_commodites", "zone_documents", "zone_services",
            "chatbot_connaissances", "chatbot_sources")
ANONYMISER = {
    "lots": {"LOT_PROMOTEUR": None, "LOT_CONTRAT_REF": None, "LOT_INV_ID": None, "LOT_PROJET": None},
    "chatbot_logs": {"promoteur_id": None},
}
_lock = threading.Lock()
generation = 0                               # incrémenté à chaque bascule : db.conn() rouvre la base


class ImportRefuse(ValueError):
    pass


# ----------------------------------------------------------------- version en service
def _defaut() -> Path:
    url = settings().get_path("database.url", "sqlite:///data/afi.db")
    return ROOT / url.replace("sqlite:///", "")


def chemin_actif() -> Path:
    try:
        name = ACTIVE.read_text(encoding="utf-8").strip()
        p = DATA / name
        if name and re.fullmatch(r"afi[\w.-]*\.db", name) and p.exists():
            return p
    except OSError:
        pass
    return _defaut()


def versions() -> list[dict]:
    actif = chemin_actif().name
    out = []
    for p in sorted(DATA.glob("afi*.db"), key=lambda x: x.stat().st_mtime, reverse=True):
        if p.name.startswith("afi_tmp"):
            continue
        out.append({"fichier": p.name, "date": dt.datetime.fromtimestamp(p.stat().st_mtime).isoformat(timespec="seconds"),
                    "taille_mo": round(p.stat().st_size / 1e6, 1), "active": p.name == actif,
                    "origine": p.name == _defaut().name, **compter(p)})
    return out


def compter(path: Path) -> dict:
    try:
        c = sqlite3.connect(f"file:{path}?mode=ro", uri=True)
        try:
            q = lambda sql: c.execute(sql).fetchone()[0]   # noqa: E731
            return {"zones": q("SELECT COUNT(*) FROM zones WHERE zone_show = 1"), "lots": q("SELECT COUNT(*) FROM lots"),
                    "lots_disponibles": q("SELECT COUNT(*) FROM lots l WHERE l.LOT_ETAT = 1 AND l.LOT_ETAPE = 1"),
                    "fiches": q("SELECT COUNT(*) FROM chatbot_connaissances")}
        finally:
            c.close()
    except sqlite3.Error:
        return {}


# ----------------------------------------------------------------- lecture du dump (sans l'exécuter)
def parse_values(s: str, i: int):
    """Lit une suite de tuples SQL `(a,'b',NULL),(...)` à partir de l'index i (échappements MySQL gérés)."""
    rows, n = [], len(s)
    esc = {"n": "\n", "r": "\r", "t": "\t", "0": "\0", "Z": "\x1a"}
    while i < n:
        c = s[i]
        if c == ";":
            return rows, i + 1
        if c != "(":
            i += 1
            continue
        i += 1
        row, buf, in_str, was_str = [], [], False, False
        while i < n:
            c = s[i]
            if in_str:
                if c == "\\" and i + 1 < n:
                    buf.append(esc.get(s[i + 1], s[i + 1]))
                    i += 2
                    continue
                if c == "'":
                    if i + 1 < n and s[i + 1] == "'":
                        buf.append("'")
                        i += 2
                        continue
                    in_str = False
                    i += 1
                    continue
                buf.append(c)
                i += 1
                continue
            if c == "'":
                in_str, was_str, buf = True, True, []
                i += 1
                continue
            if c in ",)":
                raw = "".join(buf)
                if was_str:
                    row.append(raw)
                else:
                    tok = raw.strip()
                    if tok.upper() == "NULL" or tok == "":
                        row.append(None)
                    else:
                        try:
                            row.append(int(tok))
                        except ValueError:
                            try:
                                row.append(float(tok))
                            except ValueError:
                                row.append(tok)
                buf, was_str = [], False
                i += 1
                if c == ")":
                    rows.append(tuple(row))
                    break
                continue
            buf.append(c)
            i += 1
    return rows, i


def _q(name: str) -> str:
    if not re.fullmatch(r"\w{1,64}", name):
        raise ImportRefuse(f"Nom de table ou de colonne invalide : {name[:40]}")
    return f'"{name}"'


def convertir(text: str, dst: Path) -> dict[str, int]:
    """Dump SQL → base SQLite `dst` (anonymisée). Retourne le nombre de lignes par table."""
    if dst.exists():
        dst.unlink()
    con = sqlite3.connect(dst)
    try:
        tables: dict[str, list[str]] = {}
        for m in re.finditer(r"CREATE TABLE (?:IF NOT EXISTS )?`(\w+)` \((.*?)\n\)", text, re.S):
            name, cols = m.group(1), re.findall(r"^\s+`(\w+)`", m.group(2), re.M)
            if name in tables or not cols:
                continue
            tables[name] = cols
            con.execute(f"CREATE TABLE {_q(name)} ({', '.join(_q(c) for c in cols)})")
        total: dict[str, int] = {t: 0 for t in tables}
        for m in re.finditer(r"INSERT INTO `(\w+)` \(([^)]*)\) VALUES\s*", text):
            name = m.group(1)
            cols = re.findall(r"`(\w+)`", m.group(2))
            if name not in tables:
                continue
            rows, _ = parse_values(text, m.end())
            rows = [r for r in rows if len(r) == len(cols)]
            anon = ANONYMISER.get(name, {})
            if anon:
                idx = {cols.index(c): v for c, v in anon.items() if c in cols}
                rows = [tuple(idx.get(k, v) if k in idx else v for k, v in enumerate(r)) for r in rows]
            con.executemany(f"INSERT INTO {_q(name)} ({','.join(_q(c) for c in cols)}) VALUES ({','.join('?' * len(cols))})", rows)
            total[name] += len(rows)
        con.commit()
        return total
    finally:
        con.close()


def _colonnes(path: Path) -> dict[str, set[str]]:
    c = sqlite3.connect(f"file:{path}?mode=ro", uri=True)
    try:
        names = [r[0] for r in c.execute("SELECT name FROM sqlite_master WHERE type='table'")]
        return {t: {r[1] for r in c.execute(f"PRAGMA table_info({_q(t)})")} for t in names}
    finally:
        c.close()


def verifier(nouvelle: Path, reference: Path) -> list[str]:
    """Problèmes bloquants (liste vide = la nouvelle base peut remplacer l'ancienne)."""
    pb = []
    new_cols, ref_cols = _colonnes(nouvelle), (_colonnes(reference) if reference.exists() else {})
    for t in REQUISES:
        if t not in new_cols:
            pb.append(f"table « {t} » absente")
            continue
        manquantes = sorted(ref_cols.get(t, set()) - new_cols[t])
        if manquantes:
            pb.append(f"table « {t} » : colonnes absentes ({', '.join(manquantes[:6])})")
    if pb:
        return pb
    n = compter(nouvelle)
    if not n.get("zones"):
        pb.append("aucune zone visible sur la carte (zones.zone_show = 1)")
    if not n.get("lots"):
        pb.append("aucun lot")
    c = sqlite3.connect(f"file:{nouvelle}?mode=ro", uri=True)
    try:
        if c.execute("PRAGMA integrity_check").fetchone()[0] != "ok":
            pb.append("base incohérente (contrôle d'intégrité)")
    finally:
        c.close()
    return pb


# ----------------------------------------------------------------- import complet
def importer(data: bytes, filename: str) -> dict:
    if len(data) > MAX_BYTES:
        raise ImportRefuse("Fichier trop lourd (80 Mo au plus).")
    if not (filename or "").lower().endswith(".sql"):
        raise ImportRefuse("Envoyez l'export SQL de la base de l'AFI (fichier .sql).")
    try:
        text = data.decode("utf-8")
    except UnicodeDecodeError:
        text = data.decode("latin-1")
    if "CREATE TABLE" not in text or "INSERT INTO" not in text:
        raise ImportRefuse("Ce fichier ne ressemble pas à un export SQL (CREATE TABLE / INSERT INTO introuvables).")
    with _lock:
        stamp = dt.datetime.now().strftime("%Y%m%d-%H%M%S")
        tmp = DATA / f"afi_tmp_{stamp}.db"
        try:
            lignes = convertir(text, tmp)
            pb = verifier(tmp, chemin_actif())
            if pb:
                raise ImportRefuse("Import refusé, la carte garde les données actuelles : " + " ; ".join(pb) + ".")
            avant = compter(chemin_actif())
            dest = DATA / f"afi_{stamp}.db"
            tmp.replace(dest)
        finally:
            if tmp.exists():
                try:
                    tmp.unlink()
                except OSError:
                    pass
        _basculer(dest)
        _menage()
    apres = compter(dest)
    rapport = {"fichier": dest.name, "source": Path(filename).name[:120], "avant": avant, "apres": apres,
               "tables": {t: lignes.get(t, 0) for t in REQUISES}}
    _journal("import", rapport)
    return rapport


def restaurer(fichier: str) -> dict:
    if not re.fullmatch(r"afi[\w.-]*\.db", fichier or "") or not (DATA / fichier).exists():
        raise ImportRefuse("Version inconnue.")
    with _lock:
        pb = verifier(DATA / fichier, chemin_actif())
        if pb:
            raise ImportRefuse("Cette version n'est pas utilisable : " + " ; ".join(pb) + ".")
        _basculer(DATA / fichier)
    rapport = {"fichier": fichier, **compter(DATA / fichier)}
    _journal("restauration", rapport)
    return rapport


def _basculer(path: Path) -> None:
    """Met la version en service et vide tout ce qui avait été calculé à partir de l'ancienne."""
    global generation
    ACTIVE.write_text(path.name, encoding="utf-8")
    generation += 1
    from app.data import db
    db.reset_caches()
    try:
        from app.semantic.ontology import kg
        kg().build()                     # zones et gouvernorats du graphe
    except Exception:                    # le graphe se reconstruira au prochain appel
        pass
    try:
        from app.semantic.search import rebuild
        rebuild()                        # fiches de connaissances
    except Exception:
        pass


def _menage() -> None:
    """Garde les GARDER derniers imports (la base d'origine et la version active ne sont jamais supprimées)."""
    actif = chemin_actif().name
    imports = sorted(DATA.glob("afi_2*.db"), key=lambda x: x.stat().st_mtime, reverse=True)
    for p in imports[GARDER:]:
        if p.name != actif:
            try:
                p.unlink()
            except OSError:              # encore ouverte par un fil : supprimée au prochain ménage
                pass


def _journal(kind: str, data: dict) -> None:
    from app.data import store
    store.execute("CREATE TABLE IF NOT EXISTS data_imports (id INTEGER PRIMARY KEY AUTOINCREMENT, ts TEXT DEFAULT (datetime('now')), "
                  "kind TEXT, data TEXT)")
    store.execute("INSERT INTO data_imports (kind, data) VALUES (?, ?)", (kind, json.dumps(data, ensure_ascii=False)))


def historique(n: int = 10) -> list[dict]:
    from app.data import store
    store.execute("CREATE TABLE IF NOT EXISTS data_imports (id INTEGER PRIMARY KEY AUTOINCREMENT, ts TEXT DEFAULT (datetime('now')), "
                  "kind TEXT, data TEXT)")
    return [{**r, "data": json.loads(r["data"] or "{}")} for r in
            store.query("SELECT id, ts, kind, data FROM data_imports ORDER BY id DESC LIMIT ?", (n,))]
