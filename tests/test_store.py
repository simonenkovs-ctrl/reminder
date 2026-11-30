import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import store


class ReminderStoreTests(unittest.TestCase):
    def setUp(self):
        self.tempdir = tempfile.TemporaryDirectory()
        self.path = Path(self.tempdir.name) / "reminders.json"
        self.path.write_text("[]", encoding="utf-8")
        self.path_patch = patch.object(store, "PATH", str(self.path))
        self.path_patch.start()

    def tearDown(self):
        self.path_patch.stop()
        self.tempdir.cleanup()

    def test_add_and_duplicate_suppression_normalizes_case_and_spaces(self):
        first, created = store.add("01.12.2026", "12:00", "Купить хлеб")
        duplicate, duplicate_created = store.add(
            "01.12.2026", "12:00", "  купить   хлеб  "
        )

        self.assertTrue(created)
        self.assertFalse(duplicate_created)
        self.assertEqual(first["id"], duplicate["id"])
        self.assertEqual(len(store.load()), 1)

    def test_different_date_or_time_is_not_a_duplicate(self):
        store.add("01.12.2026", "12:00", "Купить хлеб")
        _, created = store.add("02.12.2026", "12:00", "Купить хлеб")
        _, created_later = store.add("01.12.2026", "13:00", "Купить хлеб")

        self.assertTrue(created)
        self.assertTrue(created_later)
        self.assertEqual(len(store.load()), 3)

    def test_update_refuses_to_create_a_duplicate(self):
        first, _ = store.add("01.12.2026", "12:00", "Первое")
        second, _ = store.add("02.12.2026", "12:00", "Второе")

        result = store.update(
            second["id"], "01.12.2026", "12:00", "Первое"
        )

        self.assertIsNone(result)
        self.assertEqual(store.find(second["id"])["message"], "Второе")
        self.assertEqual(len(store.load()), 2)

    def test_update_preserves_calendar_id_and_recomputes_recurrence(self):
        item, _ = store.add("01.12.2026", "12:00", "Встреча")
        store.set_calendar_event_id(item["id"], "calendar-id-123")

        updated = store.update(item["id"], "02.12.2026", "09:00", "Оплатить кредит")

        self.assertEqual(updated["date"], "02.12.2026")
        self.assertEqual(updated["recurrence"], "monthly")
        self.assertEqual(updated["calendar_event_id"], "calendar-id-123")

    def test_delete_is_idempotent_and_only_removes_matching_id(self):
        first, _ = store.add("01.12.2026", "12:00", "Первое")
        second, _ = store.add("02.12.2026", "12:00", "Второе")

        self.assertTrue(store.delete(first["id"]))
        self.assertFalse(store.delete(first["id"]))
        self.assertEqual([item["id"] for item in store.load()], [second["id"]])

    def test_unknown_update_and_calendar_link_leave_data_unchanged(self):
        item, _ = store.add("01.12.2026", "12:00", "Встреча")
        before = json.loads(self.path.read_text(encoding="utf-8"))

        self.assertIsNone(store.update("missing", "02.12.2026", "09:00", "X"))
        self.assertIsNone(store.set_calendar_event_id("missing", "event-id"))
        self.assertEqual(store.load(), before)


if __name__ == "__main__":
    unittest.main()
