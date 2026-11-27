# Спецификация публикации проекта на GitHub, оформления README и интеграции ссылок в конкурсные документы

**Дата:** 27.11.2026  
**Статус:** На согласовании (этап `brainstorming` → переход к `writing-plans`)  
**Автор:** Куташов Константин Александрович (`kkonstantin08`)  
**Целевой репозиторий:** `https://github.com/kkonstantin08/cosmos-ai-concierge` (Public)  
**GitHub Pages (веб-презентация):** `https://kkonstantin08.github.io/cosmos-ai-concierge/`

---

## 1. Цель и границы работ

Подготовить локальное рабочее пространство к публикации в виде чистого, инженеро-оформленного открытого репозитория на GitHub для жюри стипендиального конкурса БФ «Система» (Номинация № 10) и технических экспертов Cosmos Hotel Group, оформить `README.md` по правилам скилла `beautify-github-readme` с проектно-нативными SVG-визуалами, организовать ветки/коммиты/теги/CI/Pages, опубликовать релиз `v1.0.0`, а затем встроить проверенную рабочую ссылку на GitHub и веб-презентацию в итоговые документы (`.docx`, `.pdf`, `.pptx`, `.html`) с полным прохождением всех автотестов.

**Жёсткие инварианты:**
1. **Чистота публичного репозитория:** в публичный Git НЕ попадают личные/организационные файлы конкурса (`Согласия_стипендии.pdf`, `Положение...`, `Приложение 2...`, `Номинации...`, `Структура презентации_вузы.pdf`), локальные агенты (`.agents/`), ранние неотредактированные черновики (`docs/research/`, `docs/architecture/`, `research_hospitality_ai_concierge.md`, `исследование_академическое_ии_консьерж_cosmos.md`), временная SQLite БД (`mvp/artifacts/*.db*`) и кеши (`__pycache__/`, `.pytest_cache/`, `~$*`).
2. **Честность и единый источник цифр:** все цифры на `README.md`, в SVG-схемах и в документации строго соответствуют `mvp/artifacts/metrics_summary.json` и выводу `pytest`.
3. **Сохранение лимита 15 страниц PDF:** добавление ссылок на GitHub и GitHub Pages в Приложение А `.docx`/`.pdf` не должно выводить `Конкурсная_работа_ИИ_Консьерж_Cosmos_2026.pdf` за предел `15` страниц и нарушать синхронизацию `СОДЕРЖАНИЕ`.

---

## 2. Состав репозитория и конфигурация

### 2.1. Служебные файлы корня
- `.gitignore`: исключает `__pycache__/`, `*.pyc`, `.pytest_cache/`, `.DS_Store`, `~$*`, `.~lock.*`, `mvp/artifacts/*.db*`, `tmp/`, `.agents/`, конкурсные административные PDF/DOCX (`Согласия_стипендии.pdf`, `Положение о стипендиальном конкурсе_вузы 2026 (1) (2).docx`, `Номинации и темы для вузов_2026.pdf`, `Приложение 2_Вузы.pdf`, `Структура презентации_вузы.pdf`) и ранние черновики (`docs/research/`, `docs/architecture/`, `research_hospitality_ai_concierge.md`, `исследование_академическое_ии_консьерж_cosmos.md`).
- `LICENSE`: открытая лицензия **MIT** (`Copyright (c) 2026 Konstantin Kutashov`).
- `requirements.txt`: минимально достаточные совместимые версии зависимостей (`fastapi`, `pydantic`, `uvicorn`, `httpx`, `numpy`, `matplotlib`, `pillow`, `pytest`, `python-docx`, `python-pptx`, `pypdf`).
- `pyproject.toml`: метаданные проекта (`name = "cosmos-ai-concierge"`, `version = "1.0.0"`, `requires-python = ">=3.11"`), конфигурация `pytest` (`testpaths = ["tests"]`).
- `.github/workflows/ci.yml`: GitHub Actions workflow на `push` и `pull_request` (`ubuntu-latest`, Python `3.12`), устанавливает `requirements.txt` и запускает полный набор тестов `python3 -m pytest tests/ -v -W error`.
- `.github/workflows/pages.yml`: GitHub Actions Pages workflow (при push в `main`), собирает статический артефакт из `presentation.html` (как `index.html`) и `mvp/artifacts/figures/` и публикует через `actions/deploy-pages` по адресу `https://kkonstantin08.github.io/cosmos-ai-concierge/`.

### 2.2. Идентификация Git и настройки репозитория GitHub
- `git config user.name "Konstantin Kutashov"`
- `git config user.email "161343754+kkonstantin08@users.noreply.github.com"`
- Описание репозитория (`description`):  
  `Интеллектуальный программно-аппаратный комплекс ИИ-консьержа для Cosmos Hotel Group: движок CRI v2, шлюз 152-ФЗ, Transactional Outbox PMS Hub, Zero-Biometric Edge CV и модель USALI 12th (БФ «Система», 2026).`
- Homepage URL: `https://kkonstantin08.github.io/cosmos-ai-concierge/`
- Теги/топики (`topics`): `ai-concierge`, `hospitality-tech`, `cosmos-hotel-group`, `fastapi`, `pydantic`, `cjm`, `edge-cv`, `usali`, `python`, `transactional-outbox`, `152-fz`, `bfsistema`

---

## 3. Дизайн-спецификация README и визуалов (`beautify-github-readme`)

### 3.1. Режим и нарратив страницы
- **Режим:** `README mode` (полное создание `README.md` + проектно-нативных статичных SVG в `assets/readme/`). Язык — русский (ориентирован на экспертов БФ «Система» и Cosmos HG).
- **Последовательность (`Value → Proof → Mechanism → First use → Detail`):**
  1. **Hero-SVG (`assets/readme/hero.svg`, `1200 × 380` viewBox):** интегрированная обложка-доказательство без сторонних логотипов и без декоративного шума.
  2. **Блок доказательств (Proof):** ключевые верифицированные цифры (`100%` точность зон CRI v2, `20/20` аварий, `0/12` ложных VIP-эскалаций, `0` дублей Outbox, `0` байт видео на диск, `117` pytest-тестов) + визуальная галерея из 5 реальных 300 dpi графиков (`mvp/artifacts/figures/fig1..fig5.png`).
  3. **Что это и чем отличается от обычных чат-ботов (Mechanism):** `assets/readme/pipeline.svg` (`1200 × 340` viewBox) — 4-шаговая сквозная цепочка обработки (Redaction Gateway 152-ФЗ / 323-ФЗ МЕДСИ → CRI v2 + Guardrails → Transactional Outbox 1С / Opera FIAS → Edge CV в RAM + Экономика USALI 12th).
  4. **Быстрый старт за 3 команды (First use):** клонирование, установка `requirements.txt`, запуск `pytest -W error` и локального FastAPI + Web PWA стенда (`uvicorn mvp.app:app`).
  5. **Экономика USALI 12th и структура репозитория (Detail):** сводная таблица сценариев S1–S3, ссылки на конкурсные файлы (`PDF`, `DOCX`, `PPTX`, живая веб-презентация на GitHub Pages), честные границы прототипа и лицензия MIT.

### 3.2. Замороженная визуальная система SVG (`assets/readme/`)
- **Palette:**
  - Поверхность SVG-блоков (самодостаточная для Light & Dark тем GitHub): `#111318` (фон), `#1B1F2A` (карточка), `#2C3344` (контур `1.5px`)
  - Типографика: `#FBF9F5` (основной заголовок и значения), `#B4BAC6` (вторичный текст)
  - Акценты: `#E24E28` (Cosmos Flame — Зона 3 / приоритетный KPI), `#3B82F6` (Technical Blue — PMS / комплаенс), `#22C55E` (Verified Green — 100% / 0 дублей)
- **Typography:** `-apple-system, BlinkMacSystemFont, "Segoe UI", sans-serif` и `ui-monospace, SFMono-Regular, Menlo, monospace`. При ширине рендера GitHub ~900px: главный заголовок `46`, подзаголовки `26`, ключевые карточки/лейблы минимум `20` SVG units (поддерживающие подписи `>= 18`), чтобы не превращаться в нечитаемую мелочь на десктопе и корректно дублироваться в Markdown для мобильных экранов.
- **SVG Safety:** чистый статичный SVG 1.1 с `<title>`, `<desc>`, `viewBox="0 0 1200 ..."`, без `<script>`, `<foreignObject>`, удаленных шрифтов и внешних изображений.

---

## 4. Граф веток, коммитов и релизная модель

1. Логическая история коммитов на ветках:
   - `chore: initialize repository configuration, license and dependencies` (`v0.1.0`) — `.gitignore`, `LICENSE`, `requirements.txt`, `pyproject.toml`
   - `feat(cjm): add CRI v2 ablation engine and 100-dialogue benchmark` (`v0.2.0`) — `mvp/__init__.py`, `mvp/cjm_engine.py`, `mvp/data/hotel_dialogues_100.json`, `tests/test_cjm_engine.py`
   - `feat(privacy): implement pydantic v2 guardrails and 152-fz redaction gateway` (`v0.3.0`) — `mvp/guardrails.py`, `mvp/privacy.py`, `tests/test_guardrails_privacy.py`
   - Ветка **`feat/mvp-demo`** от `v0.3.0`:
     - `feat(pms-hub): implement transactional outbox hub and offline web demo` — `mvp/pms_hub.py`, `mvp/app.py`, `mvp/static/index.html`, `tests/test_pms_hub.py`
     - `feat(edge-cv): add zero-biometric RAM-only queue analytics` (`v0.4.0`) — `mvp/edge_cv_queue.py`, `tests/test_edge_cv_queue.py`
   - Слияние `feat/mvp-demo` → **`develop`** (`--no-ff`)
   - `feat(finance): implement USALI 12th scenarios, smart HVAC ESG and GPU TCO` (`v0.5.0`) — `mvp/finance_model.py`, `tests/test_finance_model.py`
   - `feat(benchmarks): generate single-source metrics and 300 dpi figures` (`v0.6.0`) — `mvp/run_benchmarks.py`, `mvp/generate_charts.py`, `mvp/artifacts/metrics_summary.json`, `mvp/artifacts/figures/*.png`, `tests/test_benchmarks_charts.py`
   - `docs: publish final DOCX/PDF/PPTX/HTML deliverables with GitHub links, CI and README` — `.github/workflows/*.yml`, `doc_builder_helpers.py`, `generate_full_docx.py`, `export_pdf.py`, `generate_pptx.py`, `generate_presentation_html.py`, `tests/test_documents_compliance.py`, `docs/superpowers/`, `assets/readme/*.svg`, `README.md` и итоговые `.docx`, `.pdf`, `.pptx`, `.html`.
   - Слияние `develop` → **`main`** (`--no-ff`) + аннотированный тег **`v1.0.0`**.
2. Внешняя публикация на GitHub (`kkonstantin08/cosmos-ai-concierge`):
   - Создание публичного репозитория, установка description/homepage/topics.
   - Push всех веток (`main`, `develop`, `feat/mvp-demo`) и всех тегов (`v0.1.0`..`v0.6.0`, `v1.0.0`).
   - Включение GitHub Pages через Actions (`workflow`) и проверка прохождения CI (`ci.yml`) и деплоя (`pages.yml`).
   - Создание GitHub Release `v1.0.0` с прикреплением `Конкурсная_работа_ИИ_Консьерж_Cosmos_2026.pdf` и `Презентация_ИИ_Консьерж_Cosmos_2026.pptx`.

---

## 5. Интеграция ссылок в документы (DOCX, PDF, PPTX, HTML) и тесты

1. **`generate_full_docx.py` (→ `.docx` и `.pdf`):**
   - В **Приложении А** добавляется пункт `3` со ссылкой на открытый репозиторий `https://github.com/kkonstantin08/cosmos-ai-concierge` (релиз `v1.0.0`) и интерактивную веб-презентацию `https://kkonstantin08.github.io/cosmos-ai-concierge/`.
   - Пересборка через Word в 2 прохода и контроль: PDF строго **`<= 15` страниц**, автооглавление `СОДЕРЖАНИЕ` полностью совпадает по страницам.
2. **`generate_pptx.py` и `generate_presentation_html.py`:**
   - **Слайд 1** (метаданные / нижняя строка): компактная ссылка `github.com/kkonstantin08/cosmos-ai-concierge`.
   - **Слайд 6** («Открытый MVP-прототип»): ссылка на репозиторий с открытым кодом и автотестами.
   - **Слайд 10** («Заключение и верификация стенда»): полные ссылки `https://github.com/kkonstantin08/cosmos-ai-concierge` и `https://kkonstantin08.github.io/cosmos-ai-concierge/`.
3. **`tests/test_documents_compliance.py`:**
   - Дополнить `test_root_directory_is_clean_from_temporary_junk`, разрешив новые служебные файлы (`README.md`, `LICENSE`, `requirements.txt`, `pyproject.toml`, `.gitignore`), при сохранении строгого запрета на временный мусор.
   - Добавить проверки наличия точного URL `https://github.com/kkonstantin08/cosmos-ai-concierge` в `.docx`, `.pdf`, `.pptx` и `presentation.html`, а также проверку валидности XML/HTML/SVG у `README.md` и `assets/readme/*.svg`.
