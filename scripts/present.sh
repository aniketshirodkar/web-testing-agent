#!/usr/bin/env bash
# Bring up every local service the README links to: Plane on :8080,
# the static viewer on :8765, and Twenty on :3000 when its env file exists.
# Restores the clean Plane snapshot so trial logins match the brief.
# Does not docker compose down Plane, and does not overwrite scored pack runs.
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
cd "$ROOT"

export PLAYWRIGHT_BROWSERS_PATH="${PLAYWRIGHT_BROWSERS_PATH:-$HOME/Library/Caches/ms-playwright}"

PLANE_DIR="${PLANE_DIR:-$HOME/plane-selfhost/plane-app}"
PLANE_URL="${PLANE_URL:-http://localhost:8080}"
VIEWER_PORT="${VIEWER_PORT:-8765}"
TWENTY_URL="${TWENTY_URL:-http://localhost:3000}"
PID_FILE="$ROOT/runs/.present-http.pid"
LOG_FILE="$ROOT/runs/.present-http.log"
EXPECT_WEB="${EXPECT_WEB:-plane-frontend:defects-target-a}"
EXPECT_API="${EXPECT_API:-plane-backend:defects-target-a}"

OPEN_BROWSER=1
RESTORE=1
START_TWENTY=1
START_PLANE=1

usage() {
  cat <<EOF
Usage: $0 [options]

Start Plane, restore its clean database, raise Caddy to 5000/minute,
serve this repo on :$VIEWER_PORT (viewer + pack + charts), and start
Twenty when targets/twenty/.env exists.

  --no-open      do not open browser tabs
  --no-restore   leave the live Plane database as-is
  --no-twenty    skip Twenty CRM
  --no-plane     only the static viewer (README, pack, charts)
  -h, --help     show this help

Stop the viewer later with: kill \$(cat runs/.present-http.pid)
Leave Plane and Twenty running.
EOF
}

while [[ $# -gt 0 ]]; do
  case "$1" in
    --no-open) OPEN_BROWSER=0 ;;
    --no-restore) RESTORE=0 ;;
    --no-twenty) START_TWENTY=0 ;;
    --no-plane) START_PLANE=0 ;;
    -h|--help) usage; exit 0 ;;
    *) echo "Unknown option: $1" >&2; usage >&2; exit 2 ;;
  esac
  shift
done

log() { printf '%s %s\n' "$(date '+%H:%M:%S')" "$*"; }

die() { echo "error: $*" >&2; exit 1; }

http_code() {
  curl -sS -o /dev/null -w '%{http_code}' --max-time 3 "$1" 2>/dev/null || true
}

wait_http() {
  local url="$1" want="${2:-200}" tries="${3:-60}"
  local i code
  for i in $(seq 1 "$tries"); do
    code="$(http_code "$url")"
    if [[ "$code" == "$want" ]]; then
      return 0
    fi
    sleep 2
  done
  die "$url did not return $want (last: ${code:-none})"
}

wait_docker() {
  if docker info >/dev/null 2>&1; then
    return 0
  fi
  if [[ "$(uname)" == "Darwin" ]]; then
    log "Docker is not running; starting Docker Desktop"
    open -a Docker
  else
    die "Docker daemon is not running"
  fi
  local i
  for i in $(seq 1 90); do
    if docker info >/dev/null 2>&1; then
      log "Docker is ready"
      return 0
    fi
    sleep 2
  done
  die "Docker Desktop did not become ready"
}

start_plane() {
  [[ -d "$PLANE_DIR" ]] || die "Plane compose dir not found: $PLANE_DIR"
  [[ -f "$PLANE_DIR/plane.env" ]] || die "missing $PLANE_DIR/plane.env"
  log "Starting Plane from $PLANE_DIR"
  (
    cd "$PLANE_DIR"
    set -a
    # shellcheck disable=SC1091
    . ./plane.env
    set +a
    docker compose up -d
  )
  wait_http "$PLANE_URL/" 200 90
  local web api events
  web="$(docker inspect plane-app-web-1 --format '{{.Config.Image}}')"
  api="$(docker inspect plane-app-api-1 --format '{{.Config.Image}}')"
  log "Plane web=$web api=$api"
  if [[ "$web" != "$EXPECT_WEB" || "$api" != "$EXPECT_API" ]]; then
    echo "warning: expected $EXPECT_WEB / $EXPECT_API (v1). Continuing with the running images." >&2
  fi
  events="$(docker exec plane-app-web-1 grep -o 'events [0-9]*' /etc/caddy/Caddyfile || true)"
  if [[ "$events" != "events 5000" ]]; then
    log "Raising Caddy from ${events:-unknown} to 5000/minute"
    docker exec plane-app-web-1 sh -c \
      'sed -i "s/events 300/events 5000/" /etc/caddy/Caddyfile && caddy reload --config /etc/caddy/Caddyfile'
  else
    log "Caddy already at events 5000"
  fi
  if [[ "$RESTORE" == 1 ]]; then
    log "Restoring the clean Plane snapshot"
    ./target/reset.sh restore
    wait_http "$PLANE_URL/" 200 30
    sleep 3
  fi
}

start_twenty() {
  if [[ ! -f "$ROOT/targets/twenty/.env" ]]; then
    log "Skipping Twenty: targets/twenty/.env is missing (gitignored)."
    log "  Copy it back from backup, or see targets/twenty/README.md, then re-run."
    START_TWENTY=0
    return 0
  fi
  log "Starting Twenty CRM"
  docker compose -f "$ROOT/targets/twenty/docker-compose.yml" \
    --env-file "$ROOT/targets/twenty/.env" up -d
  wait_http "$TWENTY_URL/healthz" 200 90
}

link_pack_runs() {
  mkdir -p "$ROOT/runs"
  local dir id
  shopt -s nullglob
  for dir in "$ROOT/eval/pack"/*/; do
    id="$(basename "$dir")"
    case "$id" in
      archive|__pycache__) continue ;;
    esac
    [[ -f "${dir}trace.jsonl" ]] || continue
    if [[ -e "$ROOT/runs/$id" ]]; then
      continue
    fi
    ln -s "../eval/pack/$id" "$ROOT/runs/$id"
    log "Linked runs/$id -> eval/pack/$id for the viewer menu"
  done
}

start_viewer() {
  mkdir -p "$ROOT/runs"
  if [[ "$(http_code "http://127.0.0.1:$VIEWER_PORT/viewer/")" == "200" ]]; then
    log "Viewer already serving on :$VIEWER_PORT"
    return 0
  fi
  if command -v lsof >/dev/null 2>&1 && lsof -nP -iTCP:"$VIEWER_PORT" -sTCP:LISTEN >/dev/null 2>&1; then
    die "port $VIEWER_PORT is in use by something that is not the viewer"
  fi
  local py="python3"
  [[ -x "$ROOT/.venv/bin/python" ]] && py="$ROOT/.venv/bin/python"
  log "Serving the repo at http://127.0.0.1:$VIEWER_PORT/"
  # setsid so the server survives if this script is run from a tool that
  # reaps the process group on exit. Falls back to nohup on macOS without setsid.
  if command -v setsid >/dev/null 2>&1; then
    setsid "$py" -m http.server "$VIEWER_PORT" --bind 127.0.0.1 --directory "$ROOT" \
      </dev/null >"$LOG_FILE" 2>&1 &
  else
    nohup "$py" -m http.server "$VIEWER_PORT" --bind 127.0.0.1 --directory "$ROOT" \
      </dev/null >"$LOG_FILE" 2>&1 &
  fi
  echo $! >"$PID_FILE"
  disown $! 2>/dev/null || true
  wait_http "http://127.0.0.1:$VIEWER_PORT/viewer/" 200 15
}

open_tabs() {
  [[ "$OPEN_BROWSER" == 1 ]] || return 0
  [[ "$(uname)" == "Darwin" ]] || {
    log "Open these URLs in a browser (not macOS, skipping open)"
    return 0
  }
  log "Opening Plane, viewer, pack, and charts in the default browser"
  # Do not `open` local .md files: macOS may hand them to RStudio.
  open "http://localhost:$VIEWER_PORT/eval/pack/"
  open "http://localhost:$VIEWER_PORT/viewer/?run=clean_cold_2"
  open "http://localhost:$VIEWER_PORT/eval/recall_vs_cost.png"
  open "http://localhost:$VIEWER_PORT/eval/learning_curve.png"
  if [[ "$START_PLANE" == 1 ]]; then
    open "$PLANE_URL"
  fi
  if [[ "$START_TWENTY" == 1 ]]; then
    open "$TWENTY_URL"
  fi
}

if [[ "$START_PLANE" == 1 || "$START_TWENTY" == 1 ]]; then
  wait_docker
fi
if [[ "$START_PLANE" == 1 ]]; then
  start_plane
fi
if [[ "$START_TWENTY" == 1 ]]; then
  start_twenty
fi
link_pack_runs
start_viewer
open_tabs

cat <<EOF

Ready. Local README links:

  Plane          $PLANE_URL
  Viewer         http://localhost:$VIEWER_PORT/viewer/?run=clean_cold_2
  Pack index     http://localhost:$VIEWER_PORT/eval/pack/
  Charts         http://localhost:$VIEWER_PORT/eval/recall_vs_cost.png
                 http://localhost:$VIEWER_PORT/eval/learning_curve.png
  Trial doc      $ROOT/docs/trial.md
EOF
if [[ "$START_TWENTY" == 1 ]]; then
  echo "  Twenty         $TWENTY_URL"
else
  echo "  Twenty         skipped"
fi
cat <<EOF

Trial accounts are in brief/product-brief.md (Plane) and
targets/twenty/product-brief.md (Twenty).

Viewer process: $( [[ -f "$PID_FILE" ]] && echo "pid $(cat "$PID_FILE")" || echo "already running" )
Stop it with:   kill \$(cat runs/.present-http.pid)
Leave Plane and Twenty up.
EOF
