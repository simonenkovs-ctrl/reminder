import sys
import unittest
from pathlib import Path
from unittest.mock import MagicMock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import gcal_sync


class CalendarEventTests(unittest.TestCase):
    def test_event_body_uses_moscow_time_and_default_duration(self):
        body = gcal_sync._event_body("Встреча", "05.12.2026", "14:30")

        self.assertEqual(body["summary"], "Встреча")
        self.assertEqual(body["start"]["dateTime"], "2026-12-05T14:30:00+03:00")
        self.assertEqual(body["end"]["dateTime"], "2026-12-05T15:00:00+03:00")
        self.assertEqual(body["start"]["timeZone"], "Europe/Moscow")

    @patch.object(gcal_sync, "_calendar_service")
    def test_create_event_inserts_into_primary_calendar(self, service_factory):
        service = MagicMock()
        service_factory.return_value = service

        result = gcal_sync.create_event("Встреча", "05.12.2026", "14:30")

        service.events.return_value.insert.assert_called_once_with(
            calendarId="primary",
            body=gcal_sync._event_body("Встреча", "05.12.2026", "14:30"),
        )
        service.events.return_value.insert.return_value.execute.assert_called_once_with()
        self.assertEqual(result, service.events.return_value.insert.return_value.execute.return_value)

    @patch.object(gcal_sync, "_calendar_service")
    def test_update_event_patches_calendar_event(self, service_factory):
        service = MagicMock()
        service_factory.return_value = service

        result = gcal_sync.update_event(
            "event-123", "Новая встреча", "05.12.2026", "14:30"
        )

        service.events.return_value.patch.assert_called_once_with(
            calendarId="primary",
            eventId="event-123",
            body=gcal_sync._event_body("Новая встреча", "05.12.2026", "14:30"),
        )
        service.events.return_value.patch.return_value.execute.assert_called_once_with()
        self.assertEqual(result, service.events.return_value.patch.return_value.execute.return_value)

    @patch.object(gcal_sync, "_calendar_service")
    def test_delete_event_targets_primary_calendar(self, service_factory):
        service = MagicMock()
        service_factory.return_value = service

        result = gcal_sync.delete_event("event-456")

        service.events.return_value.delete.assert_called_once_with(
            calendarId="primary", eventId="event-456"
        )
        service.events.return_value.delete.return_value.execute.assert_called_once_with()
        self.assertIsNone(result)


if __name__ == "__main__":
    unittest.main()
