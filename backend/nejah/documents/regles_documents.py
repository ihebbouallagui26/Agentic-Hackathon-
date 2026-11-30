"""Valeurs du décret n° 2014-1039 utilisées pour contrôler les documents et les offres (à confirmer par la cellule des marchés)."""

CAUTION_PROV = (0.005, 0.015)   # art. 57
CAUTION_DEF_MAX = 0.03          # art. 105
RETENUE_MAX = 0.10              # art. 110
PENALITES_MAX = 0.05            # art. 171
VALIDITE_MAX_J = 120            # art. 55

# Mentions qu'un cahier des charges doit contenir (art. 30 : contenu des cahiers des clauses administratives)
MENTIONS = [
    ("objet", r"\bobjet\b"),
    ("prix et mode de révision", r"\bprix\b"),
    ("délai d'exécution", r"délai d.exécution|délai d.execution|délai de livraison|délai de réalisation"),
    ("pénalités de retard", r"pénalit|penalit"),
    ("réception (provisoire / définitive)", r"réception|reception"),
    ("modalités de paiement", r"paiement|règlement|reglement"),
    ("cautionnement / garanties", r"caution|garantie"),
    ("résiliation", r"résiliation|resiliation"),
    ("règlement des litiges", r"litige|différend|differend|tribunal|contentieux"),
]


def fmt_dt(x: float | None) -> str:
    if x is None:
        return "?"
    x = round(float(x))
    return f"{x:,}".replace(",", " ") + " DT"


def fmt_n(x: float, d: int = 0) -> str:
    s = f"{x:,.{d}f}".replace(",", " ")
    return s.replace(".", ",") if d else s
