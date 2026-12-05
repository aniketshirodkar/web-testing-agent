#!/usr/bin/env bash
# Clean Target A v1 evaluation, unattended.
#
# Order: cold_1 starts an empty memory store; warm_1..3 continue on that store
# (the learning curve is cold_1 -> warm_3); cold_2 and cold_3 start empty;
# then naive x3 and scripted x3. The Plane database is restored before every run.
# Re-running skips finished runs. A run that dies in its first 5 steps is moved
# to <run>_failed_<n> and retried once; both stay on disk and in the report.
set -uo pipefail
cd "$(dirname "$0")/.."

export PLAYWRIGHT_BROWSERS_PATH="${PLAYWRIGHT_BROWSERS_PATH:-$HOME/Library/Caches/ms-playwright}"
URL="${URL:-http://localhost:8080}"
TAG="${TAG:-clean}"
PY="${PY:-.venv/bin/python}"
LEARN="runs/${TAG}_memory"
LOG="runs/${TAG}_rerun.log"
mkdir -p runs

log() { echo "$(date '+%Y-%m-%d %H:%M:%S') $*" | tee -a "$LOG"; }

preflight() {
  [[ -n "${XAI_API_KEY:-}" ]] || { log "XAI_API_KEY is not set"; exit 2; }
  local web api events
  web=$(docker inspect plane-app-web-1 --format '{{.Config.Image}}')
  api=$(docker inspect plane-app-api-1 --format '{{.Config.Image}}')
  events=$(docker exec plane-app-web-1 grep -o "events [0-9]*" /etc/caddy/Caddyfile)
  log "preflight web=$web api=$api caddy=$events commit=$(git rev-parse --short HEAD)"
  [[ "$web" == "${EXPECT_WEB:-plane-frontend:defects-target-a}" ]] || { log "unexpected web image"; exit 2; }
  [[ "$api" == "${EXPECT_API:-plane-backend:defects-target-a}" ]] || { log "unexpected api image"; exit 2; }
  [[ "$events" == "events 5000" ]] || { log "Caddy is not at 5000/minute; see target/README.md"; exit 2; }
}

reset_target() {
  ./target/reset.sh restore >>"$LOG" 2>&1 || { log "database restore failed"; return 1; }
  for _ in $(seq 1 30); do
    [[ "$(curl -s -o /dev/null -w '%{http_code}' "$URL/")" == "200" ]] && { sleep 5; return 0; }
    sleep 2
  done
  log "target did not answer 200 after restore"
  return 1
}

steps_in() { [[ -f "$1/trace.jsonl" ]] && wc -l <"$1/trace.jsonl" | tr -d ' ' || echo 0; }

attempt() {
  local id="$1"; shift
  reset_target || return 1
  log "start $id"
  local started=$SECONDS
  timeout 2700 "$@" >>"$LOG" 2>&1
  local code=$?
  log "end $id exit=$code steps=$(steps_in "runs/$id") seconds=$((SECONDS - started))"
  return $code
}

run_one() {
  local id="$1"; shift
  if [[ -f "runs/$id/run.json" ]]; then
    log "skip $id (already finished)"
    return 0
  fi
  attempt "$id" "$@"
  local code=$?
  if [[ $code -ne 0 && $(steps_in "runs/$id") -le 5 ]]; then
    local n=1
    while [[ -e "runs/${id}_failed_$n" ]]; do n=$((n + 1)); done
    [[ -e "runs/$id" ]] && mv "runs/$id" "runs/${id}_failed_$n"
    log "retry $id once (first attempt kept as ${id}_failed_$n)"
    attempt "$id" "$@"
    code=$?
  fi
  return $code
}

agent() {
  local id="$1" mode="$2"; shift 2
  run_one "$id" "$PY" -m agent.run --url "$URL" --mode "$mode" --live --run-id "$id" --out "runs/$id" "$@"
}

preflight

agent "${TAG}_cold_1" cold
if [[ -d "runs/${TAG}_cold_1/memory" && ! -d "$LEARN" ]]; then
  cp -R "runs/${TAG}_cold_1/memory" "$LEARN"
  log "seeded $LEARN from ${TAG}_cold_1/memory"
fi
[[ -d "$LEARN" ]] || { log "no learned store at $LEARN; warm runs would start empty"; exit 1; }
for n in 1 2 3; do
  agent "${TAG}_warm_$n" warm --memory-dir "$LEARN"
done
for n in 2 3; do
  agent "${TAG}_cold_$n" cold
done
for n in 1 2 3; do
  agent "${TAG}_naive_$n" naive
done
for n in 1 2 3; do
  run_one "${TAG}_scripted_$n" "$PY" -m eval.scripted_run "runs/${TAG}_scripted_$n" "$URL"
done
reset_target
log "done"
