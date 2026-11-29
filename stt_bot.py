import os
import asyncio
import logging
import uuid
from datetime import datetime

from aiogram import Bot, Dispatcher, types, F
from aiogram.filters import Command
from aiogram.types import InlineKeyboardMarkup, InlineKeyboardButton
from aiogram.fsm.state import State, StatesGroup
from aiogram.fsm.context import FSMContext

from groq import Groq
from dotenv import load_dotenv

import parser
import store
import gcal_sync

# Загрузка конфига
load_dotenv("config/reminders.env")
BOT_TOKEN = os.getenv("TELEGRAM_BOT_TOKEN")
GROQ_API_KEY = os.getenv("GROQ_API_KEY")
OWNER_ID = 1985506718

if not BOT_TOKEN or not GROQ_API_KEY:
    print("Error: Missing tokens in config/reminders.env")
    exit(1)

bot = Bot(token=BOT_TOKEN)
dp = Dispatcher()
groq_client = Groq(api_key=GROQ_API_KEY)

class States(StatesGroup):
    waiting_for_confirm = State()

def get_confirm_kb(rem_id):
    return InlineKeyboardMarkup(inline_keyboard=[
        [
            InlineKeyboardButton(text="✅ Да", callback_data=f"conf_yes_{rem_id}"),
            InlineKeyboardButton(text="❌ Нет", callback_data=f"conf_no_{rem_id}")
        ]
    ])

@dp.message(Command("start"))
async def cmd_start(message: types.Message):
    if message.from_user.id != OWNER_ID: return
    await message.answer("Привет! Я твой личный бот напоминаний. Пришли мне текст или голос (например: 'Завтра в 18:00 забрать посылку').")

@dp.message(Command("list"))
async def cmd_list(message: types.Message):
    if message.from_user.id != OWNER_ID: return
    items = store.load()
    if not items:
        await message.answer("Список напоминаний пуст.")
        return
    
    res = "📅 Мои напоминания:\n\n"
    for i in items:
        rec = f"• {i['date']} {i['time']} — {i['message']} ({i['recurrence']})"
        res += rec + "\n"
    await message.answer(res)

async def process_text_input(message: types.Message, text: str, state: FSMContext):
    date_str, time_str, clean_text = parser.parse(text)
    rem_id = uuid.uuid4().hex[:8]
    
    await state.update_data(pending={
        "date": date_str,
        "time": time_str,
        "message": clean_text,
        "id": rem_id
    })
    
    text_msg = f"📝 Распознал:\n«{clean_text}»\n📅 {date_str} в {time_str} МСК\n\nВерно?"
    await message.answer(text_msg, reply_markup=get_confirm_kb(rem_id))

@dp.message(F.voice)
async def handle_voice(message: types.Message, state: FSMContext):
    if message.from_user.id != OWNER_ID: return
    
    file_info = await bot.get_file(message.voice.file_id)
    file_path = f"data/{message.voice.file_id}.ogg"
    await bot.download_file(file_info.file_path, file_path)
    
    try:
        with open(file_path, "rb") as audio:
            transcription = groq_client.audio.transcriptions.create(
                file=(file_path, audio),
                model="whisper-large-v3",
                language="ru",
                prompt="Русская речь. Личные напоминания. Сроки: завтра, через неделю, 5 декабря, в 18:30.",
                temperature=0,
                response_format="text"
            )
        await process_text_input(message, transcription, state)
    except Exception as e:
        logging.error(f"STT Error: {e}")
        await message.answer("❌ Ошибка при распознавании голоса.")
    finally:
        if os.path.exists(file_path):
            os.remove(file_path)

@dp.message()
async def handle_any_text(message: types.Message, state: FSMContext):
    if message.from_user.id != OWNER_ID: return
    
    text = message.text
    if text and text.startswith("/remind "):
        text = text[8:]
    
    if text:
        await process_text_input(message, text, state)

@dp.callback_query(F.data.startswith("conf_yes_"))
async def conf_yes(callback: types.CallbackQuery, state: FSMContext):
    if callback.from_user.id != OWNER_ID: return
    
    data = await state.get_data()
    pending = data.get("pending")
    if not pending:
        await callback.answer("Ошибка: данные потеряны.")
        return
    
    recurrence = store.guess_recurrence(pending["message"])
    rec = store.add(pending["date"], pending["time"], pending["message"], recurrence)
    
    gcal_ok = False
    gcal_err = ''
    try:
        ev = gcal_sync.create_event(pending["message"], pending["date"], pending["time"])
        gcal_ok = bool(ev.get("id"))
    except Exception as e:
        gcal_err = str(e)[:200]
        logging.error(f"GCal error: {e}")

    msg = f"✅ Сохранено!\n📅 {rec['date']} {rec['time']}\n📝 {rec['message']}"
    if recurrence == "monthly":
        msg += "\n🔄 Повтор: ежемесячно"
    if gcal_ok:
        msg += "\n\n\U0001F4C5 Записано в Google Календарь"
    else:
        msg += "\n\n\u26A0\uFE0F В календарь не записано: " + (gcal_err or "неизвестная ошибка")
        
    await callback.message.edit_text(msg)
    await state.clear()
    await callback.answer()

@dp.callback_query(F.data.startswith("conf_no_"))
async def conf_no(callback: types.CallbackQuery, state: FSMContext):
    if callback.from_user.id != OWNER_ID: return
    await callback.message.edit_text("❌ Отменено.")
    await state.clear()
    await callback.answer()

async def main():
    logging.basicConfig(level=logging.INFO)
    await dp.start_polling(bot)

if __name__ == "__main__":
    asyncio.run(main())
