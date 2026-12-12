"""命令行：
  python -m robodaily run [--url URL]     抓取 + 初筛 + 精读 + 生成当期页面（需要模型服务）
  python -m robodaily render [DATE]       只用缓存重新排名、生成页面（改了模板或权重后用）
  python -m robodaily stats               解析 Nginx 日志，更新访问统计和后台页（data/admin/index.html）
"""
import argparse

from . import pipeline
from .common import DATA


def main() -> None:
    ap = argparse.ArgumentParser(prog="robodaily")
    ap.add_argument("cmd", choices=["run", "render", "stats"])
    ap.add_argument("date", nargs="?")
    ap.add_argument("--url", help="模型服务地址（默认环境变量 ROBODAILY_LLM 或 http://127.0.0.1:18080）")
    a = ap.parse_args()
    DATA.mkdir(parents=True, exist_ok=True)
    if a.cmd == "run":
        pipeline.run(a.url)
    elif a.cmd == "stats":
        from . import stats
        stats.run()
    else:
        pipeline.rebuild(a.date)


if __name__ == "__main__":
    main()
