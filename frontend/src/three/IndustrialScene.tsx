import { ContactShadows, Environment, Html, Lightformer, RoundedBox } from "@react-three/drei";
import { useFrame, useThree } from "@react-three/fiber";
import { type ReactElement, useMemo, useRef } from "react";
import * as THREE from "three";
import { story, window01 } from "./story";

/**
 * Une zone industrielle AFI en maquette : parcelles, voirie, espaces verts et quatre types de bâtiments
 * (usine, entrepôt, atelier, bureaux), comme les maquettes que Dalila adapte au projet du client.
 * Couleurs de la charte AFI, sur fond blanc.
 */
export const AFI = {
  yellow: "#FFED00", orange: "#E94E1B", orangeDark: "#CE651B", green: "#008D36", cyan: "#04B4E3", blue: "#2C89AA",
  navy: "#17598B", ink: "#123049", mist: "#E6E8F0", pale: "#D4DFE4", leaf: "#E3ECD6",
};

type Kind = "usine" | "entrepot" | "atelier" | "bureaux";
type Plot = { x: number; z: number; w: number; d: number; kind?: Kind; free?: boolean; pick?: boolean; delay: number };

// Plan de la zone : 3 rangées de parcelles de part et d'autre d'une voie centrale
const PLOTS: Plot[] = (() => {
  const out: Plot[] = [];
  const kinds: (Kind | undefined)[] = ["usine", undefined, "entrepot", "bureaux", undefined, "atelier", "entrepot", undefined, "usine", "atelier", undefined, "bureaux"];
  let i = 0;
  for (const z of [-3.1, 0, 3.1]) {
    for (const x of [-4.6, -1.55, 1.55, 4.6]) {
      const kind = kinds[i];
      out.push({ x, z, w: 2.7, d: 2.6, kind, free: !kind, pick: i === 4, delay: 0.08 * i });
      i++;
    }
  }
  return out;
})();

const mat = {
  wall: new THREE.MeshStandardMaterial({ color: "#FBFCFD", roughness: 0.75 }),
  wallWarm: new THREE.MeshStandardMaterial({ color: "#F4F1EC", roughness: 0.8 }),
  roof: new THREE.MeshStandardMaterial({ color: "#C9D6DE", roughness: 0.6, metalness: 0.15 }),
  roofBlue: new THREE.MeshStandardMaterial({ color: AFI.blue, roughness: 0.5, metalness: 0.2 }),
  glass: new THREE.MeshPhysicalMaterial({ color: "#9FD8EC", roughness: 0.1, metalness: 0.1, transmission: 0.0, clearcoat: 1 }),
  door: new THREE.MeshStandardMaterial({ color: AFI.orangeDark, roughness: 0.6 }),
  dark: new THREE.MeshStandardMaterial({ color: "#2E4A5E", roughness: 0.7 }),
  leaf: new THREE.MeshStandardMaterial({ color: "#2FA05A", roughness: 0.9 }),
  trunk: new THREE.MeshStandardMaterial({ color: "#8A6A4E", roughness: 1 }),
  road: new THREE.MeshStandardMaterial({ color: "#DCE3E8", roughness: 1 }),
  mark: new THREE.MeshStandardMaterial({ color: "#FFFFFF", roughness: 1 }),
};

function Usine() {
  return (
    <group>
      <mesh material={mat.wall} position={[0, 0.55, 0]} castShadow><boxGeometry args={[2.1, 1.1, 1.8]} /></mesh>
      {/* toiture en sheds (dents de scie), typique des ateliers de production */}
      {[-0.7, 0, 0.7].map((x) => (
        <mesh key={x} material={mat.roofBlue} position={[x, 1.28, 0]} rotation={[0, 0, Math.PI / 4]}>
          <boxGeometry args={[0.5, 0.5, 1.8]} />
        </mesh>
      ))}
      <mesh material={mat.wallWarm} position={[0.75, 1.5, -0.55]}><cylinderGeometry args={[0.09, 0.11, 1.3, 16]} /></mesh>
      <mesh material={mat.door} position={[-0.45, 0.32, 0.905]}><boxGeometry args={[0.5, 0.64, 0.02]} /></mesh>
    </group>
  );
}

function Entrepot() {
  return (
    <group>
      <RoundedBox args={[2.2, 0.9, 1.9]} radius={0.04} position={[0, 0.45, 0]} material={mat.wallWarm} />
      <mesh material={mat.roof} position={[0, 0.93, 0]}><boxGeometry args={[2.26, 0.08, 1.96]} /></mesh>
      {[-0.6, 0, 0.6].map((x) => (
        <mesh key={x} material={mat.dark} position={[x, 0.3, 0.955]}><boxGeometry args={[0.44, 0.56, 0.02]} /></mesh>
      ))}
    </group>
  );
}

function Atelier() {
  const roof = useMemo(() => {
    const s = new THREE.Shape(); s.moveTo(-0.85, 0); s.lineTo(0, 0.45); s.lineTo(0.85, 0); s.closePath();
    return new THREE.ExtrudeGeometry(s, { depth: 1.4, bevelEnabled: false });
  }, []);
  return (
    <group>
      <mesh material={mat.wall} position={[0, 0.4, 0]}><boxGeometry args={[1.6, 0.8, 1.3]} /></mesh>
      <mesh geometry={roof} material={mat.door} position={[0, 0.8, -0.7]} />
      <mesh material={mat.glass} position={[0.4, 0.42, 0.655]}><boxGeometry args={[0.5, 0.3, 0.02]} /></mesh>
    </group>
  );
}

function Bureaux() {
  return (
    <group>
      <RoundedBox args={[1.3, 2.2, 1.3]} radius={0.05} position={[0, 1.1, 0]} material={mat.wall} />
      {/* bandeaux vitrés */}
      {[0.45, 0.95, 1.45, 1.95].map((y) => (
        <mesh key={y} material={mat.glass} position={[0, y, 0]}><boxGeometry args={[1.32, 0.22, 1.32]} /></mesh>
      ))}
      <mesh material={mat.roofBlue} position={[0, 2.24, 0]}><boxGeometry args={[1.34, 0.06, 1.34]} /></mesh>
    </group>
  );
}

const BUILDINGS: Record<Kind, () => ReactElement> = { usine: Usine, entrepot: Entrepot, atelier: Atelier, bureaux: Bureaux };
const LABELS: Record<Kind, string> = { usine: "Usine", entrepot: "Entrepôt", atelier: "Atelier", bureaux: "Bureaux" };

function Tree({ position, s = 1 }: { position: [number, number, number]; s?: number }) {
  return (
    <group position={position} scale={s}>
      <mesh material={mat.trunk} position={[0, 0.15, 0]}><cylinderGeometry args={[0.04, 0.05, 0.3, 8]} /></mesh>
      <mesh material={mat.leaf} position={[0, 0.48, 0]}><icosahedronGeometry args={[0.26, 1]} /></mesh>
    </group>
  );
}

function PlotTile({ plot }: { plot: Plot }) {
  const tile = useRef<THREE.Mesh>(null!);
  const build = useRef<THREE.Group>(null!);
  const tint = useMemo(() => new THREE.MeshStandardMaterial({ color: "#F2F5F8", roughness: 1 }), []);
  const free = new THREE.Color(AFI.leaf), base = new THREE.Color("#F2F5F8"), pick = new THREE.Color("#FCE3D8");
  const Building = plot.kind ? BUILDINGS[plot.kind] : null;

  useFrame(() => {
    // apparition : chaque bâtiment monte depuis le sol, l'un après l'autre
    const b = story.reduced ? 1 : Math.min(1, Math.max(0, (story.build - plot.delay) / 0.35));
    if (build.current) build.current.scale.setScalar(1).setY(0.001 + (1 - Math.pow(1 - b, 3)));
    // étape « Dalila compare » : les parcelles libres ressortent en vert, puis la parcelle recommandée en orange
    const compare = window01(story.p, 0.42, 0.55) * (1 - window01(story.p, 0.9, 1.0));
    const focus = window01(story.p, 0.66, 0.78);
    const target = plot.pick ? base.clone().lerp(free, compare).lerp(pick, focus) : plot.free ? base.clone().lerp(free, compare) : base;
    tint.color.lerp(target, 0.12);
    tile.current.position.y = plot.pick ? 0.04 + focus * 0.08 : 0.04;
  });

  return (
    <group position={[plot.x, 0, plot.z]}>
      <RoundedBox ref={tile} args={[plot.w, 0.08, plot.d]} radius={0.03} material={tint} receiveShadow />
      {Building && (
        <group ref={build} position={[0, 0.08, 0]}>
          <Building />
          {plot.kind && <KindLabel kind={plot.kind} />}
        </group>
      )}
    </group>
  );
}

/** Étiquettes « Usine / Entrepôt… » visibles pendant l'étape « Décrivez votre projet » */
function KindLabel({ kind }: { kind: Kind }) {
  const ref = useRef<HTMLDivElement>(null);
  useFrame(() => {
    if (!ref.current) return;
    const o = window01(story.p, 0.2, 0.3) * (1 - window01(story.p, 0.42, 0.5));
    ref.current.style.opacity = String(o);
  });
  return (
    <Html position={[0, kind === "bureaux" ? 2.7 : 1.9, 0]} center distanceFactor={14} zIndexRange={[5, 0]}>
      <div ref={ref} className="kind-label" style={{ opacity: 0 }}>{LABELS[kind]}</div>
    </Html>
  );
}

/** Repère de Dalila au-dessus du lot recommandé */
function DalilaPin() {
  const g = useRef<THREE.Group>(null!);
  const pick = PLOTS.find((p) => p.pick)!;
  useFrame(({ clock }) => {
    const on = window01(story.p, 0.66, 0.76);
    g.current.visible = on > 0.01;
    g.current.scale.setScalar(on);
    g.current.position.y = 1.4 + (story.reduced ? 0 : Math.sin(clock.elapsedTime * 2.2) * 0.12);
    g.current.rotation.y = clock.elapsedTime * 0.8;
  });
  return (
    <group ref={g} position={[pick.x, 1.4, pick.z]}>
      <mesh position={[0, 0.35, 0]}><sphereGeometry args={[0.3, 32, 32]} /><meshStandardMaterial color={AFI.orange} roughness={0.35} /></mesh>
      <mesh position={[0, -0.05, 0]} rotation={[Math.PI, 0, 0]}><coneGeometry args={[0.2, 0.5, 32]} /><meshStandardMaterial color={AFI.orange} roughness={0.35} /></mesh>
      <mesh position={[0, 0.35, 0.29]}><sphereGeometry args={[0.11, 24, 24]} /><meshStandardMaterial color="#ffffff" /></mesh>
    </group>
  );
}

/** Caméra : un plan par étape, liée au défilement ; léger parallaxe à la souris */
const SHOTS = [
  { p: 0.0, pos: new THREE.Vector3(19, 15, 20), look: new THREE.Vector3(0, 0.3, 0) },         // vue d'ensemble (zone entière, à droite du texte)
  { p: 0.3, pos: new THREE.Vector3(-15, 10.5, 15), look: new THREE.Vector3(0, 0.6, 0) },      // les types de bâtiments
  { p: 0.55, pos: new THREE.Vector3(0.01, 24, 7), look: new THREE.Vector3(0, 0, 0) },          // vue de dessus : comparaison
  { p: 0.82, pos: new THREE.Vector3(1.2, 4.2, 5.8), look: new THREE.Vector3(-1.55, 0.6, 0) },  // gros plan sur le lot recommandé
  { p: 1.0, pos: new THREE.Vector3(1.2, 4.2, 5.8), look: new THREE.Vector3(-1.55, 0.6, 0) },
];

function CameraRig() {
  const { camera } = useThree();
  const pos = useMemo(() => new THREE.Vector3(), []);
  const look = useMemo(() => new THREE.Vector3(), []);
  const cur = useMemo(() => new THREE.Vector3(0, 0.3, 0), []);
  useFrame(({ clock }, dt) => {
    const p = story.p;
    let i = 0;
    while (i < SHOTS.length - 2 && p > SHOTS[i + 1].p) i++;
    const a = SHOTS[i], b = SHOTS[i + 1];
    const t = window01(p, a.p, b.p);
    pos.copy(a.pos).lerp(b.pos, t);
    look.copy(a.look).lerp(b.look, t);
    // dérive lente de la vue d'ensemble, très légère
    if (!story.reduced && p < 0.2) pos.applyAxisAngle(THREE.Object3D.DEFAULT_UP, Math.sin(clock.elapsedTime * 0.12) * 0.12);
    pos.x += story.mx * 0.6; pos.y += story.my * 0.35;
    const k = 1 - Math.pow(0.0015, dt);       // amorti indépendant du nombre d'images par seconde
    camera.position.lerp(pos, k);
    cur.lerp(look, k);
    camera.lookAt(cur);
  });
  return null;
}

export default function IndustrialScene() {
  return (
    <>
      <CameraRig />
      <ambientLight intensity={0.35} />
      <directionalLight position={[8, 14, 6]} intensity={1.6} />
      {/* éclairage studio sans fichier HDR (drei Lightformer) */}
      <Environment resolution={256}>
        <Lightformer form="rect" intensity={2.2} position={[0, 8, 4]} scale={[12, 4, 1]} />
        <Lightformer form="rect" intensity={1.2} color={AFI.cyan} position={[-8, 3, -2]} rotation={[0, Math.PI / 2, 0]} scale={[6, 2, 1]} />
        <Lightformer form="ring" intensity={0.8} color={AFI.yellow} position={[6, 4, -6]} scale={3} />
      </Environment>

      {/* socle de la zone + voirie */}
      <RoundedBox args={[15.6, 0.4, 11.6]} radius={0.2} position={[0, -0.22, 0]}>
        <meshStandardMaterial color="#FFFFFF" roughness={0.95} />
      </RoundedBox>
      <mesh material={mat.road} position={[0, 0.005, -1.55]}><boxGeometry args={[14.6, 0.02, 0.5]} /></mesh>
      <mesh material={mat.road} position={[0, 0.005, 1.55]}><boxGeometry args={[14.6, 0.02, 0.5]} /></mesh>
      <mesh material={mat.road} position={[0, 0.005, 0]}><boxGeometry args={[0.5, 0.02, 10.6]} /></mesh>
      {[-6, -4, -2, 2, 4, 6].map((x) => (
        <group key={x}>
          <mesh material={mat.mark} position={[x, 0.018, -1.55]}><boxGeometry args={[0.7, 0.005, 0.05]} /></mesh>
          <mesh material={mat.mark} position={[x, 0.018, 1.55]}><boxGeometry args={[0.7, 0.005, 0.05]} /></mesh>
        </group>
      ))}

      {PLOTS.map((p, i) => <PlotTile key={i} plot={p} />)}

      {/* espaces verts en bordure (charte : « zones vertes et végétation ») */}
      {[-6.9, -5.2, -3.5, 3.5, 5.2, 6.9].map((x, i) => <Tree key={"n" + x} position={[x, 0, -5.2]} s={0.9 + (i % 3) * 0.12} />)}
      {[-6.9, -5.2, 5.2, 6.9].map((x, i) => <Tree key={"s" + x} position={[x, 0, 5.2]} s={1 + (i % 2) * 0.15} />)}

      <DalilaPin />
      <ContactShadows position={[0, -0.43, 0]} scale={26} blur={2.6} opacity={0.35} far={4} resolution={512} color="#16324A" />
    </>
  );
}
