"""Настройки бота. Значения берутся из файла .env."""
import os

from dotenv import load_dotenv

load_dotenv()

BOT_TOKEN = os.getenv("BOT_TOKEN")
PROXY_URL = os.getenv("PROXY_URL") or None
MYMEMORY_EMAIL = os.getenv("MYMEMORY_EMAIL") or None

# Файл, где хранятся настройки и словари пользователей
DATA_FILE = "data.json"

# Поддерживаемые языки (код для API -> название)
LANGUAGES = {
    "ru": "Русский",
    "en": "English",
    "de": "Deutsch",
    "fr": "Français",
    "es": "Español",
    "it": "Italiano",
    "zh-CN": "中文",
    "ja": "日本語",
}
