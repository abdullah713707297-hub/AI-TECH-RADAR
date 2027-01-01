"""AI & TECH RADAR API — FastAPI. Public sources only; no keys required.
Serves the platform at / and JSON APIs. Admin stats need ADMIN_TOKEN env.
Run: uvicorn app.main:app --reload  (from backend/)"""
import hashlib, hmac, os, secrets, sqlite3, time
from pathlib import Path
from urllib.parse import quote
import asyncio, json, urllib.request
from fastapi import FastAPI, Header, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from pydantic import BaseModel
from .core import dedupe, repo_signals, search_rank

app = FastAPI(title="AI & TECH RADAR", version="1.0.0")
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_methods=["*"], allow_headers=["*"])
_cache: dict = {}
_sync = {"last": None, "errors": []}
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
async def github(q: str = Query("artificial intelligence"), sort: str = "stars"):
    data = await fetch(f"https://api.github.com/search/repositories?q={quote(q)}&sort={quote(sort)}&order=desc&per_page=30")
    items = [{"name": r["full_name"], "description": r.get("description"), "url": r["html_url"],
              "created_at": r["created_at"], **repo_signals(r)} for r in data.get("items", [])]
    return {"source": "GitHub REST API", "items": dedupe(items)}

@app.get("/api/news")
async def news(q: str = Query("artificial intelligence")):
    data = await fetch(f"https://hn.algolia.com/api/v1/search_by_date?query={quote(q)}&tags=story&hitsPerPage=30")
    items = [{"title": h["title"], "url": h.get("url"), "published_at": h["created_at"],
              "source": "Hacker News", "points": h.get("points", 0)} for h in data.get("hits", []) if h.get("url")]
    return {"source": "Hacker News", "items": search_rank(dedupe(items), q)}

@app.get("/api/models")
async def models(q: str = Query("")):
    data = await fetch(f"https://huggingface.co/api/models?search={quote(q)}&sort=lastModified&direction=-1&limit=30")
    return {"source": "Hugging Face API", "items": [
        {"name": m["id"], "url": f"https://huggingface.co/{m['id']}", "task": m.get("pipeline_tag"),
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
