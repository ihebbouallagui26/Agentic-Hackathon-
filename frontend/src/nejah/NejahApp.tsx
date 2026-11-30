// Nejah dans l'Espace AFI : discussion avec l'agent marchés publics et tableau de bord de la Direction Générale.
// La navigation (Discussion / Tableau de bord) est faite par la barre latérale de l'Espace AFI ;
// la conversation est conservée quand l'agent passe d'un écran à l'autre.
import { useEffect, useRef, useState, useSyncExternalStore } from "react";
import { controlerDocument, envoyer, listerAssistants, type Assistant } from "./api";
import Composer from "./components/Composer";
import Message, { type Bulle } from "./components/Message";
import TableauDG from "./components/TableauDG";
import { DG, EXEMPLES, LANGUES, NOMS_ASSISTANTS, T, type Langue } from "./i18n";
import { lireEtat, changerVue, abonner } from "./etat";
import { arreterLecture, lireAVoixHaute, suivreLecture, type Clip } from "./voix";

const ICONES: Record<string, string> = { passation: "📋", execution: "🏗️", direction_generale: "📊" };
const AVATAR = "/static/img/nejah/nejah-avatar.png";
const MASCOTTE = "/static/img/nejah/nejah-pied.png";

const TROP_LOURD: Record<Langue, string> = { fr: "Fichier trop lourd : 6 Mo au plus.", ar: "الملف كبير جدا: 6 ميغابايت على الأكثر.", en: "File too large: 6 MB at most." };
const SOUS_TITRE: Record<Langue, { chat: string; dg: string }> = {
  fr: {
    chat: "Agent IA du cycle de vie des marchés publics de l'AFI : passation, exécution et suivi, dans le respect du décret n° 2014-1039.",
    dg: "Vue de la Direction Générale : indicateurs, cycle de vie et marchés à surveiller. Cliquez sur une ligne pour voir la fiche.",
  },
  ar: {
    chat: "وكيل ذكي لمتابعة الصفقات العمومية للوكالة: الإبرام والتنفيذ والمتابعة، طبقا للأمر عدد 1039 لسنة 2014.",
    dg: "لوحة الإدارة العامة: المؤشرات ودورة الحياة والصفقات التي تستوجب المتابعة.",
  },
  en: {
    chat: "AI agent for the AFI public procurement life cycle: award, execution and monitoring, under decree no. 2014-1039.",
    dg: "Executive view: indicators, life cycle and contracts to watch. Click a row to open its file.",
  },
};

function ouvrirMenu() {
  document.querySelector("#side")?.classList.toggle("open");
}

const VOIX_AIDE: Record<Langue, [string, string]> = {
  fr: ["Activer la voix : Nejah lit ses réponses", "Couper la voix de Nejah"],
  ar: ["تفعيل الصوت: نجاح يقرأ إجاباته", "إيقاف صوت نجاح"],
  en: ["Turn voice on: Nejah reads his answers", "Turn Nejah's voice off"],
};
const PARLE: Record<Langue, [string, string]> = {
  fr: ["🔊 Nejah vous parle…", "Arrêter"], ar: ["🔊 نجاح يتكلم…", "إيقاف"], en: ["🔊 Nejah is speaking…", "Stop"],
};

export default function NejahApp() {
  const { vue } = useSyncExternalStore(abonner, lireEtat);
  const [lang, setLang] = useState<Langue>("fr");
  const [bulles, setBulles] = useState<Bulle[]>([]);
  const [session, setSession] = useState<string | null>(null);
  const [occupe, setOccupe] = useState(false);
  const [confidentiel, setConfidentiel] = useState(false);
  const [assistants, setAssistants] = useState<Assistant[]>([]);
  const [actif, setActif] = useState<string | null>(null);
  const [brouillon, setBrouillon] = useState<{ texte: string; n: number } | undefined>();
  const fin = useRef<HTMLDivElement>(null);
  const t = T[lang];

  useEffect(() => {
    listerAssistants().then(setAssistants).catch(() => setAssistants([]));
  }, []);

  useEffect(() => {
    fin.current?.scrollIntoView({ behavior: "smooth", block: "end" });
  }, [bulles, occupe, vue]);

  // Une suggestion « à compléter » (contient …) va dans la zone de saisie au lieu d'être envoyée.
  const suggerer = (s: string) => (/…|\.\.\./.test(s) ? setBrouillon((b) => ({ texte: s, n: (b?.n ?? 0) + 1 })) : poser(s));

  // dernière langue de la conversation : le micro « Auto » l'essaie en premier, comme Dalila
  const derniereLangue = [...bulles].reverse().find((b) => b.role === "nejah")?.reponse?.langue ?? null;

  // voix (comme Dalila) : 🔊 lecture automatique des réponses ; ⇄ conversation continue ; indicateur « Nejah vous parle »
  const [lectureAuto, setLectureAuto] = useState(() => { try { return localStorage.getItem("nejah_tts") === "1"; } catch { return false; } });
  const [continu, setContinu] = useState(false);
  const [ecouter, setEcouter] = useState(0);
  const [parle, setParle] = useState(false);
  const tourVoix = useRef(0);
  const continuRef = useRef(continu);
  continuRef.current = continu;
  const lectureAutoRef = useRef(lectureAuto);
  lectureAutoRef.current = lectureAuto;
  useEffect(() => suivreLecture(setParle), []);
  const basculerLecture = () => {
    const v = !lectureAuto;
    setLectureAuto(v);
    try { localStorage.setItem("nejah_tts", v ? "1" : "0"); } catch { /* stockage indisponible */ }
    if (!v) arreterLecture();
  };
  const basculerContinu = (v: boolean) => {
    setContinu(v);
    continuRef.current = v;
    if (v && !lectureAuto) basculerLecture();     // comme Dalila : la conversation continue active la voix
  };

  const poser = async (texte: string, clip?: Clip) => {
    if (occupe) return;
    if (lireEtat().vue !== "chat") changerVue("chat");
    setBulles((b) => [...b, { role: "user", texte, clip }]);
    const monTour = ++tourVoix.current;
    setOccupe(true);
    try {
      const r = await envoyer(texte, session, lang, confidentiel);
      setSession(r.session_id);
      if (r.confidentiel) setConfidentiel(true);
      if (r.assistant) setActif(r.assistant);
      setBulles((b) => [...b, { role: "nejah", reponse: r }]);
      // 🔊 activé (ou question posée à la voix) : Nejah lit sa réponse (version courte, voix d'homme), comme Dalila ;
      // conversation continue : le micro se rouvre ensuite, seulement si personne n'a parlé entre-temps
      if (lectureAutoRef.current || clip) {
        setOccupe(false);
        lireAVoixHaute(r.lecture || r.message, lang, r.voix_langue || r.langue)
          .catch(() => {})
          .then(() => { if (continuRef.current && monTour === tourVoix.current) setEcouter((n) => n + 1); });
      }
    } catch {
      setBulles((b) => [...b, { role: "erreur", texte: t.erreur }]);
    } finally {
      setOccupe(false);
    }
  };

  // Document de marché : contrôle par règles côté serveur (aucun moteur d'IA, fichier non conservé)
  const envoyerDocument = async (f: File) => {
    if (occupe) return;
    if (lireEtat().vue !== "chat") changerVue("chat");
    if (f.size > 6 * 1024 * 1024) {
      setBulles((b) => [...b, { role: "erreur", texte: TROP_LOURD[lang] }]);
      return;
    }
    setBulles((b) => [...b, { role: "user", texte: `📎 ${f.name}` }]);
    setOccupe(true);
    try {
      const r = await controlerDocument(f);
      setActif("passation");
      setBulles((b) => [...b, { role: "nejah", reponse: { session_id: session ?? "", message: r.message, assistant: "passation",
        moteur: "regles", confidentiel, outils: [], suggestions: [] } }]);
    } catch (e) {
      setBulles((b) => [...b, { role: "erreur", texte: e instanceof Error && !/^HTTP/.test(e.message) ? e.message : t.erreur }]);
    } finally {
      setOccupe(false);
    }
  };

  const nouvelle = () => {
    setBulles([]);
    setSession(null);
    setConfidentiel(false);
    setActif(null);
  };

  return (
    <div className="nejah-scope" dir={lang === "ar" ? "rtl" : "ltr"} lang={lang}>
      <header className="nj-entete">
        <div className="nj-titre">
          <button className="btn ghost sm burger" onClick={ouvrirMenu} aria-label={t.menu}>☰</button>
          <span className="nj-ava"><img src={AVATAR} alt="" className={occupe ? "pulse" : ""} /></span>
          <div>
            <h1>{vue === "dg" ? DG[lang].onglet : `${t.titre} · ${lang === "ar" ? "الصفقات العمومية" : lang === "en" ? "Public procurement" : "Marchés publics"}`}</h1>
            <p>{SOUS_TITRE[lang][vue]}</p>
          </div>
        </div>
        <div className="nj-actions">
          <label className={`interrupteur ${confidentiel ? "on" : ""}`} title={t.confidentielAide}>
            <input type="checkbox" checked={confidentiel} onChange={(e) => setConfidentiel(e.target.checked)} />
            <span className="glissiere" />
            <span>🔒 {t.confidentiel}</span>
          </label>
          <button className={`btn-voix ${lectureAuto ? "actif" : ""}`} onClick={basculerLecture} aria-pressed={lectureAuto}
            title={VOIX_AIDE[lang][lectureAuto ? 1 : 0]} aria-label={VOIX_AIDE[lang][lectureAuto ? 1 : 0]}>{lectureAuto ? "🔊" : "🔇"}</button>
          <div className="langues">
            {LANGUES.map((l) => (
              <button key={l.code} className={lang === l.code ? "actif" : ""} onClick={() => setLang(l.code)}>{l.libelle}</button>
            ))}
          </div>
          {vue === "chat" && bulles.length > 0 && (
            <button className="btn ghost sm" onClick={nouvelle} disabled={occupe}>＋ {t.nouvelle}</button>
          )}
        </div>
      </header>

      {confidentiel && <div className="bandeau-confidentiel">🔒 {t.confidentielAide}</div>}

      {vue === "dg" ? (
        <TableauDG lang={lang} onSynthese={poser} />
      ) : (
        <>
          <section className="fil">
            {bulles.length === 0 && (
              <div className="accueil">
                <div className="arcs" aria-hidden />
                <img src={MASCOTTE} alt="Nejah, assistant marchés publics de l'AFI" className="accueil-mascotte" />
                <h2>{t.bienvenue}</h2>
                <p>{t.bienvenueDetail}</p>
                <div className="nj-assistants">
                  {assistants.map((a) => (
                    <section key={a.id} className={`assistant ${actif === a.id ? "actif" : ""}`}>
                      <div className="assistant-titre">
                        <span className="assistant-icone">{ICONES[a.id] ?? "🤖"}</span>
                        <div>
                          <strong>{NOMS_ASSISTANTS[a.id]?.[lang]?.nom ?? a.nom}</strong>
                          <p>{NOMS_ASSISTANTS[a.id]?.[lang]?.description ?? a.description}</p>
                        </div>
                      </div>
                      {(EXEMPLES[a.id]?.[lang] ?? []).map((ex) => (
                        <button key={ex} className="exemple" onClick={() => poser(ex)} disabled={occupe}>
                          <span>{t.essayer} →</span> {ex}
                        </button>
                      ))}
                    </section>
                  ))}
                  {assistants.length === 0 && (
                    <div className="accueil-exemples">
                      {Object.values(EXEMPLES).map((e) => (
                        <button key={e[lang][0]} onClick={() => poser(e[lang][0])} disabled={occupe}>{e[lang][0]}</button>
                      ))}
                    </div>
                  )}
                </div>
              </div>
            )}
            {bulles.map((b, i) => (
              <Message key={i} bulle={b} lang={lang} dernier={i === bulles.length - 1} occupe={occupe} onSuggestion={suggerer} />
            ))}
            {occupe && (
              <div className="ligne-nejah">
                <img className="avatar pulse" src={AVATAR} alt="" />
                <div className="bulle nejah reflexion"><span className="points"><i /><i /><i /></span>{t.reflechit}</div>
              </div>
            )}
            <div ref={fin} />
          </section>

          <footer className="pied">
            {parle && (
              <div className="etat-voix parle" role="status">
                <span className="points"><i /><i /><i /></span><span>{PARLE[lang][0]}</span>
                <button className="btn-lien" onClick={arreterLecture}>⏹ {PARLE[lang][1]}</button>
              </div>
            )}
            <Composer lang={lang} occupe={occupe} onEnvoyer={poser} brouillon={brouillon} onDocument={envoyerDocument} derniereLangue={derniereLangue}
              continu={continu} onContinu={basculerContinu} ecouter={ecouter} />
            <p className="mention">{t.projet}</p>
          </footer>
        </>
      )}
    </div>
  );
}
