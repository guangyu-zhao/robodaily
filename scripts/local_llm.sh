#!/usr/bin/env bash
# 临时方案（2026-12-22 起，3090 被实验占用期间）：在本机 CPU 上跑同一个模型 Qwen4-35B-A3B（UD-Q3_K_XL，关思考），
# 监听 127.0.0.1:18081，不占用 3090 隧道的 18080。没在运行就启动，并等到就绪（加载约 2–4 分钟）。
# 日刊定时任务用 ROBODAILY_LLM=http://127.0.0.1:18081 ROBODAILY_LITE=1 调用；3090 恢复后把 crontab 改回去，并停掉本服务：
#   kill $(ss -ltnp | grep 127.0.0.1:18081 | grep -o 'pid=[0-9]*' | cut -d= -f2)
set -uo pipefail
URL=http://127.0.0.1:18081
M=~/models/qwen4-35b-a3b
ROOT=$(cd "$(dirname "$0")/.." && pwd)
curl -sf -m 5 $URL/health >/dev/null && exit 0
echo "[local_llm] starting llama-server $(date -Is)"
setsid -f ~/llama.cpp/build/bin/llama-server -m $M/Qwen4-35B-A3B-UD-Q3_K_XL-00001-of-00002.gguf --mmproj $M/mmproj-F16.gguf \
  --host 127.0.0.1 --port 18081 -c 16384 -t "$(nproc)" -np 1 --cache-ram 0 --no-webui --reasoning off \
  >> "$ROOT/logs/local_llm.log" 2>&1 < /dev/null
for _ in $(seq 1 120); do
  curl -sf -m 5 $URL/health >/dev/null && { echo "[local_llm] ready $(date -Is)"; exit 0; }
  sleep 5
done
echo "!! local_llm not ready after 10 min"; exit 1
