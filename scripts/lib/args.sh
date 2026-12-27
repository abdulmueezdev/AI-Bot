#!/bin/bash
# Arguments module for ralph.sh
# CLI argument parsing
# Dependencies: constants.sh, agents.sh

# Store the value of a valued option (--memory, --cpus, --max-open-decisions).
# Usage: set_valued_option --memory 12g
set_valued_option() {
  case "$1" in
    --memory) RALPH_MEMORY="$2" ;;
    --cpus) RALPH_CPUS="$2" ;;
    --max-open-decisions) RALPH_MAX_OPEN_DECISIONS="$2" ;;
  esac
}

# Parse command line arguments
# Sets: MAX_ITERATIONS, ONCE_FLAG, RALPH_AGENT, RALPH_ACTION, AGENT_EXTRA_ARGS,
#       RALPH_MEMORY, RALPH_CPUS, RALPH_MAX_OPEN_DECISIONS, RALPH_MAX_FAILED_ITERATIONS
# Usage: parse_arguments "$@"
parse_arguments() {
  MAX_ITERATIONS=10
  ONCE_FLAG=false
  RALPH_AGENT="${RALPH_DEFAULT_AGENT:-claude}"
  RALPH_ACTION="run"
  AGENT_EXTRA_ARGS=()
  RALPH_MEMORY="${RALPH_DEFAULT_MEMORY:-}"
  RALPH_CPUS="${RALPH_DEFAULT_CPUS:-}"
  RALPH_MAX_OPEN_DECISIONS="${RALPH_DEFAULT_MAX_OPEN_DECISIONS:-3}"
  RALPH_MAX_FAILED_ITERATIONS="${RALPH_MAX_FAILED_ITERATIONS:-3}"

  while [[ $# -gt 0 ]]; do
    case $1 in
      --)
        shift
        AGENT_EXTRA_ARGS=("$@")
        break
        ;;
      --help|-h)
        show_help
        ;;
      --once)
        ONCE_FLAG=true
        shift
        ;;
      --print-name)
        RALPH_ACTION="print-name"
        shift
        ;;
      --login)
        RALPH_ACTION="login"
        shift
        ;;
      --ports)
        RALPH_ACTION="ports"
        shift
        ;;
      --agent|-a)
        if [ -z "$2" ]; then
          echo "Error: --agent requires a value" >&2
          exit 1
        fi
        RALPH_AGENT=$(normalize_agent_name "$2")
        shift 2
        ;;
      --agent=*)
        RALPH_AGENT=$(normalize_agent_name "${1#*=}")
        shift
        ;;
      --max-iterations|-n)
        if [ -z "$2" ]; then
          echo "Error: --max-iterations requires a value" >&2
          exit 1
        fi
        MAX_ITERATIONS="$2"
        shift 2
        ;;
      --max-iterations=*)
        MAX_ITERATIONS="${1#*=}"
        shift
        ;;
      --memory|--cpus|--max-open-decisions)
        if [ -z "$2" ]; then
          echo "Error: $1 requires a value" >&2
          exit 1
        fi
        set_valued_option "$1" "$2"
        shift 2
        ;;
      --memory=*|--cpus=*|--max-open-decisions=*)
        set_valued_option "${1%%=*}" "${1#*=}"
        shift
        ;;
      [0-9]*)
        MAX_ITERATIONS="$1"
        shift
        ;;
      *)
        shift
        ;;
    esac
  done

  # --once overrides max-iterations
  if [ "$ONCE_FLAG" = true ]; then
    MAX_ITERATIONS=1
  fi

  case "$RALPH_MAX_OPEN_DECISIONS" in
    ''|*[!0-9]*)
      echo "Error: --max-open-decisions must be a whole number (0 disables the check)" >&2
      exit 1
      ;;
  esac
  case "$RALPH_MAX_FAILED_ITERATIONS" in
    ''|*[!0-9]*)
      echo "Error: RALPH_MAX_FAILED_ITERATIONS must be a whole number (0 disables the check)" >&2
      exit 1
      ;;
  esac

  if ! is_supported_agent "$RALPH_AGENT"; then
    echo "Error: unsupported agent '$RALPH_AGENT'" >&2
    echo "Supported agents: $(supported_agents_list)" >&2
    exit 1
  fi
}
