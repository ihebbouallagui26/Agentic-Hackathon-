import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import { BrowserRouter } from "react-router-dom";
import App from "./App";

// Nejah (agent marchés publics) pour l'Espace AFI : chargé seulement quand l'Espace AFI l'affiche.
type Nejah = typeof import("./nejah");
let nejah: Nejah | null = null;
(window as unknown as { NejahDashboard: unknown }).NejahDashboard = {
  // el : un élément neuf de la zone principale ; s'il a été remplacé pendant le chargement (autre écran choisi), on n'affiche rien
  mount: async (el: HTMLElement, opts?: Parameters<Nejah["mount"]>[1]) => {
    nejah ??= await import("./nejah");
    if (el.isConnected) nejah.mount(el, opts);
  },
  unmount: () => nejah?.unmount(),
  reset: () => nejah?.reset(),
};

createRoot(document.getElementById("root")!).render(
  <StrictMode>
    <BrowserRouter>
      <App />
    </BrowserRouter>
  </StrictMode>,
);
