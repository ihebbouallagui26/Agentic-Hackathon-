import { PerformanceMonitor } from "@react-three/drei";
import { Canvas } from "@react-three/fiber";
import gsap from "gsap";
import { ScrollTrigger } from "gsap/ScrollTrigger";
import Lenis from "lenis";
import { lazy, Suspense, useEffect, useLayoutEffect, useRef, useState } from "react";
import BrandMark from "../components/BrandMark";
import SceneBridge from "../three/SceneBridge";
import { story } from "../three/story";
import "./landing.css";

gsap.registerPlugin(ScrollTrigger);
const IndustrialScene = lazy(() => import("../three/IndustrialScene"));

const STEPS = [
  { n: "01", t: "Décrivez votre projet", d: "Usine, entrepôt, atelier ou bureaux : en français, en arabe ou en derja. Dalila comprend votre activité et adapte la maquette 3D des lots à votre projet." },
  { n: "02", t: "Dalila compare pour vous", d: "Zones, prix au mètre carré, surface, distance au port ou à l'autoroute, avantages en zone de développement régional : tout vient des données officielles de l'AFI." },
  { n: "03", t: "Visitez le lot, préparez la demande", d: "Ouvrez le lot recommandé en 3D, puis laissez Dalila préremplir votre demande d'acquisition. Rien n'est envoyé sans votre accord." },
];
const LANGS = ["n7eb lot 3000 m² 9rib mel port", "أريد قطعة أرض قرب الميناء", "Je cherche un terrain à Sfax", "I need a plot near the highway", "Ich suche ein Grundstück", "Liman yakınında arsa"];

function useWebGL() {
  const [ok] = useState(() => {
    try { const c = document.createElement("canvas"); return !!(c.getContext("webgl2") || c.getContext("webgl")); } catch { return false; }
  });
  return ok;
}

export default function Landing() {
  const root = useRef<HTMLDivElement>(null);
  const stage = useRef<HTMLDivElement>(null);
  const [visible, setVisible] = useState(true);      // rendu 3D en pause hors écran
  const [dpr, setDpr] = useState(1.6);                 // baisse si l'appareil rame (PerformanceMonitor)
  const [stats, setStats] = useState({ zones: 50, lots: 679, gouv: 24 });
  const webgl = useWebGL();
  const go = () => { window.location.href = "/carte"; };   // la carte démarre dans un document neuf

  // chiffres réels de l'AFI
  useEffect(() => {
    fetch("/api/zones").then((r) => r.json()).then((zs: { lots_disponibles: number; gouvernorat: string }[]) => {
      setStats({ zones: zs.length, lots: zs.reduce((s, z) => s + (z.lots_disponibles || 0), 0), gouv: new Set(zs.map((z) => z.gouvernorat)).size });
    }).catch(() => {});
    document.title = "Dalila — Agence Foncière Industrielle";
  }, []);

  // le rendu 3D s'arrête quand la scène sort de l'écran
  useEffect(() => {
    if (!stage.current) return;
    const io = new IntersectionObserver(([e]) => setVisible(e.isIntersecting), { rootMargin: "100px" });
    io.observe(stage.current);
    return () => io.disconnect();
  }, []);

  // défilement fluide (Lenis) + animations liées au défilement (GSAP), annulées proprement au démontage
  useLayoutEffect(() => {
    const lenis = story.reduced ? null : new Lenis({ lerp: 0.1 });
    const tick = (t: number) => lenis?.raf(t * 1000);
    if (lenis) { lenis.on("scroll", ScrollTrigger.update); gsap.ticker.add(tick); gsap.ticker.lagSmoothing(0); }

    const ctx = gsap.context(() => {
      const mm = gsap.matchMedia();
      // entrée : titre, texte, boutons (éléments distincts de ceux animés au défilement)
      mm.add("(prefers-reduced-motion: no-preference)", () => {
        gsap.from(".hero-line > span", { yPercent: 110, duration: 1.1, ease: "expo.out", stagger: 0.08, delay: 0.15 });
        gsap.from(".hero-fade", { y: 18, opacity: 0, duration: 0.9, ease: "power3.out", stagger: 0.08, delay: 0.55 });
        gsap.to(story, { build: 1.4, duration: 2.6, ease: "power2.out", delay: 0.3 });
        // cartes qui entrent au défilement
        gsap.utils.toArray<HTMLElement>(".reveal").forEach((el) => {
          gsap.from(el, { y: 40, opacity: 0, duration: 0.9, ease: "power3.out", scrollTrigger: { trigger: el, start: "top 85%" } });
        });
        // chiffres qui comptent
        gsap.utils.toArray<HTMLElement>("[data-count]").forEach((el) => {
          const end = Number(el.dataset.count); const o = { v: 0 };
          gsap.to(o, { v: end, duration: 1.6, ease: "power2.out", scrollTrigger: { trigger: el, start: "top 90%" },
            onUpdate: () => { el.textContent = Math.round(o.v).toLocaleString("fr-FR"); } });
        });
      });
      mm.add("(prefers-reduced-motion: reduce)", () => { story.build = 1.4; });

      // la scène suit le défilement de la zone « histoire » (accueil + 3 étapes)
      ScrollTrigger.create({
        trigger: ".story", start: "top top", end: "bottom bottom", scrub: true,
        onUpdate: (s) => { story.p = s.progress; },
      });
      // étape active mise en évidence
      gsap.utils.toArray<HTMLElement>(".step").forEach((el) => {
        ScrollTrigger.create({ trigger: el, start: "top 60%", end: "bottom 40%", toggleClass: { targets: el, className: "is-on" } });
      });
    }, root);

    // parallaxe à la souris (adouci par quickTo)
    const qx = gsap.quickTo(story, "mx", { duration: 1.2, ease: "power3.out" });
    const qy = gsap.quickTo(story, "my", { duration: 1.2, ease: "power3.out" });
    const onMove = (e: PointerEvent) => { qx((e.clientX / innerWidth) * 2 - 1); qy((e.clientY / innerHeight) * 2 - 1); };
    if (!story.reduced) window.addEventListener("pointermove", onMove);

    return () => {
      window.removeEventListener("pointermove", onMove);
      ctx.revert();
      if (lenis) { gsap.ticker.remove(tick); lenis.destroy(); }
      story.p = 0;
    };
  }, []);

  return (
    <div className="landing" ref={root}>
      <header className="lp-top">
        <a className="lp-skip" href="#contenu">Aller au contenu</a>
        <div className="lp-top-side" />
        <a className="lp-brand" href="/" aria-label="Accueil AFI"><BrandMark /></a>
        <div className="lp-top-side end"><a href="/demande">Déposer une demande</a><a className="lp-login" href="/carte?connexion=1">Se connecter</a></div>
      </header>

      <main id="contenu">
        {/* ---------- accueil + 3 étapes : la scène 3D reste fixe pendant que le texte défile ---------- */}
        <section className="story">
          <div className="stage" ref={stage} aria-hidden="true">
            {webgl ? (
              <Canvas
                className="stage-canvas"
                frameloop={visible ? "always" : "never"}
                dpr={[1, dpr]}
                camera={{ position: [19, 15, 20], fov: 30, near: 0.1, far: 200 }}
                gl={{ antialias: true, alpha: true, preserveDrawingBuffer: import.meta.env.DEV }}
              >
                <PerformanceMonitor onDecline={() => setDpr(1)} onIncline={() => setDpr(1.6)} />
                <SceneBridge name="zone">
                  <Suspense fallback={null}><IndustrialScene /></Suspense>
                </SceneBridge>
              </Canvas>
            ) : (
              <div className="stage-fallback" />
            )}
          </div>

          <div className="panel hero">
            <p className="eyebrow hero-fade">Agence Foncière Industrielle · Tunisie</p>
            <h1>
              <span className="hero-line"><span>Le terrain industriel</span></span>
              <span className="hero-line"><span>de votre projet,</span></span>
              <span className="hero-line"><span className="accent">avec Dalila.</span></span>
            </h1>
            <p className="lead hero-fade">
              Dalila, la conseillère de l'AFI, trouve avec vous le lot adapté à votre activité, compare les zones
              et prépare votre demande — dans votre langue, à l'écrit comme à la voix.
            </p>
            <div className="cta-row hero-fade">
              <button className="btn primary" onClick={go}>
                Demander à Dalila de vous aider
                <svg viewBox="0 0 24 24" width="18" height="18" aria-hidden="true"><path d="M5 12h14M13 6l6 6-6 6" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" /></svg>
              </button>
              <a className="btn ghost" href="#comment">Comment ça marche</a>
            </div>
            <p className="hero-note hero-fade">Données officielles de l'AFI · aucun chiffre inventé</p>
          </div>

          <div id="comment" className="steps">
            {STEPS.map((s) => (
              <article key={s.n} className="panel step">
                <span className="step-n">{s.n}</span>
                <h2>{s.t}</h2>
                <p>{s.d}</p>
              </article>
            ))}
          </div>
        </section>

        {/* ---------- chiffres ---------- */}
        <section className="figures" aria-label="Chiffres clés">
          <div className="fig reveal"><b data-count={stats.zones}>{stats.zones}</b><span>zones industrielles</span></div>
          <div className="fig reveal"><b data-count={stats.lots}>{stats.lots.toLocaleString("fr-FR")}</b><span>lots disponibles</span></div>
          <div className="fig reveal"><b data-count={stats.gouv}>{stats.gouv}</b><span>gouvernorats</span></div>
          <div className="fig reveal"><b data-count={8}>8</b><span>langues, dont la derja</span></div>
        </section>

        {/* ---------- langues ---------- */}
        <section id="langues" className="langs">
          <div className="langs-txt reveal">
            <p className="eyebrow">Parlez-lui comme vous parlez</p>
            <h2>Tounsi, arabe, français, anglais, allemand, turc…</h2>
            <p>Écrivez ou dictez votre question. Dalila répond dans votre langue et vérifie chaque chiffre avant de vous le donner.</p>
          </div>
          <ul className="bubbles" aria-label="Exemples de questions">
            {LANGS.map((l) => <li key={l} className="reveal" dir="auto">{l}</li>)}
          </ul>
        </section>

        {/* ---------- agents AFI ---------- */}
        <section className="pro reveal">
          <div>
            <p className="eyebrow">Pour les équipes de l'AFI</p>
            <h2>Marchés publics, suivi des chantiers, synthèse pour la Direction Générale</h2>
            <p>Préparer un marché, comparer des offres, analyser un cahier des charges ou suivre les retards : Dalila assiste aussi les agents de l'AFI.</p>
          </div>
          <a className="btn ghost" href="/admin">Espace AFI</a>
        </section>

        {/* ---------- appel final ---------- */}
        <section className="final reveal">
          <img src="/static/img/dalila.png" alt="" className="final-ava" />
          <h2>Prêt à trouver votre terrain ?</h2>
          <p>Dalila vous accompagne sur la carte interactive des zones industrielles.</p>
          <button className="btn primary" onClick={go}>Laisser Dalila m'aider</button>
        </section>
      </main>

      <footer className="lp-foot">
        <BrandMark compact />
        <p>Agence Foncière Industrielle — 9 et 13 rue Chott Mariem, Montplaisir, 1002 Tunis Belvédère · Tél. +216 71 124 260 · <a href="https://www.afi.nat.tn" target="_blank" rel="noopener">www.afi.nat.tn</a></p>
      </footer>
    </div>
  );
}
