// Section « Suivi d'exécution » de la fiche d'un marché.
import type { Execution as Ex } from "../api";
import { EXEC, type Langue } from "../i18n";

const fmtDate = (iso: string | null) => (iso ? new Date(iso + "T00:00:00").toLocaleDateString("fr-FR") : "—");
const fmt = (n: number, dec = 0) => n.toLocaleString("fr-TN", { minimumFractionDigits: dec, maximumFractionDigits: dec });

function Barre({ libelle, valeur, classe }: { libelle: string; valeur: number; classe: string }) {
  return (
    <div className="jauge">
      <span>{libelle}</span>
      <div className="jauge-piste"><div className={`jauge-barre ${classe}`} style={{ width: `${Math.min(valeur, 100)}%` }} /></div>
      <strong>{fmt(valeur, valeur % 1 ? 1 : 0)} %</strong>
    </div>
  );
}

export default function Execution({ ex, lang }: { ex: Ex; lang: Langue }) {
  const t = EXEC[lang];
  const typesOS: Record<string, string> = { commencement: t.commencement_t, arret: t.arret, reprise: t.reprise };
  return (
    <section className="execution">
      <h3>{t.titre}</h3>
      <div className="exec-dates">
        <div><small>{t.commencement}</small><strong>{fmtDate(ex.date_commencement)}</strong></div>
        <div className={ex.retard_jours > 0 ? "depasse" : ""}>
          <small>{t.fin}</small><strong>{fmtDate(ex.fin_contractuelle)}</strong>
          {ex.jours_suspendus > 0 && <em>+{ex.jours_suspendus} {t.suspendus}</em>}
        </div>
        {ex.retard_jours > 0 && <div className="depasse"><small>{t.retard}</small><strong>{ex.retard_jours} {t.jours}</strong></div>}
      </div>

      <div className="jauges">
        <Barre libelle={t.delai} valeur={ex.delai_ecoule_pct} classe="j-delai" />
        {ex.avancement_physique_pct != null && <Barre libelle={t.avancement} valeur={ex.avancement_physique_pct} classe="j-avancement" />}
        {ex.avancement_financier_pct != null && <Barre libelle={t.financier} valeur={ex.avancement_financier_pct} classe="j-financier" />}
      </div>
      {ex.date_situation && <p className="dg-aide">{t.situation} {fmtDate(ex.date_situation)}</p>}

      {ex.penalites_indicatives && (
        <div className="exec-penalites">
          <strong>{t.penalites} : {fmt(Number(ex.penalites_indicatives.penalite_retenue), 3)} DT</strong>
          <code className="formule">{ex.penalites_indicatives.justification.formule}</code>
          <small>{t.validation}</small>
        </div>
      )}

      <h4>{t.os}</h4>
      <ol className="exec-os">
        {ex.ordres_service.map((o, i) => (
          <li key={i} className={`os-${o.type}`}><span>{typesOS[o.type] ?? o.type}</span><strong>{fmtDate(o.date)}</strong><small>{o.reference}</small></li>
        ))}
      </ol>

      {ex.decomptes.length > 0 && (<>
        <h4>{t.decomptes}</h4>
        <table className="dg-table exec-table">
          <thead><tr><th>N°</th><th className="num">TTC</th><th>{t.depot}</th><th>{t.constatation}</th><th>{t.mandatement}</th><th>{t.paiement}</th></tr></thead>
          <tbody>{ex.decomptes.map((d) => (
            <tr key={d.numero}>
              <td>{d.numero}</td><td className="num">{d.montant_ttc != null ? fmt(d.montant_ttc) : "—"}</td>
              <td>{fmtDate(d.depot)}</td><td className={d.depot && !d.constatation ? "attente" : ""}>{fmtDate(d.constatation)}</td>
              <td className={d.constatation && !d.mandatement ? "attente" : ""}>{fmtDate(d.mandatement)}</td>
              <td className={d.mandatement && !d.paiement ? "attente" : ""}>{fmtDate(d.paiement)}</td>
            </tr>))}
          </tbody>
        </table>
      </>)}

      {ex.receptions.length > 0 && (<>
        <h4>{t.receptions}</h4>
        <ul className="exec-receptions">
          {ex.receptions.map((r) => <li key={r.type}><strong>{r.type === "provisoire" ? t.provisoire : t.definitive}</strong> — {fmtDate(r.date)}{r.reserves && <small> · {r.reserves}</small>}</li>)}
        </ul>
      </>)}
    </section>
  );
}
