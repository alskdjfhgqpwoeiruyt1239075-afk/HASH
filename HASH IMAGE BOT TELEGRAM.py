import os
import time
import logging
import asyncio
import urllib.parse
import uuid

import requests
from telegram import Update
from telegram.ext import (
    Application,
    CommandHandler,
    MessageHandler,
    ContextTypes,
    filters,
)

# ================= CONFIG =================

BOT_TOKEN = os.getenv("BOT_TOKEN", "9248841798:AAGbHtXFPqK1cWhEtCyopeOmb2cZLf4JO_g")

IMAGE_API = "https://image.pollinations.ai/prompt/"

MAX_REQUESTS = 5
RATE_PERIOD = 60
MAX_PROMPT_LENGTH = 1000

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

user_requests = {}
waiting_for_prompt = set()

# ================= START =================

async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user = update.effective_user

    waiting_for_prompt.discard(user.id)

    await update.message.reply_text(
        "کاربر گرامی، از اینکه HASH AI را انتخاب کردید ممنونیم 🌟\n\n"
        "شما می‌توانید با استفاده از HASH AI تصاویر هنری و خلاقانه تولید کنید.\n\n"
        "برای امتحان کردن ربات، دستور /test را ارسال کنید "
        "و سپس پرامپت انگلیسی خود را وارد نمایید."
    )

# ================= TEST =================

async def test(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user_id = update.effective_user.id

    waiting_for_prompt.add(user_id)

    await update.message.reply_text(
        "🎨 پرامپت انگلیسی تصویر موردنظر خود را ارسال کنید:\n\n"
        "مثال:\n"
        "A futuristic city at night, cinematic lighting, "
        "ultra detailed, beautiful atmosphere"
    )

# ================= RATE LIMIT =================

def check_rate_limit(user_id):
    now = time.time()

    timestamps = user_requests.get(user_id, [])

    timestamps = [
        t for t in timestamps
        if now - t < RATE_PERIOD
    ]

    if len(timestamps) >= MAX_REQUESTS:
        user_requests[user_id] = timestamps
        return False

    timestamps.append(now)
    user_requests[user_id] = timestamps

    return True

# ================= IMAGE GENERATION =================

def generate_image(prompt):
    encoded_prompt = urllib.parse.quote(prompt, safe="")

    seed = uuid.uuid4().int % 1000000

    url = (
        f"{IMAGE_API}{encoded_prompt}"
        f"?width=1024"
        f"&height=1024"
        f"&model=flux"
        f"&seed={seed}"
        f"&nologo=true"
    )

    response = requests.get(
        url,
        timeout=(15, 180),
        headers={"User-Agent": "HASH-AI-Telegram/1.0"}
    )

    response.raise_for_status()

    content_type = response.headers.get("Content-Type", "")

    if "image" not in content_type.lower():
        raise ValueError("Invalid image response")

    if len(response.content) > 15 * 1024 * 1024:
        raise ValueError("Image too large")

    return response.content

# ================= PROMPT HANDLER =================

async def handle_prompt(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user_id = update.effective_user.id
    message = update.message

    if user_id not in waiting_for_prompt:
        return

    prompt = message.text.strip()

    if not prompt:
        await message.reply_text("لطفاً یک پرامپت متنی ارسال کنید.")
        return

    if len(prompt) > MAX_PROMPT_LENGTH:
        await message.reply_text(
            f"پرامپت بیش از حد طولانی است. "
            f"حداکثر {MAX_PROMPT_LENGTH} کاراکتر."
        )
        return

    if not check_rate_limit(user_id):
        await message.reply_text(
            "⏳ تعداد درخواست‌های شما زیاد است.\n"
            "لطفاً یک دقیقه دیگر تلاش کنید."
        )
        return

    waiting_for_prompt.discard(user_id)

    status = await message.reply_text(
        "🎨 در حال تولید تصویر شما...\n"
        "لطفاً کمی صبر کنید."
    )

    try:
        # requests is blocking; run it in a worker thread
        image_data = await asyncio.to_thread(
            generate_image,
            prompt
        )

        await message.reply_photo(
            photo=image_data,
            caption="✨ تصویر شما توسط HASH AI تولید شد."
        )

        await status.delete()

    except requests.exceptions.Timeout:
        await status.edit_text(
            "⏱ تولید تصویر بیش از حد طول کشید.\n"
            "لطفاً دوباره /test را ارسال کنید."
        )

    except requests.exceptions.RequestException:
        logger.exception("Image API error")

        await status.edit_text(
            "❌ ارتباط با سرویس تصویر برقرار نشد.\n"
            "لطفاً کمی بعد دوباره امتحان کنید."
        )

    except Exception:
        logger.exception("Unexpected error")

        await status.edit_text(
            "❌ خطایی رخ داد.\n"
            "برای تلاش مجدد /test را بزنید."
        )

# ================= CANCEL =================

async def cancel(update: Update, context: ContextTypes.DEFAULT_TYPE):
    waiting_for_prompt.discard(update.effective_user.id)

    await update.message.reply_text(
        "درخواست لغو شد.\n"
        "برای شروع مجدد /test را ارسال کنید."
    )

# ================= MAIN =================

def main():
    if BOT_TOKEN == "YOUR_BOT_TOKEN":
        raise RuntimeError(
            "Please set BOT_TOKEN environment variable."
        )

    app = Application.builder().token(BOT_TOKEN).build()

    app.add_handler(CommandHandler("start", start))
    app.add_handler(CommandHandler("test", test))
    app.add_handler(CommandHandler("cancel", cancel))

    app.add_handler(
        MessageHandler(
            filters.TEXT & ~filters.COMMAND,
            handle_prompt
        )
    )

    logger.info("HASH AI Telegram Bot Started")

    app.run_polling()

if __name__ == "__main__":
    main()