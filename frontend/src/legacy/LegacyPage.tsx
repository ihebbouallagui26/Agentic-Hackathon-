import { useEffect, useRef } from "react";

/**
 * Pont de migration : affiche une page historique (HTML + CSS + JavaScript sans React) à l'intérieur de l'application React.
 *
 * 1. la page est lue depuis /static/… ;
 * 2. ses feuilles de style et polices sont ajoutées au <head> ;
 * 3. son contenu est placé dans un conteneur « display: contents » (la mise en page d'origine reste intacte) ;
 * 4. ses scripts sont exécutés dans l'ordre (une page historique ne démarre qu'une fois par document :
 *    revenir dessus après une autre page recharge le document, sans double initialisation).
 *
 * Les composants seront portés en React un par un ; cette page disparaîtra quand tout sera porté.
 */
export default function LegacyPage({ src, title }: { src: string; title: string }) {
  const host = useRef<HTMLDivElement>(null);

  useEffect(() => {
    const w = window as unknown as { __legacyPage?: string };
    if (w.__legacyPage) {
      if (w.__legacyPage !== src) window.location.reload();   // une autre page historique tourne déjà dans ce document
      return;                                                  // React StrictMode : second appel en développement
    }
    w.__legacyPage = src;
    document.title = title;
    (async () => {
      const html = await (await fetch(src, { cache: "no-cache" })).text();
      const doc = new DOMParser().parseFromString(html, "text/html");
      if (doc.title) document.title = doc.title;
      document.documentElement.lang = doc.documentElement.lang || "fr";
      // styles : liens versionnés (cache), styles en ligne
      const ver = Date.now();
      const loading: Promise<void>[] = [];
      for (const el of Array.from(doc.head.querySelectorAll('link[rel="stylesheet"], style'))) {
        const copy = el.cloneNode(true) as HTMLElement;
        if (copy instanceof HTMLLinkElement) {
          if (copy.getAttribute("href")?.startsWith("/static/")) copy.href = copy.getAttribute("href")!.split("?")[0] + "?v=" + ver;
          // la carte mesure son conteneur au démarrage : on attend que les styles soient appliqués (4 s au plus)
          loading.push(new Promise((ok) => { copy.onload = () => ok(); copy.onerror = () => ok(); setTimeout(ok, 4000); }));
        }
        document.head.appendChild(copy);
      }
      await Promise.all(loading);
      const scripts = Array.from(doc.body.querySelectorAll("script"));
      scripts.forEach((s) => s.remove());
      host.current!.innerHTML = doc.body.innerHTML;
      for (const s of scripts) {
        if (s.type === "importmap") continue;                // déjà déclarée dans index.html
        await new Promise<void>((done) => {
          const el = document.createElement("script");
          for (const a of Array.from(s.attributes)) el.setAttribute(a.name, a.value);
          if (s.src) {
            if (s.getAttribute("src")!.startsWith("/static/")) el.src = s.getAttribute("src")!.split("?")[0] + "?v=" + ver;
            el.onload = () => done();
            el.onerror = () => done();
          } else {
            el.textContent = s.textContent;
          }
          document.body.appendChild(el);
          if (!s.src) done();
        });
      }
    })();
  }, [src, title]);

  return <div ref={host} className="legacy-host" style={{ display: "contents" }} />;
}
