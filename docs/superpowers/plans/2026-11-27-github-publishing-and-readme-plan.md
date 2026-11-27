# План реализации публикации проекта на GitHub, оформления README и интеграции ссылок

> **Для исполнителей-агентов:** ОБЯЗАТЕЛЬНО используйте скилл `subagent-driven-development` (рекомендуется) или `executing-plans` для пошагового выполнения задач этого плана. Отслеживайте прогресс по чекбоксам `- [ ]`.

**Цель:** Оформить проект `Cosmos Hospitality Hub MVP` как публичный GitHub-репозиторий `https://github.com/kkonstantin08/cosmos-ai-concierge` с проектно-нативным `README.md`, статичными SVG-диаграммами, поэтапной историей коммитов, ветками (`main`, `develop`, `feat/mvp-demo`), тегами (`v0.1.0`–`v1.0.0`), GitHub Actions CI + GitHub Pages (`https://kkonstantin08.github.io/cosmos-ai-concierge/`), релизом `v1.0.0` и интегрировать проверенные ссылки в конкурсную работу (`.docx` / `.pdf` `<= 15` стр.) и презентации (`.pptx` / `presentation.html`).

**Архитектура:** Репозиторий строится поверх существующего проверенного стека `mvp/` и `tests/` без утечки личных/организационных документов конкурса через строгий `.gitignore`. Интерактивная презентация деплоится через Actions на GitHub Pages с сохранением относительных путей к 5 PNG-графикам, а текстовые и слайдовые генераторы получают единые константы `GITHUB_REPO_URL` и `GITHUB_PAGES_URL` с проверкой в `tests/test_documents_compliance.py`.

**Стек:** Python `>= 3.11`, FastAPI, Pydantic v2, SQLite WAL, Matplotlib, Pillow, `python-docx`, `python-pptx`, `pypdf`, `pytest`, Git, GitHub CLI (`gh`), GitHub Actions + GitHub Pages, SVG 1.1 (`beautify-github-readme`).

## Глобальные инварианты

1. В публичный репозиторий не попадают: `Согласия_стипендии.pdf`, организаторские DOCX/PDF конкурса, `.agents/`, ранние черновики (`docs/research/`, `docs/architecture/`, `research_*.md`), `mvp/artifacts/*.db*`, `__pycache__/`, `.pytest_cache/`, `~$*`.
2. Все числовые метрики в `README.md`, `assets/readme/*.svg` и слайдах соответствуют `mvp/artifacts/metrics_summary.json` и реальному прогону `pytest`.
3. Все SVG строго имеют `viewBox="0 0 1200 ..."`, `<title>`, `<desc>`, системные шрифты, текст карточек `>= 20` SVG units, самодостаточный темный фон `#111318`, без `<script>` и `<foreignObject>`.
4. `Конкурсная_работа_ИИ_Консьерж_Cosmos_2026.pdf` остается в диапазоне `10–15` страниц, `СОДЕРЖАНИЕ` точно синхронизировано с реальными страницами PDF, `pytest tests/ -v -W error` проходит полностью без единой ошибки и предупреждения.

---

### Задача 1: Инфраструктура репозитория, `.gitignore`, лицензия, зависимости и GitHub Actions

**Файлы:**
- Create: `.gitignore`
- Create: `LICENSE`
- Create: `requirements.txt`
- Create: `pyproject.toml`
- Create: `.github/workflows/ci.yml`
- Create: `.github/workflows/pages.yml`
- Modify: `tests/test_documents_compliance.py` (обновление `test_root_directory_is_clean_from_temporary_junk` и проверка файлов конфигурации)

**Интерфейсы:**
- Produces: `.gitignore`, `LICENSE`, `requirements.txt`, `pyproject.toml`, `.github/workflows/ci.yml`, `.github/workflows/pages.yml`

- [ ] **Шаг 1: Написать падающую проверку инфраструктурных файлов в `tests/test_documents_compliance.py`**

Добавить проверку наличия `.gitignore`, `LICENSE`, `requirements.txt`, `pyproject.toml`, `.github/workflows/ci.yml`, `.github/workflows/pages.yml` и проверки того, что `.gitignore` содержит ключевые исключения (`Согласия_стипендии.pdf`, `.agents/`, `docs/research/`, `mvp/artifacts/*.db*`):

```python
def test_github_repo_config_and_sensitive_exclusions() -> None:
    """Проверяет наличие конфигов репозитория и исключение личных/черновых файлов в .gitignore."""
    for fname in (
        ".gitignore",
        "LICENSE",
        "requirements.txt",
        "pyproject.toml",
        ".github/workflows/ci.yml",
        ".github/workflows/pages.yml",
    ):
        assert (ROOT_DIR / fname).is_file(), f"Отсутствует файл репозитория: {fname}"

    gitignore = (ROOT_DIR / ".gitignore").read_text(encoding="utf-8")
    for excluded in (
        "Согласия_стипендии.pdf",
        ".agents/",
        "docs/research/",
        "docs/architecture/",
        "mvp/artifacts/*.db",
        "__pycache__/",
    ):
        assert excluded in gitignore, f"В .gitignore отсутствует критическое исключение: {excluded!r}"
```

- [ ] **Шаг 2: Запустить тест и убедиться, что он падает**

Выполнить: `python3 -m pytest tests/test_documents_compliance.py::test_github_repo_config_and_sensitive_exclusions -v`  
Ожидается: `FAIL` с `AssertionError: Отсутствует файл репозитория: .gitignore`.

- [ ] **Шаг 3: Создать `.gitignore`, `LICENSE`, `requirements.txt`, `pyproject.toml` и оба workflow GitHub Actions**

`.gitignore`:
```gitignore
# Python & тесты
__pycache__/
*.py[cod]
*$py.class
.pytest_cache/
.venv/
venv/
dist/
build/
*.egg-info/

# ОС и временные файлы Word/macOS
.DS_Store
~$*
.~lock.*
tmp/

# Временные БД SQLite из локальных прогонов и тестов
mvp/artifacts/*.db
mvp/artifacts/*.db-wal
mvp/artifacts/*.db-shm

# Локальные агентские скиллы и служебные документы конкурса (не для публичного Git)
.agents/
Согласия_стипендии.pdf
Положение о стипендиальном конкурсе_вузы 2026 (1) (2).docx
Номинации и темы для вузов_2026.pdf
Приложение 2_Вузы.pdf
Структура презентации_вузы.pdf

# Ранние черновики исследований до эпистемической вычистки
docs/research/
docs/architecture/
research_hospitality_ai_concierge.md
исследование_академическое_ии_консьерж_cosmos.md
```

`LICENSE`: стандартный текст лицензии MIT (`Copyright (c) 2026 Konstantin Kutashov`).

`requirements.txt`:
```text
fastapi>=0.115.0
pydantic>=2.10.0
uvicorn>=0.34.0
httpx>=0.28.0
numpy>=2.1.0
matplotlib>=3.9.0
pillow>=11.0.0
pytest>=8.3.0
python-docx>=1.1.2
python-pptx>=1.0.2
pypdf>=5.0.0
```

`pyproject.toml`:
```toml
[project]
name = "cosmos-ai-concierge"
version = "1.0.0"
description = "ИИ-консьерж Cosmos Hotel Group с движком CRI v2, Transactional Outbox PMS Hub, Zero-Biometric Edge CV и моделью USALI 12th"
readme = "README.md"
license = { text = "MIT" }
requires-python = ">=3.11"
authors = [
  { name = "Konstantin Kutashov" },
]

[tool.pytest.ini_options]
testpaths = ["tests"]
addopts = "-v"
```

`.github/workflows/ci.yml`:
```yaml
name: CI Verification

on:
  push:
    branches: [main, develop, "feat/*"]
  pull_request:
    branches: [main, develop]

jobs:
  pytest:
    runs-on: ubuntu-latest
    steps:
      - name: Checkout repository
        uses: actions/checkout@v4

      - name: Set up Python 3.12
        uses: actions/setup-python@v5
        with:
          python-version: "3.12"
          cache: "pip"

      - name: Install dependencies
        run: |
          python3 -m pip install --upgrade pip
          pip install -r requirements.txt

      - name: Run full pytest suite with strict warnings
        run: python3 -m pytest tests/ -v -W error
```

`.github/workflows/pages.yml`:
```yaml
name: Deploy Interactive Presentation to Pages

on:
  push:
    branches: [main]
  workflow_dispatch:

permissions:
  contents: read
  pages: write
  id-token: write

concurrency:
  group: "pages"
  cancel-in-progress: false

jobs:
  build:
    runs-on: ubuntu-latest
    steps:
      - name: Checkout repository
        uses: actions/checkout@v4

      - name: Stage static presentation bundle
        run: |
          mkdir -p _site/mvp/artifacts/figures
          cp presentation.html _site/index.html
          cp mvp/artifacts/figures/*.png _site/mvp/artifacts/figures/

      - name: Upload Pages artifact
        uses: actions/upload-pages-artifact@v3
        with:
          path: "_site"

  deploy:
    environment:
      name: github-pages
      url: ${{ steps.deployment.outputs.page_url }}
    runs-on: ubuntu-latest
    needs: build
    steps:
      - name: Deploy to GitHub Pages
        id: deployment
        uses: actions/deploy-pages@v4
```

- [ ] **Шаг 4: Запустить тест и проверить прохождение**

Выполнить: `python3 -m pytest tests/test_documents_compliance.py::test_github_repo_config_and_sensitive_exclusions -v -W error`  
Ожидается: `PASSED`.

---

### Задача 2: Проектно-нативные SVG-визуалы (`assets/readme/*.svg`) и `README.md` (`beautify-github-readme`)

**Файлы:**
- Create: `assets/readme/hero.svg`
- Create: `assets/readme/pipeline.svg`
- Create: `README.md`
- Modify: `tests/test_documents_compliance.py` (автопроверка `README.md` и валидности `assets/readme/*.svg`)

**Интерфейсы:**
- Consumes: `mvp/artifacts/metrics_summary.json`, `mvp/artifacts/figures/fig1..fig5.png`
- Produces: `assets/readme/hero.svg`, `assets/readme/pipeline.svg`, `README.md`

- [ ] **Шаг 1: Написать падающий тест для `README.md` и SVG-ассетов**

```python
def test_readme_and_svg_assets_valid_and_sync_with_metrics() -> None:
    """Проверяет README.md, проектные SVG (viewBox 1200, <title>, <desc>, без script/foreignObject) и числа."""
    readme_path = ROOT_DIR / "README.md"
    assert readme_path.is_file(), "Отсутствует README.md"
    readme = readme_path.read_text(encoding="utf-8")

    for svg_rel in ("assets/readme/hero.svg", "assets/readme/pipeline.svg"):
        assert svg_rel in readme, f"README.md не ссылается на {svg_rel}"
        svg_path = ROOT_DIR / svg_rel
        assert svg_path.is_file(), f"Отсутствует SVG-ассет {svg_rel}"
        svg_root = ET.fromstring(svg_path.read_text(encoding="utf-8"))
        assert svg_root.attrib.get("viewBox", "").startswith("0 0 1200 ")
        tags = {node.tag.rsplit("}", 1)[-1] for node in svg_root.iter()}
        assert "title" in tags and "desc" in tags
        assert "script" not in tags and "foreignObject" not in tags

    assert "https://github.com/kkonstantin08/cosmos-ai-concierge" in readme
    assert "https://kkonstantin08.github.io/cosmos-ai-concierge/" in readme
    for _, fname, _ in EXPECTED_FIGURES:
        assert f"mvp/artifacts/figures/{fname}" in readme, f"README.md не встраивает {fname}"
```

- [ ] **Шаг 2: Убедиться, что тест падает до создания файлов**

Выполнить: `python3 -m pytest tests/test_documents_compliance.py::test_readme_and_svg_assets_valid_and_sync_with_metrics -v`  
Ожидается: `FAIL`.

- [ ] **Шаг 3: Создать проектно-нативные `assets/readme/hero.svg` и `assets/readme/pipeline.svg` и полный `README.md`**

Построение SVG по `beautify-github-readme`:
- `assets/readme/hero.svg` (`viewBox="0 0 1200 380"`): единая темная композиция `#111318`, слева: контекст (`БФ «СИСТЕМА» • НОМИНАЦИЯ № 10 • COSMOS HOTEL GROUP`), крупный заголовок `Cosmos Hospitality Hub` (`font-size="46"`), понятное однострочное обещание («ИИ-консьерж для 44 отелей: перехват сбоев и бездублевый PMS-биллинг»), командная строка быстрого запуска (`uvicorn mvp.app:app --port 8000`); справа: интегрированная карточка верификации CRI v2 (Зоны 1/2/3 с цветовым кодированием Green `#22C55E` / Blue `#3B82F6` / Flame `#E24E28` и реальными числами `100/100 зон`, `20/20 аварий`, `0 дублей PMS`, `0 Б видео на диск`, `117 pytest`), весь обязательный текст `>= 20` SVG units.
- `assets/readme/pipeline.svg` (`viewBox="0 0 1200 340"`): 4-ступенчатая сквозная схема (`01 Redaction 152-ФЗ` → `02 CRI v2 + Guardrails` → `03 Outbox 1С / FIAS` → `04 Edge CV & USALI 12th`), шрифты карточек `20–26` units, поддержка Light & Dark тем за счет цельной подложки `#111318`.
- `README.md` в порядке `Value → Proof → Mechanism → First use → Detail`:
  - Встроенный SVG Hero (`<p align="center"><img src="./assets/readme/hero.svg" width="100%" alt="..."></p>`)
  - Короткий блок метрик доказательств (`117 pytest passed`, `100%` зонирование `CRI v2`, `14/14` Guardrails, `0` дублей Outbox, `0 байт` Edge CV на диск) и таблица сопоставительной абляции + встроенные `fig5_mvp_dashboard.png` и раскрывающаяся галерея `fig1..fig4.png`
  - Раздел «Как это работает» с `pipeline.svg` и объяснением 4 контуров без повторов
  - Раздел «Быстрый старт» с рабочими командами запуска тестов, бенчмарков и веб-демо FastAPI (`http://127.0.0.1:8000`)
  - Сводная таблица финансов `USALI 12th` (Сценарии S1–S3, 36 мес., `r = 18%`), ссылки на [PDF](Конкурсная_работа_ИИ_Консьерж_Cosmos_2026.pdf), [DOCX](Конкурсная_работа_ИИ_Консьерж_Cosmos_2026.docx), [PPTX](Презентация_ИИ_Консьерж_Cosmos_2026.pptx) и живую веб-презентацию на GitHub Pages, структура проекта, честные границы прототипа и лицензия MIT.

- [ ] **Шаг 4: Запустить `audit_readme.py`, отрендерить SVG и проверить визуально + pytest**

Выполнить:
1. `python3 /Users/kk0sta/.gemini/config/skills/beautify-github-readme/scripts/audit_readme.py README.md`
2. `mkdir -p tmp/svg_preview && qlmanage -t -s 1200 -o tmp/svg_preview assets/readme/hero.svg assets/readme/pipeline.svg`
3. Визуально просмотреть `tmp/svg_preview/hero.svg.png` и `tmp/svg_preview/pipeline.svg.png` через `read_file`, при отсутствии дефектов удалить `tmp/` до следующего шага!
4. `python3 -m pytest tests/test_documents_compliance.py::test_readme_and_svg_assets_valid_and_sync_with_metrics -v -W error`

---

### Задача 3: Интеграция ссылок в DOCX/PDF, PPTX, HTML и обновление compliance-тестов

**Файлы:**
- Modify: `doc_builder_helpers.py` (добавление `add_external_hyperlink_to_paragraph` с сохранением Times New Roman `12 pt`, интервал `1,0`)
- Modify: `generate_full_docx.py` (Приложение А пункт 3 со ссылками на GitHub и GitHub Pages)
- Modify: `generate_pptx.py` (ссылки на Слайдах 1, 6 и 10 с `run.hyperlink.address`)
- Modify: `generate_presentation_html.py` (кликабельные `<a href="...">` на Слайдах 1, 6 и 10)
- Modify: `tests/test_documents_compliance.py` (расширение `test_root_directory_is_clean_from_temporary_junk` + тесты наличия `https://github.com/kkonstantin08/cosmos-ai-concierge` в DOCX, PDF, PPTX и HTML)

- [ ] **Шаг 1: Написать падающие тесты наличия ссылок GitHub во всех 4 итоговых артефактах**

В `tests/test_documents_compliance.py` добавить `test_github_links_present_in_all_deliverables`:
```python
def test_github_links_present_in_all_deliverables() -> None:
    """Проверяет наличие ссылки на публичный репозиторий GitHub и Pages в DOCX, PDF, PPTX и HTML."""
    repo_url = "https://github.com/kkonstantin08/cosmos-ai-concierge"
    pages_url = "https://kkonstantin08.github.io/cosmos-ai-concierge/"

    doc_root, _, _, rels_map, _ = _load_docx_xmls()
    docx_full_text = _norm_ws(" ".join(_p_text(p) for p in doc_root.findall(f".//{{{W_NS}}}p")))
    assert repo_url in docx_full_text and pages_url in docx_full_text
    assert repo_url in rels_map.values() and pages_url in rels_map.values()

    pdf_full_text = _norm_ws(" ".join(_load_pdf_pages()))
    assert repo_url in pdf_full_text and pages_url in pdf_full_text

    slides, _ = _load_pptx_xmls()
    pptx_text = " ".join(_slide_text(root) for _, root in slides)
    assert repo_url in pptx_text and pages_url in pptx_text

    html_text = HTML_PATH.read_text(encoding="utf-8")
    assert repo_url in html_text and pages_url in html_text
```

- [ ] **Шаг 2: Убедиться, что новый тест падает**

Выполнить: `python3 -m pytest tests/test_documents_compliance.py::test_github_links_present_in_all_deliverables -v`  
Ожидается: `FAIL`.

- [ ] **Шаг 3: Обновить генераторы и пересобрать DOCX, PDF (2 прохода Word), PPTX и HTML**

1. В `doc_builder_helpers.py` реализовать `add_external_hyperlink_to_paragraph(p, display_text: str, url: str, color_hex: str = "003366", underline: bool = True, size: float = 12.0)` и экспортировать её в `__all__`.
2. В `generate_full_docx.py` в **Приложении А** после `appendix_p2` добавить компактный абзац `3. Открытый исходный код (117 автотестов) и интерактивная веб-презентация опубликованы в репозитории: ` с кликабельными ссылками `https://github.com/kkonstantin08/cosmos-ai-concierge` и `https://kkonstantin08.github.io/cosmos-ai-concierge/` (при переполнении свыше 15 стр. слегка уплотнить `space_after` в Приложении А / формулировку пункта 1–2 без потери смысла, сохранив ровно `15` страниц!).
3. В `generate_pptx.py` добавить:
   - на Слайде 1: в правом/нижнем блоке компактную кликабельную строку `GitHub: github.com/kkonstantin08/cosmos-ai-concierge`;
   - на Слайде 6: в третьей/первой карточке или подзаголовке ссылку на репозиторий;
   - на Слайде 10 в тёмной карточке «АПРОБАЦИЯ И ВЕРИФИКАЦИЯ СТЕНДА»: кликабельные URL `https://github.com/kkonstantin08/cosmos-ai-concierge` и `https://kkonstantin08.github.io/cosmos-ai-concierge/` с `run.hyperlink.address`, проверив отсутствие выхода за границы карточек и наложений (0 геометрических конфликтов).
4. В `generate_presentation_html.py` добавить аналогичные кликабельные `<a href="...">` ссылки на Слайдах 1, 6 и 10.
5. Выполнить пересборку:
   - `python3 export_pdf.py` (две проходки Word для точной синхронизации `СОДЕРЖАНИЕ` и ровно `<= 15` страниц PDF)
   - `python3 generate_pptx.py` + программная проверка геометрии всех 10 слайдов
   - `python3 generate_presentation_html.py`

- [ ] **Шаг 4: Запустить весь набор тестов `pytest -W error`**

Выполнить: `python3 -m pytest tests/ -v -W error`  
Ожидается: все тесты `PASSED` (включая контроль `<= 15` страниц PDF и точную синхронизацию `СОДЕРЖАНИЕ`).

---

### Задача 4: Инициализация Git, поэтапная история коммитов/веток/тегов, публикация на GitHub и релиз `v1.0.0`

**Файлы:**
- Repository: `https://github.com/kkonstantin08/cosmos-ai-concierge` (Public)
- Local `.git/`

- [ ] **Шаг 1: Инициализировать Git и настроить профиль автора**

```bash
git init -b main
git config user.name "Konstantin Kutashov"
git config user.email "161343754+kkonstantin08@users.noreply.github.com"
git status --short
```
Проверить, что в `git status` НЕТ ни одного исключённого файла (`Согласия_стипендии.pdf`, `.agents/`, `docs/research/`, `mvp/artifacts/*.db*`, черновиков).

- [ ] **Шаг 2: Сформировать поэтапные коммиты, ветки `develop` и `feat/mvp-demo`, теги и слить в `main`**

1. На `main`: Commit 1 (`v0.1.0`): `.gitignore`, `LICENSE`, `requirements.txt`, `pyproject.toml`. Создать ветку `develop` от `main`.
2. На `develop`: Commit 2 (`v0.2.0`): `mvp/__init__.py`, `mvp/cjm_engine.py`, `mvp/data/hotel_dialogues_100.json`, `tests/test_cjm_engine.py`.
3. На `develop`: Commit 3 (`v0.3.0`): `mvp/guardrails.py`, `mvp/privacy.py`, `tests/test_guardrails_privacy.py`.
4. Создать ветку `feat/mvp-demo` от `develop`:
   - Commit 4a: `mvp/pms_hub.py`, `mvp/app.py`, `mvp/static/index.html`, `tests/test_pms_hub.py`
   - Commit 4b (`v0.4.0`): `mvp/edge_cv_queue.py`, `tests/test_edge_cv_queue.py`
5. Переключиться на `develop` и выполнить `git merge --no-ff feat/mvp-demo -m "merge: integrate PMS Hub, web demo UI and zero-biometric Edge CV"`.
6. На `develop`: Commit 6 (`v0.5.0`): `mvp/finance_model.py`, `tests/test_finance_model.py`.
7. На `develop`: Commit 7 (`v0.6.0`): `mvp/run_benchmarks.py`, `mvp/generate_charts.py`, `mvp/artifacts/metrics_summary.json`, `mvp/artifacts/figures/*.png`, `tests/test_benchmarks_charts.py`.
8. На `develop`: Commit 8: `.github/workflows/ci.yml`, `.github/workflows/pages.yml`, `doc_builder_helpers.py`, `generate_full_docx.py`, `export_pdf.py`, `generate_pptx.py`, `generate_presentation_html.py`, `tests/test_documents_compliance.py`, `docs/superpowers/`, `assets/readme/hero.svg`, `assets/readme/pipeline.svg`, `README.md`, `Конкурсная_работа_ИИ_Консьерж_Cosmos_2026.docx`, `Конкурсная_работа_ИИ_Консьерж_Cosmos_2026.pdf`, `Презентация_ИИ_Консьерж_Cosmos_2026.pptx`, `presentation.html`.
9. Перейти в `main` (`git checkout main`), выполнить `git merge --no-ff develop -m "release: v1.0.0 Cosmos Hospitality Hub MVP and contest deliverables"`, проверить `git status` (`nothing to commit, working tree clean`) и поставить аннотированный тег `v1.0.0`.

- [ ] **Шаг 3: Создать репозиторий на GitHub, настроить топики, описание, Pages, пушнуть ветки/теги и создать Release `v1.0.0`**

1. `gh repo create kkonstantin08/cosmos-ai-concierge --public --source=. --remote=origin --description "Интеллектуальный программно-аппаратный комплекс ИИ-консьержа для Cosmos Hotel Group: движок CRI v2, шлюз 152-ФЗ, Transactional Outbox PMS Hub, Zero-Biometric Edge CV и модель USALI 12th (БФ «Система», 2026)."`
2. `git push -u origin main develop feat/mvp-demo --tags`
3. Установить homepage и теги:
   `gh repo edit kkonstantin08/cosmos-ai-concierge --homepage "https://kkonstantin08.github.io/cosmos-ai-concierge/" --add-topic ai-concierge,hospitality-tech,cosmos-hotel-group,fastapi,pydantic,cjm,edge-cv,usali,python,transactional-outbox,152-fz,bfsistema`
4. Включить GitHub Pages build type `workflow`:
   `gh api -X PUT repos/kkonstantin08/cosmos-ai-concierge/pages -f build_type=workflow` (или `POST` если сайт еще не создан)
5. Создать Release `v1.0.0` с прикрепленными `Конкурсная_работа_ИИ_Консьерж_Cosmos_2026.pdf` и `Презентация_ИИ_Консьерж_Cosmos_2026.pptx`.

- [ ] **Шаг 4: Дождаться/проверить прохождение CI (`ci.yml`), деплоя Pages (`pages.yml`), чистоты истории и финальный `pytest -W error`**

Выполнить:
- `gh run list --repo kkonstantin08/cosmos-ai-concierge --limit 5` (и дождаться `completed success` через `gh run watch`)
- `curl -I https://kkonstantin08.github.io/cosmos-ai-concierge/` (убедиться в `HTTP 200`)
- `python3 -m pytest tests/ -v -W error` (подтвердить прохождение после последнего коммита)
