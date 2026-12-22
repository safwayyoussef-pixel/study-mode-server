import json
import os
import sys
import tempfile
import unittest
from pathlib import Path

import httpx

sys.path[:0] = [str(Path(__file__).parent), str(Path(__file__).parent.parent / "server")]
from fake import Fake  # noqa: E402
from study_mode import server, sources  # noqa: E402
from study_mode.engine import Engine  # noqa: E402
from study_mode.llm import LLM, ModelError, cost  # noqa: E402

LINES = [f"Fact number {i} says that the {w} valve must be opened before step {i} can start."
         for i, w in enumerate("red blue green amber white black grey pink".split(), 1)]


def src(truncated=False, lines=LINES):
    return [{"id": "S1", "name": "manual.txt", "origin": "text from chat", "title": "", "date": "",
             "note": "", "truncated": truncated, "text": " ".join(lines)}]


class Rules(unittest.TestCase):
    def engine(self, **kw):
        self.fake = Fake(**kw)
        self.dir = tempfile.mkdtemp()
        return Engine(self.dir, self.fake, self.fake)

    def start(self, e, sources_=None):
        return e.start(sources_ or src(), background=False)

    def test_restudy_then_pass(self):
        s, _ = self.start(self.engine())
        self.assertEqual(s["verdict"], "PASSED")
        self.assertEqual([r["overall"] for r in s["rounds"]], [0.75, 1.0])
        self.assertEqual(s["rounds"][1]["questions"], 2)  # only the failed parts
        first = {i["question"] for i in s["rounds"][0]["items"]}
        self.assertFalse(first & {i["question"] for i in s["rounds"][1]["items"]})

    def test_three_round_limit_and_no_false_pass(self):
        e = self.engine(hopeless=True)
        s, _ = self.start(e)
        self.assertEqual((len(s["rounds"]), s["verdict"]), (3, "NOT PASSED"))
        calls = len(self.fake.calls)
        again, reused = self.start(e)  # asking again must not grant more rounds
        self.assertTrue(reused)
        self.assertEqual((again["id"], len(self.fake.calls)), (s["id"], calls))

    def test_answerer_sees_only_notes_and_questions(self):
        self.start(self.engine())
        prompts = [u for role, _, u in self.fake.calls if role == "answer"]
        self.assertNotIn("<source", prompts[0])
        self.assertNotIn("answer_key", prompts[0])
        for hidden in LINES[6:]:  # not in the notes during round 1
            self.assertNotIn(hidden, prompts[0])

    def test_answer_key_and_source_text_not_kept(self):
        e = self.engine()
        s, _ = self.start(e)
        stored = "".join(p.read_text() for p in Path(self.dir).iterdir())
        self.assertNotIn("answer_key", stored + e.report(s))
        self.assertFalse(list(Path(self.dir).glob("*.sources")))

    def test_truncated_source_never_passes(self):
        s, _ = self.start(self.engine(learns=8), src(truncated=True))
        self.assertEqual(s["verdict"], "NOT PASSED")

    def test_invented_quote_is_uncertain(self):
        e = self.engine(learns=8)
        real = self.fake.study

        def bad(u):
            d = real(u)
            d["key_facts"].append({"fact": "Made up", "source": "S1", "quote": "never written"})
            return d
        self.fake.study = bad
        s, _ = self.start(e)
        self.assertIn("unverified: Made up", e.report(s))

    def test_crash_resumes_and_keeps_round_count(self):
        e = self.engine(hopeless=True)
        real = self.fake.grade

        def boom(u):
            if len([c for c in self.fake.calls if c[0] == "grade"]) == 2:
                raise ModelError("api down")
            return real(u)
        self.fake.grade = boom
        s, _ = self.start(e)
        self.assertEqual((s["status"], len(s["rounds"])), ("error", 1))
        self.assertIn("NOT PASSED", e.report(s))
        self.fake.grade = real
        s2, reused = self.start(e)
        self.assertEqual((reused, s2["id"], len(s2["rounds"])), (True, s["id"], 3))

    def test_cancel(self):
        e = self.engine()
        real = self.fake.examine

        def stop(u):
            e.cancel.update(e.active)
            return real(u)
        self.fake.examine = stop
        s, _ = self.start(e)
        self.assertEqual((s["status"], s["verdict"]), ("cancelled", None))

    def test_daily_limit_and_bad_session_id(self):
        e = self.engine()
        e.daily_limit = 1
        self.start(e)
        with self.assertRaises(ModelError):
            self.start(e, src(lines=LINES[::-1] + ["A different source with one more sentence in it."]))
        for bad in ("../etc/passwd", "0" * 32):
            with self.assertRaises(KeyError):
                e.get(bad)


class Safety(unittest.TestCase):
    def test_private_addresses_refused(self):
        for url in ("http://127.0.0.1/", "http://169.254.169.254/latest", "http://localhost/",
                    "http://10.0.0.5/", "http://[::1]/", "file:///etc/passwd", "http://a:b@example.com/",
                    "http://example.com:22/"):
            with self.assertRaises(sources.SourceError, msg=url):
                sources.check_url(url)

    def test_redirect_to_private_refused(self):
        c = httpx.Client(transport=httpx.MockTransport(
            lambda r: httpx.Response(302, headers={"location": "http://127.0.0.1/x"})))
        with self.assertRaises(sources.SourceError):
            sources.fetch("https://github.com/", c)

    def test_local_path_needs_allowed_folder(self):
        with self.assertRaises(sources.SourceError):
            sources.load({"path": "/etc/passwd"}, None)
        with self.assertRaises(sources.SourceError):
            sources.load({"path": "/etc/passwd"}, tempfile.mkdtemp())

    def test_find_needs_two_pages(self):
        with self.assertRaises(sources.SourceError):
            sources.load({"find_query": "x", "text": "word " * 100})


class Adapters(unittest.TestCase):
    """Request shape and parsing only; no real API is contacted."""
    def run_one(self, provider, reply):
        seen = {}

        def handler(request):
            seen.update(url=str(request.url), headers=request.headers, body=json.loads(request.content))
            return httpx.Response(200, json=reply)
        llm = LLM(provider, transport=httpx.MockTransport(handler))
        os.environ[llm.key_name] = "test-key"
        try:
            return llm("study", "sys", "user"), seen
        finally:
            del os.environ[llm.key_name]

    def test_anthropic(self):
        (text, u), seen = self.run_one("anthropic", {
            "stop_reason": "end_turn", "usage": {"input_tokens": 1000000, "output_tokens": 1000000},
            "content": [{"type": "thinking", "thinking": "x"}, {"type": "text", "text": "{}"}]})
        self.assertEqual((text, seen["url"]), ("{}", "https://api.anthropic.com/v1/messages"))
        self.assertEqual(seen["headers"]["x-api-key"], "test-key")
        self.assertEqual(cost([u])["usd_estimate"], 12.0)

    def test_openai(self):
        (text, _), seen = self.run_one("openai", {
            "status": "completed", "usage": {"input_tokens": 5, "output_tokens": 5},
            "output": [{"type": "reasoning"}, {"type": "message", "content": [
                {"type": "output_text", "text": "{}"}]}]})
        self.assertEqual((text, seen["url"]), ("{}", "https://api.openai.com/v1/responses"))
        self.assertFalse(seen["body"]["store"])


class Variants(unittest.TestCase):
    def test_each_version_has_its_own_model_and_storage(self):
        os.environ["STUDY_MODE_DATA"] = tempfile.mkdtemp()
        try:
            luna, sol = server.variant_engine("luna"), server.variant_engine("sol")
        finally:
            del os.environ["STUDY_MODE_DATA"]
        for engine, model in ((luna, "gpt-6-luna"), (sol, "gpt-6.2-sol")):
            for llm in (engine.studier, engine.examiner):
                self.assertEqual((llm.model, llm.key_name), (model, "OPENAI_API_KEY"))
        self.assertNotEqual(luna.dir, sol.dir)


if __name__ == "__main__":
    unittest.main()
