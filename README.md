# Проект по курсу: Генеративные языковые модели

Тема «Растения». Дообучаем `Qwen/Qwen2.5-3B-Instruct` отвечать на вопросы
про растения в формате эталонов курса (данные `provided_data`): причина →
блок «Что сделать:» с шагами → 4 строки меток.

Два этапа:

- РК1 — QLoRA SFT: формат эталона с нуля (`plants_sft.ipynb`, отчёт
  `report1.md`)
- РК2 — DPO поверх SFT: preference-пары из сэмплов самой модели, LoRA поверх
  слитой SFT-модели, сравнение SFT/DPO (`plants_dpo.ipynb`, отчёт
  `report2.md`)

## Структура

```
./
├── checks.py                  # автопроверки ответов (язык, структура, метки, длина, повторы)
├── test_checks.py             # юнит-тесты проверок (15 тестов)
├── plants_sft.ipynb           # РК1: весь пайплайн от бейзлайна до оценки
├── plants_dpo.ipynb           # РК2: preference-датасет, DPO, сравнение SFT/DPO
├── provided_data/             # данные курса (sft train/val, bench с рубриками)
├── provided_data.zip          # архив данных для загрузки в Kaggle/Colab
├── plants-lora.zip            # РК1: веса LoRA-адаптера SFT (на Яндекс Диске
│                              #   https://disk.yandex.ru/d/W_Xx3Eis83wdZw)
├── plants-dpo.zip             # РК2: веса LoRA-адаптера DPO (на Яндекс Диске
│                              #   https://disk.yandex.ru/d/b3X3IJGL_jcsrA)
├── data/
│   └── preference_train.jsonl # РК2: preference-пары (49, datasets.load_dataset)
├── outputs_sft/               # РК1: артефакты финального прогона
├── outputs_dpo/               # РК2: метрики, графики, логи судьи, ответы
│   ├── metrics_dpo.json           # все метрики SFT против DPO
│   ├── dpo_runs.json              # конфигурации beta/lr и истории обучения
│   ├── bench_scores.json          # вердикты судьи по критериям рубрик
│   ├── pairwise.jsonl             # попарные вердикты SFT/DPO
│   ├── dpo_curves.png             # кривые DPO: loss, margins, accuracies
│   ├── metrics_plot.png           # сравнение SFT и DPO
│   └── *.jsonl                    # ответы моделей и кандидаты
├── report1.md                  # отчёт РК1
└── report2.md                  # отчёт РК2
```

## Воспроизведение

Оба ноутбука самодостаточны, работают в Kaggle и Google Colab, промежуточные
результаты пишутся на диск (при обрыве повторный запуск продолжается).

Kaggle (каждый ноутбук):

0. Скачайте архивы весов с Яндекс Диска (ссылки в дереве выше): для РК2
   нужны оба — DPO-адаптер ставится поверх слитой SFT-модели
1. Подключите входы `+ Add Input`: датасет `provided_data` и (для РК2)
   датасет с весами SFT — файл `plants-lora.zip` целиком
2. `File → Import Notebook`, `Accelerator → GPU T4`, `Internet → On`
3. API-ключ судьи — секрет `Add-ons → Secrets` с именем `LLM_API_KEY`
   (без секрета ноутбук запросит ключ в скрытом поле)
4. `Run All` (РК1 ~40–60 минут, РК2 ~1,5 часа)

Colab: `Среда выполнения → T4 GPU → Выполнить всё`, архивы загрузятся по
запросу в разделе данных.

Архитектура: обучаемая модель — Qwen2.5-3B-Instruct (QLoRA, nf4, r=16);
судья — YandexGPT Lite (API Yandex Cloud, модель другого семейства). На
уровне генерации запрещены токены с иероглифами (типовая деградация Qwen на
малых русских данных) — запрет действует для обеих сравниваемых моделей.

Пайплайн РК2: ответы SFT на 50 вопросов → preference-пары (4 сэмпла SFT на
train-вопрос, ранжирование автопроверками + судьёй против эталона) → слияние
SFT с базой → DPO (LoRA, reference = SFT, мини-грид beta/lr по отложенному
loss) → оценка: val, bench-рубрики, попарное судейство со случайным
порядком.

Проверки: `python -m unittest test_checks.py` (15 тестов).
