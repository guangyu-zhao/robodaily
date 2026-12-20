"""Related papers and archive search.

Every paper that made an issue (top 10 + "also worth a look", daily and weekly) is embedded once from
title + abstract with a small local model (BAAI/bge-small-en-v1.5 via fastembed/ONNX, runs on the server CPU;
cached in data/emb.npz). Two outputs, both static:
  - related(): for a card, the 3 nearest papers from *other* issues, shown under the card;
  - write_search(): site/search.json (archive metadata + nearest-neighbour ids) for site/search.html,
    which does keyword search in the browser and offers "similar papers" from the precomputed neighbours.
If fastembed is not installed the page simply renders without related papers.
"""
from __future__ import annotations

import json
import re

import numpy as np

from .common import DATA, SITE

MODEL = "BAAI/bge-small-en-v1.5"
EMB = DATA / "emb.npz"
N_REL = 3
N_SEARCH = 6
_model = None


def _embedder():
    global _model
    if _model is None:
        from fastembed import TextEmbedding
        _model = TextEmbedding(MODEL, cache_dir=str(DATA / "models"))
    return _model


def corpus() -> dict[str, dict]:
    """id -> record, for every paper shown in any daily issue (top + more). Earliest issue wins."""
    out = {}
    for f in sorted(DATA.glob("*/final.json")):
        if not re.match(r"\d{4}-\d\d-\d\d$", f.parent.name):
            continue
        fin = json.loads(f.read_text())
        for kind, rows in (("top", fin["top"]), ("more", fin.get("more", []))):
            for i, r in enumerate(rows, 1):
                c, d = r["c"], r["d"]
                if c["id"] in out:
                    continue
                out[c["id"]] = {"id": c["id"], "day": fin["day"], "rank": i if kind == "top" else None,
                                "title": c["title"], "abstract": c["abstract"],
                                "score": r["s"]["total"], "tags": r["t"]["tags"],
                                "why_zh": d.get("why_zh", ""), "why_en": d.get("why_en", ""),
                                "affs": d.get("affiliations", [])[:3]}
    return out


def vectors(recs: dict[str, dict]) -> dict[str, np.ndarray]:
    cache = {}
    if EMB.exists():
        z = np.load(EMB)
        cache = dict(zip(z["ids"].tolist(), z["vecs"]))
    todo = [i for i in recs if i not in cache]
    if todo:
        texts = [recs[i]["title"] + ". " + recs[i]["abstract"][:1500] for i in todo]
        for i, v in zip(todo, _embedder().embed(texts, batch_size=32)):
            cache[i] = (v / np.linalg.norm(v)).astype(np.float32)
        ids = sorted(cache)
        np.savez(EMB, ids=np.array(ids), vecs=np.stack([cache[i] for i in ids]))
    return {i: cache[i] for i in recs if i in cache}


def _link(r: dict) -> str:
    return f"/{r['day']}/#p{r['rank']}" if r["rank"] else f"https://arxiv.org/abs/{r['id']}"


def related(ids: list[str], day: str) -> dict[str, list[dict]]:
    """For each id: up to N_REL nearest papers from other issues (title, link, issue date)."""
    try:
        recs = corpus()
        vec = vectors(recs)
    except Exception as e:  # noqa: BLE001 - optional feature
        print(f"[similar] skipped: {str(e)[:100]}", flush=True)
        return {}
    others = [i for i in vec if recs[i]["day"] != day]
    if not others:
        return {}
    M = np.stack([vec[i] for i in others])
    out = {}
    for i in ids:
        if i not in vec:
            continue
        sims = M @ vec[i]
        # 周刊的 day 为空，论文自己也在 others 里：排除自己
        best = [j for j in np.argsort(-sims) if others[j] != i][:N_REL]
        out[i] = [{"title": recs[others[j]]["title"], "url": _link(recs[others[j]]), "day": recs[others[j]]["day"],
                   "sim": round(float(sims[j]), 3)} for j in best if sims[j] > .6]
    return out


def write_search() -> int:
    recs = corpus()
    if not recs:
        return 0
    vec = vectors(recs)
    ids = [i for i in recs if i in vec]
    M = np.stack([vec[i] for i in ids])
    S = M @ M.T
    np.fill_diagonal(S, -1)
    rows = []
    for k, i in enumerate(ids):
        r = recs[i]
        nn = [ids[j] for j in np.argsort(-S[k])[:N_SEARCH] if S[k, j] > .6]
        rows.append({"id": i, "d": r["day"], "k": r["rank"], "t": r["title"], "s": round(r["score"]),
                     "g": r["tags"], "z": r["why_zh"], "e": r["why_en"], "a": r["affs"], "n": nn})
    rows.sort(key=lambda x: (x["d"], -x["s"]), reverse=True)
    (SITE / "search.json").write_text(json.dumps(rows, ensure_ascii=False, separators=(",", ":")))
    return len(rows)
