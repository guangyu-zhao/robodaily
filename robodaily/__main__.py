"""命令行：
  python -m robodaily run [--url URL]     抓取 + 初筛 + 精读 + 生成当期页面（需要模型服务）
  python -m robodaily render [DATE]       只用缓存重新排名、生成页面（改了模板或权重后用）
  python -m robodaily compare DATE         对已有的一期补做两两比较（需要模型服务），然后重新生成页面
  python -m robodaily backfill START END  回补历史各期（arXiv API 按提交时间窗口取当期论文），逐日跑完整流程
  python -m robodaily weekly [WEEK]       用该周（默认上一周）各期前 10 做周刊，WEEK 形如 2026-W49
  python -m robodaily stats               解析 Nginx 日志，更新访问统计和后台页（data/admin/index.html）
"""
import argparse

from . import pipeline
from .common import DATA


def main() -> None:
    ap = argparse.ArgumentParser(prog="robodaily")
    ap.add_argument("cmd", choices=["run", "render", "stats", "compare", "backfill", "weekly"])
    ap.add_argument("date", nargs="?")
    ap.add_argument("end", nargs="?")
    ap.add_argument("--url", help="模型服务地址（默认环境变量 ROBODAILY_LLM 或 http://127.0.0.1:18080）")
    a = ap.parse_args()
    DATA.mkdir(parents=True, exist_ok=True)
    if a.cmd == "run":
        pipeline.run(a.url)
    elif a.cmd == "compare":
        pipeline.compare_existing(a.date, a.url)
    elif a.cmd == "backfill":
        pipeline.backfill(a.date, a.end, a.url)
    elif a.cmd == "weekly":
        from . import weekly
        weekly.run(a.date, a.url)
    elif a.cmd == "stats":
        from . import stats
        stats.run()
    else:
        pipeline.rebuild(a.date)


if __name__ == "__main__":
    main()
