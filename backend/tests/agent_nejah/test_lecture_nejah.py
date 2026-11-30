"""Version parlée de Nejah : la chaîne de Dalila (courte, une langue, arabizi en lettres arabes, unités dites)."""
from nejah.agent.lecture import version_parlee

LONGUE = ("عسلامة، يعطيك الصحة على سؤالك. باش نحسبولك الخطايا متاع التأخير بطريقة دقيقة، لازمنا نعرفو شوية تفاصيل "
          "أخرى على الصفقة، خاطر الحسبة تعتمد على النسبة المنصوص عليها في كراس الشروط.\n\n"
          "باش نجم نعاونك، أعطيني المعلومات هاذم:\n1. **النسبة اليومية للخطايا** (مثلاً 1/1000) اللي مكتوبة في كراس الشروط.\n"
          "2. **المبلغ النهائي للصفقة** (HT) باش نطبقو عليه سقف الـ 5% اللي يفرضو القانون.\n"
          "3. **هل فمّة أيام تعليق** تمّت المصادقة عليها بصفة رسمية؟\n\n| البند | القيمة |\n|---|---|\n| النسبة | 1/1000 |")


def test_derja_longue_resumee_comme_dalila():
    v, voix = version_parlee(LONGUE, "tn", "arab")
    assert voix == "tn" and v.startswith("عسلامة") and "تنجم تشوف بقية المعلومات هنا في الشاشة" in v
    assert "|" not in v and "**" not in v and len(v) < 450


def test_francais_court_lu_tel_quel_sans_tableau():
    v, voix = version_parlee("**Commission compétente** : commission de contrôle des marchés.\n\n| Seuil | Organe |\n|---|---|\n| 350 000 | CCM |", "fr")
    assert (v, voix) == ("Commission compétente : commission de contrôle des marchés.", "fr")


def test_arabizi_lu_en_lettres_arabes_sans_abimer_les_nombres():
    v, voix = version_parlee("El khtaya mta3 el ta2khir: 1/1000 men el mablagh kol nhar, w el plafond 5% men 100 000 DT.", "tn", "latn")
    assert voix == "tn" and "متاع" in v and "1/1000" in v and "5%" in v and "100000 دينار" in v and "خ%" not in v


def test_unites_dites_dans_la_langue():
    v, _ = version_parlee("Die Vertragsstrafe beträgt höchstens 5 % von 100 000 DT.", "de", "latn")
    assert "100000 Dinar" in v


def test_api_renvoie_la_version_parlee_et_la_voix(monkeypatch):
    from fastapi.testclient import TestClient
    from nejah import main
    from nejah.agent.agent import ReponseAgent
    monkeypatch.setattr(main.agent, "repondre", lambda *a, **k: ReponseAgent(
        session_id="s", message=LONGUE, assistant=None, moteur="test", confidentiel=False, langue="tn", script="arab"))
    r = TestClient(main.app).post("/chat", json={"message": "قدّاش الخطايا ؟", "lang": "ar"}).json()
    assert r["langue"] == "tn" and r["voix_langue"] == "tn" and r["lecture"].startswith("عسلامة")


def test_arabizi_lu_avec_le_resume_en_lettres_arabes_du_modele():
    from nejah.agent.suggestions import extraire, extraire_lecture
    brut = ("Ya3tik essa7a, el khtaya tji 2 000 DT.\n[[LECTURE]]\nيعطيك الصحة، الخطايا تجي 2000 دينار.\n"
            "[[SUGGESTIONS]]\n- 3awenni n7seb el plafond")
    corps, resume = extraire_lecture(brut)
    texte, sugg = extraire(corps)
    assert "[[LECTURE]]" not in texte and "يعطيك" not in texte and sugg == ["3awenni n7seb el plafond"]
    v, voix = version_parlee(texte, "tn", "latn", resume)
    assert voix == "tn" and v.startswith("يعطيك الصحة") and "2000 دينار" in v
