#!/bin/sh
# When main changes (a commit on main, or a merge or fast-forward into it), queue the back-update of every published
# study (scripts/backupdate.py queue; docs/BACKUPDATE.md). Runs in the background: git never waits for it.
[ "$(git rev-parse --abbrev-ref HEAD)" = "main" ] || exit 0
[ -n "$MECHANIST_NO_BACKUPDATE" ] && exit 0
root="$(git rev-parse --show-toplevel)"
mkdir -p "$root/runs/updates"
(
  cd "$root" && UV_CACHE_DIR="$root/../Projects/.cl_analysis/llm/runtime/cache/uv" \
    "$root/../Projects/.cl_analysis/llm/bin/uv" run --frozen python scripts/backupdate.py queue \
    --reason "main at $(git rev-parse --short HEAD)" >> "$root/runs/updates/hook.log" 2>&1 &
)
exit 0
