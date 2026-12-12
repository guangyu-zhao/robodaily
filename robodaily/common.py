"""路径、模型服务和 JSONL 等公共工具。"""
from __future__ import annotations

import json
import urllib.request
from pathlib import Path

import requests

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data"            # data/<date>/ 每期的中间结果；data/pdfs、data/figures 是下载 / 抽取的文件（不入库）
SITE = ROOT / "site"            # 生成的静态网站（不入库）
CONFIG = ROOT / "config"
UA = {"User-Agent": "robodaily-research-crawler/0.1"}

# 模型服务（OpenAI 兼容接口，需支持 response_format JSON schema，如 llama-server）。
# 默认 18080 = 本地 3090 经 SSH 反向隧道转过来；可用环境变量 ROBODAILY_LLM 覆盖。
DEFAULT_LLM = "http://127.0.0.1:18080"


def llm_base(url: str | None = None) -> str | None:
    import os
    url = url or os.environ.get("ROBODAILY_LLM") or DEFAULT_LLM
    try:
        with urllib.request.urlopen(url + "/health", timeout=3) as r:
            return url if r.status == 200 else None
    except Exception:  # noqa: BLE001
        return None


def chat(url: str, content, schema: dict, max_tokens: int, temperature: float = 0.1) -> dict:
    """content 可以是字符串，也可以是多模态 content 列表。返回按 schema 解析好的 JSON。"""
    body = {"messages": [{"role": "user", "content": content}], "temperature": temperature, "max_tokens": max_tokens,
            "response_format": {"type": "json_object", "schema": schema}}
    r = requests.post(f"{url}/v1/chat/completions", json=body, timeout=900)
    r.raise_for_status()
    return json.loads(r.json()["choices"][0]["message"]["content"])


def read_jsonl(path: Path) -> list[dict]:
    if not path.exists():
        return []
    with open(path) as f:
        return [json.loads(line) for line in f if line.strip()]


def append_jsonl(path: Path, row: dict) -> None:
    with open(path, "a") as f:
        f.write(json.dumps(row, ensure_ascii=False) + "\n")


def pdf_path(aid: str) -> Path:
    return DATA / "pdfs" / f"{aid}.pdf"


def figure_path(aid: str) -> Path:
    return DATA / "figures" / f"{aid}.png"
