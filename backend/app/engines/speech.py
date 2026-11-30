"""Module voix (BF7, BF8) : Azure Speech par API REST, interchangeable par configuration.

- Reconnaissance : WAV PCM 16 kHz mono envoyé par la page (encodé côté navigateur), langue
  régionale ar-TN, ar-DZ, ar-LY, fr-FR… L'audio n'est jamais conservé (BNF8).
- Synthèse : voix neuronales ar-TN-ReemNeural, ar-DZ-AminaNeural, ar-LY-ImanNeural…
  Le texte à lire est déjà en lettres arabes pour les dialectes (l'arabizi est converti).
- Si Azure est absent ou en panne, la page bascule sur la voix du navigateur (Web Speech API)
  et la réponse reste toujours disponible en texte (BNF4, BNF7).
"""
from __future__ import annotations

import html
import logging
import re
import time

import httpx

from app.config import secret, settings

log = logging.getLogger("dalila.speech")


def _cfg():
    return settings().get_path("engines.speech", {})


def azure_ready() -> bool:
    c = _cfg()
    return bool(secret("AZURE_SPEECH_KEY") and secret(c.get("azure_region_env", "AZURE_SPEECH_REGION")))


def stt_provider() -> str:
    return _cfg().get("stt_provider", "browser") if azure_ready() else "browser"


def tts_provider() -> str:
    return _cfg().get("tts_provider", "browser") if azure_ready() else "browser"


def _recognize(wav: bytes, lang: str) -> dict:
    """Une reconnaissance Azure dans une langue donnée."""
    c = _cfg()
    locale = c.get("stt_locales", {}).get(lang, "fr-FR")
    region = secret(c.get("azure_region_env", "AZURE_SPEECH_REGION"))
    url = f"https://{region}.stt.speech.microsoft.com/speech/recognition/conversation/cognitiveservices/v1"
    try:
        for attempt in range(3):   # palier gratuit F0 : requêtes simultanées limitées (429) -> on réessaie
            r = httpx.post(url, params={"language": locale, "format": "detailed"}, content=wav, timeout=15,
                           headers={"Ocp-Apim-Subscription-Key": secret("AZURE_SPEECH_KEY"),
                                    "Content-Type": "audio/wav; codecs=audio/pcm; samplerate=16000", "Accept": "application/json"})
            if r.status_code != 429:
                break
            time.sleep(0.4 * (attempt + 1))
        r.raise_for_status()
        data = r.json()
        best = (data.get("NBest") or [{}])[0]
        return {"lang": lang, "locale": locale, "status": data.get("RecognitionStatus"),
                "text": data.get("DisplayText") or best.get("Display", ""), "confidence": float(best.get("Confidence", 0) or 0)}
    except Exception as e:
        log.warning("STT Azure (%s) en échec : %s", locale, e)
        return {"lang": lang, "locale": locale, "status": "Error", "text": "", "confidence": 0.0}


ARABES = {"tn", "ar", "dz", "ly"}
SEUIL_CONFIANCE = 0.25   # en dessous, Azure a « deviné » : mieux vaut dire « je n'ai pas compris » qu'envoyer un texte absurde


def _part_arabe(text: str) -> float:
    lettres = [c for c in text if c.isalpha()]
    return sum("؀" <= c <= "ۿ" for c in lettres) / len(lettres) if lettres else 0.0


def _score(res: dict) -> float:
    """Choix entre les reconnaissances faites en parallèle (tunisien, français, anglais…).

    La confiance d'Azure est le critère principal. Deux pièges vus avec de vraies voix tunisiennes :
    - le moteur anglais ou français transforme une phrase en tounsi en mots absurdes (« Nabonari for Kadesha ») ;
      la détection de langue dit alors « anglais » : ce n'est donc pas une preuve, seulement un petit bonus
      quand la confiance est déjà élevée ;
    - le tounsi mélangé de mots français (« terrain », « Sfax ») ressort en partie en lettres latines ;
      pour l'arabe on vérifie donc l'écriture (majoritairement arabe), pas la langue détectée.
    Le tunisien reste prioritaire à confiance proche (public principal de Dalila).
    """
    text, conf = res["text"].strip(), res["confidence"]
    if not text:
        return -1.0
    if res["lang"] in ARABES:
        bonus = 0.15 if _part_arabe(text) >= 0.5 else -0.1
        if res["lang"] == "tn":
            bonus += 0.1
    else:
        from app.lang.detect import detect
        bonus = 0.1 if conf >= 0.6 and detect(text).lang == res["lang"] else 0.0
        if conf < SEUIL_CONFIANCE:
            bonus -= 0.2
    return conf + bonus + 0.001 * min(len(text), 60)


def transcribe(wav: bytes, lang: str | None, candidates: list[str] | None = None) -> dict:
    """Voix -> texte (BF7). Langue imposée, ou détection automatique : la même phrase est
    reconnue en parallèle dans plusieurs langues et on garde le résultat le plus sûr.
    L'audio n'est jamais écrit sur disque (BNF8)."""
    if not azure_ready():
        return {"error": "stt_indisponible", "provider": "browser"}
    langs = [lang] if lang and lang != "auto" else []
    for x in candidates or []:
        if x and x not in langs:
            langs.append(x)
    langs = langs[:3] or ["tn"]   # 3 au plus : limite du palier gratuit, ar-TN couvre aussi l'arabe standard
    t0 = time.time()
    from concurrent.futures import ThreadPoolExecutor
    # La seconde lecture Gemini part en même temps qu'Azure : si Azure est sûr, on ne l'attend pas ;
    # s'il doute, Gemini a déjà pris de l'avance (sa durée de réponse varie de 2 à plus de 5 s).
    gem = None
    if _gemini_possible(langs):
        gem = _POOL_GEMINI.submit(_gemini_stt, wav)
    with ThreadPoolExecutor(max_workers=len(langs)) as ex:
        results = list(ex.map(lambda l: _recognize(wav, l), langs))
    best = max(results, key=_score)
    log.info("STT %s -> %s", [(r["locale"], r["status"], round(r["confidence"], 2)) for r in results], best["locale"])
    if gem is not None and _douteux(best, results, langs):
        try:
            g = gem.result(timeout=max(0.5, t0 + _cfg().get("gemini_stt_timeout_s", 7) - time.time()))
        except Exception:
            g = None
            log.info("STT Gemini trop lent : transcription Azure gardée")
        if g and g["lang"] in ARABES and _part_arabe(g["text"]) < 0.3 and _part_arabe(best["text"]) >= 0.5:
            log.info("STT Gemini écarté : arabe translittéré en lettres latines (« %s »)", g["text"][:60])
            g = None
        if g:
            ms = int((time.time() - t0) * 1000)
            log.info("STT Gemini retenu (%s, Azure %s %.2f)", g["lang"], best["locale"], best["confidence"])
            return {"text": g["text"], "lang": g["lang"], "locale": g["locale"], "confidence": round(best["confidence"], 2),
                    "ms": ms, "status": "ok", "engine": "gemini", "tried": [r["locale"] for r in results] + ["gemini"]}
    ms = int((time.time() - t0) * 1000)
    if not best["text"].strip() or best["confidence"] < SEUIL_CONFIANCE:
        status = "silence" if all(r["status"] in ("InitialSilenceTimeout", "NoMatch") for r in results) else "non_compris"
        return {"text": "", "status": status, "ms": ms, "tried": [r["locale"] for r in results]}
    return {"text": best["text"], "lang": best["lang"], "locale": best["locale"], "confidence": round(best["confidence"], 2),
            "ms": ms, "status": "ok", "engine": "azure", "tried": [r["locale"] for r in results]}


# ---------------------------------------------------------------- seconde lecture Gemini (tounsi mêlé de français)
from concurrent.futures import ThreadPoolExecutor as _Pool

_POOL_GEMINI = _Pool(max_workers=4, thread_name_prefix="stt-gemini")
_STT_PAUSE = {"jusqua": 0.0, "echecs": 0}   # quota atteint ou 3 échecs de suite : pas de seconde lecture pendant 5 min
_LATIN = re.compile(r"[A-Za-zÀ-ÿ]")
_LANGS_GEMINI = {"tn": ("tn", "ar-TN"), "ar": ("ar", "ar-SA"), "fr": ("fr", "fr-FR"), "en": ("en", "en-US"),
                 "dz": ("dz", "ar-DZ"), "ly": ("ly", "ar-LY"), "de": ("de", "de-DE"), "tr": ("tr", "tr-TR")}


def _gemini_possible(langs: list[str]) -> bool:
    """Seconde lecture seulement si le tounsi est en jeu (mode Auto ou Tounsi), Gemini configuré et disponible."""
    c = _cfg()
    return ("tn" in langs and c.get("gemini_stt", True) and bool(secret("GEMINI_API_KEY"))
            and time.time() >= _STT_PAUSE["jusqua"])


def _douteux(best: dict, results: list[dict], langs: list[str]) -> bool:
    """Azure doute-t-il d'une phrase qui peut être du tounsi ? (seule la darja déclenche la seconde lecture)"""
    if "tn" not in langs:                      # langue imposée autre que le tounsi : on respecte le choix
        return False
    if all(r["status"] in ("InitialSilenceTimeout", "NoMatch") or not r["text"].strip() for r in results):
        return False                           # rien entendu : Gemini n'inventera pas une phrase
    texte, conf = best["text"], best["confidence"]
    if best["lang"] in ARABES:
        part = _part_arabe(texte)
        mixte = 0 < part < 1 and bool(_LATIN.search(texte))   # lettres arabes et latines : darja + français
        return conf < 0.8 or mixte or part < 0.5
    # un moteur latin a gagné : douteux s'il n'est pas sûr, ou si ar-TN entendait aussi quelque chose
    tn = next((r for r in results if r["lang"] == "tn"), None)
    return conf < 0.7 or bool(tn and tn["confidence"] >= 0.4 and tn["text"].strip())


def _gemini_stt(wav: bytes) -> dict | None:
    import base64
    import json
    c = _cfg()
    duree = max(0.5, (len(wav) - 44) / 32000)            # WAV PCM 16 kHz 16 bits mono
    consigne = (
        "Transcris mot pour mot cet enregistrement d'un visiteur qui parle à Dalila, conseillère de l'Agence Foncière "
        "Industrielle de Tunisie (terrains et lots industriels, zones industrielles, prix au m², démarches, villes "
        "tunisiennes comme Sfax, Sousse, Nabeul, Bizerte, Monastir, Ben Arous).\n"
        "Règles :\n"
        "- L'arabe, standard ou dialecte, s'écrit TOUJOURS en lettres arabes, jamais translittéré en lettres latines.\n"
        "- Le dialecte tunisien (darja) s'écrit en lettres arabes, tel qu'il est prononcé (ne le traduis pas en arabe standard).\n"
        "- Les mots français ou anglais s'écrivent en lettres latines, tels qu'ils sont dits (ex. : نحب terrain في Sfax).\n"
        "- Une phrase entièrement en français ou en anglais reste en français ou en anglais.\n"
        "- N'ajoute rien, ne corrige pas le sens, ne réponds pas à la question.\n"
        "- Si la parole est inaudible ou absente, renvoie un texte vide.\n"
        "Indique la langue dominante : tn (tunisien), ar (arabe standard), fr, en, dz, ly, de ou tr."
    )
    schema = {"type": "OBJECT", "properties": {"texte": {"type": "STRING"}, "langue": {"type": "STRING"}},
              "required": ["texte", "langue"]}
    deadline = time.time() + c.get("gemini_stt_timeout_s", 7)
    for model in c.get("gemini_stt_models", ["gemini-3.1-flash-lite"]):
        if time.time() > deadline:
            break
        try:
            r = httpx.post(f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent",
                           headers={"x-goog-api-key": secret("GEMINI_API_KEY")}, timeout=max(1.5, min(4.5, deadline - time.time())),
                           json={"contents": [{"parts": [{"text": consigne},
                                                         {"inlineData": {"mimeType": "audio/wav", "data": base64.b64encode(wav).decode()}}]}],
                                 "generationConfig": {"temperature": 0, "responseMimeType": "application/json", "responseSchema": schema}})
            if r.status_code != 200:
                log.info("STT Gemini %s : HTTP %s", model, r.status_code)
                if r.status_code == 429:
                    _STT_PAUSE["jusqua"] = time.time() + 300
                    return None
                continue
            out = json.loads(r.json()["candidates"][0]["content"]["parts"][0]["text"])
            texte = " ".join(str(out.get("texte") or "").split())
            if not texte:
                return None
            if len(texte) > 30 * duree + 40:                # plus de texte que de parole possible : Gemini invente
                log.info("STT Gemini écarté : %d caractères pour %.1f s d'audio", len(texte), duree)
                return None
            lang, locale = _LANGS_GEMINI.get(str(out.get("langue") or "").strip().lower(), ("tn", "ar-TN"))
            _STT_PAUSE["echecs"] = 0
            return {"text": texte, "lang": lang, "locale": locale}
        except Exception as e:
            log.info("STT Gemini %s en échec : %s", model, type(e).__name__)
    _STT_PAUSE["echecs"] += 1
    if _STT_PAUSE["echecs"] >= 3:
        _STT_PAUSE["jusqua"], _STT_PAUSE["echecs"] = time.time() + 300, 0
        log.info("STT Gemini indisponible : transcription Azure seule pendant 5 min")
    return None


VOIX = ("femme", "homme")


def _profil(voix: str) -> dict:
    """Réglages de lecture : ceux de Dalila (voix de femme), ou le profil « homme » de Nejah qui remplace
    la voix Gemini, les consignes d'accent et les voix Azure (une langue absente garde le réglage de Dalila)."""
    c = _cfg()
    if voix != "homme":
        return c
    h = c.get("voix_homme", {})
    out = dict(c)
    out["gemini_tts_voice"] = h.get("gemini_tts_voice", "Charon")
    out["gemini_tts_style"] = {**c.get("gemini_tts_style", {}), **h.get("gemini_tts_style", {})}
    out["tts_voices"] = {**c.get("tts_voices", {}), **h.get("tts_voices", {})}
    return out


def synthesize(text: str, lang: str, voix: str = "femme") -> tuple[bytes, str] | None:
    """Texte -> audio (octets, type MIME). Moteur choisi par langue (engines.speech.tts_by_lang) :
    Gemini TTS pour les dialectes (consigne d'accent tunisien/algérien/libyen), Azure sinon.
    Repli : Gemini -> Azure -> None (la page utilise alors la voix du navigateur)."""
    if not text.strip():
        return None
    # Cache disque : une phrase déjà lue (accueil, démonstration répétée) est rejouée instantanément.
    # Seul le texte de la RÉPONSE est mis en cache, jamais l'audio du visiteur (BNF8).
    import hashlib
    from app.config import data_path
    c = _profil(voix)
    engine = c.get("tts_by_lang", {}).get(lang, "azure")
    # la consigne d'accent fait partie de la clé : la changer ne rejoue jamais un ancien enregistrement
    style = c.get("gemini_tts_style", {}).get(lang, "") if engine == "gemini" else ""
    key = hashlib.sha256(f"{engine}|{c.get('gemini_tts_voice')}|{c.get('tts_voices', {}).get(lang)}|{lang}|{style}|{text}".encode()).hexdigest()[:40]
    # (la voix fait partie de la clé : Nejah ne rejoue jamais un enregistrement de Dalila, et inversement)
    cache_dir = data_path("data/cache/tts/x").parent
    for ext, mime in ((".wav", "audio/wav"), (".mp3", "audio/mpeg")):
        p = cache_dir / (key + ext)
        if p.exists():
            return p.read_bytes(), mime
    if engine == "gemini" and secret("GEMINI_API_KEY"):
        audio = _gemini_tts(text, lang, c)
        if audio:
            (cache_dir / (key + ".wav")).write_bytes(audio)
            return audio, "audio/wav"
    mp3 = _azure_tts(text, lang, c)
    if mp3:
        (cache_dir / (key + ".mp3")).write_bytes(mp3)
        return mp3, "audio/mpeg"
    return None


_GEMINI_PAUSE = {"jusqua": 0.0}   # Gemini en échec (quota, panne) : toute la lecture passe par Azure pendant 10 min


def _gemini_tts(text: str, lang: str, c: dict | None = None) -> bytes | None:
    """Voix Gemini (accent dialectal). Si elle échoue, les phrases suivantes ne la réessaient pas tout de suite :
    une même réponse garde une seule voix au lieu d'alterner Gemini / Azure d'une ligne à l'autre."""
    if time.time() < _GEMINI_PAUSE["jusqua"]:
        return None
    audio = _gemini_tts_appel(text, lang, c)
    if audio is None:
        _GEMINI_PAUSE["jusqua"] = time.time() + 600
        log.info("Gemini TTS indisponible : voix Azure pendant 10 min")
    return audio


def _gemini_tts_appel(text: str, lang: str, c: dict | None = None) -> bytes | None:
    import base64
    import io
    import wave
    c = c or _cfg()
    style = c.get("gemini_tts_style", {}).get(lang, "")
    deadline = time.time() + c.get("gemini_tts_timeout_s", 15)
    for model in c.get("gemini_tts_models", []):
        if time.time() > deadline:
            break
        try:
            r = httpx.post(f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent",
                           headers={"x-goog-api-key": secret("GEMINI_API_KEY")}, timeout=max(2.0, deadline - time.time()),
                           json={"contents": [{"parts": [{"text": style + text[:1500]}]}],
                                 "generationConfig": {"responseModalities": ["AUDIO"], "speechConfig": {
                                     "voiceConfig": {"prebuiltVoiceConfig": {"voiceName": c.get("gemini_tts_voice", "Charon")}}}}})
            if r.status_code != 200:
                log.info("Gemini TTS %s : HTTP %s", model, r.status_code)
                continue
            part = r.json()["candidates"][0]["content"]["parts"][0]["inlineData"]
            data = base64.b64decode(part["data"])
            if data[:4] == b"RIFF":       # déjà un WAV
                return data
            rate = 24000
            if "rate=" in part.get("mimeType", ""):
                rate = int(part["mimeType"].split("rate=")[-1].split(";")[0].strip())
            buf = io.BytesIO()
            with wave.open(buf, "wb") as w:
                w.setnchannels(1)
                w.setsampwidth(2)
                w.setframerate(rate)
                w.writeframes(data)
            return buf.getvalue()
        except Exception as e:
            log.info("Gemini TTS %s en échec : %s", model, type(e).__name__)
    return None


def _azure_tts(text: str, lang: str, c: dict | None = None) -> bytes | None:
    c = c or _cfg()
    if not azure_ready():
        return None
    voice = c.get("tts_voices", {}).get(lang, "fr-FR-DeniseNeural")
    locale = "-".join(voice.split("-")[:2])
    region = secret(c.get("azure_region_env", "AZURE_SPEECH_REGION"))
    ssml = (f"<speak version='1.0' xml:lang='{locale}'><voice name='{voice}'>"
            f"{html.escape(text[:2500])}</voice></speak>")
    try:
        r = httpx.post(f"https://{region}.tts.speech.microsoft.com/cognitiveservices/v1", content=ssml.encode("utf-8"), timeout=20,
                       headers={"Ocp-Apim-Subscription-Key": secret("AZURE_SPEECH_KEY"), "Content-Type": "application/ssml+xml",
                                "X-Microsoft-OutputFormat": "audio-24khz-48kbitrate-mono-mp3", "User-Agent": "DalilaAgent"})
        r.raise_for_status()
        return r.content
    except Exception as e:
        log.warning("TTS Azure en échec : %s", e)
        return None
