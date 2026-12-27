#!/bin/bash
# Sandbox module for ralph.sh
# Sandbox resources, the between-iterations cleanup hook, and a timeout helper.
# Dependencies: constants.sh

ITERATION_HOOK_PATH=".agent/hooks/after-iteration.sh"
ITERATION_HOOK_TIMEOUT=60

# Run a command, killing it after SECONDS. Returns the command's status
# (143 when the timeout killed it). The watchdog takes its sleep down with it,
# and a trapped Ctrl+C doesn't abandon the command.
# Usage: run_with_timeout 5 sbx version
run_with_timeout() {
  local seconds="$1"
  shift
  "$@" &
  local pid=$!
  (
    sleep "$seconds" &
    local sleep_pid=$!
    trap 'kill "$sleep_pid" 2>/dev/null; exit 0' TERM
    wait "$sleep_pid"
    kill "$pid" 2>/dev/null
  ) >/dev/null 2>&1 &
  local watchdog=$!
  local status
  while :; do
    status=0
    wait "$pid" 2>/dev/null || status=$?
    if [ "$status" -gt 128 ] && kill -0 "$pid" 2>/dev/null; then
      continue
    fi
    break
  done
  kill "$watchdog" 2>/dev/null || true
  wait "$watchdog" 2>/dev/null || true
  return "$status"
}

# Flags that size a new sandbox, from RALPH_MEMORY / RALPH_CPUS.
# Prints " --memory X --cpus N" (leading space) or nothing.
# Usage: flags=$(sbx_resource_flags)
sbx_resource_flags() {
  local flags=""
  if [ -n "${RALPH_MEMORY:-}" ]; then
    flags="$flags --memory $(printf '%q' "$RALPH_MEMORY")"
  fi
  if [ -n "${RALPH_CPUS:-}" ]; then
    flags="$flags --cpus $(printf '%q' "$RALPH_CPUS")"
  fi
  printf '%s' "$flags"
}

# Note that --memory/--cpus only apply when a sandbox is created.
# Usage: warn_resources_need_recreate "$sandbox_name"
warn_resources_need_recreate() {
  local sandbox_name="$1"
  [ -n "$(sbx_resource_flags)" ] || return 0
  echo -e "  ${Y}Note:${R} --memory/--cpus only apply when the sandbox is created; ${Y}$sandbox_name${R} already exists."
  echo -e "  ${D}To resize it, remove it first (this deletes anything stored inside it): sbx rm $sandbox_name${R}"
  echo ""
}

# Run the project's cleanup hook inside the sandbox, if the project has one.
# The agent session has already exited, so name-based kills can't hit it.
# Never fails the loop; prints a one-line result.
# Usage: run_iteration_hook "$sandbox_name" "$project_dir"
run_iteration_hook() {
  local sandbox_name="$1"
  local project_dir="$2"
  local status=0

  [ -f "$project_dir/$ITERATION_HOOK_PATH" ] || return 0

  # The inner timeout stops the hook inside the sandbox too, not just the
  # local sbx client, so it can't overlap the next iteration.
  run_with_timeout "$ITERATION_HOOK_TIMEOUT" \
    sbx exec -w "$project_dir" "$sandbox_name" bash -c \
    'if command -v timeout >/dev/null 2>&1; then exec timeout "$1" bash "$0"; else exec bash "$0"; fi' \
    "$ITERATION_HOOK_PATH" "$((ITERATION_HOOK_TIMEOUT - 5))" \
    >/dev/null 2>&1 || status=$?

  if [ "$status" = "0" ]; then
    echo -e "  ${D}🧹 Cleanup hook: ok${R}"
  else
    echo -e "  ${Y}🧹 Cleanup hook failed (exit $status)${R} ${D}$ITERATION_HOOK_PATH${R}"
  fi
}
