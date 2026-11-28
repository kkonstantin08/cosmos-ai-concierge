# План реализации доработок по итогам аудита (итерация 2)

> **Для исполнителя:** следовать TDD (`test-driven-development`), запрету плейсхолдеров (`full-output-enforcement`) и проверке через фактический запуск (`verification-before-completion`). Файлы `mvp/cjm_engine.py`, `mvp/data/holdout_dialogues.json` и смежные файлы hold-out **не модифицируются**.

**Цель:** Интегрировать все замечания пп. 2–10, 4 уточнения пользователя, оформления `1А`/`2А` и три ограничения, пересчитать метрики/графики, пересобрать `.docx/.pdf` (в Microsoft Word, строго ≤ 15 стр. с запасом 3–5 строк), `.pptx` (10 слайдов), `presentation.html`, `README.md`, SVG и подтвердить 100% прохождение всех тестов `pytest -W error`.

**Спецификация:** `docs/superpowers/specs/2026-11-28-cosmos-audit-v2-fixes-design.md`

---

### Задача 1: Расширение `mvp/finance_model.py` (чувствительность `p_detect = 0,25`, ОТА `0,24`, допродажи, совместный стресс и `base_zero_labor`)

**Файлы:**
- Modify: `tests/test_finance_model.py`
- Modify: `mvp/finance_model.py`

**Шаги (TDD):**
- [ ] **Шаг 1 (RED):** Добавить в `tests/test_finance_model.py` тесты на:
  - опциональные параметры `ota_repeat_direct_conversion` и `k_ancillary` в `compute_drivers` и `calculate_all_models`;
  - сохранение базовых значений по умолчанию (`246.50`, `146.35`, `56.96`, `111.01`, `assumption_band`);
  - новые секции в `compute_sensitivity()`: `p_detect` (`0.25 / 0.50 / 0.60`, при `0.25` С2 ≈ `9.8`), `ota_conversion` (`0.00 / 0.12 / 0.24`), `k_ancillary` (`0.00 / 0.50 / 1.00`), `commercial_stress` (`ota_012_anc_050_zero_gri` -> С1 ≈ `10.6`, С2 `< 0`, С3 `< 0`; `base_k_labor_zero_zero_gri` -> С1 ≈ `38.7`);
  - `breakeven_delta_gri["stress_cases"]["base_zero_labor"]`.
- [ ] **Шаг 2:** Запустить `python3 -m pytest tests/test_finance_model.py -v` и убедиться, что новые тесты падают (`FAIL`).
- [ ] **Шаг 3 (GREEN):** Внести минимальные и чистые изменения в `mvp/finance_model.py` (с комментарием про расчётный `ADR = 7 070 ₽` и верхнюю оценку `base_room_revenue_mln`).
- [ ] **Шаг 4:** Запустить `python3 -m pytest tests/test_finance_model.py -v -W error` и убедиться, что все тесты проходят (`PASS`).

---

### Задача 2: Перегенерация `metrics_summary.json` и 5 графиков 300 dpi (`mvp/generate_charts.py`, `mvp/run_benchmarks.py`)

**Файлы:**
- Modify: `tests/test_benchmarks_charts.py`
- Modify: `mvp/generate_charts.py`
- Regenerate: `mvp/artifacts/metrics_summary.json`, `mvp/artifacts/figures/*.png`

**Шаги (TDD):**
- [ ] **Шаг 1 (RED):** Расширить `tests/test_benchmarks_charts.py`:
  - проверки наличия `p_detect`, `ota_conversion`, `k_ancillary`, `commercial_stress` в `metrics_summary.json`;
  - проверки динамического вывода `emergency_recall` с ДИ Уилсона на `fig5_mvp_dashboard.png` и упоминания `GigaChat-3.1-Lightning` / `20B` на `fig2_c4_architecture.png`.
- [ ] **Шаг 2:** Проверить падение новых проверок (`FAIL`).
- [ ] **Шаг 3 (GREEN):** Обновить `_generate_fig2_c4_architecture` и `_generate_fig5_mvp_dashboard` в `mvp/generate_charts.py`, запустить `python3 -m mvp.run_benchmarks` и `python3 -m mvp.generate_charts`.
- [ ] **Шаг 4:** Запустить `python3 -m pytest tests/test_benchmarks_charts.py -v -W error` (`PASS`).

---

### Задача 3: Обновление `generate_full_docx.py` и удержание ≤ 15 страниц в Microsoft Word (`2А` + пп. 2–8, 10 + 4 уточнения)

**Файлы:**
- Modify: `tests/test_documents_compliance.py` (часть про DOCX/PDF)
- Modify: `generate_full_docx.py`
- Regenerate: `Конкурсная_работа_ИИ_Консьерж_Cosmos_2026.docx`, `Конкурсная_работа_ИИ_Консьерж_Cosmos_2026.pdf`

**Шаги (TDD):**
- [ ] **Шаг 1 (RED):** Добавить в `tests/test_documents_compliance.py` проверки DOCX/PDF:
  - Таблица 2 содержит ДИ Уилсона для `Emergency Recall` (`[13,3; 53,1]%` и `[65,7; 96,7]%`) и `Zone 3 Recall`;
  - Отсутствует вводящая в заблуждение формулировка `"разметка одним автором"`; вместо неё — честное описание `synthetic_blind_out_of_design` (50 + 25 кейсов, изолированный ИИ-разметчик без кода `CRI v2`), `CRI v2.1` на новом наборе и оговорка про общий стиль лексики `TF-IDF`;
  - Раздел 2.2 содержит `GigaChat-3.1-Lightning`, `GigaChat-20B-A3B`, ограничение `Ultra (702B)` и план проверки замен, а список источников включает Хабр № 1014478;
  - Раздел 3.4 явно помечает `ADR = 7 070` как расчётную величину (`RevPAR / загрузка`), `19,13` млрд как оценку по фонду на конец года (`11 000` н. при росте `~10%`), приводит нейтральную формулировку загрузки `67,4%` (`+2 п.п.` по релизу) и `~63,3%` (2024 г.), привязывает `[5]` к «44 отеля, 11 000 номеров» во Введении и 3.4, поясняет цель Фазы 1 `p_detect = 0,50` и приводит прямой вывод по `p_detect = 0,25` (`+9,8` млн С2) и совместному стрессу (`+10,6` млн С1 vs `−147,4`/`−93,3` млн С2–С3);
  - Таблица 6 без дубля `146,3 (` (`146 [−13; 366]`);
  - Таблица 7 (`2А`) транспонирована (4 колонки), включает `p_detect = 0,25`, ОТА `0,12 / 0,00`, допродажи `×0,50 / ×0,00`, совместный стресс и формулировку `не требуется (NPV > 0 при ΔGRI = 0)`, а примечание разделяет базовый (`+38,7`) и пессимистичный (`1,37 / 3,43 / 2,45`) профили при `k_labor = 0`;
  - Раздел 3.5 разбит на 4 отдельных абзаца, в п. 3 прямо указан `−13` млн для ядра С1;
  - `ЗАКЛЮЧЕНИЕ` п. 1 содержит recall аварий (`29,4% [13,3; 53,1]%` vs `88,2% [65,7; 96,7]%`) и пояснение `0/10` VIP FP;
  - PDF ≤ 15 страниц через Word с сохранением всех ГОСТ-ограничений (`Times New Roman`, 12/10 pt, интервал 1,0, поля, точная синхронизация СОДЕРЖАНИЕ).
- [ ] **Шаг 2:** Запустить `python3 -m pytest tests/test_documents_compliance.py -k "docx or pdf or citations or obsolete" -v` и подтвердить падение (`FAIL`).
- [ ] **Шаг 3 (GREEN):** Обновить `generate_full_docx.py` с применением заранее запланированных уплотнений (вехи Таблицы 5 в 1 строку, ширина Рисунка 3 `126–128 мм`, сжатие повторов 3.2–3.3, аккуратные интервалы абзацев/ячеек в Главе 3), собрать `.docx` и `.pdf` через Microsoft Word (`python3 generate_full_docx.py`), проверить число страниц и запас свободного места (≥ 3–5 строк на стр. 11 и 15).
- [ ] **Шаг 4:** Запустить тесты соответствия DOCX/PDF (`PASS`).

---

### Задача 4: Синхронизация `.pptx`, `presentation.html`, `README.md` и SVG (`1А` + пп. 2–9)

**Файлы:**
- Modify: `tests/test_documents_compliance.py` (проверки PPTX, HTML, README, SVG)
- Modify: `generate_pptx.py`, `generate_presentation_html.py`, `README.md`, `assets/readme/hero.svg`, `assets/readme/pipeline.svg`
- Regenerate: `Презентация_ИИ_Консьерж_Cosmos_2026.pptx`, `presentation.html`

**Шаги (TDD):**
- [ ] **Шаг 1 (RED):** Обновить проверки PPTX, HTML, README и SVG в `tests/test_documents_compliance.py` (`29,4%`, `[13,3; 53,1]%`, `88,2%`, `[65,7; 96,7]%`, нумерация рисунков `1А` без `Рисунок 3` на слайде 7, запрет `70–80%`, `остаток штата 269`, `GigaChat-3.1-Lightning`, честная разметка hold-out и оговорка про TF-IDF).
- [ ] **Шаг 2:** Проверить падение тестов на старых презентациях/README (`FAIL`).
- [ ] **Шаг 3 (GREEN):** Обновить `generate_pptx.py`, `generate_presentation_html.py`, `README.md`, `assets/readme/hero.svg`, `assets/readme/pipeline.svg`, перегенерировать `.pptx` и `presentation.html`.
- [ ] **Шаг 4:** Запустить полный прогон `python3 -m pytest tests/ -v -W error` и визуально проверить рендер/тексты слайдов и страниц PDF (`PASS`).
