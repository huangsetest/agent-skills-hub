#!/usr/bin/env bash
# 一键把本仓库 skills/* 安装到 WorkBuddy 用户全局技能目录
set -euo pipefail

REPO_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
DEST="${WORKBUDDY_SKILLS_DIR:-$HOME/.workbuddy/skills}"
mkdir -p "$DEST"

count=0
for skill in "$REPO_DIR"/skills/*/; do
  [ -f "$skill/SKILL.md" ] || continue
  name="$(basename "$skill")"
  rm -rf "$DEST/$name"
  cp -R "$skill" "$DEST/$name"
  echo "installed: $DEST/$name"
  count=$((count + 1))
done

echo "done: $count skill(s)"
