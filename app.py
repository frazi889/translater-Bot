import logging
import os
import threading
from html import escape
from http.server import BaseHTTPRequestHandler, HTTPServer

import requests
from deep_translator import GoogleTranslator
from telegram import ReplyKeyboardMarkup, ReplyKeyboardRemove, Update
from telegram.constants import ParseMode
from telegram.ext import (
    Application,
    CommandHandler,
    ContextTypes,
    ConversationHandler,
    MessageHandler,
    filters,
)

# =========================
# ENV
# =========================
BOT_TOKEN = os.getenv("BOT_TOKEN", "").strip()
PORT = int(os.getenv("PORT", "10000"))

if not BOT_TOKEN:
    raise RuntimeError("BOT_TOKEN missing")

# =========================
# LOGGING
# =========================
logging.basicConfig(
    format="%(asctime)s | %(name)s | %(levelname)s | %(message)s",
    level=logging.INFO,
)
logger = logging.getLogger(__name__)

# =========================
# API
# =========================
DICT_API_URL = "https://api.dictionaryapi.dev/api/v2/entries/en/{}"

# =========================
# STATES
# =========================
MENU, DICTIONARY_MODE, TO_MYANMAR_MODE, TO_ENGLISH_MODE = range(4)

# =========================
# HEALTH SERVER FOR RENDER
# =========================
class HealthHandler(BaseHTTPRequestHandler):
    def do_GET(self):
        self.send_response(200)
        self.send_header("Content-type", "text/plain; charset=utf-8")
        self.end_headers()
        self.wfile.write(b"Translate Bot is running")

    def log_message(self, format, *args):
        return


def run_health_server() -> None:
    server = HTTPServer(("0.0.0.0", PORT), HealthHandler)
    logger.info("Health server running on port %s", PORT)
    server.serve_forever()


# =========================
# KEYBOARDS
# =========================
def main_keyboard() -> ReplyKeyboardMarkup:
    keyboard = [
        ["🌍 To Myanmar", "🇲🇲 To English"],
        ["📘 Dictionary", "ℹ️ Help"],
        ["❌ Cancel"],
    ]
    return ReplyKeyboardMarkup(
        keyboard,
        resize_keyboard=True,
        one_time_keyboard=False,
        input_field_placeholder="Choose an option...",
    )


def back_keyboard() -> ReplyKeyboardMarkup:
    keyboard = [
        ["⬅️ Back"],
    ]
    return ReplyKeyboardMarkup(
        keyboard,
        resize_keyboard=True,
        one_time_keyboard=False,
        input_field_placeholder="Send your text...",
    )


# =========================
# HELPERS
# =========================
def safe_translate(text: str, source: str = "auto", target: str = "my") -> str:
    return GoogleTranslator(source=source, target=target).translate(text)


def fetch_dictionary(word: str) -> dict | None:
    try:
        response = requests.get(DICT_API_URL.format(word), timeout=15)
        if response.status_code != 200:
            return None
        data = response.json()
        if not isinstance(data, list) or not data:
            return None
        return data[0]
    except Exception as exc:
        logger.warning("Dictionary lookup failed: %s", exc)
        return None


def format_dictionary_result(data: dict) -> str:
    word = data.get("word", "Unknown")
    phonetic = data.get("phonetic", "")
    meanings = data.get("meanings", [])

    lines = [f"📘 <b>Word:</b> {escape(word)}"]

    if phonetic:
        lines.append(f"🔊 <b>Phonetic:</b> {escape(phonetic)}")

    added = 0
    for meaning in meanings:
        part_of_speech = meaning.get("partOfSpeech", "unknown")
        definitions = meaning.get("definitions", [])

        for item in definitions[:2]:
            definition = item.get("definition", "")
            example = item.get("example", "")
            synonyms = item.get("synonyms", [])

            lines.append(f"\n<b>{escape(part_of_speech)}</b>")
            lines.append(f"• {escape(definition)}")

            if example:
                lines.append(f"  Example: <i>{escape(example)}</i>")

            if synonyms:
                lines.append(f"  Synonyms: {escape(', '.join(synonyms[:5]))}")

            added += 1
            if added >= 4:
                break

        if added >= 4:
            break

    return "\n".join(lines)


def build_welcome_text() -> str:
    return (
        "👋 <b>Welcome to Translate Bot!</b>\n\n"
        "🌍 ဒီ bot က ဘာသာစကားစုံကို မြန်မာလိုပြန်ပေးနိုင်တယ်\n"
        "🇲🇲 မြန်မာစာကိုလည်း English လိုပြန်ပေးနိုင်တယ်\n"
        "📘 English word meaning လည်းကြည့်နိုင်တယ်\n\n"
        "အောက်က menu buttons တွေကိုနှိပ်ပြီး အသုံးပြုပါ။"
    )


def build_help_text() -> str:
    return (
        "ℹ️ <b>Help</b>\n\n"
        "ဒီ bot မှာ အသုံးပြုလို့ရတာတွေ:\n\n"
        "🌍 <b>To Myanmar</b>\n"
        "• English, Russian, Thai, Chinese စတဲ့ ဘာသာစကားတွေကို မြန်မာလိုပြန်မယ်\n\n"
        "🇲🇲 <b>To English</b>\n"
        "• မြန်မာစာကို English လိုပြန်မယ်\n\n"
        "📘 <b>Dictionary</b>\n"
        "• English word meaning, phonetic, example ကြည့်မယ်\n\n"
        "⬅️ <b>Back</b>\n"
        "• Main menu ကိုပြန်သွားမယ်\n\n"
        "❌ <b>Cancel</b>\n"
        "• Bot session ကိုပိတ်မယ်"
    )


# =========================
# COMMON NAVIGATION
# =========================
async def go_main_menu(update: Update, message_text: str = "🏠 Main Menu ကိုပြန်ရောက်ပါပြီ။") -> int:
    await update.effective_message.reply_text(
        message_text,
        reply_markup=main_keyboard(),
    )
    return MENU


def is_back(text: str) -> bool:
    return text.strip() == "⬅️ Back"


def is_cancel(text: str) -> bool:
    return text.strip() == "❌ Cancel"


# =========================
# START / HELP / CANCEL
# =========================
async def start(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    await update.effective_message.reply_text(
        build_welcome_text(),
        parse_mode=ParseMode.HTML,
        reply_markup=main_keyboard(),
    )
    return MENU


async def help_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    await update.effective_message.reply_text(
        build_help_text(),
        parse_mode=ParseMode.HTML,
        reply_markup=main_keyboard(),
    )
    return MENU


async def cancel(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    await update.effective_message.reply_text(
        "❌ Process cancelled.\n\n/start နဲ့ပြန်စနိုင်ပါတယ်။",
        reply_markup=ReplyKeyboardRemove(),
    )
    return ConversationHandler.END


# =========================
# MENU HANDLER
# =========================
async def menu_handler(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    text = (update.effective_message.text or "").strip()

    if text == "🌍 To Myanmar":
        await update.effective_message.reply_text(
            "🌍 ဘာသာစကားမရွေး စာပို့ပါ။\nမြန်မာလိုပြန်ပေးမယ်။",
            reply_markup=back_keyboard(),
        )
        return TO_MYANMAR_MODE

    if text == "🇲🇲 To English":
        await update.effective_message.reply_text(
            "🇲🇲 မြန်မာစာကိုပို့ပါ။\nEnglish လိုပြန်ပေးမယ်။",
            reply_markup=back_keyboard(),
        )
        return TO_ENGLISH_MODE

    if text == "📘 Dictionary":
        await update.effective_message.reply_text(
            "📘 English word ပို့ပါ。\nဥပမာ: success",
            reply_markup=back_keyboard(),
        )
        return DICTIONARY_MODE

    if text == "ℹ️ Help":
        await update.effective_message.reply_text(
            build_help_text(),
            parse_mode=ParseMode.HTML,
            reply_markup=main_keyboard(),
        )
        return MENU

    if is_cancel(text):
        return await cancel(update, context)

    await update.effective_message.reply_text(
        "အောက်က buttons တွေထဲက တစ်ခုရွေးပါ။",
        reply_markup=main_keyboard(),
    )
    return MENU


# =========================
# TO MYANMAR
# =========================
async def translate_to_myanmar(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    text = (update.effective_message.text or "").strip()

    if is_back(text):
        return await go_main_menu(update)

    if is_cancel(text):
        return await cancel(update, context)

    if not text:
        await update.effective_message.reply_text(
            "စာပို့ပါ။",
            reply_markup=back_keyboard(),
        )
        return TO_MYANMAR_MODE

    try:
        translated = safe_translate(text, source="auto", target="my")
        await update.effective_message.reply_text(
            f"🌍 <b>Original:</b>\n{text}\n\n🇲🇲 <b>Myanmar:</b>\n{translated}",
            parse_mode=ParseMode.HTML,
            reply_markup=back_keyboard(),
        )
    except Exception as exc:
        logger.warning("AUTO->MY failed: %s", exc)
        await update.effective_message.reply_text(
            "❌ Translate မလုပ်နိုင်သေးပါ။ နောက်တစ်ခါပြန်စမ်းပါ။",
            reply_markup=back_keyboard(),
        )

    return TO_MYANMAR_MODE


# =========================
# TO ENGLISH
# =========================
async def translate_to_english(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    text = (update.effective_message.text or "").strip()

    if is_back(text):
        return await go_main_menu(update)

    if is_cancel(text):
        return await cancel(update, context)

    if not text:
        await update.effective_message.reply_text(
            "စာပို့ပါ။",
            reply_markup=back_keyboard(),
        )
        return TO_ENGLISH_MODE

    try:
        translated = safe_translate(text, source="my", target="en")
        await update.effective_message.reply_text(
            f"🇲🇲 <b>Myanmar:</b>\n{text}\n\n🇬🇧 <b>English:</b>\n{translated}",
            parse_mode=ParseMode.HTML,
            reply_markup=back_keyboard(),
        )
    except Exception as exc:
        logger.warning("MY->EN failed: %s", exc)
        await update.effective_message.reply_text(
            "❌ Translate မလုပ်နိုင်သေးပါ။ နောက်တစ်ခါပြန်စမ်းပါ။",
            reply_markup=back_keyboard(),
        )

    return TO_ENGLISH_MODE


# =========================
# DICTIONARY
# =========================
async def dictionary_lookup(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    text = (update.effective_message.text or "").strip()

    if is_back(text):
        return await go_main_menu(update)

    if is_cancel(text):
        return await cancel(update, context)

    if not text:
        await update.effective_message.reply_text(
            "English word ပို့ပါ။",
            reply_markup=back_keyboard(),
        )
        return DICTIONARY_MODE

    data = fetch_dictionary(text.lower())

    if not data:
        await update.effective_message.reply_text(
            f"❌ '{text}' အတွက် meaning မတွေ့ပါ။",
            reply_markup=back_keyboard(),
        )
        return DICTIONARY_MODE

    result = format_dictionary_result(data)
    await update.effective_message.reply_text(
        result,
        parse_mode=ParseMode.HTML,
        disable_web_page_preview=True,
        reply_markup=back_keyboard(),
    )
    return DICTIONARY_MODE


# =========================
# MAIN
# =========================
def main() -> None:
    threading.Thread(target=run_health_server, daemon=True).start()

    app = Application.builder().token(BOT_TOKEN).build()

    conv_handler = ConversationHandler(
        entry_points=[
            CommandHandler("start", start),
        ],
        states={
            MENU: [
                MessageHandler(filters.TEXT & ~filters.COMMAND, menu_handler),
            ],
            DICTIONARY_MODE: [
                MessageHandler(filters.TEXT & ~filters.COMMAND, dictionary_lookup),
            ],
            TO_MYANMAR_MODE: [
                MessageHandler(filters.TEXT & ~filters.COMMAND, translate_to_myanmar),
            ],
            TO_ENGLISH_MODE: [
                MessageHandler(filters.TEXT & ~filters.COMMAND, translate_to_english),
            ],
        },
        fallbacks=[
            CommandHandler("help", help_command),
            CommandHandler("cancel", cancel),
        ],
        allow_reentry=True,
    )

    app.add_handler(conv_handler)
    app.add_handler(CommandHandler("help", help_command))
    app.add_handler(CommandHandler("cancel", cancel))

    logger.info("Starting Translate Bot with polling...")
    app.run_polling(
        allowed_updates=["message"],
        drop_pending_updates=True,
    )


if __name__ == "__main__":
    main()
