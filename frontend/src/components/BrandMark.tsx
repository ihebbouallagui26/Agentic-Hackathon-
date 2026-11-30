import { useState } from "react";

/**
 * Logo AFI. La charte interdit de redessiner ou de modifier le logo : on affiche le fichier officiel
 * (/static/img/logo-afi.png, à exporter depuis « LOGO AFI.pdf »). Tant qu'il est absent, on montre la
 * dénomination de l'agence en Arial (typographie de la charte), sans imiter le symbole.
 */
export default function BrandMark({ compact = false }: { compact?: boolean }) {
  const [missing, setMissing] = useState(false);
  if (!missing) {
    return (
      <img className="brand-logo" src="/static/img/logo-afi.png" alt="AFI — Agence Foncière Industrielle"
        onError={() => setMissing(true)} />
    );
  }
  return (
    <span className="brand-word" aria-label="AFI — Agence Foncière Industrielle">
      <b>AFI</b>
      {!compact && <span><small>Agence Foncière Industrielle</small><small lang="ar" dir="rtl">الوكالة العقارية الصناعية</small></span>}
    </span>
  );
}
