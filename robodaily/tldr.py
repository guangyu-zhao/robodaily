"""三句话读懂论文（问题 / 方法 / 结果，中英各一份），带数字核对：句子里出现论文前几页没有的数字就重写。"""
from __future__ import annotations

import re
from pathlib import Path

from .common import chat

MAX_CHARS = 7000  # 约两三页：摘要 + 引言（引言末尾通常是贡献列表）

PROMPT = """Below is the beginning (abstract and introduction) of a research paper, plus the caption of its first figure.
Write exactly three sentences that let a busy researcher grasp the paper in 15 seconds:

1. problem — the concrete problem or gap it tackles and why it matters (no generic "X is important" openers).
2. idea — the key idea or method that sets it apart; name the method if it has a name.
3. result — the strongest concrete evidence it gives (tasks, real robot vs. simulation, numbers such as success rate or speed-up). Use only facts stated in the text; never invent numbers.

Rules: each sentence at most 35 words, plain language, no hype words (novel, groundbreaking, state-of-the-art unless quantified), do not start with "This paper" or "The authors".
Then give the same three sentences in natural Simplified Chinese (each at most 60 characters; keep method names and acronyms in English).
Return JSON {{"problem": "...", "idea": "...", "result": "...", "problem_zh": "...", "idea_zh": "...", "result_zh": "..."}}.

Title: {title}
Figure 1 caption: {caption}

Paper text:
{text}"""

FIELDS = ["problem", "idea", "result", "problem_zh", "idea_zh", "result_zh"]
SCHEMA = {"type": "object", "properties": {k: {"type": "string", "maxLength": 300} for k in FIELDS}, "required": FIELDS}


def paper_text(pdf: Path) -> str:
    """前 3 页正文：修复断词、合并空白、从 Abstract 开始（跳过作者与单位）。"""
    import pymupdf
    with pymupdf.open(pdf) as d:
        t = "".join(d[i].get_text() for i in range(min(3, len(d))))
    t = re.sub(r"-\n(?=[a-z])", "", t)
    t = re.sub(r"[ \t]*\n[ \t]*", " ", t)
    t = re.sub(r"\s{2,}", " ", t)
    m = re.search(r"\b(Abstract|ABSTRACT)\b", t)
    if m and m.start() < 3000:
        t = t[m.start():]
    return t[:MAX_CHARS]


def nums(s: str) -> set[str]:
    s = re.sub(r"(?<=\d)[,\s  ]+(?=\d{3}\b)", "", s)  # 580, 000 / 54 000 -> 580000
    return set(re.findall(r"\d+(?:\.\d+)?", s.replace(",", "")))


def summarize(title: str, caption: str, text: str, url: str) -> dict:
    """最多 3 次：英文句子里有原文没有的数字就带着"不要用这些数字"重写；仍有则标记 unchecked_numbers。"""
    src = nums(text + " " + title + " " + caption)
    out, bad = {}, set()
    for attempt in range(3):
        avoid = f"\n\nThese numbers do NOT appear in the paper text, so do not use them: {', '.join(sorted(bad))}." if bad else ""
        j = chat(url, PROMPT.format(title=title, caption=caption[:600], text=text) + avoid, SCHEMA, 900,
                 0.2 if attempt == 0 else 0.0)
        out = {k: " ".join(j[k].split()) for k in FIELDS}
        bad = nums(" ".join(out[k] for k in ("problem", "idea", "result"))) - src
        if not bad:
            return out
    out["unchecked_numbers"] = sorted(bad)
    return out
