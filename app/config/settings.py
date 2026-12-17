import os
from pathlib import Path
from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parents[2]  # папка ai-router
load_dotenv(BASE_DIR / ".env")

BOT_TOKEN = os.getenv("TELEGRAM_BOT_TOKEN", "").strip()
OPENROUTER_API_KEY = os.getenv("OPENROUTER_API_KEY", "").strip()
_raw_id = os.getenv("ALLOWED_USER_ID", "").strip()
ALLOWED_USER_ID = int(_raw_id) if _raw_id.isdigit() else None
PROVIDERS_FILE = BASE_DIR / "app" / "config" / "providers.yaml"


def validate():
    problems = []
    if not BOT_TOKEN or ":" not in BOT_TOKEN:
        problems.append("TELEGRAM_BOT_TOKEN — вставь токен от BotFather")
    if ALLOWED_USER_ID is None:
        problems.append("ALLOWED_USER_ID — вставь свой числовой ID от @userinfobot")
    if not OPENROUTER_API_KEY:
        problems.append("OPENROUTER_API_KEY — вставь ключ OpenRouter")
    if problems:
        raise SystemExit("Проверь файл .env:\n- " + "\n- ".join(problems))