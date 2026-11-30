// Zone de saisie de Nejah, avec la même voix que Dalila :
// - 🎙 : enregistrement façon Messenger (barre avec 🗑 annuler, onde en direct, durée, ➤ envoyer) ; le texte reconnu
//   est envoyé directement, comme chez Dalila, avec la silhouette du message vocal (l'audio n'est pas conservé) ;
// - ⇄ : conversation vocale continue (BF13) : après chaque réponse lue, le micro se rouvre et s'arrête seul après une pause ;
// - langue du micro : Auto, Tounsi, Français, English, العربية, Dziri, Libi, Deutsch, Türkçe.
import { useEffect, useRef, useState } from "react";
import { T, type Langue } from "../i18n";
import { arreterLecture, demarrerDictee, LANGUES_MICRO, type Clip, type Enregistrement } from "../voix";

type Props = {
  lang: Langue; occupe: boolean; onEnvoyer: (texte: string, clip?: Clip) => void; brouillon?: { texte: string; n: number };
  onDocument?: (fichier: File) => void; derniereLangue?: string | null;
  continu: boolean; onContinu: (v: boolean) => void; ecouter?: number;   // ecouter : relance du micro (conversation continue)
};

const LIBELLES: Record<Langue, Record<string, string>> = {
  fr: { annuler: "Annuler l'enregistrement", terminer: "Terminer et envoyer", transcription: "Transcription…",
        continu: "Conversation vocale continue : Nejah réécoute après chaque réponse", micro: "Langue du micro" },
  ar: { annuler: "إلغاء التسجيل", terminer: "إنهاء وإرسال", transcription: "جاري تحويل الصوت إلى نص…",
        continu: "محادثة صوتية متواصلة: نجاح يستمع من جديد بعد كل إجابة", micro: "لغة الميكروفون" },
  en: { annuler: "Cancel recording", terminer: "Finish and send", transcription: "Transcribing…",
        continu: "Continuous voice conversation: Nejah listens again after each answer", micro: "Microphone language" },
};

const DOC: Record<Langue, string> = {
  fr: "Contrôler un document de marché (cahier des charges, offre, PV, décompte : PDF, Word ou texte)",
  ar: "تدقيق وثيقة صفقة (كراس شروط، عرض، محضر، كشف : PDF أو Word أو نص)",
  en: "Check a procurement document (specifications, bid, minutes, statement: PDF, Word or text)",
};

const fmtT = (s: number) => `${Math.floor(s / 60)}:${String(Math.floor(s % 60)).padStart(2, "0")}`;

export default function Composer({ lang, occupe, onEnvoyer, brouillon, onDocument, derniereLangue, continu, onContinu, ecouter }: Props) {
  const [texte, setTexte] = useState("");
  const [etat, setEtat] = useState<"repos" | "ecoute" | "transcription">("repos");
  const [message, setMessage] = useState("");
  const [micro, setMicro] = useState(() => { try { return sessionStorage.getItem("nejah_micro") || "auto"; } catch { return "auto"; } });
  const [duree, setDuree] = useState(0);
  const enreg = useRef<Enregistrement | null>(null);
  const zone = useRef<HTMLTextAreaElement>(null);
  const choixFichier = useRef<HTMLInputElement>(null);
  const onde = useRef<HTMLCanvasElement>(null);
  const niveaux = useRef<number[]>([]);
  const L = LIBELLES[lang];
  // valeurs toujours à jour pour les rappels de l'enregistrement (qui dure plus longtemps qu'un rendu)
  const envoyerRef = useRef(onEnvoyer);
  envoyerRef.current = onEnvoyer;
  const occupeRef = useRef(occupe);
  occupeRef.current = occupe;

  useEffect(() => {
    if (!brouillon) return;
    setTexte(brouillon.texte);
    const z = zone.current;
    if (z) {
      z.focus();
      const i = brouillon.texte.search(/…|\.\.\./);
      if (i >= 0) requestAnimationFrame(() => z.setSelectionRange(i, i + (brouillon.texte[i] === "…" ? 1 : 3)));
    }
  }, [brouillon]);

  // l'écran est quitté pendant l'écoute : le micro est libéré
  useEffect(() => () => enreg.current?.annuler(), []);

  // onde en direct et durée (comme la barre de Dalila) : les plus récentes barres arrivent à droite
  useEffect(() => {
    if (etat !== "ecoute") return;
    const t0 = performance.now();
    let raf = 0;
    const dessiner = () => {
      raf = requestAnimationFrame(dessiner);
      setDuree((performance.now() - t0) / 1000);
      const cv = onde.current;
      if (!cv) return;
      const dpr = window.devicePixelRatio || 1, w = cv.clientWidth, h = cv.clientHeight;
      if (!w || !h) return;
      if (cv.width !== Math.round(w * dpr) || cv.height !== Math.round(h * dpr)) { cv.width = Math.round(w * dpr); cv.height = Math.round(h * dpr); }
      const g = cv.getContext("2d")!;
      g.setTransform(dpr, 0, 0, dpr, 0, 0); g.clearRect(0, 0, w, h);
      const bw = 3, gap = 2.5, n = Math.max(1, Math.floor(w / (bw + gap))), vis = niveaux.current.slice(-n), off = n - vis.length;
      g.fillStyle = "#fff";
      for (let i = 0; i < n; i++) {
        const v = i >= off ? vis[i - off] : null;
        const bh = v == null ? 3 : Math.max(3, v * (h - 2));
        g.globalAlpha = v == null ? 0.35 : 0.95;
        g.fillRect(i * (bw + gap), (h - bh) / 2, bw, bh);
      }
    };
    raf = requestAnimationFrame(dessiner);
    return () => cancelAnimationFrame(raf);
  }, [etat]);

  const envoyer = () => {
    const t = texte.trim();
    if (!t || occupe) return;
    onEnvoyer(t);
    setTexte("");
  };

  // modeContinu : passé explicitement quand on vient d'activer ⇄ (l'état React n'est pas encore à jour)
  const ecouterMicro = async (modeContinu = continu) => {
    if (etat !== "repos" || enreg.current) return;
    arreterLecture();                       // on parle : Nejah se tait (comme Dalila)
    setMessage("");
    niveaux.current = [];
    setDuree(0);
    enreg.current = await demarrerDictee(lang, {
      onTexte: (t, clip) => {
        if (occupeRef.current) { setTexte(t); return; }   // une réponse est en cours : le texte attend dans la zone
        envoyerRef.current(t, clip);                      // comme Dalila : le texte reconnu part directement
      },
      onEtat: (e, msg) => {
        if (e === "fini") { enreg.current = null; setEtat("repos"); setMessage(msg ?? ""); }
        else setEtat(e);
      },
      onNiveau: (n) => { niveaux.current.push(n); if (niveaux.current.length > 1200) niveaux.current.shift(); },
    }, { micro, derniere: derniereLangue, continu: modeContinu });
  };

  // conversation continue : le parent demande d'écouter à nouveau quand la réponse a été lue
  useEffect(() => { if (ecouter && continu) ecouterMicro(true); }, [ecouter]);   // eslint-disable-line react-hooks/exhaustive-deps

  const cliquerMicro = () => (etat === "ecoute" ? enreg.current?.arreter() : ecouterMicro());
  const annuler = () => { enreg.current?.annuler(); enreg.current = null; setEtat("repos"); };

  useEffect(() => {                         // Échap : annule l'enregistrement, comme chez Dalila
    if (etat !== "ecoute") return;
    const k = (e: KeyboardEvent) => { if (e.key === "Escape") annuler(); };
    document.addEventListener("keydown", k);
    return () => document.removeEventListener("keydown", k);
  }, [etat]);   // eslint-disable-line react-hooks/exhaustive-deps

  const basculerContinu = () => {
    const v = !continu;
    onContinu(v);
    if (v && etat === "repos") ecouterMicro(true);
    if (!v && etat === "ecoute") annuler();
  };

  return (
    <>
      {message && etat === "repos" && (
        <div className="etat-voix probleme" role="status">
          <span>{message}</span>
          <button className="btn-lien" onClick={() => setMessage("")} aria-label="OK">✕</button>
        </div>
      )}
      <div className={`composer ${etat !== "repos" ? "enregistrement" : ""} ${etat === "transcription" ? "rb-attente" : ""}`}>
        {etat !== "repos" && (
          <div className="recbar">
            <button type="button" className="rb-annuler" onClick={annuler} title={L.annuler} aria-label={L.annuler} disabled={etat === "transcription"}>🗑</button>
            <div className="rb-pilule">
              <span className="rb-point" aria-hidden />
              {etat === "ecoute" ? <canvas ref={onde} className="rb-onde" aria-hidden /> : <span className="rb-occupe">{L.transcription}</span>}
              {etat === "ecoute" && <span className="rb-temps">{fmtT(duree)}</span>}
            </div>
            <button type="button" className="rb-envoyer" onClick={() => enreg.current?.arreter()} title={L.terminer} aria-label={L.terminer} disabled={etat === "transcription"}>➤</button>
          </div>
        )}
        <button className="btn-micro" onClick={cliquerMicro} title={T[lang].micro} aria-label={T[lang].micro}>🎙</button>
        <button className={`btn-continu ${continu ? "actif" : ""}`} onClick={basculerContinu} aria-pressed={continu} title={L.continu} aria-label={L.continu}>⇄</button>
        <select
          className="langue-micro"
          value={micro}
          title={L.micro}
          aria-label={L.micro}
          onChange={(e) => { setMicro(e.target.value); try { sessionStorage.setItem("nejah_micro", e.target.value); } catch { /* stockage indisponible */ } }}
        >
          {LANGUES_MICRO.map((l) => <option key={l.code} value={l.code}>{l.libelle}</option>)}
        </select>
        {onDocument && (
          <>
            <button className="btn-micro btn-doc" onClick={() => choixFichier.current?.click()} disabled={occupe} title={DOC[lang]} aria-label={DOC[lang]}>📎</button>
            <input
              ref={choixFichier}
              type="file"
              hidden
              accept=".pdf,.docx,.txt,application/pdf,application/vnd.openxmlformats-officedocument.wordprocessingml.document,text/plain"
              onChange={(e) => {
                const f = e.target.files?.[0];
                e.target.value = "";
                if (f) onDocument(f);
              }}
            />
          </>
        )}
        <textarea
          ref={zone}
          value={texte}
          rows={1}
          placeholder={T[lang].placeholder}
          onChange={(e) => setTexte(e.target.value)}
          onKeyDown={(e) => {
            if (e.key === "Enter" && !e.shiftKey) {
              e.preventDefault();
              envoyer();
            }
          }}
        />
        <button className="btn-envoyer" onClick={envoyer} disabled={occupe || !texte.trim()} aria-label={T[lang].envoyer}>
          ➤
        </button>
      </div>
    </>
  );
}
