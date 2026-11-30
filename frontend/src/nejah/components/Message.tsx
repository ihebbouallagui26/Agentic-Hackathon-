import ReactMarkdown from "react-markdown";
import remarkGfm from "remark-gfm";
import type { ReponseChat } from "../api";
import { T, type Langue } from "../i18n";
import { lireAVoixHaute, type Clip } from "../voix";
import Justifications from "./Justifications";

export type Bulle =
  | { role: "user"; texte: string; clip?: Clip }
  | { role: "nejah"; reponse: ReponseChat }
  | { role: "erreur"; texte: string };

const TEXTE_RECONNU: Record<Langue, string> = { fr: "texte reconnu", ar: "النص المتعرَّف عليه", en: "recognized text" };

const REGLES: Record<Langue, string> = { fr: "Contrôle par règles (sans IA)", ar: "تدقيق بالقواعد (دون ذكاء اصطناعي)", en: "Rule-based check (no AI)" };

function Moteur({ r, lang }: { r: ReponseChat; lang: Langue }) {
  const t = T[lang];
  if (r.moteur === "regles") return <span className="moteur local">📐 {REGLES[lang]}</span>;
  if (r.moteur === "aucun") return <span className="moteur secours">⚡ {t.moteurAucun}</span>;
  if (r.moteur.startsWith("ollama")) return <span className="moteur local">🔒 {t.moteurLocal}</span>;
  return <span className="moteur cloud">☁ {t.moteurCloud}</span>;
}

type Props = { bulle: Bulle; lang: Langue; dernier?: boolean; occupe?: boolean; onSuggestion?: (q: string) => void };

export default function Message({ bulle, lang, dernier = false, occupe = false, onSuggestion }: Props) {
  if (bulle.role === "user") {
    const c = bulle.clip;
    if (!c) return <div className="bulle user">{bulle.texte}</div>;
    // message vocal : silhouette de l'onde et durée (l'audio n'est pas conservé), puis le texte reconnu
    return (
      <div className="bulle user voix" dir="auto">
        <div className="vclip" aria-hidden>
          <span>🎙</span>
          <span className="vbarres">{c.pics.map((p, i) => <i key={i} style={{ height: `${Math.round(18 + 82 * p)}%` }} />)}</span>
          <span className="vduree">{`${Math.floor(c.duree / 60)}:${String(Math.floor(c.duree % 60)).padStart(2, "0")}`}</span>
        </div>
        <span className="voix-tag">{TEXTE_RECONNU[lang]}</span>
        {bulle.texte}
      </div>
    );
  }
  if (bulle.role === "erreur") return <div className="bulle erreur">{bulle.texte}</div>;

  const r = bulle.reponse;
  return (
    <div className="ligne-nejah">
      <img className="avatar" src="/static/img/nejah/nejah-avatar.png" alt="" />
      <div className="bulle nejah">
        <div className="contenu" dir="auto">
          <ReactMarkdown remarkPlugins={[remarkGfm]}>{r.message}</ReactMarkdown>
        </div>
        <Justifications outils={r.outils} lang={lang} />
        {dernier && onSuggestion && r.suggestions && r.suggestions.length > 0 && (
          <div className="suggestions">
            <span className="suggestions-titre">➜ {T[lang].suite}</span>
            {r.suggestions.map((s) => (
              <button key={s} className="suggestion" dir="auto" disabled={occupe} onClick={() => onSuggestion(s)}>{s}</button>
            ))}
          </div>
        )}
        <footer className="meta">
          <Moteur r={r} lang={lang} />
          <button className="btn-lien" onClick={() => lireAVoixHaute(r.lecture || r.message, lang, r.voix_langue || r.langue)}>🔊 {T[lang].ecouter}</button>
        </footer>
      </div>
    </div>
  );
}
