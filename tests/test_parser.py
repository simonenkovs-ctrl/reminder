import unittest
from datetime import datetime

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


if __name__ == "__main__":
    unittest.main()
