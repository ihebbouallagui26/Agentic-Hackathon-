"""Relie une question aux concepts de l'ontologie (BF17), quelle que soit la langue ou l'écriture.

Ordre : n-grammes les plus longs d'abord → correspondance exacte sur les libellés du graphe
(dont les libellés appris) → variantes (préfixes arabes « ال », « ب », arabizi « fel », « l ») →
translittération arabizi → lettres arabes → similarité orthographique (fautes de frappe).
Les mots restés inconnus sont retournés : ils nourrissent la boucle d'apprentissage.
"""
from __future__ import annotations

import re
from dataclasses import dataclass

from rapidfuzz import fuzz, process

from app.lang.arabizi import to_arabic
from app.lang.text import ARABIC_CHARS, ngrams, norm, token_variants
from app.semantic.ontology import kg

# Mots outils (toutes langues) : jamais considérés comme « inconnus » pour l'apprentissage
STOP = set("""
le la les un une des de du d l au aux et ou a à en dans pour par sur avec sans ce cet cette ces mon ma mes
ton ta tes son sa ses notre nos votre vos leur leurs je tu il elle on nous vous ils elles me te se y est sont
suis es être avoir ai as avez ont qui que quoi quel quelle quels quelles comment où ou combien quand pourquoi
veux voudrais cherche besoin faut peux pouvez merci svp s'il plait bonjour oui non pas ne plus moins très bien
the a an of to in on at for with by from is are am be i you he she we they it my your our their this that these
those what which how where when why do does can could would want need please thanks yes no not
der die das ein eine einen dem den des und oder in im auf mit für von zu ist sind ich du er sie wir ihr es mein
dein unser was wie wo wann warum welche welcher bitte danke ja nein nicht möchte brauche suche
bir ve veya ile için bu şu o ben sen biz siz onlar ne nasıl nerede neden mi mı mu mü da de çok var yok
lütfen teşekkürler evet hayır istiyorum
w f fi fel fil el l bel bil mel men ken bech ena ana enti inti howa hiya ya chnowa chneya fama mta3 mte3
3la 3al ala ma mech mouch el li elli kif kifech bch zeda tawa taw barcha nheb n7eb n7ib 3andi andi brabi
rani wesh wech kayen bghit ta3 dyal nabi shni tabi halba tawa
في من على إلى الى عن مع هذا هذه ذلك التي الذي ما ماذا هل كيف أين لماذا متى أنا انا نحن هو هي هم أريد اريد
عندي نحب باش متاع فما شنوة شنية برشا كان و او أو يا لا نعم راني بغيت واش كاين نبي شني تبي هلبا توا
""".split())


@dataclass
class Mention:
    key: str
    family: str
    text: str
    start: int
    end: int
    method: str    # exact | variant | translit | fuzzy
    score: float
    lang: str = ""


@dataclass
class LinkResult:
    mentions: list[Mention]
    unknown: list[str]
    tokens: list[str]

    def keys(self) -> list[str]:
        return [m.key for m in self.mentions]

    def by_family(self, fam: str) -> list[Mention]:
        return [m for m in self.mentions if m.family == fam]

    def has(self, key: str) -> bool:
        return any(m.key == key for m in self.mentions)


def _lookup(phrase: str) -> list:
    return kg().index.get(phrase, [])


def _fuzzy_vocab():
    k = kg()
    cache = getattr(k, "_fuzzy_cache", None)
    if cache is None or cache[0] != id(k.index):
        lat = [w for w in k.index if not ARABIC_CHARS.search(w) and len(w) >= 4]
        ar = [w for w in k.index if ARABIC_CHARS.search(w) and len(w) >= 3]
        cache = (id(k.index), lat, ar)
        k._fuzzy_cache = cache
    return cache[1], cache[2]


def link(text: str, fuzzy: bool = True) -> LinkResult:
    k = kg()
    tokens = norm(text).split()
    used = [False] * len(tokens)
    mentions: list[Mention] = []

    def add(hits, i, j, phrase, method, score):
        for h in hits:
            mentions.append(Mention(h.key, k.family.get(h.key, "?"), phrase, i, j, method, score, h.lang))
        for x in range(i, j):
            used[x] = True

    # 1-2. exact puis variantes, n-grammes longs d'abord
    for i, j, phrase in ngrams(tokens, 5):
        if any(used[i:j]):
            continue
        hits = _lookup(phrase)
        if hits:
            add(hits, i, j, phrase, "exact", 1.0)
            continue
        if j - i == 1:
            for v in token_variants(phrase)[1:]:
                hits = _lookup(v)
                if hits:
                    add(hits, i, j, phrase, "variant", 0.95)
                    break
    # 3. arabizi -> lettres arabes, pour les mots latins restés sans concept
    for i, tok in enumerate(tokens):
        if used[i] or ARABIC_CHARS.search(tok) or tok in STOP or tok.isdigit():
            continue
        ar = norm(to_arabic(tok))
        if ar and ar != tok:
            for v in [ar] + token_variants(ar)[1:]:
                hits = _lookup(v)
                if hits:
                    add(hits, i, i + 1, tok, "translit", 0.85)
                    break
    # 4. fautes d'orthographe
    if fuzzy:
        lat, ar = _fuzzy_vocab()
        for i, tok in enumerate(tokens):
            if used[i] or tok in STOP or tok.isdigit() or len(tok) < 4:
                continue
            vocab = ar if ARABIC_CHARS.search(tok) else lat
            best = process.extractOne(tok, vocab, scorer=fuzz.ratio, score_cutoff=86 if len(tok) >= 6 else 90)
            if best:
                add(_lookup(best[0]), i, i + 1, tok, "fuzzy", best[1] / 100)
    unknown = [t for i, t in enumerate(tokens)
               if not used[i] and t not in STOP and not re.fullmatch(r"[\d.,]+|m2|km|dt|ha", t) and len(t) >= 3]
    # dédoublonnage (un concept peut être trouvé par deux n-grammes)
    seen, uniq = set(), []
    for m in sorted(mentions, key=lambda m: (-m.score, m.start)):
        if (m.key, m.start) not in seen:
            seen.add((m.key, m.start))
            uniq.append(m)
    return LinkResult(sorted(uniq, key=lambda m: m.start), unknown, tokens)
