# -*- coding: utf-8 -*-
"""Статистическая проверка сравнений моделей (подготовка к защите).

Только стандартная библиотека: модуль встраивается в ноутбук Kaggle/Colab
без зависимостей. Все тесты двусторонние, парные — каждая модель отвечает
на одни и те же вопросы.

- binom_test: биномиальный (знаковый) тест, H0 — p = 0.5. Для попарного
  судейства (побед A из n) и побед по вопросам bench (ничьи отбрасываются).
- mcnemar_exact: точный тест Мак-Немара для парных бинарных исходов
  (проверка прошла / не прошла у SFT и у DPO на одном вопросе).
- paired_permutation: перестановочный тест для парных разностей (баллы
  bench по вопросам): случайная смена знака разностей.
- bootstrap_ci: доверительный интервал bootstrap для суммы разностей.

Запуск по сохранённым артефактам РК1/РК2: python stats_eval.py
"""

import json
import random
from math import comb


def binom_test(k, n):
    """Двусторонний точный биномиальный тест, H0: p = 0.5."""
    if n == 0:
        return 1.0
    tail = sum(comb(n, i) for i in range(max(k, n - k), n + 1)) / 2 ** n
    return min(1.0, 2 * tail)


def mcnemar_exact(pairs):
    """pairs: список (a_ok, b_ok). Значимы только несовпадающие пары."""
    only_a = sum(1 for a, b in pairs if a and not b)
    only_b = sum(1 for a, b in pairs if b and not a)
    return {"only_a": only_a, "only_b": only_b,
            "p": binom_test(only_b, only_a + only_b)}


def paired_permutation(diffs, n_iter=20000, seed=0):
    """Перестановочный тест со сменой знака: H0 — разности симметричны вокруг 0."""
    rng = random.Random(seed)
    obs = abs(sum(diffs))
    hits = 0
    for _ in range(n_iter):
        s = sum(d if rng.random() < 0.5 else -d for d in diffs)
        hits += abs(s) >= obs
    return (hits + 1) / (n_iter + 1)


def bootstrap_ci(diffs, n_iter=20000, alpha=0.05, seed=0):
    """95% bootstrap-интервал для суммы парных разностей (ресэмплинг вопросов)."""
    rng = random.Random(seed)
    n = len(diffs)
    sums = sorted(sum(rng.choice(diffs) for _ in range(n)) for _ in range(n_iter))
    return sums[int(alpha / 2 * n_iter)], sums[int((1 - alpha / 2) * n_iter) - 1]


def wilson_ci(k, n, z=1.96):
    """95% интервал Уилсона для доли."""
    if n == 0:
        return (0.0, 1.0)
    p = k / n
    d = 1 + z * z / n
    c = (p + z * z / (2 * n)) / d
    h = z * (p * (1 - p) / n + z * z / (4 * n * n)) ** 0.5 / d
    return (max(0.0, c - h), min(1.0, c + h))


def compare_bench(rows, a, b):
    """rows — записи bench_scores с полями points_<a>, points_<b>."""
    diffs = [r[f"points_{b}"] - r[f"points_{a}"] for r in rows]
    wins_b = sum(d > 0 for d in diffs)
    wins_a = sum(d < 0 for d in diffs)
    lo, hi = bootstrap_ci(diffs)
    return {"n": len(rows),
            f"total_{a}": sum(r[f"points_{a}"] for r in rows),
            f"total_{b}": sum(r[f"points_{b}"] for r in rows),
            "diff": sum(diffs), "diff_ci95": [lo, hi],
            "perm_p": paired_permutation(diffs),
            f"wins_{a}": wins_a, f"wins_{b}": wins_b, "ties": len(diffs) - wins_a - wins_b,
            "sign_p": binom_test(wins_b, wins_a + wins_b)}


def pairwise_summary(rows, b="dpo"):
    """Попарные вердикты с полями winner и <b>_first: победы и позиционное смещение."""
    n = len(rows)
    wins_b = sum(r["winner"] == b for r in rows)
    first = sum((r["winner"] == b) == r[f"{b}_first"] for r in rows)
    return {"n": n, f"wins_{b}": wins_b, "share": wins_b / n,
            "share_ci95": list(wilson_ci(wins_b, n)), "p": binom_test(wins_b, n),
            "first_position_wins": first, "position_bias_p": binom_test(first, n)}


def compare_val(val_rows, ans_a, ans_b, checks_mod):
    """Парные сравнения на val: каждая проверка и каждая метка — Мак-Немар."""
    out = {}
    pa = [checks_mod.check_answer(r["answer"]) for r in ans_a]
    pb = [checks_mod.check_answer(r["answer"]) for r in ans_b]
    for name in checks_mod.CHECKS:
        out[name] = mcnemar_exact([(x[name], y[name]) for x, y in zip(pa, pb)])
    la = [checks_mod.parse_labels(r["answer"]) for r in ans_a]
    lb = [checks_mod.parse_labels(r["answer"]) for r in ans_b]
    for key, col in (("срочность", "urgency"), ("кто", "who"), ("категория", "category")):
        out[f"label_{col}"] = mcnemar_exact(
            [(bool(x) and x[key] == row[col], bool(y) and y[key] == row[col])
             for row, x, y in zip(val_rows, la, lb)])
    out["label_difficulty_within1"] = mcnemar_exact(
        [(bool(x) and abs(x["сложность"] - row["difficulty"]) <= 1,
          bool(y) and abs(y["сложность"] - row["difficulty"]) <= 1)
         for row, x, y in zip(val_rows, la, lb)])
    return out


def _read_jsonl(path):
    return [json.loads(l) for l in open(path, encoding="utf-8") if l.strip()]


def _fmt_p(p):
    return f"{p:.3f}" if p >= 0.001 else "<0.001"


def main():
    import checks

    val_rows = _read_jsonl("provided_data/sft/plants-sft-public-val.jsonl")
    report = {}

    # РК1: исходная модель против SFT
    base = _read_jsonl("outputs_sft/baseline_answers.jsonl")
    sft1 = _read_jsonl("outputs_sft/sft_answers.jsonl")
    report["rk1_bench"] = compare_bench(_read_jsonl("outputs_sft/bench_scores.json"), "base", "sft")
    report["rk1_val"] = compare_val(val_rows, [r for r in base if r["split"] == "val"],
                                    [r for r in sft1 if r["split"] == "val"], checks)

    # РК2: SFT против DPO
    sft2 = _read_jsonl("outputs_dpo/sft_answers.jsonl")
    dpo = _read_jsonl("outputs_dpo/dpo_answers.jsonl")
    report["rk2_bench"] = compare_bench(_read_jsonl("outputs_dpo/bench_scores.json"), "sft", "dpo")
    report["rk2_pairwise"] = pairwise_summary(_read_jsonl("outputs_dpo/pairwise.jsonl"))
    report["rk2_val"] = compare_val(val_rows, [r for r in sft2 if r["split"] == "val"],
                                    [r for r in dpo if r["split"] == "val"], checks)

    # смешение алфавитов внутри слова на всех 50 оценочных ответах
    report["script_purity"] = {
        name: {"dirty": sum(not checks.check_script_purity(r["answer"]) for r in rows),
               "n": len(rows)}
        for name, rows in (("base_rk1", base), ("sft_rk1", sft1),
                           ("sft_rk2", sft2), ("dpo_rk2", dpo))}
    report["script_purity_sft_vs_dpo"] = mcnemar_exact(
        [(checks.check_script_purity(a["answer"]), checks.check_script_purity(b["answer"]))
         for a, b in zip(sft2, dpo)])

    # насколько совпадают ответы SFT из РК1 и РК2 (одна модель, разная загрузка)
    same = sum(a["answer"].strip() == b["answer"].strip() for a, b in zip(sft1, sft2))
    report["sft_rk1_vs_rk2_identical_answers"] = {"same": same, "n": len(sft1)}

    with open("outputs_dpo/stats.json", "w", encoding="utf-8") as f:
        json.dump(report, f, ensure_ascii=False, indent=2)

    b1, b2, pw = report["rk1_bench"], report["rk2_bench"], report["rk2_pairwise"]
    print("РК1 bench base→SFT: сумма {:+d}→{:+d}, разница {:+d}, 95% ДИ [{:+d}; {:+d}], "
          "перест. p={}, победы {}:{} (ничьих {}), знаковый p={}".format(
              b1["total_base"], b1["total_sft"], b1["diff"], *b1["diff_ci95"],
              _fmt_p(b1["perm_p"]), b1["wins_base"], b1["wins_sft"], b1["ties"],
              _fmt_p(b1["sign_p"])))
    print("РК2 bench SFT→DPO (n={}): сумма {:+d}→{:+d}, разница {:+d}, 95% ДИ [{:+d}; {:+d}], "
          "перест. p={}, победы {}:{} (ничьих {}), знаковый p={}".format(
              b2["n"], b2["total_sft"], b2["total_dpo"], b2["diff"], *b2["diff_ci95"],
              _fmt_p(b2["perm_p"]), b2["wins_sft"], b2["wins_dpo"], b2["ties"],
              _fmt_p(b2["sign_p"])))
    print("РК2 попарно: DPO {}/{} ({:.0%}, 95% ДИ {:.0%}–{:.0%}), p={}; первая позиция "
          "выиграла {}/{}, p={}".format(
              pw["wins_dpo"], pw["n"], pw["share"], *pw["share_ci95"], _fmt_p(pw["p"]),
              pw["first_position_wins"], pw["n"], _fmt_p(pw["position_bias_p"])))
    for stage in ("rk1_val", "rk2_val"):
        print(f"{stage} (Мак-Немар, только у A / только у B, p):")
        for k, v in report[stage].items():
            print(f"   {k:<26} {v['only_a']:>2} / {v['only_b']:<2} p={_fmt_p(v['p'])}")
    print("смешение алфавитов (ответов с дефектом из 50):",
          {k: v["dirty"] for k, v in report["script_purity"].items()},
          "SFT→DPO Мак-Немар p=" + _fmt_p(report["script_purity_sft_vs_dpo"]["p"]))
    s = report["sft_rk1_vs_rk2_identical_answers"]
    print(f"ответы SFT РК1 и РК2 совпадают текстом: {s['same']}/{s['n']}")
    print("сохранено: outputs_dpo/stats.json")


if __name__ == "__main__":
    main()
