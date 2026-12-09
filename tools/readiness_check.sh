#!/usr/bin/env bash
set -euo pipefail

mode="${1:-lite}"
case "$mode" in
  lite|full)
    python3 -m unittest discover -s tests
    python3 scripts/validate_repository.py
    ;;
  *)
    echo "Usage: $0 [lite|full]" >&2
    exit 2
    ;;
esac
