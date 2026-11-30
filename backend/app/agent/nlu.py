"""Compréhension d'une question : langue, concepts, critères chiffrés (étape 3 du processus).

Le message est ramené à une forme que les modules de Dalila comprennent : concepts de
l'ontologie + critères (superficie, budget, distance, emplois). Les règles sont
déterministes ; le moteur d'IA n'intervient que si elles ne trouvent rien d'exploitable, et
seulement pour réécrire la question en français (pivot), jamais pour produire un fait.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from functools import lru_cache

from app.config import settings
from app.core.security import anonymize
from app.engines.llm import llm
from app.lang.detect import LangResult, detect
from app.lang.text import to_ascii_digits
from app.semantic.linker import LinkResult, Mention, link

_NUM = r"(?<![\w])(\d{1,3}(?:[ .,  ]\d{3})+(?![\d])|\d+(?:[.,]\d+)?)"
_MULT = {"k": 1e3, "mille": 1e3, "milles": 1e3, "alf": 1e3, "alef": 1e3, "alaf": 1e3, "aleff": 1e3, "ألف": 1e3,
         "آلاف": 1e3, "الاف": 1e3, "الف": 1e3, "tausend": 1e3, "bin": 1e3, "thousand": 1e3,
         "million": 1e6, "millions": 1e6, "milyoun": 1e6, "malyoun": 1e6, "مليون": 1e6, "milyon": 1e6, "millionen": 1e6}
_SURF_UNIT = (r"(?:m2|m²|m\s?2|mètres?\s?carr[ée]s?|metres?\s?carres?|square\s?met(?:er|re)s?|sqm|qm|quadratmeter|"
              r"metrekare|mètres?|metres?|mtar|mitre|metro|متر\s?مربع|مترمربع|متر|م2|م²|m\b)")
_HA_UNIT = r"(?:ha\b|hectares?|هكتار(?:ات)?|hektar)"
_MONEY_UNIT = r"(?:dt\b|tnd|dinars?|دينار|د\.?ت|md\b|mdt)"
_PER_M2 = r"(?:\s?/\s?m2|\s?/\s?m²|\s?(?:le|par|per|pro|lel|للمتر|المتر|al)\s?(?:m2|m²|mètre|metre|metro|متر|square|quadratmeter|metrekare))"
_KM_UNIT = r"(?:km|kilomètres?|kilometers?|kilometres?|كلم|كم|kilometer)"
_JOBS_UNIT = (r"(?:emplois?|postes?|employés?|salariés?|jobs?|employees|workers|عامل|عمال|مواطن شغل|arbeitsplätze|"
              r"mitarbeiter|çalışan|kişi|istihdam|5adem|khaddem|3amel|ouvriers?)")
_MAX = (r"(?:moins de|maximum|max|pas plus de|jusqu'?à|au plus|under|less than|below|at most|up to|أقل من|اقل من|لا يتجاوز|"
        r"ma tfoutech|a9al men|a9al min|weniger als|höchstens|bis zu|unter|den az|en fazla|altında|maximal)")
_MIN = (r"(?:plus de|au moins|minimum|min|over|more than|at least|above|أكثر من|اكثر من|على الأقل|akther men|ktar men|"
        r"akthar min|mehr als|mindestens|über|den fazla|en az|üzerinde)")
_RANGE = re.compile(r"(?:entre|between|من|men|min|zwischen|de)?\s*" + _NUM
                    + r"\s*(?:k\b)?(?:\s+(?:et|and|à|a|l|to|bis|ile|و)\s+|\s*-\s*|\s*(?:إلى|الى)\s*)"
                    + _NUM + r"\s*(k\b)?\s*" + _SURF_UNIT, re.I)


def parse_num(s: str) -> float:
    s = s.strip()
    if re.fullmatch(r"\d{1,3}(?:[ .,  ]\d{3})+", s):
        return float(re.sub(r"\D", "", s))
    return float(s.replace(",", "."))


@dataclass
class Criteria:
    surface: float | None = None       # environ
    surface_min: float | None = None
    surface_max: float | None = None
    budget_total: float | None = None
    price_max_m2: float | None = None
    max_km: float | None = None
    jobs: int | None = None

    def any_surface(self) -> bool:
        return any(v is not None for v in (self.surface, self.surface_min, self.surface_max))


@dataclass
class Understanding:
    text: str
    anon: str
    lang: str
    script: str
    lang_conf: float
    link: LinkResult
    crit: Criteria
    pivot_fr: str | None = None
    llm_synonyms: list[dict] = field(default_factory=list)
    used_llm: bool = False

    def keys(self) -> set[str]:
        return set(self.link.keys())

    def fam(self, family: str) -> list[Mention]:
        return self.link.by_family(family)

    @property
    def gouvs(self) -> list[int]:
        return sorted({int(m.key[1:]) for m in self.link.mentions if re.fullmatch(r"g\d+", m.key)})

    @property
    def zones(self) -> list[int]:
        return [int(m.key[1:]) for m in self.link.mentions if re.fullmatch(r"z\d+", m.key)]

    @property
    def commodities(self) -> list[str]:
        return [m.key for m in self.fam("Commodite") if m.key not in ("proche",)]

    @property
    def sectors(self) -> list[str]:
        return list(dict.fromkeys(m.key for m in self.fam("SecteurActivite")))

    @property
    def services(self) -> list[str]:
        return list(dict.fromkeys(m.key for m in self.fam("ServiceAFI")))

    @property
    def needs(self) -> list[str]:
        return list(dict.fromkeys(m.key for m in self.link.mentions if m.key.startswith("besoin_")))

    @property
    def understood(self) -> bool:
        return bool(self.link.mentions) or self.crit.any_surface()


def extract_criteria(text: str) -> Criteria:
    t = to_ascii_digits(text).lower().replace(" ", " ").replace(" ", " ")
    c = Criteria()

    def mult_after(pos: int) -> float:
        m = re.match(r"\s*([^\s\d]+)", t[pos:])
        return _MULT.get(m.group(1), 1.0) if m else 1.0

    m = _RANGE.search(t)
    if m:
        a, b = parse_num(m.group(1)), parse_num(m.group(2))
        if m.group(3):
            a, b = a * 1000, b * 1000
        c.surface_min, c.surface_max = min(a, b), max(a, b)
    for m in re.finditer(_NUM + r"\s*(k\b|mille|alf|alef|alaf|aleff|ألف|آلاف|الاف|الف|tausend|bin|thousand)?\s*" + _HA_UNIT, t):
        c.surface = parse_num(m.group(1)) * (1000 if m.group(2) else 1) * 10_000
    if c.surface is None and c.surface_min is None:
        for m in re.finditer(_NUM + r"\s*(k\b|mille|alf|alef|alaf|aleff|ألف|آلاف|الاف|الف|tausend|bin|thousand)?\s*" + _SURF_UNIT, t):
            # un prix « 50 DT/m² » n'est pas une superficie
            before = t[max(0, m.start() - 12):m.start()]
            if re.search(_MONEY_UNIT + r"\s*$", before) or re.search(_MONEY_UNIT, t[m.start():m.end()]):
                continue
            if re.search(r"(dt|dinars?|دينار)\s*" + _PER_M2.replace("(?:", "(?:", 1) + r"?$", t[m.start():m.end() + 2]):
                continue
            val = parse_num(m.group(1)) * (_MULT.get(m.group(2), 1.0) if m.group(2) else 1.0)
            if val < 50:  # « 3 mètres » n'est pas un terrain ; « 5 alef metre » si
                continue
            pre = t[max(0, m.start() - 25):m.start()]
            if re.search(_MAX + r"\s*$", pre):
                c.surface_max = val
            elif re.search(_MIN + r"\s*$", pre):
                c.surface_min = val
            else:
                c.surface = val
            break
    for m in re.finditer(_NUM + r"\s*(mille|alf|alef|ألف|آلاف|million|millions|milyoun|مليون|k\b)?\s*" + _MONEY_UNIT + r"(" + _PER_M2 + r")?", t):
        val = parse_num(m.group(1)) * (_MULT.get(m.group(2), 1.0) if m.group(2) else 1.0)
        if m.group(3) or re.match(r"\s*(?:/|le|par|per|pro)\s*(?:m2|m²|m\b|mètre|metre)", t[m.end():]):
            c.price_max_m2 = val
        else:
            c.budget_total = val * (1e6 if re.match(r"\s*(md|mdt)", t[m.end() - 3:m.end()]) else 1)
    m = re.search(_NUM + r"\s*" + _KM_UNIT, t)
    if m:
        c.max_km = parse_num(m.group(1))
    m = re.search(_NUM + r"\s*" + _JOBS_UNIT, t)
    if m:
        c.jobs = int(parse_num(m.group(1)))
    return c


@lru_cache(maxsize=1)
def concept_catalog() -> tuple[str, frozenset]:
    """Liste fermée des concepts que le moteur d'IA peut citer (clé : libellé français)."""
    from app.semantic.lexicon_data import CONCEPTS
    fams = {"SecteurActivite", "ServiceAFI", "Commodite", "Incitation", "Demarche"}
    extra = ["moins_cher", "comparer", "prix", "superficie", "disponibilite", "contact", "pieces", "procedure", "projet",
             "subvention", "exoneration"]
    keys = [k for k, c in CONCEPTS.items() if c.get("family") in fams or k.startswith("besoin_")] + [k for k in extra if k in CONCEPTS]
    keys = list(dict.fromkeys(keys))
    lines = [f"{k} : {(CONCEPTS[k]['labels'].get('fr') or [k])[0]}" for k in keys]
    return "\n".join(lines), frozenset(keys)


# Mots vides de l'oral tunisien : on ne dérange pas le moteur d'IA pour eux
_FILLER = set("nheb n7eb nhebb t7eb yhebb 3andi andi chnowa chnoua chneya chnia fama famma barcha barsha bech bch mta3 mte3 "
              "w wel fel fil f l el ya3tik brabi taw tawa ena enti inti howa hiya 9adech 9addech chhal kifech wa9tech "
              "zeda zada behi mela ama ken kan wala walla wela".split())


_ACTIONABLE = {"Lot", "superficie", "prix", "disponibilite", "moins_cher", "comparer"}


def _may_add(key: str, family: str, rule_keys: set[str]) -> bool:
    """Ce que l'IA ajoute ne doit jamais contredire ce que les règles ont compris de façon sûre."""
    if key in ("superficie", "prix", "disponibilite"):
        return False             # ces intentions demandent des mots explicites ou des chiffres
    if family == "ServiceAFI" or key.startswith("besoin_") or key in ("pieces", "procedure", "contact"):
        return not (rule_keys & _ACTIONABLE)
    return True


def understand(text: str, previous_lang: str | None = None, allow_llm: bool = True) -> Understanding:
    anon = anonymize(text)
    lr: LangResult = detect(text, previous_lang)
    lk = link(anon)
    crit = extract_criteria(anon)
    # Nombre seul après une question sur la superficie (« 5000 ») : géré par le planificateur
    u = Understanding(text, anon, lr.lang, lr.script, lr.confidence, lk, crit)
    cfg = settings().get_path("engines.llm", {})
    # Mots inconnus porteurs de sens (produit, métier, intention) : on cherche leur signification
    meaningful = [w for w in lk.unknown if len(w) >= 3 and w not in _FILLER and not w.isdigit()]
    if lr.lang not in ("tn", "dz", "ly", "ar"):
        meaningful = []          # langues européennes : les règles suffisent, sauf question sans aucun repère
    weak = (not lk.mentions and not crit.any_surface()) or bool(meaningful)
    if allow_llm and cfg.get("use_for_understanding") and weak and llm().available:
        catalog, allowed = concept_catalog()
        res = llm().pivot(anon, lr.lang, catalog=catalog, unknown=meaningful)
        if res and isinstance(res.get("francais"), str):
            u.pivot_fr = anonymize(res["francais"])[:500]
            u.used_llm = True
            u.llm_synonyms = [s for s in res.get("synonymes", []) if isinstance(s, dict)][:10]
            lk2 = link(u.pivot_fr)
            # On garde les concepts trouvés par les règles et on ajoute ceux du pivot
            known = {(m.key) for m in lk.mentions}
            rule_keys = set(known)
            for m in lk2.mentions:
                if m.key not in known and _may_add(m.key, m.family, rule_keys):
                    m.method = "pivot"
                    lk.mentions.append(m)
                    known.add(m.key)
            # Concepts choisis par le moteur dans la liste fermée (jamais une clé inventée)
            from app.semantic.ontology import kg
            for key in [k for k in res.get("concepts", []) if isinstance(k, str)][:5]:
                if key in allowed and key not in known and _may_add(key, kg().family.get(key, "?"), rule_keys):
                    lk.mentions.append(Mention(key, kg().family.get(key, "?"), "(sens trouvé par l'IA)", -1, -1, "ia", 0.8, "fr"))
                    known.add(key)
            c2 = extract_criteria(u.pivot_fr)
            for f in ("surface", "surface_min", "surface_max", "budget_total", "price_max_m2", "max_km", "jobs"):
                if getattr(crit, f) is None and getattr(c2, f) is not None:
                    setattr(crit, f, getattr(c2, f))
    return u
