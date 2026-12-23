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


_NUM = r"\d+(?:\.\d+)?"
_WORDS = {w: str(n) for n, w in enumerate("one two three four five six seven eight nine ten eleven twelve thirteen "
                                       "fourteen fifteen sixteen seventeen eighteen nineteen twenty".split(), 1)}
_WORDS |= {w: str(n * 10) for n, w in enumerate("thirty forty fifty sixty seventy eighty ninety".split(), 3)}
_EN_UNIT = {"k": 1e3, "thousand": 1e3, "m": 1e6, "million": 1e6, "b": 1e9, "billion": 1e9}
_EN_SCALED = rf"({_NUM})\s*(thousand|million|billion|[kKMB])\b"
_ZH_UNIT = {"千": 1e3, "万": 1e4, "百万": 1e6, "千万": 1e7, "亿": 1e8}


def nums(s: str) -> set[str]:
    """句子里的数字。只合并规范的千分位（54,000），不动相邻的两个数（2025 100）和列表（3,4）。"""
    s = re.sub(r"(?<![\d.,])\d{1,3}(?:,\d{3})+(?![\d])", lambda m: m[0].replace(",", ""), s)
    return set(re.findall(_NUM, s))


def _scaled(x: str, k: float) -> str:
    return f"{float(x) * k:.6f}".rstrip("0").rstrip(".")


def source_nums(s: str) -> set[str]:
    """原文里的数字。PDF 抽出的千分位可能带空格（580, 000 / 54 000），和相邻的两个数分不清，所以两种读法都算；
    再加上 54k / 1.2 million 的展开值，以及 one–ninety 的英文数词（中文句子里常写成阿拉伯数字）。"""
    out = nums(s)
    for m in re.findall(r"(?<![\d.,])\d{1,3}(?:(?:,\s*|\s+)\d{3})+(?!\d)(?:\.\d+)?", s):
        out.add(re.sub(r"[,\s]", "", m))
    for x, u in re.findall(_EN_SCALED, s):
        out.add(_scaled(x, _EN_UNIT[u.lower()]))
    return out | {_WORDS[w] for w in re.findall(r"[a-z]+", s.lower()) if w in _WORDS}


def unsupported(sentence: str, source: str) -> set[str]:
    """句子（中文或英文）里有、原文里没有的数字。5.4 万、54k 按 54000 核对。"""
    src, bad = source_nums(source), set()

    def zh(m):
        # 千牛、千米、万向轮 等不是数量级：原文里有这个数字本身也算
        if _scaled(m[1], _ZH_UNIT[m[2]]) not in src and not (m[3] and m[1] in src):
            bad.add(m[0])
        return " "

    rest = re.sub(rf"({_NUM})\s*(百万|千万|千|万|亿)(?=([克米瓦赫帕牛焦伏卡字比向])?)", zh, sentence)
    rest = re.sub(_EN_SCALED, lambda m: " " if _scaled(m[1], _EN_UNIT[m[2].lower()]) in src else m[0], rest)
    return bad | (nums(rest) - src)


def summarize(title: str, caption: str, text: str, url: str) -> dict:
    """最多 3 次：中英文句子里有原文没有的数字就带着"不要用这些数字"重写；仍有则标记 unchecked_numbers。"""
    src = text + " " + title + " " + caption
    out, bad = {}, set()
    for attempt in range(3):
        avoid = f"\n\nThese numbers do NOT appear in the paper text, so do not use them: {', '.join(sorted(bad))}." if bad else ""
        j = chat(url, PROMPT.format(title=title, caption=caption[:600], text=text) + avoid, SCHEMA, 900,
                 0.2 if attempt == 0 else 0.0)
        out = {k: " ".join(j[k].split()) for k in FIELDS}
        bad = unsupported(" ".join(out[k] for k in FIELDS), src)
        if not bad:
            return out
    out["unchecked_numbers"] = sorted(bad)
    return out
