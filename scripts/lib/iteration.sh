#!/bin/bash
# Iteration outcome module for ralph.sh
# Decides whether an agent run failed and which summary can be trusted.
# Dependencies: constants.sh, notify.sh, display.sh, timing.sh (git for iteration_commits)

# Exit code sbx reported at the end of the stream, on its own line
# ("error: agent exited with code N"). Only sbx's line near the end counts,
# so the agent quoting the phrase in a command or message doesn't.
# Prints the last non-zero code, or nothing when none was reported.
# Usage: code=$(agent_exit_status_from_output "$output")
agent_exit_status_from_output() {
  local output="$1"
  printf '%s\n' "$output" \
    | tail -n 20 \
    | LC_ALL=C tr -d '\r' \
    | grep -E '^[^[:alnum:]]*(error: )?agent exited with code [0-9]+' \
    | grep -oE 'agent exited with code [0-9]+' \
    | grep -oE '[0-9]+$' \
    | grep -v '^0$' \
    | tail -1 || true
}

# Exit status for an iteration: the code sbx reported for the agent when
# there is one (script/sbx may not pass it through unchanged), otherwise the
# captured process status.
# Usage: status=$(iteration_exit_status "$captured_status" "$output")
iteration_exit_status() {
  local captured="${1:-0}"
  local output="$2"
  local reported

  reported=$(agent_exit_status_from_output "$output")
  echo "${reported:-$captured}"
}

# Human-readable name for a process exit status. Shells report a signal as
# 128+N; macOS script(1) reports the bare signal number when its child dies.
# Usage: signal_name 143  # -> "SIGTERM"
signal_name() {
  case "$1" in
    2|130) echo "SIGINT" ;;
    9|137) echo "SIGKILL" ;;
    15|143) echo "SIGTERM" ;;
    *) echo "" ;;
  esac
}

# Describe a failed exit status, e.g. "agent exited 143 (SIGTERM)".
# Usage: describe_exit_status 143
describe_exit_status() {
  local status="$1"
  local name
  name=$(signal_name "$status")
  if [ -n "$name" ]; then
    echo "agent exited $status ($name)"
  else
    echo "agent exited $status"
  fi
}

# Succeeds when the stream's last "result" event was followed by more agent
# activity, so the result is an intermediate turn (e.g. "Waiting for the
# suite.") rather than the agent's final message.
# Usage: if result_is_stale "$raw_output_file"; then ...
result_is_stale() {
  local file="$1"
  local last_result

  [ -f "$file" ] || return 1
  last_result=$(grep -n '"type":"result"' "$file" 2>/dev/null | tail -1 | cut -d: -f1)
  [ -n "$last_result" ] || return 1

  tail -n +$((last_result + 1)) "$file" 2>/dev/null \
    | grep -qE '"type":"assistant"|"type":"tool_use"'
}

# Succeeds when the stream ends with a final result the agent finished:
# a last "result" event that isn't stale and isn't an error.
# Usage: if has_final_result "$raw_output_file"; then ...
has_final_result() {
  local file="$1"
  local last_result

  [ -f "$file" ] || return 1
  last_result=$(grep '"type":"result"' "$file" 2>/dev/null | tail -1)
  [ -n "$last_result" ] || return 1
  case "$last_result" in
    *'"is_error":true'*) return 1 ;;
  esac
  ! result_is_stale "$file"
}

# One line per commit made since START_SHA ("<short sha> <subject>").
# An empty START_SHA means the repo had no commits, so every commit is new.
# Usage: iteration_commits "$start_sha"
iteration_commits() {
  local start_sha="$1"
  if [ -n "$start_sha" ]; then
    git log --format='%h %s' "$start_sha..HEAD" 2>/dev/null || true
  else
    git log --format='%h %s' HEAD 2>/dev/null || true
  fi
}

# Stop the loop (exit 7) once COUNT failed iterations in a row reach MAX.
# MAX of 0 turns the check off. Reads ELAPSED_STR for the total time line.
# Usage: exit_if_too_many_failures "$count" "$max" "$iteration"
exit_if_too_many_failures() {
  local count="$1"
  local max="$2"
  local iteration="$3"

  [ "$max" -gt 0 ] && [ "$count" -ge "$max" ] || return 0
  play_notification_sound
  show_notification "Ralph - Agent failed" "$count iterations failed in a row"
  display_failed_stop_message "$count" "$iteration"
  echo -e "  ⏱️  Total time: ${Y}$ELAPSED_STR${R}"
  display_session_step_totals
  exit $EXIT_AGENT_FAILED
}
