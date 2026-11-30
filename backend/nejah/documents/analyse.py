"""Contrôle d'un document de marché (cahier des charges, offre, PV, décompte) — cahier des charges UC2, BF06.

1. extraction du texte (PDF, Word .docx, texte) — rien n'est conservé sur le disque ;
2. repérage déterministe : type de document, montants, délais, cautions, pénalités, validité ;
3. contrôle par rapport au décret (plafonds, mentions obligatoires de l'art. 30), chaque point avec son article.
Aucun moteur d'IA n'est appelé : les documents de marché sont confidentiels (section XI).
"""
from __future__ import annotations

import io
import re
import zipfile

from nejah.documents import regles_documents as R
from nejah.documents.regles_documents import fmt_dt, fmt_n

MAX_BYTES = 6 * 1024 * 1024
TYPES = [
    ("Cahier des charges", r"cahier des (charges|clauses)|c\.?c\.?a\.?p|c\.?c\.?t\.?p|clauses administratives|clauses techniques"),
    ("Offre / soumission", r"\bsoumission\b|soumissionnaire|offre financière|bordereau des prix"),
    ("Procès-verbal", r"procès[- ]verbal|proces[- ]verbal|commission d.ouverture|commission d.évaluation"),
    ("Décompte / situation de travaux", r"décompte|decompte|situation (de|des) travaux|attachement"),
    ("Contrat / marché signé", r"\bentre les soussignés|il a été convenu|article premier"),
]


class DocumentError(ValueError):
    pass


def extraire_texte(data: bytes, filename: str) -> str:
    if len(data) > MAX_BYTES:
        raise DocumentError("Fichier trop lourd (6 Mo au plus).")
    name = (filename or "").lower()
    if data[:5] == b"%PDF-":
        from pypdf import PdfReader
        try:
            reader = PdfReader(io.BytesIO(data))
            text = "\n".join((p.extract_text() or "") for p in reader.pages[:40])
        except Exception as e:  # PDF abîmé ou chiffré
            raise DocumentError("PDF illisible.") from e
        if len(text.strip()) < 40:
            raise DocumentError("Ce PDF ne contient pas de texte (document scanné) : envoyez une version texte.")
        return text
    if data[:2] == b"PK" and name.endswith(".docx"):
        try:
            xml = zipfile.ZipFile(io.BytesIO(data)).read("word/document.xml").decode("utf-8", "ignore")
        except Exception as e:
            raise DocumentError("Fichier Word illisible.") from e
        xml = re.sub(r"</w:p>", "\n", xml)
        return re.sub(r"<[^>]+>", "", xml)
    if name.endswith((".txt", ".md", ".csv")):
        return data.decode("utf-8", "ignore")
    raise DocumentError("Format non pris en charge : PDF, Word (.docx) ou texte.")


def _num(s: str) -> float:
    s = s.replace(" ", " ").replace("\xa0", " ").strip()
    s = re.sub(r"(?<=\d)[ .](?=\d{3}\b)", "", s)
    return float(s.replace(",", "."))


def _pct_near(text: str, pattern: str) -> float | None:
    m = re.search("(?:" + pattern + r")[^%\n]{0,90}?(\d{1,2}(?:[.,]\d{1,2})?)\s*%", text, re.I)
    return _num(m.group(1)) / 100 if m else None


def analyser(text: str, filename: str = "") -> tuple[list[str], dict]:
    t = re.sub(r"[ \t]+", " ", text)
    t = re.sub(r"\n(?=[a-zà-ÿ0-9])", " ", t)          # recolle les lignes coupées par la mise en page du PDF
    low = t.lower()
    kind = next((k for k, p in TYPES if re.search(p, low)), "Document")
    objet = re.search(r"objet\s*(?:du marché|de la consultation|de l.appel d.offres)?\s*[:\-–]\s*(.{8,160})", t, re.I)
    montants = [_num(m.group(1)) for m in re.finditer(r"(\d{1,3}(?:[ . \xa0]\d{3})+(?:,\d+)?|\d{4,9}(?:,\d+)?)\s*(?:dt|dinars?|tnd)\b", t, re.I)]
    estim = re.search(r"(?:montant|coût|cout|estimation)[^\n]{0,40}?(\d{1,3}(?:[ . \xa0]\d{3})+|\d{4,9})\s*(?:dt|dinars?|tnd)", t, re.I)
    montant = _num(estim.group(1)) if estim else (max(montants) if montants else None)
    delai = re.search(r"délai (?:d.exécution|de livraison|de réalisation)[^\n]{0,40}?(\d{1,4})\s*(jours?|mois|semaines?)", t, re.I)
    validite = re.search(r"(?:validité|valables?)[^\n]{0,60}?(\d{2,3})\s*jours", t, re.I)
    publication = re.search(r"(?:date limite|dernier délai)[^\n]{0,80}?(\d{1,2}[/.-]\d{1,2}[/.-]\d{2,4})", t, re.I)
    cp = _pct_near(t, r"caution(?:nement)? provisoire|garantie provisoire")
    cd = _pct_near(t, r"caution(?:nement)? définitive|cautionnement definitif|caution definitive|garantie définitive")
    rg = _pct_near(t, r"retenue de garantie")
    pen_max = _pct_near(t, r"(?:plafond|ne (?:peut|peuvent|saurait) (?:pas )?(?:dépasser|excéder)|limité)[^\n]{0,40}")
    pen_rate = re.search(r"pénalit[ée]s?[^\n]{0,120}?(\d+(?:[.,]\d+)?)\s*(‰|pour mille|/1000|%)\s*(?:du montant)?[^\n]{0,30}?par jour", t, re.I)

    fiche = [f"- Type : {kind}"]
    if objet:
        fiche.append(f"- Objet : {objet.group(1).strip().rstrip('.')}")
    if montant:
        fiche.append(f"- Montant : {fmt_dt(montant)}")
    if delai:
        fiche.append(f"- Délai d'exécution : {delai.group(1)} {delai.group(2)}")
    if cp is not None:
        fiche.append(f"- Caution provisoire : {fmt_n(cp * 100, 1)} %")
    if cd is not None:
        fiche.append(f"- Caution définitive : {fmt_n(cd * 100, 1)} %")
    if rg is not None:
        fiche.append(f"- Retenue de garantie : {fmt_n(rg * 100, 1)} %")
    if pen_rate:
        fiche.append(f"- Pénalités de retard : {pen_rate.group(1)} {pen_rate.group(2)} par jour")
    if validite:
        fiche.append(f"- Validité des offres : {validite.group(1)} jours")
    if publication:
        fiche.append(f"- Date limite : {publication.group(1)}")

    alertes, ok = [], []
    if cp is not None:
        (ok if R.CAUTION_PROV[0] <= cp <= R.CAUTION_PROV[1] else alertes).append(
            f"- Caution provisoire de {fmt_n(cp * 100, 1)} % : la règle est de 0,5 % à 1,5 % du montant estimé (art. 57)")
    if cd is not None:
        (ok if cd <= R.CAUTION_DEF_MAX else alertes).append(
            f"- Caution définitive de {fmt_n(cd * 100, 1)} % : 3 % au plus sans délai de garantie (art. 105)")
    if rg is not None:
        (ok if rg <= R.RETENUE_MAX else alertes).append(f"- Retenue de garantie de {fmt_n(rg * 100, 1)} % : 10 % au plus (art. 110)")
    if cd is not None and rg is not None and cd + rg > 0.15:
        alertes.append("- Caution définitive + retenue de garantie dépassent 15 % du montant (art. 110)")
    if pen_max is not None and re.search(r"pénalit", low):
        (ok if pen_max <= R.PENALITES_MAX else alertes).append(
            f"- Plafond des pénalités de {fmt_n(pen_max * 100, 1)} % : 5 % au plus, sauf clause dérogatoire justifiée (art. 171)")
    if validite:
        (ok if int(validite.group(1)) <= R.VALIDITE_MAX_J else alertes).append(
            f"- Validité des offres de {validite.group(1)} jours : 120 jours au plus (art. 55)")
    manquantes = []
    if kind == "Cahier des charges":
        manquantes = [name for name, p in R.MENTIONS if not re.search(p, low)]
        for name in manquantes:
            alertes.append(f"- Mention absente : {name} (contenu des clauses administratives, art. 30)")
        for phrase in re.split(r"(?<=[.;,\n])\s*", low):
            mq = re.search(r"\b(hp|dell|lenovo|asus|acer|apple|cisco|microsoft|intel|samsung|canon|epson)\b", phrase)
            if mq and not re.search(r"(?:ou |or )(?:équivalent|equivalent)", phrase):
                alertes.append(f"- La marque « {mq.group(1).upper()} » est imposée sans « ou équivalent » : "
                               "risque d'atteinte à l'égalité des candidats, décrire plutôt les performances attendues")
                break

    out = [f"J'ai lu le document « {filename or 'envoyé'} » ({len(t.split())} mots)."]
    out.append("[[SEC:kpi]]Fiche du document\n" + "\n".join(fiche) + " [[SEC:/]]")
    if alertes:
        out.append("[[SEC:conseils]]Points à corriger\n" + "\n".join(alertes) + " [[SEC:/]]")
    if ok:
        out.append("[[SEC:conseils]]Conforme au décret\n" + "\n".join(ok) + " [[SEC:/]]")
    verdict = (f"{len(alertes)} point(s) à corriger avant publication ou signature." if alertes
               else "Aucune anomalie détectée sur les clauses contrôlées.")
    out.append("[[SEC:verdict]]" + verdict + " [[SEC:/]]")
    out.append("[[SEC:conseil]]Projet de contrôle à valider : il prépare, sans la remplacer, la relecture par la cellule des marchés. "
               "Contrôle par règles uniquement (aucun moteur d'IA) ; le document n'est pas conservé. [[SEC:/]]")
    return out, {"type": kind, "montant": montant, "alertes": len(alertes), "manquantes": manquantes}
