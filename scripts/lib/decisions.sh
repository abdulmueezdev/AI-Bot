#!/bin/bash
# Decisions module for ralph.sh
# Counts high-impact judgment calls the agent logged and the user hasn't reviewed.
# Dependencies: constants.sh, notify.sh, display.sh, timing.sh
#
# Entry format in .agent/DECISIONS.md (one per line):
#   - [ ] high | TASK-12 | decision — why (alternative: …)
# The user ticks [x] once reviewed. Unticked lines count wherever they are,
# so an entry appended at the end of the file is never missed.

# Open (unticked) high-impact decision lines, one per line.
# Usage: open_high_decisions "$decisions_file"
open_high_decisions() {
  local file="$1"
  [ -f "$file" ] || return 0
  awk 'tolower($0) ~ /^[[:space:]]*[-*][[:space:]]+\[ \][[:space:]]+high[[:space:]]*\|/' "$file" 2>/dev/null || true
}

# Number of open high-impact decisions (0 when the file is missing).
# Usage: count=$(count_open_high_decisions "$decisions_file")
count_open_high_decisions() {
  local file="$1"
  local lines
  lines=$(open_high_decisions "$file")
  if [ -z "$lines" ]; then
    echo 0
  else
    printf '%s\n' "$lines" | wc -l | tr -d ' '
  fi
}

# Succeeds when open high-impact decisions reached MAX (0 disables the check).
# Usage: if decisions_need_review "$file" "$max"; then ...
decisions_need_review() {
  local file="$1"
  local max="${2:-0}"
  [ "$max" -gt 0 ] 2>/dev/null || return 1
  [ "$(count_open_high_decisions "$file")" -ge "$max" ]
}

# Question text for display_decide_message when decisions need review.
# Usage: decisions_review_message "$file"
decisions_review_message() {
  local file="$1"
  local count
  count=$(count_open_high_decisions "$file")
  printf '%s high-impact decisions are waiting for review in .agent/DECISIONS.md:\n' "$count"
  open_high_decisions "$file" | sed -E 's/^[[:space:]]*[-*][[:space:]]+\[ \][[:space:]]+[A-Za-z]+[[:space:]]*\|[[:space:]]*/      • /'
  printf '    Tick each one ([x]) or change the code and log, then rerun Ralph.'
}

# Stop the loop (EXIT_DECIDE) when open high-impact decisions reach MAX.
# ITERATION 0 means Ralph hasn't run an iteration yet in this session.
# Usage: exit_if_decisions_pending "$file" "$max" "$iteration"
exit_if_decisions_pending() {
  local file="$1"
  local max="$2"
  local iteration="$3"

  decisions_need_review "$file" "$max" || return 0
  play_notification_sound
  show_notification "Ralph - Decisions to review" "High-impact decisions are waiting in .agent/DECISIONS.md"
  display_decide_message "$(decisions_review_message "$file")" "$iteration"
  if [ "$iteration" != "0" ]; then
    echo -e "  ⏱️  Total time: ${Y}$ELAPSED_STR${R}"
    display_session_step_totals
  fi
  exit $EXIT_DECIDE
}
