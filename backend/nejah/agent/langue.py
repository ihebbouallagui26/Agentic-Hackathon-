"""Langues de Nejah : exactement celles de Dalila, avec ses outils.

- Détection : le détecteur de Dalila (8 langues, 2 écritures) : tunisien, algérien, libyen en lettres arabes ou
  en arabizi, arabe standard, français, anglais, allemand, turc. Un message court sans indice garde la langue
  de la conversation (même règle que Dalila).
- Façon de parler : pour chaque dialecte, la consigne donne au modèle des phrases écrites pour Dalila dans ce
  dialecte et cette écriture (même registre, mêmes mots), plus le vocabulaire des marchés publics tel qu'on le
  dit en Tunisie (souvent des mots français : « el marché », « kras echourout », « el khtaya »…).
"""
from __future__ import annotations

import re

LANGUES = ("tn", "dz", "ly", "ar", "fr", "en", "de", "tr")
DIALECTES = ("tn", "dz", "ly")
NOMS = {"tn": "dialecte tunisien (derja)", "dz": "dialecte algérien (darja)", "ly": "dialecte libyen",
        "ar": "arabe standard", "fr": "français", "en": "anglais", "de": "allemand", "tr": "turc"}
REPONDS = {"ar": "Réponds en arabe standard.", "fr": "Réponds en français.", "en": "Respond in English.",
           "de": "Antworte auf Deutsch (Sie-Form, Verwaltungston).", "tr": "Türkçe cevap ver (resmî ve nazik)."}

# Vocabulaire des marchés publics tel qu'on le dit en Tunisie : lettres arabes | arabizi et mots français courants.
# Sert à COMPRENDRE l'utilisateur et à lui répondre avec ses mots (les termes officiels restent exacts).
GLOSSAIRE_TN = [
    ("marché public", "الصفقة، الصفقات العمومية", "el marché, el safqa"),
    ("appel d'offres", "طلب العروض", "appel d'offres, el appel d'offre"),
    ("consultation / procédure simplifiée", "الاستشارة، الإجراءات المبسطة", "consultation, procédure simplifiée"),
    ("cahier des charges", "كرّاس الشروط", "kras echourout, cahier des charges, el CCAP / el CCTP"),
    ("offre / soumission", "العرض، العروض", "el offre, el 3ourodh, soumission"),
    ("soumissionnaire / titulaire", "المترشّح، صاحب الصفقة", "el soumissionnaire, el titulaire, mol el marché"),
    ("fournisseur / entrepreneur", "المزوّد، المقاول", "el fournisseur, el entrepreneur, el moqawel"),
    ("pénalités de retard", "خطايا التأخير", "el khtaya, khtayet el ta2khir, les pénalités"),
    ("délai / retard", "الأجل، التأخير", "el délai, el ajal, el ta2khir, m2a5er"),
    ("avance", "التسبقة", "el tasbi9a, l'avance"),
    ("caution / garantie", "الضمان، الكفالة", "el caution, el dhamen"),
    ("ordre de service", "إذن بالشروع، إذن إداري", "l'ordre de service, OS"),
    ("arrêt / reprise des travaux", "إيقاف / استئناف الأشغال", "arrêt, reprise, w9ouf el chantier"),
    ("avenant", "ملحق", "avenant, mol7a9"),
    ("décompte / paiement", "الكشف، الخلاص", "el décompte, el 5las, el paiement"),
    ("réception provisoire / définitive", "الاستلام الوقتي / النهائي", "réception provisoire / définitive, el istilam"),
    ("procès-verbal", "المحضر", "el PV, el ma7dhar"),
    ("commission", "اللجنة", "el commission, el lajna"),
    ("commission de contrôle des marchés", "لجنة مراقبة الصفقات", "commission de contrôle, el CCM"),
    ("montant HT / TTC", "المبلغ دون اعتبار الأداءات / بكل الأداءات", "HT, TTC, el mablagh"),
    ("résiliation", "الفسخ", "résiliation, el fas5"),
    ("travaux / fournitures / services / études", "أشغال / تزويد / خدمات / دراسات", "travaux, fournitures, services, études"),
]
ARABIZI = "En arabizi : 3 = ع, 7 = ح, 9 = ق, 5 = خ, 2 = ء, 8 = غ, ch = ش, dh = ذ/ض."


def detecter(message: str, precedente: str | None = None, script_precedent: str | None = None) -> tuple[str | None, str]:
    """Renvoie (langue, écriture « arab » ou « latn ») ; message court sans indice : la langue de la conversation."""
    texte = (message or "").strip()
    script = "arab" if any("؀" <= c <= "ۿ" for c in texte) else "latn"
    if not texte:
        return precedente, script_precedent or script
    try:
        from app.lang.detect import detect      # détecteur de Dalila (même application)
        d = detect(texte, precedente)
        lang, confiance, script = (d.lang if d.lang in LANGUES else None), (d.confidence or 0.0), (d.script or script)
    except Exception:
        lang, confiance = None, 0.0
    if lang is None or (precedente and len(texte) < 12 and confiance < 0.5):
        return precedente or lang, script_precedent or script
    return lang, script


def _exemples_dalila(lang: str, script: str, n: int = 10) -> list[str]:
    """Phrases écrites pour Dalila dans ce dialecte et cette écriture : le registre que Nejah doit reprendre."""
    try:
        from app.lang.i18n import T, variant
    except Exception:
        return []
    v = variant(lang, script)
    out = []
    for entree in T.values():
        x = (entree.get(v) or "").strip()
        # phrases complètes seulement (pas de titres ni de morceaux), sans la présentation de Dalila elle-même
        if (x and "{" not in x and "[[" not in x and "Dalila" not in x and "دليلة" not in x and 30 <= len(x) <= 170
                and len(x.split()) >= 6 and x[0].isalpha() and x.rstrip()[-1] in ".?!؟:"):
            out.append(x)
        if len(out) >= n:
            break
    return out


def consigne(lang: str | None, script: str = "arab") -> str:
    """Rappel ajouté aux consignes pour CE message : langue et écriture de la réponse, et façon de parler."""
    if lang in DIALECTES:
        latin = script == "latn"
        ecr = ("en arabizi (lettres latines et chiffres 3, 7, 9…), exactement comme l'utilisateur" if latin
               else "en lettres arabes")
        lignes = [f"\n\nLANGUE DE CE MESSAGE : {NOMS[lang]}. Réponds dans ce dialecte {ecr}, "
                  "pas en arabe standard, poli et professionnel, comme un collègue qui parle à un responsable de l'AFI "
                  "(pas de « يا خويا » ni de familiarités).",
                  "Tu es Nejah, un HOMME : accorde au masculin quand tu parles de toi, présente-toi seulement comme Nejah, "
                  "jamais comme Dalila. Prends le même registre et les mêmes mots que ces phrases écrites pour ta collègue "
                  "Dalila dans ce dialecte (exemples de ton, pas de contenu) :"]
        lignes += [f"- {x}" for x in _exemples_dalila(lang, script)]
        lignes.append("Vocabulaire des marchés publics tel qu'on le dit en Tunisie (comprends ces mots, emploie-les ; "
                      "garde exacts les noms officiels, articles du décret n° 2014-1039, commissions et montants) :")
        lignes += [f"- {fr} : {ar} | {lat}" for fr, ar, lat in GLOSSAIRE_TN]
        if latin:
            lignes.append(ARABIZI)
            lignes.append("Pour la voix : juste avant [[SUGGESTIONS]], ajoute une ligne contenant exactement [[LECTURE]] suivie "
                          "de 2 ou 3 phrases qui disent l'essentiel de ta réponse dans le même dialecte mais EN LETTRES ARABES "
                          "(chiffres en chiffres). Ce bloc n'est pas affiché, il est seulement lu à voix haute.")
        lignes.append("Les lignes [[SUGGESTIONS]] sont aussi dans ce dialecte et cette écriture.")
        return "\n".join(lignes)
    if lang in REPONDS:
        extra = (" Si l'utilisateur emploie des mots tunisiens ou de l'arabizi, comprends-les avec ce vocabulaire : "
                 + " ; ".join(f"{lat} = {fr}" for fr, _, lat in GLOSSAIRE_TN[:12])) if lang in ("fr", "ar") else ""
        return f"\n\nLANGUE DE CE MESSAGE : {NOMS[lang]}. {REPONDS[lang]} Les lignes [[SUGGESTIONS]] aussi.{extra}"
    return ""
