// Tableau de bord de la Direction Générale : indicateurs, cycle de vie, liste des marchés et fiche détaillée.
import { useEffect, useMemo, useState } from "react";
import {
  chargerFiche, chargerMarches, chargerTableauDeBord,
  type FicheMarche, type TableauDeBord,
} from "../api";
import { DG, T, type Langue } from "../i18n";
import { Pied } from "./Justifications";
import Execution from "./Execution";

const PHASES_LIB: Record<string, { ar: string; en: string }> = {
  programme: { ar: "مبرمجة", en: "Planned" },
  publie: { ar: "منشورة – الفتح قادم", en: "Published – opening ahead" },
  en_evaluation: { ar: "بصدد تقييم العروض", en: "Bid evaluation" },
  rapport_evalue: { ar: "تقرير التقييم جاهز", en: "Evaluation report received" },
  en_commission: { ar: "لدى لجنة المراقبة", en: "With the control committee" },
  attente_ca: { ar: "رأي إيجابي – في انتظار مجلس الإدارة", en: "Committee approved – awaiting Board" },
  attente_signature: { ar: "مصادق عليها – في انتظار الإمضاء", en: "Board approved – awaiting signature" },
  contrat_signe: { ar: "عقد ممضى", en: "Contract signed" },
  contrat_enregistre: { ar: "عقد مسجل", en: "Contract registered" },
  en_execution: { ar: "في طور التنفيذ", en: "In execution" },
  execution_arretee: { ar: "تنفيذ متوقف (أجل معلق)", en: "Execution stopped (time suspended)" },
  reception_provisoire: { ar: "قبول وقتي", en: "Provisional acceptance" },
  reception_definitive: { ar: "قبول نهائي", en: "Final acceptance" },
  infructueux: { ar: "غير مثمرة", en: "Unsuccessful" },
};

const ICONE_NIVEAU: Record<string, string> = { critique: "▲", vigilance: "◆", info: "ℹ", conforme: "✓" };
const ORDRE_NIVEAU: Record<string, number> = { critique: 0, vigilance: 1, info: 2, conforme: 3 };

const fmt = (n: number, dec = 0) => n.toLocaleString("fr-TN", { minimumFractionDigits: dec, maximumFractionDigits: dec });
const fmtDate = (iso: string) => new Date(iso + "T00:00:00").toLocaleDateString("fr-FR");

function libellePhase(code: string, fr: string, lang: Langue) {
  return lang === "fr" ? fr : PHASES_LIB[code]?.[lang] ?? fr;
}

function Niveau({ n, lang }: { n: string; lang: Langue }) {
  const t = DG[lang];
  return <span className={`niveau-badge nb-${n}`}><i aria-hidden>{ICONE_NIVEAU[n]}</i>{t[n] ?? n}</span>;
}

export function Demo({ lang }: { lang: Langue }) {
  return <span className="badge-demo" title={DG[lang].demoAide}>{DG[lang].demo}</span>;
}

function Kpi({ valeur, libelle, classe = "" }: { valeur: string; libelle: string; classe?: string }) {
  return (
    <div className={`dg-kpi ${classe}`}>
      <strong>{valeur}</strong>
      <span>{libelle}</span>
    </div>
  );
}

function CycleDeVie({ tb, lang }: { tb: TableauDeBord; lang: Langue }) {
  const t = DG[lang];
  const [survol, setSurvol] = useState<string | null>(null);
  const max = Math.max(...tb.phases.map((p) => p.nombre), 1);
  return (
    <section className="dg-panneau">
      <h3>{t.pipeline}</h3>
      <p className="dg-aide">{t.pipelineAide}</p>
      <div className="barres" role="table" aria-label={t.pipeline}>
        {tb.phases.map((p) => (
          <div
            key={p.code}
            role="row"
            className={`barre-ligne ${p.nombre === 0 ? "vide" : ""} ${survol === p.code ? "survol" : ""}`}
            onMouseEnter={() => setSurvol(p.code)}
            onMouseLeave={() => setSurvol(null)}
          >
            <span role="cell" className="barre-libelle">{libellePhase(p.code, p.libelle, lang)}</span>
            <span role="cell" className="barre-piste">
              {p.nombre > 0 && <span className={`barre-valeur ${p.code === "infructueux" ? "neutre" : ""}`} style={{ width: `${(p.nombre / max) * 100}%` }} />}
              {survol === p.code && p.nombre > 0 && (
                <span className="infobulle">{p.nombre} / {tb.nb_marches_et_lots} · {fmt((100 * p.nombre) / tb.nb_marches_et_lots, 0)} %</span>
              )}
            </span>
            <strong role="cell" className="barre-nombre">{p.nombre}</strong>
          </div>
        ))}
      </div>
    </section>
  );
}

function Fiche({ reference, lang, onFermer, onDemander }: {
  reference: string; lang: Langue; onFermer: () => void; onDemander: (q: string) => void;
}) {
  const t = DG[lang];
  const [f, setF] = useState<FicheMarche | null>(null);
  useEffect(() => { chargerFiche(reference).then(setF).catch(() => setF(null)); }, [reference]);

  return (
    <div className="tiroir-fond" onClick={onFermer}>
      <aside className="tiroir" onClick={(e) => e.stopPropagation()} role="dialog" aria-label={reference}>
        <button className="tiroir-fermer" onClick={onFermer} aria-label={t.fermer}>✕</button>
        {!f ? <p>{t.chargement}</p> : (
          <>
            <Niveau n={f.niveau} lang={lang} />
            {f.demo && <Demo lang={lang} />}
            <h2>{f.reference}</h2>
            <p className="tiroir-objet" dir="auto">{f.objet}</p>
            <dl className="tiroir-infos">
              <dt>{t.phase}</dt><dd>{libellePhase(f.phase, f.phase_libelle, lang)}</dd>
              <dt>{t.mode}</dt><dd>{f.mode_passation ?? "—"}</dd>
              <dt>{t.titulaire}</dt><dd>{f.titulaire ?? "—"}</dd>
              <dt>{t.montant}</dt><dd>{f.montant_contrat_dt != null ? fmt(f.montant_contrat_dt, 3) : "—"}</dd>
              <dt>{t.ouverture}</dt><dd>{f.date_ouverture ? fmtDate(f.date_ouverture) : "—"}</dd>
              <dt>{t.ca}</dt><dd>{f.date_ca ? fmtDate(f.date_ca) : "—"}</dd>
              <dt>{t.duree}</dt><dd>{f.duree_contractuelle_j ? `${f.duree_contractuelle_j} ${t.jours}` : "—"}</dd>
              {f.situation_suivi_afi && <><dt>{t.situation}</dt><dd dir="auto">{f.situation_suivi_afi}</dd></>}
            </dl>

            {f.execution && <Execution ex={f.execution} lang={lang} />}

            {f.echeances && f.echeances.length > 0 && (
              <section>
                <h3>{t.echeances}</h3>
                <ol className="frise">
                  {f.echeances.map((e) => (
                    <li key={e.libelle} className={e.jours_restants < 0 ? "passee" : "a-venir"}>
                      <span className="frise-point" />
                      <strong>{e.libelle.includes("J60") ? "J60" : e.libelle.includes("J90") ? "J90" : "J120"}</strong>
                      <span>{fmtDate(e.echeance)}</span>
                      <small>{e.jours_restants < 0 ? `+${-e.jours_restants} ${t.jours}` : `J-${e.jours_restants}`}</small>
                    </li>
                  ))}
                </ol>
              </section>
            )}

            <section>
              <h3>{t.alertes}</h3>
              {f.alertes.length === 0 && <p className="dg-aide">{t.aucune}</p>}
              {f.alertes.map((a) => (
                <article key={a.code} className={`carte niveau-${a.niveau}`}>
                  <p className="alerte-message"><Niveau n={a.niveau} lang={lang} /> {a.message}</p>
                  {a.recommandation && (
                    <div className="recommandation">
                      <p><span aria-hidden>💡</span> <strong>{T[lang].recommandation} :</strong> {a.recommandation}</p>
                      {a.question_suivante && (
                        <button className="btn-demander" onClick={() => onDemander(a.question_suivante!)}>
                          <img src="/static/img/nejah/nejah-avatar.png" alt="" /> {T[lang].demander}
                        </button>
                      )}
                    </div>
                  )}
                  <Pied j={a.justification} lang={lang} />
                </article>
              ))}
            </section>
            {f.source && <p className="dg-aide">{t.source} : {f.source}</p>}
          </>
        )}
      </aside>
    </div>
  );
}

export default function TableauDG({ lang, onSynthese }: { lang: Langue; onSynthese: (q: string) => void }) {
  const t = DG[lang];
  const [tb, setTb] = useState<TableauDeBord | null>(null);
  const [marches, setMarches] = useState<FicheMarche[]>([]);
  const [erreur, setErreur] = useState(false);
  const [filtre, setFiltre] = useState<"tous" | "critique" | "vigilance">("tous");
  const [recherche, setRecherche] = useState("");
  const [selection, setSelection] = useState<string | null>(null);

  useEffect(() => {
    Promise.all([chargerTableauDeBord(), chargerMarches()])
      .then(([a, b]) => { setTb(a); setMarches(b.marches); })
      .catch(() => setErreur(true));
  }, []);

  const visibles = useMemo(() => {
    const q = recherche.trim().toLowerCase();
    return marches
      .filter((m) => filtre === "tous" || m.niveau === filtre)
      .filter((m) => !q || `${m.reference} ${m.objet} ${m.titulaire ?? ""}`.toLowerCase().includes(q))
      .sort((a, b) => ORDRE_NIVEAU[a.niveau] - ORDRE_NIVEAU[b.niveau] || (b.montant_contrat_dt ?? 0) - (a.montant_contrat_dt ?? 0));
  }, [marches, filtre, recherche]);

  if (erreur) return <div className="dg"><p className="bulle erreur">{t.erreur}</p></div>;
  if (!tb) return <div className="dg"><p className="dg-aide">{t.chargement}</p></div>;

  return (
    <div className="dg">
      <header className="dg-entete">
        <div>
          <h2>{t.titre}</h2>
          <p className="dg-aide">{t.au} {fmtDate(tb.date_analyse)} · {tb.source}</p>
        </div>
        <button className="btn-synthese" onClick={() => onSynthese(t.questionSynthese)}>
          <img src="/static/img/nejah/nejah-avatar.png" alt="" /> {t.synthese}
        </button>
      </header>

      <div className="dg-kpis">
        <Kpi valeur={String(tb.nb_marches_et_lots)} libelle={tb.nb_demo ? `${t.marches} (${t.dont} ${tb.nb_demo} ${t.fictifs})` : t.marches} />
        <Kpi valeur={String(tb.nb_critiques)} libelle={`▲ ${t.critiques}`} classe="kpi-critique" />
        <Kpi valeur={String(tb.nb_vigilance)} libelle={`◆ ${t.vigilance}`} classe="kpi-vigilance" />
        <Kpi valeur={`${fmt(tb.montant_total_approuve_dt / 1e6, 1)} M DT`} libelle={t.approuve} />
        <Kpi valeur={`${fmt(tb.taux_infructuosite_pct, 1)} %`} libelle={t.infructuosite} />
        <Kpi valeur={tb.delai_moyen_evaluation_j != null ? `${fmt(tb.delai_moyen_evaluation_j)} ${t.jours}` : "—"} libelle={t.delaiEval} />
      </div>

      <CycleDeVie tb={tb} lang={lang} />

      <section className="dg-panneau">
        <div className="dg-filtres">
          <h3>{t.liste} <small>({visibles.length})</small></h3>
          <div className="puces-filtre">
            {(["tous", "critique", "vigilance"] as const).map((f) => (
              <button key={f} className={filtre === f ? "actif" : ""} onClick={() => setFiltre(f)}>
                {f === "tous" ? t.tous : <><i aria-hidden>{ICONE_NIVEAU[f]}</i> {t[f]}</>}
              </button>
            ))}
          </div>
          <input className="dg-recherche" value={recherche} onChange={(e) => setRecherche(e.target.value)} placeholder={t.rechercher} />
        </div>
        <div className="dg-table-conteneur">
          <table className="dg-table">
            <thead>
              <tr><th>{t.niveau}</th><th>{t.reference}</th><th>{t.objet}</th><th>{t.phase}</th><th>{t.titulaire}</th><th className="num">{t.montant}</th><th>{t.alerte}</th></tr>
            </thead>
            <tbody>
              {visibles.map((m) => (
                <tr key={m.reference} onClick={() => setSelection(m.reference)} tabIndex={0}
                    onKeyDown={(e) => e.key === "Enter" && setSelection(m.reference)}>
                  <td><Niveau n={m.niveau} lang={lang} /></td>
                  <td className="ref">{m.reference}{m.demo && <Demo lang={lang} />}</td>
                  <td className="objet" dir="auto"><span className="clamp">{m.objet}</span></td>
                  <td>{libellePhase(m.phase, m.phase_libelle, lang)}</td>
                  <td>{m.titulaire ?? "—"}</td>
                  <td className="num">{m.montant_contrat_dt != null ? fmt(m.montant_contrat_dt) : "—"}</td>
                  <td className="alerte-cellule"><span className="clamp">{m.alertes[0]?.message ?? t.aucune}</span></td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </section>

      {selection && <Fiche reference={selection} lang={lang} onFermer={() => setSelection(null)}
                          onDemander={(q) => { setSelection(null); onSynthese(q); }} />}
    </div>
  );
}
