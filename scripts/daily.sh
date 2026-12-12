#!/usr/bin/env bash
# 每天跑一期（crontab：北京时间 09:30 = 01:30 UTC，arXiv 美东 20:00 公布之后）。日志：logs/daily.log
# arXiv 周六、周日不公布：RSS 仍是上一期，run 会命中缓存，只重新生成页面。
# 模型服务（3090）不在线时跳过，下次再跑。
set -uo pipefail
ROOT=$(cd "$(dirname "$0")/.." && pwd); cd "$ROOT"
mkdir -p logs
echo "== $(date -Is) start"
.venv/bin/python -W ignore -m robodaily run || echo "!! run failed"
echo "== $(date -Is) done"
