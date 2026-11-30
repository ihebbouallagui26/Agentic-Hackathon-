/**
 * État partagé entre le défilement (GSAP ScrollTrigger) et la scène 3D (useFrame) :
 * on écrit ici, la scène lit à chaque image. Aucun rendu React n'est déclenché par le défilement.
 */
export const story = {
  /** 0 → 1 sur toute la zone « scène » (accueil + 3 étapes) */
  p: 0,
  /** 0 → 1 : apparition des bâtiments au chargement */
  build: 0,
  /** position de la souris, -1 → 1 (léger parallaxe de la caméra) */
  mx: 0,
  my: 0,
  reduced: typeof window !== "undefined" && window.matchMedia("(prefers-reduced-motion: reduce)").matches,
};

/** 0 avant a, 1 après b, lissé entre les deux */
export function window01(p: number, a: number, b: number) {
  const t = Math.min(1, Math.max(0, (p - a) / (b - a)));
  return t * t * (3 - 2 * t);
}
