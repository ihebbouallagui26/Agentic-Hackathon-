"""Module sources (BF14, BF15, BNF14).

- Seules les URL de la configuration sont lues (jamais une URL venue d'une question ou d'une page).
- Le texte d'une page est une DONNÉE : il est découpé en extraits, nettoyé, et ne passe dans un
  prompt qu'encapsulé (core.security.as_data_block). Les passages qui ressemblent à des
  consignes (« ignore les instructions… ») sont retirés et comptés.
- En cas d'échec (captcha, panne), la dernière version lue reste utilisée ; l'échec est visible
  dans l'état des URL et la lecture peut être relancée.
- Les documents PDF sont lus aussi.
"""
from __future__ import annotations

import html
import io
import re
import time
from html.parser import HTMLParser

import httpx
from pypdf import PdfReader

from app.config import settings
from app.core.security import looks_like_injection
from app.data import store

UA = "DalilaAgent/1.0 (+AFI; lecture hebdomadaire des sources configurees)"


class _Text(HTMLParser):
    SKIP = {"script", "style", "noscript", "svg", "nav", "footer", "header", "form"}

    def __init__(self):
        super().__init__()
        self.parts, self.skip, self.title = [], 0, ""
        self._in_title = False

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        style = (a.get("style") or "").replace(" ", "").lower()
        hidden = "hidden" in a or "display:none" in style or "visibility:hidden" in style or a.get("aria-hidden") == "true"
        if tag in self.SKIP or hidden:
            # Texte invisible pour un humain (souvent une consigne piégée) : ignoré
            self.skip += 1
            self._hidden_tags = getattr(self, "_hidden_tags", []) + ([tag] if hidden and tag not in self.SKIP else [])
        if tag == "title":
            self._in_title = True
        if tag in ("p", "br", "li", "h1", "h2", "h3", "h4", "div", "tr"):
            self.parts.append("\n")

    def handle_endtag(self, tag):
        hidden = getattr(self, "_hidden_tags", [])
        if (tag in self.SKIP or (hidden and hidden[-1] == tag)) and self.skip:
            self.skip -= 1
            if hidden and hidden[-1] == tag and tag not in self.SKIP:
                hidden.pop()
        if tag == "title":
            self._in_title = False

    def handle_data(self, data):
        if self._in_title:
            self.title += data
        elif not self.skip:
            # les retours à la ligne du code HTML ne sont pas des paragraphes
            self.parts.append(re.sub(r"\s+", " ", data))


def extract_text(content: bytes, content_type: str) -> tuple[str, str]:
    if "pdf" in content_type or content[:4] == b"%PDF":
        reader = PdfReader(io.BytesIO(content))
        text = "\n".join((p.extract_text() or "") for p in reader.pages[:60])
        return "", text
    p = _Text()
    p.feed(content.decode("utf-8", errors="replace"))
    text = html.unescape("".join(p.parts))
    return p.title.strip(), text


def sanitize(text: str) -> tuple[str, int]:
    """Retire les lignes qui contiennent des consignes adressées à une IA (page piégée)."""
    flags, keep = 0, []
    for line in text.splitlines():
        line = re.sub(r"\s+", " ", line).strip()
        if not line:
            continue
        if looks_like_injection(line):
            flags += 1
            continue
        keep.append(line)
    return "\n".join(keep), flags


def chunks(text: str, size: int = 900) -> list[str]:
    out, cur = [], ""
    for para in text.split("\n"):
        if len(cur) + len(para) > size and cur:
            out.append(cur.strip())
            cur = ""
        cur += para + "\n"
    if cur.strip():
        out.append(cur.strip())
    return [c for c in out if len(c) > 80]


def read_source(entry: dict) -> dict:
    name, url = entry["name"], entry["url"]
    cfg = settings().get_path("sources", {})
    now = time.time()
    status = {"name": name, "url": url, "organisme": entry.get("organisme"), "last_attempt": now}
    try:
        r = httpx.get(url, timeout=cfg.get("timeout_s", 15), follow_redirects=True, headers={"User-Agent": UA})
        r.raise_for_status()
        title, text = extract_text(r.content, r.headers.get("content-type", ""))
        if re.search(r"captcha|are you a robot|cloudflare|access denied", text[:3000], re.I) or len(text.strip()) < 200:
            raise RuntimeError("page protégée (captcha) ou vide")
        text, flags = sanitize(text[: cfg.get("max_chars_per_source", 20000)])
        parts = chunks(text)
        store.execute("DELETE FROM source_snippets WHERE name=?", (name,))
        for i, c in enumerate(parts):
            store.execute("INSERT INTO source_snippets (name, url, title, content, fetched_at) VALUES (?,?,?,?,?)",
                          (name, url, f"{entry.get('organisme', name)} — {title or name} ({i + 1})", c, now))
        status.update(status="ok", error=None, last_success=now, chars=len(text), injection_flags=flags)
    except Exception as e:
        prev = store.query("SELECT last_success, chars FROM url_status WHERE name=?", (name,))
        status.update(status="echec", error=f"{type(e).__name__}: {e}"[:300],
                      last_success=prev[0]["last_success"] if prev else None, chars=prev[0]["chars"] if prev else 0,
                      injection_flags=0)
    store.execute("INSERT OR REPLACE INTO url_status (name, url, organisme, last_attempt, last_success, status, error, chars, injection_flags) "
                  "VALUES (:name,:url,:organisme,:last_attempt,:last_success,:status,:error,:chars,:injection_flags)", status)
    return status


def refresh_all(force: bool = False) -> list[dict]:
    cfg = settings().get_path("sources", {})
    max_age = cfg.get("refresh_days", 7) * 86400
    out = []
    for entry in cfg.get("urls", []):
        prev = store.query("SELECT last_success FROM url_status WHERE name=?", (entry["name"],))
        if not force and prev and prev[0]["last_success"] and time.time() - prev[0]["last_success"] < max_age:
            continue
        out.append(read_source(entry))
    from app.semantic import search
    search.rebuild()
    return out


def status() -> list[dict]:
    rows = {r["name"]: r for r in store.query("SELECT * FROM url_status")}
    out = []
    for e in settings().get_path("sources.urls", []):
        r = rows.get(e["name"], {"name": e["name"], "url": e["url"], "status": "jamais lue"})
        r["snippets"] = store.query("SELECT COUNT(*) n FROM source_snippets WHERE name=?", (e["name"],))[0]["n"]
        out.append(r)
    return out
