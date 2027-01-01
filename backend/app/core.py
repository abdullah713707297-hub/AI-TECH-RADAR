"""Core logic: classification, deduplication, ranking. No fabricated data."""
import re
from urllib.parse import urlparse, urlunparse

CATEGORIES = {
    "AI Agents": ["agent", "autonomous", "crewai", "autogen"],
    "توليد الصور": ["image generation", "stable diffusion", "text-to-image"],
    "توليد الفيديو": ["video generation", "text-to-video"],
    "توليد الصوت": ["text-to-speech", "tts", "voice cloning"],
    "أدوات Termux": ["termux"],
    "أدوات Android": ["android"],
    "الأمن السيبراني الدفاعي": ["security", "vulnerability", "scanner"],
    "أدوات البرمجة": ["coding", "code assistant", "developer"],
}

def normalize_url(url: str) -> str:
    p = urlparse(url.strip())
    return urlunparse((p.scheme.lower(), p.netloc.lower(), p.path.rstrip("/"), "", "", ""))

def dedupe(items, key="url"):
    seen, out = set(), []
    for item in items:
        k = normalize_url(str(item.get(key, ""))) or str(item.get("id", ""))
        if k and k not in seen:
            seen.add(k); out.append(item)
    return out

def classify(text: str) -> list[str]:
    t = (text or "").lower()
    hits = [name for name, keys in CATEGORIES.items() if any(k in t for k in keys)]
    return hits or ["المشاريع مفتوحة المصدر"]

def repo_signals(repo: dict) -> dict:
    """Separate indicators; stars alone never imply quality."""
    return {
        "stars": repo.get("stargazers_count", 0),
        "forks": repo.get("forks_count", 0),
        "open_issues": repo.get("open_issues_count", 0),
        "language": repo.get("language"),
        "license": (repo.get("license") or {}).get("spdx_id"),
        "last_push": repo.get("pushed_at"),
        "categories": classify(f"{repo.get('name','')} {repo.get('description') or ''}"),
    }

def search_rank(items, query):
    terms = [t for t in re.split(r"\W+", query.lower()) if t]
    def score(it):
        text = " ".join(str(it.get(k, "")) for k in ("title", "name", "description")).lower()
        return sum(text.count(t) for t in terms)
    return sorted(items, key=score, reverse=True)
