"""Registre des marchés : saisie et mise à jour depuis l'Espace AFI, dans la base de Nejah (source unique).

Chaque mise à jour est conservée comme un événement daté, jamais en écrasant l'historique :
- l'avancement saisi devient une nouvelle situation d'avancement (la précédente reste) ;
- « arrêté » ajoute un ordre de service d'arrêt, « en cours » après un arrêt ajoute un ordre de reprise ;
- « réception provisoire » ajoute la réception provisoire.
Les niveaux (critique, vigilance…) sont ceux de Nejah : mêmes règles que le tableau de bord DG et la discussion.
"""
from __future__ import annotations

from datetime import date
from decimal import Decimal

from sqlalchemy import select

from nejah.donnees import db
from nejah.donnees.analyse import PHASES, _avec_execution, alertes, niveau_global, phase
from nejah.donnees.execution import etat_execution
from nejah.donnees.modeles import Marche, OrdreService, Reception, SituationAvancement

SOURCE = "Saisie Espace AFI"
NATURES = {"travaux": "Travaux", "fournitures": "Fournitures", "services": "Services", "etudes": "Études"}
STATUTS = {"en_cours": "En cours", "arrete": "Arrêté (délai suspendu)", "reception_provisoire": "Réception provisoire"}


def _ligne(m: Marche, jour: date) -> dict:
    ex = etat_execution(m, jour)
    al = alertes(m, jour)
    p = phase(m, jour)
    physique = ex["avancement_physique_pct"] if ex else (float(m.situations[-1].avancement_physique_pct) if m.situations else None)
    delai = ex["delai_ecoule_pct"] if ex else None
    return {
        "id": m.id, "reference": m.reference, "objet": m.objet, "nature": m.nature, "titulaire": m.titulaire,
        "montant": float(m.montant_contrat) if m.montant_contrat is not None else None,
        "date_commencement": ex["date_commencement"] if ex else next((o.date.isoformat() for o in m.ordres_service if o.type == "commencement"), None),
        "duree_j": m.duree_contractuelle_j,
        "physique": physique,
        "financier": ex["avancement_financier_pct"] if ex else None,
        "date_situation": ex["date_situation"] if ex else None,
        "delai_ecoule": delai,
        "ecart": round(delai - physique, 1) if (delai is not None and physique is not None) else None,
        "retard_jours": ex["retard_jours"] if ex else 0,
        "statut": ex["statut"] if ex else None,
        "phase": p, "phase_libelle": PHASES[p],
        "niveau": niveau_global(al),
        "alertes": [a["message"] for a in al],
        "situation": m.situation,
        "demo": bool(m.demo),
        "source": f"{m.source_fichier}, ligne {m.source_ligne}" if m.source_fichier and m.source_ligne else m.source_fichier,
    }


def lister(jour: date | None = None) -> list[dict]:
    jour = jour or date.today()
    with db.Session() as s:
        marches = list(s.scalars(_avec_execution(select(Marche)).order_by(Marche.id)))
    ordre = {"critique": 0, "vigilance": 1, "info": 2, "conforme": 3}
    lignes = [_ligne(m, jour) for m in marches]
    return sorted(lignes, key=lambda x: (ordre[x["niveau"]], -(x["ecart"] or 0), x["reference"]))


def synthese(jour: date | None = None) -> dict:
    lignes = lister(jour)
    en_cours = [x for x in lignes if x["statut"] in ("en_cours", "arrete")]
    reels = [x for x in en_cours if not x["demo"] and x["montant"]]
    return {"n": len(lignes), "en_execution": len(en_cours),
            "critiques": sum(x["niveau"] == "critique" for x in lignes),
            "vigilance": sum(x["niveau"] == "vigilance" for x in lignes),
            "demo": sum(x["demo"] for x in lignes),
            "montant_reel": round(sum(x["montant"] for x in reels), 3)}


# ------------------------------------------------------------------ saisie
class SaisieInvalide(ValueError):
    pass


def _dec(v) -> Decimal | None:
    return None if v in (None, "") else Decimal(str(v))


def _verifier(d: dict, creation: bool) -> None:
    if creation and not (d.get("objet") or "").strip():
        raise SaisieInvalide("L'objet du marché est obligatoire.")
    for k in ("physique", "financier"):
        if d.get(k) is not None and not 0 <= float(d[k]) <= 100:
            raise SaisieInvalide("Les avancements sont des pourcentages entre 0 et 100.")
    if d.get("duree_j") is not None and int(d["duree_j"]) <= 0:
        raise SaisieInvalide("Le délai contractuel doit être supérieur à 0 jour.")
    if d.get("montant") is not None and float(d["montant"]) < 0:
        raise SaisieInvalide("Le montant ne peut pas être négatif.")
    if d.get("nature") and d["nature"] not in NATURES:
        raise SaisieInvalide("Nature inconnue.")
    if d.get("statut") and d["statut"] not in STATUTS:
        raise SaisieInvalide("Statut inconnu.")
    if d.get("statut") in ("arrete", "reception_provisoire") and not d.get("date_commencement"):
        raise SaisieInvalide("Indiquez d'abord la date de l'ordre de service de commencement.")


def _appliquer(s, m: Marche, d: dict, jour: date) -> None:
    if (d.get("objet") or "").strip():
        m.objet = d["objet"].strip()
    for champ in ("titulaire", "nature", "situation"):
        if champ in d:
            setattr(m, champ, (d[champ] or "").strip() or None)
    if "montant" in d:
        m.montant_contrat = _dec(d["montant"])
    if "duree_j" in d:
        m.duree_contractuelle_j = int(d["duree_j"]) if d["duree_j"] not in (None, "") else None
    # ordre de service de commencement
    if d.get("date_commencement"):
        debut = date.fromisoformat(d["date_commencement"])
        os_ = next((o for o in m.ordres_service if o.type == "commencement"), None)
        if os_ is None:
            m.ordres_service.append(OrdreService(type="commencement", date=debut, source=SOURCE))
        elif os_.date != debut:
            os_.date, os_.source = debut, SOURCE
    # avancement : nouvelle situation datée si la valeur change (l'historique est gardé)
    phys, fin = d.get("physique"), d.get("financier")
    if phys is not None:
        der = m.situations[-1] if m.situations else None
        nouveau = (der is None or float(der.avancement_physique_pct) != float(phys)
                   or (fin is not None and (der.avancement_financier_pct is None or float(der.avancement_financier_pct) != float(fin))))
        if nouveau:
            if der is not None and der.date == jour:      # deux saisies le même jour : on corrige celle du jour
                der.avancement_physique_pct, der.avancement_financier_pct, der.source = _dec(phys), _dec(fin), SOURCE
            else:
                m.situations.append(SituationAvancement(date=jour, avancement_physique_pct=_dec(phys),
                                                        avancement_financier_pct=_dec(fin), source=SOURCE))
    # statut : événements d'exécution
    statut = d.get("statut")
    if statut:
        s.flush()
        ex = etat_execution(m, jour)
        actuel = ex["statut"] if ex else None
        if statut == "arrete" and actuel == "en_cours":
            m.ordres_service.append(OrdreService(type="arret", date=jour, source=SOURCE))
        elif statut == "en_cours" and actuel == "arrete":
            m.ordres_service.append(OrdreService(type="reprise", date=jour, source=SOURCE))
        elif statut == "reception_provisoire" and not any(r.type == "provisoire" for r in m.receptions):
            if actuel == "arrete":
                m.ordres_service.append(OrdreService(type="reprise", date=jour, source=SOURCE))
            m.receptions.append(Reception(type="provisoire", date=jour, source=SOURCE))


def _charger(s, mid: int) -> Marche:
    m = s.scalar(_avec_execution(select(Marche)).where(Marche.id == mid))
    if m is None:
        raise LookupError("Marché inconnu.")
    return m


def creer(d: dict, jour: date | None = None) -> dict:
    jour = jour or date.today()
    _verifier(d, True)
    with db.Session() as s:
        ref = (d.get("reference") or "").strip()
        if not ref:
            n = (s.scalar(select(Marche.id).order_by(Marche.id.desc()).limit(1)) or 0) + 1
            ref = f"AFI-{jour.year}-{n:03d}"
        if s.scalar(select(Marche.id).where(Marche.reference == ref)):
            raise SaisieInvalide(f"La référence « {ref} » existe déjà.")
        m = Marche(reference=ref, objet=d["objet"].strip(), demo=False, source_fichier=SOURCE)
        s.add(m)
        _appliquer(s, m, d, jour)
        s.commit()
        return _ligne(_charger(s, m.id), jour)


def modifier(mid: int, d: dict, jour: date | None = None) -> dict:
    jour = jour or date.today()
    with db.Session() as s:
        m = _charger(s, mid)
        if "reference" in d and (d["reference"] or "").strip() and d["reference"].strip() != m.reference:
            ref = d["reference"].strip()
            if s.scalar(select(Marche.id).where(Marche.reference == ref)):
                raise SaisieInvalide(f"La référence « {ref} » existe déjà.")
            m.reference = ref
        _verifier({**d, "date_commencement": d.get("date_commencement") or
                   next((o.date.isoformat() for o in m.ordres_service if o.type == "commencement"), None)}, False)
        _appliquer(s, m, d, jour)
        s.commit()
        return _ligne(_charger(s, mid), jour)


def supprimer(mid: int) -> None:
    with db.Session() as s:
        m = _charger(s, mid)
        s.delete(m)
        s.commit()
