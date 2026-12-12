#!/usr/bin/env bash
# 安装 / 更新 Nginx 配置（需要 sudo）。改完 config/nginx/robodaily.conf 后重新执行即可。
set -euo pipefail
ROOT=$(cd "$(dirname "$0")/.." && pwd)
sudo install -m 644 "$ROOT/config/nginx/robodaily.conf" /etc/nginx/conf.d/robodaily.conf
sudo nginx -t
sudo systemctl reload nginx
echo "[nginx] ok"
