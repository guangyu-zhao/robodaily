"""Pairwise ranking: the model compares two papers at a time, Bradley-Terry turns the votes into a ranking.

Why: asked for absolute 1-5 scores, the model puts almost everything at 3-4, so the ranking ends up
decided by team / open-source / heat. Comparing two papers side by side is a much easier judgement
and gives a stable order within a day (or a week).

- Pairs: every paper meets K random opponents (seeded by the issue key, so reruns pick the same pairs).
- Each pair is asked in both orders; if the two answers disagree the pair counts as a tie
  (this cancels the model's position bias).
- Votes are cached in data/<key>/pairs.jsonl, so reruns and re-renders do not call the model again.
- Bradley-Terry strengths are fitted with the MM algorithm plus a weak prior (one virtual tie
  against an average paper), then turned into a 0-1 percentile within the pool.
"""
from __future__ import annotations

import random
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from .common import append_jsonl, chat, read_jsonl

K_OPP = 12   # opponents per paper

PROMPT = """You are a senior robot-learning researcher choosing what to read today.
Compare two new papers and decide which one a robot-learning / embodied-AI researcher would get more out of reading.
Judge substance only: how new the core idea is, how much it could change what others build or measure,
and how strong the evidence is (real robots, breadth of tasks, strong baselines, ablations).
Ignore author or institution fame, popularity, and writing style.

Paper A
Title: {a_title}
Abstract: {a_abs}
Experiments: {a_ev}

Paper B
Title: {b_title}
Abstract: {b_abs}
Experiments: {b_ev}

Return JSON: {{"winner": "A" or "B", "reason": at most 25 words}}"""

SCHEMA = {"type": "object", "properties": {"winner": {"type": "string", "enum": ["A", "B"]},
                                           "reason": {"type": "string", "maxLength": 200}},
          "required": ["winner", "reason"]}


def _card(c: dict, d: dict) -> dict:
    return {"title": c["title"], "abs": " ".join(c["abstract"].split())[:1400], "ev": d.get("evidence", "")}


def pairs_for(ids: list[str], key: str, k: int = K_OPP) -> list[tuple[str, str]]:
    """Each id gets about k distinct opponents; deterministic for a given key."""
    rng = random.Random(key)
    ids = sorted(ids)
    n = len(ids)
    if n < 2:
        return []
    if n - 1 <= k:
        return [(ids[i], ids[j]) for i in range(n) for j in range(i + 1, n)]
    seen, out = set(), []
    deg = {i: 0 for i in ids}
    for _ in range(k * 4):
        order = ids[:]
        rng.shuffle(order)
        order.sort(key=lambda x: deg[x])
        for a in order:
            if deg[a] >= k:
                continue
            cands = [b for b in ids if b != a and deg[b] < k and (min(a, b), max(a, b)) not in seen]
            if not cands:
                continue
            b = min(cands, key=lambda x: (deg[x], rng.random()))
            seen.add((min(a, b), max(a, b)))
            out.append((min(a, b), max(a, b)))
            deg[a] += 1
            deg[b] += 1
        if all(v >= k for v in deg.values()):
            break
    return out


def compare_all(items: dict[str, tuple[dict, dict]], key: str, path: Path, url: str, k: int = K_OPP) -> list[dict]:
    """items: id -> (candidate, deep review). Returns all cached + new votes."""
    done = read_jsonl(path)
    have = {(r["a"], r["b"]) for r in done}
    todo = [(a, b) for a, b in pairs_for(list(items), key, k) for (a, b) in ((a, b), (b, a)) if (a, b) not in have]
    if todo:
        print(f"[rank] {key}: {len(todo)} comparisons ({len(done)} cached)", flush=True)

    def job(ab):
        a, b = ab
        ca, cb = _card(*items[a]), _card(*items[b])
        try:
            r = chat(url, PROMPT.format(a_title=ca["title"], a_abs=ca["abs"], a_ev=ca["ev"],
                                        b_title=cb["title"], b_abs=cb["abs"], b_ev=cb["ev"]), SCHEMA, 120, 0.0)
            return {"a": a, "b": b, "winner": a if r["winner"] == "A" else b, "reason": r["reason"]}
        except Exception as e:  # noqa: BLE001
            print(f"  compare fail {a} vs {b}: {str(e)[:80]}", flush=True)
            return None

    with ThreadPoolExecutor(2) as ex:
        for i, r in enumerate(ex.map(job, todo), 1):
            if r:
                done.append(r)
                append_jsonl(path, r)
            if i % 100 == 0:
                print(f"  compare {i}/{len(todo)}", flush=True)
    return done


def bradley_terry(ids: list[str], votes: list[dict], iters: int = 200) -> dict[str, float]:
    """Outcome per unordered pair = average over the two orders (1, 0.5 or 0). Returns strength per id."""
    by_pair: dict[tuple[str, str], list[float]] = {}
    for v in votes:
        if v["a"] not in ids or v["b"] not in ids:
            continue
        lo, hi = sorted((v["a"], v["b"]))
        by_pair.setdefault((lo, hi), []).append(1.0 if v["winner"] == lo else 0.0)
    wins = {i: 0.5 for i in ids}              # prior: one virtual tie against an average (strength 1) paper
    games: dict[str, list[tuple[str, float]]] = {i: [] for i in ids}
    for (lo, hi), outs in by_pair.items():
        s = sum(outs) / len(outs)
        wins[lo] += s
        wins[hi] += 1 - s
        games[lo].append((hi, 1.0))
        games[hi].append((lo, 1.0))
    p = {i: 1.0 for i in ids}
    for _ in range(iters):
        new = {}
        for i in ids:
            den = sum(n / (p[i] + p[j]) for j, n in games[i]) + 1.0 / (p[i] + 1.0)  # + prior game
            new[i] = wins[i] / den if den else p[i]
        g = (sum(new.values()) / len(new)) or 1.0
        p = {i: v / g for i, v in new.items()}
    return p


def percentiles(strength: dict[str, float]) -> dict[str, float]:
    """0 = weakest in the pool, 1 = strongest (ties share the average rank)."""
    order = sorted(strength, key=strength.get)
    n = len(order)
    if n == 1:
        return {order[0]: .5}
    return {i: r / (n - 1) for r, i in enumerate(order)}
