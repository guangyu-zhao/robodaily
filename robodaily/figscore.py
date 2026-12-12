"""主图设计质量打分（视觉模型，移植自 RoboFig 的 score.py）：6 个维度各 1–5 分，加权映射到 0–100。"""
from __future__ import annotations

import base64
import io
from pathlib import Path

from PIL import Image

from .common import chat

MAX_SIDE = 768

DIMS = {
    "substance": ("Visual substance", "Does it show real, concrete content of the work — robots, scenes, renders, results, data — rather than only abstract boxes, icons and text?",
                  "1 = only abstract boxes, arrows, icons or text; 3 = some real imagery or results next to schematic parts; "
                  "5 = rich, substantial real imagery and results that visibly demonstrate what the work achieves"),
    "clarity": ("Message clarity", "Within 5 seconds, can a reader tell what the paper does or shows?",
                "1 = no clear point, the key idea cannot be found; 3 = the idea is there but takes effort to dig out; "
                "5 = the core idea or effect is obvious at a glance"),
    "hierarchy": ("Visual hierarchy", "Is there a clear focal point and reading order?",
                  "1 = everything has equal weight, arrows everywhere, no entry point; 3 = a reading order exists but "
                  "several elements compete; 5 = one dominant subject and an effortless reading path"),
    "craft": ("Craft & polish", "Are color, alignment, typography and spacing deliberate and consistent?",
              "1 = pasted screenshots, clashing colors, misaligned or blurry text; 3 = tidy but generic, default-looking; "
              "5 = a purposeful palette, precise alignment, consistent style, clearly designed with care"),
    "readability": ("Readability", "Shrunk to one column width, are the text and key details still legible?",
                    "1 = lots of tiny text, low contrast, crucial details too small; 3 = mostly legible with some tiny "
                    "labels; 5 = little, large text and key details enlarged or zoomed in"),
    "appeal": ("Appeal & memorability", "Would it make a researcher want to read the paper? Is it memorable?",
               "1 = bland, interchangeable with many papers; 3 = pleasant but unremarkable; "
               "5 = impressive, striking visuals (e.g. compelling real results) or a clever way of showing the idea that sticks in memory"),
}
# 校准（2026-12-10，30 对）：人更偏好画面丰富、有真实图像和结果的图；单看"清晰"、"可读性"与人的选择几乎无关
WEIGHTS = {"substance": 0.30, "appeal": 0.30, "craft": 0.20, "hierarchy": 0.10, "clarity": 0.10, "readability": 0.0}  # 可读性仍打分展示，但和人的选择反相关，不计入总分

RUBRIC_PROMPT = """You are a strict senior reviewer of scientific figure design. Below is the FIRST figure (the "teaser") of a research paper.
Paper title: {title}

Rate the figure's design on six dimensions, 1–5 each. Be critical and use the full scale: a typical paper figure is a 3;
give 5 only to figures that would stand out among the best of a top venue, and 1–2 to figures with real problems.
Judge the design, not the research.

{dims}

For each dimension write one short, specific reason (under 20 words) and then the score."""



def _dims_text() -> str:
    return "\n".join(f"- {k} ({n}): {q}\n  {lv}" for k, (n, q, lv) in DIMS.items())


RUBRIC_SCHEMA = {
    "type": "object",
    "properties": {k: {"type": "object", "properties": {
        "reason": {"type": "string", "maxLength": 160},
        "score": {"type": "integer", "minimum": 1, "maximum": 5}}, "required": ["reason", "score"]} for k in DIMS},
    "required": list(DIMS),
}


def total(s: dict) -> float:
    return round((sum(WEIGHTS[k] * s[k] for k in DIMS if k in s) - 1) / 4 * 100, 1)


def _encode(path: Path) -> str:
    im = Image.open(path).convert("RGB")
    im.thumbnail((MAX_SIDE, MAX_SIDE))
    buf = io.BytesIO()
    im.save(buf, format="JPEG", quality=90)
    return base64.b64encode(buf.getvalue()).decode()


def score_figure(image: Path, title: str, url: str) -> float:
    img = {"type": "image_url", "image_url": {"url": "data:image/jpeg;base64," + _encode(image)}}
    res = chat(url, [img, {"type": "text", "text": RUBRIC_PROMPT.format(title=title, dims=_dims_text())}], RUBRIC_SCHEMA, 500)
    return total({k: res[k]["score"] for k in DIMS})
