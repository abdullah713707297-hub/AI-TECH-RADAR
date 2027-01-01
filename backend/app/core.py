"""Core logic: classification, deduplication, ranking. No fabricated data."""
import re
import xml.etree.ElementTree as ET
from email.utils import parsedate_to_datetime
from urllib.parse import urlparse, urlunparse

CATEGORIES = {
    "وكلاء الذكاء الاصطناعي": ["agent", "autonomous", "crewai", "autogen"],
    "توليد الصور": ["image generation", "stable diffusion", "text-to-image"],
    "توليد الفيديو": ["video generation", "text-to-video"],
    "توليد الصوت": ["text-to-speech", "tts", "voice cloning"],
    "أدوات Termux": ["termux"],
    "أدوات Android": ["android"],
    "الأمن السيبراني الدفاعي": ["security", "vulnerability", "scanner"],
    "أدوات البرمجة": ["coding", "code assistant", "developer"],
    "نماذج لغوية": ["llm", "large language model", "gpt", "transformer"],
    "تعلم آلي": ["machine learning", "deep learning", "neural"],
    "روبوتات": ["robot", "robotics"],
    "أتمتة": ["automation", "workflow"],
    "بحث واسترجاع": ["rag", "retrieval", "search engine"],
    "عربي": ["arabic", "عربي", "العربية"],
}

GLOSSARY = {
    "AI Agents": "وكلاء ذكاء اصطناعي: برامج تنفّذ مهام متعددة الخطوات وتستخدم أدوات بإشراف المستخدم.",
    "LLM": "نموذج لغوي كبير: نموذج مدرّب على نصوص ضخمة لفهم اللغة وتوليدها.",
    "RAG": "الاسترجاع المعزّز بالتوليد: ربط النموذج بمصادر خارجية قبل الإجابة لتقليل الاختلاق.",
    "Open Source": "مفتوح المصدر: كود متاح للاطلاع والاستخدام وفق ترخيصه.",
    "Fine-tuning": "الضبط الدقيق: تدريب إضافي للنموذج على بيانات متخصصة.",
    "Inference": "الاستدلال: تشغيل النموذج المدرّب لإنتاج إجابة أو نتيجة.",
    "Token": "توكن: وحدة نصية صغيرة يعالجها النموذج اللغوي.",
    "Embedding": "التضمين: تحويل النص إلى أرقام تمثّل معناه للبحث والمقارنة.",
    "CVE": "معرّف موحّد لثغرة أمنية منشورة رسمياً.",
    "API": "واجهة برمجية تتيح للبرامج التواصل وتبادل البيانات.",
}

def arabic_summary(name: str, description: str = "") -> str:
    """Arabic explanation derived only from the source description's categories.
    Never invents facts about the project itself."""
    cats = classify(f"{name} {description or ''}")
    base = "مشروع مفتوح المصدر" if cats == ["المشاريع مفتوحة المصدر"] else "مشروع في مجال: " + "، ".join(cats)
    return base + ". التفاصيل والمتطلبات في صفحة المشروع الرسمية على GitHub."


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

def parse_rss(xml_text: str, source: str, limit: int = 10):
    items = []
    try:
        root_el = ET.fromstring(xml_text)
    except ET.ParseError:
        return items
    for it in root_el.iter("item"):
        def g(tag):
            el = it.find(tag)
            return (el.text or "").strip() if el is not None and el.text else ""
        link, title = g("link"), g("title")
        if not link or not title:
            continue
        pub = g("pubDate")
        try:
            pub_iso = parsedate_to_datetime(pub).isoformat() if pub else None
        except Exception:
            pub_iso = pub or None
        items.append({"title": title, "url": link, "published_at": pub_iso,
                      "source": source, "verified_official": True})
        if len(items) >= limit:
            break
    # Atom fallback
    if not items:
        ns = {"a": "http://www.w3.org/2005/Atom"}
        for it in root_el.findall("a:entry", ns):
            t = it.findtext("a:title", "", ns).strip()
            link_el = it.find("a:link", ns)
            link = link_el.get("href", "") if link_el is not None else ""
            if t and link:
                items.append({"title": t, "url": link,
                              "published_at": it.findtext("a:updated", None, ns),
                              "source": source, "verified_official": True})
            if len(items) >= limit:
                break
    return items

