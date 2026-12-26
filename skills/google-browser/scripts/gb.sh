#!/usr/bin/env bash
set -euo pipefail
DIR="$(cd "$(dirname "$0")" && pwd)"
HOME_GB="${GB_HOME:-$HOME/.google-browser}"
PROFILE="$HOME_GB/profile"
export DISPLAY="${GB_DISPLAY:-:99}"
mkdir -p "$PROFILE"; chmod 700 "$HOME_GB"

find_chrome() {
  command -v google-chrome && return
  python3 -c 'from playwright.sync_api import sync_playwright
with sync_playwright() as p: print(p.chromium.executable_path)'
}

stop_one() { # $1 = name
  local f="$HOME_GB/$1.pid"
  [ -f "$f" ] || return 0
  local pid; pid=$(cat "$f")
  kill "$pid" 2>/dev/null || true
  for _ in $(seq 50); do kill -0 "$pid" 2>/dev/null || break; sleep 0.2; done
  rm -f "$f"
}

run_bg() { # $1 = name, rest = command
  local n=$1; shift
  nohup setsid "$@" >"$HOME_GB/$n.log" 2>&1 &
  echo $! >"$HOME_GB/$n.pid"
}

xvfb() {
  xdpyinfo >/dev/null 2>&1 && return
  run_bg xvfb Xvfb "$DISPLAY" -screen 0 1366x850x24 -nolisten tcp
  sleep 1
}

chrome() { # extra args
  stop_one chrome
  rm -f "$PROFILE"/Singleton*
  local args=(--user-data-dir="$PROFILE" --password-store=basic
    --no-first-run --no-default-browser-check --window-size=1366,850)
  [ "$(id -u)" = 0 ] && args+=(--no-sandbox)
  run_bg chrome "$(find_chrome)" "${args[@]}" "$@"
  sleep 3
}

case "${1:-}" in
setup)
  S=""; [ "$(id -u)" = 0 ] || S="sudo"
  $S apt-get update -qq
  $S apt-get install -y -qq xvfb x11vnc x11-utils novnc websockify openssl
  python3 -m pip install -q playwright 2>/dev/null || python3 -m pip install -q --break-system-packages playwright
  python3 -m playwright install --with-deps chrome || python3 -m playwright install --with-deps chromium
  ;;
login) # 登录时不开调试端口
  case "${2:-google}" in
    google) url=https://accounts.google.com/ ;;
    outlook) url="https://outlook.live.com/mail/0/" ;;
    *) echo "用法: gb.sh login google|outlook"; exit 1 ;;
  esac
  xvfb; chrome "$url"
  [ -f "$HOME_GB/vncpass" ] || openssl rand -hex 4 >"$HOME_GB/vncpass"
  chmod 600 "$HOME_GB/vncpass"
  stop_one vnc; stop_one novnc
  run_bg vnc x11vnc -display "$DISPLAY" -localhost -forever -passwd "$(cat "$HOME_GB/vncpass")" -rfbport 5900
  run_bg novnc websockify --web=/usr/share/novnc 127.0.0.1:6080 127.0.0.1:5900
  echo "打开 http://127.0.0.1:6080/vnc.html （经端口转发），VNC 密码：$(cat "$HOME_GB/vncpass")"
  ;;
start)
  stop_one novnc; stop_one vnc
  xvfb; chrome --remote-debugging-address=127.0.0.1 --remote-debugging-port=9222 about:blank
  echo "CDP: http://127.0.0.1:9222"
  ;;
check) python3 "$DIR/check.py" "${2:-all}" ;;
stop) stop_one chrome; stop_one novnc; stop_one vnc; stop_one xvfb ;;
backup)
  : "${GB_KEY:?请先设置环境变量 GB_KEY（加密口令）}"
  stop_one chrome
  tar -C "$HOME_GB" --exclude='*Cache*' --exclude='Singleton*' -czf - profile |
    openssl enc -aes-256-cbc -pbkdf2 -iter 200000 -salt -pass env:GB_KEY -out "${2:?缺少文件名}"
  chmod 600 "$2"; echo "已备份到 $2"
  ;;
restore)
  : "${GB_KEY:?请先设置环境变量 GB_KEY}"
  stop_one chrome
  tmp=$(mktemp -d "$HOME_GB/restore.XXXXXX")
  openssl enc -d -aes-256-cbc -pbkdf2 -iter 200000 -pass env:GB_KEY -in "${2:?缺少文件名}" | tar -C "$tmp" -xzf -
  rm -rf "$PROFILE"; mv "$tmp/profile" "$PROFILE"; rmdir "$tmp"; echo "已恢复"
  ;;
*) echo "用法: gb.sh setup|login [google|outlook]|start|check [google|outlook|all]|stop|backup 文件|restore 文件"; exit 1 ;;
esac
