"""Projet du client → type de bâtiment de la maquette 3D (usine, entrepôt, atelier, bureaux).

Avant de proposer des lots, Dalila demande « A7kili 3la projet mte3ek » : un dépôt logistique ne se présente
pas avec une usine. Le type vient, dans l'ordre :
1. du secteur reconnu par l'ontologie (« mosna3 mta3 5obz » → agroalimentaire → usine) ;
2. de mots du projet (« dépôt », « stockage » → entrepôt ; « bureaux », « informatique » → bureaux…) ;
3. du bouton choisi par le client.
Le type est gardé dans la conversation et, pour un client connecté, dans son profil (mémoire).
"""
from __future__ import annotations

import re

TYPES = ("usine", "entrepot", "atelier", "bureaux")

# Secteurs de l'ontologie → bâtiment adapté
SECTEUR_TYPE = {
    "agroalimentaire": "usine", "huile_olive": "usine", "peche": "usine", "textile": "usine", "cuir_chaussure": "usine",
    "mecanique": "usine", "electrique": "usine", "chimie": "usine", "materiaux_construction": "usine",
    "pharmaceutique": "usine", "recyclage": "usine", "energie": "usine",
    "logistique": "entrepot", "agriculture": "entrepot",
    "bois_meuble": "atelier", "artisanat": "atelier",
}

_MOTS = [
    ("entrepot", r"entrep[oô]t|d[ée]p[oô]t|stock|logisti|warehouse|storage|distribution|frigorifique|chambre froide|hangar|"
                 r"مخزن|مستودع|تخزين|depot|dépôt|ma5zen|makhzen|lager|depo\b"),
    ("bureaux", r"bureau|informati|logiciel|call.?cent|centre d.appel|services?\b|conseil|start.?up|si[eè]ge|office|software|"
                # développement web / logiciel, y compris avec des fautes (« develpment », « developpememnt », « dévloppement »)
                r"d[ée]v[eé]?l+o?p+e*m+e*n*t|develop|\bdev\b|\bweb\b|site (web|internet)|appli(cation)?s? (web|mobile)|"
                r"digital|num[ée]rique|\bit\b|saas|agence (web|digitale|de com)|marketing|graphis|design|"
                r"مكتب|مكاتب|إعلامية|برمجيات|تطوير|biro|büro|ofis|yazılım"),
    ("atelier", r"atelier|artisan|menuiser|r[ée]paration|garage|couture|petite (unit|production)|workshop|ورشة|حرف|werkstatt|atölye"),
    ("usine", r"usine|fabri|production|transformation|unit[ée] industrielle|factory|plant|manufactur|"
              r"مصنع|معمل|mosna3|masna3|fabrik|fabrika"),
]

LIBELLES = {
    "usine": {"fr": "Usine / production", "en": "Factory / production", "ar": "مصنع / إنتاج", "tn_l": "Mosna3 / production",
              "tn": "مصنع / إنتاج", "de": "Fabrik / Produktion", "tr": "Fabrika / üretim"},
    "entrepot": {"fr": "Entrepôt / logistique", "en": "Warehouse / logistics", "ar": "مستودع / لوجستيك", "tn_l": "Dépôt / logistique",
                 "tn": "مخزن / لوجستيك", "de": "Lager / Logistik", "tr": "Depo / lojistik"},
    "atelier": {"fr": "Atelier / artisanat", "en": "Workshop / crafts", "ar": "ورشة / حرف", "tn_l": "Atelier / artisanat",
                "tn": "ورشة / صنعة", "de": "Werkstatt / Handwerk", "tr": "Atölye / zanaat"},
    "bureaux": {"fr": "Bureaux / services", "en": "Offices / services", "ar": "مكاتب / خدمات", "tn_l": "Bureaux / services",
                "tn": "مكاتب / خدمات", "de": "Büros / Dienstleistungen", "tr": "Ofis / hizmet"},
}


def libelle(t: str, v: str) -> str:
    lab = LIBELLES.get(t, {})
    for c in (v, {"dz_l": "tn_l", "ly_l": "tn_l", "dz": "tn", "ly": "tn"}.get(v, ""), "fr"):
        if c in lab:
            return lab[c]
    return t


def detecter(text: str, sectors: list[str] | None = None) -> tuple[str | None, str | None]:
    """→ (type de bâtiment, secteur) ; (None, None) si le message ne dit rien du projet."""
    for s in sectors or []:
        if s in SECTEUR_TYPE:
            return SECTEUR_TYPE[s], s
    low = (text or "").lower()
    for t, pat in _MOTS:
        if re.search(pat, low):
            return t, None
    return None, None


# Le client parle de SON projet (et ne pose pas une question générale) : « mon projet est… », « bech na3mel… »
PARLE_PROJET = re.compile(
    r"\b(mon|notre|ma) (projet|activit[ée]|entreprise|soci[ée]t[ée]|boite|boîte|start.?up|usine|atelier)|\bprojet\b|"
    r"je (vais|veux|voudrais|compte) (cr[ée]er|lancer|ouvrir|monter|installer|faire)|j.ai une? (boite|boîte|entreprise|soci[ée]t[ée])|"
    r"bech na3mel|n7eb na3mel|nheb na3mel|machrou3|mashroo3|my (project|business|company|startup)|"
    r"مشروع|نشاطي|شركتي|projem|mein (projekt|unternehmen)", re.I)


def connu(state: dict) -> bool:
    return (state.get("project") or {}).get("type") in TYPES
