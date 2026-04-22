import logging
import os
import threading
from html import escape
from http.server import BaseHTTPRequestHandler, HTTPServer

import requests
from deep_translator import GoogleTranslator
from telegram import Update
from telegram.constants import ParseMode
from telegram.ext import (
    Application,
    CommandHandler,
    ContextTypes,
    MessageHandler,
    filters,
)

BOT_TOKEN = os.getenv("BOT_TOKEN", "").strip()
PORT = int(os.getenv("PORT", "10000"))

if not BOT_TOKEN:
    raise RuntimeError("BOT_TOKEN missing")

logging.basicConfig(
    format="%(asctime)s | %(name)s | %(levelname)s | %(message)s",
    level=logging.INFO,
)
logger = logging.getLogger(__name__)

DICT_API_URL = "https://api.dictionaryapi.dev/api/v2/entries/en/{}"


# ----------------------------
# Health server for Render Web Service
# ----------------------------
class HealthHandler(BaseHTTPRequestHandler):
    def do_GET(self):
        self.send_response(200)
        self.send_header("Content-type", "text/plain; charset=utf-8")
        self.end_headers()
        self.wfile.write(b"Dictionary Translate Bot is running")

    def log_message(self, format, *args):
        return


def run_health_server() -> None:
    server = HTTPServer(("0.0.0.0", PORT), HealthHandler)
    logger.info("Health server running on port %s", PORT)
    server.serve_forever()


# ----------------------------
# Helpers
# ----------------------------
def safe_translate(text: str, source: str = "auto", target: str = "en") -> str:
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


def usage_text() -> str:
    return (
        "📚 <b>Dictionary + Translate Bot</b>\n\n"
        "အသုံးပြုလို့ရတဲ့ commands:\n"
        "• /define apple\n"
        "• /translate hello how are you\n"
        "• /en hello\n"
        "• /mm မင်္ဂလာပါ\n\n"
        "💡 Plain text ပို့လည်း auto translate လုပ်ပေးမယ်။"
    )


# ----------------------------
# Commands
# ----------------------------
async def start(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    text = (
        "👋 Hello! ကြိုဆိုပါတယ်\n\n"
        "📚 ဒီ bot က Dictionary + Translate bot ပါ\n\n"
        "✅ English word meaning ကြည့်နိုင်တယ်\n"
        "✅ English ↔ Myanmar translate လုပ်နိုင်တယ်\n"
        "✅ Plain text ပို့ရုံနဲ့ auto translate လုပ်ပေးတယ်\n\n"
        "⚙️ Commands\n"
        "/define word\n"
        "/translate text\n"
        "/en text\n"
        "/mm text\n"
        "/help\n\n"
        "🚀 Example:\n"
        "/define success\n"
        "/translate good morning\n"
        "/mm မင်္ဂလာပါ"
    )
    await update.effective_message.reply_text(text)


async def help_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    await update.effective_message.reply_text(
        usage_text(),
        parse_mode=ParseMode.HTML,
    )


async def define_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not context.args:
        await update.effective_message.reply_text("အသုံးပြုနည်း: /define apple")
        return

    word = " ".join(context.args).strip().lower()
    data = fetch_dictionary(word)

    if not data:
        await update.effective_message.reply_text(
            f"❌ '{word}' အတွက် meaning မတွေ့ပါ။"
        )
        return

    text = format_dictionary_result(data)
    await update.effective_message.reply_text(
        text,
        parse_mode=ParseMode.HTML,
        disable_web_page_preview=True,
    )


async def translate_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not context.args:
        await update.effective_message.reply_text(
            "အသုံးပြုနည်း: /translate hello world"
        )
        return

    text = " ".join(context.args).strip()

    try:
        translated = safe_translate(text, source="auto", target="my")
        await update.effective_message.reply_text(
            f"🌐 Original:\n{text}\n\n🇲🇲 Translation:\n{translated}"
        )
    except Exception as exc:
        logger.warning("Translate failed: %s", exc)
        await update.effective_message.reply_text("❌ Translate မလုပ်နိုင်သေးပါ။ နောက်တစ်ခါပြန်စမ်းပါ။")


async def en_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not context.args:
        await update.effective_message.reply_text("အသုံးပြုနည်း: /en hello")
        return

    text = " ".join(context.args).strip()

    try:
        translated = safe_translate(text, source="en", target="my")
        await update.effective_message.reply_text(
            f"🇬🇧 English:\n{text}\n\n🇲🇲 Myanmar:\n{translated}"
        )
    except Exception as exc:
        logger.warning("EN->MY failed: %s", exc)
        await update.effective_message.reply_text("❌ Translate မလုပ်နိုင်သေးပါ။")


async def mm_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not context.args:
        await update.effective_message.reply_text("အသုံးပြုနည်း: /mm မင်္ဂလာပါ")
        return

    text = " ".join(context.args).strip()

    try:
        translated = safe_translate(text, source="my", target="en")
        await update.effective_message.reply_text(
            f"🇲🇲 Myanmar:\n{text}\n\n🇬🇧 English:\n{translated}"
        )
    except Exception as exc:
        logger.warning("MY->EN failed: %s", exc)
        await update.effective_message.reply_text("❌ Translate မလုပ်နိုင်သေးပါ။")


# ----------------------------
# Auto translate plain text
# ----------------------------
async def auto_translate(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    message = update.effective_message
    if not message or not message.text:
        return

    text = message.text.strip()
    if not text:
        return

    if len(text) > 500:
        await message.reply_text("❌ စာအရမ်းရှည်နေပါတယ်။ Command နဲ့ပိုတိုတိုပို့ပါ။")
        return

    try:
        translated = safe_translate(text, source="auto", target="en")
        await message.reply_text(
            f"🔄 Auto Translate\n\n📝 Original:\n{text}\n\n🇬🇧 English:\n{translated}"
        )
    except Exception as exc:
        logger.warning("Auto translate failed: %s", exc)
        await message.reply_text("❌ Auto translate မလုပ်နိုင်သေးပါ။")


def main() -> None:
    threading.Thread(target=run_health_server, daemon=True).start()

    app = Application.builder().token(BOT_TOKEN).build()

    app.add_handler(CommandHandler("start", start))
    app.add_handler(CommandHandler("help", help_command))
    app.add_handler(CommandHandler("define", define_command))
    app.add_handler(CommandHandler("translate", translate_command))
    app.add_handler(CommandHandler("en", en_command))
    app.add_handler(CommandHandler("mm", mm_command))
    app.add_handler(
        MessageHandler(
            filters.TEXT & ~filters.COMMAND,
            auto_translate,
        )
    )

    logger.info("Starting Dictionary + Translate Bot with polling...")
    app.run_polling(
        allowed_updates=["message"],
        drop_pending_updates=True,
    )


if __name__ == "__main__":
    main()
