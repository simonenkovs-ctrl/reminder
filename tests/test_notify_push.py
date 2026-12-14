import sys
import tempfile
import unittest
from datetime import datetime
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import notify_push

MSK = notify_push.MSK


def at(year, month, day, hour=0, minute=0):
    return datetime(year, month, day, hour, minute, tzinfo=MSK)


class DueOccurrenceTests(unittest.TestCase):
    def test_one_time_reminder_due_when_time_passed_today(self):
        item = {"date": "25.12.2026", "time": "10:00"}
        now = at(2026, 12, 25, 10, 30)

        self.assertEqual(notify_push.due_occurrence(item, now), at(2026, 12, 25, 10))

    def test_future_time_today_is_not_due_yet(self):
        item = {"date": "25.12.2026", "time": "10:00"}
        now = at(2026, 12, 25, 9, 59)

        self.assertIsNone(notify_push.due_occurrence(item, now))

    def test_other_day_is_not_due(self):
        item = {"date": "25.12.2026", "time": "10:00"}
        now = at(2026, 12, 26, 11, 0)

        self.assertIsNone(notify_push.due_occurrence(item, now))

    def test_monthly_reminder_due_on_matching_day(self):
        item = {"date": "25.06.2026", "time": "09:00", "recurrence": "monthly"}
        now = at(2026, 12, 25, 9, 30)

        self.assertEqual(notify_push.due_occurrence(item, now), at(2026, 12, 25, 9))

    def test_monthly_reminder_not_due_on_other_day(self):
        item = {"date": "25.06.2026", "time": "09:00", "recurrence": "monthly"}
        now = at(2026, 12, 26, 9, 30)

        self.assertIsNone(notify_push.due_occurrence(item, now))

    def test_monthly_clamps_to_short_month_end(self):
        item = {"date": "31.01.2026", "time": "08:00", "recurrence": "monthly"}
        now = at(2027, 2, 28, 9, 0)

        self.assertEqual(notify_push.due_occurrence(item, now), at(2027, 2, 28, 8))

    def test_monthly_leap_day_clamps_in_common_year(self):
        item = {"date": "29.02.2024", "time": "08:00", "recurrence": "monthly"}
        now = at(2027, 2, 28, 8, 30)

        self.assertEqual(notify_push.due_occurrence(item, now), at(2027, 2, 28, 8))

    def test_malformed_record_is_skipped(self):
        now = at(2026, 12, 25, 10, 0)
        self.assertIsNone(notify_push.due_occurrence({"date": "нет"}, now))
        self.assertIsNone(
            notify_push.due_occurrence({"date": "25.13.2026", "time": "10:00"}, now)
        )

    def test_sent_key_distinguishes_occurrences(self):
        item = {"id": "abc"}
        key = notify_push.sent_key(item, at(2026, 12, 25, 10))

        self.assertEqual(key, "abc:2026-12-25")


class MainFlowTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.sent_log = Path(self.tmp.name) / "sent_log.json"
        self.items = []
        self.log_patch = patch.object(notify_push, "SENT_LOG", self.sent_log)
        self.load_patch = patch.object(
            notify_push.store, "load", lambda: list(self.items)
        )
        self.log_patch.start()
        self.load_patch.start()

    def tearDown(self):
        self.log_patch.stop()
        self.load_patch.stop()
        self.tmp.cleanup()

    def run_main(self, now, sent_texts):
        with patch.object(notify_push, "now_msk", return_value=now), patch.object(
            notify_push, "send", side_effect=lambda text: sent_texts.append(text) or True
        ):
            return notify_push.main()

    def test_second_run_does_not_resend_same_occurrence(self):
        self.items = [{"id": "r1", "date": "25.12.2026", "time": "10:00",
                       "message": "Купить хлеб"}]
        now = at(2026, 12, 25, 10, 30)
        sent_texts = []

        self.run_main(now, sent_texts)
        self.run_main(now, sent_texts)

        self.assertEqual(len(sent_texts), 1)
        self.assertIn("Купить хлеб", sent_texts[0])
        self.assertTrue(self.sent_log.exists())

    def test_monthly_reminder_fires_every_month(self):
        self.items = [{"id": "r2", "date": "15.01.2026", "time": "09:00",
                       "message": "Оплата", "recurrence": "monthly"}]
        sent_texts = []

        self.run_main(at(2026, 12, 15, 9, 10), sent_texts)
        self.run_main(at(2027, 1, 15, 9, 10), sent_texts)

        self.assertEqual(len(sent_texts), 2)

    def test_send_failure_is_not_recorded_and_retried_next_run(self):
        self.items = [{"id": "r3", "date": "25.12.2026", "time": "10:00",
                       "message": "Важное"}]
        now = at(2026, 12, 25, 10, 30)
        calls = []

        def flaky(text):
            calls.append(text)
            return len(calls) > 1

        with patch.object(notify_push, "now_msk", return_value=now), patch.object(
            notify_push, "send", side_effect=flaky
        ):
            self.assertEqual(notify_push.main(), 0)
            self.assertEqual(notify_push.main(), 0)

        self.assertEqual(len(calls), 2)
        self.assertTrue(self.sent_log.exists())


if __name__ == "__main__":
    unittest.main()