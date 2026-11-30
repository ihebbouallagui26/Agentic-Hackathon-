"""Détection des contenus confidentiels : ils ne doivent jamais partir vers un moteur externe.

La détection est volontairement large : en cas de doute, la conversation reste sur le moteur local.
Une conversation devenue confidentielle le reste jusqu'à sa fin.
"""
import re

MARQUEURS = [
    # Français
    "offre financière", "offres financières", "prix proposé", "prix unitaire proposé", "montant de l'offre",
    "montant des offres", "soumissionnaire", "soumissionnaires", "rapport d'évaluation", "classement des offres",
    "pli", "plis", "offre la moins disante", "moins-disant", "moins disant", "proposition financière", "confidentiel",
    # Arabe
    "العرض المالي", "العروض المالية", "تقرير التقييم", "تقرير الفرز", "المشاركين", "ترتيب العروض", "سري",
    # Arabizi / tunisien courant
    "offre mta3", "el offre", "les offres mta3",
]

# Identifiants personnels : CIN (8 chiffres), téléphone tunisien, identifiant RNE / matricule fiscal
MOTIFS = [
    re.compile(r"\b\d{8}\b"),
    re.compile(r"(?:\+216[\s.-]?)?\b[2-9]\d[\s.-]?\d{3}[\s.-]?\d{3}\b"),
    re.compile(r"\b\d{7}[A-Z]\b", re.IGNORECASE),
]


def est_confidentiel(texte: str) -> bool:
    t = texte.lower()
    if any(re.search(rf"(?<!\w){re.escape(m)}(?!\w)", t) for m in MARQUEURS):
        return True
    return any(m.search(texte) for m in MOTIFS)
