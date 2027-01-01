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
