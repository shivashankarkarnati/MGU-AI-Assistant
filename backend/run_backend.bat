@echo off
cd /d "%~dp0"
if not exist .venv (
  py -3 -m venv .venv
  call .venv\Scripts\activate.bat
  python -m pip install --upgrade pip
  pip install -r requirements.txt
) else (
  call .venv\Scripts\activate.bat
)
if not exist .env copy .env.example .env
echo.
echo Edit backend\.env and set JWT_SECRET, DJANGO_SECRET_KEY and ADMIN_PASSWORD.
echo For first admin creation, set BOOTSTRAP_ADMIN=true once, then set it back to false.
echo Make sure Ollama is running and the model has been pulled: ollama pull llama3
echo.
python -m uvicorn config.asgi:application --host 127.0.0.1 --port 8000
