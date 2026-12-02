#!/bin/bash
set -euo pipefail
builder="$(dirname -- "$0")/build-debug.sh"
case "${1:-}" in
  --wait|--stop|--help|-h) exec "$builder" "$@" ;;
  *) exec "$builder" --open "$@" ;;
esac
