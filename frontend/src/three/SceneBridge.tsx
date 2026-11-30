import { lazy, Suspense, type ReactNode } from "react";

/**
 * Relie une scène React Three Fiber au serveur r3f-mcp (inspection et pilotage par Claude Code),
 * uniquement en développement : en production, le module n'est même pas chargé.
 *
 * Le serveur n'accepte qu'un client à la fois : la scène exposée se choisit avec ?mcp=<nom> dans l'adresse.
 */
const MCPProvider = import.meta.env.DEV ? lazy(() => import("r3f-mcp").then((m) => ({ default: m.MCPProvider }))) : null;

export default function SceneBridge({ name, children, port = 3333 }: { name: string; children: ReactNode; port?: number }) {
  const wanted = new URLSearchParams(window.location.search).get("mcp");
  if (!MCPProvider || (wanted && wanted !== name)) return <>{children}</>;
  return (
    <Suspense fallback={children}>
      <MCPProvider port={port}>{children}</MCPProvider>
    </Suspense>
  );
}
