"""Тесты для Task 4 / Task 6: прогон бенчмарков (`mvp/run_benchmarks.py`) и генерация графиков 300 dpi (`mvp/generate_charts.py`)."""

from __future__ import annotations

import json
import math
from pathlib import Path
from typing import Any

from matplotlib.container import ErrorbarContainer
import matplotlib.pyplot as plt
from PIL import Image
import pytest

from mvp.generate_charts import EXPECTED_FIGURE_FILENAMES, generate_all_figures
from mvp.run_benchmarks import run_all_benchmarks


def _assert_no_nan_or_inf(obj: Any, path: str = "root") -> None:
    """Рекурсивно проверяет отсутствие NaN и Inf во всех числовых значениях структуры."""
    if isinstance(obj, dict):
        for key, value in obj.items():
            _assert_no_nan_or_inf(value, f"{path}.{key}")
    elif isinstance(obj, (list, tuple)):
        for idx, value in enumerate(obj):
            _assert_no_nan_or_inf(value, f"{path}[{idx}]")
    elif isinstance(obj, float):
        assert math.isfinite(obj), f"Обнаружено невалидное число {obj!r} в {path}"


def test_run_all_benchmarks_generates_valid_metrics_json(tmp_path: Path) -> None:
    """Проверяет полный прогон всех 6 секций бенчмарка, отсутствие NaN/Inf и точные инварианты."""
    metrics_path = tmp_path / "metrics.json"
    summary = run_all_benchmarks(output_path=metrics_path)

    assert metrics_path.exists()
    raw_text = metrics_path.read_text(encoding="utf-8")
    loaded = json.loads(raw_text)
    json.dumps(loaded, ensure_ascii=False, allow_nan=False)
    _assert_no_nan_or_inf(loaded)
    assert loaded == summary

    expected_sections = {
        "cjm_benchmark",
        "holdout_benchmark",
        "guardrails_privacy_benchmark",
        "pms_hub_benchmark",
        "edge_cv_benchmark",
        "finance",
    }
    assert expected_sections.issubset(set(loaded.keys()))

    # 1. CJM Functional Regression Benchmark (100 диалогов)
    cjm = loaded["cjm_benchmark"]
    assert cjm["benchmark_role"] == "functional_regression_test_of_rules"
    assert isinstance(cjm["latency_scope"], str) and "llm" in cjm["latency_scope"].lower()
    assert cjm["dataset_size"] == 100
    assert cjm["emergency_count"] == 20
    assert sum(cjm["phase_distribution"].values()) == 100
    assert sum(cjm["zone_distribution"].values()) == 100
    assert 0.0 < cjm["zone_accuracy_v1"] < cjm["zone_accuracy_v2"]
    assert cjm["zone_accuracy_v2"] >= 0.90
    assert cjm["zone_accuracy_v1_pct"] == pytest.approx(cjm["zone_accuracy_v1"] * 100.0)
    assert cjm["zone_accuracy_v2_pct"] == pytest.approx(cjm["zone_accuracy_v2"] * 100.0)
    assert cjm["emergency_recall_v1"] == pytest.approx(0.0)
    assert cjm["emergency_recall_v2"] == pytest.approx(1.0)
    assert cjm["emergency_recall_v2_pct"] == pytest.approx(100.0)
    assert cjm["aspect_accuracy"] >= 0.99
    assert cjm["vip_neutral_total"] == 12
    assert cjm["vip_false_escalations_v1"] > 0
    assert cjm["vip_false_escalations_v2"] == 0
    assert cjm["latency_ms"]["p50"] > 0.0
    assert cjm["latency_ms"]["p95"] >= cjm["latency_ms"]["p50"]
    assert cjm["latency_ms"]["p99"] >= cjm["latency_ms"]["p95"]
    assert cjm["latency_ms"]["mean"] > 0.0

    # 2. Honest Blind Hold-Out Benchmark (N = 75)
    ho = loaded["holdout_benchmark"]
    assert ho["dataset_size"] == 75
    assert ho["frozen_tag"] == "cri-v2-frozen"
    assert ho["annotation_protocol"]["mode"] == "synthetic_blind_out_of_design"
    assert ho["annotation_protocol"]["cohens_kappa_zone"] is None
    assert ho["annotation_protocol"]["cohens_kappa_emergency"] is None
    assert set(ho["models"].keys()) == {"cri_v1", "keyword_sentiment", "tfidf_logreg", "cri_v2_frozen"}
    assert ho["models"]["tfidf_logreg"]["zone_accuracy_pct"] > ho["models"]["cri_v2_frozen"]["zone_accuracy_pct"]
    assert ho["models"]["cri_v2_frozen"]["vip_false_escalations"] == 0
    assert ho["models"]["cri_v2_frozen"]["confusion_matrix"][0] == [24, 0, 0]
    assert ho["models"]["keyword_sentiment"]["confusion_matrix"][0][2] == 7
    assert set(ho["comparisons"].keys()) == {
        "mcnemar_vs_keyword_sentiment",
        "mcnemar_vs_cri_v1",
        "mcnemar_vs_tfidf_logreg",
    }
    assert ho["comparisons"]["mcnemar_vs_tfidf_logreg"]["significant_005"] is True
    assert ho["comparisons"]["mcnemar_vs_keyword_sentiment"]["significant_005"] is False

    # 3. Guardrails & Privacy Benchmark (>= 12 кейсов)
    gp = loaded["guardrails_privacy_benchmark"]
    assert gp["total_cases"] >= 12
    assert gp["passed_cases"] == gp["total_cases"]
    assert gp["price_overrides_blocked"] >= 1
    assert gp["stoplist_blocked"] >= 1
    assert gp["allergen_conflicts_blocked"] >= 3
    assert gp["hvac_bounds_rejected"] >= 1
    assert gp["pii_masked_rate"] == pytest.approx(1.0)
    assert gp["medsi_sanitized_cases"] >= 1
    assert gp["session_flush_verified"] is True
    assert gp["latency_ms"]["p50"] > 0.0
    assert gp["latency_ms"]["p95"] >= gp["latency_ms"]["p50"]

    # 4. PMS Hub Benchmark (ASGI + TemporaryDirectory)
    pms = loaded["pms_hub_benchmark"]
    t1 = pms["odata_1c_outage_test"]
    assert t1["initial_http_status"] == 202
    assert t1["repeat_clicks"] == 3
    assert t1["outbox_processed"] == 1
    assert t1["folio_charges"] == 1
    assert t1["duplicate_charges"] == 0

    t2 = pms["opera_fias_ack_drop_test"]
    assert t2["initial_http_status"] == 202
    assert t2["deduplicated_via_pi_count"] == 1
    assert t2["fias_pi_check_count"] >= 1
    assert t2["fias_ps_sent_count"] == 1
    assert t2["folio_charges"] == 1
    assert t2["duplicate_charges"] == 0

    t3 = pms["pre_checkout_barrier_test"]
    assert t3["blocked_status_code"] == 409
    assert t3["final_status_code"] == 200
    assert t3["checked_out"] is True

    snap = pms["live_demo_snapshot"]
    assert len(snap["messages"]) == 3
    msg1, msg2, msg3 = snap["messages"]
    assert msg1["zone_v2"] == 1
    assert msg2["zone_v2"] == 2
    assert msg2["medsi_redirect_required"] is True
    assert "[MEDICAL_CONTEXT_REDACTED]" in msg2["redacted_text"]
    assert "[GUEST_NAME_1]" in msg2["redacted_text"]
    assert "[PASSPORT_1]" in msg2["redacted_text"]
    assert msg3["zone_v2"] == 3
    assert msg3["cri_v1"] < 0.40
    assert msg3["cri_v2"] >= 0.85

    rec = snap["order_recovery"]
    assert rec["initial_http_status"] == 202
    assert rec["barrier_http_status"] == 409
    assert rec["outbox_process_posted"] == 1
    assert rec["checkout_http_status"] == 200
    assert rec["folio_charges"] == 1
    assert rec["duplicate_charges"] == 0

    # 5. Edge CV Benchmark (Zero-Biometric RAM-only)
    cv = loaded["edge_cv_benchmark"]
    assert cv["frames_processed"] == 30
    assert cv["disk_bytes_written"] == 0
    assert cv["biometric_vectors_stored"] == 0
    assert cv["reid_tracking_enabled"] is False
    assert 0.0 < cv["avg_frame_lifetime_ms"] <= cv["max_frame_lifetime_ms"] < 66.0
    assert cv["avg_queue_length"] == pytest.approx(4.8)
    assert cv["estimated_wait_minutes"] == pytest.approx(2.4)
    assert cv["accuracy_0_to_15_pct"] == pytest.approx(100.0)

    # 6. Finance (USALI 12th + Task 3 Recalibrated Chain + 36-мес. DCF)
    fin = loaded["finance"]
    assert set(fin["scenarios"].keys()) == {"s1", "s2", "s3"}
    assert fin["drivers"]["reputation_anderson"]["delta_gri_pp"] == pytest.approx(0.74025)
    assert fin["drivers"]["labor_and_turnover"]["fte_saved"] == pytest.approx(66.555678, abs=1e-4)
    assert fin["drivers"]["overlap_haircut_rate"] == pytest.approx(0.15)
    assert fin["hvac_model"]["payback_years"] == pytest.approx(4.476955, abs=1e-4)
    assert fin["scenarios"]["s1"]["capex_mln"] == pytest.approx(141.80)
    assert fin["scenarios"]["s2"]["payback_calendar_months"] > 24.0
    assert fin["scenarios"]["s3"]["partner_ecosystem_gmv_mln"] == pytest.approx(1120.0)
    assert set(fin["scenarios"]["s2"]["assumption_band"].keys()) == {"pessimistic", "base", "optimistic"}
    sens = fin["sensitivity"]
    assert "p_detect" in sens and "ota_conversion" in sens and "k_ancillary" in sens and "commercial_stress" in sens
    assert sens["p_detect"]["s2"]["0.25"]["npv_3y_mln"] == pytest.approx(9.75, abs=0.2)
    assert sens["commercial_stress"]["ota_012_anc_050_zero_gri"]["s1"]["npv_3y_mln"] == pytest.approx(10.6, abs=0.2)
    assert "base_zero_labor" in fin["breakeven_delta_gri"]["stress_cases"]


def test_generate_all_figures_creates_high_res_300_dpi_pngs(tmp_path: Path) -> None:
    """Проверяет генерацию всех 5 PNG-рисунков с разрешением 300 dpi, размером > 20 KB и шириной >= 1500 px."""
    metrics_path = tmp_path / "metrics.json"
    figs_dir = tmp_path / "figs"

    run_all_benchmarks(output_path=metrics_path)
    generated = generate_all_figures(metrics_path=metrics_path, out_dir=figs_dir)

    assert len(generated) == 5
    expected_names = [
        "fig1_hitl_ablation.png",
        "fig2_c4_architecture.png",
        "fig3_zero_biometric_cv.png",
        "fig4_financial_dynamics.png",
        "fig5_mvp_dashboard.png",
    ]
    assert list(EXPECTED_FIGURE_FILENAMES) == expected_names
    assert [p.name for p in generated] == expected_names

    for fig_path in generated:
        assert fig_path.exists(), f"Не найден рисунок {fig_path}"
        assert fig_path.stat().st_size > 20_000, f"Файл {fig_path.name} слишком мал"

        with Image.open(fig_path) as img:
            assert img.format == "PNG"
            assert img.width >= 1500, f"Ширина {fig_path.name} меньше 1500 px: {img.width}"
            assert img.height >= 900, f"Высота {fig_path.name} меньше 900 px: {img.height}"
            dpi = img.info.get("dpi")
            assert dpi is not None, f"Отсутствуют метаданные DPI в {fig_path.name}"
            assert dpi[0] == pytest.approx(300.0, abs=1.0)
            assert dpi[1] == pytest.approx(300.0, abs=1.0)
            extrema = img.convert("RGB").getextrema()
            assert any(lo < hi for lo, hi in extrema), f"Рисунок {fig_path.name} пустой"


def test_generate_all_figures_reflects_mutated_metrics_json(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Проверяет, что все надписи на 5 рисунках динамически подставляются из JSON, а не захардкожены."""
    metrics_path = tmp_path / "metrics.json"
    figs_dir = tmp_path / "figs_mutated"
    summary = run_all_benchmarks(output_path=metrics_path)

    mutated = json.loads(json.dumps(summary, ensure_ascii=False))
    mutated["cjm_benchmark"]["dataset_size"] = 200
    mutated["cjm_benchmark"]["zone_correct_v2"] = 197
    mutated["cjm_benchmark"]["aspect_accuracy_pct"] = 98.0
    mutated["cjm_benchmark"]["zone_distribution"] = {"1": 90, "2": 60, "3": 50}

    mutated["holdout_benchmark"]["dataset_size"] = 150
    mutated["holdout_benchmark"]["models"]["cri_v2_frozen"]["zone_accuracy_pct"] = 48.5
    mutated["holdout_benchmark"]["models"]["cri_v2_frozen"]["zone_accuracy_wilson_95"] = [40.6, 56.5]
    mutated["holdout_benchmark"]["models"]["cri_v2_frozen"]["emergency_recall_pct"] = 35.3
    mutated["holdout_benchmark"]["models"]["cri_v2_frozen"]["emergency_recall_wilson_95"] = [17.3, 58.7]
    mutated["holdout_benchmark"]["models"]["tfidf_logreg"]["zone_accuracy_pct"] = 79.2
    mutated["holdout_benchmark"]["models"]["tfidf_logreg"]["zone_accuracy_wilson_95"] = [72.0, 85.0]
    mutated["holdout_benchmark"]["comparisons"]["mcnemar_vs_tfidf_logreg"]["discordant_a_only"] = 3
    mutated["holdout_benchmark"]["comparisons"]["mcnemar_vs_tfidf_logreg"]["discordant_b_only"] = 31

    mutated["finance"]["parameters"]["dcf_horizon_months"] = 48
    mutated["finance"]["gpu_tokenomics"]["cache_hit_rate"] = 0.75
    mutated["finance"]["gpu_tokenomics"]["gpu_count"] = 16
    mutated["finance"]["cosmos_2025"]["hotels"] = 55
    mutated["finance"]["cosmos_2025"]["rooms"] = 14_500
    mutated["finance"]["hvac_model"]["eligible_rooms"] = 7_200
    mutated["finance"]["hvac_model"]["payback_years"] = 5.12
    mutated["finance"]["kiosk_capex"]["kiosks_count"] = 110
    mutated["finance"]["drivers"]["reputation_anderson"]["delta_gri_pp"] = 0.91
    mutated["finance"]["drivers"]["labor_and_turnover"]["fte_saved"] = 71.4
    mutated["finance"]["drivers"]["overlap_haircut_rate"] = 0.20
    mutated["finance"]["scenarios"]["s2"]["ebitda_breakdown_mln"]["overlap_haircut"] = -51.2
    mutated["finance"]["scenarios"]["s2"]["npv_3y_mln"] = 88.8
    mutated["finance"]["scenarios"]["s3"]["npv_3y_mln"] = 144.4

    mutated["edge_cv_benchmark"]["total_calibration_frames"] = 21
    mutated["edge_cv_benchmark"]["reid_tracking_enabled"] = True

    mutated_path = tmp_path / "metrics_mutated.json"
    mutated_path.write_text(json.dumps(mutated, ensure_ascii=False, allow_nan=False), encoding="utf-8")

    captured_texts: dict[str, str] = {}
    captured_errorbars: dict[str, int] = {}
    orig_savefig = plt.Figure.savefig

    def _capturing_savefig(self: plt.Figure, fname: Any, *args: Any, **kwargs: Any) -> Any:
        chunks = [t.get_text() for t in self.texts]
        eb_count = 0
        for ax in self.axes:
            chunks.append(ax.get_title())
            chunks.extend(lbl.get_text() for lbl in ax.get_yticklabels())
            chunks.extend(t.get_text() for t in ax.texts)
            leg = ax.get_legend()
            if leg is not None:
                chunks.extend(t.get_text() for t in leg.get_texts())
            eb_count += sum(1 for c in ax.containers if isinstance(c, ErrorbarContainer))
        fig_name = Path(fname).name
        captured_texts[fig_name] = "\n".join(chunks)
        captured_errorbars[fig_name] = eb_count
        return orig_savefig(self, fname, *args, **kwargs)

    monkeypatch.setattr(plt.Figure, "savefig", _capturing_savefig)
    generate_all_figures(metrics_path=mutated_path, out_dir=figs_dir)

    fig1_txt = captured_texts["fig1_hitl_ablation.png"]
    assert "90/200" in fig1_txt
    assert "98%" in fig1_txt
    assert "функциональный тест правил" in fig1_txt.lower()
    assert "150" in fig1_txt
    assert "48,5" in fig1_txt
    assert "79,2" in fig1_txt
    assert "b=3, c=31" in fig1_txt
    assert captured_errorbars["fig1_hitl_ablation.png"] >= 2
    assert "73 FTE" not in fig1_txt
    assert "независим" not in fig1_txt.casefold()
    assert "метадан" in fig1_txt.casefold()

    fig2_txt = captured_texts["fig2_c4_architecture.png"]
    assert "75%" in fig2_txt
    assert "16× L40S" in fig2_txt
    assert "55" in fig2_txt
    assert "14 500" in fig2_txt
    assert "7 200" in fig2_txt
    assert "110 шт." in fig2_txt
    assert "PI Read-before-Retry" in fig2_txt
    assert "PR Read-before-Retry" not in fig2_txt
    assert "48,5" in fig2_txt
    assert "GigaChat 3.1 Lightning" in fig2_txt
    assert "LightGCN" not in fig2_txt

    fig3_txt = captured_texts["fig3_zero_biometric_cv.png"]
    assert "0–20" in fig3_txt
    assert "включен" in fig3_txt
    assert "выключен" not in fig3_txt
    assert "572-ФЗ" in fig3_txt
    assert "не подпадает под 572-ФЗ" not in fig3_txt
    assert "Вне сферы 572-ФЗ" not in fig3_txt
    assert "синтет" in fig3_txt.casefold()
    assert "без YOLO" in fig3_txt

    fig4_txt = captured_texts["fig4_financial_dynamics.png"]
    assert "48 мес." in fig4_txt
    assert "+0,91" in fig4_txt
    assert "71,4" in fig4_txt
    assert "-20%" in fig4_txt
    assert "-51,2" in fig4_txt
    assert "5,12" in fig4_txt
    assert "88,8" in fig4_txt
    assert "144,4" in fig4_txt

    fig5_txt = captured_texts["fig5_mvp_dashboard.png"]
    assert "200 д." in fig5_txt
    assert "197/200 точно" in fig5_txt
    assert "NPV 48 мес." in fig5_txt
    assert "блокировка подмен цены:" in fig5_txt
    assert "запрос PI (" in fig5_txt
    assert "48,5" in fig5_txt
    assert "recall 35,3% [17,3; 58,7]%" in fig5_txt
    assert "88,8" in fig5_txt
    assert "144,4" in fig5_txt
    assert "синтет" in fig5_txt.casefold()
    assert "имитац" in fig5_txt.casefold()
