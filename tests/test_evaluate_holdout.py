"""Тесты модуля честной hold-out валидации (Cohen's kappa, ДИ Уилсона, Макнемар, бейзлайны)."""

from __future__ import annotations

import json
import math
from pathlib import Path
import re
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


def test_holdout_template_unlabeled_and_guide_anti_leakage() -> None:
    """Проверка слепого шаблона (50 кейсов, null-метки), квот и отсутствия утечек в гайде."""
    data_dir = ROOT_DIR / "mvp" / "data"
    template_path = data_dir / "holdout_template_unlabeled.json"
    guide_path = data_dir / "holdout_annotation_guide.md"
    quota_path = data_dir / "holdout_quota_metadata.json"

    assert template_path.exists()
    assert guide_path.exists()
    assert quota_path.exists()

    records = json.loads(template_path.read_text(encoding="utf-8"))
    assert isinstance(records, list)
    assert len(records) == 50

    expected_keys = {
        "id",
        "text",
        "phase",
        "repeat_count",
        "wait_minutes",
        "sla_minutes",
        "vip_prior",
        "expected_zone",
        "expected_aspect",
        "is_emergency",
    }
    expected_ids = [f"HO-{i:03d}" for i in range(1, 51)]
    seen_texts: set[str] = set()

    assert [r["id"] for r in records] == expected_ids
    for rec in records:
        assert set(rec.keys()) == expected_keys
        assert isinstance(rec["text"], str) and len(rec["text"].strip()) >= 10
        assert rec["text"] not in seen_texts
        seen_texts.add(rec["text"])
        assert rec["phase"] in {1, 2, 3, 4, 5}
        assert isinstance(rec["repeat_count"], int) and rec["repeat_count"] >= 0
        assert isinstance(rec["wait_minutes"], (int, float)) and rec["wait_minutes"] >= 0.0
        assert rec["sla_minutes"] == 15.0
        assert rec["vip_prior"] in {0.0, 1.0}
        assert rec["expected_zone"] is None
        assert rec["expected_aspect"] is None
        assert rec["is_emergency"] is None

    guide_text = guide_path.read_text(encoding="utf-8")
    assert re.search(r"\bcri(?:_v[12])?\b", guide_text, flags=re.IGNORECASE) is None
    for forbidden in ("0.40", "0,40", "0.70", "0,70"):
        assert forbidden not in guide_text

    quota_data = json.loads(quota_path.read_text(encoding="utf-8"))
    assert "items" in quota_data and "quotas" in quota_data
    quota_items = quota_data["items"]
    assert len(quota_items) == 50
    assert [item["id"] for item in quota_items] == expected_ids
    for item in quota_items:
        assert isinstance(item["planned_category"], str) and item["planned_category"].strip()


def test_synthetic_holdout_corpus_and_fallback_mode() -> None:
    """Проверка 75-кейсового hold-out корпуса и честного fallback_mode без выдуманной kappa."""
    ho_path = ROOT_DIR / "mvp" / "data" / "holdout_dialogues.json"
    dev_path = ROOT_DIR / "mvp" / "data" / "hotel_dialogues_100.json"
    assert ho_path.exists()

    records = json.loads(ho_path.read_text(encoding="utf-8"))
    assert len(records) == 75
    assert [r["id"] for r in records] == [f"HO-{i:03d}" for i in range(1, 76)]
    for rec in records:
        assert rec["expected_zone"] in {1, 2, 3}
        assert isinstance(rec["is_emergency"], bool)
        assert rec["expected_aspect"] in {
            "emergency_safety",
            "f_and_b_allergy",
            "hvac_comfort",
            "housekeeping",
            "checkin_access",
            "general_info",
        }

    res_default = evaluate_holdout_corpus(ho_path, dev_path)
    assert res_default["annotation_protocol"]["mode"] == "synthetic_blind_out_of_design"
    assert res_default["models"]["tfidf_logreg"]["model"] == "TF-IDF + LR + метаданные CRI"

    res = evaluate_holdout_corpus(ho_path, dev_path, fallback_mode="synthetic_blind_out_of_design")
    assert res["dataset_size"] == 75
    assert res["annotation_protocol"]["mode"] == "synthetic_blind_out_of_design"
    assert res["annotation_protocol"]["cohens_kappa_zone"] is None
    assert res["annotation_protocol"]["cohens_kappa_emergency"] is None
    assert res["error_count_v2"] > 0

    with pytest.raises(ValueError):
        evaluate_holdout_corpus(ho_path, dev_path, annotator_a_path=ho_path)
