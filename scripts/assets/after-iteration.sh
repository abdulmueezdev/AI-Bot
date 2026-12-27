#!/bin/bash
# Rename to .agent/hooks/after-iteration.sh to enable. Ralph then runs it
# inside the sandbox after every iteration, from the project root (60 s limit).
# The agent session has already exited, so stopping processes by name is safe
# here. Use it to clear leftovers a killed or careless iteration left running.
# Keep databases and other services the next iteration needs.
#
# Examples (uncomment what fits your project):
# agent-browser close >/dev/null 2>&1 || true
# pkill -f chrome || true
# pkill -f playwright || true
# pkill -f vite || true
# kill $(lsof -ti:3000) 2>/dev/null || true

exit 0
