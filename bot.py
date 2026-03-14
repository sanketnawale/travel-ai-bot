from telegram import Update
from telegram.ext import ApplicationBuilder, MessageHandler, CommandHandler, filters, ContextTypes
from dotenv import load_dotenv
import httpx, os, re

load_dotenv()

PIPELINE_ID = "8f366fa7-2735-4ea2-ae61-2f86a0014c12"
AIRIA_URL = f"https://api.airia.ai/v1/PipelineExecution/{PIPELINE_ID}"
AIRIA_KEY = os.getenv("AIRIA_API_KEY", "").strip()
BOT_USERNAME = "Travel_airia_bot"

def clean_for_telegram(text: str) -> str:
    text = re.sub(r'===ICS_START===.*?===ICS_END===', '', text, flags=re.DOTALL)
    text = re.sub(r'#{1,3} (.+)', r'*\1*', text)
    text = re.sub(r'\n---+\n', '\n\n', text)
    text = re.sub(r'```.*?```', '', text, flags=re.DOTALL)
    text = re.sub(r'\n{3,}', '\n\n', text)
    return text.strip()

async def send_long_message(bot, chat_id: int, text: str):
    chunks = []
    current = ""
    for line in text.split("\n"):
        if len(current) + len(line) + 1 > 4000:
            chunks.append(current)
            current = line
        else:
            current += "\n" + line if current else line
    if current:
        chunks.append(current)
    for chunk in chunks:
        if chunk.strip():
            try:
                await bot.send_message(chat_id, chunk, parse_mode="Markdown")
            except Exception:
                await bot.send_message(chat_id, chunk)

async def send_ics(bot, chat_id: int, reply: str):
    match = re.search(r'===ICS_START===(.*?)===ICS_END===', reply, re.DOTALL)
    if not match:
        return
    ics_content = match.group(1).strip()
    filename = f"/tmp/travel_itinerary_{chat_id}.ics"
    with open(filename, "w") as f:
        f.write(ics_content)
    await bot.send_document(
        chat_id=chat_id,
        document=open(filename, "rb"),
        filename="travel_itinerary.ics",
        caption="📅 *One-tap Calendar Import!*\n⬇️ Tap → ALL stops added!\n✅ Google, Apple & Outlook",
        parse_mode="Markdown"
    )

async def start(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text(
        "🌍 *Welcome to TravelAI Bot!*\n\n"
        "In groups: mention me @Travel_airia_bot\n"
        "In private: just type your trip!\n\n"
        "_Example: Rome, 2 days, €150 budget, flight at 21:00_",
        parse_mode="Markdown"
    )

async def handle(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    chat_id = update.message.chat.id
    chat_type = update.message.chat.type
    user_text = update.message.text or ""

    # In groups → only respond when mentioned
    if chat_type in ["group", "supergroup"]:
        if f"@{BOT_USERNAME}" not in user_text:
            return
        # Remove the mention from message
        user_text = user_text.replace(f"@{BOT_USERNAME}", "").strip()
        if not user_text:
            await update.message.reply_text(
                "🌍 Hi! Ask me to plan your trip!\n"
                "_Example: @Travel_airia_bot Rome 2 days €150_",
                parse_mode="Markdown"
            )
            return

    await ctx.bot.send_chat_action(chat_id, "typing")

    res = httpx.post(AIRIA_URL,
        json={"userInput": user_text},
        headers={"X-API-Key": AIRIA_KEY, "Content-Type": "application/json"},
        timeout=90.0
    )

    try:
        data = res.json()
        reply = (data.get("output") or data.get("result") or
                 data.get("aiAssistantResponse") or data.get("userOutput") or str(data))
    except Exception:
        reply = res.text or "No response from Airia"

    clean = clean_for_telegram(reply)
    await send_long_message(ctx.bot, chat_id, clean)
    await send_ics(ctx.bot, chat_id, reply)

app = ApplicationBuilder().token(os.getenv("TELEGRAM_TOKEN")).build()
app.add_handler(CommandHandler("start", start))
app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, handle))
app.run_polling()
