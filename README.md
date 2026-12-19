# LinguaBot — Telegram-бот для изучения иностранных языков

Лабораторная работа №4, вариант 30 («Иностранные языки»).

## Запуск
1. Создай бота у @BotFather и получи токен.
2. Установи зависимости:
   ```
   python -m venv .venv
   .venv\Scripts\activate        # Windows  (Linux/Mac: source .venv/bin/activate)
   pip install -r requirements.txt
   ```
3. Скопируй `.env.example` в `.env` и впиши `BOT_TOKEN`.
4. Если Telegram у тебя не открывается напрямую — впиши в `.env` адрес прокси
   (`PROXY_URL=socks5://login:pass@ip:port`) из страны, где Telegram доступен.
   При старте бот напишет в консоль IP и страну прокси.
5. `python bot.py`

## Файлы
| Файл | Назначение |
|---|---|
| `bot.py` | обработчики команд, кнопок и текста |
| `api_client.py` | запросы к API (перевод, определения, проверка IP) |
| `storage.py` | сохранение настроек и словарей в `data.json` |
| `config.py` | чтение настроек из `.env` |

## Git (для критериев оценивания)
```
git init
git add .
git commit -m "Первая версия бота"
git remote add origin <ссылка на твой репозиторий>
git push -u origin main
```
Лучше делать несколько коммитов по ходу работы (например: «каркас бота», «перевод», «словарь», «тренировка», «обработка ошибок»).
