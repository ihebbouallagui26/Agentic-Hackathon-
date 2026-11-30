"""Détection de la langue parmi les 8 langues, y compris tunisien / algérien / libyen (BF1).

Méthode déterministe (même entrée → même résultat, BNF13), sans appel réseau :
1. écriture (arabe ou latine) ;
2. marqueurs dialectaux pondérés (mots propres à chaque dialecte) ;
3. pour l'écriture latine : arabizi (chiffres-lettres) contre mots outils fr/en/de/tr
   et lettres propres (ğ ı ş → turc ; ß ä → allemand).
En cas d'égalité entre dialectes maghrébins, le tunisien l'emporte (langue prioritaire, AFI).
Le moteur d'IA peut être consulté si la confiance est faible (voir agent/nlu.py).
"""
from __future__ import annotations

import re
from dataclasses import dataclass

from app.lang.arabizi import digit_letter_hits
from app.lang.text import is_arabic_script, norm_arabic

# Marqueurs en lettres arabes (forme normalisée : ة→ه, أ→ا, ى→ي)
AR_MARKERS = {
    "tn": {"نحب": 3, "برشا": 3, "برشه": 3, "شنوه": 3, "شنيه": 3, "فما": 2, "فماش": 3, "باش": 1.5,
           "توه": 2, "ياسر": 2, "كيفاش": 1.5, "قداش": 3, "بقداش": 3, "وقتاش": 3, "متاع": 1.5, "نجم": 2,
           "عندي": 1, "حاجتي": 2, "لازمني": 3, "تو": 1, "زاده": 2, "برك": 1.5, "علاش": 1, "اشنوه": 3,
           "نلوج": 3, "باهي": 1, "ورقه": 1, "كان": 0.5, "منين": 1, "يعيشك": 3, "عسلامه": 3, "بالله": 1},
    "dz": {"راني": 3, "بغيت": 3, "واش": 2.5, "بزاف": 3, "كاين": 2.5, "شحال": 3, "دروك": 3, "تاع": 2,
           "ديال": 1.5, "نتاع": 2.5, "حاب": 1, "كيراك": 3, "واحد": 0.3, "مليح": 2, "نسقسي": 3, "كيفاه": 1,
           "صحا": 2, "خويا": 1, "نحوس": 3, "غادي": 1},
    "ly": {"نبي": 3, "نبو": 2, "شني": 3, "شنو": 2, "هلبا": 3, "توا": 2.5, "قداه": 3, "امتاع": 2.5,
           "زعما": 1.5, "عليش": 2, "وين": 0.5, "باهي": 1, "داير": 1, "تبي": 2.5, "غادي": 1, "هكي": 2.5,
           "كيف": 0.3, "مازال": 0.3, "يبي": 3, "مصرف": 2, "المصرف": 2, "نبدا": 1},
    "ar": {"اريد": 3, "هل": 2, "ما": 0.5, "ماهي": 2, "هي": 0.5, "التي": 2.5, "الذي": 2.5, "لدي": 3,
           "ابحث": 2.5, "اود": 3, "يمكنني": 3, "كيف": 1, "ماذا": 2.5, "لماذا": 2.5, "متي": 1.5, "اين": 1.5,
           "هذه": 1.5, "هذا": 1, "ذلك": 2, "سوف": 2.5, "ليس": 2, "يجب": 2, "الوثائق": 1, "المطلوبه": 1.5,
           "قطعه": 0.5, "ارض": 0.3, "صناعيه": 0.5, "تكلفه": 1, "الحصول": 1.5, "علي": 0.3, "اقتناء": 1},
}
# Marqueurs en lettres latines (arabizi et langues européennes)
LAT_MARKERS = {
    "tn": {"n7eb": 3, "nheb": 3, "n7ib": 3, "3andi": 2, "andi": 1, "chnowa": 3, "chnoua": 3, "chneya": 3,
           "chnia": 3, "barcha": 3, "barsha": 3, "fama": 2, "famma": 2, "fammech": 3, "9adech": 3,
           "9addech": 3, "b9adech": 3, "kifech": 2, "wa9tech": 3, "mta3": 2, "mte3": 2, "bech": 1.5,
           "ya3tik": 3, "yaatik": 3, "lazemni": 3, "nlawej": 3, "nlawjou": 3, "tawa": 1, "taw": 1.5,
           "zeda": 2, "brabi": 2, "behi": 1.5, "ena": 1, "9rib": 0.5, "rkhis": 0.5, "wra9": 2, "wra9a": 2, "t7eb": 2, "ta3tini": 2, "ya3tini": 2, "y7eb": 2,
           "nest7a9": 2.5, "7aja": 1, "3aslema": 3, "aslema": 3, "asslema": 3, "3asslema": 3, "labes": 2, "lebes": 2, "ahla": 1.5, "y3aychek": 3, "yaychek": 3, "inti": 1, "9at3a": 2, "mel": 0.5, "nejem": 2, "najem": 2,
           "chhal": 2, "yetkalef": 1, "ykalef": 1, "ar5es": 1.5, "arkhes": 1.5, "dakhel": 1, "nechri": 1.5, "nchri": 1.5,
           "tnasa7ni": 2.5, "tnasahni": 2.5, "a7sen": 1.5, "ahsen": 1, "blasa": 1.5, "flous": 1, "mosna3": 1.5, "5obz": 1.5},
    "dz": {"rani": 3, "bghit": 3, "wesh": 2.5, "wech": 2.5, "kayen": 2.5, "kayn": 2.5, "bezzaf": 3,
           "bzaf": 3, "chhal": 2, "dork": 3, "drk": 2.5, "ta3": 2, "dyal": 1.5, "ntaa": 2, "nta3": 2,
           "kifach": 2, "mlih": 2, "khouya": 1, "nhawes": 3, "n7aws": 3, "sahit": 1, "rak": 1.5, "bach": 2, "t7ab": 1.5,
           "lwar9a": 1.5, "lwra9": 1, "te3tini": 1.5, "banka": 1, "lpor": 1.5, "la": 0.3, "kima": 1.5, "machi": 1.5},
    "ly": {"nabi": 3, "nebi": 3, "nbi": 2.5, "shni": 3, "shnu": 2, "chni": 2.5, "halba": 3, "gadeh": 3,
           "kadeh": 2, "imta3": 2.5, "wain": 1.5, "tabi": 2.5, "hkey": 2, "hakki": 2, "zay": 1, "yibi": 3, "masraf": 2, "hni": 1.5, "nidawer": 2},
    "fr": {"je": 2, "le": 1, "la": 1, "les": 1.5, "un": 1, "une": 1.5, "des": 1.5, "pour": 2, "de": 0.7,
           "est": 1.5, "veux": 2, "voudrais": 3, "cherche": 2.5, "près": 2, "pres": 1, "prix": 2, "dans": 2,
           "quel": 2, "quelle": 2, "quels": 2, "quelles": 2, "comment": 2.5, "avec": 2, "mon": 1.5, "ma": 1,
           "du": 1.5, "au": 1, "terrain": 1, "moins": 1.5, "cher": 1.5, "combien": 2.5, "demande": 1,
           "banque": 2, "prêt": 2, "pret": 1, "papier": 1.5, "zone": 0.3, "bonjour": 3, "merci": 2.5,
           "où": 2, "qui": 1.5, "que": 1, "est-ce": 3, "il": 1, "faut": 2, "quoi": 2, "suis": 2, "j'ai": 2.5,
           "usine": 2, "proche": 2, "disponible": 2, "acheter": 2.5},
    "en": {"the": 2, "i": 1.5, "a": 0.5, "want": 2.5, "need": 2, "near": 2.5, "price": 2, "land": 2,
           "plot": 2.5, "with": 2, "for": 1.5, "is": 1.5, "what": 2, "which": 2, "how": 2, "much": 2,
           "cheapest": 3, "available": 2.5, "my": 1.5, "to": 1, "in": 0.7, "of": 1, "hello": 2.5, "hi": 1.5,
           "where": 2, "do": 1, "does": 2, "can": 1.5, "buy": 2.5, "bank": 1, "loan": 2.5, "looking": 2.5,
           "factory": 2.5, "region": 0.5, "best": 1.5, "incentives": 2.5, "thanks": 2.5, "industrial": 1},
    "de": {"ich": 3, "ein": 2, "eine": 2, "einen": 2.5, "der": 1.5, "die": 1.5, "das": 1.5, "und": 2,
           "möchte": 3, "mochte": 2, "grundstück": 3, "grundstuck": 3, "nähe": 3, "nahe": 1.5, "mit": 2,
           "für": 2.5, "fur": 1, "ist": 2, "wie": 2, "viel": 2, "kostet": 3, "hafen": 3, "suche": 3,
           "brauche": 3, "nicht": 2.5, "guten": 2, "tag": 1, "danke": 3, "wo": 1.5, "welche": 2.5,
           "günstigste": 3, "gunstigste": 3, "bank": 0.5, "kredit": 1.5, "fabrik": 2.5, "auf": 1.5, "zu": 1.5},
    "tr": {"bir": 2.5, "ve": 2, "ben": 1.5, "için": 3, "icin": 2, "arsa": 3, "yakın": 3, "yakin": 2,
           "liman": 3, "istiyorum": 3, "mı": 2.5, "mi": 1, "ne": 1, "nasıl": 3, "nasil": 2, "kaç": 3,
           "fiyat": 3, "fiyatı": 3, "en": 0.3, "ucuz": 3, "bana": 2.5, "var": 1.5, "nerede": 3, "merhaba": 3,
           "teşekkürler": 3, "sanayi": 2.5, "bölgesi": 3, "fabrika": 2, "kredi": 1.5, "banka": 1.5,
           "metrekare": 3, "arıyorum": 3, "lazım": 3, "gerekli": 3, "belge": 2.5, "belgeler": 3},
}
_TR_CHARS = re.compile(r"[ğışĞİŞ]")
_DE_CHARS = re.compile(r"[ßäÄ]")
_FR_CHARS = re.compile(r"[éèêàùçœ]")


@dataclass
class LangResult:
    lang: str          # tn fr en ar dz ly de tr
    script: str        # arab | latn
    confidence: float  # 0..1
    scores: dict


def _tokens(text: str) -> list[str]:
    return re.findall(r"[\w'’²]+", text.lower())


def detect(text: str, previous: str | None = None) -> LangResult:
    t = text.strip()
    if not t:
        return LangResult(previous or "fr", "latn", 0.0, {})
    if is_arabic_script(t):
        toks = [norm_arabic(x) for x in _tokens(t)]
        scores = {k: 0.0 for k in AR_MARKERS}
        for tok in toks:
            for lang, marks in AR_MARKERS.items():
                variants = {tok, tok[1:] if tok[:1] in "وفبل" and len(tok) > 3 else tok}
                scores[lang] += max((marks.get(v, 0) for v in variants), default=0)
        best = max(scores, key=lambda k: (scores[k], k == "tn"))
        if scores[best] == 0:
            # Aucun marqueur : arabe standard par défaut, sauf si la conversation était en dialecte
            best = previous if previous in ("tn", "dz", "ly", "ar") else "ar"
            return LangResult(best, "arab", 0.4, scores)
        # Égalité tn/dz/ly : le tunisien est prioritaire
        top = sorted(scores.values(), reverse=True)
        margin = top[0] - top[1]
        conf = min(1.0, 0.55 + 0.15 * top[0] + 0.1 * margin)
        if best in ("dz", "ly") and scores["tn"] == scores[best]:
            best = "tn"
        return LangResult(best, "arab", conf, scores)

    toks = _tokens(t)
    scores = {k: 0.0 for k in LAT_MARKERS}
    for tok in toks:
        for lang, marks in LAT_MARKERS.items():
            scores[lang] += marks.get(tok, 0)
    digit_hits = digit_letter_hits(t)
    # L'arabizi à chiffres indique un dialecte maghrébin, sans dire lequel : bonus égal,
    # puis les marqueurs propres départagent (égalité -> tunisien).
    for d in ("tn", "dz", "ly"):
        scores[d] += 2.0 * digit_hits
    if _TR_CHARS.search(t):
        scores["tr"] += 4
    if _DE_CHARS.search(t):
        scores["de"] += 3
    if _FR_CHARS.search(t):
        scores["fr"] += 1.5
    # Un message en arabizi contient souvent du français (code-switching) :
    # si des marqueurs maghrébins sont présents, ils priment sur les mots français.
    maghreb = max(scores["tn"], scores["dz"], scores["ly"])
    if maghreb >= 2.5:
        scores["fr"] *= 0.4
    best = max(scores, key=lambda k: (scores[k], k == "tn"))
    if scores[best] == 0:
        best = previous if previous else "fr"
        return LangResult(best, "latn", 0.3, scores)
    # Dalila sert d'abord des Tunisiens : à un marqueur près, le tunisien l'emporte
    if best in ("dz", "ly") and scores["tn"] >= scores[best] - 1.0:
        best = "tn"
    top = sorted(scores.values(), reverse=True)
    conf = min(1.0, 0.5 + 0.1 * top[0] + 0.1 * (top[0] - top[1]))
    # Message très court et ambigu (« ok », « 5000 ») : on garde la langue de la conversation
    if previous and len(toks) <= 2 and top[0] < 2.5:
        return LangResult(previous, "latn" if previous not in ("ar",) else "arab", 0.5, scores)
    return LangResult(best, "latn", conf, scores)
