// Point d'entrée de Nejah pour l'Espace AFI (page historique static/admin.html) :
//   window.NejahDashboard.mount(element, { vue: "chat" | "dg", onVue })  →  affiche Nejah dans l'élément ;
//   window.NejahDashboard.unmount()                                       →  le retire (la conversation est gardée).
import { StrictMode } from "react";
import { createRoot, type Root } from "react-dom/client";
import NejahApp from "./NejahApp";
import { definirEtat, type Vue } from "./etat";
import "./nejah-base.css";
import "./nejah.css";

let racine: Root | null = null;
let conteneur: HTMLDivElement | null = null;

export function mount(el: HTMLElement, opts: { vue?: Vue; onVue?: (v: Vue) => void } = {}) {
  definirEtat({ vue: opts.vue === "dg" ? "dg" : "chat", onVue: opts.onVue });
  if (!conteneur) {
    conteneur = document.createElement("div");
    conteneur.className = "nejah-host";
    racine = createRoot(conteneur);
    racine.render(<StrictMode><NejahApp /></StrictMode>);
  }
  el.closest("main")?.classList.add("nejah-on");
  el.appendChild(conteneur);
}

export function unmount() {
  document.querySelectorAll("main.nejah-on").forEach((m) => m.classList.remove("nejah-on"));
  conteneur?.remove();
}

/** Ferme définitivement Nejah (déconnexion de l'Espace AFI) : la conversation est effacée. */
export function reset() {
  unmount();
  racine?.unmount();
  racine = null;
  conteneur = null;
}
