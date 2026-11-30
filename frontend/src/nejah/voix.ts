// Voix de Nejah : mêmes services que Dalila (serveur Azure via /api/voix/stt et /api/voix/tts),
// avec repli sur la reconnaissance / synthèse du navigateur si le serveur n'a pas de service vocal.
import { LANGUES, type Langue } from "./i18n";

export type Enregistrement = { arreter: () => void; annuler: () => void };

// Les 8 langues de Dalila, pour le micro (« Auto » = détection) et pour la voix de lecture.
export const LANGUES_MICRO: { code: string; libelle: string }[] = [
  { code: "auto", libelle: "Auto" }, { code: "tn", libelle: "Tounsi" }, { code: "fr", libelle: "Français" },
  { code: "en", libelle: "English" }, { code: "ar", libelle: "العربية" }, { code: "dz", libelle: "Dziri" },
  { code: "ly", libelle: "Libi" }, { code: "de", libelle: "Deutsch" }, { code: "tr", libelle: "Türkçe" },
];
export const LOCALES: Record<string, string> = { tn: "ar-TN", fr: "fr-FR", en: "en-US", ar: "ar-SA", dz: "ar-DZ", ly: "ar-LY", de: "de-DE", tr: "tr-TR" };

// Message vocal (comme Dalila) : durée et silhouette de l'onde ; l'audio lui-même n'est jamais conservé (BNF8).
export type Clip = { duree: number; pics: number[] };

type Rappels = {
  onTexte: (texte: string, clip?: Clip) => void;
  onEtat: (etat: "ecoute" | "transcription" | "fini", message?: string) => void;
  onNiveau?: (niveau: number) => void;        // 0..1, ≈ toutes les 85 ms : onde en direct de la barre d'enregistrement
};

export type OptionsDictee = { micro?: string; derniere?: string | null; continu?: boolean };

// silhouette relative en 32 barres (comme la bulle « message vocal » de Dalila)
function silhouette(niveaux: number[]): number[] {
  const k = 32, pics: number[] = [];
  for (let i = 0; i < k; i++) {
    const a = niveaux.slice(Math.floor((i * niveaux.length) / k), Math.floor(((i + 1) * niveaux.length) / k));
    pics.push(a.length ? a.reduce((x, y) => x + y, 0) / a.length : 0.08);
  }
  const haut = Math.max(0.05, ...pics);
  return pics.map((x) => Math.max(0.06, x / haut));
}

const MESSAGES: Record<Langue, Record<string, string>> = {
  fr: {
    refus: "Accès au micro refusé : autorisez le micro pour ce site (icône à gauche de l'adresse), puis réessayez.",
    absent: "Aucun micro détecté sur cet appareil.",
    silence: "Je n'ai rien entendu : vérifiez que le micro n'est pas coupé et parlez un peu plus fort.",
    incompris: "Je n'ai pas compris la phrase : parlez plus près du micro ou écrivez votre question.",
    indispo: "Reconnaissance vocale indisponible pour le moment : écrivez votre question.",
    navigateur: "La dictée vocale n'est pas prise en charge par ce navigateur : utilisez Chrome ou Edge, ou écrivez votre question.",
  },
  ar: {
    refus: "تم رفض الوصول إلى الميكروفون: اسمح به لهذا الموقع ثم أعد المحاولة.",
    absent: "لم يتم العثور على ميكروفون.",
    silence: "لم أسمع شيئا: تأكد من الميكروفون وتكلم بصوت أعلى.",
    incompris: "لم أفهم الجملة: اقترب من الميكروفون أو اكتب سؤالك.",
    indispo: "التعرف على الصوت غير متوفر حاليا: اكتب سؤالك.",
    navigateur: "هذا المتصفح لا يدعم الإملاء الصوتي: استعمل Chrome أو Edge أو اكتب سؤالك.",
  },
  en: {
    refus: "Microphone access denied: allow the microphone for this site, then try again.",
    absent: "No microphone found on this device.",
    silence: "I heard nothing: check that the microphone is not muted and speak a little louder.",
    incompris: "I did not understand: speak closer to the microphone or type your question.",
    indispo: "Speech recognition is unavailable right now: please type your question.",
    navigateur: "Voice dictation is not supported by this browser: use Chrome or Edge, or type your question.",
  },
};
export const messageVoix = (lang: Langue, cle: string) => MESSAGES[lang][cle] ?? MESSAGES.fr[cle];

// ------------------------------------------------------------------ dictée (voix → texte)
// micro : langue choisie (« auto » = le serveur essaie la dernière langue, le tunisien et le français, comme Dalila)
// continu : conversation vocale (BF13) : arrêt automatique après une pause de 1,2 s (15 s au plus), comme Dalila.
export async function demarrerDictee(lang: Langue, r: Rappels, opts: OptionsDictee = {}): Promise<Enregistrement | null> {
  const micro = opts.micro || "auto", derniere = opts.derniere, continu = !!opts.continu;
  if (!navigators()) return reconnaissanceNavigateur(lang, r, micro !== "auto" ? micro : derniere);
  let flux: MediaStream;
  try {
    flux = await navigator.mediaDevices.getUserMedia({ audio: { channelCount: 1, echoCancellation: true, noiseSuppression: true } });
  } catch (e) {
    const nom = (e as DOMException)?.name;
    r.onEtat("fini", messageVoix(lang, nom === "NotFoundError" ? "absent" : "refus"));
    return null;
  }
  const Ctx = window.AudioContext || (window as any).webkitAudioContext;
  const ctx: AudioContext = new Ctx();
  const source = ctx.createMediaStreamSource(flux);
  const proc = ctx.createScriptProcessor(4096, 1, 1);
  const morceaux: Float32Array[] = [];
  const niveaux: number[] = [];
  let parle = false, fini = false, silenceMs = 0, ref = 0.04;
  const debut = performance.now();
  const MAX_MS = continu ? 15000 : 60000;            // 60 s au plus (limite du serveur)
  proc.onaudioprocess = (e) => {
    const d = e.inputBuffer.getChannelData(0);
    morceaux.push(new Float32Array(d));
    let rms = 0, pic = 0;
    for (let i = 0; i < d.length; i++) { rms += d[i] * d[i]; pic = Math.max(pic, Math.abs(d[i])); }
    rms = Math.sqrt(rms / d.length);
    // gain automatique (comme Dalila) : la voix la plus forte récente remplit la hauteur de l'onde
    ref = Math.max(pic, ref * 0.992, 0.04);
    const niveau = Math.min(1, Math.pow(pic / ref, 0.8));
    niveaux.push(niveau);
    r.onNiveau?.(niveau);
    const ms = (d.length / ctx.sampleRate) * 1000;
    if (rms > 0.008) { parle = true; silenceMs = 0; } else if (parle) silenceMs += ms;
    if ((continu && parle && silenceMs > 1200) || performance.now() - debut > MAX_MS) arreter();
  };
  source.connect(proc);
  proc.connect(ctx.destination);
  r.onEtat("ecoute");

  const liberer = () => {
    proc.disconnect(); source.disconnect();
    flux.getTracks().forEach((t) => t.stop());
  };
  function annuler() {
    if (fini) return;
    fini = true; liberer(); ctx.close();
    r.onEtat("fini");
  }
  async function arreter() {
    if (fini) return;
    fini = true; liberer();
    const wav = encoderWav(reechantillonner(concat(morceaux), ctx.sampleRate, 16000), 16000);
    const clip: Clip = { duree: (performance.now() - debut) / 1000, pics: silhouette(niveaux) };
    ctx.close();
    if (!parle) return r.onEtat("fini", messageVoix(lang, "silence"));
    r.onEtat("transcription");
    const fd = new FormData();
    fd.append("audio", new Blob([wav], { type: "audio/wav" }), "nejah.wav");
    fd.append("lang", micro);                         // « auto » : détection, comme le micro de Dalila
    fd.append("last", derniere || (lang === "fr" ? "" : lang));
    try {
      const rep = await fetch("/api/voix/stt", { method: "POST", body: fd });
      const res = await rep.json();
      if (res.text) { r.onTexte(res.text, clip); r.onEtat("fini"); }
      else if (res.provider === "browser") { r.onEtat("fini"); reconnaissanceNavigateur(lang, r); }
      else r.onEtat("fini", messageVoix(lang, res.status === "silence" ? "silence" : rep.ok ? "incompris" : "indispo"));
    } catch {
      r.onEtat("fini", messageVoix(lang, "indispo"));
    }
  }
  return { arreter, annuler };
}

const navigators = () => !!navigator.mediaDevices?.getUserMedia && !!(window.AudioContext || (window as any).webkitAudioContext);

function reconnaissanceNavigateur(lang: Langue, r: Rappels, langueMicro?: string | null): Enregistrement | null {
  const SR = (window as any).SpeechRecognition || (window as any).webkitSpeechRecognition;
  if (!SR) { r.onEtat("fini", messageVoix(lang, "navigateur")); return null; }
  const reco = new SR();
  reco.lang = (langueMicro && LOCALES[langueMicro]) || LANGUES.find((l) => l.code === lang)!.voix;
  reco.interimResults = true;
  reco.continuous = true;
  let erreur = "";
  reco.onresult = (e: any) => r.onTexte(Array.from(e.results).map((x: any) => x[0].transcript).join(""));
  reco.onerror = (e: any) => { erreur = e.error === "not-allowed" ? "refus" : e.error === "no-speech" ? "silence" : "navigateur"; };
  reco.onend = () => r.onEtat("fini", erreur ? messageVoix(lang, erreur) : undefined);
  reco.start();
  r.onEtat("ecoute");
  return { arreter: () => reco.stop(), annuler: () => reco.abort() };
}

function concat(l: Float32Array[]) {
  const o = new Float32Array(l.reduce((a, c) => a + c.length, 0));
  let p = 0;
  for (const c of l) { o.set(c, p); p += c.length; }
  return o;
}
function reechantillonner(buf: Float32Array, de: number, vers: number) {
  if (de === vers) return buf;
  const k = de / vers, n = Math.floor(buf.length / k), o = new Float32Array(n);
  for (let i = 0; i < n; i++) {
    const s = Math.floor(i * k), e = Math.min(buf.length, Math.floor((i + 1) * k));
    let a = 0;
    for (let j = s; j < e; j++) a += buf[j];
    o[i] = a / Math.max(1, e - s);
  }
  return o;
}
function encoderWav(ech: Float32Array, freq: number) {
  const b = new ArrayBuffer(44 + ech.length * 2), v = new DataView(b);
  const w = (o: number, s: string) => { for (let i = 0; i < s.length; i++) v.setUint8(o + i, s.charCodeAt(i)); };
  w(0, "RIFF"); v.setUint32(4, 36 + ech.length * 2, true); w(8, "WAVE"); w(12, "fmt ");
  v.setUint32(16, 16, true); v.setUint16(20, 1, true); v.setUint16(22, 1, true); v.setUint32(24, freq, true);
  v.setUint32(28, freq * 2, true); v.setUint16(32, 2, true); v.setUint16(34, 16, true);
  w(36, "data"); v.setUint32(40, ech.length * 2, true);
  for (let i = 0; i < ech.length; i++) { const s = Math.max(-1, Math.min(1, ech[i])); v.setInt16(44 + i * 2, s < 0 ? s * 0x8000 : s * 0x7fff, true); }
  return b;
}

// ------------------------------------------------------------------ lecture (texte → voix), comme Dalila
// Phrase par phrase : toutes les synthèses partent en même temps et la première phrase est jouée dès qu'elle
// est prête (la voix démarre vite même pour une longue réponse). Voix d'homme. La promesse se termine quand
// la lecture est finie ou coupée (micro, 🔇, nouvelle réponse).
let lecture: HTMLAudioElement | null = null;
let tour = 0;
let liberer: (() => void) | null = null;
const abonnes = new Set<(parle: boolean) => void>();
const signaler = (v: boolean) => abonnes.forEach((f) => f(v));
export function suivreLecture(f: (parle: boolean) => void) { abonnes.add(f); return () => { abonnes.delete(f); }; }

export function arreterLecture() {
  tour++;
  lecture?.pause(); lecture = null;
  if ("speechSynthesis" in window) speechSynthesis.cancel();
  if (liberer) { const l = liberer; liberer = null; l(); }
  signaler(false);
}

export async function lireAVoixHaute(texte: string, lang: Langue, langueReponse?: string | null): Promise<void> {
  arreterLecture();
  const monTour = ++tour;
  const propre = texte.replace(/[#*_`|>]+/g, " ").replace(/[ \t]+/g, " ").trim().slice(0, 2900);
  const arabe = /[\u0600-\u06ff]/.test(propre);
  // la voix suit la langue de la réponse, dans les 8 langues de Dalila (dialectes : accent du pays ; voix d'homme)
  const code = langueReponse && LOCALES[langueReponse] ? langueReponse : arabe ? "ar" : lang;
  signaler(true);
  try {
    const phrases = propre.split("\n").map((x) => x.trim()).filter(Boolean);
    const attentes = phrases.map((p) => fetch("/api/voix/tts", { method: "POST", headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ text: p, lang: code, voix: "homme" }) }).then((r) => (r.status === 200 ? r.blob() : null)).catch(() => null));
    let jouees = 0;
    for (const attente of attentes) {
      const blob = await attente;
      if (monTour !== tour) return;
      if (!blob) continue;
      const url = URL.createObjectURL(blob);
      const a = new Audio(url);
      lecture = a;
      await new Promise<void>((ok) => { liberer = ok; a.onended = () => ok(); a.onerror = () => ok(); a.play().catch(() => ok()); });
      liberer = null; URL.revokeObjectURL(url); jouees++;
      if (monTour !== tour) return;
    }
    if (jouees) { signaler(false); return; }
  } catch { /* repli : voix du navigateur */ }
  if (monTour !== tour || !("speechSynthesis" in window)) { signaler(false); return; }
  const u = new SpeechSynthesisUtterance(propre);
  u.lang = LOCALES[code] || LANGUES.find((l) => l.code === lang)!.voix;
  // repli navigateur : une voix d'homme de la langue si le système en propose une (sinon la voix par défaut)
  const homme = speechSynthesis.getVoices().find((v) => v.lang.toLowerCase().startsWith(u.lang.slice(0, 2).toLowerCase())
    && /\b(male|homme|henri|paul|guy|david|mark|hamed|hedi|naayf|claude|thomas)\b/i.test(v.name) && !/female/i.test(v.name));
  if (homme) u.voice = homme;
  await new Promise<void>((ok) => { liberer = ok; u.onend = () => ok(); u.onerror = () => ok(); speechSynthesis.speak(u); });
  liberer = null;
  if (monTour === tour) signaler(false);
}
