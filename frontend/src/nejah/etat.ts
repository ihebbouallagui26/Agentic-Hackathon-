// État partagé entre l'Espace AFI (page historique) et Nejah (React) : l'écran affiché.
export type Vue = "chat" | "dg";
type Etat = { vue: Vue; onVue?: (v: Vue) => void };

let etat: Etat = { vue: "chat" };
const ecouteurs = new Set<() => void>();

export const lireEtat = () => etat;

export function abonner(f: () => void) {
  ecouteurs.add(f);
  return () => ecouteurs.delete(f);
}

export function definirEtat(e: Etat) {
  etat = e;
  ecouteurs.forEach((f) => f());
}

/** Nejah demande un autre écran (ex. « Synthèse » du tableau de bord → discussion) : l'Espace AFI met son menu à jour. */
export function changerVue(v: Vue) {
  if (etat.onVue) etat.onVue(v);
  else definirEtat({ ...etat, vue: v });
}
