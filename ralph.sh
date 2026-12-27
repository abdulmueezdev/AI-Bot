#!/bin/bash
# Ralph Wiggum - Long-running AI agent loop
# Usage: ./ralph.sh [--help] [--once] [--max-iterations N] [N]

set -e

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$SCRIPT_DIR"

PRD_FILE="$SCRIPT_DIR/.agent/prd/PRD.md"
PROGRESS_FILE="$SCRIPT_DIR/.agent/logs/LOG.md"
HISTORY_DIR="$SCRIPT_DIR/.agent/history"
RALPH_DEFAULT_AGENT="codex" # set by install CLI; overridden by --agent
RALPH_DEFAULT_PORTS="3000:3000" # set by install CLI; format HOST:SANDBOX, used by --ports
RALPH_DEFAULT_MEMORY="" # sandbox memory on creation (e.g. 12g); overridden by --memory
RALPH_DEFAULT_CPUS="" # sandbox CPUs on creation; overridden by --cpus
DECISIONS_FILE="$SCRIPT_DIR/.agent/DECISIONS.md"

source "$SCRIPT_DIR/scripts/lib/constants.sh"
source "$SCRIPT_DIR/scripts/lib/logging.sh"
source "$SCRIPT_DIR/scripts/lib/preflight.sh"
source "$SCRIPT_DIR/scripts/lib/timing.sh"
source "$SCRIPT_DIR/scripts/lib/terminal.sh"
source "$SCRIPT_DIR/scripts/lib/spinner.sh"
source "$SCRIPT_DIR/scripts/lib/preview.sh"
source "$SCRIPT_DIR/scripts/lib/output.sh"
source "$SCRIPT_DIR/scripts/lib/cleanup.sh"
source "$SCRIPT_DIR/scripts/lib/promise.sh"
source "$SCRIPT_DIR/scripts/lib/notify.sh"
source "$SCRIPT_DIR/scripts/lib/sandbox.sh"
source "$SCRIPT_DIR/scripts/lib/agents.sh"
source "$SCRIPT_DIR/scripts/lib/iteration.sh"
source "$SCRIPT_DIR/scripts/lib/decisions.sh"
source "$SCRIPT_DIR/scripts/lib/display.sh"
source "$SCRIPT_DIR/scripts/lib/args.sh"

# Parse arguments (sets MAX_ITERATIONS, ONCE_FLAG, RALPH_AGENT, RALPH_ACTION, AGENT_EXTRA_ARGS)
parse_arguments "$@"
RALPH_AGENT_NAME=$(agent_display_name "$RALPH_AGENT")
RALPH_SANDBOX_NAME=$(build_sandbox_name "$RALPH_AGENT" "$SCRIPT_DIR")

# sbx is required for every action below; fail fast if it's missing so the
# user gets a docs link instead of a confusing per-action error.
check_sbx_available

# Detect once whether this sbx re-attaches with `--name` (cached for the run).
case "$RALPH_ACTION" in
  print-name|ports) ;;
  *) sbx_supports_named_attach || true ;;
esac

case "$RALPH_ACTION" in
  print-name)
    echo "$RALPH_SANDBOX_NAME"
    exit 0
    ;;
  login)
    print_login_suggestions "$RALPH_AGENT" "$SCRIPT_DIR"
    echo ""
    echo -e "${C}Logging you in now...${R}"
    if sandbox_exists "$RALPH_SANDBOX_NAME"; then
      RALPH_SANDBOX_EXISTS=1
    else
      RALPH_SANDBOX_EXISTS=0
    fi
    exec bash -c "$(agent_login_command "$RALPH_AGENT" "$RALPH_SANDBOX_NAME" "$RALPH_SANDBOX_EXISTS" "$(sbx_resource_flags)")"
    ;;
  ports)
    print_ports_suggestions "$RALPH_AGENT" "$SCRIPT_DIR" "$RALPH_DEFAULT_PORTS"
    echo ""
    if sandbox_exists "$RALPH_SANDBOX_NAME"; then
      echo -e "${C}Publishing ports now...${R}"
      exec bash -c "$(agent_ports_command "$RALPH_SANDBOX_NAME" "$RALPH_DEFAULT_PORTS")"
    else
      echo -e "${Y}Sandbox ${RALPH_SANDBOX_NAME} does not exist yet — create it with the login command above first.${R}"
      exit 1
    fi
    ;;
esac

# Timing
START_TIME=$(date +%s)
ITERATION_TIMES=()
TOTAL_ITERATION_TIME=0
PREV_ITERATION_TIME=0

# Session ID for unique history file naming (YYYYMMDD-HHMMSS format). This is used to prevent overwrites between runs.
SESSION_ID=$(date +%Y%m%d-%H%M%S)

# Temporary files for spinner communication
STEP_FILE=$(mktemp)
PREVIEW_LINE_FILE=$(mktemp)

# Background process tracking for cleanup
AGENT_PID=""
OUTPUT_FILE=""
FULL_OUTPUT_FILE=""

# Set up traps
trap cleanup EXIT
trap handle_interrupt INT

# Initialize progress file if it doesn't exist
if [ ! -f "$PROGRESS_FILE" ]; then
  echo "# Ralph Progress Log" > "$PROGRESS_FILE"
  echo "Started: $(date)" >> "$PROGRESS_FILE"
  echo "---" >> "$PROGRESS_FILE"
fi

# Pre-flight checks
check_git_repo
check_required_files
check_history_dir
check_jq_available "$RALPH_AGENT"
check_ansi_support

# Print the complete captured log below a formatted fatal error message.
print_full_error_log() {
  local log_text="$1"

  if [ -z "$log_text" ]; then
    return
  fi

  echo ""
  echo -e "${RD}Full error log:${R}"
  echo -e "${C}─────────────────────────────────────────────────────────────────${R}"
  printf '%s\n' "$log_text"
  echo -e "${C}─────────────────────────────────────────────────────────────────${R}"
}

show_ralph
echo -e " ${C}Starting Ralph${R} ・ ${Y}v$VERSION${R} ・ Agent: ${Y}$RALPH_AGENT_NAME${R} ・ Sandbox: ${Y}$RALPH_SANDBOX_NAME${R} ・ Max iterations: ${Y}$MAX_ITERATIONS${R}"
echo ""

if sandbox_exists "$RALPH_SANDBOX_NAME"; then
  warn_resources_need_recreate "$RALPH_SANDBOX_NAME"
fi

# Don't spend an iteration while the user still owes a review
exit_if_decisions_pending "$DECISIONS_FILE" "$RALPH_MAX_OPEN_DECISIONS" 0

CONSECUTIVE_FAILURES=0

for i in $(seq 1 $MAX_ITERATIONS); do
  ITERATION_START=$(date +%s)

  # Initialize step timing for this iteration
  init_iteration_step_times

  echo -e "${B}░░▒▒▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▒▒░░${R}"
  echo -e "  ↪ ${R}Iteration ${Y}$i${R} of ${Y}$MAX_ITERATIONS${R}"
  echo -e "${B}░░▒▒▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▒▒░░${R}"
  echo -e ""

  # Point the agent at PROMPT.md instead of passing its text. The prompt
  # becomes the agent's command line inside the sandbox, so any tool name in
  # it (agent-browser, playwright, ...) would make the agent's own process
  # match `pkill -f <tool>` and kill the run.
  PROMPT_CONTENT="PROJECT_ROOT=$SCRIPT_DIR

Your instructions for this run are in .agent/PROMPT.md under PROJECT_ROOT.
Read the whole file first, then follow it exactly."

  # Start spinner
  start_spinner

  # Initialize rolling preview
  init_rolling_preview

  # Run Agent and capture output while updating spinner and preview
  OUTPUT_FILE=$(mktemp)
  FULL_OUTPUT_FILE=$(mktemp)

  # Use script to provide pseudo-TTY for sbx.
  # This is the main command loop.
  export PROMPT_CONTENT
  export DOCKER_DEFAULT_PLATFORM=linux/amd64 # Needed for Playwright.

  # Probe per iteration: iteration 1 typically creates, iteration 2+
  # attaches. Re-probing also self-heals when a user has manually
  # `sbx rm`'d the sandbox between iterations.
  if sandbox_exists "$RALPH_SANDBOX_NAME"; then
    SANDBOX_EXISTS=1
  else
    SANDBOX_EXISTS=0
  fi
  AGENT_COMMAND=$(build_agent_command "$RALPH_AGENT" "$RALPH_SANDBOX_NAME" "$SANDBOX_EXISTS" "$(sbx_resource_flags)")
  ITER_START_SHA=$(git rev-parse HEAD 2>/dev/null || true)
  if [[ "$OSTYPE" == linux* ]]; then
    SHELL=/bin/bash script -qefc "$AGENT_COMMAND" "$OUTPUT_FILE" >/dev/null 2>&1 &
  else
    script -q "$OUTPUT_FILE" bash -c "$AGENT_COMMAND" >/dev/null 2>&1 &
  fi
  AGENT_PID=$!

  # Track position in output file for incremental reading
  LAST_POS=0

  # Monitor output and update spinner step and rolling preview
  while kill -0 "$AGENT_PID" 2>/dev/null; do
    if [ -f "$OUTPUT_FILE" ]; then
      # Get current file size
      CURRENT_SIZE=$(stat -f%z "$OUTPUT_FILE" 2>/dev/null || stat -c%s "$OUTPUT_FILE" 2>/dev/null || echo "0")

      # Read new complete lines if the file has grown; a trailing partial
      # line waits for the next pass
      NEW_BYTES=$(complete_line_bytes "$OUTPUT_FILE" "$LAST_POS" "$CURRENT_SIZE")
      if [ "$NEW_BYTES" -gt 0 ]; then
        while IFS= read -r line; do
          if [ -n "$line" ]; then
            # Parse JSON and extract text content
            parsed=$(parse_json_content "$line")
            if [ -n "$parsed" ]; then
              # Save to full output
              echo "$parsed" >> "$FULL_OUTPUT_FILE"
              # Update spinner step
              update_spinner_step "$parsed"
              # Update preview line under spinner
              update_preview_line "$parsed"
            fi
          fi
        done < <(tail -c +$((LAST_POS + 1)) "$OUTPUT_FILE" 2>/dev/null | head -c "$NEW_BYTES")
        LAST_POS=$((LAST_POS + NEW_BYTES))
      fi
    fi
    sleep 0.2 || true
  done

  AGENT_STATUS=0
  wait "$AGENT_PID" || AGENT_STATUS=$?
  AGENT_PID=""  # Clear PID after process exits

  # Process any remaining output, including a final line with no newline
  if [ -f "$OUTPUT_FILE" ]; then
    CURRENT_SIZE=$(stat -f%z "$OUTPUT_FILE" 2>/dev/null || stat -c%s "$OUTPUT_FILE" 2>/dev/null || echo "0")
    if [ "$CURRENT_SIZE" -gt "$LAST_POS" ]; then
      while IFS= read -r line || [ -n "$line" ]; do
        if [ -n "$line" ]; then
          parsed=$(parse_json_content "$line")
          if [ -n "$parsed" ]; then
            echo "$parsed" >> "$FULL_OUTPUT_FILE"
          fi
        fi
      done < <(tail -c +$((LAST_POS + 1)) "$OUTPUT_FILE" 2>/dev/null)
    fi
  fi

  OUTPUT=$(cat "$FULL_OUTPUT_FILE" 2>/dev/null || cat "$OUTPUT_FILE")

  # Check for Docker daemon not ready error
  if echo "$OUTPUT" | grep -q "docker daemon not ready"; then
    stop_spinner
    clear_rolling_preview
    echo ""
    echo -e "${RD}░░▒▒▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▒▒░░${R}"
    echo -e "  ❌ ${RD}Docker Error${R}"
    echo -e "  Docker daemon is not ready. Please ensure Docker is running."
    echo -e "${RD}░░▒▒▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▒▒░░${R}"
    print_full_error_log "$OUTPUT"
    rm -f "$OUTPUT_FILE" "$FULL_OUTPUT_FILE"
    exit $EXIT_DOCKER_ERROR
  fi

  # Check for invalid API key / authentication error
  AUTH_ERROR_PATTERN=$(agent_auth_error_patterns "$RALPH_AGENT")
  # Successful Codex transcripts can contain login instructions from repository files.
  if [ -n "$AUTH_ERROR_PATTERN" ] &&
    { [ "$RALPH_AGENT" != codex ] || [ "$(iteration_exit_status "$AGENT_STATUS" "$OUTPUT")" != 0 ] || [ -z "$(signal_text "$OUTPUT" "")" ]; } &&
    grep -Eiq "$AUTH_ERROR_PATTERN" <<< "$OUTPUT"; then
    stop_spinner
    clear_rolling_preview
    echo ""
    echo -e "${RD}░░▒▒▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▒▒░░${R}"
    echo -e "  ❌ ${RD}Authentication Error${R}"
    echo -e "  ${RALPH_AGENT_NAME} is not authenticated inside the Docker sandbox."
    echo -e ""
    echo -e "  Run ${C}./ralph.sh --login --agent $RALPH_AGENT${R} or use one of these commands:"
    print_login_suggestions "$RALPH_AGENT" "$SCRIPT_DIR"
    echo -e "${RD}░░▒▒▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▒▒░░${R}"
    print_full_error_log "$OUTPUT"
    rm -f "$OUTPUT_FILE" "$FULL_OUTPUT_FILE"
    exit $EXIT_AUTH_ERROR
  fi

  # Save cleaned output to history file (SESSION_ID prevents overwrites between runs)
  # Strip ANSI control characters for clean, readable history
  HISTORY_FILE="$HISTORY_DIR/ITERATION-${SESSION_ID}-${i}.txt"
  strip_ansi_file "$OUTPUT_FILE" "$HISTORY_FILE"

  # Extract final summary before removing files. A failed run or a result
  # followed by more activity has no trustworthy final message.
  # A run that ends with a finished final message counts even if the process
  # then exited non-zero (e.g. the sandbox tore down badly).
  ITERATION_STATUS=$(iteration_exit_status "$AGENT_STATUS" "$OUTPUT")
  ITERATION_OK=0
  if [ "$ITERATION_STATUS" = "0" ] || has_final_result "$OUTPUT_FILE"; then
    ITERATION_OK=1
  fi
  FINAL_SUMMARY=""
  if [ "$ITERATION_OK" = "1" ] && ! result_is_stale "$OUTPUT_FILE"; then
    FINAL_SUMMARY=$(extract_final_summary "$OUTPUT_FILE")
  fi

  rm -f "$FULL_OUTPUT_FILE"
  FULL_OUTPUT_FILE=""  # Clear after removal

  # Stop spinner
  stop_spinner

  # Finalize step timing for this iteration (record time spent in last step)
  record_step_time ""

  # Clear rolling preview area to make room for summary
  clear_rolling_preview

  # Display the final summary (persists after iteration)
  if [ -n "$FINAL_SUMMARY" ]; then
    display_final_summary "$FINAL_SUMMARY"
  else
    # Fallback: show last 10 lines of parsed output if no result found
    FALLBACK_SUMMARY=$(echo "$OUTPUT" | tail -n 10 | strip_background_marker)
    if [ -n "$FALLBACK_SUMMARY" ]; then
      display_final_summary "$FALLBACK_SUMMARY"
    fi
  fi

  # Clean up the raw output file (history file already saved)
  rm -f "$OUTPUT_FILE"
  OUTPUT_FILE=""  # Clear after removal

  # Calculate iteration duration
  ITERATION_END=$(date +%s)
  ITERATION_DURATION=$((ITERATION_END - ITERATION_START))
  ITERATION_TIMES+=($ITERATION_DURATION)
  TOTAL_ITERATION_TIME=$((TOTAL_ITERATION_TIME + ITERATION_DURATION))
  ITERATION_AVG=$((TOTAL_ITERATION_TIME / ${#ITERATION_TIMES[@]}))
  ITERATION_STR=$(format_duration $ITERATION_DURATION)
  AVG_STR=$(format_duration $ITERATION_AVG)
  DELTA_STR=$(format_delta $ITERATION_DURATION $PREV_ITERATION_TIME)
  PREV_ITERATION_TIME=$ITERATION_DURATION
  # Control tags count only at the end of the agent's final message; the
  # stream itself is full of quoted tags (see signal_text in promise.sh).
  # A failed run has no final message, so nothing it printed counts.
  COMPLETED_TASK_IDS=""
  SIGNAL_TEXT=""
  if [ "$ITERATION_OK" = "1" ]; then
    if [ -n "$FINAL_SUMMARY" ]; then
      COMPLETED_TASK_IDS=$(format_completed_task_ids "$FINAL_SUMMARY")
    else
      COMPLETED_TASK_IDS=$(format_completed_task_ids "$OUTPUT")
    fi
    SIGNAL_TEXT=$(signal_text "$OUTPUT" "$FINAL_SUMMARY")
  fi
  TASK_IDS_SEGMENT=""
  if [ -n "$COMPLETED_TASK_IDS" ]; then
    TASK_IDS_SEGMENT=" ${C}│${R} Tasks: ${Y}$COMPLETED_TASK_IDS${R}"
  fi

  # Check for completion signal
  if has_complete_tag "$SIGNAL_TEXT"; then
    ELAPSED=$(($(date +%s) - START_TIME))
    ELAPSED_STR=$(format_duration $ELAPSED)
    echo ""
    echo -e "${GR}░░▒▒▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▒▒░░${R}"
    echo -e "  🎉 ${GR}Ralph completed all tasks!${R}"
    echo -e "  ✅ Finished at iteration ${GR}$i${R} of ${GR}$MAX_ITERATIONS${R}"
    print_iteration_time_line
    echo -e "  ⏱️  Total time: ${Y}$ELAPSED_STR${R}"
    display_session_step_totals
    echo -e "${GR}░░▒▒▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▒▒░░${R}"
    exit $EXIT_COMPLETE
  fi

  # Check for BLOCKED tag - agent needs human help
  if has_blocked_tag "$SIGNAL_TEXT"; then
    BLOCKED_REASON=$(extract_blocked_reason "$SIGNAL_TEXT")
    ELAPSED=$(($(date +%s) - START_TIME))
    ELAPSED_STR=$(format_duration $ELAPSED)
    play_notification_sound
    show_notification "Ralph - BLOCKED" "$BLOCKED_REASON"
    display_blocked_message "$BLOCKED_REASON" "$i"
    print_iteration_time_line
    echo -e "  ⏱️  Total time: ${Y}$ELAPSED_STR${R}"
    display_session_step_totals
    exit $EXIT_BLOCKED
  fi

  # Check for DECIDE tag - agent needs human decision
  if has_decide_tag "$SIGNAL_TEXT"; then
    DECIDE_QUESTION=$(extract_decide_question "$SIGNAL_TEXT")
    ELAPSED=$(($(date +%s) - START_TIME))
    ELAPSED_STR=$(format_duration $ELAPSED)
    play_notification_sound
    show_notification "Ralph - Decision Needed" "$DECIDE_QUESTION"
    display_decide_message "$DECIDE_QUESTION" "$i"
    print_iteration_time_line
    echo -e "  ⏱️  Total time: ${Y}$ELAPSED_STR${R}"
    display_session_step_totals
    exit $EXIT_DECIDE
  fi

  # Calculate elapsed time
  ELAPSED=$(($(date +%s) - START_TIME))
  ELAPSED_STR=$(format_duration $ELAPSED)
  ITERATION_TIMES_SEGMENT="${C}│${R} Iteration: ${Y}$ITERATION_STR${R}${DELTA_STR:+ ($DELTA_STR)} ${C}│${R} Average: ${Y}$AVG_STR${R} ${C}│${R} Total: ${Y}$ELAPSED_STR${R}"

  if [ "$ITERATION_OK" = "1" ]; then
    CONSECUTIVE_FAILURES=0
    echo -e "${G}  └── ✓ Iteration $i complete${R}$TASK_IDS_SEGMENT $ITERATION_TIMES_SEGMENT"
    if [ "$ITERATION_STATUS" != "0" ]; then
      echo -e "      ${D}($(describe_exit_status "$ITERATION_STATUS") after its final message)${R}"
    fi
  else
    ITERATION_COMMITS=$(iteration_commits "$ITER_START_SHA")
    # An iteration that still landed commits made progress, so it doesn't
    # count toward stopping the loop.
    if [ -z "$ITERATION_COMMITS" ]; then
      CONSECUTIVE_FAILURES=$((CONSECUTIVE_FAILURES + 1))
    fi
    echo -e "${RD}  └── ✗ Iteration $i failed: $(describe_exit_status "$ITERATION_STATUS")${R} $ITERATION_TIMES_SEGMENT"
    display_failed_iteration_details "$ITERATION_COMMITS" "$HISTORY_FILE"
  fi

  # Display per-iteration step times
  STEP_TIMES_OUTPUT=$(format_step_times "ITERATION")
  if [ -n "$STEP_TIMES_OUTPUT" ]; then
    echo -e "${G}      └──${R} $STEP_TIMES_OUTPUT"
  fi

  run_iteration_hook "$RALPH_SANDBOX_NAME" "$SCRIPT_DIR"
  exit_if_too_many_failures "$CONSECUTIVE_FAILURES" "$RALPH_MAX_FAILED_ITERATIONS" "$i"
  exit_if_decisions_pending "$DECISIONS_FILE" "$RALPH_MAX_OPEN_DECISIONS" "$i"
  sleep 2 || true
done

# Calculate final elapsed time
ELAPSED=$(($(date +%s) - START_TIME))
ELAPSED_STR=$(format_duration $ELAPSED)

# Calculate final average (if any iterations completed)
if [ ${#ITERATION_TIMES[@]} -gt 0 ]; then
  FINAL_AVG=$((TOTAL_ITERATION_TIME / ${#ITERATION_TIMES[@]}))
  FINAL_AVG_STR=$(format_duration $FINAL_AVG)
fi

echo ""
echo -e "${Y}░░▒▒▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▒▒░░${R}"
echo -e "  ⚠️  ${Y}Ralph reached max iterations${R} (${M}$MAX_ITERATIONS${R})"
if [ ${#ITERATION_TIMES[@]} -gt 0 ]; then
  echo -e "  ⏱️  Average iteration time: ${Y}$FINAL_AVG_STR${R}"
fi
echo -e "  ⏱️  Total time: ${Y}$ELAPSED_STR${R}"
display_session_step_totals
echo -e "  📋 Check progress: ${G}$PROGRESS_FILE${R}"
echo -e "${Y}░░▒▒▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▒▒░░${R}"
exit $EXIT_MAX_ITERATIONS
