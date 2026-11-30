"""Assistant Passation de Nejah : contrôle des pièces d'un dossier d'offre et classement indicatif des offres
(cahier des charges UC2 : BF06, BF09, BF18 et règle de non-substitution XI.1).

Nejah prépare le travail des commissions ; il ne propose ni ne prononce d'attribution en son nom
et ne crée aucun critère : la méthodologie reste celle annoncée dans le cahier des charges du marché.
"""
from __future__ import annotations

import re

from nejah.documents.regles_documents import fmt_dt, fmt_n

PIECES_OFFRE = [
    ("Caution provisoire", r"caution provisoire|cautionnement provisoire|garantie provisoire"),
    ("Soumission signée", r"soumission"),
    ("Déclaration sur l'honneur (non-influence)", r"déclaration sur l.honneur|declaration sur l.honneur|non.influence"),
    ("Attestation de situation fiscale", r"situation fiscale|attestation fiscale|certificat fiscal"),
    ("Attestation d'affiliation à la CNSS", r"cnss|sécurité sociale|securite sociale"),
    ("Extrait du registre national des entreprises", r"registre (national )?des entreprises|registre de commerce|\brne\b"),
    ("Offre technique", r"offre technique|fiche technique|documentation technique|spécifications|specifications"),
    ("Bordereau des prix / offre financière", r"bordereau des prix|offre financière|offre financiere|détail estimatif|detail estimatif"),
]


def verifier_dossier(texte: str) -> list[str]:
    """Vérifie une liste de pièces reçues (ou rappelle la liste à contrôler)."""
    donne = re.sub(r"(?i)v[ée]rifi\w*|le dossier|dossier|contient|comprend|pièces?|:", " ", texte)
    trouve = [(nom, bool(re.search(p, donne, re.I))) for nom, p in PIECES_OFFRE]
    out = ["Vérification d'un dossier d'offre."]
    if sum(ok for _, ok in trouve) >= 2:
        lignes = ["- Pièce | Présente | Suite à donner si absente"]
        for nom, ok in trouve:
            suite = "—" if ok else ("à constater par la commission d'ouverture (art. 59-60)" if nom == "Caution provisoire"
                                    else "à réclamer par écrit dans le délai fixé par la commission (art. 60)")
            lignes.append(f"- {nom} | {'oui' if ok else 'non'} | {suite}")
        out.append("[[SEC:grille]]Contrôle des pièces\n" + "\n".join(lignes) + " [[SEC:/]]")
        manquantes = [n for n, ok in trouve if not ok]
        out.append("[[SEC:verdict]]" + ("Toutes les pièces habituelles sont présentes." if not manquantes else
                                         f"{len(manquantes)} pièce(s) non trouvée(s) : " + ", ".join(manquantes) + ".") + " [[SEC:/]]")
    else:
        out.append("[[SEC:tableau]]Pièces à contrôler dans chaque offre\n" + "\n".join(f"- {n}" for n, _ in PIECES_OFFRE) + " [[SEC:/]]")
        out.append("Collez la liste des pièces reçues, ou envoyez le document avec le bouton 📎 : je signale ce qui manque.")
    out.append("[[SEC:conseil]]La liste qui fait foi est celle du cahier des charges du marché ; l'élimination d'une offre "
               "reste une décision de la commission compétente. [[SEC:/]]")
    return out


_OFFRE = re.compile(r"(?:offre\s+|soumissionnaire\s+|société\s+|entreprise\s+)?([A-Z][\w-]{0,20})\s*[:=\-–]\s*(\d[\d\s.,]*)\s*"
                    r"(k|mille|md|m)?\s*(?:dt|dinars?|tnd)?([^,;\n]*)", re.I)


def comparer_offres(texte: str, estimation: float | None = None) -> list[str]:
    offres = []
    for m in _OFFRE.finditer(texte):
        nom, val, mult, reste = m.group(1), m.group(2), (m.group(3) or "").lower(), m.group(4) or ""
        if nom.lower() in ("offre", "dt", "budget", "estimation"):
            continue
        try:
            v = float(re.sub(r"[\s ]", "", val).replace(",", "."))
        except ValueError:
            continue
        v *= 1000 if mult in ("k", "mille") else 1_000_000 if mult in ("md", "m") else 1
        conforme = not re.search(r"non[\s-]?conforme|incompl|écart|ecart|rejet", reste, re.I)
        offres.append({"nom": nom, "prix": v, "conforme": conforme})
    m = re.search(r"estimation\s*(?:de|:)?\s*(\d[\d\s.,]*)", texte, re.I)
    if m:
        estimation = float(re.sub(r"[^\d]", "", m.group(1)))
    out = ["Tableau de comparaison des offres (aide à la commission d'évaluation)."]
    if len(offres) < 2:
        out.append("[[SEC:tableau]]Déroulement de l'évaluation (art. 63 à 67)\n"
                   "- Recevabilité : constatée par la commission d'ouverture des offres (art. 59-60)\n"
                   "- Conformité technique : chaque offre est comparée au cahier des charges, selon la méthodologie annoncée\n"
                   "- Classement : selon les critères publiés, sans critère ni pondération ajoutés après la date limite\n"
                   "- Contrôle : comparaison à l'estimation de l'administration, justification des écarts importants\n"
                   "- Rapport d'évaluation établi et signé par la commission, transmis à la commission de contrôle compétente [[SEC:/]]")
        out.append("Donnez-moi les offres sous la forme « A : 152 000 DT ; B : 139 500 DT non conforme ; C : 160 000 DT » "
                   "(et l'estimation si vous l'avez) : je prépare le tableau de comparaison.")
        return out
    conf = sorted([o for o in offres if o["conforme"]], key=lambda o: o["prix"])
    ref = estimation or (sum(o["prix"] for o in conf) / len(conf) if conf else None)
    lignes = ["- Offre | Montant | Conformité déclarée | Écart / référence | Rang (prix)"]
    for o in sorted(offres, key=lambda o: o["prix"]):
        rang = str(conf.index(o) + 1) if o in conf else "—"
        ec = f"{(o['prix'] - ref) / ref * 100:+.1f} %".replace(".", ",") if ref else "—"
        lignes.append(f"- {o['nom']} | {fmt_dt(o['prix'])} | {'conforme' if o['conforme'] else 'non conforme'} | {ec} | {rang}")
    out.append("[[SEC:grille]]Comparaison des offres\n" + "\n".join(lignes) + " [[SEC:/]]")
    notes = [f"- Référence de comparaison : {'estimation de l' + chr(39) + 'administration' if estimation else 'moyenne des offres conformes'} ({fmt_dt(ref)})"] if ref else []
    for o in conf:
        if ref and o["prix"] < ref * 0.8:
            notes.append(f"- {o['nom']} est {fmt_n((1 - o['prix'] / ref) * 100)} % sous la référence : offre potentiellement "
                         "anormalement basse, à signaler à la commission (demande de justification écrite)")
    if estimation and conf and conf[0]["prix"] > estimation * 1.1:
        notes.append("- L'offre conforme la moins chère dépasse l'estimation de plus de 10 % : vérifier le crédit disponible ou revoir le besoin")
    if notes:
        out.append("[[SEC:conseils]]Points à signaler à la commission\n" + "\n".join(notes) + " [[SEC:/]]")
    if conf:
        w = conf[0]
        out.append(f"[[SEC:verdict]]Classement indicatif sur le prix : l'offre {w['nom']} est la moins-disante parmi les offres déclarées "
                   f"conformes ({fmt_dt(w['prix'])}). [[SEC:/]]")
    else:
        out.append("[[SEC:verdict]]Aucune offre déclarée conforme : la commission apprécie si la procédure doit être déclarée infructueuse. [[SEC:/]]")
    out.append("[[SEC:conseil]]Projet à valider : la proposition d'attribution revient à la commission d'évaluation (ou à la commission "
               "d'achats spécifique), puis à la commission de contrôle compétente ; Nejah ne propose ni ne prononce d'attribution. [[SEC:/]]")
    return out
