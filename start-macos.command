#!/usr/bin/env bash
set -e
cd -- "$(dirname -- "$0")"
if ! command -v python3.13 >/dev/null 2>&1; then
  echo 'Install Python 3.13 from python.org, then run this launcher again.'
  exit 1
fi
if [ ! -x .venv/bin/python ] || ! .venv/bin/python -c 'import fastapi, uvicorn' >/dev/null 2>&1; then
  python3.13 scholytics.py setup --runtime-only
fi
printf '\nScholytics: open http://127.0.0.1:8000/ in your browser.\n'
exec python3.13 scholytics.py run
