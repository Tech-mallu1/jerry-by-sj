"""Reinforcement learning, kept small and safe: for each task Jerry has several ways to do it. Every try is scored (+1 worked, -1 failed,
and what you say afterwards: "good job" / "that was wrong").  It mostly uses the best-scoring way, and now and then tries another one
(epsilon-greedy bandit, epsilon shrinks as it learns).  Risky tasks are never explored: they always use the first, safest way."""
import json
import os
import random

RISKY = {"send", "pay", "delete", "submit", "apply", "shutdown", "message"}


class Bandit:
    def __init__(self, path=None, rng=None):
        self.path = path
        self.rng = rng or random.Random()
        self.q = {}                      # task -> method -> [total reward, tries]
        self.last = None
        if path:
            try:
                with open(path, encoding="utf-8") as f: self.q = json.load(f)
            except Exception:
                self.q = {}

    def _save(self):
        if self.path:
            try:
                with open(self.path, "w", encoding="utf-8") as f: json.dump(self.q, f)
            except Exception:
                pass

    def stats(self, task, method):
        t, n = self.q.get(task, {}).get(method, [0.0, 0])
        return t, n

    def choose(self, task, methods, risky=None):
        """methods[0] is the safest/default way."""
        if risky is None:
            risky = any(w in task for w in RISKY)
        if risky or len(methods) == 1:
            self.last = (task, methods[0]); return methods[0]
        tries = sum(self.stats(task, m)[1] for m in methods)
        eps = max(0.05, 0.3 / (1 + tries / 10.0))
        if self.rng.random() < eps:
            m = self.rng.choice(methods)
        else:
            m = max(methods, key=lambda x: (self.stats(task, x)[0] / self.stats(task, x)[1]) if self.stats(task, x)[1] else 0.0)
        self.last = (task, m)
        return m

    def reward(self, r, task=None, method=None):
        if task is None:
            if not self.last: return False
            task, method = self.last
        slot = self.q.setdefault(task, {}).setdefault(method, [0.0, 0])
        slot[0] += r; slot[1] += 1
        self._save()
        return True

    def best(self, task):
        ms = self.q.get(task, {})
        if not ms: return None
        return max(ms, key=lambda m: ms[m][0] / ms[m][1] if ms[m][1] else -9)


import re as _re


def feedback(text):
    """'good job' -> +1, 'that was wrong' -> -1, else 0."""
    t = (text or "").lower()
    if _re.search(r"\b(?:good job|well done|that worked|perfect|correct|thanks jerry|nice one)\b", t): return 1
    if _re.search(r"\b(?:that was wrong|wrong|that didn'?t work|not that|bad job|incorrect)\b", t): return -1
    return 0
