import os
import json
import requests
import re
import logging
from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.ext import Application, CommandHandler, MessageHandler, CallbackQueryHandler, filters, ContextTypes

# ─── Config ───────────────────────────────────────────────
TELEGRAM_TOKEN = "8657826074:AAFd8NjjU4sKq8Xp_e9vQ2vrQaONPi5SFDs"
GEMINI_API_KEY = "AIzaSyDv74wiYM4XgTOfLBG3pPKdIPGJ3XnXqqk"
GEMINI_URL = f"https://generativelanguage.googleapis.com/v1beta/models/gemini-1.5-flash:generateContent?key={GEMINI_API_KEY}"

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

# ─── Gemini Analysis ──────────────────────────────────────
def analyze_stock(ticker: str, duration: str) -> dict:
    prompt = f"""You are a professional options trader and technical analyst.

Analyze the stock "{ticker}" for a {duration} options trade.

Respond with ONLY valid JSON, no markdown, no explanation, no code blocks. Pure JSON only.

Format:
{{"signal":"CALL","confidence":78,"currentPrice":"$208","entryZone":"$205-208","target":"$218","stopLoss":"$200","trend":"صاعد","rsi":"68","momentum":"قوي","risk":"متوسط","analysis":"تحليل بالعربية 2-4 جمل"}}

Rules:
- signal: CALL, PUT, or NEUTRAL only
- confidence: integer 50-92
- trend/momentum/risk: Arabic
- analysis: Arabic 2-4 sentences explaining the recommendation"""

    body = {
        "contents": [{"parts": [{"text": prompt}]}],
        "generationConfig": {"temperature": 0.3, "maxOutputTokens": 600}
    }

    resp = requests.post(GEMINI_URL, json=body, timeout=30)
    resp.raise_for_status()
    data = resp.json()

    raw = data["candidates"][0]["content"]["parts"][0]["text"]
    match = re.search(r'\{[\s\S]*\}', raw)
    if not match:
        raise ValueError("No JSON in response")

    result = json.loads(match.group(0))
    if "signal" not in result:
        raise ValueError("Missing signal field")

    return result

# ─── Format Message ───────────────────────────────────────
def format_signal(ticker: str, duration: str, r: dict) -> str:
    signal = r.get("signal", "NEUTRAL").upper()
    emoji = "📈" if signal == "CALL" else "📉" if signal == "PUT" else "➡️"
    conf = r.get("confidence", "--")
    bar = "█" * int(conf / 10) + "░" * (10 - int(conf / 10)) if isinstance(conf, int) else "----------"

    risk_emoji = {"عالي": "🔴", "متوسط": "🟡", "منخفض": "🟢"}.get(r.get("risk", ""), "⚪")
    momentum_emoji = {"قوي": "💪", "متوسط": "👍", "ضعيف": "👎"}.get(r.get("momentum", ""), "")

    return f"""
{emoji} *{ticker} — {signal}*
━━━━━━━━━━━━━━━━━━
📊 *الإشارة:* `{signal}`
⏱ *المدة:* {duration}
🎯 *نسبة الثقة:* {conf}%
`{bar}`

💰 *السعر الحالي:* {r.get("currentPrice", "--")}
📍 *منطقة الدخول:* {r.get("entryZone", "--")}
🎯 *الهدف:* {r.get("target", "--")}
🛑 *وقف الخسارة:* {r.get("stopLoss", "--")}

📈 *الاتجاه:* {r.get("trend", "--")}
⚡ *RSI:* {r.get("rsi", "--")}
{momentum_emoji} *الزخم:* {r.get("momentum", "--")}
{risk_emoji} *المخاطرة:* {r.get("risk", "--")}

📝 *التحليل:*
{r.get("analysis", "--")}

━━━━━━━━━━━━━━━━━━
⚠️ _للأغراض التعليمية فقط، ليس نصيحة مالية_
"""

# ─── Handlers ─────────────────────────────────────────────
async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text(
        "👋 *مرحباً بك في بوت إشارات الخيارات الذكي!*\n\n"
        "أرسل رمز أي سهم وأنا أحلله وأعطيك إشارة Call أو Put 📊\n\n"
        "*أمثلة:*\n"
        "• `NVDA` — نيفيديا\n"
        "• `AAPL` — آبل\n"
        "• `TSLA` — تيسلا\n"
        "• `AMD` — AMD\n\n"
        "أو استخدم: `/analyze NVDA`",
        parse_mode="Markdown"
    )

async def help_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text(
        "📖 *كيفية الاستخدام:*\n\n"
        "1️⃣ أرسل رمز السهم مباشرة مثل: `NVDA`\n"
        "2️⃣ اختار مدة الخيار (أسبوع أو أسبوعين)\n"
        "3️⃣ احصل على إشارة Call أو Put فورية\n\n"
        "*الأوامر:*\n"
        "/start — البداية\n"
        "/analyze TICKER — تحليل سريع\n"
        "/help — المساعدة",
        parse_mode="Markdown"
    )

async def analyze_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not context.args:
        await update.message.reply_text("❗ مثال: `/analyze NVDA`", parse_mode="Markdown")
        return
    ticker = context.args[0].upper()
    await ask_duration(update, context, ticker)

async def handle_message(update: Update, context: ContextTypes.DEFAULT_TYPE):
    text = update.message.text.strip().upper()
    # Only process if it looks like a ticker (2-6 letters)
    if re.match(r'^[A-Z]{1,6}$', text):
        await ask_duration(update, context, text)
    else:
        await update.message.reply_text(
            "أرسل رمز السهم بالإنجليزي مثل: `NVDA` أو `AAPL`",
            parse_mode="Markdown"
        )

async def ask_duration(update: Update, context: ContextTypes.DEFAULT_TYPE, ticker: str):
    keyboard = [
        [
            InlineKeyboardButton("⏱ أسبوع", callback_data=f"analyze|{ticker}|1 week"),
            InlineKeyboardButton("📅 أسبوعين", callback_data=f"analyze|{ticker}|2 weeks"),
        ]
    ]
    reply_markup = InlineKeyboardMarkup(keyboard)
    await update.message.reply_text(
        f"🔍 تحليل سهم *{ticker}*\nاختار مدة الخيار:",
        reply_markup=reply_markup,
        parse_mode="Markdown"
    )

async def handle_callback(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()

    parts = query.data.split("|")
    if len(parts) != 3 or parts[0] != "analyze":
        return

    _, ticker, duration = parts
    dur_ar = "أسبوع" if duration == "1 week" else "أسبوعين"

    await query.edit_message_text(
        f"⏳ جاري تحليل *{ticker}* لمدة {dur_ar}...",
        parse_mode="Markdown"
    )

    try:
        result = analyze_stock(ticker, duration)
        msg = format_signal(ticker, dur_ar, result)
        await query.edit_message_text(msg, parse_mode="Markdown")
    except Exception as e:
        logger.error(f"Analysis error: {e}")
        await query.edit_message_text(
            f"❌ خطأ في تحليل {ticker}. تأكد من الرمز وحاول مجدداً."
        )

# ─── Main ─────────────────────────────────────────────────
def main():
    app = Application.builder().token(TELEGRAM_TOKEN).build()
    app.add_handler(CommandHandler("start", start))
    app.add_handler(CommandHandler("help", help_cmd))
    app.add_handler(CommandHandler("analyze", analyze_cmd))
    app.add_handler(CallbackQueryHandler(handle_callback))
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, handle_message))

    logger.info("✅ Bot is running...")
    app.run_polling(drop_pending_updates=True)

if __name__ == "__main__":
    main()
