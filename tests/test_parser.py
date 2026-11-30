import sys
import unittest
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import parser


class CleanTextTests(unittest.TestCase):
    def test_parsed_date_and_time_are_removed_from_title(self):
        base = datetime(2026, 11, 28, 21, 30)
        cases = {
            "завтра в 12:00 купить хлеб": "Купить хлеб",
            "послезавтра позвонить маме": "Позвонить маме",
            "через неделю оплатить квартиру": "Оплатить квартиру",
            "5 декабря в 18:30 встреча": "Встреча",
            "19.12.2026 в 9:00 врач": "Врач",
            "сегодня в 21 час кино": "Кино",
        }
        for phrase, expected_title in cases.items():
            with self.subTest(phrase=phrase):
                self.assertEqual(parser.parse(phrase, base)[2], expected_title)

    def test_hour_and_month_date_variants_are_removed(self):
        cases = {
            "5 числа декабря купить хлеб": "Купить хлеб",
            "декабрь 5 купить хлеб": "Купить хлеб",
            "месяц 5 купить хлеб": "Купить хлеб",
            "в 14 часов созвон с командой": "Созвон с командой",
            "в 7 ч. отправить отчёт": "Отправить отчёт",
            "позавтракать в 9:00 и позвонить": "Позавтракать и позвонить",
        }
        for phrase, expected in cases.items():
            with self.subTest(phrase=phrase):
                self.assertEqual(parser._clean_text(phrase), expected)

    def test_empty_or_too_short_cleanup_keeps_original(self):
        for phrase in ("завтра", "в 12:00", "5 декабря"):
            with self.subTest(phrase=phrase):
                self.assertEqual(parser._clean_text(phrase), phrase)

    def test_words_are_not_cut_by_partial_date_matches(self):
        self.assertEqual(parser._clean_text("позавтракать и позвонить"),
                         "Позавтракать и позвонить")


class DateAndTimeParsingTests(unittest.TestCase):
    def setUp(self):
        self.base = datetime(2026, 11, 28, 21, 30)

    def test_relative_days_weeks_and_boundaries(self):
        cases = {
            "через неделю оплатить квартиру": "05.12.2026",
            "через 1 неделю встреча": "05.12.2026",
            "через 2 недели встреча": "12.12.2026",
            "через день купить хлеб": "29.11.2026",
            "через 2 дня сдать отчёт": "30.11.2026",
            "через 3 дня сдать отчёт": "01.12.2026",
            "позавтракать с мамой": "28.11.2026",
            "позвонить завтра маме": "29.11.2026",
            "послезавтра забрать посылку": "30.11.2026",
            "сегодня купить хлеб": "28.11.2026",
        }
        for phrase, expected_date in cases.items():
            with self.subTest(phrase=phrase):
                self.assertEqual(parser.parse(phrase, self.base)[0], expected_date)

    def test_hour_forms(self):
        cases = {
            "в 14 часов позвонить": "14:00",
            "в 2 часа встреча": "02:00",
            "в 9 час кино": "09:00",
            "в 7 ч. отправить отчёт": "07:00",
            "в 25 часов кино": "09:00",
        }
        for phrase, expected_time in cases.items():
            with self.subTest(phrase=phrase):
                self.assertEqual(parser.parse(phrase, self.base)[1], expected_time)

    def test_reverse_month_date_and_month_day_number(self):
        cases = {
            "декабрь 5 встреча": "05.12.2026",
            "месяц 30 встреча": "30.11.2026",
            "май 5 встреча": "05.05.2027",
            "19.12.2027 врач": "19.12.2027",
            "29.02 врач": "29.02.2028",
            "31.02 врач": "28.11.2026",
            "месяц 32 встреча": "28.11.2026",
        }
        for phrase, expected_date in cases.items():
            with self.subTest(phrase=phrase):
                self.assertEqual(parser.parse(phrase, self.base)[0], expected_date)

    def test_date_cleaner_removes_relative_week_forms(self):
        for phrase in (
            "через день позвонить",
            "через 2 дня позвонить",
            "через неделю позвонить",
            "через 1 неделю позвонить",
            "через 2 недели позвонить",
        ):
            with self.subTest(phrase=phrase):
                self.assertEqual(parser.parse(phrase, self.base)[2], "Позвонить")



if __name__ == "__main__":
    unittest.main()
