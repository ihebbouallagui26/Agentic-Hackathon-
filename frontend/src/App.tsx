import { lazy, Suspense } from "react";
import { Navigate, Route, Routes } from "react-router-dom";
import LegacyPage from "./legacy/LegacyPage";

// La page d'accueil (scène 3D) est chargée à part : la carte et l'Espace AFI n'embarquent pas three.js/R3F.
const Landing = lazy(() => import("./pages/Landing"));

export default function App() {
  return (
    <Routes>
      <Route path="/" element={<Suspense fallback={null}><Landing /></Suspense>} />
      {/* Migration progressive : la carte et l'Espace AFI existants tournent tels quels dans une page React */}
      <Route path="/carte" element={<LegacyPage src="/static/carte.html" title="Dalila — Carte interactive AFI" />} />
      <Route path="/admin" element={<LegacyPage src="/static/admin.html" title="Espace AFI — Dalila" />} />
      <Route path="*" element={<Navigate to="/" replace />} />
    </Routes>
  );
}
