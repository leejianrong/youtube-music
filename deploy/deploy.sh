#!/usr/bin/env bash
# Put what is on origin/main into service on this machine. Safe to run again.
set -euo pipefail

source_repo="$(cd "$(dirname "$0")/.." && pwd)"
root="$HOME/.local/share/ymdl"
app="$root/app"

[[ -d "$app/.git" ]] || git clone "$(git -C "$source_repo" remote get-url origin)" "$app"
cd "$app"
# The only local change this copy ever holds is the updater's yt-dlp bump.
git checkout --quiet -- uv.lock
git pull --ff-only --quiet
uv sync --frozen
(cd web && npm ci && npm run build)

mkdir -p "$HOME/.config/systemd/user"
cp deploy/ymdl.service deploy/ymdl-update.service deploy/ymdl-update.timer "$HOME/.config/systemd/user/"
systemctl --user daemon-reload
systemctl --user enable ymdl.service
systemctl --user enable --now ymdl-update.timer
systemctl --user restart ymdl.service
# A pull resets yt-dlp to the committed version, so bring it current again.
systemctl --user start --no-block ymdl-update.service
echo "deployed $(git log -1 --format='%h %s')"
