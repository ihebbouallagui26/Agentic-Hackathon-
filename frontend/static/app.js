/* Fenêtre de Dalila : conversation écrite et vocale, carte des zones, avis, formulaire. */
(() => {
  "use strict";
  const $ = (s) => document.querySelector(s);
  const LOCALES = { tn: "ar-TN", fr: "fr-FR", en: "en-US", ar: "ar-SA", dz: "ar-DZ", ly: "ar-LY", de: "de-DE", tr: "tr-TR" };
  const LANG_NAMES = { tn: "Tunisien", fr: "Français", en: "English", ar: "العربية", dz: "Algérien", ly: "Libyen", de: "Deutsch", tr: "Türkçe" };
  const SOURCE_NAMES = { lots: "Données AFI · lots", zone: "Données AFI · zones", base: "Fiche AFI", connaissances: "Base de connaissances AFI",
    sources: "Source officielle", ontologie: "Ontologie + données AFI", guide: "Question guidée", secours: "Orientation AFI", formulaire: "Formulaire" };

  const store = {
    get(k, d) { try { const v = sessionStorage.getItem(k); return v === null ? d : JSON.parse(v); } catch { return d; } },
    set(k, v) { try { sessionStorage.setItem(k, JSON.stringify(v)); } catch { /* stockage indisponible */ } },
  };
  const S = {
    session: store.get("dalila_session", null) || (crypto.randomUUID ? crypto.randomUUID().replace(/-/g, "") : String(Date.now())),
    lang: store.get("dalila_lang", null), script: "latn", tts: store.get("dalila_tts", false), continuous: false,
    consent: store.get("dalila_consent", false), voiceCfg: { stt: "browser", tts: "browser" }, zone: null, busy: false, turn: 0, speakId: 0,
  };
  store.set("dalila_session", S.session);

  // ------------------------------------------------------------------ carte 3D (MapLibre)
  // Chaque réponse de Dalila pilote la caméra : vue Tunisie -> vol vers la zone -> plongée sur le lot.
  const HOME = { center: [9.6, 34.2], zoom: 5.7, pitch: 35, bearing: 0 };
  const map = new maplibregl.Map({
    container: "map", style: "https://tiles.openfreemap.org/styles/liberty",
    ...HOME, maxPitch: 78, attributionControl: { compact: true },
  });
  map.addControl(new maplibregl.NavigationControl({ visualizePitch: true }), "top-left");
  new ResizeObserver(() => map.resize()).observe($("#map"));
  const markers = {};
  let zonesData = {};
  let site = null;            // { zone, lots, cells: {lotId: [lng, lat]} }
  let suggested = new Set();  // lots cités dans la dernière réponse
  let selectedLot = null;

  const EMPTY = { type: "FeatureCollection", features: [] };
  const mapReady = new Promise((ok) => map.on("load", ok));
  mapReady.then(() => {
    // Relief (tuiles d'altitude libres) : les vols de caméra prennent du volume
    // Pas de relief 3D (terrain) : il coûtait ~80 % du temps de rendu sur une carte graphique intégrée
    // (12 ms sur 15 par image) pour un gain visuel quasi nul, les zones industrielles étant plates.
    map.setSky && map.setSky({ "sky-color": "#9cc9ec", "horizon-color": "#f3e6d4", "fog-color": "#f3e6d4", "sky-horizon-blend": 0.6, "horizon-fog-blend": 0.6, "fog-ground-blend": 0.4 });
    // Vue satellite (Esri World Imagery), affichée par le bouton 🛰️
    const firstSymbol = (map.getStyle().layers.find((l) => l.type === "symbol") || {}).id;
    map.addSource("sat", { type: "raster", tileSize: 256, maxzoom: 18, attribution: "Imagerie © Esri",   // au-delà de 18, Esri renvoie souvent « Map data not yet available » en Tunisie
      tiles: ["https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/tile/{z}/{y}/{x}"] });
    map.addLayer({ id: "sat", type: "raster", source: "sat", layout: { visibility: "none" } }, firstSymbol);
    // Site de la zone : emprise, parcelles (lots disponibles), bâtiments projetés sur le lot choisi
    map.addSource("site", { type: "geojson", data: EMPTY });
    map.addLayer({ id: "site-ground", type: "fill", source: "site", filter: ["==", ["get", "kind"], "ground"],
      paint: { "fill-color": "#d9dee3", "fill-opacity": 0.55 } });
    map.addLayer({ id: "site-other", type: "fill", source: "site", filter: ["==", ["get", "kind"], "other"],
      paint: { "fill-color": "#ffffff", "fill-opacity": 0.18 } });
    map.addLayer({ id: "site-lines", type: "line", source: "site", filter: ["in", ["get", "kind"], ["literal", ["other", "lot", "contour"]]],
      paint: { "line-color": ["case", ["==", ["get", "kind"], "contour"], "#E94E1B", "#ffffff"],
        "line-width": ["case", ["==", ["get", "kind"], "contour"], 2.5, 1], "line-opacity": 0.85 } });
    map.addLayer({ id: "site-lots", type: "fill-extrusion", source: "site", filter: ["==", ["get", "kind"], "lot"],
      paint: {
        "fill-extrusion-color": ["case", ["get", "selected"], "#E94E1B", ["get", "vitrine"], "#7B3FE4", ["get", "suggested"], "#F5A623", ["get", "devreg"], "#008D36", "#0A6FA9"],
        "fill-extrusion-height": ["case", ["get", "selected"], 0.05, ["get", "suggested"], 1.5, 0.4],
        "fill-extrusion-opacity": 0.72,
      } });
    map.addLayer({ id: "site-build", type: "fill-extrusion", source: "site", filter: ["==", ["get", "kind"], "build"],
      paint: { "fill-extrusion-color": "#eef2f5", "fill-extrusion-height": ["get", "h"], "fill-extrusion-base": 3, "fill-extrusion-opacity": 0.95 } });
    map.addLayer({ id: "site-labels", type: "symbol", source: "site", filter: ["==", ["get", "kind"], "label"],
      layout: { "text-field": ["get", "label"], "text-size": 12, "text-font": ["Noto Sans Bold"], "text-allow-overlap": false },
      paint: { "text-color": "#14263A", "text-halo-color": "#fff", "text-halo-width": 1.6 } });
    map.on("click", "site-lots", (e) => focusLot(e.features[0].properties.id));
    map.on("mouseenter", "site-lots", () => { map.getCanvas().style.cursor = "pointer"; });
    map.on("mouseleave", "site-lots", () => { map.getCanvas().style.cursor = ""; });
  });

  // -------- boutons de la carte
  const tools = document.createElement("div");
  tools.className = "map-tools";
  tools.innerHTML = `<button type="button" id="mHome" title="Vue d'ensemble de la Tunisie">🗺️</button>
    <button type="button" id="mSat" title="Vue satellite" aria-pressed="false">🛰️</button>`;
  $("#map").appendChild(tools);
  $("#mHome").onclick = () => { stopOrbit(); hideLotCard(); setSat(false); map.flyTo({ ...HOME, duration: 2600, essential: true, padding: { top: 0, bottom: 0, left: 0, right: 0 } }); };
  async function setSat(on) {
    await mapReady;
    map.setLayoutProperty("sat", "visibility", on ? "visible" : "none");
    $("#mSat").setAttribute("aria-pressed", String(on));
  }
  $("#mSat").onclick = () => setSat($("#mSat").getAttribute("aria-pressed") !== "true");

  // -------- orbite lente de la caméra (s'arrête dès que l'utilisateur touche la carte)
  let orbiting = false;
  // Orbite lente décorative : s'arrête seule après 25 s (la carte ne redessine plus en continu)
  let orbitEnd = 0;
  function orbit() { if (!orbiting) return; if (performance.now() > orbitEnd) { orbiting = false; return; }
    map.setBearing(map.getBearing() + 0.06); requestAnimationFrame(orbit); }
  function startOrbit() { orbitEnd = performance.now() + 25000; if (!orbiting) { orbiting = true; requestAnimationFrame(orbit); } }
  function stopOrbit() { orbiting = false; }
  ["mousedown", "wheel", "touchstart"].forEach((ev) => map.getCanvasContainer().addEventListener(ev, stopOrbit, { passive: true }));

  // -------- marqueurs de zones
  function dotStyle(el, z, hl) {
    const c = z.lots_disponibles > 0 ? (z.developpement_regional ? "#008D36" : "#0A6FA9") : "#9AA7B4";
    const s = hl ? 22 : 13;
    Object.assign(el.style, { width: s + "px", height: s + "px", background: c, outline: hl ? "3px solid #E94E1B" : "none" });
  }
  function popup(z) {
    const price = z.prix_dt_m2 != null ? `${z.prix_dt_m2} DT/m²` : "prix sur demande";
    const dist = Object.entries(z.distances_km || {}).filter(([k]) => ["port", "aeroport", "autoroute", "gare"].includes(k))
      .map(([k, v]) => `${k} ${v.km} km`).join(" · ");
    return `<div class="zpop"><b>${esc(z.nom)}</b><span class="ar" dir="rtl">${esc(z.nom_ar || "")}</span>${esc(z.gouvernorat)} — ${price}<br>
      <b>${z.lots_disponibles}</b> lots disponibles${z.developpement_regional ? " · développement régional" : ""}<br><small>${esc(dist)}</small>
      ${z.lots_disponibles ? `<button type="button" class="zfly" data-fly="${z.id}">Voir le site en 3D</button>` : ""}</div>`;
  }
  async function loadZones() {
    const zs = await (await fetch("/api/zones")).json();
    let lots = 0;
    zs.forEach((z) => {
      zonesData[z.id] = z; lots += z.lots_disponibles;
      if (z.lat == null) return;
      const el = document.createElement("div"); el.className = "zone-dot"; dotStyle(el, z, false);
      const pop = new maplibregl.Popup({ offset: 12, maxWidth: "260px" }).setHTML(popup(z));
      pop.on("open", () => { const b = pop.getElement().querySelector("[data-fly]"); if (b) b.onclick = () => { pop.remove(); flyToZone(z.id); }; });
      const m = new maplibregl.Marker({ element: el }).setLngLat([z.lng, z.lat]).setPopup(pop).addTo(map);
      el.addEventListener("click", () => { S.zone = z.id; });
      markers[z.id] = { m, el, pop };
    });
    if ($("#stats")) $("#stats").innerHTML = `<span><b>${zs.length}</b> zones</span><span><b>${lots}</b> lots disponibles</span><span><i class="dot g"></i>Développement régional <i class="dot b"></i>Littoral</span>`;
  }
  let highlighted = [];
  function highlight(ids, open) {
    highlighted.forEach((id) => markers[id] && dotStyle(markers[id].el, zonesData[id], false));
    highlighted = (ids || []).filter((id) => markers[id]);
    highlighted.forEach((id) => dotStyle(markers[id].el, zonesData[id], true));
    if (open && markers[open] && highlighted.length <= 1) return flyToZone(open);
    if (highlighted.length > 1) {
      stopOrbit(); hideLotCard();
      const b = new maplibregl.LngLatBounds();
      highlighted.forEach((id) => b.extend(markers[id].m.getLngLat()));
      map.fitBounds(b, { padding: 90, maxZoom: 9.5, pitch: 50, bearing: -12, duration: 2600 });
      if (open && markers[open]) { markers[open].m.togglePopup(); S.zone = open; }
    }
  }

  // -------- site 3D d'une zone : plan parcellaire RÉEL de l'AFI (table lots_kml) quand il existe.
  // Repli pour les zones sans plan : lotissement schématique autour du point de la zone (signalé sur la fiche).
  const M = (lat) => ({ lat: 1 / 111320, lng: 1 / (111320 * Math.cos(lat * Math.PI / 180)) });
  function rect(cx, cy, w, h, k) { // cx/cy en degrés, w/h en mètres
    const dx = (w / 2) * k.lng, dy = (h / 2) * k.lat;
    return [[[cx - dx, cy - dy], [cx + dx, cy - dy], [cx + dx, cy + dy], [cx - dx, cy + dy], [cx - dx, cy - dy]]];
  }
  function centroid(ring) {   // centre de gravité d'un polygone (formule de l'aire signée)
    let a = 0, x = 0, y = 0;
    for (let i = 0; i < ring.length - 1; i++) {
      const [x0, y0] = ring[i], [x1, y1] = ring[i + 1], c = x0 * y1 - x1 * y0;
      a += c; x += (x0 + x1) * c; y += (y0 + y1) * c;
    }
    if (Math.abs(a) < 1e-14) return ring[0];
    return [x / (3 * a), y / (3 * a)];
  }
  const hasPlan = () => site && site.lots.some((l) => l.geom);
  function siteBounds() {
    const b = new maplibregl.LngLatBounds();
    const add = (g) => g && g.forEach((p) => b.extend(p));
    if (site.contour) add(site.contour); else { site.lots.forEach((l) => add(l.geom)); site.autres.forEach((o) => add(o.geom)); }
    return b.isEmpty() ? null : b;
  }
  function buildSite() {
    if (!site) return EMPTY;
    const z = site.zone, k = M(z.lat), f = [];
    site.cells = {};
    const push = (l, ring, c) => {
      const sel = selectedLot === l.id;
      site.cells[l.id] = c;
      site.rings = site.rings || {}; site.rings[l.id] = ring;
      f.push({ type: "Feature", properties: { kind: "lot", id: l.id, selected: sel, suggested: suggested.has(l.id), vitrine: !!l.vitrine, devreg: !!z.developpement_regional },
        geometry: { type: "Polygon", coordinates: [ring] } });
      if (!sel) f.push({ type: "Feature", properties: { kind: "label", label: `${l.vitrine ? "📷 " : ""}Lot ${l.numero}` }, geometry: { type: "Point", coordinates: c } });
    };
    if (hasPlan()) {
      if (site.contour) f.push({ type: "Feature", properties: { kind: "contour" }, geometry: { type: "LineString", coordinates: site.contour } });
      site.autres.forEach((o) => f.push({ type: "Feature", properties: { kind: "other" }, geometry: { type: "Polygon", coordinates: [o.geom] } }));
      site.lots.forEach((l) => { if (l.geom) push(l, l.geom, centroid(l.geom)); });
      return { type: "FeatureCollection", features: f };
    }
    // Repli schématique (zone sans plan parcellaire)
    const lots = site.lots.slice(0, 48);
    const cols = Math.min(6, Math.max(2, Math.ceil(Math.sqrt(lots.length))));
    const cell = Math.min(130, Math.max(40, Math.sqrt(Math.max(...lots.map((l) => l.superficie_m2 || 900)))));
    const step = cell + 18, W = cols * step, H = Math.ceil(lots.length / cols) * step;
    lots.forEach((l, i) => {
      const c = [z.lng + (-W / 2 + step / 2 + (i % cols) * step) * k.lng, z.lat + (H / 2 - step / 2 - Math.floor(i / cols) * step) * k.lat];
      const side = Math.min(cell, Math.max(22, Math.sqrt(l.superficie_m2 || 900)));
      push(l, rect(c[0], c[1], side, side, k)[0], c);
    });
    return { type: "FeatureCollection", features: f };
  }
  async function showSite(zoneId) {
    await mapReady;
    if (!site || site.zone.id !== zoneId) {
      const plan = await (await fetch(`/api/zones/${zoneId}/lots`)).json();
      site = { zone: zonesData[zoneId], lots: plan.lots || [], autres: plan.autres || [], contour: plan.contour, cells: {} };
    }
    map.getSource("site").setData(buildSite());
  }
  async function flyToZone(id) {
    const z = zonesData[id];
    if (!z || z.lat == null) return;
    S.zone = id; stopOrbit(); hideLotCard(); selectedLot = null;
    closePopups();
    if (window.innerWidth < 900) $("#chat").classList.remove("open");
    await showSite(id);
    setSat(true);   // vue réelle du terrain pendant la plongée
    const b = hasPlan() && siteBounds();
    const cam = b ? map.cameraForBounds(b, { padding: 60, pitch: 60, bearing: -25 }) : null;
    const target = cam ? cam.center : [z.lng, z.lat], tz = cam ? Math.min(cam.zoom, 17) : 15.6, pad0 = { top: 0, bottom: 0, left: 0, right: 0 };
    map.flyTo({ center: target, zoom: tz, pitch: 60, bearing: -25, speed: 0.7, curve: 1.7, essential: true, padding: pad0 });
    map.once("moveend", async () => { if (S.zone !== id || selectedLot) return; await settle(target, tz, pad0); if (S.zone === id && !selectedLot) startOrbit(); });
  }
  // Relief : en fin de vol, MapLibre garde parfois l'altitude du point de départ (0 m) et la cible apparaît décalée.
  // On attend la tuile de relief, on recale la caméra sur le sol réel, puis on recentre sur la cible.
  async function settle(target, zoom, padding) {
    for (let i = 0; map.getTerrain && map.getTerrain() && i < 20 && map.queryTerrainElevation(target) == null; i++) await new Promise((r) => setTimeout(r, 100));
    if (map.terrain && map.transform.recalculateZoom) map.transform.recalculateZoom(map.terrain);
    await new Promise((ok) => { map.once("moveend", ok); map.easeTo({ center: target, zoom, padding, duration: 700, essential: true }); });
  }
  const focusZone = flyToZone;

  async function focusLot(id) {
    id = +id;
    let lot = site && site.lots.find((l) => l.id === id);
    if (!lot) lot = await (await fetch(`/api/lots/${id}`)).json();
    if (!lot || lot.error) return;
    stopOrbit(); setSat(true); closePopups();
    if (window.innerWidth < 900) $("#chat").classList.remove("open");
    if (!site || site.zone.id !== lot.zone_id) { S.zone = lot.zone_id; site = null; await showSite(lot.zone_id); }
    if (!site.lots.find((l) => l.id === id)) { site.lots.unshift(lot); }
    lot = site.lots.find((l) => l.id === id);
    selectedLot = id;
    map.getSource("site").setData(buildSite());
    const c = site.cells[id];
    const vitrineP = fetch(`/api/lots/${id}/vitrine`).then((r) => r.json()).catch(() => ({ medias: [] }));
    if (!c) {   // lot absent du plan parcellaire : fiche seule, sans inventer d'emplacement
      showcase.open(lot, await vitrineP, null); return;
    }
    panel.hidden = false;   // pour que le cadrage tienne compte du panneau
    const side = Math.sqrt(lot.superficie_m2 || 2500);
    const zoom = Math.max(17.2, Math.min(19.8, 19.5 - Math.log2(side / 50)));   // gros lot -> caméra plus haute
    map.flyTo({ center: c, zoom, pitch: 62, bearing: map.getBearing() + 50, curve: 1.4, duration: map.getZoom() < 12 ? 8000 : 3800, essential: true,
      padding: showcase.padding() });
    map.once("moveend", async () => { if (selectedLot !== id) return; await settle(c, zoom, showcase.padding()); if (selectedLot === id) startOrbit(); });
    const vitrine = await vitrineP;
    showcase.open(lot, vitrine, site.rings[id]);
  }

  // -------- vitrine du lot (vidéo de référence) : maquette 3D en coupe + pastilles + panneau photos
  const L3 = import("/static/lot3d.js").then(async (mod) => { await mapReady; return mod.createLot3D(map, maplibregl); })
    .catch((e) => { console.warn("Vitrine 3D indisponible :", e); return null; });
  const ICONS = { exterieur: "🏭", production: "⚙️", stockage: "📦", bureaux: "💼", quai: "🚚", terrain: "🌍" };
  const SPACE_NAMES = { exterieur: "Extérieur", production: "Atelier de production", stockage: "Stockage", bureaux: "Bureaux",
    quai: "Quais de chargement", terrain: "Terrain" };
  const panel = document.createElement("aside");
  panel.className = "lot-panel"; panel.hidden = true; panel.setAttribute("aria-label", "Fiche du lot");
  const views = document.createElement("div");
  views.className = "lot-views"; views.hidden = true;
  views.innerHTML = `<button type="button" data-v="coupe" class="on">Intérieur</button><button type="button" data-v="ferme">Bâtiment</button><button type="button" data-v="terrain">Terrain</button>`;
  const peek = document.createElement("div"); peek.className = "lot-peek"; peek.hidden = true;
  $("#map").append(panel, views, peek);
  const showcase = {
    lot: null, vitrine: null, pins: [], space: null, img: 0, info: null,
    padding() {
      const w = $("#map").clientWidth, h = $("#map").clientHeight;
      if (panel.hidden) return { top: 0, bottom: 0, left: 0, right: 0 };
      // Carte étroite : le panneau devient un tiroir en bas (CSS @container) -> on cadre au-dessus
      if (w < 760) return { top: 0, bottom: Math.round(h * 0.45), left: 0, right: 0 };
      return { top: 0, bottom: 0, left: 0, right: Math.min(360, w * 0.4) };
    },
    medias(space) { const all = (this.vitrine && this.vitrine.medias) || []; return space ? all.filter((m) => m.espace === space) : all; },
    async open(lot, vitrine, ring) {
      this.close(true);
      this.lot = lot; this.vitrine = vitrine || { medias: [] }; this.space = null; this.img = 0; this.info = null;
      dusk(true);
      panel.hidden = false; this.render();
      if (!ring) return;
      const l3 = await L3; if (!l3 || this.lot !== lot) return;
      const reelle = this.vitrine.modele_url || (this.vitrine.medias || []).length;
      this.typeBat = reelle ? (this.vitrine.type || "usine") : ((S.projet && S.projet.type) || this.vitrine.type || "usine");
      this.info = await l3.show({ ring, type: this.typeBat, modeleUrl: this.vitrine.modele_url });
      if (this.lot !== lot) return;
      views.hidden = false; this.setView("coupe", true);
      this.info.spaces.forEach((sp) => this.pin(sp));
      this.render();
    },
    pin(sp) {
      const n = this.medias(sp.key).length;
      const el = document.createElement("button");
      el.type = "button"; el.className = "space-pin" + (n ? "" : " empty");
      el.innerHTML = `<span class="sp-i">${ICONS[sp.key] || "•"}</span><span class="sp-l">${esc(sp.label)}</span>${n ? `<span class="sp-n">${n}</span>` : ""}`;
      el.setAttribute("aria-label", `${sp.label} : ${n} photo(s)`);
      el.onmouseenter = () => this.peek(sp, el); el.onmouseleave = () => { peek.hidden = true; };
      el.onfocus = () => this.peek(sp, el); el.onblur = () => { peek.hidden = true; };
      el.onclick = (e) => { e.stopPropagation(); peek.hidden = true; this.select(sp, el); };
      const wrap = document.createElement("div"); wrap.className = "space-pin-wrap"; wrap.appendChild(el);   // MapLibre positionne le conteneur
      const mk = new maplibregl.Marker({ element: wrap, anchor: "bottom" }).setLngLat(sp.lngLat).addTo(map);
      el.classList.add("arrive"); el.style.animationDelay = (1.6 + this.pins.length * 0.12) + "s";   // après la levée du toit
      this.pins.push(mk);
    },
    peek(sp, el) {
      const list = this.medias(sp.key), m0 = list[0];
      peek.innerHTML = `${m0 ? `<img src="${esc(m0.url)}" alt="">` : `<div class="pk-ph">${ICONS[sp.key] || ""}</div>`}
        <div class="pk-t">${esc(SPACE_NAMES[sp.key] || sp.label)} · Lot ${esc(this.lot.numero)}</div>
        <div class="pk-s">${m0 ? `${list.length} photo${list.length > 1 ? "s" : ""} · cliquer pour ouvrir` : "Vue 3D indicative · cliquer pour ouvrir"}</div>`;
      const r = el.getBoundingClientRect(), box = $("#map").getBoundingClientRect();
      peek.hidden = false;
      const x = Math.min(box.width - 236, Math.max(8, r.left - box.left + r.width / 2 - 114));
      const y = Math.max(8, r.top - box.top - peek.offsetHeight - 10);
      Object.assign(peek.style, { left: x + "px", top: y + "px" });
    },
    select(sp, el) {
      this.space = sp.key; this.img = 0;
      this.pins.forEach((p) => p.getElement().firstChild.classList.toggle("on", p.getElement().firstChild === el));
      stopOrbit();
      map.easeTo({ center: sp.lngLat, zoom: Math.min(19, map.getZoom() + 0.4), pitch: 58, duration: 1400, padding: this.padding() });
      this.render();
    },
    setView(v, silent) {
      views.querySelectorAll("button").forEach((b) => b.classList.toggle("on", b.dataset.v === v));
      this.pins.forEach((p) => { p.getElement().style.display = v === "terrain" ? "none" : ""; });
      if (!silent) L3.then((l3) => l3 && l3.setMode(v));
    },
    render() {
      const l = this.lot; if (!l) return;
      const z = (site && site.zone) || zonesData[l.zone_id] || {};
      const v = this.vitrine || {};
      const list = this.space ? [...this.medias(this.space), ...this.medias().filter((m) => m.espace !== this.space)] : this.medias();
      const hero = list[this.img] || null;
      const total = l.prix_dt_m2 && l.superficie_m2 ? Math.round(l.prix_dt_m2 * l.superficie_m2).toLocaleString("fr-FR") : null;
      const TYPE_NOMS = { usine: "Usine type", entrepot: "Entrepôt type", atelier: "Atelier type", bureaux: "Bureaux type" };
      const adapte = !v.modele_url && !(v.medias || []).length && S.projet && S.projet.type;
      const sp = this.space ? `${ICONS[this.space]} ${SPACE_NAMES[this.space]}` : (adapte ? `${TYPE_NOMS[S.projet.type]} · adapté à votre projet` : (v.type_libelle || "Usine type"));
      const info = this.info;
      panel.innerHTML = `<button type="button" class="lp-x" aria-label="Fermer la fiche">✕</button>
        <div class="lp-hero">${hero ? `<img src="${esc(hero.url)}" alt="${esc(hero.legende || hero.espace_libelle || "")}">` +
          (list.length > 1 ? `<button type="button" class="lp-nav prev" aria-label="Photo précédente">‹</button><button type="button" class="lp-nav next" aria-label="Photo suivante">›</button>` : "") +
          `<span class="lp-tag">${esc(hero.espace_libelle || "")}${hero.legende && hero.legende !== hero.espace_libelle ? " · " + esc(hero.legende) : ""}</span>`
          : `<div class="lp-ph"><span>📷</span>Photos à venir<small>L'AFI peut les ajouter depuis le tableau de bord</small></div>`}</div>
        <div class="lp-body">
          <div class="lp-k">${esc(z.nom || l.zone || "")}${z.gouvernorat ? " · " + esc(z.gouvernorat) : ""} · Lot ${esc(l.numero)}</div>
          <div class="lp-t">${esc(v.titre || sp)}</div>
          ${v.titre ? `<div class="lp-st">${esc(sp)}</div>` : ""}
          <div class="lp-g">
            <div><small>Superficie</small><b>${(l.superficie_m2 || 0).toLocaleString("fr-FR")} m²</b></div>
            <div><small>Prix</small><b>${l.prix_dt_m2 != null ? l.prix_dt_m2 + " DT/m²" : "sur demande"}</b></div>
            <div><small>Total ≈</small><b>${total ? total + " DT" : "—"}</b></div>
            ${info ? `<div><small title="Surface bâtie possible (estimation)">Bâti ≈</small><b>${info.footprint.toLocaleString("fr-FR")} m²</b></div>
            <div><small>Emprise</small><b>${info.L} × ${info.W} m</b></div><div><small>Hauteur</small><b>${Number(info.hauteur).toLocaleString("fr-FR")} m</b></div>` : ""}
          </div>
          ${v.description ? `<p class="lp-d" dir="auto">${esc(v.description)}</p>` : ""}
          <button type="button" class="lp-cta">📞 Réserver un appel</button>
          ${list.length ? `<div class="lp-th">${list.map((m, i) => `<button type="button" data-i="${i}" class="${i === this.img ? "on" : ""}" title="${esc(m.espace_libelle)}"><img src="${esc(m.url)}" alt="${esc(m.espace_libelle)}" loading="lazy"></button>`).join("")}</div>` : ""}
          <div class="lp-n">Prix et surface : données AFI. ${l.geom ? "Parcelle : plan parcellaire AFI." : (site && site.cells[l.id] ? "Emplacement : schéma indicatif." : "Parcelle absente du plan numérique AFI.")} Bâtiment 3D : projection indicative${v.modele_url ? " (modèle fourni par l'AFI)" : ""}.</div>
        </div>`;
      panel.querySelector(".lp-x").onclick = () => this.exit();
      panel.querySelector(".lp-cta").onclick = () => { $("#chat").classList.add("open"); send(`Je souhaite être rappelé(e) pour le lot ${l.numero} (${z.nom || ""})`); };
      const go = (d) => { this.img = (this.img + d + list.length) % list.length; this.render(); };
      const pv = panel.querySelector(".prev"), nx = panel.querySelector(".next");
      if (pv) pv.onclick = () => go(-1);
      if (nx) nx.onclick = () => go(1);
      panel.querySelectorAll(".lp-th button").forEach((b) => { b.onclick = () => { this.img = +b.dataset.i; this.render(); }; });
    },
    close(keepPanel) {
      this.pins.forEach((p) => p.remove()); this.pins = []; peek.hidden = true; views.hidden = true;
      L3.then((l3) => l3 && l3.hide());
      if (!keepPanel) { panel.hidden = true; this.lot = null; this.info = null; dusk(false); }
    },
    exit() {
      this.close(); selectedLot = null;
      if (site) {
        map.getSource("site").setData(buildSite());
        map.flyTo({ center: [site.zone.lng, site.zone.lat], zoom: 15.6, pitch: 62, speed: 0.8, padding: { top: 0, bottom: 0, left: 0, right: 0 } });
      }
    },
  };
  views.addEventListener("click", (e) => { const b = e.target.closest("button"); if (b) showcase.setView(b.dataset.v); });
  document.addEventListener("keydown", (e) => { if (e.key === "Escape" && !panel.hidden) showcase.exit(); });
  // Ambiance « fin de journée » pendant la visite du lot (comme la vidéo) : imagerie assombrie, ciel doré
  function dusk(on) {
    mapReady.then(() => {
      map.setPaintProperty("sat", "raster-brightness-max", on ? 0.82 : 1);
      map.setPaintProperty("sat", "raster-saturation", on ? -0.15 : 0);
      map.setPaintProperty("sat", "raster-contrast", on ? 0.08 : 0);
      map.setPaintProperty("site-lots", "fill-extrusion-opacity", on ? 0.28 : 0.72);   // le lot visité ressort
      map.setPaintProperty("site-labels", "text-opacity", on ? 0.55 : 1);
      if (map.setSky) map.setSky(on
        ? { "sky-color": "#2b3f63", "horizon-color": "#f2b27a", "fog-color": "#e9b98f", "sky-horizon-blend": 0.7, "horizon-fog-blend": 0.5, "fog-ground-blend": 0.5 }
        : { "sky-color": "#9cc9ec", "horizon-color": "#f3e6d4", "fog-color": "#f3e6d4", "sky-horizon-blend": 0.6, "horizon-fog-blend": 0.6, "fog-ground-blend": 0.4 });
    });
  }
  function closePopups() { Object.values(markers).forEach((x) => x.pop.isOpen() && x.pop.remove()); }
  function hideLotCard() { showcase.close(); }

  // Lots cités dans une réponse : mis en avant sur le site 3D
  function markSuggested(message) {
    suggested = new Set([...String(message || "").matchAll(/\[\[LOT:(\d+):/g)].map((m) => +m[1]));
    if (site && map.getSource("site")) map.getSource("site").setData(buildSite());
  }

  // ------------------------------------------------------------------ rendu des messages
  function esc(s) { return String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&apos;" }[c])); }  // &apos; (sans chiffres) : le repérage des nombres ne doit pas couper l'entité
  // ------------------------------------------------------------------ rendu des réponses (cartes)
  // Le texte de Dalila garde des repères qui survivent à la traduction : balises [[ZONE]], [[LOT]],
  // sections [[SEC:type]] … [[SEC:/]] et lignes « - a — b — c ». On en fait des cartes lisibles.
  const ic = (id, cls = "") => `<svg class="${cls}" aria-hidden="true"><use href="#i-${id}"/></svg>`;
  // Libellés des cartes dans la langue de la réponse
  const UI = {
    fr: { reco: "Recommandation", ia: "Analyse de Dalila", budget: "Budget", terrain: "terrain", why: "Raisonnement de Dalila", step: "Étape", detail: "Précisions" },
    en: { reco: "Recommendation", ia: "Dalila's analysis", budget: "Budget", terrain: "land", why: "How Dalila reasoned", step: "Step", detail: "Details" },
    de: { reco: "Empfehlung", ia: "Dalilas Analyse", budget: "Budget", terrain: "Grundstück", why: "Dalilas Vorgehen", step: "Schritt", detail: "Details" },
    tr: { reco: "Öneri", ia: "Dalila'nın analizi", budget: "Bütçe", terrain: "arsa", why: "Dalila'nın akıl yürütmesi", step: "Adım", detail: "Ayrıntılar" },
    ar: { reco: "التوصية", ia: "تحليل دليلة", budget: "الميزانية", terrain: "الأرض", why: "كيف وجدت دليلة الجواب", step: "المرحلة", detail: "التفاصيل" },
    tn_l: { reco: "Nasi7ti", ia: "Ta7lil Dalila", budget: "Budget", terrain: "terrain", why: "Kifech l9at Dalila", step: "Étape", detail: "Tafasil" },
  };
  let uiLang = "fr";
  const L = (k) => (UI[uiLang] || UI.fr)[k];
  function inline(s) {
    // s est déjà échappé : balises de Dalila -> éléments cliquables
    return s
      .replace(/\[\[ZONE:(\d+):([^\]]*)\]\]/g, (_, id, n) => `<span class="chip" data-zone="${id}" role="button" tabindex="0">${ic("pin")}${n}</span>`)
      .replace(/\[\[LOT:(\d+):([^\]]*)\]\]/g, (_, id, n) => `<span class="chip lot" data-lot="${id}">${ic("cube")}${n}</span>`)
      .replace(/\[\[PDF:([^:\]]*(?::[^:\]]*)?):([^\]]*)\]\]/g, (_, u, l) => `<a href="${u.startsWith("/") ? "https://afi.e-industrie.gov.tn" + u : u}" target="_blank" rel="noopener">${ic("doc")} ${l}</a>`)
      .replace(/(https?:\/\/[^\s<)]+|www\.[^\s<)]+)/g, (u) => `<a href="${u.startsWith("http") ? u : "https://" + u}" target="_blank" rel="noopener">${u.replace(/^https?:\/\//, "")}</a>`)
      .replace(/\*\*([^*]+)\*\*/g, "<b>$1</b>")
      // nombre + unité toujours lus de gauche à droite, même dans une phrase en arabe
      .replace(/(\+?\d[\d   .,]*(?:\s?(?:m²|m2|DT\/m²|DT|km|%))?)(?![^<]*>)/g, "<bdi>$1</bdi>");
  }
  const fmtInline = (s) => inline(esc(s.trim()));
  const num = (s) => { const m = String(s).match(/(\d[\d\s  ]*(?:[.,]\d+)?)/); return m ? parseFloat(m[1].replace(/[\s  ]/g, "").replace(",", ".")) : null; };
  // « Étiquette : valeur » -> étiquette en gras (la première « : » hors balise et hors lien)
  function kv(s) {
    const m = s.match(/^([^:\[\]]{2,70}?)\s?:\s+(.+)$/);
    return m && !/https?$/.test(m[1]) ? { k: m[1].trim(), v: m[2] } : null;
  }

  function lotCard(item, rank) {
    const parts = item.split(/\s+—\s+/);
    const lotM = parts[0].match(/\[\[LOT:(\d+):([^\]]*)\]\]/);
    if (!lotM) return null;
    const zoneTag = parts.find((p) => /\[\[ZONE:/.test(p)) || "";
    const surf = parts.find((p) => /m²|m2/.test(p) && !/DT/.test(p) && !/\[\[/.test(p));
    const price = parts.find((p) => /DT\s*\/\s*m²|DT\/m²/.test(p)) || parts.find((p, i) => i > 1 && !/\[\[|m²/.test(p) && p.length < 40);
    const extras = parts.filter((p) => p !== parts[0] && p !== zoneTag && p !== surf && p !== price);
    const s = num(surf), pr = price && /DT/.test(price) ? num(price) : null;
    const total = s && pr ? Math.round(s * pr).toLocaleString("fr-FR") : null;
    const zm = zoneTag.match(/\[\[ZONE:(\d+):([^\]]*)\]\]\s*(\(([^)]*)\))?/);
    const stats = [];
    if (surf) stats.push(`<span class="stat" dir="auto">${ic("cube")}<bdi>${esc(surf)}</bdi></span>`);
    if (price) stats.push(`<span class="stat" dir="auto">${ic("wallet")}<bdi>${esc(price)}</bdi></span>`);
    extras.forEach((x) => {
      const good = /(d[ée]veloppement|تنمية|jehaw|regional|régional|Entwicklung|kalkınma)/i.test(x);
      const dist = /\d/.test(x) && /km/.test(x);
      stats.push(`<span class="stat ${good ? "good" : ""}">${dist ? ic("route") : good ? ic("gift") : ""}${fmtInline(x)}</span>`);
    });
    return `<div class="lot-c" data-lot="${lotM[1]}" role="button" tabindex="0" title="Voir ce lot en 3D">${rank === 0 ? '<span class="lc-rank"></span>' : ""}
      <div class="lc-name">${esc(lotM[2])}<span class="go3d">${ic("cube")}3D</span></div>
      <div class="lc-total">${total ? `<b><bdi>≈ ${total} DT</bdi></b>${L("terrain")}` : ""}</div>
      ${zm ? `<div class="lc-zone">${ic("pin")}<span>${esc(zm[2])}${zm[4] ? ` · ${esc(zm[4])}` : ""}</span></div>` : ""}
      <div class="lc-stats">${stats.join("")}</div></div>`;
  }
  function zoneCard(item) {
    const parts = item.split(/\s+—\s+/);
    const zm = parts[0].match(/^\[\[ZONE:(\d+):([^\]]*)\]\]\s*(\(([^)]*)\))?/);
    if (!zm) return null;
    const stats = parts.slice(1).map((x) => {
      const good = /(d[ée]veloppement|تنمية|regional|régional)/i.test(x);
      const ico = /DT|السوم|soum|prix|price|demande/i.test(x) ? ic("wallet") : /km/.test(x) ? ic("route") : /lot|قطع|Parsel|Los/i.test(x) ? ic("cube") : good ? ic("gift") : "";
      return `<span class="stat ${good ? "good" : ""}">${ico}${fmtInline(x)}</span>`;
    });
    return `<div class="zone-c" data-zone="${zm[1]}" role="button" tabindex="0"><div class="zc-name">${ic("pin")}${esc(zm[2])}${zm[4] ? ` <small>· ${esc(zm[4])}</small>` : ""}</div>
      <div class="lc-stats">${stats.join("")}</div></div>`;
  }

  const SEC = {
    conseils: { cls: "advice", icon: "spark" }, budget: { cls: "budget", icon: "wallet" }, comparaison: { cls: "compare", icon: "scale" },
    scenarios: { cls: "scen", icon: "route" }, ia: { cls: "ia", icon: "spark" },
  };
  function renderSection(sec) {
    const title = sec.title.replace(/\s*:\s*$/, "");
    const t = sec.type;
    if (t === "hypotheses") return `<div class="sec hypo">${ic("info")}<div>${fmtInline(sec.title + " " + sec.paras.join(" "))}</div></div>`;
    if (t === "compris") return `<div class="sec understood">${ic("brain")}<div>${fmtInline(sec.title)}</div></div>`;
    if (t === "conseil") return `<div class="sec note">${ic("shield")}<div>${fmtInline([sec.title, ...sec.paras].join(" "))}</div></div>`;
    if (t === "verdict") return `<div class="verdict"><span class="ic">${ic("trophy")}</span><div><small>${L("reco")}</small>${fmtInline([sec.title, ...sec.paras].join(" "))}</div></div>`;
    const meta = SEC[t] || { cls: "advice", icon: "spark" };
    let body = "";
    if (t === "kpi") {
      // indicateurs : « Libellé : valeur » -> tuiles ; un niveau de risque prend sa couleur
      const tiles = sec.items.map((it) => { const p = kv(it) || { k: "", v: it };
        const tone = /critique|critical|حرج/i.test(p.v) ? "bad" : /surveiller|watch|متابعة/i.test(p.v) ? "warn" : /temps|on track/i.test(p.v) ? "good" : "";
        return `<div class="kpi ${tone}"><small dir="auto">${esc(p.k)}</small><b dir="auto">${fmtInline(p.v)}</b></div>`; }).join("");
      return `<div class="sec kpis"><div class="sec-h"><span class="ic">${ic("chart")}</span>${esc(title)}</div><div class="kpi-grid">${tiles}</div></div>`;
    }
    if (t === "grille") {
      // tableau à colonnes : première ligne = en-têtes, cellules séparées par « | »
      const [head, ...rows] = sec.items.map((it) => it.split(/\s*\|\s*/));
      if (!head) return "";
      const cell = (c) => { const tone = /critique|critical|non conforme|écartée|^non$|حرج/i.test(c.trim()) ? "bad" : /surveiller|watch/i.test(c) ? "warn" : /^conforme$|dans les temps|^oui$/i.test(c.trim()) ? "good" : "";
        return `<td dir="auto"${c.length < 22 ? ' class="nw"' : ""}>${tone ? `<span class="pill ${tone}">${fmtInline(c)}</span>` : fmtInline(c)}</td>`; };
      return `<div class="sec table"><div class="sec-h"><span class="ic">${ic("chart")}</span>${esc(title)}</div>
        <div class="tb-wrap"><table class="tb grid"><thead><tr>${head.map((h) => `<th dir="auto">${esc(h)}</th>`).join("")}</tr></thead>
        <tbody>${rows.map((r) => `<tr>${r.map((c, i) => { const m = i === 0 && c.match(/^(.+?)\s+·\s+(.+)$/);   // « Réf · objet » : réf en gras, objet en petit
          return m ? `<td dir="auto"><b>${fmtInline(m[1])}</b><small class="tb-sub">${fmtInline(m[2])}</small></td>` : cell(c); }).join("")}</tr>`).join("")}</tbody></table></div></div>`;
    }
    if (t === "tableau") {
      // Synthèse d'une démarche : tableau N° | Étape | Précisions (défile horizontalement sur mobile)
      const rows = sec.items.map((it, i) => { const p = kv(it);
        // une étape sans précision occupe les deux colonnes ; une liste « a ; b ; c » devient des puces
        const det = p ? (/;/.test(p.v) ? `<ul class="tb-l">${p.v.split(/\s*[;؛]\s*/).filter(Boolean).map((x) => `<li>${fmtInline(x)}</li>`).join("")}</ul>` : fmtInline(p.v)) : "";
        return `<tr><td class="tb-n"><bdi>${i + 1}</bdi></td>${p ? `<td class="tb-k" dir="auto">${fmtInline(p.k)}</td><td dir="auto">${det}</td>`
          : `<td colspan="2" dir="auto">${fmtInline(it)}</td>`}</tr>`; }).join("");
      return `<div class="sec table"><div class="sec-h"><span class="ic">${ic("doc")}</span>${esc(title)}</div>
        <div class="tb-wrap"><table class="tb"><thead><tr><th>N°</th>${sec.items.some((it) => kv(it)) ? `<th>${esc(L("step"))}</th><th>${esc(L("detail"))}</th>` : `<th colspan="2">${esc(L("step"))}</th>`}</tr></thead><tbody>${rows}</tbody></table></div></div>`;
    }
    if (t === "comparaison") {
      body = `<div class="cmp">${sec.items.map((it) => {
        const p = kv(it); const name = p ? p.k : ""; const rest = p ? p.v : it;
        const segs = rest.split(/\s*[;؛]\s*/).map((m) => m.replace(/\.$/, "").trim()).filter(Boolean);
        const price = segs.find((m) => /DT|demande|السوم|soum/i.test(m) && !/\[\[/.test(m));
        const zone = segs.find((m) => /^\[\[ZONE:/.test(m));
        const metrics = segs.filter((m) => m !== price && m !== zone).map((m) => {
          const good = /d[ée]veloppement|تنمية|jehaw/i.test(m), dist = /km/.test(m);
          return `<span class="stat ${good ? "good" : ""}">${dist ? ic("route") : good ? ic("gift") : ""}${fmtInline(m)}</span>`;
        }).join("");
        return `<div class="cmp-card"><div class="cmp-t">${ic("pin")}${esc(name)}${price ? `<span class="cmp-p"><bdi>${esc(price)}</bdi></span>` : ""}</div>
          ${zone ? `<div class="cmp-z">${fmtInline(zone)}</div>` : ""}<div class="cmp-m">${metrics}</div></div>`;
      }).join("")}</div>`;
    } else if (t === "budget" || t === "scenarios") {
      body = sec.items.map((it, i) => `<div class="opt"><span class="opt-n">${i + 1}</span><div class="opt-v">${fmtInline(it)}</div></div>`).join("")
        + sec.paras.map((p) => `<div class="p" style="margin-top:8px">${fmtInline(p)}</div>`).join("");
    } else if (t === "ia") {
      body = [sec.title, ...sec.paras].filter((x) => x.trim()).map((p) => `<div class="p">${fmtInline(p)}</div>`).join("")
        + (sec.items.length ? `<ul class="list">${sec.items.map((i) => `<li>${fmtInline(i)}</li>`).join("")}</ul>` : "");
      return `<div class="sec ia"><div class="sec-h"><span class="ic">${ic("spark")}</span>${L("ia")}</div>${body}</div>`;
    } else {
      body = `<div class="adv">${sec.items.map((it, i) => {
        const p = kv(it);
        return `<div class="adv-row"><span class="adv-n">${i + 1}</span><div>${p ? `<span class="adv-k">${esc(p.k)}</span><span class="adv-v">${fmtInline(p.v)}</span>` : `<span class="adv-v">${fmtInline(it)}</span>`}</div></div>`;
      }).join("")}</div>` + sec.paras.map((p) => `<div class="p" style="margin-top:8px">${fmtInline(p)}</div>`).join("");
    }
    const head = t === "budget" ? "" : `<div class="sec-h"><span class="ic">${ic(meta.icon)}</span>${esc(title)}</div>`;
    const lead = t === "budget" ? `<div class="sec-h"><span class="ic">${ic("wallet")}</span>${L("budget")}</div><div class="p" style="margin-bottom:6px">${fmtInline(title)}</div>` : "";
    return `<div class="sec ${meta.cls}">${head}${lead}${body}</div>`;
  }

  function formatMessage(text) {
    const choices = [];
    const raw = String(text).replace(/\[\[CHOIX:([^\]]*)\]\]/g, (_, c) => { choices.push(c); return ""; }).trim();
    const out = [];
    let sec = null, items = [], first = true;
    const flushItems = () => {
      if (!items.length) return;
      const lots = items.map((it, i) => /^\s*\[\[LOT:/.test(it) ? lotCard(it, i) : null);
      const zones = items.map((it) => /^\s*\[\[ZONE:/.test(it) && /\s—\s/.test(it) ? zoneCard(it) : null);
      if (lots.every(Boolean)) out.push(`<div class="cards">${lots.join("")}</div>`);
      else if (zones.every(Boolean)) out.push(`<div class="cards">${zones.join("")}</div>`);
      else out.push(`<ul class="list">${items.map((it) => { const p = kv(it);
        return `<li dir="auto">${p ? `<span class="kv-k">${esc(p.k)} :</span> ${fmtInline(p.v)}` : fmtInline(it)}</li>`; }).join("")}</ul>`);
      items = [];
    };
    const closeSec = () => { if (sec) { out.push(renderSection(sec)); sec = null; } };
    raw.split("\n").forEach((line) => {
      const marks = [...line.matchAll(/\[\[SEC:([^\]]*)\]\]/g)].map((m) => m[1]);
      let clean = line.replace(/\[\[SEC:[^\]]*\]\]/g, "").trim();
      const open = marks.find((m) => m !== "/");
      if (open) { flushItems(); closeSec(); sec = { type: open, title: "", items: [], paras: [] }; }
      const m = clean.match(/^-\s+(.*)/);
      if (sec) {
        if (m) sec.items.push(m[1]);
        else if (clean) { if (open && !sec.title) sec.title = clean; else sec.paras.push(clean); }
      } else if (m) {
        items.push(m[1]);
      } else if (clean) {
        flushItems();
        if (/(\+216|www\.afi\.nat\.tn)/.test(clean) && /AFI/.test(clean)) {
          const tel = (clean.match(/\+216[\d\s]+/) || [""])[0].trim();
          out.push(`<div class="contact-c"><span class="ic">${ic("phone")}</span><div>${fmtInline(clean.replace(tel, "").replace(/—\s*Tél\.\s*—/, "—"))}
            ${tel ? `<div><a class="tel" href="tel:${tel.replace(/\s/g, "")}">${esc(tel)}</a></div>` : ""}</div></div>`);
        } else {
          out.push(`<div class="${first ? "lead" : "p"}" dir="auto">${fmtInline(clean)}</div>`);
          first = false;
        }
      }
      if (marks.includes("/")) closeSec();
    });
    flushItems(); closeSec();
    return { html: out.join(""), choices };
  }

  const box = $("#messages");
  function scroll() { box.scrollTop = box.scrollHeight; }
  function hideWelcome() { const w = $("#welcome"); if (w) w.remove(); }
  function addUser(text, voice) {
    hideWelcome();
    const row = document.createElement("div"); row.className = "row user";
    const d = document.createElement("div"); d.className = "msg user"; d.dir = "auto";
    // message vocal : silhouette de l'onde et durée (l'audio lui-même n'est pas conservé), puis le texte reconnu
    const clip = voice && voice.peaks ? `<div class="vclip">${ic("mic")}<span class="vbars">${voice.peaks.map((p) =>
      `<i style="height:${Math.round(18 + 82 * p)}%"></i>`).join("")}</span><span class="vdur">${recUI.fmtT(voice.dur)}</span></div>` : "";
    d.innerHTML = clip + (voice ? `<span class="voice-tag">${voice.peaks ? "" : ic("mic")}texte reconnu</span>` : "") + esc(text);
    if (clip) d.classList.add("voice");
    row.appendChild(d); box.appendChild(row); scroll();
  }
  const THINK = ["Je comprends votre question…", "Je cherche dans les données de l'AFI…", "Je compare les zones et les lots…", "Je prépare mes conseils…"];
  function addTyping() {
    const row = document.createElement("div"); row.className = "row bot";
    row.innerHTML = `<span class="mini"><img src="/static/img/dalila.png" alt=""></span><div class="thinking"><span class="orbit"></span><span class="t-txt">${THINK[0]}</span></div>`;
    box.appendChild(row); scroll();
    let i = 0; const txt = row.querySelector(".t-txt");
    const timer = setInterval(() => { i = Math.min(i + 1, THINK.length - 1); txt.textContent = THINK[i]; }, 1300);
    return { remove() { clearInterval(timer); row.remove(); } };
  }
  // ---- démarche de Dalila en direct (étapes réelles du graphe LangGraph, envoyées par le serveur)
  const fmtS = (ms) => (ms / 1000).toLocaleString("fr-FR", { minimumFractionDigits: 1, maximumFractionDigits: 1 }) + " s";
  function stepsHtml(steps) {
    return `<ol class="tr-list">${steps.map((s) => `<li class="tr-step ${s.state}" data-node="${esc(s.node)}">
      <span class="tr-ic">${s.state === "done" ? ic("check") : ""}</span>
      <div class="tr-body"><div class="tr-t">${esc(s.titre)}</div>${(s.details || []).map((d) => `<div class="tr-d" dir="auto">${esc(d)}</div>`).join("")}</div></li>`).join("")}</ol>`;
  }
  function addTrace() {
    hideWelcome();
    const row = document.createElement("div"); row.className = "row bot";
    row.innerHTML = `<span class="mini"><img src="/static/img/dalila.png" alt=""></span>
      <div class="trace live"><div class="tr-h"><span class="orbit"></span><span class="tr-h-t">Dalila réfléchit</span><span class="tr-time">0,0 s</span></div><div class="tr-steps"></div></div>`;
    box.appendChild(row); scroll();
    const steps = [], t0 = performance.now();
    const timeEl = row.querySelector(".tr-time"), list = row.querySelector(".tr-steps");
    const tick = setInterval(() => { timeEl.textContent = fmtS(performance.now() - t0); }, 100);
    const render = () => { list.innerHTML = stepsHtml(steps); scroll(); };
    return {
      event(ev) {
        if (ev.type === "en_cours") {
          if (!steps.find((s) => s.node === ev.node)) steps.push({ node: ev.node, titre: ev.titre, state: "running", details: [] });
        } else if (ev.type === "etape") {
          const s = steps.find((x) => x.node === ev.node) || (steps.push({ node: ev.node }), steps[steps.length - 1]);
          Object.assign(s, { titre: ev.titre, details: ev.details || [], state: "done", ms: ev.ms });
        }
        render();
      },
      remove() { clearInterval(tick); row.remove(); return { steps: steps.filter((s) => s.state === "done"), ms: performance.now() - t0 }; },
    };
  }
  function demarcheBlock(tr) {
    if (!tr || !tr.steps.length) return null;
    const d = document.createElement("details"); d.className = "demarche";
    d.innerHTML = `<summary>${ic("steps")}<span>Démarche · ${tr.steps.length} étapes · ${fmtS(tr.ms)}</span>${ic("arrow", "chev")}</summary>${stepsHtml(tr.steps)}`;
    return d;
  }

  function addBot(r, trace) {
    hideWelcome();
    const row = document.createElement("div"); row.className = "row bot";
    row.innerHTML = `<span class="mini"><img src="/static/img/dalila.png" alt=""></span>`;
    const d = document.createElement("div");
    d.className = "msg bot"; d.dir = r.rtl ? "rtl" : "ltr"; d.lang = r.lang === "tn" || r.lang === "dz" || r.lang === "ly" ? (r.script === "arab" ? "ar" : "fr") : r.lang;
    uiLang = ["tn", "dz", "ly"].includes(r.lang) ? (r.script === "latn" ? "tn_l" : "ar") : (UI[r.lang] ? r.lang : "fr");
    const { html, choices } = formatMessage(r.message || "");
    d.innerHTML = html;
    const dem = demarcheBlock(trace);
    if (dem) { dem.dir = "ltr"; d.prepend(dem); }
    if (choices.length) {
      const c = document.createElement("div"); c.className = "choices";
      choices.forEach((label) => {
        const b = document.createElement("button"); b.type = "button";
        b.innerHTML = `<span>${esc(label)}</span>${ic("arrow")}`; b.onclick = () => send(label); c.appendChild(b);
      });
      d.appendChild(c);
    }
    if (r.form) d.appendChild(formCard(r.form));
    if (r.source !== "guide" || r.log_id) {
      const meta = document.createElement("div"); meta.className = "meta"; meta.dir = "ltr";
      const langLabel = `${LANG_NAMES[r.lang] || r.lang}${["tn", "dz", "ly"].includes(r.lang) ? (r.script === "latn" ? " · arabizi" : " · arabe") : ""}`;
      meta.innerHTML = `<span class="badge">${ic("globe")}${esc(langLabel)}</span><span class="badge src">${ic("shield")}${esc(SOURCE_NAMES[r.source] || r.source)}</span>
        ${r.llm_used ? `<span class="badge ai">${ic("spark")}IA</span>` : ""}<span>${((r.latency_ms || 0) / 1000).toFixed(1)} s</span><span class="sp"></span>`;
      if (r.steps && r.steps.length) {
        const why = document.createElement("button"); why.className = "why-btn"; why.type = "button"; why.title = "Comment Dalila a trouvé";
        why.setAttribute("aria-expanded", "false"); why.innerHTML = ic("steps");
        why.onclick = () => { const st = d.querySelector(".steps"); const o = st.classList.toggle("open"); why.setAttribute("aria-expanded", String(o)); if (o) st.scrollIntoView({ block: "nearest", behavior: "smooth" }); };
        meta.appendChild(why);
      }
      if (r.log_id) {
        const up = document.createElement("button"); up.className = "fb"; up.title = "Réponse utile"; up.innerHTML = ic("up");
        const down = document.createElement("button"); down.className = "fb"; down.title = "Pas utile"; down.innerHTML = ic("down");
        up.onclick = () => feedback(r.log_id, 1, up, down); down.onclick = () => feedback(r.log_id, 0, down, up);
        meta.append(up, down);
      }
      d.appendChild(meta);
      if (r.steps && r.steps.length) {
        const st = document.createElement("div"); st.className = "steps"; st.dir = "ltr";
        st.innerHTML = `<b>${L("why")} · ${r.steps.length}</b><ol>${r.steps.map((s) => `<li>${esc(s)}</li>`).join("")}</ol>`;
        d.appendChild(st);
      }
    }
    row.appendChild(d); box.appendChild(row); scroll();
    d.querySelectorAll("[data-zone]").forEach((el) => { el.onclick = (e) => { e.stopPropagation(); focusZone(+el.dataset.zone); };
      el.onkeydown = (e) => e.key === "Enter" && focusZone(+el.dataset.zone); });
    d.querySelectorAll("[data-lot]").forEach((el) => { el.setAttribute("role", "button"); el.tabIndex = 0; el.title = "Voir ce lot en 3D";
      el.onclick = (e) => { e.stopPropagation(); focusLot(+el.dataset.lot); }; el.onkeydown = (e) => e.key === "Enter" && focusLot(+el.dataset.lot); });
    return d;
  }
  async function feedback(logId, v, on, off) {
    on.classList.add("on"); off.classList.remove("on");
    let commentaire = null;
    if (v === 0) commentaire = prompt("Qu'est-ce qui n'allait pas ? (facultatif)") || null;
    await fetch("/carte/chatbot/avis", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ log_id: logId, avis: v, commentaire }) });
  }
  function formCard(f) {
    const c = document.createElement("div"); c.className = "form-card"; c.dir = "ltr";
    // [clé, libellé, valeur, lecture seule, obligatoire]
    const fields = [
      ["zone", "Zone", f.zone ? `${f.zone.nom} (${f.zone.gouvernorat})` : "", true],
      ["lot", "Lot", f.lot ? `Lot ${f.lot.numero} — ${f.lot.superficie_m2} m²` : "", true],
      ["superficie_demandee_m2", "Superficie demandée (m²)", f.superficie_demandee_m2 || ""],
      ["secteur", "Secteur d'activité", f.secteur || ""],
      ["emplois_prevus", "Emplois prévus", f.emplois_prevus || ""],
      ["investissement_dt", "Investissement (DT)", f.investissement_dt || ""],
      ["raison_sociale", "Raison sociale", "", false, true],
      ["representant_legal", "Représentant légal", "", false, true],
    ];
    const uid = "ff" + Math.random().toString(36).slice(2, 7);
    c.innerHTML = `<h4>📝 Demande d'acquisition — brouillon</h4>` + fields.map(([k, l, v, ro, req]) =>
      `<label for="${uid}-${k}">${l}${req ? ' <span class="req" aria-hidden="true">*</span>' : ""}</label>` +
      `<input id="${uid}-${k}" name="${k}" value="${esc(v)}"${ro ? " readonly" : ""}${req ? ' required aria-required="true"' : ""} aria-describedby="${uid}-${k}-e">` +
      `<div class="ff-err" id="${uid}-${k}-e" role="alert"></div>`).join("") +
      `<label>Pièces à joindre</label><div style="font-size:12px">${(f.pieces_a_joindre || []).map(esc).join(" · ")}</div>
       <div class="status-line">Statut : ${esc(f.statut)} — rien n'est envoyé sans votre confirmation.</div><button type="button">Je confirme ma demande</button>`;
    const btn = c.querySelector("button"), status = c.querySelector(".status-line");
    const input = (k) => c.querySelector(`[name="${k}"]`);
    const showErrors = (errs) => {
      fields.forEach(([k]) => { const el = input(k); el.removeAttribute("aria-invalid"); el.nextElementSibling.textContent = ""; });
      Object.entries(errs).forEach(([k, m]) => { const el = input(k); if (!el) return; el.setAttribute("aria-invalid", "true"); el.nextElementSibling.textContent = m; });
      const first = Object.keys(errs).map(input).find(Boolean); if (first) first.focus();
    };
    btn.onclick = async () => {
      const champs = {}; fields.forEach(([k, , , ro]) => { if (!ro) champs[k] = input(k).value.trim(); });
      const vides = {}; fields.forEach(([k, l, , , req]) => { if (req && !champs[k]) vides[k] = `${l} : champ obligatoire.`; });
      if (Object.keys(vides).length) return showErrors(vides);
      btn.disabled = true; btn.textContent = "Vérification…";
      let r, res;
      try {
        res = await fetch("/carte/chatbot/formulaire/confirmer", { method: "POST", headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ session_id: S.session, form: f, champs, lang: S.lang }) });
        r = await res.json();
      } catch { r = null; }
      if (!res || !res.ok || !r || !r.reference) {
        btn.disabled = false; btn.textContent = "Je confirme ma demande";
        if (r && r.erreurs) return showErrors(r.erreurs);
        status.textContent = "La confirmation n'a pas pu être enregistrée. Réessayez dans un instant."; return;
      }
      showErrors({});
      c.querySelectorAll("input").forEach((el) => (el.readOnly = true));
      btn.textContent = "✓ Confirmée";
      status.innerHTML = `Statut : préparée — pas encore déposée. Référence : <b>${esc(r.reference)}</b>`;
      try { localStorage.setItem("dalila_demande_brouillon", JSON.stringify({ reference: r.reference, session_id: S.session, ts: Date.now(),
        zone_id: f.zone && f.zone.id, lot_id: f.lot && f.lot.id, champs })); } catch { /* stockage indisponible */ }
      const go = document.createElement("a"); go.className = "form-go"; go.href = "/demande"; go.target = "_blank"; go.rel = "noopener";
      go.innerHTML = `${ic("doc")}Déposer ma demande en ligne`; btn.after(go);
      addBot({ message: r.message, source: "formulaire", lang: S.lang || "fr", script: S.script, latency_ms: 0, rtl: false });
    };
    return c;
  }

  // ------------------------------------------------------------------ compte client et conversations (comme ChatGPT / Claude)
  const welcomeTpl = $("#welcome") ? $("#welcome").cloneNode(true) : null;
  function bindWelcome() {
    document.querySelectorAll("#examples button").forEach((b) => (b.onclick = () => send(b.textContent)));
    document.querySelectorAll(".w-card").forEach((b) => (b.onclick = () => send(b.dataset.q)));
  }
  const newId = () => (crypto.randomUUID ? crypto.randomUUID().replace(/-/g, "") : String(Date.now()) + Math.random().toString(16).slice(2));
  const ACC = {
    user: null, convs: [], gid: null,
    async refresh(render = true) {
      try { const r = await (await fetch("/api/compte/moi", { credentials: "same-origin" })).json(); this.user = r.user; this.convs = r.conversations || []; this.gid = r.google_client_id || null; }
      catch { this.user = null; }
      this.renderHeader(); if (render || !$("#hist").hidden) this.renderHist();
      this.renderInvite();
    },
    // bandeau « Gardez vos recherches » : visiteur non connecté, tant qu'il ne l'a pas masqué
    renderInvite() {
      const inv = $("#invite"); if (!inv) return;
      inv.hidden = !!this.user || store.get("dalila_invite_off", false);
    },
    renderHeader() {
      const box = $("#account"); $("#histBtn").hidden = !this.user;
      if (!this.user) { box.innerHTML = `<button type="button" class="login-btn" id="loginBtn" title="Se connecter" aria-label="Se connecter">${ic("user")}<span>Se connecter</span></button>`; $("#loginBtn").onclick = () => this.open(); return; }
      const nom = this.user.nom || "Mon compte", ini = (this.user.nom || "?").trim().slice(0, 1).toUpperCase();
      const p = this.user.profil && this.user.profil.project;
      box.innerHTML = `<button type="button" class="me-btn" id="meBtn" aria-haspopup="menu" aria-expanded="false"><span class="me-ava">${this.user.photo ? `<img src="${esc(this.user.photo)}" alt="" referrerpolicy="no-referrer">` : esc(ini)}</span><span class="me-n">${esc(nom)}</span></button>
        <div class="me-menu" id="meMenu" role="menu" hidden>
          <div class="me-h"><b>${esc(nom)}</b><small>${esc(this.user.email || "Compte Google")}</small>${p && p.type ? `<small>Projet mémorisé : ${esc({ usine: "usine", entrepot: "entrepôt", atelier: "atelier", bureaux: "bureaux" }[p.type] || p.type)}</small>` : ""}</div>
          <button type="button" role="menuitem" data-m="new">${ic("plus")}Nouvelle conversation</button>
          <button type="button" role="menuitem" data-m="hist">${ic("history")}Mes conversations</button>
          ${p ? `<button type="button" role="menuitem" data-m="forget">${ic("x")}Oublier mon projet</button>` : ""}
          <button type="button" role="menuitem" data-m="out">${ic("user")}Se déconnecter</button>
          <button type="button" role="menuitem" data-m="del" class="danger">${ic("trash")}Supprimer mon compte</button></div>`;
      const btn = $("#meBtn"), menu = $("#meMenu");
      btn.onclick = (e) => { e.stopPropagation(); menu.hidden = !menu.hidden; btn.setAttribute("aria-expanded", String(!menu.hidden)); };
      document.addEventListener("click", () => { menu.hidden = true; btn.setAttribute("aria-expanded", "false"); }, { once: true });
      menu.querySelectorAll("[data-m]").forEach((b) => b.onclick = async () => {
        const m = b.dataset.m; menu.hidden = true;
        if (m === "new") return this.newChat();
        if (m === "hist") return this.toggleHist(true);
        if (m === "forget") { await fetch("/api/compte/profil", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ oublier_projet: true }) }); S.projet = null; return this.refresh(); }
        if (m === "out") { await fetch("/api/compte/deconnexion", { method: "POST" }); try { google.accounts.id.disableAutoSelect(); } catch {} this.user = null; S.projet = null; this.renderHeader(); this.toggleHist(false); return this.newChat(); }
        if (m === "del" && confirm("Supprimer définitivement votre compte, vos conversations et votre projet mémorisé ?")) {
          await fetch("/api/compte/supprimer", { method: "POST" }); this.user = null; S.projet = null; this.renderHeader(); this.toggleHist(false); this.newChat(); }
      });
    },
    toggleHist(show) { const h = $("#hist"); h.hidden = show === undefined ? !h.hidden : !show; if (!h.hidden) this.renderHist(); },
    renderHist() {
      const h = $("#hist"); if (h.hidden) return;
      const day = (ts) => { const d = new Date(ts * 1000), n = new Date(); const diff = Math.floor((new Date(n.toDateString()) - new Date(d.toDateString())) / 864e5);
        return diff === 0 ? "Aujourd'hui" : diff === 1 ? "Hier" : diff < 7 ? "Cette semaine" : "Plus ancien"; };
      let last = "", items = "";
      for (const c of this.convs) { const g = day(c.updated); if (g !== last) { items += `<div class="h-g">${g}</div>`; last = g; }
        items += `<div class="h-it ${c.id === S.session ? "on" : ""}"><button type="button" class="h-open" data-c="${esc(c.id)}" dir="auto">${esc(c.titre)}</button>
          <button type="button" class="h-del" data-d="${esc(c.id)}" title="Supprimer" aria-label="Supprimer cette conversation">${ic("trash")}</button></div>`; }
      h.innerHTML = `<div class="h-top"><b>Mes conversations</b><button type="button" class="icon-btn" id="hClose" aria-label="Fermer">${ic("x")}</button></div>
        <button type="button" class="h-new" id="hNew">${ic("plus")}Nouvelle conversation</button>
        <div class="h-list">${items || `<p class="h-empty">Vos conversations apparaîtront ici.</p>`}</div>`;
      $("#hClose").onclick = () => this.toggleHist(false);
      $("#hNew").onclick = () => { this.toggleHist(false); this.newChat(); };
      h.querySelectorAll("[data-c]").forEach((b) => b.onclick = () => { this.toggleHist(false); this.load(b.dataset.c); });
      h.querySelectorAll("[data-d]").forEach((b) => b.onclick = async () => {
        if (!confirm("Supprimer cette conversation ?")) return;
        await fetch(`/api/compte/conversations/${b.dataset.d}/supprimer`, { method: "POST" });
        if (b.dataset.d === S.session) this.newChat(); this.refresh();
      });
    },
    clearBox() {
      box.innerHTML = ""; if (welcomeTpl) { box.appendChild(welcomeTpl.cloneNode(true)); bindWelcome(); }
    },
    newChat() {
      stopSpeaking(); S.session = newId(); store.set("dalila_session", S.session);
      if (!this.user) S.projet = null;
      this.clearBox(); highlight([], null); this.renderHist();
    },
    async load(id) {
      const r = await (await fetch(`/api/compte/conversations/${id}`)).json();
      if (!r.messages) return;
      S.session = id; store.set("dalila_session", id); box.innerHTML = "";
      for (const m of r.messages) {
        if (m.role === "user") addUser(m.content);
        else if (m.payload) { addBot(m.payload); if (m.payload.projet) S.projet = m.payload.projet; }
      }
      scroll();
    },
    suggest() {
      const row = document.createElement("div"); row.className = "row bot";
      row.innerHTML = `<span class="mini"><img src="/static/img/dalila.png" alt=""></span><div class="acc-card">
        <div class="acc-t">${ic("user")}Je garde votre projet en mémoire ?</div>
        <p>Connectez-vous avec votre compte Google : je me souviendrai de votre prénom et de votre projet, et vous retrouverez vos conversations.</p>
        <div class="acc-a"><button type="button" class="acc-yes">Continuer avec Google</button><button type="button" class="acc-no">Plus tard</button></div></div>`;
      box.appendChild(row); scroll();
      row.querySelector(".acc-yes").onclick = () => this.open();
      row.querySelector(".acc-no").onclick = () => row.remove();
    },
    // ---- fenêtre de connexion : uniquement « Continuer avec Google » (OpenID Connect)
    open() {
      $("#authTitle").textContent = "Se connecter"; $("#authSub").textContent = "Retrouvez vos conversations et votre projet.";
      this.err(""); const d = $("#authDlg"); if (!d.open) d.showModal();
      const b = $("#authBody");
      if (!this.gid) {
        b.innerHTML = `<div class="auth-demo"><b>Connexion Google pas encore configurée.</b> L'administrateur doit renseigner
          l'identifiant client Google (<code>auth.google_client_id</code> dans config.yaml).</div>`;
        return;
      }
      b.innerHTML = `<div class="g-wrap" id="gBtn"><div class="g-load">Chargement du bouton Google…</div></div>
        <ul class="auth-points"><li>Aucun mot de passe à créer : Google vérifie votre identité.</li>
        <li>Dalila reçoit seulement votre prénom et votre adresse e-mail.</li>
        <li>Vous pouvez supprimer votre compte et vos conversations à tout moment.</li></ul>`;
      this.loadGoogle().then(() => {
        google.accounts.id.initialize({ client_id: this.gid, callback: (resp) => this.google(resp.credential),
          ux_mode: "popup", auto_select: false, cancel_on_tap_outside: true, context: "signin" });
        $("#gBtn").innerHTML = "";
        google.accounts.id.renderButton($("#gBtn"), { type: "standard", theme: "filled_blue", size: "large", shape: "pill",
          text: "continue_with", logo_alignment: "left", width: Math.min(320, $("#gBtn").clientWidth || 320),
          // bouton dans la langue de la conversation (dialectes → arabe)
          locale: ["tn", "dz", "ly", "ar"].includes(S.lang) ? "ar" : (["fr", "en", "de", "tr"].includes(S.lang) ? S.lang : "fr") });
      }).catch(() => this.err("Le service de connexion Google est injoignable. Vérifiez la connexion Internet."));
    },
    loadGoogle() {
      if (window.google && google.accounts && google.accounts.id) return Promise.resolve();
      if (this._gsi) return this._gsi;
      this._gsi = new Promise((ok, ko) => {
        const sc = document.createElement("script"); sc.src = "https://accounts.google.com/gsi/client"; sc.async = true;
        sc.onload = () => ok(); sc.onerror = () => { this._gsi = null; ko(new Error("gsi")); }; document.head.appendChild(sc);
      });
      return this._gsi;
    },
    async google(credential) {
      this.err("");
      try {
        const r = await fetch("/api/compte/google", { method: "POST", headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ credential }), credentials: "same-origin" });
        const j = await r.json().catch(() => ({}));
        if (!r.ok) throw new Error(j.error || "Connexion impossible, réessayez.");
        this.done(j.user, j.nouveau);
      } catch (x) { this.err(x.message); }
    },
    err(msg) { $("#authErr").textContent = msg || ""; },
    async done(user, nouveau) {
      $("#authDlg").close(); this.user = user;
      await this.refresh();
      const nom = user.nom ? " " + user.nom : "";
      addBot({ message: nouveau ? `Bienvenue${nom} ! Vous êtes connecté avec Google : je garde votre projet et vos conversations.` : `Ravie de vous revoir${nom} !`, source: "guide", lang: "fr", latency_ms: 0 });
      if (user.profil && user.profil.project && user.profil.project.type) S.projet = { type: user.profil.project.type };
    },
  };
  $("#authClose").onclick = () => $("#authDlg").close();
  if ($("#inviteGo")) $("#inviteGo").onclick = () => ACC.open();
  if ($("#inviteX")) $("#inviteX").onclick = () => { store.set("dalila_invite_off", true); $("#invite").hidden = true; };
  $("#newChat").onclick = () => ACC.newChat();
  $("#histBtn").onclick = () => ACC.toggleHist();
  // « Se connecter » depuis la page d'accueil : /carte?connexion=1 ouvre directement la fenêtre de connexion
  ACC.refresh(false).then(() => { if (/[?&]connexion=1/.test(location.search) && !ACC.user) ACC.open(); });

  // ------------------------------------------------------------------ envoi
  async function send(text, voice = false, voiceLang = null) {
    text = (text || "").trim();
    if (!text) return;
    // Une question arrivée pendant que Dalila réfléchit attend son tour (jamais perdue)
    for (let i = 0; S.busy && i < 400; i++) await new Promise((ok) => setTimeout(ok, 100));
    S.busy = true;
    hideWelcome();
    addUser(text, voice);
    const t = addTrace();
    const sel = $("#langSel").value;
    try {
      const body = JSON.stringify({ message: text, session_id: S.session, lang: sel !== "auto" ? sel : S.lang, voice: S.tts, voice_lang: voiceLang,
        contexte: { page: "carte", zone_id: S.zone } });
      // Réponse en flux : chaque étape du graphe arrive dès qu'elle est faite ; repli sur l'appel classique si le flux échoue
      let r = null;
      try {
        const res = await fetch("/carte/chatbot/flux", { method: "POST", headers: { "Content-Type": "application/json" }, body });
        if (!res.ok || !res.body) throw new Error("flux indisponible");
        const reader = res.body.getReader(), dec = new TextDecoder();
        let buf = "";
        for (;;) {
          const { value, done } = await reader.read();
          if (done) break;
          buf += dec.decode(value, { stream: true });
          let nl;
          while ((nl = buf.indexOf("\n")) >= 0) {
            const line = buf.slice(0, nl).trim(); buf = buf.slice(nl + 1);
            if (!line) continue;
            const ev = JSON.parse(line);
            if (ev.type === "resultat") r = ev.data;
            else if (ev.type === "erreur") throw new Error("flux interrompu");
            else t.event(ev);
          }
        }
        if (!r) throw new Error("flux incomplet");
      } catch (err) {
        r = await (await fetch("/carte/chatbot", { method: "POST", headers: { "Content-Type": "application/json" }, body })).json();
      }
      const tr = t.remove();
      if (r.session_id && r.session_id !== S.session) { S.session = r.session_id; store.set("dalila_session", S.session); }
      if (r.projet) S.projet = r.projet;
      S.lang = r.lang || S.lang; S.script = r.script || S.script; store.set("dalila_lang", S.lang);
      document.documentElement.lang = S.lang === "tn" || S.lang === "dz" || S.lang === "ly" ? "ar" : S.lang;
      addBot(r, tr);
      markSuggested(r.message);
      if (r.proposer_compte && !ACC.user) ACC.suggest();
      if (ACC.user) ACC.refresh(false);
      if (r.zones && r.zones.length) highlight(r.zones, r.action && r.action.open_zone);
      S.busy = false;   // la lecture vocale ne bloque jamais la question suivante
      if (S.tts && r.speech_text) {
        const before = ++S.turn;
        await speak(r.speech_text, r.lang, r.tts_locale, r.voice_notice);
        // conversation continue : on relance le micro seulement si personne n'a parlé entre-temps
        if (S.continuous && before === S.turn && !rec) startMic();
      }
    } catch (e) {
      t.remove();
      addBot({ message: "Connexion momentanément indisponible. Contact AFI : +216 71 124 260 — www.afi.nat.tn", source: "secours", lang: "fr", latency_ms: 0 });
    } finally { S.busy = false; }
  }
  $("#composer").onsubmit = (e) => { e.preventDefault(); const v = $("#input").value; $("#input").value = ""; send(v); };
  document.querySelectorAll("#examples button").forEach((b) => (b.onclick = () => send(b.textContent)));
  document.querySelectorAll(".w-card").forEach((b) => (b.onclick = () => send(b.dataset.q)));

  // ------------------------------------------------------------------ lecture vocale (BF8, BF9)
  let currentAudio = null;
  async function speak(text, lang, locale, notice) {
    stopSpeaking();
    const myTurn = ++S.speakId;
    try {
      if (S.voiceCfg.tts === "azure") {
        // Phrase par phrase : toutes les synthèses partent en même temps, la première phrase
        // est jouée dès qu'elle est prête (la voix démarre vite même pour une longue réponse).
        const parts = text.split("\n").map((x) => x.trim()).filter(Boolean);
        const pending = parts.map((p) => fetch("/api/voix/tts", { method: "POST", headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ text: p, lang }) }).then((r) => (r.status === 200 ? r.blob() : null)).catch(() => null));
        let played = 0;
        setStatus("🔊 Dalila prépare sa voix…", false);
        for (const pr of pending) {
          const blob = await pr;
          if (myTurn !== S.speakId) return;            // coupé (micro, 🔇 ou nouvelle réponse)
          if (!blob) continue;
          if (!played) setStatus("🔊 Dalila vous parle…", false);
          const url = URL.createObjectURL(blob);
          const audio = new Audio(url);
          currentAudio = audio;
          await new Promise((ok) => { speakDone = ok; audio.onended = ok; audio.onerror = ok; audio.play().catch(ok); });
          speakDone = null; URL.revokeObjectURL(url); played++;
          if (myTurn !== S.speakId) return;
        }
        setStatus("Conseillère de l'AFI · 8 langues · voix");
        if (played) return;
      }
    } catch { /* bascule sur la voix du navigateur */ }
    if (!("speechSynthesis" in window)) return;
    const voices = speechSynthesis.getVoices();
    let v = voices.find((x) => x.lang === locale) || voices.find((x) => x.lang.startsWith(locale.split("-")[0] + "-" + locale.split("-")[1]));
    if (!v && locale.startsWith("ar")) {
      v = voices.find((x) => x.lang.startsWith("ar"));
      if (notice && v) setStatus(notice, false);
    }
    const u = new SpeechSynthesisUtterance(text);
    if (v) { u.voice = v; u.lang = v.lang; } else u.lang = locale;
    await new Promise((ok) => { speakDone = ok; u.onend = ok; u.onerror = ok; speechSynthesis.speak(u); });
    speakDone = null;
  }
  let speakDone = null;   // libère toute lecture en attente quand on coupe la voix
  function stopSpeaking() {
    S.speakId = (S.speakId || 0) + 1;   // annule les phrases encore en préparation
    if (currentAudio) { currentAudio.pause(); currentAudio = null; }
    if ("speechSynthesis" in window) speechSynthesis.cancel();
    if (speakDone) { const d = speakDone; speakDone = null; d(); }
  }
  function setToggle(btn, on) { btn.setAttribute("aria-pressed", String(!!on)); }   // icônes SVG basculées en CSS
  $("#ttsBtn").onclick = () => { S.tts = !S.tts; store.set("dalila_tts", S.tts); setToggle($("#ttsBtn"), S.tts, "🔊", "🔇"); if (!S.tts) stopSpeaking(); };
  $("#contBtn").onclick = () => {
    S.continuous = !S.continuous; setToggle($("#contBtn"), S.continuous);
    if (S.continuous && !S.tts) $("#ttsBtn").click();
    setStatus(S.continuous ? "Conversation vocale continue : parlez après chaque réponse" : "Conseillère de l'AFI · 8 langues · voix");
    if (S.continuous) startMic();
  };
  setToggle($("#ttsBtn"), S.tts, "🔊", "🔇");

  // ------------------------------------------------------------------ micro (BF7, BF13, BNF8)
  function setStatus(txt, listening) { const s = $("#status"); s.textContent = txt; s.classList.toggle("listening", !!listening); }
  function micLang() { const sel = $("#langSel").value; return sel !== "auto" ? sel : (S.lang || "tn"); }

  async function ensureConsent() {
    if (S.consent) return true;
    const dlg = $("#consent");
    return new Promise((ok) => {
      $("#consentYes").onclick = () => { S.consent = true; store.set("dalila_consent", true); dlg.close(); ok(true); };
      $("#consentNo").onclick = () => { dlg.close(); ok(false); };
      dlg.showModal();
    });
  }
  // ---- barre d'enregistrement façon Messenger : ondes en temps réel, minuteur, annuler ou envoyer
  const recUI = (() => {
    const field = $("#composer .field"), cv = $("#recWave"), tm = $("#recTime");
    let raf = 0, levels = [], t0 = 0, lastPush = 0, ref = 0.04, analyser = null, buf = null, srcNode = null, ownCtx = null, ownStream = null;
    let handlers = {};
    const fmtT = (s) => `${Math.floor(s / 60)}:${String(Math.floor(s % 60)).padStart(2, "0")}`;
    function draw(now) {
      raf = requestAnimationFrame(draw);
      tm.textContent = fmtT((now - t0) / 1000);
      if (analyser && now - lastPush > 60) {            // un niveau toutes les 60 ms ≈ défilement de Messenger
        analyser.getFloatTimeDomainData(buf);
        let peak = 0; for (let i = 0; i < buf.length; i++) peak = Math.max(peak, Math.abs(buf[i]));
        // gain automatique : la voix la plus forte récente remplit la hauteur, qu'on parle fort ou doucement
        ref = Math.max(peak, ref * 0.992, 0.04);
        levels.push(Math.min(1, Math.pow(peak / ref, 0.8))); lastPush = now;
        if (levels.length > 1200) levels.shift();
      }
      const dpr = window.devicePixelRatio || 1, w = cv.clientWidth, h = cv.clientHeight;
      if (!w || !h) return;
      if (cv.width !== Math.round(w * dpr) || cv.height !== Math.round(h * dpr)) { cv.width = Math.round(w * dpr); cv.height = Math.round(h * dpr); }
      const g = cv.getContext("2d"); g.setTransform(dpr, 0, 0, dpr, 0, 0); g.clearRect(0, 0, w, h);
      const bw = 3, gap = 2.5, n = Math.max(1, Math.floor(w / (bw + gap))), vis = levels.slice(-n), off = n - vis.length;
      g.fillStyle = "#fff";
      for (let i = 0; i < n; i++) {                     // les plus récentes arrivent à droite
        const v = i >= off ? vis[i - off] : null;
        const bh = v == null ? 3 : Math.max(3, v * (h - 2));
        g.globalAlpha = v == null ? 0.35 : 0.95;
        const x = i * (bw + gap), y = (h - bh) / 2;
        if (g.roundRect) { g.beginPath(); g.roundRect(x, y, bw, bh, 1.5); g.fill(); } else g.fillRect(x, y, bw, bh);
      }
    }
    return {
      // ctx + stream : ceux de l'enregistrement ; sans eux (reconnaissance du navigateur), on ouvre un flux pour l'affichage
      async start({ ctx, stream, onSend, onCancel }) {
        handlers = { onSend, onCancel }; levels = []; lastPush = 0; ref = 0.04; t0 = performance.now();
        try {
          if (!ctx || !stream) { ownStream = await navigator.mediaDevices.getUserMedia({ audio: true }); ownCtx = new (window.AudioContext || window.webkitAudioContext)(); }
          const c = ctx || ownCtx; analyser = c.createAnalyser(); analyser.fftSize = 1024; buf = new Float32Array(analyser.fftSize);
          srcNode = c.createMediaStreamSource(stream || ownStream); srcNode.connect(analyser);
        } catch { analyser = null; }
        field.classList.add("recording"); field.classList.remove("rb-wait"); $("#recBar").hidden = false;
        cancelAnimationFrame(raf); raf = requestAnimationFrame(draw);
      },
      busy() { field.classList.add("rb-wait"); cancelAnimationFrame(raf); },
      // → { dur, peaks } : durée et silhouette de l'onde, pour la bulle « message vocal »
      stop() {
        cancelAnimationFrame(raf);
        try { srcNode && srcNode.disconnect(); } catch {}
        if (ownStream) ownStream.getTracks().forEach((t) => t.stop());
        if (ownCtx) ownCtx.close();
        ownStream = ownCtx = srcNode = analyser = null; handlers = {};
        const dur = (performance.now() - t0) / 1000, k = 32, peaks = [];
        for (let i = 0; i < k; i++) { const a = levels.slice(Math.floor(i * levels.length / k), Math.floor((i + 1) * levels.length / k)); peaks.push(a.length ? a.reduce((s, x) => s + x, 0) / a.length : 0.08); }
        const top = Math.max(0.05, ...peaks);
        for (let i = 0; i < k; i++) peaks[i] = Math.max(0.06, peaks[i] / top);   // silhouette relative, comme la bulle Messenger
        return { dur, peaks };
      },
      hide() { field.classList.remove("recording", "rb-wait"); $("#recBar").hidden = true; },
      send() { handlers.onSend && handlers.onSend(); },
      cancel() { handlers.onCancel && handlers.onCancel(); },
      get active() { return !!handlers.onSend; },
      fmtT,
    };
  })();
  $("#recSend").onclick = () => recUI.send();
  $("#recCancel").onclick = () => recUI.cancel();
  document.addEventListener("keydown", (e) => { if (recUI.active && e.key === "Escape") recUI.cancel(); });

  let rec = null;
  async function startMic() {
    if (rec) return stopMic();
    if (!(await ensureConsent())) return;
    stopSpeaking();
    if (S.voiceCfg.stt === "azure" && navigator.mediaDevices) return recordWav();
    return browserRecognition();
  }
  function stopMic() { if (rec && rec.stop) rec.stop(); }

  function browserRecognition() {
    const SR = window.SpeechRecognition || window.webkitSpeechRecognition;
    if (!SR) { setStatus("Micro non pris en charge par ce navigateur : écrivez votre question."); return; }
    const r = new SR(); r.lang = LOCALES[micLang()] || "fr-FR"; r.interimResults = true; r.maxAlternatives = 1;
    let final = "", cancelled = false; const t0 = performance.now();
    r.continuous = !S.continuous;            // mode manuel : on écoute jusqu'au second clic
    r.onresult = (e) => { final = Array.from(e.results).map((x) => x[0].transcript).join(" "); };
    r.onend = () => {
      rec = null; $("#micBtn").classList.remove("rec"); setStatus("Conseillère de l'AFI · 8 langues · voix");
      const meta = recUI.stop(); recUI.hide();
      if (!cancelled && final.trim()) { recordLatency(performance.now() - t0); send(final, meta); }
    };
    r.onerror = () => setStatus("Je n'ai pas bien entendu. Réessayez ou écrivez.");
    rec = { stop: () => r.stop() };
    r.start(); $("#micBtn").classList.add("rec"); setStatus(`Je vous écoute (${LOCALES[micLang()]})… cliquez sur envoyer quand vous avez fini`, true);
    recUI.start({ onSend: () => r.stop(), onCancel: () => { cancelled = true; r.abort(); } });
  }

  async function recordWav() {
    let stream;
    try { stream = await navigator.mediaDevices.getUserMedia({ audio: { channelCount: 1, echoCancellation: true, noiseSuppression: true } }); }
    catch { setStatus("Accès au micro refusé (HTTPS requis)."); return; }
    const ctx = new (window.AudioContext || window.webkitAudioContext)();
    const src = ctx.createMediaStreamSource(stream);
    const proc = ctx.createScriptProcessor(4096, 1, 1);
    const chunks = []; let speaking = false, silenceMs = 0; const started = performance.now(); let stopped = false;
    // Mode manuel (comme Messenger) : l'enregistrement continue jusqu'au second clic, 60 s au plus.
    // Conversation continue (mains libres) : arrêt automatique après une pause de 1,2 s.
    const MAX_MS = S.continuous ? 15000 : 60000;
    proc.onaudioprocess = (e) => {
      const d = e.inputBuffer.getChannelData(0); chunks.push(new Float32Array(d));
      let rms = 0; for (let i = 0; i < d.length; i++) rms += d[i] * d[i]; rms = Math.sqrt(rms / d.length);
      const ms = (d.length / ctx.sampleRate) * 1000;
      if (rms > 0.008) { speaking = true; silenceMs = 0; } else if (speaking) silenceMs += ms;
      if ((S.continuous && speaking && silenceMs > 1200) || performance.now() - started > MAX_MS) finish();
    };
    src.connect(proc); proc.connect(ctx.destination);
    $("#micBtn").classList.add("rec");
    setStatus(S.continuous ? `Je vous écoute (${LOCALES[micLang()]})… parlez puis faites une pause` : `Je vous écoute (${LOCALES[micLang()]})… cliquez sur envoyer quand vous avez fini`, true);
    const release = () => { proc.disconnect(); src.disconnect(); stream.getTracks().forEach((t) => t.stop()); };
    function cancel() {
      if (stopped) return; stopped = true; rec = null;
      release(); recUI.stop(); recUI.hide(); ctx.close();
      $("#micBtn").classList.remove("rec"); setStatus("Conseillère de l'AFI · 8 langues · voix");
    }
    recUI.start({ ctx, stream, onSend: () => finish(), onCancel: cancel });
    async function finish() {
      if (stopped) return; stopped = true; rec = null;
      release();
      const meta = recUI.stop(); recUI.busy();
      $("#micBtn").classList.remove("rec"); setStatus("Transcription…");
      const wav = encodeWav(downsample(concat(chunks), ctx.sampleRate, 16000), 16000); ctx.close();
      if (!speaking) { recUI.hide(); voiceProblem("🎤 Je n'ai rien entendu (micro trop faible ou coupé). Réessayez en parlant un peu plus fort.\nما سمعت شي، عاود احكي شوية أقوى."); return; }
      const fd = new FormData(); fd.append("audio", new Blob([wav], { type: "audio/wav" }), "q.wav");
      fd.append("lang", $("#langSel").value);   // « auto » = détection de la langue parlée
      fd.append("last", S.lang || "");
      const tEnd = performance.now();
      try {
        const r = await (await fetch("/api/voix/stt", { method: "POST", body: fd })).json();
        recordLatency(performance.now() - tEnd);
        recUI.hide();
        setStatus("Conseillère de l'AFI · 8 langues · voix");
        if (r.text) send(r.text, meta, r.lang);
        else if (r.provider === "browser") { S.voiceCfg.stt = "browser"; browserRecognition(); }
        else voiceProblem(r.status === "silence"
          ? "🎤 Je n'ai rien entendu. Vérifiez le micro (et qu'il n'est pas coupé), puis parlez juste après le bip rouge.\nما سمعت شي، ثبّت في الميكرو وعاود."
          : "🎤 Je n'ai pas compris la phrase. Parlez un peu plus près du micro, ou choisissez votre langue dans la liste en haut.\nما فهمتش، عاود ولا اختار اللغة من الفوق.");
      } catch { recUI.hide(); voiceProblem("🎤 Reconnaissance vocale indisponible pour le moment : écrivez votre question."); }
    }
    rec = { stop: finish };
  }
  function concat(chs) { const n = chs.reduce((a, c) => a + c.length, 0); const o = new Float32Array(n); let p = 0; chs.forEach((c) => { o.set(c, p); p += c.length; }); return o; }
  function downsample(buf, from, to) {
    if (from === to) return buf;
    const r = from / to, n = Math.floor(buf.length / r), o = new Float32Array(n);
    for (let i = 0; i < n; i++) { const s = Math.floor(i * r), e = Math.min(buf.length, Math.floor((i + 1) * r)); let a = 0; for (let j = s; j < e; j++) a += buf[j]; o[i] = a / Math.max(1, e - s); }
    return o;
  }
  function encodeWav(samples, rate) {
    const b = new ArrayBuffer(44 + samples.length * 2), v = new DataView(b);
    const w = (o, s) => { for (let i = 0; i < s.length; i++) v.setUint8(o + i, s.charCodeAt(i)); };
    w(0, "RIFF"); v.setUint32(4, 36 + samples.length * 2, true); w(8, "WAVE"); w(12, "fmt "); v.setUint32(16, 16, true); v.setUint16(20, 1, true);
    v.setUint16(22, 1, true); v.setUint32(24, rate, true); v.setUint32(28, rate * 2, true); v.setUint16(32, 2, true); v.setUint16(34, 16, true);
    w(36, "data"); v.setUint32(40, samples.length * 2, true);
    for (let i = 0; i < samples.length; i++) { const s = Math.max(-1, Math.min(1, samples[i])); v.setInt16(44 + i * 2, s < 0 ? s * 0x8000 : s * 0x7fff, true); }
    return b;
  }
  function voiceProblem(text) {
    setStatus("Conseillère de l'AFI · 8 langues · voix");
    addBot({ message: text, source: "guide", lang: "fr", script: "latn", latency_ms: 0, rtl: false });
  }
  function recordLatency(ms) { const l = store.get("dalila_stt_ms", []); l.push(Math.round(ms)); store.set("dalila_stt_ms", l.slice(-50)); }
  $("#micBtn").onclick = startMic;

  // ------------------------------------------------------------------ mobile
  $("#fab").onclick = () => $("#chat").classList.add("open");
  $("#closeChat").onclick = () => $("#chat").classList.remove("open");

  // ------------------------------------------------------------------ démarrage
  (async () => {
    const deep = new URLSearchParams(location.search).get("lot");
    loadZones().then(() => { if (deep) focusLot(+deep); }).catch(() => {});
    try { S.voiceCfg = await (await fetch("/api/voix/config")).json(); } catch { /* voix du navigateur */ }
    if ("speechSynthesis" in window) speechSynthesis.getVoices();
    // L'écran d'accueil (index.html) remplace le message de bienvenue : cartes de démarrage + exemples
    // Les boutons d'accueil passent par l'agent (qui connaît ces libellés)
  })();
})();
