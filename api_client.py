"""Работа с внешними API.

Используются два бесплатных API (ключи не нужны):
  * MyMemory - перевод текста  https://mymemory.translated.net/doc/spec.php
  * Free Dictionary API - определения английских слов  https://dictionaryapi.dev/
Ещё один запрос (ip-api.com) нужен, чтобы проверить страну выходного IP.
"""
from urllib.parse import quote

import requests

TIMEOUT = 10  # секунд ждём ответ от сервера

# Небольшой список английских слов для команды /random
RANDOM_WORDS = [
    "apple", "house", "river", "book", "friend", "window", "dream", "forest",
    "bridge", "coffee", "garden", "journey", "mountain", "music", "rain",
    "star", "teacher", "village", "winter", "ocean", "mirror", "candle",
    "chicken", "market", "ticket", "island", "butterfly", "kitchen",
    "weather", "language", "memory", "shadow", "thunder", "pillow",
]


class ApiError(Exception):
    """Ошибка при обращении к API. Текст ошибки можно показывать пользователю."""


def _get_json(url, params=None):
    """Делает GET-запрос и возвращает (status_code, json). Все сетевые ошибки
    превращаются в ApiError."""
    try:
        response = requests.get(url, params=params, timeout=TIMEOUT)
    except requests.exceptions.Timeout:
        raise ApiError("Сервер слишком долго отвечает. Попробуй ещё раз позже.")
    except requests.exceptions.ConnectionError:
        raise ApiError("Не удалось подключиться к сервису. Проверь интернет.")
    except requests.exceptions.RequestException:
        raise ApiError("Ошибка при запросе к сервису.")

    if response.status_code == 404:
        return 404, None
    if response.status_code != 200:
        raise ApiError(f"Сервис вернул ошибку (код {response.status_code}).")

    try:
        return 200, response.json()
    except ValueError:
        raise ApiError("Сервис вернул непонятный ответ.")


def translate(text, source, target):
    """Переводит текст с языка source на язык target через MyMemory."""
    if source == target:
        raise ApiError("Родной и изучаемый языки совпадают. Измени их в /settings.")
    if len(text) > 500:
        raise ApiError("Текст слишком длинный (максимум 500 символов).")

    params = {"q": text, "langpair": f"{source}|{target}"}
    if MYMEMORY_EMAIL:
        params["de"] = MYMEMORY_EMAIL

    status, data = _get_json("https://api.mymemory.translated.net/get", params)
    if data is None:
        raise ApiError("Сервис перевода недоступен.")

    # MyMemory иногда возвращает статус строкой, поэтому приводим к str
    if str(data.get("responseStatus")) != "200":
        details = data.get("responseDetails", "неизвестная ошибка")
        raise ApiError(f"Не удалось перевести: {details}")

    return data["responseData"]["translatedText"]


def get_definition(word):
    """Возвращает определение английского слова или None, если слово не найдено."""
    url = "https://api.dictionaryapi.dev/api/v2/entries/en/" + quote(word)
    status, data = _get_json(url)
    if status == 404 or not data:
        return None

    entry = data[0]
    phonetic = entry.get("phonetic", "")
    if not phonetic:
        # Транскрипция может лежать в списке phonetics
        for item in entry.get("phonetics", []):
            if item.get("text"):
                phonetic = item["text"]
                break

    result = {"word": entry.get("word", word), "phonetic": phonetic, "meanings": []}
    for meaning in entry.get("meanings", [])[:3]:
        first = meaning["definitions"][0]
        result["meanings"].append({
            "part": meaning.get("partOfSpeech", ""),
            "definition": first.get("definition", ""),
            "example": first.get("example", ""),
        })
    return result


def get_ip_info(proxy_url=None):
    """Возвращает (ip, страна), которые видит интернет. Нужна для проверки прокси."""
    proxies = None
    if proxy_url:
        proxies = {"http": proxy_url, "https": proxy_url}
    response = requests.get(
        "http://ip-api.com/json/?fields=status,country,query",
        proxies=proxies,
        timeout=TIMEOUT,
    )
    data = response.json()
    return data.get("query"), data.get("country")
