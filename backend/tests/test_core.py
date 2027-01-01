import sys, unittest
sys.path.insert(0, "backend")
from app.core import classify, dedupe, normalize_url, repo_signals, search_rank

class Core(unittest.TestCase):
    def test_dedupe_ignores_tracking(self):
        items = [{"url": "https://GitHub.com/a/b/?utm=1"}, {"url": "https://github.com/a/b"}]
        self.assertEqual(len(dedupe(items)), 1)
    def test_classify(self):
        self.assertIn("AI Agents", classify("autonomous agent framework"))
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
