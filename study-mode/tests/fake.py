"""Scripted stand-in for the models. It only knows what is in the prompt it is given.
It proves the plumbing and the rules, NOT the quality of studying or examining."""
import json
import re

SRC = re.compile(r'<source id="(S\d+)" boundary="(\w+)"[^>]*>\n(.*?)\n</source boundary="\2">', re.S)


def sentences(prompt):
    out = []
    for sid, _, text in SRC.findall(prompt):
        for x in re.split(r"(?<=[.!?])\s+", re.sub(r"\s+", " ", text)):
            if 50 <= len(x) <= 220 and len(x.split()) >= 10:
                out.append((sid, x))
    return out


def head(x):
    return " ".join(x.split()[:6])


class Fake:
    model = "fake"

    def __init__(self, learns=6, hopeless=False):
        self.calls, self.learns, self.hopeless, self.exams = [], learns, hopeless, 0

    def __call__(self, role, system, user):
        self.calls.append((role, system, user))
        return json.dumps(getattr(self, role)(user)), {"model": self.model, "in": len(user) // 4, "out": 100}

    def study(self, u):
        s = sentences(u)[: self.learns]  # deliberately misses the last questions in round 1
        return {"notes": "\n".join(x for _, x in s), "steps": [], "disagreements": [],
                "key_facts": [{"fact": x, "source": i, "quote": x} for i, x in s]}

    def examine(self, u):
        self.exams += 1
        s = sentences(u)
        if "for each topic below" in u:  # rounds 2 and 3
            failed = json.loads(u.split("\n")[1])
            found = [(tid, f["topic"], next(x for x in s if head(x[1]) == f["topic"]))
                     for tid, f in failed.items()]
        else:
            by_source = {}
            for x in s:
                by_source.setdefault(x[0], []).append(x)
            share = max(2, 8 // len(by_source))
            picked, seen = [], set()
            for group in by_source.values():
                for x in group[:share]:
                    if head(x[1]) not in seen:
                        seen.add(head(x[1]))
                        picked.append(x)
            found = [(None, head(x[1]), x) for x in picked[:8]]
        return {"questions": [
            {"topic_id": tid, "topic": t, "type": "practical" if n < 2 else "recall",
             "question": f"(set {self.exams}) Complete the sentence starting: {head(x)}",
             "answer_key": x, "quote": x} for n, (tid, t, (_, x)) in enumerate(found)]}

    def restudy(self, u):
        topics = json.loads(u.split("Topics:\n")[1].split("\n")[0])
        return {"notes": "\n".join(x for t in topics for _, x in sentences(u) if head(x) == t["topic"])}

    def answer(self, u):
        notes, qs = u.split("\n\nQUESTIONS:\n")
        out = []
        for q in json.loads(qs):
            start = q["question"].split("starting: ")[1]
            hit = next((l for l in notes.split("\n") if l.startswith(start)), None)
            out.append({"id": q["id"], "answer": "I do not know." if self.hopeless or not hit else hit})
        return {"answers": out}

    def grade(self, u):
        rows = json.loads(u.split("\n")[1])
        return {"grades": [{"id": r["id"], "score": 1 if r["answer"] == r["answer_key"] else 0,
                            "reason": "matches" if r["answer"] == r["answer_key"] else "missing"}
                           for r in rows]}
