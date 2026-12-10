import os
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
os.environ.setdefault("TELEGRAM_BOT_TOKEN", "123456:test-token")
os.environ.setdefault("GROQ_API_KEY", "test-groq-key")

import stt_bot
import store


class FakeState:
    def __init__(self, data=None):
        self.data = data or {}
        self.cleared = False
        self.state = None

    async def get_data(self):
        return self.data

    async def update_data(self, **kwargs):
        self.data.update(kwargs)

    async def set_state(self, state):
        self.state = state

    async def clear(self):
        self.cleared = True
        self.data = {}


class FakeMessage:
    def __init__(self, text="", user_id=stt_bot.OWNER_ID):
        self.text = text
        self.from_user = SimpleNamespace(id=user_id)
        self.answers = []
        self.edited_text = None
        self.reply_markup = None

    async def answer(self, text, reply_markup=None):
        self.answers.append(text)
        self.reply_markup = reply_markup

    async def edit_text(self, text):
        self.edited_text = text

    async def edit_reply_markup(self, reply_markup=None):
        self.reply_markup = reply_markup


class FakeCallback:
    def __init__(self, data, message=None, user_id=stt_bot.OWNER_ID):
        self.data = data
        self.message = message or FakeMessage()
        self.from_user = SimpleNamespace(id=user_id)
        self.answers = []

    async def answer(self, text=None, show_alert=False):
        self.answers.append((text, show_alert))


class BotManagementTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.tempdir = tempfile.TemporaryDirectory()
        self.path = Path(self.tempdir.name) / "reminders.json"
        self.path.write_text("[]", encoding="utf-8")
        self.path_patch = patch.object(store, "PATH", str(self.path))
        self.path_patch.start()

    def tearDown(self):
        self.path_patch.stop()
        self.tempdir.cleanup()

    async def test_del_command_shows_confirmation_without_deleting(self):
        item, _ = store.add("01.12.2026", "12:00", "Купить хлеб")
        message = FakeMessage(f"/del {item['id']}")

        await stt_bot.cmd_delete(message)

        self.assertEqual(len(store.load()), 1)
        self.assertIn("Удалить локальную запись", message.answers[0])
        self.assertIn("событие в календаре останется", message.answers[0])
        self.assertEqual(
            message.reply_markup.inline_keyboard[0][0].callback_data,
            f"rem_del_yes_{item['id']}",
        )

    async def test_list_renders_each_reminder_with_management_buttons(self):
        first, _ = store.add("01.12.2026", "12:00", "Первая задача")
        second, _ = store.add("02.12.2026", "13:00", "Вторая задача")
        message = FakeMessage("/list")

        await stt_bot.cmd_list(message)

        self.assertEqual(len(message.answers), 1 + 2)
        self.assertIn("Первая задача", message.answers[1])
        self.assertIn("Вторая задача", message.answers[2])
        self.assertEqual(
            message.reply_markup.inline_keyboard[0][0].callback_data,
            f"rem_edit_{second['id']}",
        )
        self.assertNotEqual(first["id"], second["id"])

    async def test_edit_calendar_failure_keeps_local_record(self):
        item, _ = store.add("01.12.2026", "12:00", "Старая задача")
        store.set_calendar_event_id(item["id"], "event-123")
        state = FakeState({"edit_reminder_id": item["id"]})
        message = FakeMessage("завтра в 14:00 новая задача")

        with patch.object(
            stt_bot.gcal_sync, "update_event", side_effect=RuntimeError("offline")
        ), patch.object(stt_bot.logging, "error"):
            await stt_bot.finish_edit(message, state)

        self.assertEqual(store.find(item["id"])["message"], "Старая задача")
        self.assertIn("локальная запись не изменена", message.answers[0])
        self.assertTrue(state.cleared)

    async def test_edit_duplicate_is_rejected_before_calendar_patch(self):
        existing, _ = store.add("01.12.2026", "12:00", "Задача")
        item, _ = store.add("02.12.2026", "13:00", "Другая задача")
        state = FakeState({"edit_reminder_id": item["id"]})
        message = FakeMessage("01.12.2026 в 12:00 задача")

        with patch.object(stt_bot.gcal_sync, "update_event") as update_event:
            await stt_bot.finish_edit(message, state)

        update_event.assert_not_called()
        self.assertEqual(store.find(item["id"])["message"], "Другая задача")
        self.assertIsNotNone(store.find(existing["id"]))
        self.assertIn("уже есть", message.answers[0])

    async def test_delete_failure_in_calendar_preserves_local_record(self):
        item, _ = store.add("01.12.2026", "12:00", "Купить хлеб")
        store.set_calendar_event_id(item["id"], "event-123")

        with patch.object(
            stt_bot.gcal_sync, "delete_event", side_effect=RuntimeError("offline")
        ), patch.object(stt_bot.logging, "error"):
            deleted, response = await stt_bot.delete_reminder(item["id"])

        self.assertFalse(deleted)
        self.assertIn("Локальная запись сохранена", response)
        self.assertIsNotNone(store.find(item["id"]))

    async def test_stale_delete_confirmation_does_not_restore_buttons(self):
        callback = FakeCallback("rem_del_yes_deadbeef")

        with patch.object(stt_bot, "delete_reminder", new=AsyncMock(
            return_value=(False, "Напоминание не найдено.")
        )), patch.object(store, "find", return_value=None):
            await stt_bot.confirm_delete(callback)

        self.assertEqual(callback.message.edited_text, "Напоминание не найдено.")
        self.assertIsNone(callback.message.reply_markup)
        self.assertTrue(callback.answers[0][1])

    async def test_delete_legacy_record_warns_it_only_removes_local_copy(self):
        item, _ = store.add("01.12.2026", "12:00", "Старое напоминание")

        deleted, response = await stt_bot.delete_reminder(item["id"])

        self.assertTrue(deleted)
        self.assertIn("только из локального списка", response)
        self.assertIsNone(store.find(item["id"]))

    async def test_cancel_edit_clears_fsm_without_changing_record(self):
        item, _ = store.add("01.12.2026", "12:00", "Не менять")
        state = FakeState({"edit_reminder_id": item["id"]})
        message = FakeMessage("/cancel")

        await stt_bot.cancel_edit(message, state)

        self.assertTrue(state.cleared)
        self.assertEqual(store.find(item["id"])["message"], "Не менять")
        self.assertIn("отменено", message.answers[0])

    async def test_del_prompt_says_calendar_will_be_deleted_when_linked(self):
        item, _ = store.add("01.12.2026", "12:00", "Новая задача")
        store.set_calendar_event_id(item["id"], "event-abc")
        message = FakeMessage(f"/del {item['id']}")

        await stt_bot.cmd_delete(message)

        self.assertIn("из Google Calendar и локального списка", message.answers[0])

    async def test_edit_legacy_prompt_warns_calendar_will_not_change(self):
        item, _ = store.add("01.12.2026", "12:00", "Старая задача")
        callback = FakeCallback(f"rem_edit_{item['id']}")
        state = FakeState()

        await stt_bot.begin_edit(callback, state)

        self.assertIn("изменится только локальная копия", callback.message.answers[0])

    async def test_delete_confirmation_removes_calendar_and_local_record(self):
        item, _ = store.add("01.12.2026", "12:00", "Купить хлеб")
        store.set_calendar_event_id(item["id"], "event-123")
        callback = FakeCallback(f"rem_del_yes_{item['id']}")

        with patch.object(stt_bot.gcal_sync, "delete_event") as delete_event:
            await stt_bot.confirm_delete(callback)

        delete_event.assert_called_once_with("event-123")
        self.assertIsNone(store.find(item["id"]))
        self.assertEqual(callback.message.edited_text, "✅ Напоминание удалено.")

    async def test_edit_updates_calendar_then_local_record(self):
        item, _ = store.add("01.12.2026", "12:00", "Старая задача")
        store.set_calendar_event_id(item["id"], "event-123")
        state = FakeState({"edit_reminder_id": item["id"]})
        message = FakeMessage("завтра в 14:00 новая задача")

        with patch.object(stt_bot.gcal_sync, "update_event") as update_event:
            await stt_bot.finish_edit(message, state)

        update_event.assert_called_once()
        args = update_event.call_args.args
        self.assertEqual(args[0], "event-123")
        updated = store.find(item["id"])
        self.assertEqual(updated["message"], "Новая задача")
        self.assertEqual(updated["calendar_event_id"], "event-123")
        self.assertTrue(state.cleared)
        self.assertIn("Обновлено", message.answers[0])

    async def test_duplicate_confirmation_does_not_create_second_calendar_event(self):
        pending = {
            "date": "01.12.2026",
            "time": "12:00",
            "message": "Купить хлеб",
            "id": "pending1",
        }
        state = FakeState({"pending": pending})
        callback = FakeCallback("conf_yes_pending1")
        with patch.object(stt_bot.gcal_sync, "create_event", return_value={"id": "event-123"}) as create_event:
            await stt_bot.conf_yes(callback, state)
            await stt_bot.conf_yes(callback, state)

        create_event.assert_called_once()
        self.assertEqual(len(store.load()), 1)
        self.assertEqual(store.load()[0]["calendar_event_id"], "event-123")


if __name__ == "__main__":
    unittest.main()
