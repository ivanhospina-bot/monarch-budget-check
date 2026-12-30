#!/bin/bash
# Wrapper so cron has a clean, logged entry point.
cd "$(dirname "$0")" || exit 1
set -a
. ./.env.local
set +a
./venv/bin/python budget_check.py >> run.log 2>&1
echo "---- run finished: $(date -u) ----" >> run.log
