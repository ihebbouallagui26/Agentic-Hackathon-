"""Dalila répond à ce qui est demandé, sans détails en plus ; les conseils seulement si la question en demande."""
import uuid

from app.agent.agent import _fiche_concise, agent, demande_conseil


def _r(q):
    return agent().handle(q, uuid.uuid4().hex)


def _route(r):
    return next(s.split("→ ")[1] for s in r["steps"] if s.startswith("graphe : decider"))


def test_question_de_prix_recoit_le_prix_sans_question_projet():
    r = _r("Quel est le prix du mètre carré à Sousse ?")
    assert _route(r) != "projet_d_abord" and "DT/m²" in r["message"] and "[[CHOIX:Usine" not in r["message"]


def test_question_de_lieu_et_de_disponibilite_repondues_directement():
    for q in ("Où se trouve la zone industrielle de Bizerte ?", "Quels lots sont disponibles à Sfax ?"):
        r = _r(q)
        assert _route(r) != "projet_d_abord" and "[[ZONE:" in r["message"], q


def test_recherche_pour_soi_demande_toujours_le_projet():
    for q in ("Je cherche un lot à Sousse", "Je cherche un lot de 3000 m2 près du port à Sfax"):
        assert _route(_r(q)) == "projet_d_abord", q


def test_lots_demandes_sans_conseils_ni_hypotheses():
    r = _r("Je veux construire une usine textile de 3000 m² avec 50 emplois à Monastir")
    m = r["message"]
    assert "[[LOT:" in m and "Mes conseils" not in m and "Hypothèses" not in m and "Organisme à contacter" not in m


def test_conseils_gardes_quand_on_les_demande():
    r = _r("Conseille-moi la meilleure zone pour un entrepôt logistique près d'un port")
    assert "scénarios" in r["message"] and "port" in r["message"]
    assert "proches d'un port" in r["message"]                     # la commodité demandée passe avant celle du secteur


def test_organismes_seulement():
    m = _r("Quels organismes contacter pour une usine agroalimentaire ?")["message"]
    assert "APII" in m and "[[ZONE:" not in m and "[[CHOIX:" not in m


def test_avantages_sans_pieces_a_fournir():
    m = _r("Quels avantages pour une zone de développement régional ?")["message"]
    assert "aide de l'État" in m and "Documents requis" not in m


def test_subvention_par_lieu_oui_non_clair():
    non = _r("gabes fiha subvention ou non")["message"]
    assert non.startswith("Non.") or non.startswith("Le.")                    # Gabès : pas en développement régional
    assert "0 zones" not in non and "Fonds propres" not in non and "dont :" not in non
    oui = _r("Est-ce qu'il y a une subvention à Kairouan ?")["message"]
    assert oui.startswith("Oui.") and "[[ZONE:" in oui and "déduite du prix du terrain" in oui
    assert _r("Y a-t-il des avantages à Sousse ?")["message"].startswith("Non. À Sousse") and "ne sont pas" in \
        _r("Y a-t-il des avantages à Sousse ?")["message"]


def test_avantages_generaux_sans_extrait_hors_sujet():
    m = _r("Quels avantages pour l'investissement ?")["message"]
    assert "Fonds propres" not in m and "0 zones" not in m


def test_prix_d_un_lot_precis():
    from app.agent.agent import _numero_lot
    assert _numero_lot("nheb nechri lot 16 , 9adech takelfa mte3ou") == "16" and _numero_lot("un lot 3000 m2 à Sfax") is None
    m = _r("Quel est le prix du lot 16 à Gafour ?")["message"]
    assert "2 104 m² à 20 DT/m²" in m and "42 080 DT" in m                 # surface × prix au m² de la zone
    assert "49 700" in _r("القطعة رقم 16 في الحاجب العيون بقداش ؟")["message"]   # zone citée en arabe, avec « ال »


def test_lot_present_dans_plusieurs_zones_puis_reponse_de_zone():
    sid = uuid.uuid4().hex
    r = agent().handle("nheb nechri lot 16 , 9adech takelfa mte3ou", sid)
    assert r["intent"] == "prix_lot" and r["message"].count("[[LOT:") >= 2 and r["choices"]
    r = agent().handle("f sejnane", sid)                                        # réponse à « f ena zone ? »
    assert r["intent"] == "prix_lot" and "105 568" in r["message"]


def test_lot_inconnu():
    assert "n'est pas disponible" in _r("Combien coûte le lot 999 ?")["message"]


def test_fiche_resumee_une_ligne_par_point():
    fiche = ("Conditions :\n1) Dépôt de la demande au bureau d'ordre : formulaire à retirer au siège ou en ligne, avec un très long "
             "texte de précisions qui ne doit pas être lu en entier dans la réponse.\n2) Avis du comité régional\n\n"
             "Étapes d'acquisition :\n1) Dépôt\n2) Examen\n3) Contrat de vente")
    assert _fiche_concise(fiche, comment=True).splitlines() == ["Étapes d'acquisition :", "1) Dépôt", "2) Examen", "3) Contrat de vente"]
    c = _fiche_concise(fiche)
    assert c.startswith("Conditions :") and "très long" not in c and "2) Avis du comité régional" in c


def test_detection_du_conseil_dans_les_langues():
    oui = ["Conseille-moi une zone", "Quelle est la meilleure zone ?", "chnowa tnasa7ni ?", "شنوة تنصحني", "which zone is best?",
           "Welche Zone empfehlen Sie?", "Hangi bölgeyi önerirsiniz?"]
    non = ["Quels lots sont disponibles à Sfax ?", "Je veux 3000 m² à Monastir", "قداش سوم المتر في صفاقس"]
    assert all(demande_conseil(q) for q in oui) and not any(demande_conseil(q) for q in non)
