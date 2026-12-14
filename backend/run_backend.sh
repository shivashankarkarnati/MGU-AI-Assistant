#!/usr/bin/env bash
set -e
cd "$(dirname "$0")"
python3 -m venv .venv
source .venv/bin/activate
python -m pip install --upgrade pip
pip install -r requirements.txt
[ -f .env ] || cp .env.example .env
echo "Edit backend/.env, start Ollama, and run: ollama pull llama3"
python -m uvicorn config.asgi:application --host 127.0.0.1 --port 8000
