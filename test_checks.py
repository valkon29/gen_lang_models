# -*- coding: utf-8 -*-
"""Юнит-тесты автопроверок: каждый критерий ловит свой дефект, эталон проходит всё."""

import unittest

import checks

GOOD = """Листья вянут при мокрой земле чаще всего из-за залива корней: корни
задыхаются без кислорода и гибнут, растение не может пить воду. Проверьте
дренаж и режим полива.
Что сделать:
1. Достаньте растение из горшка и осмотрите корни.
2. Гнилые тёмные корни обрежьте до светлых срезов.
3. Пересадите в рыхлый грунт с дренажем и поливайте реже.

Срочность: скоро
Кто: сам
Категория: полив и корни
Сложность: 3/10"""


class ChecksTests(unittest.TestCase):
    def test_good_answer_passes(self):
        res = checks.check_answer(GOOD)
        self.assertTrue(all(res.values()), res)

    def test_language_english(self):
        bad = "Water your plant " * 30
        self.assertFalse(checks.check_language(bad))

    def test_language_russian_with_latin_name(self):
        text = "Фаленопсис Phalaenopsis — орхидея, " + "поливайте осторожно " * 10
        self.assertTrue(checks.check_language(text))

    def test_language_cjk_hieroglyphs(self):
        text = GOOD.replace("Пересадите в рыхлый грунт", "Пересадите в рыхлый грунт堆积的落叶")
        self.assertFalse(checks.check_language(text))

    def test_structure_no_block(self):
        text = GOOD.replace("Что сделать:", "Рекомендации:")
        self.assertFalse(checks.check_structure(text))

    def test_structure_numbering_gap(self):
        text = GOOD.replace("2. Гнилые", "3. Гнилые")
        self.assertFalse(checks.check_structure(text))

    def test_structure_one_step(self):
        text = GOOD.replace("2. Гнилые тёмные корни обрежьте до светлых срезов.\n", "") \
                   .replace("3. Пересадите в рыхлый грунт с дренажем и поливайте реже.\n", "")
        self.assertFalse(checks.check_structure(text))

    def test_labels_wrong_order(self):
        lines = GOOD.splitlines()
        lines[-4], lines[-3] = lines[-3], lines[-4]  # Кто выше Срочности
        self.assertFalse(checks.check_labels("\n".join(lines)))

    def test_labels_invalid_value(self):
        text = GOOD.replace("Срочность: скоро", "Срочность: немедленно")
        self.assertFalse(checks.check_labels(text))

    def test_labels_missing_line(self):
        text = GOOD.replace("Категория: полив и корни\n", "")
        self.assertFalse(checks.check_labels(text))

    def test_parse_labels(self):
        labels = checks.parse_labels(GOOD)
        self.assertEqual(labels["срочность"], "скоро")
        self.assertEqual(labels["кто"], "сам")
        self.assertEqual(labels["категория"], "полив и корни")
        self.assertEqual(labels["сложность"], 3)

    def test_word_count_too_long(self):
        words = ["слово"] * 160 + [""] * 0
        text = GOOD + " " + " ".join(words)
        self.assertFalse(checks.check_word_count(text))

    def test_word_count_too_short(self):
        self.assertFalse(checks.check_word_count("Поливайте реже."))

    def test_no_repetition_loop(self):
        text = GOOD + "\n" + "Полейте растение. " * 20
        self.assertFalse(checks.check_no_repetition(text))

    def test_no_repetition_good(self):
        self.assertTrue(checks.check_no_repetition(GOOD))


if __name__ == "__main__":
    unittest.main()
