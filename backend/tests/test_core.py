import sys, unittest
sys.path.insert(0, "backend")
from app.core import classify, dedupe, normalize_url, repo_signals, search_rank

class Core(unittest.TestCase):
    def test_dedupe_ignores_tracking(self):
        items = [{"url": "https://GitHub.com/a/b/?utm=1"}, {"url": "https://github.com/a/b"}]
        self.assertEqual(len(dedupe(items)), 1)
    def test_classify(self):
        self.assertIn("وكلاء الذكاء الاصطناعي", classify("autonomous agent framework"))
        self.assertIn("أدوات Termux", classify("runs on termux"))
    def test_signals_separate(self):
        s = repo_signals({"stargazers_count": 10, "language": "Python", "license": {"spdx_id": "MIT"}})
        self.assertEqual((s["stars"], s["license"]), (10, "MIT"))
    def test_rank(self):
        r = search_rank([{"title": "cooking"}, {"title": "AI agent agent"}], "agent")
        self.assertEqual(r[0]["title"], "AI agent agent")
    def test_normalize(self):
        self.assertEqual(normalize_url("HTTPS://Example.com/x/?a=1"), "https://example.com/x")

if __name__ == "__main__":
    unittest.main()

class TestRss(unittest.TestCase):
    def test_parse_rss(self):
        import sys; sys.path.insert(0, "backend")
        from app.core import parse_rss
        xml = """<rss><channel><item><title>خبر رسمي</title>
        <link>https://example.com/a</link>
        <pubDate>Wed, 01 Jan 2027 10:00:00 GMT</pubDate></item></channel></rss>"""
        items = parse_rss(xml, "OpenAI")
        self.assertEqual(len(items), 1)
        self.assertTrue(items[0]["verified_official"])
        self.assertIn("2027", items[0]["published_at"])
    def test_parse_bad_xml(self):
        import sys; sys.path.insert(0, "backend")
        from app.core import parse_rss
        self.assertEqual(parse_rss("not xml", "X"), [])

class TestArabicV3(unittest.TestCase):
    def test_arabic_summary_no_invention(self):
        from app.core import arabic_summary, GLOSSARY
        self.assertIn("GitHub", arabic_summary("x/agent", "autonomous agent"))
        self.assertIn("LLM", GLOSSARY)
    def test_classify_arabic(self):
        self.assertIn("عربي", classify("arabic llm model"))


class TestTranslateV4(unittest.TestCase):
    def test_is_arabic(self):
        from app.translate import is_arabic
        self.assertTrue(is_arabic("أخبار الذكاء الاصطناعي اليوم"))
        self.assertFalse(is_arabic("OpenAI releases a new model"))
        self.assertTrue(is_arabic(""))
    def test_parse_google(self):
        from app.translate import parse_google
        data = [[["أطلقت الشركة نموذجاً جديداً", "The company released a new model", None, None, 3]], None, "en"]
        self.assertEqual(parse_google(data), "أطلقت الشركة نموذجاً جديداً")
        self.assertEqual(parse_google(None), "")
    def test_parse_mymemory(self):
        from app.translate import parse_mymemory
        self.assertEqual(parse_mymemory({"responseData": {"translatedText": "مرحباً بالعالم"}}), "مرحباً بالعالم")
        self.assertEqual(parse_mymemory({"responseData": {"translatedText": "QUERY LENGTH LIMIT EXCEEDED"}}), "")
    def test_translate_many_arabic_passthrough_and_fallback(self):
        import app.translate as tr
        orig = (tr._via_google, tr._via_argos, tr.translate_one)
        try:
            tr._via_google = lambda t: "\n@@@\n".join("ترجمة عربية" for _ in t.split("\n@@@\n"))
            tr._via_argos = lambda t: (_ for _ in ()).throw(RuntimeError())
            tr.translate_one = lambda t: (None, None)
            out = tr.translate_many(["أخبار عربية", "new model released", "another title here"])
            self.assertEqual(out["أخبار عربية"], "أخبار عربية")
            self.assertEqual(out["new model released"], "ترجمة عربية")
            self.assertEqual(out["another title here"], "ترجمة عربية")
        finally:
            tr._via_google, tr._via_argos, tr.translate_one = orig
