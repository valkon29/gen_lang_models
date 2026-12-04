# -*- coding: utf-8 -*-
"""Автопроверки ответов ассистента по теме «Растения» (данные курса).

Формат эталонного ответа:

    <2-4 предложения: вероятная причина и почему>
    Что сделать:
    1. ...
    2. ...
    Срочность: планово | скоро | срочно
    Кто: сам | специалист
    Категория: <текст>
    Сложность: N/10

Требования курса: 2-5 шагов с нумерацией подряд с 1, не больше 150 слов,
без markdown-заголовков, в конце ровно 4 строки меток в этом порядке.
"""

import re

CYRILLIC_RE = re.compile(r"[а-яё]", re.IGNORECASE)
LATIN_RE = re.compile(r"[a-z]", re.IGNORECASE)

# иероглифы, кана, CJK-пунктуация и полноширинные формы
CJK_RE = re.compile(r"[\u3000-\u30ff\u3400-\u4dbf\u4e00-\u9fff\uf900-\ufaff\uff00-\uffef]")

# строка шага: "1. текст" / "2) текст" (с точкой или скобкой)
STEP_RE = re.compile(r"^\s*(\d+)[.)]\s+\S", re.MULTILINE)

# 4 строки меток: имя -> допустимое значение (регулярка)
LABEL_LINES = [
    ("Срочность", r"планово|скоро|срочно"),
    ("Кто", r"сам|специалист"),
    ("Категория", r"[^\s].*"),
    ("Сложность", r"10|[1-9]"),
]
MAX_WORDS = 150
MIN_WORDS = 10

# повторы: дубли строк/предложений и 5-словные шинглы
SENTENCE_SPLIT_RE = re.compile(r"[.!?]+[\s\n]")
SHINGLE_SIZE = 5
MAX_SHINGLE_REPEATS = 2


def check_language(text):
    """Ответ по русскому вопросу — русский: доля кириллицы среди букв >= 0.5
    и ни одного CJK-символа.

    Порог 0.5, а не 1.0: латинские видовые названия (Phalaenopsis) легитимны.
    Иероглифы запрещены явно: доля кириллицы их не видит (они не входят в
    знаменатель), а вкрапления китайского — реальная деградация Qwen на малых
    русских данных.
    """
    if CJK_RE.search(text):
        return False
    letters = CYRILLIC_RE.findall(text) + LATIN_RE.findall(text)
    if len(letters) < 20:
        return False
    return len(CYRILLIC_RE.findall(text)) / len(letters) >= 0.5


def check_structure(text):
    """Блок "Что сделать:" с 2-5 шагами, пронумерованными подряд с 1."""
    if "Что сделать:" not in text:
        return False
    nums = [int(m.group(1)) for m in STEP_RE.finditer(text)]
    if not 2 <= len(nums) <= 5:
        return False
    return nums == list(range(1, len(nums) + 1))


def parse_labels(text):
    """Достаёт 4 строки меток из конца ответа.

    Возвращает {"срочность": ..., "кто": ..., "категория": ..., "сложность": int}
    или None, если хвост не совпадает с шаблоном.
    """
    lines = [l.strip() for l in text.strip().splitlines() if l.strip()]
    if len(lines) < 4:
        return None
    tail = lines[-4:]
    out = {}
    for line, (name, value_re) in zip(tail, LABEL_LINES):
        m = re.fullmatch(name + r"\s*:\s*(" + value_re + r")\s*(?:/\s*10)?",
                         line, re.IGNORECASE)
        if not m:
            return None
        out[name.lower()] = m.group(1)
    out["сложность"] = int(out["сложность"])
    return out


def check_labels(text):
    """В конце ровно 4 строки меток в заданном порядке, срочность и кто —
    из допустимых значений, сложность — целое 1-10."""
    return parse_labels(text) is not None


def check_word_count(text):
    """Не больше 150 слов (требование курса); пустой ответ тоже не проходит."""
    return MIN_WORDS <= len(text.split()) <= MAX_WORDS


def check_no_repetition(text):
    """Нет дублей строк и предложений; 5-словные шинглы встречаются <= 2 раз.

    Типовая деградация SFT на малых данных — зацикливание текста.
    """
    lines = [l.strip() for l in text.splitlines() if l.strip()]
    if len(lines) != len(set(lines)):
        return False
    sentences = [s.strip().lower() for s in SENTENCE_SPLIT_RE.split(text) if s.strip()]
    if len(sentences) != len(set(sentences)):
        return False
    words = re.findall(r"[а-яёa-z0-9]+", text.lower())
    shingles = [" ".join(words[i:i + SHINGLE_SIZE])
                for i in range(len(words) - SHINGLE_SIZE + 1)]
    if not shingles:
        return True
    counts = {}
    for s in shingles:
        counts[s] = counts.get(s, 0) + 1
    return max(counts.values()) <= MAX_SHINGLE_REPEATS


CHECKS = {
    "language": check_language,
    "structure": check_structure,
    "labels": check_labels,
    "word_count": check_word_count,
    "no_repetition": check_no_repetition,
}


def check_answer(answer):
    """Все проверки для одного ответа -> dict {имя: bool}."""
    return {name: fn(answer) for name, fn in CHECKS.items()}


def check_file(path):
    """Прогоняет все проверки по jsonl-файлу с колонкой answer.

    Возвращает {имя проверки: число прошедших} и печатает номера битых строк.
    """
    import json

    rows = [json.loads(line) for line in open(path, encoding="utf-8") if line.strip()]
    stats = {name: 0 for name in CHECKS}
    for i, row in enumerate(rows, 1):
        res = check_answer(row["answer"])
        failed = [n for n, ok in res.items() if not ok]
        if failed:
            print(f"строка {i}: не прошла {', '.join(failed)}")
        for n, ok in res.items():
            stats[n] += ok
    print(f"итог: {len(rows)} ответов, " +
          ", ".join(f"{n} {stats[n]}/{len(rows)}" for n in CHECKS))
    return stats


if __name__ == "__main__":
    import sys
    if len(sys.argv) != 2:
        print("Использование: python checks.py <answers.jsonl>")
        sys.exit(1)
    check_file(sys.argv[1])
