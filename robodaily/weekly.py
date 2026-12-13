"""Weekly issue: the top 10 of each daily issue of an ISO week, compared head to head again.

Pool = top 10 of every daily issue announced in that week (Mon-Fri), so up to 50 papers.
They meet each other in a fresh round of pairwise comparisons (cached in data/weekly/<week>/pairs.jsonl);
the weekly score is the daily formula with the quality half re-based on the weekly percentile.
Output: site/weekly/<week>/index.html (e.g. 2026-W50).

The daily cron calls maybe_run() on mornings without a new daily issue (Saturday, Beijing time),
which builds last week's issue once.
"""
from __future__ import annotations

import json
from collections import Counter
from datetime import date as Date, timedelta

from .common import DATA, llm_base, read_jsonl
from . import pipeline
from .rank import bradley_terry, compare_all, percentiles

K_WEEK = 14


def _week_days(week: str) -> list[str]:
    y, w = week.split("-W")
    mon = Date.fromisocalendar(int(y), int(w), 1)
    return [(mon + timedelta(days=i)).isoformat() for i in range(5)]


def last_week(today: Date | None = None) -> str:
    """On Sat/Sun: the week that just ended (this ISO week); on weekdays: the previous ISO week."""
    today = today or Date.today()
    d = today if today.weekday() >= 5 else today - timedelta(days=today.weekday() + 1)
    y, w, _ = d.isocalendar()
    return f"{y}-W{w:02d}"


def pool(week: str) -> list[dict]:
    rows = []
    for day in _week_days(week):
        f = DATA / day / "final.json"
        if not f.exists():
            continue
        fin = json.loads(f.read_text())
        tri = {r["id"]: r for r in read_jsonl(DATA / day / "triage.jsonl")}
        for r in fin["top"]:
            r["day"] = day
            r["t"] = tri.get(r["c"]["id"], r["t"])
            rows.append(r)
    return rows


def run(week: str | None = None, url: str | None = None) -> bool:
    week = week or last_week()
    rows = pool(week)
    days = sorted({r["day"] for r in rows})
    if len(days) < 3:
        print(f"[weekly] {week}: only {len(days)} daily issues, skip", flush=True)
        return False
    url = llm_base(url)
    if not url:
        raise SystemExit("[robodaily] 模型服务不在线")
    wd = DATA / "weekly" / week
    wd.mkdir(parents=True, exist_ok=True)
    items = {r["c"]["id"]: (r["c"], r["d"]) for r in rows}
    votes = compare_all(items, week, wd / "pairs.jsonl", url, K_WEEK)
    pct = percentiles(bradley_terry(list(items), votes))
    ranked = []
    for r in rows:
        s = pipeline.final_score(r["c"], r["t"], r["d"], pct.get(r["c"]["id"]))
        ranked.append({**r, "s": s})
    ranked.sort(key=lambda r: -r["s"]["total"])
    top, more, ndiff = [], [], 0
    for r in ranked:
        is_diff = r["t"]["relevance"] == "diffusion"
        if len(top) < pipeline.TOP_N and not (is_diff and ndiff >= pipeline.MAX_DIFFUSION):
            top.append(r)
            ndiff += is_diff
        else:
            more.append(r)
    tc = Counter(t for r in rows for t in r["t"]["tags"])
    stats = {"n_all": len(rows), "n_days": len(days), "range": f"{days[0][5:]} – {days[-1][5:]}",
             "n_rel": len(rows), "n_deep": len(rows), "topics": tc.most_common(6)}
    (wd / "final.json").write_text(json.dumps({"week": week, "stats": stats, "top": top, "more": more[:10]},
                                              ensure_ascii=False, indent=1))
    pipeline.render(days[-1], top, more[:10], stats, week=week)
    print(f"[weekly] {week}: {len(rows)} papers from {len(days)} issues -> top {len(top)}", flush=True)
    return True


def maybe_run(url: str | None = None) -> None:
    """Build last week's issue once (called by the daily cron on days without a new daily issue)."""
    week = last_week()
    if (DATA / "weekly" / week / "final.json").exists():
        return
    run(week, url)
