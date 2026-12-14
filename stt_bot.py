import os
import asyncio
import logging
import uuid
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
    waiting_for_edit = State()

def get_confirm_kb(rem_id):
    return InlineKeyboardMarkup(inline_keyboard=[
        [
            InlineKeyboardButton(text="✅ Да", callback_data=f"conf_yes_{rem_id}"),
            InlineKeyboardButton(text="❌ Нет", callback_data=f"conf_no_{rem_id}")
        ]
    ])


def get_item_kb(rem_id):
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="✏️ Изменить", callback_data=f"rem_edit_{rem_id}")],
        [InlineKeyboardButton(text="🗑 Удалить", callback_data=f"rem_delete_{rem_id}")],
    ])


def get_delete_confirm_kb(rem_id):
    return InlineKeyboardMarkup(inline_keyboard=[[
        InlineKeyboardButton(text="Да, удалить", callback_data=f"rem_del_yes_{rem_id}"),
        InlineKeyboardButton(text="Отмена", callback_data=f"rem_del_no_{rem_id}"),
    ]])


def delete_confirmation_text(item):
    description = (
        f"{item.get('date', '—')} {item.get('time', '—')} — "
        f"{item.get('message', '(без текста)')}"
    )
    if item.get("calendar_event_id"):
        return f"Удалить из Google Calendar и локального списка?\n{description}"
    return (
        f"Удалить локальную запись?\n{description}\n"
        "⚠️ У неё нет ID Google-события, поэтому событие в календаре останется."
    )

@dp.message(Command("start"))
async def cmd_start(message: types.Message):
    if message.from_user.id != OWNER_ID:
        return
    await message.answer(
        "Привет! Пришли текст или голос с напоминанием "
        "(например: «завтра в 18:00 забрать посылку»).\n"
        "Команды: /list — список и управление, /del ID — удалить с подтверждением."
    )


@dp.message(Command("help"))
async def cmd_help(message: types.Message):
    if message.from_user.id != OWNER_ID:
        return
    await message.answer(
        "Напиши напоминание обычным текстом или голосом.\n"
        "/list — список с кнопками изменения/удаления\n"
        "/del ID — удалить запись с подтверждением\n"
        "/cancel — отменить ввод при изменении"
    )

@dp.message(Command("list"))
async def cmd_list(message: types.Message):
    if message.from_user.id != OWNER_ID:
        return
    items = store.load()
    if not items:
        await message.answer("Список напоминаний пуст.")
        return

    await message.answer("📅 Мои напоминания. Для каждого можно изменить или удалить:")
    for item in items:
        recurrence = " · ежемесячно" if item.get("recurrence") == "monthly" else ""
        calendar_note = "" if item.get("calendar_event_id") else " · ⚠️ без связи с Calendar"
        text = (
            f"{item.get('date', '—')} {item.get('time', '—')} — "
            f"{item.get('message', '(без текста)')}\n"
            f"ID: {item.get('id', '—')}{recurrence}{calendar_note}"
        )
        await message.answer(text, reply_markup=get_item_kb(item["id"]))


async def delete_reminder(rem_id):
    """Delete the linked calendar event first, then the local record."""
    item = store.find(rem_id)
    if not item:
        return False, "Напоминание не найдено. Обнови список командой /list."
    event_id = item.get("calendar_event_id")
    if event_id:
        try:
            gcal_sync.delete_event(event_id)
        except Exception as exc:
            logging.error("Google Calendar delete failed for %s: %s", rem_id, exc)
            return False, "Не удалил: не получилось удалить событие из Google Calendar. Локальная запись сохранена."
    if not store.delete(rem_id):
        return False, "Локальная запись уже отсутствует."
    note = ""
    if not event_id:
        note = "\n⚠️ У записи нет ID Google-события; удалил только из локального списка."
    return True, "✅ Напоминание удалено." + note


@dp.message(Command("del"))
async def cmd_delete(message: types.Message):
    if message.from_user.id != OWNER_ID:
        return
    parts = (message.text or "").split(maxsplit=1)
    if len(parts) != 2 or len(parts[1].strip()) != 8:
        await message.answer("Формат: /del <ID>\nID можно посмотреть командой /list.")
        return
    rem_id = parts[1].strip().lower()
    if not all(ch in "0123456789abcdef" for ch in rem_id):
        await message.answer("ID должен состоять из 8 шестнадцатеричных символов. Посмотри его в /list.")
        return
    item = store.find(rem_id)
    if not item:
        await message.answer("Напоминание не найдено. Проверь ID командой /list.")
        return
    await message.answer(
        delete_confirmation_text(item),
        reply_markup=get_delete_confirm_kb(rem_id),
    )


@dp.callback_query(F.data.startswith("rem_edit_"))
async def begin_edit(callback: types.CallbackQuery, state: FSMContext):
    if callback.from_user.id != OWNER_ID:
        return
    rem_id = callback.data.removeprefix("rem_edit_")
    item = store.find(rem_id)
    if not item:
        await callback.answer("Напоминание не найдено.", show_alert=True)
        return
    await state.update_data(edit_reminder_id=rem_id)
    await state.set_state(States.waiting_for_edit)
    warning = ""
    if not item.get("calendar_event_id"):
        warning = "\n⚠️ У старой записи нет связи с Google Calendar; изменится только локальная копия."
    await callback.message.answer(
        "Пришли новое напоминание целиком, например: «завтра в 18:00 забрать посылку».\n"
        "Текущая запись останется без изменений, если отменить ввод командой /cancel."
        + warning
    )
    await callback.answer()


@dp.message(Command("cancel"), States.waiting_for_edit)
async def cancel_edit(message: types.Message, state: FSMContext):
    if message.from_user.id != OWNER_ID:
        return
    await state.clear()
    await message.answer("Изменение отменено, запись не менял.")


@dp.message(Command("cancel"))
async def cancel_without_edit(message: types.Message):
    if message.from_user.id != OWNER_ID:
        return
    await message.answer("Сейчас нечего отменять.")


@dp.message(States.waiting_for_edit, F.text)
async def finish_edit(message: types.Message, state: FSMContext):
    if message.from_user.id != OWNER_ID:
        return
    data = await state.get_data()
    rem_id = data.get("edit_reminder_id")
    item = store.find(rem_id)
    if not item:
        await state.clear()
        await message.answer("Напоминание не найдено; обнови список командой /list.")
        return

    date_str, time_str, title = parser.parse(message.text)
    if store.has_duplicate(date_str, time_str, title, exclude_id=rem_id):
        await state.clear()
        await message.answer(
            "Такое напоминание уже есть на эту дату и время; запись не изменил."
        )
        return
    new_recurrence = store.guess_recurrence(title)
    event_id = item.get("calendar_event_id")
    if event_id:
        try:
            gcal_sync.update_event(
                event_id, title, date_str, time_str, recurrence=new_recurrence
            )
        except Exception as exc:
            logging.error("Google Calendar update failed for %s: %s", rem_id, exc)
            await message.answer(
                "Не получилось обновить Google Calendar; локальная запись не изменена. "
                "Попробуй ещё раз позже."
            )
            await state.clear()
            return

    updated = store.update(
        rem_id, date_str, time_str, title, recurrence=new_recurrence
    )
    await state.clear()
    if not updated:
        await message.answer(
            "Не удалось обновить запись: возможно, такого ID больше нет "
            "или уже существует дубль."
        )
        return
    note = ""
    if not event_id:
        note = "\n⚠️ Обновил только локальный список: у старой записи нет ID Google-события."
    await message.answer(
        f"✅ Обновлено: {updated['date']} {updated['time']} — {updated['message']}" + note
    )


@dp.callback_query(F.data.startswith("rem_delete_"))
async def ask_delete(callback: types.CallbackQuery):
    if callback.from_user.id != OWNER_ID:
        return
    rem_id = callback.data.removeprefix("rem_delete_")
    item = store.find(rem_id)
    if not item:
        await callback.answer("Напоминание не найдено.", show_alert=True)
        return
    await callback.message.edit_text(
        delete_confirmation_text(item),
        reply_markup=get_delete_confirm_kb(rem_id),
    )
    await callback.answer()


@dp.callback_query(F.data.startswith("rem_del_yes_"))
async def confirm_delete(callback: types.CallbackQuery):
    if callback.from_user.id != OWNER_ID:
        return
    rem_id = callback.data.removeprefix("rem_del_yes_")
    deleted, result = await delete_reminder(rem_id)
    if deleted:
        await callback.message.edit_text(result)
    else:
        if store.find(rem_id):
            await callback.message.edit_reply_markup(reply_markup=get_item_kb(rem_id))
        else:
            await callback.message.edit_text(result)
        await callback.answer(result, show_alert=True)
        return
    await callback.answer("Удалено.")


@dp.callback_query(F.data.startswith("rem_del_no_"))
async def cancel_delete(callback: types.CallbackQuery):
    if callback.from_user.id != OWNER_ID:
        return
    rem_id = callback.data.removeprefix("rem_del_no_")
    if store.find(rem_id):
        await callback.message.edit_reply_markup(reply_markup=get_item_kb(rem_id))
    else:
        await callback.message.edit_text("Напоминание уже удалено.")
    await callback.answer("Удаление отменено.")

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
    rec, created = store.add(
        pending["date"], pending["time"], pending["message"], recurrence
    )

    gcal_ok = bool(rec.get("calendar_event_id"))
    gcal_err = ""
    if created:
        try:
            ev = gcal_sync.create_event(
                pending["message"], pending["date"], pending["time"],
                recurrence=recurrence,
            )
            event_id = ev.get("id")
            gcal_ok = bool(event_id)
            if event_id:
                store.set_calendar_event_id(rec["id"], event_id)
                rec["calendar_event_id"] = event_id
        except Exception as exc:
            gcal_err = str(exc)[:200]
            logging.error("GCal create failed for %s: %s", rec["id"], exc)

    if created:
        msg = f"✅ Сохранено!\n📅 {rec['date']} {rec['time']}\n📝 {rec['message']}"
    else:
        msg = f"ℹ️ Такое напоминание уже есть; дубль не создавал.\n📅 {rec['date']} {rec['time']}\n📝 {rec['message']}"
    if recurrence == "monthly":
        msg += "\n🔄 Повтор: ежемесячно"
    if gcal_ok:
        msg += "\n\n\U0001F4C5 Записано в Google Календарь"
    elif created:
        msg += "\n\n\u26A0\uFE0F В календарь не записано: " + (gcal_err or "неизвестная ошибка")
    elif not rec.get("calendar_event_id"):
        msg += "\n\n⚠️ У существующей записи нет связанного Google-события."
        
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
