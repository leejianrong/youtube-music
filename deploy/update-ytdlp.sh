#!/usr/bin/env bash
# Upgrade yt-dlp in the running copy of ymdl. The new version stays only if a real
# download still works with it; otherwise the old one is put back.
set -euo pipefail
cd "$(dirname "$0")/.."

status="${YMDL_ROOT:?}/data/ytdlp-update.status"
backup="$YMDL_ROOT/data/uv.lock.before-update"
mkdir -p "$YMDL_ROOT/data"

version() { uv run --no-sync python -c 'from yt_dlp.version import __version__; print(__version__)'; }

fail() {
    cp "$backup" uv.lock
    uv sync --frozen
    echo "failed: $1" | tee "$status" >&2
    exit 1
}

before=$(version)
cp uv.lock "$backup"
uv lock --upgrade-package yt-dlp && uv sync --frozen || fail "could not install a newer yt-dlp"
after=$(version)

if [[ "$before" != "$after" ]]; then
    YMDL_NETWORK_TESTS=1 uv run --no-sync pytest -q -m network ||
        fail "yt-dlp $after did not pass the download tests; still on $before"
    systemctl --user restart ymdl
fi
echo "ok: $after" | tee "$status"
