"""Verrouillage des chiffres, liens et balises avant toute reformulation par un moteur d'IA.

Principe (BNF1 / BNF13) : le texte calculé contient des faits (prix, superficies, liens,
balises [[ZONE:…]]). Avant d'envoyer ce texte au moteur d'IA pour le traduire ou le
reformuler, chaque fait est remplacé par un jeton ⟦F1⟧, ⟦F2⟧… Le moteur ne voit jamais
les valeurs. Au retour, on vérifie que chaque jeton est présent exactement une fois et
qu'aucun nouveau chiffre n'a été inventé, puis on remet les valeurs d'origine.
Si la vérification échoue, la reformulation est rejetée et le texte d'origine est utilisé.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field

# Ordre important : balises et URL d'abord (elles contiennent des chiffres)
_FACT = re.compile(
    r"\[\[(?:ZONE|LOT|CHOIX|PDF|SRC|FORM|SEC):[^\]]*\]\]"           # balises Dalila
    r"|https?://[^\s)\]]+|www\.[^\s)\]]+"                        # liens
    r"|[\w.+-]+@[\w-]+\.[\w.-]+"                                 # e-mails
    r"|\+?\d[\d\s  .,]*\d(?:\s?(?:m²|m2|DT/m²|DT|TND|ha|km|%))?"  # nombres + unité
    r"|\d(?:\s?(?:m²|m2|DT/m²|DT|TND|ha|km|%))?"
)
_TOKEN = re.compile(r"⟦F(\d+)⟧")
_DIGIT = re.compile(r"[0-9٠-٩۰-۹]")


@dataclass
class Locked:
    text: str
    facts: list[str] = field(default_factory=list)


def lock(text: str) -> Locked:
    facts: list[str] = []

    def rep(m: re.Match) -> str:
        facts.append(m.group(0))
        return f"⟦F{len(facts)}⟧"

    return Locked(_FACT.sub(rep, text), facts)


_STANDALONE = re.compile(r"(?<![A-Za-zÀ-ɏ'])[0-9٠-٩۰-۹]+(?![A-Za-zÀ-ɏ])")


def unlock(locked: Locked, rewritten: str, arabizi: bool = False) -> tuple[str | None, str]:
    """Remet les faits dans le texte reformulé. Retourne (texte|None, raison).

    En arabizi, les chiffres collés aux lettres (3=ع, 7=ح, 9=ق) sont des lettres : seuls
    les nombres isolés sont considérés comme des chiffres inventés.
    """
    found = [int(x) for x in _TOKEN.findall(rewritten)]
    expected = list(range(1, len(locked.facts) + 1))
    if sorted(found) != expected:
        missing = set(expected) - set(found)
        dup = {x for x in found if found.count(x) > 1}
        extra = {x for x in found if x not in expected}
        return None, f"jetons manquants={sorted(missing)} doublons={sorted(dup)} inventés={sorted(extra)}"
    without_tokens = _TOKEN.sub(" ", rewritten)
    if (_STANDALONE if arabizi else _DIGIT).search(without_tokens):
        return None, "chiffre ajouté par le moteur"
    out = _TOKEN.sub(lambda m: locked.facts[int(m.group(1)) - 1], rewritten)
    return out, "ok"


def facts_of(text: str) -> list[str]:
    """Liste normalisée des faits (pour comparer deux réponses : BNF13)."""
    return sorted(re.sub(r"[\s  ]", "", f) for f in lock(text).facts)
