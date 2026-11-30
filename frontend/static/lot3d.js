/* Vitrine 3D d'un lot : bâtiment industriel « maquette en coupe » posé sur la vraie parcelle AFI.
 *
 * Le bâtiment est calculé à partir du polygone du lot (orientation, retraits, surface) : il pousse du sol,
 * puis le toit se soulève et les murs se coupent pour révéler l'intérieur (production, stockage, bureaux,
 * quais). Chaque espace reçoit une pastille sur la carte ; les photos ajoutées depuis le tableau de bord
 * AFI s'affichent dans le panneau. Si un modèle GLB a été déposé pour le lot, il remplace la maquette.
 *
 * Rendu : Three.js dans un calque personnalisé MapLibre. Repère local en mètres : x = est, y = nord, z = haut.
 */
import * as THREE from "three";
import { GLTFLoader } from "three/addons/loaders/GLTFLoader.js";

const H_HALL = 9.5, H_OFFICE = 7.6, CUT = 3.1, WALL = 0.35;
const LAYOUTS = {   // découpage de la longueur du bâtiment, d'un pignon à l'autre
  usine: [["bureaux", 0.2], ["production", 0.5], ["stockage", 0.3]],
  entrepot: [["bureaux", 0.14], ["stockage", 0.86]],
  atelier: [["bureaux", 0.24], ["production", 0.76]],
  bureaux: [["bureaux", 1]],
};
export const LABELS = { exterieur: "Extérieur", production: "Production", stockage: "Stockage", bureaux: "Bureaux",
  quai: "Quais", terrain: "Terrain" };

const ease = (t) => 1 - Math.pow(1 - Math.min(1, Math.max(0, t)), 3);

// ------------------------------------------------------------------ matériaux
function ribTexture() {
  const c = document.createElement("canvas"); c.width = 128; c.height = 128;
  const g = c.getContext("2d");
  g.fillStyle = "#dfe3e7"; g.fillRect(0, 0, 128, 128);
  for (let x = 0; x < 128; x += 16) { g.fillStyle = "#c3c9cf"; g.fillRect(x, 0, 3, 128); g.fillStyle = "#eef1f3"; g.fillRect(x + 3, 0, 2, 128); }
  const t = new THREE.CanvasTexture(c); t.wrapS = t.wrapT = THREE.RepeatWrapping; t.colorSpace = THREE.SRGBColorSpace;
  return t;
}
function mat(color, o = {}) {
  return new THREE.MeshStandardMaterial({ color, roughness: 0.82, metalness: 0, side: THREE.DoubleSide, ...o });
}
const M = {};
function materials() {
  if (M.ready) return M;
  Object.assign(M, {
    ready: true, rib: ribTexture(),
    asphalt: mat(0x5b6168), curb: mat(0xd4d0c6), grass: mat(0x6f9a55), line: mat(0xf4f1e6), yellow: mat(0xf2c230),
    floorProd: mat(0x9fb3ad), floorStock: mat(0xb9b4a8), floorOffice: mat(0xc49a6c), slab: mat(0xe9e6df),
    wallIn: mat(0xf3f1ec), partition: mat(0xf7f5f0), roof: mat(0xc4cad0, { transparent: true }),
    skylight: mat(0xbfe3ff, { transparent: true, emissive: 0x9fd4ff, emissiveIntensity: 0.35 }),
    glass: mat(0x2c3e50, { emissive: 0xffc77a, emissiveIntensity: 0.55, roughness: 0.25 }),
    door: mat(0x8d969e), dockSeal: mat(0x2a2d31),
    machine: mat(0xeceeef), machineBlue: mat(0x0a6fa9), machineOrange: mat(0xe94e1b), dark: mat(0x353a40),
    rack: mat(0x1f5fa8), beam: mat(0xf08a24), pallet: mat(0xa8784a), box: mat(0xcfae7c), wrap: mat(0xe6e9ea),
    desk: mat(0xf6f3ec), chair: mat(0x2b3038), plant: mat(0x3f8f4a), pot: mat(0xd8d2c6), table: mat(0x7a5638),
    sofa: mat(0x8fa1b3), truck: mat(0xf4f5f6), cab: mat(0x0a6fa9), tree: mat(0x4f7f3c), trunk: mat(0x6b4a2f),
  });
  return M;
}
function box(w, d, h, m, x = 0, y = 0, z = 0) {   // boîte posée : (x, y) centre, z = base
  const o = new THREE.Mesh(new THREE.BoxGeometry(w, d, h), m);
  o.position.set(x, y, z + h / 2);
  return o;
}
function cyl(r, h, m, x, y, z = 0, seg = 12) {
  const o = new THREE.Mesh(new THREE.CylinderGeometry(r, r, h, seg), m);
  o.rotation.x = Math.PI / 2; o.position.set(x, y, z + h / 2);
  return o;
}
function wallX(len, h, m, x, y) {   // mur parallèle à l'axe x, bardage nervuré
  const mm = m.clone(); if (mm.map) { mm.map = mm.map.clone(); mm.map.repeat.set(len / 2.2, 1); mm.map.needsUpdate = true; }
  return box(len, WALL, h, mm, x, y);
}
function wallY(len, h, m, x, y) {
  const mm = m.clone(); if (mm.map) { mm.map = mm.map.clone(); mm.map.repeat.set(len / 2.2, 1); mm.map.needsUpdate = true; }
  return box(WALL, len, h, mm, x, y);
}

// ------------------------------------------------------------------ géométrie de la parcelle
function pointInPoly(p, poly) {
  let ins = false;
  for (let i = 0, j = poly.length - 1; i < poly.length; j = i++) {
    const [xi, yi] = poly[i], [xj, yj] = poly[j];
    if ((yi > p[1]) !== (yj > p[1]) && p[0] < ((xj - xi) * (p[1] - yi)) / (yj - yi) + xi) ins = !ins;
  }
  return ins;
}
function area(poly) { let a = 0; for (let i = 0; i < poly.length; i++) { const [x0, y0] = poly[i], [x1, y1] = poly[(i + 1) % poly.length]; a += x0 * y1 - x1 * y0; } return Math.abs(a) / 2; }
function centroidOf(poly) {
  let a = 0, x = 0, y = 0;
  for (let i = 0; i < poly.length; i++) {
    const [x0, y0] = poly[i], [x1, y1] = poly[(i + 1) % poly.length], c = x0 * y1 - x1 * y0;
    a += c; x += (x0 + x1) * c; y += (y0 + y1) * c;
  }
  return Math.abs(a) < 1e-9 ? poly[0] : [x / (3 * a), y / (3 * a)];
}
/** Emprise du bâtiment : rectangle orienté sur le plus long côté de la parcelle, en retrait des limites. */
function fitFootprint(poly) {
  let best = 0, ang = 0;
  for (let i = 0; i < poly.length; i++) {
    const [x0, y0] = poly[i], [x1, y1] = poly[(i + 1) % poly.length], l = Math.hypot(x1 - x0, y1 - y0);
    if (l > best) { best = l; ang = Math.atan2(y1 - y0, x1 - x0); }
  }
  const cos = Math.cos(-ang), sin = Math.sin(-ang);
  const uv = poly.map(([x, y]) => [x * cos - y * sin, x * sin + y * cos]);
  const us = uv.map((p) => p[0]), vs = uv.map((p) => p[1]);
  const minU = Math.min(...us), maxU = Math.max(...us), minV = Math.min(...vs), maxV = Math.max(...vs);
  const A = area(poly);
  let w = maxU - minU, h = maxV - minV;
  const margin = Math.max(4, Math.min(16, 0.13 * Math.min(w, h)));
  w -= 2 * margin; h -= 2 * margin;
  const k = Math.sqrt(Math.min(1, (0.58 * A) / Math.max(1, w * h))); w *= k; h *= k;
  let c = centroidOf(uv);
  const bc = [(minU + maxU) / 2, (minV + maxV) / 2];
  c = [(c[0] + bc[0]) / 2, (c[1] + bc[1]) / 2];
  const ok = () => [[-1, -1], [1, -1], [1, 1], [-1, 1], [0, 1], [0, -1], [1, 0], [-1, 0]]
    .every(([a, b]) => pointInPoly([c[0] + a * w / 2, c[1] + b * h / 2], uv));
  for (let i = 0; i < 24 && !ok(); i++) { w *= 0.93; h *= 0.93; }
  w = Math.max(w, 12); h = Math.max(h, 10);
  // retour au repère local : centre et angle
  const cx = c[0] * Math.cos(ang) - c[1] * Math.sin(ang), cy = c[0] * Math.sin(ang) + c[1] * Math.cos(ang);
  if (h > w) return { cx, cy, L: h, W: w, ang: ang + Math.PI / 2 };
  return { cx, cy, L: w, W: h, ang };
}

// ------------------------------------------------------------------ maquette
function furnishProduction(g, x0, x1, W, m) {
  const L = x1 - x0, cx = (x0 + x1) / 2;
  g.add(box(L - 1, W - 1, 0.04, m.floorProd, cx, 0, 0.02));
  // allées de circulation (marquage jaune)
  g.add(box(L - 2, 0.25, 0.05, m.yellow, cx, 0, 0.04));
  g.add(box(L - 2, 0.12, 0.05, m.yellow, cx, -W / 2 + 2.2, 0.04));
  g.add(box(L - 2, 0.12, 0.05, m.yellow, cx, W / 2 - 2.2, 0.04));
  // deux lignes de machines de part et d'autre de l'allée centrale
  const n = Math.max(2, Math.floor((L - 4) / 7));
  for (let i = 0; i < n; i++) {
    const x = x0 + 2.5 + (i + 0.5) * ((L - 5) / n);
    [-1, 1].forEach((side, k) => {
      const y = side * Math.min(W / 4 + 0.5, W / 2 - 4);
      g.add(box(4.2, 2.6, 1.9, m.machine, x, y, 0));
      g.add(box(4.25, 0.5, 0.35, (i + k) % 2 ? m.machineBlue : m.machineOrange, x, y + side * 1.1, 1.55));
      g.add(box(1.1, 1.0, 1.2, m.dark, x - 1.3, y - side * 1.9, 0));
      g.add(box(0.8, 0.6, 0.05, m.machineBlue, x - 1.3, y - side * 1.9, 1.2));
    });
  }
  // convoyeur central surélevé
  g.add(box(L - 6, 0.9, 0.12, m.dark, cx, 0, 1.0));
  for (let x = x0 + 4; x < x1 - 3; x += 3) { g.add(box(0.15, 0.8, 1.0, m.dark, x, 0, 0)); g.add(box(0.5, 0.5, 0.4, m.box, x + 1.2, 0, 1.12)); }
}
function furnishStorage(g, x0, x1, W, m) {
  const L = x1 - x0, cx = (x0 + x1) / 2;
  g.add(box(L - 1, W - 1, 0.04, m.floorStock, cx, 0, 0.02));
  const rows = Math.max(2, Math.floor((W - 4) / 5.2));
  const rackLen = L - 6;
  for (let r = 0; r < rows; r++) {
    const y = -W / 2 + 3 + (r + 0.5) * ((W - 6) / rows);
    const bays = Math.max(2, Math.floor(rackLen / 2.8));
    for (let b = 0; b <= bays; b++) {
      const x = cx - rackLen / 2 + b * (rackLen / bays);
      g.add(box(0.12, 1.1, 6.2, m.rack, x, y, 0));
    }
    [1.5, 3.1, 4.7].forEach((z) => {
      g.add(box(rackLen, 0.1, 0.14, m.beam, cx, y - 0.5, z));
      g.add(box(rackLen, 0.1, 0.14, m.beam, cx, y + 0.5, z));
    });
    for (let b = 0; b < bays; b++) {
      const x = cx - rackLen / 2 + (b + 0.5) * (rackLen / bays);
      [0, 1.64, 3.24, 4.84].forEach((z, k) => {
        if ((b * 7 + r * 3 + k) % 5 === 0) return;   // quelques emplacements vides
        g.add(box(1.0, 1.0, 0.14, m.pallet, x - 0.6, y, z + 0.02));
        g.add(box(0.95, 0.95, 0.9, k % 2 ? m.box : m.wrap, x - 0.6, y, z + 0.16));
        g.add(box(1.0, 1.0, 0.14, m.pallet, x + 0.6, y, z + 0.02));
        g.add(box(0.95, 0.95, 0.75, m.box, x + 0.6, y, z + 0.16));
      });
    }
  }
  // chariot élévateur
  g.add(box(2.2, 1.1, 1.2, m.yellow, x0 + 3, -W / 2 + 1.6, 0));
  g.add(box(0.15, 1.0, 2.6, m.dark, x0 + 4.2, -W / 2 + 1.6, 0));
}
function furnishOffices(g, x0, x1, W, m, levels) {
  const L = x1 - x0, cx = (x0 + x1) / 2;
  g.add(box(L - 0.8, W - 0.8, 0.05, m.floorOffice, cx, 0, 0.02));
  // couloir + cloisons : open space, salle de réunion, accueil
  const yC = -W / 2 + W * 0.36;
  g.add(box(L - 1, 0.12, 2.8, m.partition, cx, yC, 0));
  g.add(box(0.12, W * 0.36 - 0.5, 2.8, m.partition, cx, -W / 2 + W * 0.18, 0));
  // salle de réunion
  const mx = (x0 + cx) / 2, my = -W / 2 + W * 0.18;
  g.add(box(Math.min(5, L / 2 - 2), 1.6, 0.75, m.table, mx, my, 0));
  for (let i = -2; i <= 2; i++) { g.add(box(0.5, 0.5, 0.9, m.chair, mx + i * 0.95, my - 1.15, 0)); g.add(box(0.5, 0.5, 0.9, m.chair, mx + i * 0.95, my + 1.15, 0)); }
  // accueil + salon
  const rx = (cx + x1) / 2;
  g.add(box(2.6, 0.8, 1.1, m.desk, rx, my - 0.8, 0));
  g.add(box(2.4, 0.9, 0.7, m.sofa, rx, my + 1.1, 0));
  g.add(cyl(0.35, 0.5, m.pot, rx + 1.8, my + 1.1)); g.add(sphere(0.7, m.plant, rx + 1.8, my + 1.1, 1.1));
  // open space : îlots de bureaux
  const ys = [yC + 2.2, yC + 2.2 + 3.2, yC + 2.2 + 6.4].filter((y) => y < W / 2 - 1.5);
  for (let x = x0 + 2; x < x1 - 1.5; x += 3.4) ys.forEach((y) => {
    g.add(box(2.8, 1.6, 0.75, m.desk, x + 0.8, y, 0));
    g.add(box(0.55, 0.06, 0.4, m.dark, x + 0.2, y - 0.2, 0.75)); g.add(box(0.55, 0.06, 0.4, m.dark, x + 1.4, y - 0.2, 0.75));
    g.add(box(0.5, 0.5, 0.9, m.chair, x + 0.2, y - 1.15, 0)); g.add(box(0.5, 0.5, 0.9, m.chair, x + 1.4, y + 1.15, 0));
  });
  g.add(cyl(0.3, 0.5, m.pot, x1 - 1.2, W / 2 - 1.2)); g.add(sphere(0.6, m.plant, x1 - 1.2, W / 2 - 1.2, 1.0));
  // plancher de l'étage (visible bâtiment fermé)
  if (levels > 1) g.userData.upper = box(L - 0.4, W - 0.4, 0.3, m.slab, cx, 0, 3.7);
}
function sphere(r, m, x, y, z) { const o = new THREE.Mesh(new THREE.SphereGeometry(r, 12, 10), m); o.position.set(x, y, z); return o; }
function truck(m, x, y, rot) {
  const g = new THREE.Group();
  g.add(box(10, 2.5, 3.0, m.truck, 0, 0, 1.0));
  g.add(box(2.4, 2.5, 2.8, m.cab, 6.4, 0, 0.6));
  g.add(box(0.1, 2.0, 0.9, m.glass, 7.62, 0, 2.2));
  [-3.5, -2.3, 5.8].forEach((wx) => [-1.15, 1.15].forEach((wy) => g.add(cyl(0.5, 0.4, m.dark, wx, wy, 0.05))));
  g.children.slice(-6).forEach((w) => { w.rotation.set(0, 0, 0); w.position.z = 0.5; });   // essieux : axe transversal
  g.position.set(x, y, 0); g.rotation.z = rot;
  return g;
}

export function createLot3D(map, maplibregl) {
  const m = materials();
  const scene = new THREE.Scene();
  scene.add(new THREE.HemisphereLight(0xfff1e0, 0x5d5448, 1.5));
  scene.add(new THREE.AmbientLight(0xffffff, 0.35));
  const sun = new THREE.DirectionalLight(0xffe2c0, 1.6); sun.position.set(-70, -90, 140); scene.add(sun);
  const root = new THREE.Group(); scene.add(root);
  const camera = new THREE.Camera();
  let renderer = null, anchor = null, anchorLL = null, s = 1, tweens = [], state = null;

  const layer = {
    id: "lot-3d", type: "custom", renderingMode: "3d",
    onAdd(_m, gl) {
      renderer = new THREE.WebGLRenderer({ canvas: map.getCanvas(), context: gl, antialias: true });
      renderer.autoClear = false;
    },
    render(gl, matrix) {
      if (!anchor || !root.visible) return;
      const now = performance.now();
      tweens = tweens.filter((t) => { const k = ease((now - t.t0) / t.ms); t.fn(k); if (k >= 1) { t.done && t.done(); return false; } return true; });
      // altitude relue à chaque image : les tuiles de relief arrivent souvent après la construction
      const alt = map.queryTerrainElevation ? map.queryTerrainElevation(anchorLL) : null;
      if (alt != null) anchor.z = maplibregl.MercatorCoordinate.fromLngLat(anchorLL, alt + 0.25).z;
      const l =new THREE.Matrix4().makeTranslation(anchor.x, anchor.y, anchor.z).scale(new THREE.Vector3(s, -s, s));
      camera.projectionMatrix = new THREE.Matrix4().fromArray(matrix).multiply(l);
      renderer.resetState(); renderer.render(scene, camera);
      if (tweens.length) map.triggerRepaint();
    },
  };
  map.addLayer(layer);

  const tween = (ms, fn, done, delay = 0) => tweens.push({ t0: performance.now() + delay, ms, fn, done });
  const toLocal = ([lng, lat]) => {
    const c = maplibregl.MercatorCoordinate.fromLngLat([lng, lat], 0);
    return [(c.x - anchor.x) / s, -(c.y - anchor.y) / s];
  };
  const toLngLat = (x, y) => new maplibregl.MercatorCoordinate(anchor.x + x * s, anchor.y - y * s, 0).toLngLat().toArray();

  function clear() {
    tweens = [];
    root.traverse((o) => { if (o.isMesh) { o.geometry.dispose(); if (o.material !== o.userData.shared && o.material.map && o.material !== m.rib) { /* textures partagées */ } } });
    root.clear();
  }

  /** Construit la vitrine sur la parcelle. Renvoie les espaces (pastilles) avec leur position. */
  async function show({ ring, type = "usine", modeleUrl = null }) {
    clear();
    const c0 = centroidOf(ring.slice(0, -1));
    anchorLL = c0;
    const alt = (map.queryTerrainElevation && map.queryTerrainElevation(c0)) || 0;
    anchor = maplibregl.MercatorCoordinate.fromLngLat(c0, alt + 0.25);
    s = anchor.meterInMercatorCoordinateUnits();
    const poly = ring.slice(0, -1).map(toLocal);
    const fp = fitFootprint(poly);

    // sol aménagé : parcelle en enrobé, bordure, bande verte
    const shape = new THREE.Shape(poly.map(([x, y]) => new THREE.Vector2(x, y)));
    const ground = new THREE.Mesh(new THREE.ShapeGeometry(shape), m.asphalt); ground.position.z = 0.35; root.add(ground);   // un peu au-dessus du relief (pente légère de la parcelle)
    const edge = new THREE.LineLoop(new THREE.BufferGeometry().setFromPoints(poly.map(([x, y]) => new THREE.Vector3(x, y, 0.5))),
      new THREE.LineBasicMaterial({ color: 0xe94e1b }));
    root.add(edge);

    const bld = new THREE.Group(); bld.position.set(fp.cx, fp.cy, 0.4); bld.rotation.z = fp.ang; root.add(bld);
    const { L, W } = fp;
    const spaces = [];
    const addSpace = (key, x, y) => { const v = new THREE.Vector3(x, y, 0).applyAxisAngle(new THREE.Vector3(0, 0, 1), fp.ang);
      spaces.push({ key, label: LABELS[key], lngLat: toLngLat(v.x + fp.cx, v.y + fp.cy) }); };

    // abords : parking devant les bureaux, arbres, cour camions devant le stockage
    const site = new THREE.Group(); bld.add(site);
    site.add(box(L + 4, W + 4, 0.12, m.curb, 0, 0, -0.1));   // dalle : sous les sols intérieurs
    for (let x = -L / 2 + 1.5; x < -L / 2 + L * 0.3; x += 2.6) site.add(box(0.12, 4.8, 0.03, m.line, x, -W / 2 - 5.2, 0.03));
    for (let x = -L / 2 - 1; x < L / 2 + 2; x += 7) { site.add(cyl(0.18, 1.6, m.trunk, x, -W / 2 - 9.5)); site.add(sphere(1.5, m.tree, x, -W / 2 - 9.5, 2.6)); }

    const interior = new THREE.Group(), walls = new THREE.Group(), roof = new THREE.Group(), upper = new THREE.Group();
    bld.add(interior); bld.add(walls); bld.add(roof); bld.add(upper);   // upper : étage + vitrages, masqués en coupe

    if (modeleUrl) {   // modèle GLB fourni par l'AFI : on le pose sur l'emprise
      try {
        const gltf = await new GLTFLoader().loadAsync(modeleUrl);
        const obj = gltf.scene;
        obj.traverse((o) => { if (!o.isMesh) return; if (!o.geometry.attributes.normal) o.geometry.computeVertexNormals();
          [].concat(o.material).forEach((mm) => { mm.side = THREE.DoubleSide; mm.metalness = 0; if (mm.map) { mm.emissive = new THREE.Color(0xffffff); mm.emissiveMap = mm.map; mm.emissiveIntensity = 0.5; } }); });
        obj.rotation.x = Math.PI / 2;   // glTF : y en haut -> z en haut
        const b = new THREE.Box3().setFromObject(obj), sz = b.getSize(new THREE.Vector3());
        const k = Math.min(L / Math.max(sz.x, 0.01), W / Math.max(sz.y, 0.01));
        obj.scale.multiplyScalar(k);
        const b2 = new THREE.Box3().setFromObject(obj), ct = b2.getCenter(new THREE.Vector3());
        obj.position.set(obj.position.x - ct.x, obj.position.y - ct.y, obj.position.z - b2.min.z);
        walls.add(obj);
        addSpace("exterieur", 0, -W / 2 - 3);
      } catch (e) { console.warn("GLB illisible, maquette générée à la place", e); modeleUrl = null; }
    }
    if (!modeleUrl) {
      const layout = LAYOUTS[type] || LAYOUTS.usine;
      let x = -L / 2;
      const zones = layout.map(([key, f]) => { const z = { key, x0: x, x1: x + f * L }; x += f * L; return z; });
      zones.forEach((z, i) => {
        const h = z.key === "bureaux" ? H_OFFICE : H_HALL, cx = (z.x0 + z.x1) / 2, len = z.x1 - z.x0;
        if (z.key === "production") furnishProduction(interior, z.x0, z.x1, W, m);
        if (z.key === "stockage") furnishStorage(interior, z.x0, z.x1, W, m);
        if (z.key === "bureaux") { furnishOffices(interior, z.x0, z.x1, W, m, 2); if (interior.userData.upper) { upper.add(interior.userData.upper); interior.userData.upper = null; } }
        const facade = new THREE.MeshStandardMaterial({ map: m.rib, roughness: 0.75, side: THREE.DoubleSide });
        walls.add(wallX(len, h, facade, cx, -W / 2)); walls.add(wallX(len, h, facade, cx, W / 2));
        if (i === 0) walls.add(wallY(W, h, facade, z.x0, 0));
        if (i === zones.length - 1) walls.add(wallY(W, h, facade, z.x1, 0));
        if (i > 0) interior.add(box(WALL, W - 0.4, CUT, m.wallIn, z.x0, 0, 0));   // mur séparatif (reste visible en coupe)
        const hPrev = i > 0 ? (zones[i - 1].key === "bureaux" ? H_OFFICE : H_HALL) : h;
        if (i > 0 && hPrev !== h) walls.add(wallY(W, Math.max(h, hPrev), facade, z.x0, 0));   // pignon au-dessus des bureaux
        if (z.key === "bureaux") {   // bandeaux vitrés éclairés (ambiance soir de la vidéo)
          [[1.1, 1.6], [4.9, 1.6]].forEach(([zb, hh]) => {
            upper.add(box(len - 1.2, 0.12, hh, m.glass, cx, -W / 2 - 0.2, zb));
            upper.add(box(len - 1.2, 0.12, hh, m.glass, cx, W / 2 + 0.2, zb));
          });
          if (i === 0) { upper.add(box(0.12, W - 2, 1.6, m.glass, z.x0 - 0.2, 0, 4.9)); upper.add(box(0.12, W - 2, 1.6, m.glass, z.x0 - 0.2, 0, 1.1)); }
        }
        // toit : bac acier + lanterneaux
        roof.add(box(len + 0.6, W + 0.6, 0.35, m.roof, cx, 0, h));
        if (z.key !== "bureaux") for (let k = z.x0 + 3; k < z.x1 - 2; k += 6) roof.add(box(2.2, W * 0.7, 0.2, m.skylight, k, 0, h + 0.35));
        else roof.add(box(len * 0.3, W * 0.25, 1.2, m.door, cx + len * 0.2, W * 0.15, h + 0.35));   // locaux techniques
        const lamp = new THREE.PointLight(0xffc98a, 260, Math.max(len, W) * 1.2, 1.6); lamp.position.set(cx, 0, 7); interior.add(lamp);   // éclairage chaud intérieur
        addSpace(z.key, cx, z.key === "stockage" ? -W * 0.18 : (z.key === "bureaux" ? -W * 0.05 : W * 0.2));
      });
      // quais de chargement sur la longue façade nord, côté stockage / production
      const dockZone = zones.find((z) => z.key === "stockage") || zones.find((z) => z.key === "production");
      if (dockZone) {
        const n = Math.max(2, Math.min(6, Math.floor((dockZone.x1 - dockZone.x0 - 4) / 5)));
        for (let k = 0; k < n; k++) {
          const dx = dockZone.x0 + 3 + (k + 0.5) * ((dockZone.x1 - dockZone.x0 - 6) / n);
          walls.add(box(3.4, 0.2, 3.8, m.door, dx, W / 2 + 0.2, 0.9));
          site.add(box(4.0, 1.4, 1.1, m.dockSeal, dx, W / 2 + 0.75, 0));
          if (k % 2 === 0) site.add(truck(m, dx, W / 2 + 7.2, Math.PI / 2));
        }
        addSpace("quai", (dockZone.x0 + dockZone.x1) / 2, W / 2 + 6);
      }
      addSpace("exterieur", -L / 2 + L * 0.15, -W / 2 - 6);
    }
    state = { bld, walls, roof, interior, upper, mode: "closed", spaces, fp };
    // animation d'entrée : le bâtiment pousse du sol, puis le toit se soulève (vue en coupe)
    bld.scale.set(1, 1, 0.01);
    tween(1300, (k) => { bld.scale.z = Math.max(0.01, k); });
    setMode("coupe", 1500);
    root.visible = true; map.triggerRepaint();
    return { spaces, footprint: Math.round(L * W), hauteur: H_HALL, L: Math.round(L), W: Math.round(W) };
  }

  /** "coupe" : toit soulevé + murs coupés (intérieur visible) ; "ferme" : bâtiment fermé ; "terrain" : parcelle nue. */
  function setMode(mode, delay = 0) {
    if (!state) return;
    const { bld, walls, roof, interior, upper } = state;
    const cutK = CUT / H_HALL;
    const z0 = roof.position.z, w0 = walls.scale.z, op0 = m.roof.opacity;
    if (mode === "terrain") {
      tween(700, (k) => { bld.scale.z = Math.max(0.01, 1 - k); }, () => { bld.visible = false; }, delay);
      state.mode = mode; map.triggerRepaint(); return;
    }
    bld.visible = true;
    if (bld.scale.z < 0.99 && state.mode === "terrain") tween(900, (k) => { bld.scale.z = Math.max(0.01, k); }, null, delay);
    interior.visible = true;
    if (mode === "coupe") {
      tween(300, () => {}, () => { upper.visible = false; }, delay + 200);
      tween(1600, (k) => {
        roof.position.z = z0 + (26 - z0) * k;
        m.roof.opacity = m.skylight.opacity = op0 * (1 - k);
        walls.scale.z = w0 + (cutK - w0) * Math.min(1, k * 1.3);
      }, () => { roof.visible = false; }, delay);
    } else {
      roof.visible = true; upper.visible = true;
      tween(1200, (k) => {
        roof.position.z = z0 * (1 - k);
        m.roof.opacity = m.skylight.opacity = op0 + (1 - op0) * k;
        walls.scale.z = w0 + (1 - w0) * k;
      }, null, delay);
    }
    state.mode = mode; map.triggerRepaint();
  }

  function hide() { root.visible = false; state = null; clear(); map.triggerRepaint(); }
  return { show, hide, setMode, get mode() { return state && state.mode; }, get center() { return anchorLL; } };
}
