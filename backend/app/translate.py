"""Arabic translation for platform content (news titles, summaries, descriptions).

Free providers, no API key: Google Translate public endpoint, then
MyMemory, then Argos/LibreTranslate mirror. Results are cached in SQLite
so each text is translated once. If every provider fails the original
text is returned flagged untranslated -- never silently presented as
Arabic, and the original is always kept alongside for source fidelity.
"""
import hashlib, json, os, re, sqlite3, threading, time
import urllib.parse, urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
DB = os.environ.get("RADAR_DB", str(ROOT / "radar.db"))
_lock = threading.Lock()
_translate_lock = threading.Lock()  # serialize provider calls: bursts trigger 429s
_AR = re.compile(r"[\u0600-\u06FF]")
_LATIN = re.compile(r"[A-Za-z]")


def is_arabic(text: str) -> bool:
    """True when Arabic letters dominate (already-Arabic content)."""
    if not text:
        return True
    ar, la = len(_AR.findall(text)), len(_LATIN.findall(text))
    return ar > 0 and ar >= la


def _db():
    c = sqlite3.connect(DB)
    c.execute("CREATE TABLE IF NOT EXISTS translations("
              "hash TEXT PRIMARY KEY, src TEXT, ar TEXT, provider TEXT, ts REAL)")
    return c


def _cache_get(texts):
    out = {}
    try:
        with _lock:
            c = _db()
            for t in texts:
                h = hashlib.sha256(t.encode()).hexdigest()
                row = c.execute("SELECT ar FROM translations WHERE hash=?", (h,)).fetchone()
                if row:
                    out[t] = row[0]
            c.close()
    except Exception:
        pass
    return out


def _cache_put(pairs, provider):
    try:
        with _lock:
            c = _db()
            for src, ar in pairs.items():
                h = hashlib.sha256(src.encode()).hexdigest()
                c.execute("INSERT OR REPLACE INTO translations VALUES(?,?,?,?,?)",
                          (h, src[:2000], ar, provider, time.time()))
            c.commit(); c.close()
    except Exception:
        pass


def _get_json(url, timeout=10):
    req = urllib.request.Request(url, headers={"User-Agent": "AI-TECH-RADAR/4.0"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read().decode("utf-8", "ignore"))


def parse_google(data) -> str:
    """Parse translate.googleapis.com gtx response: [[[seg, orig, ...], ...], ...]"""
    try:
        return "".join(seg[0] for seg in data[0] if seg and seg[0]).strip()
    except Exception:
        return ""


def parse_mymemory(data) -> str:
    try:
        txt = (data.get("responseData") or {}).get("translatedText", "").strip()
        if txt and "QUERY LENGTH LIMIT" not in txt and "INVALID" not in txt.upper()[:20]:
            return txt
    except Exception:
        pass
    return ""


def _via_google(text):
    # client=gtx gets 429-rate-limited quickly; tw-ob is the same public
    # endpoint with a separate quota and was verified live 2027-01-01.
    last = None
    for client in ("tw-ob", "gtx"):
        url = ("https://translate.googleapis.com/translate_a/single?client=" + client
               + "&sl=auto&tl=ar&dt=t&q=" + urllib.parse.quote(text[:4500]))
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
            with urllib.request.urlopen(req, timeout=12) as r:
                ar = parse_google(json.loads(r.read().decode("utf-8", "ignore")))
            if ar:
                return ar
        except Exception as e:
            last = e
    if last:
        raise last
    return ""


def _via_mymemory(text):
    url = ("https://api.mymemory.translated.net/get?langpair=en|ar&de=ai-tech-radar@example.com&q="
           + urllib.parse.quote(text[:480]))
    return parse_mymemory(_get_json(url))


def _via_argos(text):
    body = json.dumps({"q": text[:4500], "source": "en", "target": "ar",
                       "format": "text"}).encode()
    req = urllib.request.Request(
        "https://translate.argosopentech.com/translate", data=body,
        headers={"Content-Type": "application/json", "User-Agent": "AI-TECH-RADAR/4.0"})
    with urllib.request.urlopen(req, timeout=12) as r:
        return (json.loads(r.read().decode()).get("translatedText") or "").strip()


PROVIDERS = [("mymemory", _via_mymemory), ("google", _via_google), ("argos", _via_argos)]


def translate_one(text: str):
    """Return (arabic_or_None, provider_or_None)."""
    text = " ".join((text or "").split())
    if not text or is_arabic(text):
        return text or None, "original-ar"
    for name, fn in PROVIDERS:
        try:
            ar = fn(text)
            if ar and _AR.search(ar):
                return ar, name
        except Exception:
            continue
    return None, None


SEP = "\n@@@\n"

def _batch(fn, texts):
    """Translate many texts in joined chunks; returns {text: ar} or {}."""
    out, chunk, size = {}, [], 0
    def flush(chunk):
        if not chunk:
            return
        joined = SEP.join(chunk)
        try:
            ar = fn(joined)
        except Exception:
            return
        parts = [x.strip() for x in re.split(r"\s*@@@\s*", ar or "")]
        if len(parts) == len(chunk) and all(_AR.search(x) for x in parts):
            out.update(dict(zip(chunk, parts)))
    for t in texts:
        if chunk and (size + len(t) > 450 or len(chunk) >= 12):
            flush(chunk); chunk, size = [], 0
        chunk.append(t); size += len(t) + len(SEP)
    flush(chunk)
    return out


def translate_many(texts):
    """Translate a list of texts. Returns {text: arabic_or_None}."""
    uniq = []
    for t in texts:
        t = " ".join((t or "").split())
        if t and t not in uniq:
            uniq.append(t)
    out = {}
    todo = []
    for t in uniq:
        if is_arabic(t):
            out[t] = t
        else:
            todo.append(t)
    if todo:
        cached = _cache_get(todo)
        out.update(cached)
        todo = [t for t in todo if t not in cached]
    if todo:
        with _translate_lock:
            return _translate_fresh(todo, out)
    return out


def _translate_fresh(todo, out):
    # Re-check cache: a concurrent request may have translated these.
    cached = _cache_get(todo)
    out.update(cached)
    todo = [t for t in todo if t not in cached]
    if todo:
        fresh = {}
        # Batched requests first (far fewer calls -> no rate-limit wall),
        # then individual fallbacks for whatever remains.
        for name, fn in (("song", _via_song), ("doc", _via_doc), ("microsoft", _via_microsoft), ("mymemory", _via_mymemory)):
            remaining = [t for t in todo if t not in fresh]
            if not remaining:
                break
            fresh.update(_batch(fn, remaining))
        remaining = [t for t in todo if t not in fresh]
        if remaining:
            with ThreadPoolExecutor(max_workers=3) as ex:
                for t, (ar, provider) in zip(remaining, ex.map(translate_one, remaining)):
                    if ar and provider not in (None, "original-ar"):
                        fresh[t] = ar
        for t in todo:
            out[t] = fresh.get(t)
        if fresh:
            _cache_put(fresh, "auto")
    return out


_ms_token = {"value": "", "exp": 0}
_EDGE_UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36 Edg/131.0.0.0"

def _via_microsoft(text):
    if time.time() > _ms_token["exp"]:
        req = urllib.request.Request("https://edge.microsoft.com/translate/auth", headers={"User-Agent": _EDGE_UA})
        with urllib.request.urlopen(req, timeout=10) as r:
            _ms_token["value"] = r.read().decode().strip()
        _ms_token["exp"] = time.time() + 480
    body = json.dumps([{"Text": text[:4500]}]).encode()
    req = urllib.request.Request(
        "https://api.cognitive.microsofttranslator.com/translate?api-version=3.0&to=ar",
        data=body,
        headers={"Authorization": "Bearer " + _ms_token["value"], "Content-Type": "application/json", "User-Agent": _EDGE_UA})
    with urllib.request.urlopen(req, timeout=12) as r:
        data = json.loads(r.read().decode())
    return (data[0]["translations"][0]["text"] or "").strip()

PROVIDERS.insert(0, ("microsoft", _via_microsoft))


def _via_song(text):
    url = ("https://t.song.work/api?from=en&to=ar&text="
           + urllib.parse.quote(text[:4500]))
    return (_get_json(url).get("result") or "").strip()

def _via_doc(text):
    body = json.dumps({"text": text[:4500], "source_lang": "EN",
                       "target_lang": "AR"}).encode()
    req = urllib.request.Request(
        "https://doc-translate.com/api/relay/translate", data=body,
        headers={"Content-Type": "application/json", "User-Agent": "AI-TECH-RADAR/4.0"})
    with urllib.request.urlopen(req, timeout=15) as r:
        data = json.loads(r.read().decode())
    out = data.get("data") or ""
    if not out and data.get("translations"):
        out = data["translations"][0].get("text", "")
    return (out or "").strip()

PROVIDERS.insert(0, ("doc", _via_doc))
PROVIDERS.insert(0, ("song", _via_song))
