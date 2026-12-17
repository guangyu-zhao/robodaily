#!/usr/bin/env bash
# 每天跑一期（crontab：北京时间 10:00 = 02:00 UTC，arXiv 美东 20:00 公布约 1 小时后，留出余量）。日志：logs/daily.log
# arXiv 周六、周日不公布：RSS 仍是上一期，已经发布过的一期不会重跑（只在周末顺便出周刊）。
# 模型服务（3090）不在线时跳过，下次再跑。
set -uo pipefail
ROOT=$(cd "$(dirname "$0")/.." && pwd); cd "$ROOT"
mkdir -p logs
echo "== $(date -Is) start"
.venv/bin/python -W ignore -m robodaily run || echo "!! run failed"
# 可选的本地步骤（promo/ 不入库）：新一期出刊后生成小红书图组和文案初稿，放到后台 /admin/xhs/
[ -x promo/xhs/auto.sh ] && { bash promo/xhs/auto.sh || echo "!! xhs failed"; }
# 论文 PDF 只在出刊当天用（精读、抽主图），保留一周给回补 / 重跑，更早的删掉（需要时可从 arXiv 重新下载）
find data/pdfs -maxdepth 1 -name '*.pdf' -mtime +7 -delete 2>/dev/null
echo "== $(date -Is) done"
