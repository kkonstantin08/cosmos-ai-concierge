# Процесс разработки и воспроизведения артефактов

В документе описана инженерная организация репозитория `cosmos-ai-concierge` (версия `v1.1.0`), порядок воспроизведения расчётов и правила обращения с замороженными контрольными данными.

## 1. Структура каталогов

- `mvp/` — открытый прототип на Python / FastAPI / SQLite:
  - `mvp/cjm_engine.py` — детерминированный движок `CRI v2` и расчёт `GFS`;
  - `mvp/evaluate_holdout.py` — прогон отложенного корпуса `hold-out` (`N = 75`) и сравнение с бейзлайнами;
  - `mvp/privacy.py`, `mvp/guardrails.py` — маскирование ПДн до LLM (152-ФЗ / РКН № 140) и валидация JSON/цен/аллергенов;
  - `mvp/pms_hub.py` — Transactional Outbox и Read-before-Retry (PI) на имитации PMS (`1C OData v3`, `OPERA FIAS`);
  - `mvp/edge_cv_queue.py` — небиометрический подсчёт очередей в RAM на синтетических кадрах (без YOLO);
  - `mvp/finance_model.py` — единый расчётный модуль эконометрики и DCF (`USALI 12th`);
  - `mvp/generate_charts.py` — генератор 5 диаграмм (`300 dpi`) в `mvp/artifacts/figures/` из `mvp/artifacts/metrics_summary.json`;
  - `mvp/data/` — размеченный `dev-100` (`hotel_dialogues_100.json`), отложенный `hold-out` (`holdout_dialogues.json`) и инструкция разметки.
- `tools/` — скрипты сборки отчёта, слайдов и веб-презентации из `metrics_summary.json`:
  - `tools/generate_full_docx.py` (+ `tools/doc_builder_helpers.py`, `tools/export_pdf.py`) → `deliverables/Конкурсная_работа_ИИ_Консьерж_Cosmos_2026.{docx,pdf}`;
  - `tools/generate_pptx.py` → `deliverables/Презентация_ИИ_Консьерж_Cosmos_2026.pptx`;
  - `tools/generate_presentation_html.py` → `presentation.html` (корень сохранён для прямых относительных путей к `mvp/artifacts/figures/*.png` и публикации на GitHub Pages).
- `deliverables/` — верифицированные финальные файлы работы и презентации.
- `tests/` — 133 модульных, интеграционных и документных автотеста (`pytest -W error`).

## 2. Единый источник чисел и пересборка

Все числовые показатели в графиках, DOCX, PDF, PPTX, HTML и README формируются из единого файла `mvp/artifacts/metrics_summary.json`. Установка зависимостей выполняется строго через зафиксированный `requirements.txt`:

```bash
pip install -r requirements.txt
python3 -m pytest tests/ -v -W error
```

Порядок полного обновления артефактов (при изменении моделей или текстов):

```bash
python3 -m mvp.run_benchmarks
python3 -m mvp.evaluate_holdout
python3 -m mvp.generate_charts
python3 tools/generate_full_docx.py      # требует macOS Microsoft Word для .pdf
python3 tools/generate_pptx.py
python3 tools/generate_presentation_html.py
```

Готовые верифицированные PDF/DOCX/PPTX уже лежат в `deliverables/`; пересборка нужна только при изменении текста или исходных данных.

## 3. Замороженный контур `cri-v2-frozen`

- Тег `cri-v2-frozen` (коммит `2c556e5`) фиксирует правила `CRI v2` и корпус `mvp/data/` до оценки на отложенном `hold-out`.
- Модули `mvp/cjm_engine.py` и каталог `mvp/data/` нельзя модифицировать задним числом: все доработки логики (жёсткий SLA-оверрайд `HO-063/064`, переход Фазы 1 к `RuBERT/LLM`) вынесены в целевую версию `CRI v2.1` на новом контрольном наборе.

## 4. Границы безопасности локального стенда

В веб-приложении `mvp/app.py` диагностические эндпоинты `/api/pms/mock-outage` и `/api/outbox/process` намеренно оставлены открытыми без авторизации для интерактивной демонстрации сбоев и реконсиляции Outbox. Стенд предназначен только для локального запуска (`127.0.0.1`), а не для публичного хостинга.
