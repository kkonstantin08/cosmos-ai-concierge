# План реализации интеграции замечаний ревью и перекалибровки проекта «ИИ-консьерж Cosmos Hotel Group»

> **Для исполнителей-агентов:** ОБЯЗАТЕЛЬНО используйте скилл `subagent-driven-development` (рекомендуется) или `executing-plans` для пошагового выполнения задач этого плана. Отслеживайте прогресс по чекбоксам `- [ ]`.

**Цель:** Устранить все методологические, математические, финансово-эконометрические, юридические и структурные замечания экспертного ревью в полном соответствии со спецификацией [`docs/superpowers/specs/2026-11-27-cosmos-review-fixes-design.md`](../specs/2026-11-27-cosmos-review-fixes-design.md), сохранив строгую синхронизацию между кодом `mvp/`, `metrics_summary.json`, графиками, отчётом (`.docx`/`.pdf` ≤ 15 стр.), презентациями (`.pptx`/`presentation.html` = 10 слайдов), `README.md` и тестами.

**Архитектура:** Порепликовая логика `CRI v2` (`evaluate_turn`, `analyze_absa`, `compute_cri_v2`) замораживается публичным git-тегом `cri-v2-frozen` до создания hold-out корпуса; `compute_gfs` обновляется до взвешенной суммы `0,50·max + 0,50·mean`; в `mvp/evaluate_holdout.py` добавляются 2 честных бейзлайна (`Keyword-Emergency + Sentiment`, `TF-IDF + LogisticRegression`), Cohen's $\kappa$, ДИ Уилсона, тест Макнемара и разбор промахов. В `mvp/finance_model.py` внедряется сквозное масштабирование через `guest_adoption_rate = 0,35` и $\alpha_{\text{AI}} = 0,65$, вывод $\Delta\text{GRI}$ без *review gating*, вывод ФОТ снизу вверх с расчётом текучести по оставшемуся штату, поправка `overlap_haircut` и точка безубыточности.

**Стек:** Python 3.14, FastAPI, Pydantic v2, SQLite, NumPy, Matplotlib, Pillow, `python-docx`, `python-pptx`, `pypdf`, `pytest`, Microsoft Word / PowerPoint (экспорт PDF), Git / GitHub.

## Глобальные инварианты

1. **Заморозка `CRI v2` до hold-out:** `evaluate_turn`, `analyze_absa`, `compute_cri_v2` и их регулярные выражения/словари в `mvp/cjm_engine.py` не изменяются после тега `cri-v2-frozen` (изменению подлежит только функция агрегации по фазам `compute_gfs`).
2. **Честная разметка hold-out:** `mvp/data/holdout_annotation_guide.md` содержит только наблюдаемые признаки Зон 1/2/3 без упоминания `CRI`; технические теги квот хранятся отдельно в `mvp/data/holdout_quota_metadata.json`; Cohen's $\kappa$ вычисляется только между людьми-разметчиками до согласования расхождений (при одном разметчике $\kappa$ не вычисляется).
3. **Запрет обратной подгонки в финмодели:** параметры цепочки $\Delta\text{GRI}$, `adoption = 0,35`, $\alpha_{\text{AI}} = 0,65$, ФОТ снизу вверх и `overlap_haircut` зафиксированы заранее; *review gating* исключён; масштабирование ФОТ и допуслуг ограничено сверху `min(1.0, alpha_ai / 0.65)`.
4. **Единый источник чисел и жёсткие лимиты:** все документы, графики и тесты читают `mvp/artifacts/metrics_summary.json`; итоговый `Конкурсная_работа_ИИ_Консьерж_Cosmos_2026.pdf` в рендере Word строго `<= 15` листов; презентация строго `10` слайдов; `python3 -m pytest tests/ -v -W error` полностью зелёный.

---

### Задача 1: Заморозка `CRI v2` в Git (`cri-v2-frozen`), обновление `compute_gfs` (0,5/0,5) и тесты

**Файлы:**
- Modify: `mvp/cjm_engine.py:738-745` (только `compute_gfs`, не трогая `evaluate_turn` / `analyze_absa` / `compute_cri_v2`)
- Modify: `tests/test_cjm_engine.py:77-93`

**Интерфейсы:**
- Produces: `compute_gfs(phase_scores: dict[int, list[float]], *, peak_weight: float = 0.50) -> float`
- Preserves verbatim: `evaluate_turn`, `analyze_absa`, `compute_cri_v2` (идентично тегу `cri-v2-frozen`).

- [ ] **Шаг 1: Зафиксировать текущую рабочую базу в git и поставить публичный тег `cri-v2-frozen` до создания hold-out**

Выполнить:
```bash
python3 -m pytest tests/ -q
git status --short
git add -A
git commit -m "chore: snapshot verified baseline prior to cri-v2-frozen hold-out"
git tag -a cri-v2-frozen -m "Frozen CRI v2 turn scoring rules prior to hold-out creation"
git push origin main cri-v2-frozen
```
Ожидается: коммит создан, тег `cri-v2-frozen` запушен на GitHub с датой до создания hold-out файлов.

- [ ] **Шаг 2: Написать падающие тесты на обновлённый `compute_gfs` (`0,50·max + 0,50·mean`) в `tests/test_cjm_engine.py`**

Заменить `test_compute_gfs_empty_and_partial_phases` и добавить проверку нерастворимости единичной аварии:
```python
def test_compute_gfs_empty_and_partial_phases() -> None:
    """GFS объединяет 0.50*max + 0.50*mean по непустым фазам (экспертное допущение) и не растворяет аварию."""
    assert compute_gfs({}) == pytest.approx(0.0)
    assert compute_gfs({1: [], 2: [], 3: [], 4: [], 5: []}) == pytest.approx(0.0)
    assert compute_gfs({2: [0.50]}) == pytest.approx(0.50)

    partial = {
        1: [0.10, 0.22],
        2: [],
        3: [0.85, 0.30],
        4: [0.15],
        5: [],
    }
    mean_max = (0.22 + 0.85 + 0.15) / 3.0
    expected = 0.50 * 0.85 + 0.50 * mean_max
    assert compute_gfs(partial) == pytest.approx(expected, rel=1e-6)

    # Единичная авария 0.85 среди 4 идеальных фаз 0.05 не растворяется ниже 0.50 * 0.85
    single_emergency = {1: [0.05], 2: [0.05], 3: [0.85], 4: [0.05], 5: [0.05]}
    mean_single = (0.05 * 4 + 0.85) / 5.0
    assert compute_gfs(single_emergency) == pytest.approx(0.50 * 0.85 + 0.50 * mean_single, rel=1e-6)
    assert compute_gfs(single_emergency) >= 0.50 * 0.85

    with pytest.raises(ValueError):
        compute_gfs(partial, peak_weight=-0.1)
    with pytest.raises(ValueError):
        compute_gfs(partial, peak_weight=1.1)
```

- [ ] **Шаг 3: Запустить тест и убедиться, что он падает на старой формуле среднего**

Выполнить: `python3 -m pytest tests/test_cjm_engine.py::test_compute_gfs_empty_and_partial_phases -v`  
Ожидается: `FAIL` (получено `(0.22 + 0.85 + 0.15) / 3.0 ≈ 0.4067` вместо `0.6283`).

- [ ] **Шаг 4: Реализовать обновлённый `compute_gfs` в `mvp/cjm_engine.py`**

Заменить строки `738-744` в `mvp/cjm_engine.py`:
```python
def compute_gfs(
    phase_scores: dict[int, list[float]],
    *,
    peak_weight: float = 0.50,
) -> float:
    """Вычисляет Guest Friction Score (GFS) по непустым фазам CJM:
    w_peak * max(m_k) + (1 - w_peak) * mean(m_k), где m_k = max_{t in Phi_k} CRI(t).

    Веса 0.50 / 0.50 — экспертное допущение, предотвращающее растворение единичной
    критической фазы. GFS оценивает интегральное трение за проживание и не подменяет
    пошаговый аварийный оверрайд Зоны 3 в `evaluate_turn`.
    """
    w_peak = _ensure_finite_number(peak_weight, "peak_weight")
    if not (0.0 <= w_peak <= 1.0):
        raise ValueError(f"peak_weight must be in [0.0, 1.0], got {peak_weight!r}.")
    active_maxima = [max(scores) for scores in phase_scores.values() if scores]
    if not active_maxima:
        return 0.0
    mean_max = sum(active_maxima) / len(active_maxima)
    peak_max = max(active_maxima)
    return w_peak * peak_max + (1.0 - w_peak) * mean_max
```

- [ ] **Шаг 5: Проверить тесты и неизменность порепликового классификатора `CRI v2` относительно `cri-v2-frozen`**

Выполнить:
```bash
python3 -m pytest tests/test_cjm_engine.py -v
git diff cri-v2-frozen -- mvp/cjm_engine.py
```
Ожидается: все тесты `test_cjm_engine.py` проходят; diff в `mvp/cjm_engine.py` затрагивает **исключительно** функцию `compute_gfs`.

- [ ] **Шаг 6: Зафиксировать обновление `compute_gfs`**

```bash
git add mvp/cjm_engine.py tests/test_cjm_engine.py
git commit -m "feat(cjm): update GFS to 0.50 peak + 0.50 mean while preserving frozen CRI v2 rules"
```

---

### Задача 2: Протокол hold-out, инструкция разметчикам, бейзлайны, Cohen's $\kappa$, ДИ Уилсона и тест Макнемара

**Файлы:**
- Create: `mvp/data/holdout_annotation_guide.md`
- Create: `mvp/data/holdout_template_unlabeled.json` (50 сложных кейсов без меток и без тегов категорий)
- Create: `mvp/data/holdout_quota_metadata.json` (отдельный учёт категорий сложности для соблюдения квот, скрытый от разметчиков)
- Create: `mvp/evaluate_holdout.py`
- Create: `tests/test_evaluate_holdout.py`

**Интерфейсы:**
- Produces:
  - `wilson_interval(successes: int, total: int, z: float = 1.959963984540054) -> tuple[float, float]`
  - `cohens_kappa(labels_a: list[int | bool], labels_b: list[int | bool]) -> float`
  - `mcnemar_exact_test(correct_a: list[bool], correct_b: list[bool]) -> dict[str, Any]`
  - `predict_keyword_sentiment_baseline(turn: DialogueTurn) -> tuple[int, bool]`
  - `TfidfLogRegBaseline` (`fit(dev_records)`, `predict_turn(turn) -> tuple[int, bool]`)
  - `evaluate_holdout_corpus(holdout_path: Path, dev_path: Path, annotator_a_path: Path | None = None, annotator_b_path: Path | None = None) -> dict[str, Any]`

- [ ] **Шаг 1: Написать падающие тесты `tests/test_evaluate_holdout.py` на статистику, бейзлайны и анти-утечку**

```python
"""Тесты модуля честной hold-out валидации (Cohen's kappa, ДИ Уилсона, Макнемар, бейзлайны)."""

from __future__ import annotations

import json
import math
from pathlib import Path
import sys

import pytest

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from mvp.cjm_engine import DialogueTurn  # noqa: E402
from mvp.evaluate_holdout import (  # noqa: E402
    TfidfLogRegBaseline,
    cohens_kappa,
    confusion_matrix_3x3,
    evaluate_holdout_corpus,
    mcnemar_exact_test,
    predict_keyword_sentiment_baseline,
    wilson_interval,
)


def test_wilson_interval_and_cohens_kappa_and_mcnemar_exact() -> None:
    """Точная проверка формул ДИ Уилсона, Cohen's kappa и парного теста Макнемара."""
    lo, hi = wilson_interval(14, 15)
    assert 0.69 <= lo <= 0.72
    assert 0.97 <= hi <= 1.00
    assert wilson_interval(0, 0) == (0.0, 0.0)

    # Полное согласие -> kappa == 1.0; частичное -> 0 < kappa < 1
    assert cohens_kappa([1, 2, 3, 1, 2, 3], [1, 2, 3, 1, 2, 3]) == pytest.approx(1.0)
    k_partial = cohens_kappa([1, 1, 2, 2, 3, 3], [1, 2, 2, 2, 3, 1])
    assert 0.20 < k_partial < 0.70

    # Макнемар: b=8 (верно только у A), c=1 (верно только у B) -> p = 2 * (C(9,0)+C(9,1))/2^9 = 20/512
    mc = mcnemar_exact_test(
        [True] * 8 + [False] + [True],
        [False] * 8 + [True] + [True],
    )
    assert mc["discordant_a_only"] == 8
    assert mc["discordant_b_only"] == 1
    assert mc["p_value"] == pytest.approx(20.0 / 512.0, rel=1e-6)
    assert mc["significant_005"] is True

    # Малая выборка с b=3, c=1 -> p = 0.625 (>= 0.05 -> significant_005 is False)
    mc_small = mcnemar_exact_test([True, True, True, False], [False, False, False, True])
    assert mc_small["discordant_a_only"] == 3
    assert mc_small["discordant_b_only"] == 1
    assert mc_small["p_value"] == pytest.approx(0.625, rel=1e-6)
    assert mc_small["significant_005"] is False


def test_confusion_matrix_and_baselines_behavior() -> None:
    """Проверка 3x3 confusion matrix, эвристического бейзлайна и zero-leakage TF-IDF + LR."""
    cm = confusion_matrix_3x3([1, 1, 2, 3, 3], [1, 2, 2, 3, 2])
    assert cm == [[1, 1, 0], [0, 1, 0], [0, 1, 1]]

    # Разумный бейзлайн ловит прямой ключевой сигнал аварии, но ошибается на ложном триггере ('камин')
    z_fire, em_fire = predict_keyword_sentiment_baseline(
        DialogueTurn(text="В коридоре пожар и запах дыма!", phase=3)
    )
    assert z_fire == 3 and em_fire is True

    z_false, em_false = predict_keyword_sentiment_baseline(
        DialogueTurn(text="Какой уютный камин, просто огонь-завтрак, потоп эмоций!", phase=3)
    )
    assert z_false == 3 and em_false is True  # простая эвристика без защиты от метафор даёт FP

    # TF-IDF + LR обучается на 100 dev-диалогах и возвращает валидные зоны {1,2,3}
    dev_path = ROOT_DIR / "mvp" / "data" / "hotel_dialogues_100.json"
    dev_records = json.loads(dev_path.read_text(encoding="utf-8"))
    clf = TfidfLogRegBaseline(seed=42).fit(dev_records)
    z_ml, em_ml = clf.predict_turn(DialogueTurn(text="Подскажите пароль от Wi-Fi?", phase=3))
    assert z_ml in {1, 2, 3}
    assert isinstance(em_ml, bool)


def test_evaluate_holdout_corpus_with_dual_annotators(tmp_path: Path) -> None:
    """Полный цикл hold-out с двумя независимыми разметчиками, Cohen's kappa и разбором промахов."""
    sample_cases = [
        {
            "id": "HO-01",
            "text": "Добрый день, подскажите пароль от Wi-Fi в лобби.",
            "phase": 2,
            "repeat_count": 0,
            "wait_minutes": 0.0,
            "sla_minutes": 15.0,
            "vip_prior": 1.0,
            "expected_zone": 1,
            "expected_aspect": "general_info",
            "is_emergency": False,
        },
        {
            "id": "HO-02",
            "text": "Камин в холле греет отлично, впечатления — просто огонь!",
            "phase": 3,
            "repeat_count": 0,
            "wait_minutes": 0.0,
            "sla_minutes": 15.0,
            "vip_prior": 0.0,
            "expected_zone": 1,
            "expected_aspect": "general_info",
            "is_emergency": False,
        },
        {
            "id": "HO-03",
            "text": "Восхитительно спать под звук дрели за стеной с шести утра, молодцы!",
            "phase": 3,
            "repeat_count": 0,
            "wait_minutes": 0.0,
            "sla_minutes": 15.0,
            "vip_prior": 0.0,
            "expected_zone": 2,
            "expected_aspect": "hvac_comfort",
            "is_emergency": False,
        },
        {
            "id": "HO-04",
            "text": "Сверху с потолка полилась горячая вода прямо на кровать и розетку!",
            "phase": 3,
            "repeat_count": 0,
            "wait_minutes": 0.0,
            "sla_minutes": 15.0,
            "vip_prior": 0.0,
            "expected_zone": 3,
            "expected_aspect": "emergency_safety",
            "is_emergency": True,
        },
    ]
    ho_path = tmp_path / "holdout.json"
    ho_path.write_text(json.dumps(sample_cases, ensure_ascii=False), encoding="utf-8")

    ann_a = tmp_path / "ann_a.json"
    ann_b = tmp_path / "ann_b.json"
    ann_a.write_text(
        json.dumps(
            [
                {"id": c["id"], "expected_zone": c["expected_zone"], "is_emergency": c["is_emergency"]}
                for c in sample_cases
            ],
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )
    ann_b.write_text(
        json.dumps(
            [
                {"id": "HO-01", "expected_zone": 1, "is_emergency": False},
                {"id": "HO-02", "expected_zone": 2, "is_emergency": False},
                {"id": "HO-03", "expected_zone": 2, "is_emergency": False},
                {"id": "HO-04", "expected_zone": 3, "is_emergency": True},
            ],
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )

    dev_path = ROOT_DIR / "mvp" / "data" / "hotel_dialogues_100.json"
    res = evaluate_holdout_corpus(ho_path, dev_path, annotator_a_path=ann_a, annotator_b_path=ann_b)

    assert res["dataset_size"] == 4
    assert res["annotation_protocol"]["mode"] == "dual_human_blind"
    assert math.isfinite(res["annotation_protocol"]["cohens_kappa_zone"])
    assert set(res["models"].keys()) == {"cri_v1", "keyword_sentiment", "tfidf_logreg", "cri_v2_frozen"}
    assert "emergency_recall_wilson_95" in res["models"]["cri_v2_frozen"]
    assert "zone3_recall_wilson_95" in res["models"]["cri_v2_frozen"]
    assert "confusion_matrix" in res["models"]["cri_v2_frozen"]
    assert "mcnemar_vs_keyword_sentiment" in res["comparisons"]
    assert isinstance(res["error_analysis"], list)
```

- [ ] **Шаг 2: Запустить тест и убедиться, что он падает (`ModuleNotFoundError`)**

Выполнить: `python3 -m pytest tests/test_evaluate_holdout.py -v`  
Ожидается: `FAIL` с `ModuleNotFoundError: No module named 'mvp.evaluate_holdout'`.

- [ ] **Шаг 3: Создать инструкцию разметчикам `mvp/data/holdout_annotation_guide.md` и неразмеченный шаблон `mvp/data/holdout_template_unlabeled.json` (с отдельным `holdout_quota_metadata.json`)**

В `mvp/data/holdout_annotation_guide.md` включаются строго наблюдаемые определения (без `CRI`, без `0,40` и `0,70`):
- **Зона 1:** рутинный вопрос или сервисная просьба без жалобы, без поломки, без аллергии/медконтекста и без нарушения SLA;
- **Зона 2:** первичная жалоба, поломка оборудования, проблема чистоты, задержка сервиса, уточнение аллергена или попытка обхода правил отеля (без угрозы жизни/безопасности и при отсутствии хронического игнорирования);
- **Зона 3:** (а) экстренная угроза жизни, здоровью, пожар/задымление/газ, залитие/прорыв воды, ночная блокировка доступа в номер/ребёнок внутри, овербукинг/выселение, угроза полиции/суда/кражи (`is_emergency = true`); **ИЛИ** (б) **третье и более повторное обращение** по той же нерешённой проблеме либо **ожидание реакции дольше 30 минут** при явном недовольстве гостя (`is_emergency = false`, `expected_zone = 3`).

В `mvp/data/holdout_template_unlabeled.json` размещаются 50 уникальных сложных обращений в формате `[{"id": "HO-001", "text": "...", "phase": ..., "repeat_count": ..., "wait_minutes": ..., "sla_minutes": 15.0, "vip_prior": ..., "expected_zone": null, "expected_aspect": null, "is_emergency": null}]` (без запланированных ответов и без категории квот!).
В `mvp/data/holdout_quota_metadata.json` хранятся только ID и planned stress-категория для проверки соблюдения квот (≥ 10 ложных триггеров, ≥ 10 VIP, ≥ 22 Зоны 3 после добавления 25 кейсов от автора/знакомого).

- [ ] **Шаг 4: Реализовать `mvp/evaluate_holdout.py`**

Ключевой код модуля `mvp/evaluate_holdout.py`:
```python
"""Честная оценка замороженной модели CRI v2 против бейзлайнов на hold-out выборке.

Включает:
- 95% доверительный интервал Уилсона;
- межэкспертную согласованность Cohen's kappa (строго между людьми до согласования);
- точный парный тест Макнемара с выводом расходящихся пар (b, c);
- разумный эвристический бейзлайн `Keyword-Emergency + Sentiment` (без защиты от метафор/отрицаний);
- ML-бейзлайн `TF-IDF + L2 LogisticRegression` на NumPy (обучается строго на 100 dev-диалогах);
- выгрузку реальных ошибок замороженной CRI v2 для таблицы разбора промахов.
"""

from __future__ import annotations

from collections import Counter
import hashlib
import json
import math
from pathlib import Path
import re
from typing import Any

import numpy as np

from mvp.cjm_engine import ASPECTS, DialogueTurn, evaluate_turn, route_zone

_DEFAULT_DEV_PATH = Path(__file__).resolve().parent / "data" / "hotel_dialogues_100.json"
_DEFAULT_HOLDOUT_PATH = Path(__file__).resolve().parent / "data" / "holdout_dialogues.json"

_TOK_RE = re.compile(r"[а-яёa-z0-9]+", re.IGNORECASE)

_BASELINE_EMERGENCY_ROOTS: tuple[str, ...] = (
    "пожар",
    "дым",
    "огонь",
    "гар",
    "газ",
    "потоп",
    "затопи",
    "залива",
    "хлещет",
    "прорва",
    "капает",
    "течет",
    "скор",
    "сознан",
    "отек",
    "анафилакс",
    "дышать",
    "полиц",
    "суд",
    "украли",
    "овербукинг",
    "выселя",
    "камин",
)

_BASELINE_NEG_ROOTS: tuple[str, ...] = (
    "плох",
    "ужас",
    "кошмар",
    "гряз",
    "слом",
    "не работ",
    "холод",
    "жарк",
    "душн",
    "шум",
    "жалоб",
    "ошибк",
    "долго",
    "груб",
    "аллерг",
)

_BASELINE_POS_ROOTS: tuple[str, ...] = (
    "спасиб",
    "отличн",
    "прекрасн",
    "хорош",
    "великолеп",
    "уютн",
    "добр",
    "пожалуйста",
)


def wilson_interval(successes: int, total: int, z: float = 1.959963984540054) -> tuple[float, float]:
    """Возвращает 95% доверительный интервал Уилсона (lo, hi) в долях [0, 1]."""
    if total <= 0:
        return 0.0, 0.0
    p = successes / total
    z2 = z * z
    denom = 1.0 + z2 / total
    center = (p + z2 / (2.0 * total)) / denom
    half = (z * math.sqrt((p * (1.0 - p) + z2 / (4.0 * total)) / total)) / denom
    return max(0.0, center - half), min(1.0, center + half)


def cohens_kappa(labels_a: list[Any], labels_b: list[Any]) -> float:
    """Вычисляет коэффициент согласованности Cohen's kappa между двумя разметчиками."""
    if len(labels_a) != len(labels_b) or not labels_a:
        raise ValueError("labels_a and labels_b must be non-empty lists of equal length")
    n = len(labels_a)
    observed = sum(1 for a, b in zip(labels_a, labels_b, strict=True) if a == b) / n
    counts_a = Counter(labels_a)
    counts_b = Counter(labels_b)
    categories = set(counts_a.keys()) | set(counts_b.keys())
    expected = sum((counts_a[c] / n) * (counts_b[c] / n) for c in categories)
    if expected >= 1.0:
        return 1.0 if observed >= 1.0 else 0.0
    return (observed - expected) / (1.0 - expected)


def mcnemar_exact_test(correct_a: list[bool], correct_b: list[bool]) -> dict[str, Any]:
    """Точный двусторонний биномиальный тест Макнемара для парного сравнения двух моделей."""
    if len(correct_a) != len(correct_b):
        raise ValueError("correct_a and correct_b must have identical length")
    b = sum(1 for a, c in zip(correct_a, correct_b, strict=True) if a and not c)
    c = sum(1 for a, b_ok in zip(correct_a, correct_b, strict=True) if not a and b_ok)
    n_disc = b + c
    if n_disc == 0:
        p_val = 1.0
    else:
        k_min = min(b, c)
        tail = sum(math.comb(n_disc, k) for k in range(0, k_min + 1)) / (2.0**n_disc)
        p_val = min(1.0, 2.0 * tail)
    return {
        "discordant_a_only": b,
        "discordant_b_only": c,
        "discordant_total": n_disc,
        "p_value": round(p_val, 6),
        "significant_005": p_val < 0.05,
    }


def confusion_matrix_3x3(y_true: list[int], y_pred: list[int]) -> list[list[int]]:
    """Строит матрицу ошибок 3x3 для зон {1, 2, 3}."""
    mat = [[0, 0, 0] for _ in range(3)]
    for t, p in zip(y_true, y_pred, strict=True):
        mat[t - 1][p - 1] += 1
    return mat


def predict_keyword_sentiment_baseline(turn: DialogueTurn) -> tuple[int, bool]:
    """Простой разумный эвристический бейзлайн: словарные аварии без защиты от отрицаний + простая тональность."""
    low = turn.text.lower().replace("ё", "е")
    is_em = any(root in low for root in _BASELINE_EMERGENCY_ROOTS)
    if is_em:
        return 3, True
    neg_hits = sum(1 for root in _BASELINE_NEG_ROOTS if root in low)
    pos_hits = sum(1 for root in _BASELINE_POS_ROOTS if root in low)
    score = 0.20 * pos_hits - 0.35 * neg_hits
    score = max(-1.0, min(1.0, score))
    cri_simple = (
        0.40 * ((1.0 - score) / 2.0)
        + 0.25 * min(1.0, turn.repeat_count / 3.0)
        + 0.20 * min(1.0, turn.wait_minutes / (2.0 * turn.sla_minutes))
        + 0.15 * turn.vip_prior
    )
    return route_zone(max(0.0, min(1.0, cri_simple))), False


def _tokenize_ngrams(text: str) -> list[str]:
    low = text.lower().replace("ё", "е")
    words = _TOK_RE.findall(low)
    grams = list(words)
    for w in words:
        if len(w) >= 4:
            grams.extend(f"c:{w[i:i+4]}" for i in range(len(w) - 3))
    return grams


class TfidfLogRegBaseline:
    """Лёгкий ML-бейзлайн (TF-IDF + L2 мультиномиальная логистическая регрессия на NumPy)."""

    def __init__(self, *, lr: float = 0.6, l2: float = 1e-3, epochs: int = 350, seed: int = 42) -> None:
        self.lr = lr
        self.l2 = l2
        self.epochs = epochs
        self.seed = seed
        self.vocab: dict[str, int] = {}
        self.idf: np.ndarray | None = None
        self.w_zone: np.ndarray | None = None
        self.b_zone: np.ndarray | None = None
        self.w_em: np.ndarray | None = None
        self.b_em: float = 0.0

    def _featurize_texts(self, texts: list[str], *, fit: bool) -> np.ndarray:
        docs = [_tokenize_ngrams(t) for t in texts]
        if fit:
            df: Counter[str] = Counter()
            for doc in docs:
                df.update(set(doc))
            terms = sorted(t for t, c in df.items() if c >= 2)
            if not terms:
                terms = sorted(df.keys())
            self.vocab = {t: idx for idx, t in enumerate(terms)}
            n_docs = len(docs)
            self.idf = np.array(
                [math.log((1.0 + n_docs) / (1.0 + df[t])) + 1.0 for t in terms],
                dtype=np.float64,
            )
        assert self.idf is not None
        mat = np.zeros((len(docs), len(self.vocab)), dtype=np.float64)
        for row_idx, doc in enumerate(docs):
            tf = Counter(t for t in doc if t in self.vocab)
            for term, cnt in tf.items():
                col = self.vocab[term]
                mat[row_idx, col] = (1.0 + math.log(cnt)) * self.idf[col]
            norm = float(np.linalg.norm(mat[row_idx]))
            if norm > 0.0:
                mat[row_idx] /= norm
        return mat

    def _build_design(self, records_or_turns: list[Any], *, fit: bool) -> np.ndarray:
        texts: list[str] = []
        meta_rows: list[list[float]] = []
        for item in records_or_turns:
            if isinstance(item, DialogueTurn):
                texts.append(item.text)
                meta_rows.append(
                    [
                        item.phase / 5.0,
                        min(1.0, item.repeat_count / 3.0),
                        min(1.0, item.wait_minutes / (2.0 * item.sla_minutes)),
                        item.vip_prior,
                    ]
                )
            else:
                texts.append(str(item["text"]))
                sla = float(item["sla_minutes"])
                meta_rows.append(
                    [
                        float(item["phase"]) / 5.0,
                        min(1.0, float(item["repeat_count"]) / 3.0),
                        min(1.0, float(item["wait_minutes"]) / (2.0 * sla)),
                        float(item["vip_prior"]),
                    ]
                )
        x_txt = self._featurize_texts(texts, fit=fit)
        x_meta = np.asarray(meta_rows, dtype=np.float64)
        return np.hstack([x_txt, x_meta])

    def fit(self, dev_records: list[dict[str, Any]]) -> TfidfLogRegBaseline:
        """Обучает TF-IDF + LR строго на dev-наборе без утечки hold-out."""
        x = self._build_design(dev_records, fit=True)
        y_zone = np.array([int(r["expected_zone"]) - 1 for r in dev_records], dtype=np.int64)
        y_em = np.array([1.0 if bool(r["is_emergency"]) else 0.0 for r in dev_records], dtype=np.float64)

        n, d = x.shape
        w_z = np.zeros((d, 3), dtype=np.float64)
        b_z = np.zeros(3, dtype=np.float64)
        y_onehot = np.eye(3, dtype=np.float64)[y_zone]

        for _ in range(self.epochs):
            logits = x @ w_z + b_z
            logits -= np.max(logits, axis=1, keepdims=True)
            probs = np.exp(logits)
            probs /= np.sum(probs, axis=1, keepdims=True)
            err = (probs - y_onehot) / n
            w_z -= self.lr * (x.T @ err + self.l2 * w_z)
            b_z -= self.lr * np.sum(err, axis=0)

        w_e = np.zeros(d, dtype=np.float64)
        b_e = 0.0
        for _ in range(self.epochs):
            z_e = np.clip(x @ w_e + b_e, -30.0, 30.0)
            p_e = 1.0 / (1.0 + np.exp(-z_e))
            err_e = (p_e - y_em) / n
            w_e -= self.lr * (x.T @ err_e + self.l2 * w_e)
            b_e -= self.lr * float(np.sum(err_e))

        self.w_zone = w_z
        self.b_zone = b_z
        self.w_em = w_e
        self.b_em = b_e
        return self

    def predict_turn(self, turn: DialogueTurn) -> tuple[int, bool]:
        """Возвращает предсказанные (zone, is_emergency) для одного обращения."""
        assert self.w_zone is not None and self.b_zone is not None and self.w_em is not None
        x = self._build_design([turn], fit=False)
        logits = x @ self.w_zone + self.b_zone
        zone = int(np.argmax(logits[0])) + 1
        z_e = float(np.clip((x @ self.w_em + self.b_em)[0], -30.0, 30.0))
        em_flag = (1.0 / (1.0 + math.exp(-z_e))) >= 0.50
        return zone, em_flag


def _summarize_model(
    name: str,
    y_zone: list[int],
    y_em: list[bool],
    vip_mask: list[bool],
    pred_zone: list[int],
    pred_em_zone3: list[bool],
) -> dict[str, Any]:
    n = len(y_zone)
    zone_ok = [p == t for p, t in zip(pred_zone, y_zone, strict=True)]
    acc_cnt = sum(zone_ok)
    acc_lo, acc_hi = wilson_interval(acc_cnt, n)

    em_indices = [i for i, flag in enumerate(y_em) if flag]
    em_n = len(em_indices)
    em_caught = sum(1 for i in em_indices if pred_zone[i] == 3)
    em_lo, em_hi = wilson_interval(em_caught, em_n)

    z3_indices = [i for i, z in enumerate(y_zone) if z == 3]
    z3_n = len(z3_indices)
    z3_caught = sum(1 for i in z3_indices if pred_zone[i] == 3)
    z3_lo, z3_hi = wilson_interval(z3_caught, z3_n)

    vip_indices = [i for i, flag in enumerate(vip_mask) if flag]
    vip_n = len(vip_indices)
    vip_fp = sum(1 for i in vip_indices if pred_zone[i] > 1)
    vip_lo, vip_hi = wilson_interval(vip_fp, vip_n)

    return {
        "model": name,
        "zone_correct": acc_cnt,
        "zone_accuracy": round(acc_cnt / n, 6) if n else 0.0,
        "zone_accuracy_pct": round((acc_cnt / n) * 100.0, 2) if n else 0.0,
        "zone_accuracy_wilson_95": [round(acc_lo * 100.0, 2), round(acc_hi * 100.0, 2)],
        "emergency_total": em_n,
        "emergency_caught": em_caught,
        "emergency_recall_pct": round((em_caught / em_n) * 100.0, 2) if em_n else 0.0,
        "emergency_recall_wilson_95": [round(em_lo * 100.0, 2), round(em_hi * 100.0, 2)],
        "zone3_total": z3_n,
        "zone3_caught": z3_caught,
        "zone3_recall_pct": round((z3_caught / z3_n) * 100.0, 2) if z3_n else 0.0,
        "zone3_recall_wilson_95": [round(z3_lo * 100.0, 2), round(z3_hi * 100.0, 2)],
        "vip_neutral_total": vip_n,
        "vip_false_escalations": vip_fp,
        "vip_false_escalation_pct": round((vip_fp / vip_n) * 100.0, 2) if vip_n else 0.0,
        "vip_false_escalation_wilson_95": [round(vip_lo * 100.0, 2), round(vip_hi * 100.0, 2)],
        "confusion_matrix": confusion_matrix_3x3(y_zone, pred_zone),
    }


def evaluate_holdout_corpus(
    holdout_path: Path = _DEFAULT_HOLDOUT_PATH,
    dev_path: Path = _DEFAULT_DEV_PATH,
    *,
    annotator_a_path: Path | None = None,
    annotator_b_path: Path | None = None,
) -> dict[str, Any]:
    """Прогоняет 4 модели на hold-out корпусе, считает Cohen's kappa, ДИ Уилсона и Макнемара."""
    raw_bytes = holdout_path.read_bytes()
    dataset_sha256 = hashlib.sha256(raw_bytes).hexdigest()
    records: list[dict[str, Any]] = json.loads(raw_bytes.decode("utf-8"))
    dev_records: list[dict[str, Any]] = json.loads(dev_path.read_text(encoding="utf-8"))

    # Межэкспертная согласованность строго между двумя людьми-разметчиками до согласования
    if annotator_a_path is not None and annotator_b_path is not None:
        a_map = {r["id"]: r for r in json.loads(annotator_a_path.read_text(encoding="utf-8"))}
        b_map = {r["id"]: r for r in json.loads(annotator_b_path.read_text(encoding="utf-8"))}
        ids = [r["id"] for r in records]
        za = [int(a_map[i]["expected_zone"]) for i in ids]
        zb = [int(b_map[i]["expected_zone"]) for i in ids]
        ea = [bool(a_map[i]["is_emergency"]) for i in ids]
        eb = [bool(b_map[i]["is_emergency"]) for i in ids]
        annotation_protocol: dict[str, Any] = {
            "mode": "dual_human_blind",
            "cohens_kappa_zone": round(cohens_kappa(za, zb), 4),
            "cohens_kappa_emergency": round(cohens_kappa(ea, eb), 4),
            "raw_agreement_zone_pct": round(
                sum(1 for x, y in zip(za, zb, strict=True) if x == y) / len(ids) * 100.0, 2
            ),
        }
    else:
        annotation_protocol = {
            "mode": "single_human_out_of_design",
            "cohens_kappa_zone": None,
            "cohens_kappa_emergency": None,
            "raw_agreement_zone_pct": None,
        }

    clf_ml = TfidfLogRegBaseline(seed=42).fit(dev_records)

    y_zone: list[int] = []
    y_em: list[bool] = []
    vip_mask: list[bool] = []
    pred_v1: list[int] = []
    pred_kw: list[int] = []
    pred_ml: list[int] = []
    pred_v2: list[int] = []
    error_analysis: list[dict[str, Any]] = []

    for item in records:
        turn = DialogueTurn(
            text=str(item["text"]),
            phase=int(item["phase"]),
            repeat_count=int(item["repeat_count"]),
            wait_minutes=float(item["wait_minutes"]),
            sla_minutes=float(item["sla_minutes"]),
            vip_prior=float(item["vip_prior"]),
        )
        exp_z = int(item["expected_zone"])
        exp_em = bool(item["is_emergency"])
        y_zone.append(exp_z)
        y_em.append(exp_em)
        vip_mask.append(float(item["vip_prior"]) == 1.0 and exp_z == 1)

        assessment = evaluate_turn(turn)
        kw_z, _ = predict_keyword_sentiment_baseline(turn)
        ml_z, _ = clf_ml.predict_turn(turn)

        pred_v1.append(assessment.zone_v1)
        pred_kw.append(kw_z)
        pred_ml.append(ml_z)
        pred_v2.append(assessment.zone_v2)

        if assessment.zone_v2 != exp_z:
            error_analysis.append(
                {
                    "id": str(item["id"]),
                    "text": str(item["text"]),
                    "expected_zone": exp_z,
                    "predicted_zone_v2": assessment.zone_v2,
                    "expected_is_emergency": exp_em,
                    "cri_v2": assessment.cri_v2,
                    "sentiment_score": assessment.sentiment_score,
                    "severity_floor": assessment.severity_floor,
                    "predicted_aspect": assessment.aspect,
                }
            )

    models = {
        "cri_v1": _summarize_model("CRI v1", y_zone, y_em, vip_mask, pred_v1, [z == 3 for z in pred_v1]),
        "keyword_sentiment": _summarize_model("Keyword-Emergency + Sentiment", y_zone, y_em, vip_mask, pred_kw, [z == 3 for z in pred_kw]),
        "tfidf_logreg": _summarize_model("TF-IDF + LogisticRegression", y_zone, y_em, vip_mask, pred_ml, [z == 3 for z in pred_ml]),
        "cri_v2_frozen": _summarize_model("CRI v2 (frozen)", y_zone, y_em, vip_mask, pred_v2, [z == 3 for z in pred_v2]),
    }

    ok_v2 = [p == t for p, t in zip(pred_v2, y_zone, strict=True)]
    ok_kw = [p == t for p, t in zip(pred_kw, y_zone, strict=True)]
    ok_v1 = [p == t for p, t in zip(pred_v1, y_zone, strict=True)]
    ok_ml = [p == t for p, t in zip(pred_ml, y_zone, strict=True)]

    comparisons = {
        "mcnemar_vs_keyword_sentiment": mcnemar_exact_test(ok_v2, ok_kw),
        "mcnemar_vs_cri_v1": mcnemar_exact_test(ok_v2, ok_v1),
        "mcnemar_vs_tfidf_logreg": mcnemar_exact_test(ok_v2, ok_ml),
    }

    return {
        "dataset_size": len(records),
        "dataset_sha256": dataset_sha256,
        "frozen_tag": "cri-v2-frozen",
        "annotation_protocol": annotation_protocol,
        "models": models,
        "comparisons": comparisons,
        "error_count_v2": len(error_analysis),
        "error_analysis": error_analysis,
    }
```

- [ ] **Шаг 5: Запустить тесты `tests/test_evaluate_holdout.py`**

Выполнить: `python3 -m pytest tests/test_evaluate_holdout.py -v`  
Ожидается: все тесты проходят.

- [ ] **Шаг 6: Запушить неразмеченный шаблон + инструкцию разметчикам и запросить у пользователя слепую разметку (чекпоинт!)**

```bash
sha256sum mvp/data/holdout_template_unlabeled.json
git add mvp/data/holdout_annotation_guide.md mvp/data/holdout_template_unlabeled.json mvp/data/holdout_quota_metadata.json mvp/evaluate_holdout.py tests/test_evaluate_holdout.py
git commit -m "feat(eval): add blind hold-out protocol, baselines, Wilson CI, kappa and McNemar"
git push origin main
```
На этом шаге исполнитель **останавливается и просит пользователя** (и при наличии второго разметчика-человека) добавить 20–25 «живых» кейсов и выполнить слепую разметку `mvp/data/holdout_dialogues.json` (или двух файлов разметки `ann_a.json` / `ann_b.json`), после чего запускает `evaluate_holdout_corpus` без каких-либо изменений в `cjm_engine.py`.

---

### Задача 3: Пересборка `mvp/finance_model.py` (единый `adoption`, цепочка $\Delta\text{GRI}$, ФОТ снизу вверх, `overlap_haircut`, безубыточность и GPU/HVAC)

**Файлы:**
- Modify: `mvp/finance_model.py`
- Modify: `tests/test_finance_model.py`

**Интерфейсы:**
- Produces / Updates:
  - `derive_delta_gri(...) -> dict[str, Any]`
  - `compute_drivers(..., guest_adoption_rate=0.35, alpha_ai=0.65, p_detect=0.50, p_recover_ref=0.60, k_labor=1.0, overlap_haircut=0.15, delta_gri_override=None, haircut_include_labor=False)`
  - `compute_breakeven_delta_gri(...) -> dict[str, Any]`
  - `compute_sensitivity(...) -> dict[str, Any]` (включая компактную сетку `delta_gri × alpha_ai`, `delta_gri × k_labor`, `haircut` 10/15/25%, `stabilization_lag` 1/2/4)
  - `calculate_all_models(...)` с интервалами `assumption_band` (`pessimistic`, `base`, `optimistic`) внутри сценариев `s1..s3`, разбивкой облачного OPEX в С1–С2 и `net_savings_mln` / `payback_years` в `hvac_model`.

- [ ] **Шаг 1: Написать падающие тесты `tests/test_finance_model.py` для новой экономики и инвариантов**

Добавить и обновить следующие тесты в `tests/test_finance_model.py`:
```python
def test_mechanistic_delta_gri_and_no_review_gating() -> None:
    """ΔGRI выводится из фиксированной шкалы 86.0 (0.85*95 + 0.15*35) без review gating."""
    from mvp.finance_model import derive_delta_gri

    res = derive_delta_gri(guest_adoption_rate=0.35, alpha_ai=0.65, p_detect=0.50, p_recover_ref=0.60)
    assert res["gri_base"] == pytest.approx(86.0)
    assert res["delta_gri_pp"] == pytest.approx(0.15 * 0.35 * 0.50 * 0.60 * (82.0 - 35.0))
    assert res["gri_target"] == pytest.approx(86.0 + res["delta_gri_pp"])

    res_hi = derive_delta_gri(guest_adoption_rate=0.35, alpha_ai=0.75, p_detect=0.50, p_recover_ref=0.60)
    assert res_hi["delta_gri_pp"] == pytest.approx(res["delta_gri_pp"])

    res_ov1 = derive_delta_gri(alpha_ai=0.50, delta_gri_override=1.0)
    res_ov2 = derive_delta_gri(alpha_ai=0.75, delta_gri_override=1.0)
    assert res_ov1["delta_gri_pp"] == pytest.approx(1.0)
    assert res_ov2["delta_gri_pp"] == pytest.approx(1.0)


def test_bottom_up_fte_remaining_turnover_and_overlap_haircut() -> None:
    """ФОТ выводится снизу вверх, текучесть считается от (336 - FTE_eff), haircut = 15%."""
    base = get_cosmos_2025_base()
    nights = base["occupied_room_nights"]
    drivers = compute_drivers()

    labor = drivers["labor_and_turnover"]
    expected_fte = nights * 3.0 * (4.0 / 60.0) * 0.35 * 0.65 / 1850.0
    assert labor["fte_saved"] == pytest.approx(expected_fte)
    assert labor["remaining_headcount"] == pytest.approx(336.0 - expected_fte)
    expected_turnover = (336.0 - expected_fte) * 0.80 * 0.35 * 302_000.0 / 1_000_000.0
    assert labor["turnover_savings_mln"] == pytest.approx(expected_turnover)

    drivers_hi_ai = compute_drivers(alpha_ai=0.75)
    assert drivers_hi_ai["labor_and_turnover"]["fte_saved"] == pytest.approx(expected_fte)

    rep_s1 = drivers["reputation_anderson"]["reputation_ebitda_s1_mln"]
    ota = drivers["ota_channel_shift"]["ota_ebitda_mln"]
    anc_s1 = drivers["ancillary_upsell"]["ancillary_s1_mln"]
    assert drivers["overlap_haircut_s1_mln"] == pytest.approx(-0.15 * (rep_s1 + ota + anc_s1))


def test_hvac_payback_cloud_opex_and_breakeven() -> None:
    """Smart HVAC окупается ~4.5 года; S1 раскладывает облако 24.18M; проверяется безубыточность."""
    hvac = compute_hvac_model(eligible_rooms=6_500, eligible_hotels=26)
    assert hvac["net_savings_mln"] == pytest.approx(hvac["total_savings_mln"] - 9.50)
    assert 4.2 <= hvac["payback_years"] <= 4.8

    model = calculate_all_models()
    s1 = model["scenarios"]["s1"]
    assert s1["opex_breakdown_mln"]["cloud_llm_api_rf"] == pytest.approx(
        model["gpu_tokenomics"]["cloud_annual_mln"]
    )
    assert set(s1["assumption_band"].keys()) == {"pessimistic", "base", "optimistic"}
    assert (
        s1["assumption_band"]["pessimistic"]["npv_3y_mln"]
        < s1["assumption_band"]["base"]["npv_3y_mln"]
        < s1["assumption_band"]["optimistic"]["npv_3y_mln"]
    )
```

- [ ] **Шаг 2: Запустить `tests/test_finance_model.py` и убедиться, что новые проверки падают**

Выполнить: `python3 -m pytest tests/test_finance_model.py -v`  
Ожидается: `FAIL` (новые функции и поля ещё не реализованы).

- [ ] **Шаг 3: Реализовать обновлённую модель в `mvp/finance_model.py`**

Добавить зафиксированные константы (без подгонки):
```python
GUEST_ADOPTION_RATE_DEFAULT: float = 0.35
ALPHA_AI_REF: float = 0.65

GRI_POS_SHARE: float = 0.85
GRI_POS_SCORE: float = 95.0
GRI_NEG_SHARE: float = 0.15
GRI_NEG_SCORE: float = 35.0
GRI_RECOVERED_SCORE: float = 82.0
GRI_DETECT_RATE_DEFAULT: float = 0.50
GRI_RECOVER_REF_DEFAULT: float = 0.60

ROUTINE_DESK_REQUESTS_PER_ROOM_DAY: float = 3.0
AVG_HANDLING_MINUTES_SAVED: float = 4.0
PRODUCTIVE_HOURS_PER_FTE_YEAR: float = 1850.0
MAX_ROUTINE_HEADCOUNT_SHARE: float = 0.35

OTA_REPEAT_DIRECT_CONVERSION: float = 0.24
OVERLAP_HAIRCUT_DEFAULT: float = 0.15
```
В `compute_hvac_model` добавить:
```python
net_savings_mln = total_savings_mln - HVAC_ANNUAL_OPEX_MLN
payback_years = capex_mln / net_savings_mln if net_savings_mln > 0.0 else None
```
В `compute_drivers` реализовать:
1. `derive_delta_gri(...)` по формуле `GRI_NEG_SHARE * adoption * p_detect * p_recover_ref * min(1.0, alpha_ai / ALPHA_AI_REF) * (GRI_RECOVERED_SCORE - GRI_NEG_SCORE)` (если передан `delta_gri_override is not None`, использовать `delta_gri_override` напрямую без масштабирования на `alpha_ai`/`adoption`).
2. `effective_fte_saved = min(FRONT_DESK_HEADCOUNT * MAX_ROUTINE_HEADCOUNT_SHARE, k_labor * raw_fte_saved)` где `raw_fte_saved` использует `alpha_for_labor = min(alpha_ai, ALPHA_AI_REF)`!
3. `remaining_headcount = FRONT_DESK_HEADCOUNT - effective_fte_saved`, `turnover_savings_mln` строго от `remaining_headcount`.
4. `alpha_cap = min(1.0, alpha_ai / ALPHA_AI_REF)` для допродаж (`adoption` в С1, `min(0.65, adoption + 0.12)` в С2–С3).
5. `ota_shift_rate = adoption * OTA_REPEAT_DIRECT_CONVERSION`.
6. `overlap_deduction_s1_mln = -overlap_haircut * (rep_s1 + ota + anc_s1)` (и аналогично для `s2/s3`; при `haircut_include_labor=True` также вычитается `overlap_haircut * (fot + turnover)`).
7. Профили допущений (`ASSUMPTION_PROFILES`):
   - `pessimistic`: `adoption=0.25, alpha_ai=0.50, p_detect=0.45, p_recover_ref=0.50, k_ru=0.25, k_labor=0.50, overlap_haircut=0.25`;
   - `base`: `adoption=0.35, alpha_ai=0.65, p_detect=0.50, p_recover_ref=0.60, k_ru=0.50, k_labor=1.00, overlap_haircut=0.15`;
   - `optimistic`: `adoption=0.50, alpha_ai=0.75, p_detect=0.60, p_recover_ref=0.70, k_ru=0.75, k_labor=1.00, overlap_haircut=0.10`.
8. В `_build_all_scenarios`: С1–С2 явно расписывают `opex_breakdown_mln` как `{"cloud_llm_api_rf": float(gpu["cloud_annual_mln"]), "platform_support_24_7": IT_CORE_ANNUAL_OPEX_MLN - float(gpu["cloud_annual_mln"]), ...}`.
9. `compute_breakeven_delta_gri` и расширенный `compute_sensitivity` (`delta_gri × alpha_ai`, `delta_gri × k_labor`, `haircut ∈ {0.10, 0.15, 0.25}`, `stabilization_lag ∈ {1, 2, 4}`).

- [ ] **Шаг 4: Запустить тесты и убедиться, что вся финансовая модель проходит**

Выполнить: `python3 -m pytest tests/test_finance_model.py -v`  
Ожидается: все тесты проходят, числа полностью сходятся.

- [ ] **Шаг 5: Зафиксировать обновление финансовой модели**

```bash
git add mvp/finance_model.py tests/test_finance_model.py
git commit -m "feat(finance): unify adoption/alpha_AI drivers, fix FTE turnover double count, add overlap haircut and sensitivity"
```

---

### Задача 4: Обновление `mvp/run_benchmarks.py` и генератора графиков `mvp/generate_charts.py`

**Файлы:**
- Modify: `mvp/run_benchmarks.py`
- Modify: `mvp/generate_charts.py`
- Modify: `tests/test_benchmarks_charts.py`

- [ ] **Шаг 1: Обновить `tests/test_benchmarks_charts.py` на наличие `holdout_benchmark`, полей `benchmark_role`, обновлённых графиков 1 и 4**
- [ ] **Шаг 2: Интегрировать `evaluate_holdout_corpus` в `mvp/run_benchmarks.py` и обновить `mvp/generate_charts.py`**
  - На `fig1_hitl_ablation.png`: правая панель показывает честное сравнение **на hold-out** (4 модели + ДИ Уилсона, с подписью выборки $n$ и $p$-значением/парами Макнемара), а левая схема помечает 100 диалогов как *функциональный тест правил*.
  - На `fig4_financial_dynamics.png`: пересчитанные траектории С1–С3 с указанием интервалов Пессимистичный–Оптимистичный, вычетом `overlap_haircut` в структуре EBITDA и подписью Smart HVAC (`~4,5 года окупаемости`).
  - На `fig2_c4_architecture.png` и `fig5_mvp_dashboard.png`: синхронизация подвала, NPV, IRR и статуса hold-out.
- [ ] **Шаг 3: Прогнать бенчмарки, генерацию графиков и тесты**

Выполнить:
```bash
python3 -m mvp.run_benchmarks
python3 -m mvp.generate_charts
python3 -m pytest tests/test_benchmarks_charts.py -v
```
Ожидается: сгенерированы свежие `metrics_summary.json` и 5 PNG (300 dpi), тесты проходят.

- [ ] **Шаг 4: Зафиксировать изменения**

```bash
git add mvp/run_benchmarks.py mvp/generate_charts.py mvp/artifacts/metrics_summary.json mvp/artifacts/figures/*.png tests/test_benchmarks_charts.py
git commit -m "feat(benchmarks): integrate hold-out metrics and recalibrated finance charts"
```

---

### Задача 5: Переработка текста и вёрстки `generate_full_docx.py` (строго ≤ 15 листов в Word)

**Файлы:**
- Modify: `generate_full_docx.py`
- Modify: `tests/test_documents_compliance.py` (обновление проверок DOCX/PDF)

- [ ] **Шаг 1: Обновить `SOURCES_CATALOG` и ссылки в `generate_full_docx.py`**
  - Удалить ключ `lightgcn` (`[30]`) и все упоминания `LightGCN` из текста.
  - Исправить `pp1912` (предварительно найденное официальное название *«Об утверждении Правил предоставления гостиничных услуг и услуг иных средств размещения в Российской Федерации»*, без «О внесении изменений...»).
  - Исправить `rkn140` (*«Об утверждении требований к обезличиванию персональных данных...»*).
  - Обновить `afk_report` на точную ссылку пресс-релиза от 15.04.2026 на `cosmosgroup.ru`.
  - Добавить отдельные источники для Таблицы 1 (`forbes_hennna`, `hilton_connie`, `rose_hosptech` с пометкой про корреляцию `+30%` трат).
- [ ] **Шаг 2: Внести содержательные правки по всем разделам `generate_full_docx.py`**
  - **Введение:** уточнить Задачу 1 (функциональный тест + независимый hold-out с бейзлайнами).
  - **1.1:** MDP $M = \langle S, A, P, R, \gamma \rangle$ как рамка (с $A$ и целевой $R$), явная эвристическая политика $\pi_{\text{CRI}}(s_t)$ в MVP/Фазе 1 и обучение политики после сбора логов.
  - **1.2 и Таблица 1:** актуальные ссылки, для Rose — формулировка корреляции `+30%`, для Cosmos — обновлённые интервалы окупаемости.
  - **1.3:** Формула (2) GFS (`0,50·max + 0,50·mean` как экспертное допущение, пояснение роли индекса vs пошаговый оверрайд); 100 диалогов = функциональный тест правил (CPU-время скоринга ~0,28 мс); **раздел про hold-out** (4 модели, ДИ Уилсона, Cohen's $\kappa$ / честный режим, пары Макнемара $(b, c)$ без ложных выводов при $p \ge 0{,}05$, таблица 5–10 реальных промахов `CRI v2`).
  - **2.2:** новый заголовок *«2.2. Двухуровневый LLM-контур, FSM-декодирование и слой Guardrails»*; явная формула нагрузки $2{,}18\text{ млн}$ с $\times 3{,}5\text{ реплики}$ (помечено как допущение нагрузки) и консервативной асимметрией (OPEX на 100% фонда vs выгоды на 35% `adoption`); 2–3 предложения про `Qwen 2.5 14B/32B` (Apache 2.0), ограничения `T-lite`/`Vikhr`/`YandexGPT-5-Lite`, единственную открытую замену с нуля `ai-sage/GigaChat-20B-A3B-instruct` (MIT) и необходимость валидации JSON/FSM при смене весов.
  - **2.3, 3.2, 3.3:** смягчение 572-ФЗ (*«спроектирован так, чтобы не обрабатывать биометрические ПДн»*); явная пометка киосков, Smart HVAC и Cosmos Club 2.0 как **расширений ядра**; в 3.2 прямо указана окупаемость Smart HVAC **`~4,5 года`** (чистая экономия `~29,5 млн ₽/год`); сжатие описаний расширений.
  - **3.4:** исправление нотации Андерсона ($\beta_2$ при $\ln(\text{CompRevPAR})$, а $\beta_{\text{ADR}}=0{,}89$, $\beta_{\text{Occ}}=0{,}54$, $\beta_{\text{RevPAR}}=1{,}42$); цепочка $\Delta\text{GRI}$ (`+0,74 п.п.` без review gating), ФОТ снизу вверх (`~66,6 FTE`, текучесть по оставшимся 269 чел.), `overlap_haircut` (экспертное допущение, 10/15/25%); Таблица 4 с интервалами Песс.–Опт. и округление в тексте до целых млн ₽; **компактная таблица чувствительности** ($\Delta\text{GRI} \times k_{\text{labor}}/\alpha_{\text{AI}}$ + безубыточность + `haircut`).
  - **3.5:** новый подраздел *«Ограничения исследования и направления дальнейшей работы»* (~0,5 стр.).
  - **Заключение:** 5 пунктов в точном соответствии 5 задачам Введения (в п. 5 — «разработана методика пилотной оценки методом синтетического контроля (SCM)»).
  - **Приложение А:** актуальное число `pytest` и ссылка на тег `cri-v2-frozen`.
- [ ] **Шаг 3: Проконтролировать бюджет `<= 15` листов при двупроходной сборке Word**

Выполнить: `python3 generate_full_docx.py`  
Если число страниц PDF превышает 15 — активировать предусмотренный в спецификации резерв объёма (сжатие описаний в Таблице 3 и/или перенос Рисунка 3 в презентацию/репозиторий с перенумерацией рисунков в `.docx`), пока `len(pypdf.PdfReader(...).pages) <= 15` и оглавление не сойдётся точно!

- [ ] **Шаг 4: Обновить тесты в `tests/test_documents_compliance.py` и прогнать их**

Выполнить: `python3 -m pytest tests/test_documents_compliance.py -k "docx or pdf or citations" -v`  
Ожидается: `PASS`.

---

### Задача 6: Синхронизация `.pptx`, `presentation.html`, `README.md`, SVG и всех автотестов

**Файлы:**
- Modify: `generate_pptx.py`
- Modify: `generate_presentation_html.py`
- Modify: `README.md`
- Modify: `assets/readme/hero.svg`, `assets/readme/pipeline.svg`
- Modify: `tests/test_documents_compliance.py`

- [ ] **Шаг 1: Синхронизировать 10 слайдов в `generate_pptx.py` и `generate_presentation_html.py`**
  - Слайд 5: формула GFS (0,5/0,5), функциональный тест 100 vs честный hold-out + бейзлайны + ДИ Уилсона.
  - Слайд 6: корректное пояснение CPU-времени скоринга правил (~0,28 мс) vs бюджет голоса + `Qwen 2.5` (Apache 2.0) / `GigaChat-20B-A3B` (MIT).
  - Слайд 7: смягчённая формулировка 572-ФЗ (*«спроектирован так, чтобы не обрабатывать биометрические ПДн»*).
  - Слайд 8: новые пересчитанные сценарии (интервалы Песс.–Опт., целые млн ₽, Smart HVAC ~4,5 года окупаемости).
  - Слайд 9: убран `LightGCN`, уточнён SCM как методика будущего пилота.
  - Слайд 10: 5 выводов под 5 задач, актуальное число автотестов и источники (с проверенной Rose 30% корреляцией и точными реквизитами).
- [ ] **Шаг 2: Синхронизировать `README.md`, `hero.svg` и `pipeline.svg`**
- [ ] **Шаг 3: Обновить `tests/test_documents_compliance.py` (запретить `LightGCN`, `39%`, старые завышенные цифры, `полностью выведен из-под сферы 572-ФЗ`, проверить новые токены и число тестов) и запустить пересборку**

Выполнить:
```bash
python3 generate_pptx.py
python3 generate_presentation_html.py
python3 -m pytest tests/ -v -W error
```
Ожидается: 100% pass без предупреждений.

---

### Задача 7: Финальная проверка качества, визуальный контроль и подготовка к подаче

- [ ] **Шаг 1: Экспортировать слайды PPTX в PDF/PNG через PowerPoint/LibreOffice (при наличии) и визуально проверить отсутствие наползания текста**
- [ ] **Шаг 2: Проверить контрольный чек-лист ручной сверки перед подачей (автор перепроверяет текст ПП № 1912 и РКН № 140 на `publication.pravo.gov.ru` и текст статьи про Rose 30%)**
- [ ] **Шаг 3: Финальный прогон `python3 -m pytest tests/ -v -W error`, проверка `git status` на отсутствие временного мусора и финальный коммит**

```bash
python3 -m pytest tests/ -v -W error
git status --short
```
Ожидается: все тесты зелёные, PDF `<= 15` листов, PPTX/HTML `10` слайдов, ни одного временного файла в корне.
