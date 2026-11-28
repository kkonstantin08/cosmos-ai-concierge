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
        "p_value": round(p_val, 8),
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
    fallback_mode: str = "synthetic_blind_out_of_design",
) -> dict[str, Any]:
    """Прогоняет 4 модели на hold-out корпусе, считает Cohen's kappa, ДИ Уилсона и Макнемара."""
    if (annotator_a_path is None) != (annotator_b_path is None):
        raise ValueError("Both annotator_a_path and annotator_b_path must be provided together.")
    if not fallback_mode.strip():
        raise ValueError("fallback_mode must be a non-empty string")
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
            "mode": fallback_mode,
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
        "tfidf_logreg": _summarize_model("TF-IDF + LR + метаданные CRI", y_zone, y_em, vip_mask, pred_ml, [z == 3 for z in pred_ml]),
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
        "supported_aspects": list(ASPECTS),
        "annotation_protocol": annotation_protocol,
        "models": models,
        "comparisons": comparisons,
        "error_count_v2": len(error_analysis),
        "error_analysis": error_analysis,
    }


if __name__ == "__main__":
    print(json.dumps(evaluate_holdout_corpus(), ensure_ascii=False, indent=2))
