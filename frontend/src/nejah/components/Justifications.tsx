// Cartes de justification : montrent les calculs du moteur de règles sous chaque réponse.
// Le jury voit d'où vient chaque chiffre (article, nature de la règle, formule).
import type { ReactElement } from "react";
import type { Justification, OutilAppele } from "../api";
import type { Langue } from "../i18n";
import { CARTES, T } from "../i18n";

const fmt = (n: number | string, dec = 0) =>
  Number(n).toLocaleString("fr-TN", { minimumFractionDigits: dec, maximumFractionDigits: dec });

const fmtDate = (iso: string) => new Date(iso + "T00:00:00").toLocaleDateString("fr-FR");

export function Pied({ j, lang }: { j: Justification; lang: Langue }) {
  return (
    <div className="carte-pied">
      <div className="puces">
        <span className={`puce cat-${j.categorie}`}>{j.categorie_libelle}</span>
        <span className="puce source">{j.source}</span>
        {j.a_verifier && <span className="puce verifier">⚠ {T[lang].aVerifier}</span>}
      </div>
      <details>
        <summary>{T[lang].formule}</summary>
        <code className="formule">{j.formule}</code>
        {j.avertissements.length > 0 && (
          <ul className="avertissements">{j.avertissements.map((a) => <li key={a}>{a}</li>)}</ul>
        )}
      </details>
    </div>
  );
}

function Procedure({ r, lang }: { r: Record<string, any>; lang: Langue }) {
  const c = CARTES[lang];
  return (
    <article className="carte">
      <header>
        <span className="carte-icone">⚖️</span>
        <div>
          <h4>{r.categorie_libelle}</h4>
          <p className="montant">{fmt(r.montant_ttc)} DT TTC</p>
        </div>
        <span className={`etat etat-${r.position}`}>{c[r.position] ?? r.position}</span>
      </header>
      {r.organe_propose && <p className="organe">🏛️ {r.organe_propose}</p>}
      <Pied j={r.justification} lang={lang} />
    </article>
  );
}

function Avancement({ r, lang }: { r: Record<string, any>; lang: Langue }) {
  const c = CARTES[lang];
  return (
    <article className={`carte niveau-${r.niveau}`}>
      <header>
        <span className="carte-icone">📈</span>
        <div><h4>{c.avancementTitre}</h4><p className="montant">{c.ecart} : {r.ecart_points} {c.pts}</p></div>
        <span className={`etat etat-${r.niveau}`}>{c[r.niveau] ?? r.niveau}</span>
      </header>
      <div className="jauges">
        <Jauge libelle={c.avancement} valeur={r.avancement_pct} classe="j-avancement" />
        <Jauge libelle={c.delai} valeur={r.delai_ecoule_pct} classe="j-delai" />
        {r.duree_projetee_pct && (
          <Jauge libelle={c.projection} valeur={r.duree_projetee_pct} classe="j-projection" max={200} />
        )}
      </div>
      {r.retard_projete_jours != null && (
        <p className="alerte-projection">⏱ ≈ {r.retard_projete_jours} {c.retardProjete}</p>
      )}
      <Pied j={r.justification} lang={lang} />
    </article>
  );
}

function Jauge({ libelle, valeur, classe, max = 100 }: { libelle: string; valeur: number; classe: string; max?: number }) {
  return (
    <div className="jauge">
      <span>{libelle}</span>
      <div className="jauge-piste"><div className={`jauge-barre ${classe}`} style={{ width: `${Math.min(valeur / max, 1) * 100}%` }} /></div>
      <strong>{valeur} %</strong>
    </div>
  );
}

function EcheanceCarte({ r, lang }: { r: Record<string, any>; lang: Langue }) {
  return (
    <article className={`carte statut-${r.statut}`}>
      <header>
        <span className="carte-icone">📅</span>
        <div><h4>{r.libelle}</h4><p className="declencheur">{r.declencheur} : {fmtDate(r.date_declencheur)}</p></div>
        <div className="date-echeance">
          <strong>{fmtDate(r.echeance)}</strong>
          {r.jours_restants != null && <small>{r.jours_restants >= 0 ? `J-${r.jours_restants}` : `+${-r.jours_restants} j`}</small>}
        </div>
      </header>
      <Pied j={r.justification} lang={lang} />
    </article>
  );
}

function Penalites({ r, lang }: { r: Record<string, any>; lang: Langue }) {
  const c = CARTES[lang];
  const ratio = Math.min(Number(r.penalite_brute) / Number(r.plafond), 1.5);
  return (
    <article className="carte">
      <header>
        <span className="carte-icone">💰</span>
        <div><h4>{c.penalites} ({r.taux_journalier} {c.parJour})</h4><p className="montant">{fmt(r.penalite_retenue, 3)} DT</p></div>
        {r.plafond_atteint && <span className="etat etat-critique">{c.plafond}</span>}
      </header>
      <div className="jauge">
        <span>{r.jours_retard_retenus} {c.joursRetenus}</span>
        <div className="jauge-piste plafond"><div className="jauge-barre j-delai" style={{ width: `${(ratio / 1.5) * 100}%` }} /></div>
        <strong>{c.max} {fmt(r.plafond, 3)}</strong>
      </div>
      <Pied j={r.justification} lang={lang} />
    </article>
  );
}

function MarchesCritiques({ r, lang }: { r: Record<string, any>; lang: Langue }) {
  const c = CARTES[lang];
  return (
    <article className="carte niveau-critique">
      <header>
        <span className="carte-icone">🚨</span>
        <div>
          <h4>{c.critiquesTitre} — {fmtDate(r.date_analyse)}</h4>
          <p className="declencheur">{r.nb_marches_analyses} {c.analyses}</p>
        </div>
      </header>
      <div className="kpis">
        <div className="kpi k-critique"><strong>{r.nb_critiques}</strong><span>{c.critique}</span></div>
        <div className="kpi k-vigilance"><strong>{r.nb_vigilance}</strong><span>{c.vigilance}</span></div>
        <div className="kpi k-montant"><strong>{fmt(r.montant_critique_dt / 1e6, 1)} M</strong><span>DT {c.enJeu}</span></div>
      </div>
      <ul className="liste-marches">
        {r.marches.map((m: any) => (
          <li key={m.reference}>
            <span className={`pastille p-${m.niveau}`} />
            <div>
              <div className="lm-titre">
                <strong>{m.reference}</strong>{m.demo && <span className="badge-demo">DEMO</span>}
                <span dir="auto">{m.objet}</span>
              </div>
              <small>{m.alertes[0]?.message}</small>
              {m.alertes[0]?.recommandation && <small className="reco-courte">💡 {m.alertes[0].recommandation}</small>}
            </div>
            {m.montant_contrat_dt && <em>{fmt(m.montant_contrat_dt)} DT</em>}
          </li>
        ))}
      </ul>
      <p className="declencheur">{r.methode}</p>
    </article>
  );
}

const RENDUS: Record<string, (p: { r: Record<string, any>; lang: Langue }) => ReactElement> = {
  marches_critiques: MarchesCritiques,
  verifier_procedure: Procedure,
  analyser_avancement: Avancement,
  calculer_echeance: EcheanceCarte,
  calculer_penalites: Penalites,
};

export default function Justifications({ outils, lang }: { outils: OutilAppele[]; lang: Langue }) {
  const cartes = outils.filter((o) => RENDUS[o.nom] && !o.resultat.erreur);
  if (cartes.length === 0) return null;
  return (
    <div className="justifications">
      {cartes.map((o, i) => {
        const Rendu = RENDUS[o.nom];
        return <Rendu key={i} r={o.resultat} lang={lang} />;
      })}
    </div>
  );
}
