// Client de l'API de Nejah, servie par Dalila sous /api/nejah. Le navigateur ne détient aucune clé :
// seul le code d'accès de l'Espace AFI (saisi à la connexion) accompagne chaque appel.

const BASE = "/api/nejah";

function entetes(json = false): Record<string, string> {
  let code = "";
  try { code = sessionStorage.getItem("dalila_admin") || ""; } catch { /* stockage indisponible */ }
  return { "X-Admin-Token": code, ...(json ? { "Content-Type": "application/json" } : {}) };
}

export type Justification = {
  source: string;
  categorie: "reglementaire" | "contractuel" | "interne_afi" | "indicatif" | string;
  categorie_libelle: string;
  formule: string;
  a_verifier: boolean;
  avertissements: string[];
};

export type OutilAppele = {
  nom: string;
  arguments: Record<string, unknown>;
  resultat: Record<string, any>;
};

export type ReponseChat = {
  session_id: string;
  message: string;
  assistant: string | null;
  moteur: string;
  confidentiel: boolean;
  outils: OutilAppele[];
  suggestions?: string[];
  langue?: string | null;      // langue de la réponse : tn (derja), ar, fr, en
  lecture?: string;            // version parlée (≈ 25 s, une seule langue), comme Dalila
  script?: string | null;      // écriture de la réponse : arab ou latn (arabizi)
  voix_langue?: string | null; // langue de la voix qui lit « lecture » (8 langues)
};

export type Assistant = { id: string; nom: string; description: string; outils: string[] };

export async function envoyer(message: string, sessionId: string | null, lang: string, confidentiel: boolean): Promise<ReponseChat> {
  const r = await fetch(`${BASE}/chat`, {
    method: "POST",
    headers: entetes(true),
    body: JSON.stringify({ message, session_id: sessionId, lang, confidentiel }),
  });
  if (!r.ok) throw new Error(`HTTP ${r.status}`);
  return r.json();
}

async function lire<T>(url: string): Promise<T> {
  const r = await fetch(BASE + url, { headers: entetes() });
  if (!r.ok) throw new Error(`HTTP ${r.status}`);
  return r.json();
}

export type Alerte = {
  code: string;
  niveau: "critique" | "vigilance" | "info";
  message: string;
  justification: Justification;
  recommandation?: string;
  question_suivante?: string;
};

export type FicheMarche = {
  reference: string;
  objet: string;
  mode_passation: string | null;
  phase: string;
  phase_libelle: string;
  duree_contractuelle_j: number | null;
  date_ouverture: string | null;
  date_ca: string | null;
  titulaire: string | null;
  montant_contrat_dt: number | null;
  source: string | null;
  demo: boolean;
  alertes: Alerte[];
  niveau: "critique" | "vigilance" | "info" | "conforme";
  echeances?: { libelle: string; echeance: string; jours_restants: number; justification: Justification }[];
  situation_suivi_afi?: string | null;
  execution?: Execution | null;
};

export type Execution = {
  statut: string;
  date_commencement: string;
  duree_contractuelle_j: number;
  jours_suspendus: number;
  fin_contractuelle: string;
  delai_ecoule_pct: number;
  retard_jours: number;
  avancement_physique_pct: number | null;
  avancement_financier_pct: number | null;
  date_situation: string | null;
  taux_penalite: string | null;
  penalites_indicatives: Record<string, any> | null;
  ordres_service: { type: string; date: string; reference: string | null }[];
  decomptes: { numero: number; montant_ttc: number | null; depot: string | null; constatation: string | null; mandatement: string | null; paiement: string | null }[];
  receptions: { type: string; date: string; reserves: string | null }[];
};

export type TableauDeBord = {
  date_analyse: string;
  nb_marches_et_lots: number;
  nb_demo: number;
  phases: { code: string; libelle: string; nombre: number }[];
  nb_infructueux: number;
  taux_infructuosite_pct: number;
  montant_total_approuve_dt: number;
  nb_critiques: number;
  nb_vigilance: number;
  delai_moyen_insertion_ouverture_j: number | null;
  delai_moyen_evaluation_j: number | null;
  source: string;
};

export const chargerTableauDeBord = () => lire<TableauDeBord>("/marches/tableau-de-bord");
export const chargerMarches = () => lire<{ nombre: number; marches: FicheMarche[] }>("/marches");
export const chargerFiche = (ref: string) => lire<FicheMarche>(`/marches/fiche?reference=${encodeURIComponent(ref)}`);

export async function listerAssistants(): Promise<Assistant[]> {
  return lire<Assistant[]>("/assistants");
}

export type ControleDocument = { message: string; type: string; alertes: number; manquantes: string[] };

/** Contrôle d'un document de marché (PDF, Word, texte) par règles, sans moteur d'IA ; le fichier n'est pas conservé. */
export async function controlerDocument(fichier: File): Promise<ControleDocument> {
  const fd = new FormData();
  fd.append("fichier", fichier);
  const r = await fetch(`${BASE}/documents/controler`, { method: "POST", headers: entetes(), body: fd });
  if (!r.ok) {
    let detail = `HTTP ${r.status}`;
    try { const j = await r.json(); if (typeof j.detail === "string") detail = j.detail; } catch { /* réponse non JSON */ }
    throw new Error(detail);
  }
  return r.json();
}
