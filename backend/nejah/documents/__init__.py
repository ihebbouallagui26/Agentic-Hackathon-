"""Contrôle des documents et des offres de l'assistant Passation de Nejah (cahier des charges UC2 : BF06, BF09).

Tout est déterministe : aucun document ni aucune offre n'est envoyé à un moteur d'IA externe
(section XI du cahier des charges : offres, prix et rapports sont confidentiels).
Les résultats sont rendus en Markdown, comme les réponses de Nejah.
"""
import re


def en_markdown(blocs: list[str]) -> str:
    """Blocs « [[SEC:type]]Titre\\n- a | b | c … [[SEC:/]] » → Markdown (titres, tableaux, listes)."""
    out = []
    for b in blocs:
        m = re.match(r"\[\[SEC:(\w+)\]\](.*?)\s*\[\[SEC:/\]\]\s*$", b, re.S)
        if not m:
            out.append(b.strip())
            continue
        genre, corps = m.group(1), m.group(2).strip()
        lignes = corps.split("\n")
        if genre in ("verdict",):
            out.append(f"**{corps}**")
            continue
        if genre == "conseil":
            out.append(f"> {corps}")
            continue
        titre, items = (lignes[0], lignes[1:]) if len(lignes) > 1 else ("", lignes)
        bloc = [f"### {titre}"] if titre else []
        if items and all(" | " in x for x in items):
            cellules = [[c.strip() for c in x.lstrip("- ").split(" | ")] for x in items]
            bloc.append("| " + " | ".join(cellules[0]) + " |")
            bloc.append("|" + "---|" * len(cellules[0]))
            bloc += ["| " + " | ".join(c) + " |" for c in cellules[1:]]
        else:
            bloc += items
        out.append("\n".join(bloc))
    return "\n\n".join(out)
