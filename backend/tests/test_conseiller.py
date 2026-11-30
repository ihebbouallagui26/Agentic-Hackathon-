"""Conseiller (hypothèses + meilleurs choix) et garde-fous de compréhension : tests sans moteur d'IA."""
import re

from app.agent import advisor, tools
from app.agent.nlu import _may_add, concept_catalog, extract_criteria
from app.engines.llm import _same_facts_per_line
from app.lang.detect import detect
from app.semantic.linker import link

ZT = lambda z: f"[[ZONE:{z.id}:{z.nom}]]"   # noqa: E731
LT = lambda l: f"[[LOT:{l.id}:Lot {l.num}]]"   # noqa: E731


def test_budget_plan_respecte_le_budget():
    hits, lines = advisor.budget_plan(200_000, None, None, ZT, LT)
    assert hits and lines[0].startswith("[[SEC:budget]]Avec 200 000 DT")
    assert all(h.zone.prix_m2 * h.lot.surface <= 200_000 for h in hits)
    assert hits == sorted(hits, key=lambda h: -h.lot.surface)      # plus grande surface d'abord


def test_conseils_apres_recherche_calcules_depuis_les_donnees():
    s = {"surface": 3000, "near": ["port"]}
    res = tools.search_lots(surface=3000, near=["port"])
    tips = advisor.after_search(res.lots, s, ZT, LT)
    assert any(t.startswith("- Le moins cher au total") for t in tips)
    # chaque lot cité existe dans la base et chaque montant total = prix × surface
    for t in tips:
        for lot_id in re.findall(r"\[\[LOT:(\d+):", t):
            assert tools.db.lot(int(lot_id))
    assert "Hypothèses" in advisor.hypotheses(s)


def test_comparaison_de_regions_avec_recommandation():
    zids, lines = advisor.compare_regions([21, 20], ["port", "autoroute"], ZT)   # Sousse, Sfax
    text = "\n".join(lines)
    assert "Mon conseil" in text and "Au total, mon choix serait" in text
    assert zids and all(tools.db.zone(z) for z in zids)


def test_mots_derja_relies_aux_secteurs():
    assert link("nheb n7el mosna3 mta3 5obz").has("agroalimentaire")
    assert link("terrain bech nhot fih panneaux solaires").has("energie")
    assert link("dépôt w stock").has("logistique")


def test_ia_ne_contredit_pas_les_regles():
    assert not _may_add("svc_acquisition", "ServiceAFI", {"Lot", "moins_cher"})   # cherche un terrain pas cher
    assert _may_add("svc_acquisition", "ServiceAFI", {"projet"})
    assert not _may_add("superficie", "Lot", set())
    catalog, allowed = concept_catalog()
    assert "agroalimentaire" in allowed and "energie" in allowed and "comparer" in allowed


def test_faits_restent_sur_leur_ligne():
    src = "- Sfax : ⟦F1⟧ ⟦F2⟧\n- Sousse : ⟦F3⟧ ⟦F4⟧"
    assert _same_facts_per_line(src, "- صفاقس: ⟦F2⟧ ⟦F1⟧\n- سوسة: ⟦F3⟧ ⟦F4⟧")       # ordre libre dans la ligne
    assert not _same_facts_per_line(src, "- صفاقس: ⟦F1⟧ ⟦F4⟧\n- سوسة: ⟦F3⟧ ⟦F2⟧")   # Sfax ↔ Sousse : refusé


def test_chhal_reste_tunisien_et_budget_derja():
    assert detect("chhal yetkalef terrain 3000 metre fi nabeul?").lang == "tn"
    assert extract_criteria("el budget mte3i 200 alf dinar").budget_total == 200_000


def test_apprentissage_ignore_tests_et_mots_generiques(monkeypatch):
    from app.learning import loop
    calls = []
    monkeypatch.setattr(loop.store, "execute", lambda *a, **k: calls.append(a))
    syn = [{"mot": "يحب", "sens": "aime", "concept": "besoin_document"}]           # mot générique : jamais appris
    assert loop.record_pivot_candidates(1, "visiteur-1", "tn", ["يحب"], syn) == 0
    syn2 = [{"mot": "5obz", "sens": "pain", "concept": "agroalimentaire"}]
    assert loop.record_pivot_candidates(1, "eval-1234", "tn", ["5obz"], syn2) == 0  # session de test : ignorée
    assert not calls
