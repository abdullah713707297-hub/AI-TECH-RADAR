"""AI & TECH RADAR API — FastAPI. Public sources only; no keys required.
Serves the platform at / and JSON APIs. Admin stats need ADMIN_TOKEN env.
Run: uvicorn app.main:app --reload  (from backend/)"""
import hashlib, hmac, os, secrets, sqlite3, time, xml.etree.ElementTree as ET
from datetime import datetime, timedelta, timezone
from email.utils import parsedate_to_datetime
from pathlib import Path
from urllib.parse import quote
import asyncio, json, urllib.request
from fastapi import FastAPI, Header, HTTPException, Query, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse, PlainTextResponse, Response
from pydantic import BaseModel
from .core import GLOSSARY, arabic_summary, dedupe, parse_rss, repo_signals, search_rank
from .translate import is_arabic, translate_many

app = FastAPI(title="AI & TECH RADAR", version="4.0.0")

TASK_AR = {
    "text-generation": "توليد النصوص", "text-classification": "تصنيف النصوص",
    "token-classification": "تصنيف الكلمات", "question-answering": "الإجابة عن الأسئلة",
    "summarization": "التلخيص", "translation": "الترجمة",
    "text-to-image": "تحويل النص إلى صورة", "image-to-text": "تحويل الصورة إلى نص",
    "image-classification": "تصنيف الصور", "object-detection": "اكتشاف العناصر في الصور",
    "automatic-speech-recognition": "تحويل الكلام إلى نص",
    "text-to-speech": "تحويل النص إلى كلام", "audio-classification": "تصنيف الصوت",
    "image-segmentation": "تجزئة الصور", "feature-extraction": "استخراج الميزات",
    "sentence-similarity": "تشابه الجمل", "fill-mask": "إكمال النص",
    "image-to-image": "تحويل صورة إلى صورة", "text-to-video": "تحويل النص إلى فيديو",
    "visual-question-answering": "أسئلة بصرية", "depth-estimation": "تقدير العمق",
    "reinforcement-learning": "التعلم المعزز", "robotics": "الروبوتات",
    "tabular-classification": "تصنيف الجداول", "tabular-regression": "انحدار الجداول",
    "time-series-forecasting": "التنبؤ بالسلاسل الزمنية",
}

async def add_ar(items, fields):
    """Add <field>_ar Arabic translation beside each original field.
    Originals are always kept; *_ar is None only if translation failed."""
    texts = []
    for it in items:
        for f in fields:
            v = it.get(f)
            if v:
                texts.append(" ".join(str(v).split()))
    if not texts:
        return items
    translated = await asyncio.to_thread(translate_many, texts)
    for it in items:
        for f in fields:
            v = it.get(f)
            if v:
                key = " ".join(str(v).split())
                it[f + "_ar"] = translated.get(key)
                it[f + "_translated"] = bool(it[f + "_ar"]) and not is_arabic(key)
    return items
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_methods=["*"], allow_headers=["*"])
_cache: dict = {}
_sync = {"last": None, "errors": [], "stale": None}
ROOT = Path(__file__).resolve().parents[2]
DB = os.environ.get("RADAR_DB", str(ROOT / "radar.db"))

def db():
    c = sqlite3.connect(DB)
    c.execute("CREATE TABLE IF NOT EXISTS users(id INTEGER PRIMARY KEY,email TEXT UNIQUE,pass_hash TEXT,role TEXT DEFAULT 'user')")
    c.execute("CREATE TABLE IF NOT EXISTS bookmarks(id INTEGER PRIMARY KEY,user_id INTEGER,title TEXT,url TEXT,UNIQUE(user_id,url))")
    return c

def hash_pw(pw: str, salt: str = "") -> str:
    salt = salt or secrets.token_hex(16)
    return salt + "$" + hashlib.pbkdf2_hmac("sha256", pw.encode(), bytes.fromhex(salt), 200_000).hex()

async def fetch(url: str, ttl: int = 900):
    now = time.time()
    if url in _cache and now - _cache[url][0] < ttl:
        return _cache[url][1]
    try:
        def _get():
            req = urllib.request.Request(url, headers={"User-Agent": "AI-TECH-RADAR/1.0"})
            with urllib.request.urlopen(req, timeout=20) as r:
                return json.loads(r.read().decode())
        data = await asyncio.to_thread(_get)
    except Exception as e:
        _sync["errors"].append({"url": url, "error": str(e), "at": now})
        if url in _cache:  # stale only when explicitly flagged by caller via _sync
            _sync["stale"] = url
            return _cache[url][1]
        raise HTTPException(502, f"source fetch failed: {e}")
    _cache[url] = (now, data); _sync["last"] = now
    return data

@app.get("/healthz")
def health():
    return {"ok": True, "service": "ai-tech-radar", "last_sync": _sync["last"]}

@app.get("/")
def home():
    f = ROOT / "index.html"
    return FileResponse(f) if f.exists() else JSONResponse({"service": "ai-tech-radar"})

@app.get("/manifest.json")
def manifest():
    return FileResponse(ROOT / "manifest.json")

@app.get("/sw.js")
def sw():
    return FileResponse(ROOT / "sw.js", media_type="application/javascript")

@app.get("/api/github")
async def github(q: str = Query("artificial intelligence"), sort: str = "stars",
                 lang: str = "", days: int = Query(0, ge=0, le=3650)):
    query = q
    if days:
        since = (datetime.now(timezone.utc) - timedelta(days=days)).date().isoformat()
        query += f" created:>{since}"
    if lang:
        query += f" language:{lang}"
    data = await fetch(f"https://api.github.com/search/repositories?q={quote(query)}&sort={quote(sort)}&order=desc&per_page=30")
    items = [{"name": r["full_name"], "description": r.get("description"), "url": r["html_url"],
              "created_at": r["created_at"], "arabic_summary": arabic_summary(r["full_name"], r.get("description") or ""), **repo_signals(r)} for r in data.get("items", [])]
    items = await add_ar(dedupe(items), ["description"])
    return {"source": "GitHub REST API", "items": items}

@app.get("/api/news")
async def news(q: str = Query("artificial intelligence"), n: int = Query(30, ge=1, le=50)):
    data = await fetch(f"https://hn.algolia.com/api/v1/search_by_date?query={quote(q)}&tags=story&hitsPerPage={n}")
    items = [{"title": h["title"], "url": h.get("url"), "published_at": h["created_at"],
              "source": "Hacker News", "points": h.get("points", 0)} for h in data.get("hits", []) if h.get("url")]
    items = await add_ar(search_rank(dedupe(items), q), ["title"])
    return {"source": "Hacker News", "items": items}

@app.get("/api/models")
async def models(q: str = Query("")):
    data = await fetch(f"https://huggingface.co/api/models?search={quote(q)}&sort=lastModified&direction=-1&limit=30")
    return {"source": "Hugging Face API", "items": [
        {"name": m["id"], "url": f"https://huggingface.co/{m['id']}", "task": m.get("pipeline_tag"),
         "task_ar": TASK_AR.get(m.get("pipeline_tag") or "", "نموذج ذكاء اصطناعي"),
         "downloads": m.get("downloads", 0), "likes": m.get("likes", 0), "last_modified": m.get("lastModified")}
        for m in data]}

@app.get("/api/tools")
async def tools():
    data = await fetch("https://huggingface.co/api/spaces?sort=likes&direction=-1&limit=30")
    return {"source": "Hugging Face Spaces", "items": [
        {"name": s["id"], "url": f"https://huggingface.co/spaces/{s['id']}", "likes": s.get("likes", 0)} for s in data]}

@app.get("/api/security")
async def security():
    return await news("cybersecurity vulnerability CVE")

@app.get("/api/search")
async def search(q: str = Query(...)):
    g, n, m = await github(q), await news(q), await models(q)
    return {"query": q, "github": g["items"][:10], "news": n["items"][:10], "models": m["items"][:10]}

@app.post("/api/sync")
async def sync():
    _cache.clear()
    await github("artificial intelligence"); await news("artificial intelligence"); await models("")
    return {"ok": True, "last_sync": _sync["last"], "errors": _sync["errors"][-5:]}

class AuthIn(BaseModel):
    email: str
    password: str

@app.post("/api/register")
def register(body: AuthIn):
    if len(body.password) < 8:
        raise HTTPException(400, "password too short")
    c = db()
    try:
        cur = c.execute("INSERT INTO users(email,pass_hash) VALUES(?,?)", (body.email.lower(), hash_pw(body.password)))
        c.commit()
    except sqlite3.IntegrityError:
        raise HTTPException(409, "email already registered")
    return {"ok": True, "user_id": cur.lastrowid, "role": "user"}

@app.post("/api/login")
def login(body: AuthIn):
    row = db().execute("SELECT id,pass_hash,role FROM users WHERE email=?", (body.email.lower(),)).fetchone()
    if not row or not hmac.compare_digest(hash_pw(body.password, row[1].split("$")[0]), row[1]):
        raise HTTPException(401, "invalid credentials")
    return {"ok": True, "user_id": row[0], "role": row[2]}

@app.get("/api/admin/stats")
def admin_stats(x_admin_token: str = Header(default="")):
    token = os.environ.get("ADMIN_TOKEN", "")
    if not token or not hmac.compare_digest(x_admin_token, token):
        raise HTTPException(403, "admin token required (set ADMIN_TOKEN env)")
    c = db()
    return {"users": c.execute("SELECT COUNT(*) FROM users").fetchone()[0],
            "bookmarks": c.execute("SELECT COUNT(*) FROM bookmarks").fetchone()[0],
            "last_sync": _sync["last"], "sync_errors": _sync["errors"][-10:]}


# ---------- v2: official RSS, arXiv papers, rising repos, SEO ----------
RSS_SOURCES = {
    "OpenAI": "https://openai.com/news/rss.xml",
    "Google AI": "https://blog.google/technology/ai/rss/",
    "DeepMind": "https://deepmind.google/blog/rss.xml",
    "Microsoft Research": "https://www.microsoft.com/en-us/research/feed/",
    "NVIDIA": "https://blogs.nvidia.com/feed/",
    "Hugging Face": "https://huggingface.co/blog/feed.xml",
}

async def fetch_text(url: str, ttl: int = 1800):
    now = time.time(); key = "txt:" + url
    if key in _cache and now - _cache[key][0] < ttl:
        return _cache[key][1]
    def _get():
        req = urllib.request.Request(url, headers={"User-Agent": "AI-TECH-RADAR/2.0"})
        with urllib.request.urlopen(req, timeout=20) as r:
            return r.read().decode("utf-8", "ignore")
    try:
        data = await asyncio.to_thread(_get)
    except Exception as e:
        _sync["errors"].append({"url": url, "error": str(e), "at": now})
        if key in _cache:
            return _cache[key][1]
        raise HTTPException(502, f"source fetch failed: {e}")
    _cache[key] = (now, data); _sync["last"] = now
    return data

@app.get("/api/official")
async def official(company: str = Query("")):
    """Official company blogs via RSS — verified sources only."""
    names = [company] if company in RSS_SOURCES else list(RSS_SOURCES)
    out, errors = [], []
    for name in names:
        try:
            out += parse_rss(await fetch_text(RSS_SOURCES[name]), name, 8)
        except HTTPException as e:
            errors.append({"source": name, "error": str(e.detail)})
    out = dedupe(out)
    out.sort(key=lambda x: x.get("published_at") or "", reverse=True)
    out = await add_ar(out[:40], ["title"])
    return {"source": "Official RSS", "items": out, "errors": errors,
            "stale": bool(_sync.get("stale"))}

@app.get("/api/papers")
async def papers(q: str = Query("artificial intelligence")):
    """Latest arXiv research papers."""
    url = ("https://export.arxiv.org/api/query?search_query=all:"
           + quote(q) + "&sortBy=submittedDate&sortOrder=descending&max_results=12")
    xml_text = await fetch_text(url, ttl=3600)
    ns = {"a": "http://www.w3.org/2005/Atom"}
    items = []
    try:
        root_el = ET.fromstring(xml_text)
    except ET.ParseError:
        raise HTTPException(502, "arXiv parse failed")
    for e in root_el.findall("a:entry", ns):
        items.append({
            "title": " ".join(e.findtext("a:title", "", ns).split()),
            "summary": " ".join(e.findtext("a:summary", "", ns).split())[:400],
            "url": e.findtext("a:id", "", ns).strip(),
            "published_at": e.findtext("a:published", None, ns),
            "authors": [a.findtext("a:name", "", ns) for a in e.findall("a:author", ns)][:5],
            "source": "arXiv", "verified_official": True})
    items = await add_ar(items, ["title", "summary"])
    return {"source": "arXiv API", "items": items}

@app.get("/api/rising")
async def rising(days: int = Query(14, ge=1, le=90)):
    """Fast-rising new GitHub repos: created recently, sorted by stars.
    Stars-per-day is an indicator only, not a quality verdict."""
    since = (datetime.now(timezone.utc) - timedelta(days=days)).date().isoformat()
    data = await fetch("https://api.github.com/search/repositories?q="
                       + quote(f"created:>{since} stars:>20")
                       + "&sort=stars&order=desc&per_page=20")
    items = []
    for r in data.get("items", []):
        created = datetime.fromisoformat(r["created_at"].replace("Z", "+00:00"))
        age = max((datetime.now(timezone.utc) - created).days, 1)
        items.append({"name": r["full_name"], "description": r.get("description"),
                      "url": r["html_url"], "created_at": r["created_at"],
                      "stars_per_day": round(r["stargazers_count"] / age, 1), "arabic_summary": arabic_summary(r["full_name"], r.get("description") or ""),
                      **repo_signals(r)})
    items.sort(key=lambda x: x["stars_per_day"], reverse=True)
    items = await add_ar(dedupe(items), ["description"])
    return {"source": "GitHub REST API", "window_days": days, "items": items}

@app.get("/robots.txt")
def robots():
    return PlainTextResponse("User-agent: *\nAllow: /\nSitemap: /sitemap.xml\n")

@app.get("/sitemap.xml")
def sitemap():
    base = os.environ.get("PUBLIC_URL", "https://ai-tech-radar-53y1.onrender.com")
    urls = "".join(f"<url><loc>{base}/{a}</loc></url>"
                   for a in ["", "#news", "#github", "#tools", "#models", "#papers", "#official"])
    return Response('<?xml version="1.0" encoding="UTF-8"?>'
                    '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">'
                    + urls + "</urlset>", media_type="application/xml")


# ---------- v3: Arabic-first, digest, trending, glossary, hardening ----------
_hits: dict = {}

@app.middleware("http")
async def hardening(request: Request, call_next):
    ip = request.client.host if request.client else "?"
    now = time.time()
    bucket = [t for t in _hits.get(ip, []) if now - t < 60]
    if len(bucket) >= 180:
        return JSONResponse({"error": "rate limit"}, status_code=429)
    bucket.append(now); _hits[ip] = bucket
    resp = await call_next(request)
    resp.headers["X-Content-Type-Options"] = "nosniff"
    resp.headers["X-Frame-Options"] = "SAMEORIGIN"
    resp.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
    return resp

ARABIC_TOPICS = {
    "الذكاء الاصطناعي": "الذكاء الاصطناعي", "تقنية": "التكنولوجيا",
    "أمن سيبراني": "الأمن السيبراني", "روبوتات": "الروبوتات",
    "هواتف": "الهواتف الذكية", "برمجة": "البرمجة والمطورين",
}

@app.get("/api/arabic")
async def arabic_news(q: str = Query("الذكاء الاصطناعي")):
    """Arabic tech news via Google News RSS (Arabic edition).
    Titles/sources/dates are the publisher's own; links go to the source."""
    topic = ARABIC_TOPICS.get(q.strip(), q.strip() or "الذكاء الاصطناعي")
    url = ("https://news.google.com/rss/search?q=" + quote(topic)
           + "&hl=ar&gl=SA&ceid=SA:ar")
    items = parse_rss(await fetch_text(url, ttl=1800), "أخبار عربية", 24)
    for it in items:  # publisher name is the title suffix after " - "
        if " - " in it["title"]:
            it["title"], it["publisher"] = it["title"].rsplit(" - ", 1)
        it["verified_official"] = False  # aggregator: publisher is the source
        it["language"] = "ar"
        it["title_ar"] = it["title"]
    return {"source": "Google News RSS (Arabic)", "topic": topic,
            "items": dedupe(items)}

@app.get("/api/trending")
async def trending():
    """Most-discussed tech stories right now (Hacker News front page)."""
    data = await fetch("https://hn.algolia.com/api/v1/search?tags=front_page&hitsPerPage=15")
    items = [{"title": h["title"], "url": h.get("url") or f"https://news.ycombinator.com/item?id={h['objectID']}",
              "published_at": h["created_at"], "source": "Hacker News",
              "points": h.get("points", 0), "comments": h.get("num_comments", 0)}
             for h in data.get("hits", [])]
    items.sort(key=lambda x: x["points"], reverse=True)
    items = await add_ar(dedupe(items), ["title"])
    return {"source": "Hacker News front page", "items": items}

@app.get("/api/glossary")
def glossary():
    """Arabic explanations of AI terms — platform explanations, not news."""
    term_ar = {"AI Agents": "وكلاء الذكاء الاصطناعي", "LLM": "النموذج اللغوي الكبير",
               "RAG": "الاسترجاع المعزّز بالتوليد", "Open Source": "مفتوح المصدر",
               "Fine-tuning": "الضبط الدقيق", "Inference": "الاستدلال",
               "Token": "التوكن", "Embedding": "التضمين",
               "CVE": "معرّف الثغرة الأمنية", "API": "الواجهة البرمجية"}
    return {"source": "شرح AI & TECH RADAR", "items":
            [{"term": k, "term_ar": term_ar.get(k, k), "arabic": v}
             for k, v in GLOSSARY.items()]}

@app.get("/api/digest")
async def digest():
    """ملخص اليوم: one call aggregating every source, errors explicit."""
    sections, errors = {}, {}
    for name, coro in [("arabic", arabic_news("الذكاء الاصطناعي")), ("official", official("")),
                       ("rising", rising(14)), ("papers", papers("artificial intelligence")),
                       ("trending", trending())]:
        try:
            sections[name] = (await coro)["items"][:5]
        except HTTPException as e:
            sections[name] = []; errors[name] = str(e.detail)
    return {"generated_at": datetime.now(timezone.utc).isoformat(),
            "note": "ملخص من عناوين المصادر الأصلية، ولا يغني عن فتح المصدر.",
            "sections": sections, "errors": errors}
