"""Telegram-бот для изучения иностранных языков (лабораторная работа №4, вариант 30).

Возможности:
  * перевод текста (в обе стороны) через API MyMemory;
  * определения английских слов через Free Dictionary API;
  * случайное слово дня;
  * личный словарь пользователя и тренировка слов;
  * настройки (родной и изучаемый язык) сохраняются в data.json.
"""
import asyncio
import logging
import random

from telegram import (BotCommand, InlineKeyboardButton, InlineKeyboardMarkup,
                      ReplyKeyboardMarkup, Update)
from telegram.ext import (ApplicationBuilder, CallbackQueryHandler,
                          CommandHandler, ContextTypes, MessageHandler, filters)

import api_client
import storage
from config import BOT_TOKEN, LANGUAGES, PROXY_URL

logging.basicConfig(
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
    level=logging.INFO,
)
# Библиотека httpx пишет в лог каждый запрос (и в нём виден токен), отключаем
logging.getLogger("httpx").setLevel(logging.WARNING)
logger = logging.getLogger(__name__)

# Тексты кнопок главного меню
BTN_TRANSLATE = "🔤 Перевод"
BTN_BACK = "↩️ Обратный перевод"
BTN_WORD = "📖 Слово"
BTN_RANDOM = "🎲 Случайное слово"
BTN_QUIZ = "🧠 Тренировка"
BTN_WORDS = "📚 Мой словарь"
BTN_SETTINGS = "⚙️ Настройки"

MENU = ReplyKeyboardMarkup(
    [
        [BTN_TRANSLATE, BTN_BACK],
        [BTN_WORD, BTN_RANDOM],
        [BTN_QUIZ, BTN_WORDS],
        [BTN_SETTINGS],
    ],
    resize_keyboard=True,
)

HELP_TEXT = (
    "Я помогаю учить иностранные языки.\n\n"
    "Команды:\n"
    "/translate <текст> - перевод с родного на изучаемый язык\n"
    "/back <текст> - перевод с изучаемого на родной язык\n"
    "/word <слово> - определение английского слова\n"
    "/random - случайное слово\n"
    "/add <слово> - добавить слово в свой словарь\n"
    "/mywords - показать мой словарь\n"
    "/delword <номер> - удалить слово из словаря\n"
    "/quiz - тренировка слов из словаря\n"
    "/stats - моя статистика\n"
    "/settings - выбрать языки\n"
    "/cancel - выйти из режима тренировки\n\n"
    "Можно пользоваться кнопками меню или просто писать текст - "
    "я переведу его."
)


async def run(func, *args):
    """Запускает обычную (блокирующую) функцию в отдельном потоке,
    чтобы бот не зависал во время запроса к API."""
    return await asyncio.to_thread(func, *args)


def normalize(text):
    """Приводит ответ к виду, удобному для сравнения."""
    return text.lower().strip().rstrip(".!?")


# ---------- Основные команды ----------

async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    context.user_data["mode"] = "translate"
    user = storage.get_user(update.effective_user.id)
    text = (
        f"Привет, {update.effective_user.first_name}! 👋\n\n"
        f"Родной язык: {LANGUAGES[user['native']]}\n"
        f"Изучаю: {LANGUAGES[user['target']]}\n"
        "(изменить можно в /settings)\n\n" + HELP_TEXT
    )
    await update.message.reply_text(text, reply_markup=MENU)


async def help_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text(HELP_TEXT, reply_markup=MENU)


async def cancel(update: Update, context: ContextTypes.DEFAULT_TYPE):
    context.user_data["mode"] = "translate"
    await update.message.reply_text(
        "Режим сброшен. Теперь я просто перевожу твой текст.", reply_markup=MENU
    )


# ---------- Перевод ----------

async def do_translate(update, context, text, back=False):
    """Переводит текст. back=False: родной -> изучаемый, back=True: наоборот."""
    user = storage.get_user(update.effective_user.id)
    if back:
        source, target = user["target"], user["native"]
    else:
        source, target = user["native"], user["target"]

    try:
        result = await run(api_client.translate, text, source, target)
    except api_client.ApiError as error:
        await update.message.reply_text(f"⚠️ {error}")
        return

    # Запоминаем пару слов, чтобы её можно было сохранить кнопкой.
    # В словаре "word" - слово на изучаемом языке, "translation" - на родном.
    if back:
        context.user_data["last"] = {"word": text, "translation": result}
    else:
        context.user_data["last"] = {"word": result, "translation": text}

    keyboard = InlineKeyboardMarkup(
        [[InlineKeyboardButton("➕ Сохранить в словарь", callback_data="save")]]
    )
    await update.message.reply_text(
        f"{LANGUAGES[source]} → {LANGUAGES[target]}\n\n{text}\n➡️ {result}",
        reply_markup=keyboard,
    )


async def translate_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not context.args:
        context.user_data["mode"] = "translate"
        await update.message.reply_text("Отправь текст, который нужно перевести.")
        return
    await do_translate(update, context, " ".join(context.args))


async def back_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not context.args:
        context.user_data["mode"] = "back"
        await update.message.reply_text("Отправь текст на изучаемом языке.")
        return
    await do_translate(update, context, " ".join(context.args), back=True)


# ---------- Определение слова ----------

async def do_word(update, context, word):
    user = storage.get_user(update.effective_user.id)
    try:
        info = await run(api_client.get_definition, word)
    except api_client.ApiError as error:
        await update.message.reply_text(f"⚠️ {error}")
        return

    if info is None:
        await update.message.reply_text(
            "Такого слова не нашлось 🤔\nПроверь написание (словарь только английский)."
        )
        return

    lines = [f"📖 {info['word']} {info['phonetic']}".strip()]

    # Перевод слова на родной язык (если родной язык не английский)
    translation = word
    if user["native"] != "en":
        try:
            translation = await run(api_client.translate, word, "en", user["native"])
            lines.append(f"Перевод ({LANGUAGES[user['native']]}): {translation}")
        except api_client.ApiError:
            translation = None  # перевод не получился - просто не показываем

    for meaning in info["meanings"]:
        lines.append(f"\n• {meaning['part']}: {meaning['definition']}")
        if meaning["example"]:
            lines.append(f"  Пример: {meaning['example']}")

    # Сохранять можно только если изучаемый язык - английский
    keyboard = None
    if user["target"] == "en" and translation:
        context.user_data["last"] = {"word": info["word"], "translation": translation}
        keyboard = InlineKeyboardMarkup(
            [[InlineKeyboardButton("➕ Сохранить в словарь", callback_data="save")]]
        )
    await update.message.reply_text("\n".join(lines), reply_markup=keyboard)


async def word_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not context.args:
        context.user_data["mode"] = "word"
        await update.message.reply_text("Отправь английское слово.")
        return
    await do_word(update, context, " ".join(context.args))


# ---------- Случайное слово ----------

async def random_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user = storage.get_user(update.effective_user.id)
    english = random.choice(api_client.RANDOM_WORDS)

    try:
        # слово на изучаемом языке
        if user["target"] == "en":
            word = english
        else:
            word = await run(api_client.translate, english, "en", user["target"])
        # перевод на родной язык
        if user["native"] == "en":
            translation = english
        else:
            translation = await run(api_client.translate, english, "en", user["native"])
    except api_client.ApiError as error:
        await update.message.reply_text(f"⚠️ {error}")
        return

    context.user_data["last"] = {"word": word, "translation": translation}
    keyboard = InlineKeyboardMarkup([
        [InlineKeyboardButton("➕ Сохранить", callback_data="save"),
         InlineKeyboardButton("🎲 Ещё слово", callback_data="random")],
    ])
    await update.message.reply_text(
        f"🎲 Слово: {word}\nПеревод: {translation}", reply_markup=keyboard
    )


# ---------- Личный словарь ----------

def add_word_to_dictionary(user_id, word, translation):
    """Добавляет слово. Возвращает False, если такое слово уже есть."""
    user = storage.get_user(user_id)
    for item in user["words"]:
        if item["word"].lower() == word.lower():
            return False
    user["words"].append({"word": word, "translation": translation})
    storage.update_user(user_id, user)
    return True


async def add_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not context.args:
        await update.message.reply_text("Напиши слово: /add apple")
        return
    word = " ".join(context.args)
    user = storage.get_user(update.effective_user.id)

    # Слово считаем написанным на изучаемом языке, переводим на родной
    try:
        translation = await run(api_client.translate, word, user["target"], user["native"])
    except api_client.ApiError as error:
        await update.message.reply_text(f"⚠️ {error}")
        return

    if add_word_to_dictionary(update.effective_user.id, word, translation):
        await update.message.reply_text(f"✅ Добавлено: {word} — {translation}")
    else:
        await update.message.reply_text("Это слово уже есть в словаре.")


async def mywords_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user = storage.get_user(update.effective_user.id)
    if not user["words"]:
        await update.message.reply_text(
            "Словарь пока пуст. Переведи слово и нажми «Сохранить» или используй /add."
        )
        return

    lines = ["📚 Мой словарь:\n"]
    # Показываем максимум 50 слов, чтобы не превысить лимит сообщения Telegram
    for number, item in enumerate(user["words"][:50], start=1):
        lines.append(f"{number}. {item['word']} — {item['translation']}")
    if len(user["words"]) > 50:
        lines.append(f"... и ещё {len(user['words']) - 50}")
    lines.append("\nУдалить слово: /delword <номер>")
    await update.message.reply_text("\n".join(lines))


async def delword_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user_id = update.effective_user.id
    user = storage.get_user(user_id)

    if not context.args or not context.args[0].isdigit():
        await update.message.reply_text("Укажи номер слова: /delword 3")
        return

    number = int(context.args[0])
    if number < 1 or number > len(user["words"]):
        await update.message.reply_text("Слова с таким номером нет.")
        return

    removed = user["words"].pop(number - 1)
    storage.update_user(user_id, user)
    await update.message.reply_text(f"🗑 Удалено: {removed['word']}")


# ---------- Тренировка ----------

async def ask_question(update, context):
    """Задаёт следующий вопрос тренировки."""
    user = storage.get_user(update.effective_user.id)
    if not user["words"]:
        context.user_data["mode"] = "translate"
        await update.message.reply_text(
            "В словаре нет слов. Сначала добавь их (кнопка «Сохранить» или /add)."
        )
        return

    entry = random.choice(user["words"])
    context.user_data["mode"] = "quiz"
    context.user_data["quiz_entry"] = entry
    await update.message.reply_text(
        f"🧠 Как переводится «{entry['word']}»?\n(для выхода: /cancel)"
    )


async def quiz_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await ask_question(update, context)


async def check_answer(update, context, answer):
    entry = context.user_data.get("quiz_entry")
    if entry is None:
        # Например, бота перезапустили - вопрос потерялся
        await ask_question(update, context)
        return

    user_id = update.effective_user.id
    user = storage.get_user(user_id)

    # В переводе может быть несколько вариантов через запятую
    variants = [normalize(v) for v in entry["translation"].split(",")]
    if normalize(answer) in variants:
        user["correct"] += 1
        await update.message.reply_text("✅ Верно!")
    else:
        user["wrong"] += 1
        await update.message.reply_text(f"❌ Неверно. Правильно: {entry['translation']}")
    storage.update_user(user_id, user)

    await ask_question(update, context)


async def stats_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user = storage.get_user(update.effective_user.id)
    total = user["correct"] + user["wrong"]
    percent = round(user["correct"] / total * 100) if total else 0
    await update.message.reply_text(
        "📊 Статистика\n\n"
        f"Слов в словаре: {len(user['words'])}\n"
        f"Верных ответов: {user['correct']}\n"
        f"Неверных ответов: {user['wrong']}\n"
        f"Процент верных: {percent}%"
    )


# ---------- Настройки ----------

def settings_text(user):
    return (
        "⚙️ Настройки\n\n"
        f"Родной язык: {LANGUAGES[user['native']]}\n"
        f"Изучаемый язык: {LANGUAGES[user['target']]}"
    )


def settings_keyboard():
    return InlineKeyboardMarkup([
        [InlineKeyboardButton("Изменить родной язык", callback_data="choose_native")],
        [InlineKeyboardButton("Изменить изучаемый язык", callback_data="choose_target")],
    ])


def language_keyboard(kind):
    """Кнопки выбора языка. kind - 'native' или 'target'."""
    buttons = [
        InlineKeyboardButton(name, callback_data=f"{kind}:{code}")
        for code, name in LANGUAGES.items()
    ]
    # Раскладываем по две кнопки в ряд
    rows = [buttons[i:i + 2] for i in range(0, len(buttons), 2)]
    return InlineKeyboardMarkup(rows)


async def settings_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user = storage.get_user(update.effective_user.id)
    await update.message.reply_text(settings_text(user), reply_markup=settings_keyboard())


# ---------- Нажатия на inline-кнопки ----------

async def button_handler(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    data = query.data
    user_id = query.from_user.id
    user = storage.get_user(user_id)

    if data == "save":
        last = context.user_data.get("last")
        if not last:
            await query.answer("Нечего сохранять, переведи слово заново.", show_alert=True)
            return
        if add_word_to_dictionary(user_id, last["word"], last["translation"]):
            await query.answer("Сохранено в словарь ✅")
        else:
            await query.answer("Это слово уже есть в словаре")

    elif data == "random":
        await query.answer()
        # Подменяем сообщение, чтобы переиспользовать random_command
        await random_command_from_query(query, context)

    elif data in ("choose_native", "choose_target"):
        await query.answer()
        kind = data.split("_")[1]
        await query.edit_message_text("Выбери язык:", reply_markup=language_keyboard(kind))

    elif data.startswith("native:") or data.startswith("target:"):
        kind, code = data.split(":")
        other = "target" if kind == "native" else "native"
        if user[other] == code:
            await query.answer("Родной и изучаемый языки должны отличаться!", show_alert=True)
            return
        user[kind] = code
        storage.update_user(user_id, user)
        await query.answer("Готово ✅")
        await query.edit_message_text(settings_text(user), reply_markup=settings_keyboard())

    else:
        await query.answer()


async def random_command_from_query(query, context):
    """Случайное слово после нажатия кнопки «Ещё слово»."""
    user = storage.get_user(query.from_user.id)
    english = random.choice(api_client.RANDOM_WORDS)
    try:
        if user["target"] == "en":
            word = english
        else:
            word = await run(api_client.translate, english, "en", user["target"])
        if user["native"] == "en":
            translation = english
        else:
            translation = await run(api_client.translate, english, "en", user["native"])
    except api_client.ApiError as error:
        await query.message.reply_text(f"⚠️ {error}")
        return

    context.user_data["last"] = {"word": word, "translation": translation}
    keyboard = InlineKeyboardMarkup([
        [InlineKeyboardButton("➕ Сохранить", callback_data="save"),
         InlineKeyboardButton("🎲 Ещё слово", callback_data="random")],
    ])
    await query.message.reply_text(
        f"🎲 Слово: {word}\nПеревод: {translation}", reply_markup=keyboard
    )


# ---------- Обычный текст ----------

async def text_handler(update: Update, context: ContextTypes.DEFAULT_TYPE):
    text = update.message.text.strip()

    # Сначала проверяем кнопки главного меню
    if text == BTN_TRANSLATE:
        context.user_data["mode"] = "translate"
        await update.message.reply_text("Отправь текст на родном языке, я переведу.")
    elif text == BTN_BACK:
        context.user_data["mode"] = "back"
        await update.message.reply_text("Отправь текст на изучаемом языке, я переведу.")
    elif text == BTN_WORD:
        context.user_data["mode"] = "word"
        await update.message.reply_text("Отправь английское слово, я покажу его значение.")
    elif text == BTN_RANDOM:
        await random_command(update, context)
    elif text == BTN_QUIZ:
        await ask_question(update, context)
    elif text == BTN_WORDS:
        await mywords_command(update, context)
    elif text == BTN_SETTINGS:
        await settings_command(update, context)
    else:
        # Обычный текст - обрабатываем в зависимости от режима
        mode = context.user_data.get("mode", "translate")
        if mode == "word":
            await do_word(update, context, text)
        elif mode == "quiz":
            await check_answer(update, context, text)
        elif mode == "back":
            await do_translate(update, context, text, back=True)
        else:
            await do_translate(update, context, text)


# ---------- Ошибки ----------

async def error_handler(update, context: ContextTypes.DEFAULT_TYPE):
    """Ловит все необработанные ошибки, чтобы бот не падал."""
    logger.error("Ошибка при обработке обновления:", exc_info=context.error)
    if isinstance(update, Update) and update.effective_message:
        try:
            await update.effective_message.reply_text(
                "😕 Что-то пошло не так. Попробуй ещё раз чуть позже."
            )
        except Exception:
            pass  # если отправить не вышло - ничего не поделаешь


async def set_commands(app):
    """Список команд, который виден в меню Telegram."""
    await app.bot.set_my_commands([
        BotCommand("start", "Начать работу"),
        BotCommand("help", "Список команд"),
        BotCommand("translate", "Перевести текст"),
        BotCommand("back", "Обратный перевод"),
        BotCommand("word", "Определение слова"),
        BotCommand("random", "Случайное слово"),
        BotCommand("add", "Добавить слово в словарь"),
        BotCommand("mywords", "Мой словарь"),
        BotCommand("quiz", "Тренировка"),
        BotCommand("stats", "Статистика"),
        BotCommand("settings", "Настройки языков"),
    ])


def check_proxy():
    """Выводит в консоль IP и страну, через которые бот выходит в интернет."""
    if not PROXY_URL:
        print("Прокси не задан, бот работает напрямую.")
        return
    try:
        ip, country = api_client.get_ip_info(PROXY_URL)
        print(f"Прокси работает. IP: {ip}, страна: {country}")
    except Exception as error:
        print(f"Не удалось проверить прокси: {error}")


def main():
    if not BOT_TOKEN:
        print("Не найден BOT_TOKEN. Создай файл .env (см. .env.example).")
        return

    check_proxy()

    builder = ApplicationBuilder().token(BOT_TOKEN).post_init(set_commands)
    builder = builder.connect_timeout(20).read_timeout(20).write_timeout(20)
    if PROXY_URL:
        # Telegram может быть недоступен напрямую, поэтому ходим через прокси
        builder = builder.proxy(PROXY_URL).get_updates_proxy(PROXY_URL)
    app = builder.build()

    app.add_handler(CommandHandler("start", start))
    app.add_handler(CommandHandler("help", help_command))
    app.add_handler(CommandHandler("cancel", cancel))
    app.add_handler(CommandHandler("translate", translate_command))
    app.add_handler(CommandHandler("back", back_command))
    app.add_handler(CommandHandler("word", word_command))
    app.add_handler(CommandHandler("random", random_command))
    app.add_handler(CommandHandler("add", add_command))
    app.add_handler(CommandHandler("mywords", mywords_command))
    app.add_handler(CommandHandler("delword", delword_command))
    app.add_handler(CommandHandler("quiz", quiz_command))
    app.add_handler(CommandHandler("stats", stats_command))
    app.add_handler(CommandHandler("settings", settings_command))
    app.add_handler(CallbackQueryHandler(button_handler))
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, text_handler))
    app.add_error_handler(error_handler)

    print("Бот запущен. Для остановки нажми Ctrl+C.")
    app.run_polling()


if __name__ == "__main__":
    main()
