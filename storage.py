"""Хранение пользовательских настроек и словарей в JSON-файле."""
import json
import os

from config import DATA_FILE


def load_data():
    """Читает весь файл. Если файла нет или он сломан - возвращает пустой словарь."""
    if not os.path.exists(DATA_FILE):
        return {}
    try:
        with open(DATA_FILE, encoding="utf-8") as file:
            return json.load(file)
    except (json.JSONDecodeError, OSError):
        return {}


def save_data(data):
    """Записывает все данные в файл."""
    with open(DATA_FILE, "w", encoding="utf-8") as file:
        json.dump(data, file, ensure_ascii=False, indent=2)


def get_user(user_id):
    """Возвращает данные пользователя. Для нового пользователя создаёт запись."""
    data = load_data()
    key = str(user_id)
    if key not in data:
        data[key] = {
            "native": "ru",    # родной язык
            "target": "en",    # изучаемый язык
            "words": [],       # словарь: [{"word": ..., "translation": ...}]
            "correct": 0,      # верных ответов в тренировке
            "wrong": 0,        # неверных ответов
        }
        save_data(data)
    return data[key]


def update_user(user_id, user):
    """Сохраняет изменённые данные пользователя."""
    data = load_data()
    data[str(user_id)] = user
    save_data(data)
