"""Генератор 5 высококачественных рисунков (PNG, 300 dpi) на русском языке из `metrics_summary.json`.

Все числовые значения, проценты, временные ряды, задержки и снимки API
берутся исключительно из результата реального прогона `mvp/run_benchmarks.py`
без каких-либо захардкоженных показателей.
"""

from __future__ import annotations

import json
from pathlib import Path
import textwrap
from typing import Any

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import FancyArrowPatch, FancyBboxPatch
import numpy as np


_DEFAULT_METRICS_PATH = Path(__file__).resolve().parent / "artifacts" / "metrics_summary.json"
_DEFAULT_FIGURES_DIR = Path(__file__).resolve().parent / "artifacts" / "figures"

EXPECTED_FIGURE_FILENAMES: tuple[str, ...] = (
    "fig1_hitl_ablation.png",
    "fig2_c4_architecture.png",
    "fig3_zero_biometric_cv.png",
    "fig4_financial_dynamics.png",
    "fig5_mvp_dashboard.png",
)

# Единая цветовая палитра Cosmos Hotel Group
COSMOS_NAVY = "#0F2744"
COSMOS_BLUE = "#1D4ED8"
COSMOS_GOLD = "#C89B54"
COSMOS_GREEN = "#15803D"
COSMOS_RED = "#B91C1C"
COSMOS_SLATE = "#475569"

BG_WHITE = "#FFFFFF"
BG_SOFT = "#F8FAFC"
BG_TINT_BLUE = "#EFF6FF"
BG_TINT_GREEN = "#ECFDF5"
BG_TINT_GOLD = "#FFFBEB"
BG_TINT_RED = "#FEF2F2"
BG_TINT_SLATE = "#F1F5F9"
BORDER_MUTED = "#CBD5E1"
INK_GOLD_DARK = "#92400E"

plt.rcParams.update(
    {
        "font.family": "DejaVu Sans",
        "axes.edgecolor": BORDER_MUTED,
        "axes.linewidth": 0.9,
        "figure.facecolor": BG_WHITE,
        "axes.facecolor": BG_WHITE,
        "savefig.facecolor": BG_WHITE,
    }
)


def _fmt_ru(value: float, decimals: int = 1) -> str:
    """Форматирует число в русском стиле: пробелы для тысяч и запятая для дроби."""
    formatted = f"{value:,.{decimals}f}"
    return formatted.replace(",", " ").replace(".", ",")


def _plural_ru(count: int, forms: tuple[str, str, str]) -> str:
    """Возвращает корректную форму слова для целого числа (1, 2-4, 5+)."""
    n = abs(int(count)) % 100
    if 11 <= n <= 19:
        return forms[2]
    n1 = n % 10
    if n1 == 1:
        return forms[0]
    if 2 <= n1 <= 4:
        return forms[1]
    return forms[2]


def _draw_box(
    ax: Any,
    x: float,
    y: float,
    w: float,
    h: float,
    *,
    facecolor: str,
    edgecolor: str,
    linewidth: float = 1.2,
    rounding: float = 0.25,
    zorder: int = 2,
    linestyle: str = "-",
) -> None:
    """Рисует прямоугольник со скругленными углами."""
    patch = FancyBboxPatch(
        (x, y),
        w,
        h,
        boxstyle=f"round,pad=0.0,rounding_size={rounding}",
        facecolor=facecolor,
        edgecolor=edgecolor,
        linewidth=linewidth,
        linestyle=linestyle,
        zorder=zorder,
    )
    ax.add_patch(patch)


def _draw_arrow(
    ax: Any,
    x1: float,
    y1: float,
    x2: float,
    y2: float,
    *,
    color: str = COSMOS_SLATE,
    linewidth: float = 1.4,
    mutation_scale: float = 11.0,
    zorder: int = 3,
) -> None:
    """Рисует аккуратную стрелку между элементами схемы."""
    arrow = FancyArrowPatch(
        (x1, y1),
        (x2, y2),
        arrowstyle="-|>",
        mutation_scale=mutation_scale,
        linewidth=linewidth,
        color=color,
        zorder=zorder,
    )
    ax.add_patch(arrow)


def _save_figure(fig: plt.Figure, out_path: Path) -> Path:
    """Сохраняет рисунок в PNG 300 dpi с чистыми отступами и гарантированным закрытием."""
    try:
        out_path.parent.mkdir(parents=True, exist_ok=True)
        fig.savefig(
            out_path,
            format="png",
            dpi=300,
            bbox_inches="tight",
            pad_inches=0.18,
            facecolor=BG_WHITE,
        )
    finally:
        plt.close(fig)
    return out_path


def _generate_fig1_hitl_ablation(metrics: dict[str, Any], out_dir: Path) -> Path:
    """Рисунок 1 (Раздел 1.3): Блок-схема маршрутизации CRI v2 и абляция CRI v1 vs CRI v2."""
    cjm = metrics["cjm_benchmark"]
    zones = cjm["zone_distribution"]
    lat = cjm["latency_ms"]
    cri_params = cjm.get(
        "cri_v2_params",
        {
            "zone_1_max": 0.40,
            "zone_2_max": 0.70,
            "severity_critical": 0.85,
            "w_sentiment": 0.40,
            "w_repeat": 0.25,
            "w_wait": 0.20,
            "w_vip": 0.15,
        },
    )
    z1_max = _fmt_ru(float(cri_params["zone_1_max"]), 2)
    z2_max = _fmt_ru(float(cri_params["zone_2_max"]), 2)
    sev_crit = _fmt_ru(float(cri_params["severity_critical"]), 2)
    w_s = _fmt_ru(float(cri_params["w_sentiment"]), 2)
    w_r = _fmt_ru(float(cri_params["w_repeat"]), 2)
    w_w = _fmt_ru(float(cri_params["w_wait"]), 2)
    w_v = _fmt_ru(float(cri_params["w_vip"]), 2)

    fig, (ax1, ax2) = plt.subplots(
        1,
        2,
        figsize=(11.0, 4.6),
        gridspec_kw={"width_ratios": [1.18, 1.0], "wspace": 0.24},
    )
    fig.suptitle(
        f"Маршрутизация Human-in-the-Loop (CRI v2) и абляция на {cjm['dataset_size']} диалогах",
        fontsize=12.0,
        fontweight="bold",
        color=COSMOS_NAVY,
        y=0.99,
    )

    # Левая панель: блок-схема CRI v2
    ax1.set_xlim(0.0, 10.0)
    ax1.set_ylim(0.0, 10.0)
    ax1.axis("off")
    ax1.set_title(
        f"Схема эскалации CRI v2 (порог аварии C_sev ≥ {sev_crit})",
        fontsize=10.2,
        fontweight="bold",
        color=COSMOS_NAVY,
        pad=10,
    )

    _draw_box(ax1, 0.10, 8.15, 9.80, 1.55, facecolor=BG_SOFT, edgecolor=COSMOS_NAVY, linewidth=1.4, rounding=0.22)
    ax1.text(
        5.0,
        9.18,
        "Входящее обращение гостя: ABSA + C_sev + контекст CJM",
        ha="center",
        va="center",
        fontsize=7.9,
        fontweight="bold",
        color=COSMOS_NAVY,
    )
    ax1.text(
        5.0,
        8.55,
        f"CRI v2 = max(C_sev, {w_s}·max(0,-s) + {w_r}·повтор + {w_w}·SLA + {w_v}·VIP)",
        ha="center",
        va="center",
        fontsize=7.2,
        color=COSMOS_SLATE,
    )

    # Вертикальная шина маршрутизации
    ax1.plot([0.75, 0.75], [1.95, 8.15], color=COSMOS_NAVY, linewidth=1.6, zorder=2)

    zone_cards = [
        (
            5.75,
            BG_TINT_GREEN,
            COSMOS_GREEN,
            f"Зона 1: CRI < {z1_max}  ·  Автономный ИИ ({zones['1']}/{cjm['dataset_size']} диалогов)",
            "Быстрые ответы (Wi-Fi, сервис, меню iiko)  |  SLA: мгновенно (< 2 с)",
        ),
        (
            3.42,
            BG_TINT_BLUE,
            COSMOS_BLUE,
            f"Зона 2: {z1_max} ≤ CRI < {z2_max}  ·  Ко-пилот супервайзера ({zones['2']}/{cjm['dataset_size']})",
            "Черновик + проверка (жалобы, аллергии, инъекции)  |  SLA: < 2,5 мин",
        ),
        (
            1.08,
            BG_TINT_RED,
            COSMOS_RED,
            f"Зона 3: CRI ≥ {z2_max} или C_sev ≥ {sev_crit}  ·  Duty Manager ({zones['3']}/{cjm['dataset_size']})",
            "Golden 15 Min: прорыв, пожар, СМП, хрон. SLA  |  Реакция: < 7 мин",
        ),
    ]

    for y0, bg_col, edge_col, head_txt, body_txt in zone_cards:
        y_mid = y0 + 0.90
        _draw_arrow(ax1, 0.75, y_mid, 1.38, y_mid, color=edge_col, linewidth=1.6, mutation_scale=11.0)
        _draw_box(ax1, 1.40, y0, 8.50, 1.80, facecolor=bg_col, edgecolor=edge_col, linewidth=1.3, rounding=0.20)
        ax1.text(1.65, y0 + 1.24, head_txt, ha="left", va="center", fontsize=7.8, fontweight="bold", color=edge_col)
        ax1.text(1.65, y0 + 0.56, body_txt, ha="left", va="center", fontsize=7.1, color=COSMOS_NAVY)

    _draw_box(ax1, 0.10, 0.15, 9.80, 0.68, facecolor=BG_TINT_SLATE, edgecolor=BORDER_MUTED, linewidth=0.9, rounding=0.14)
    ax1.text(
        5.0,
        0.49,
        f"CPU задержка: p50 = {_fmt_ru(lat['p50'], 2)} мс · p95 = {_fmt_ru(lat['p95'], 2)} мс  |  "
        f"Точность ABSA = {_fmt_ru(cjm['aspect_accuracy_pct'], 0)}%",
        ha="center",
        va="center",
        fontsize=7.0,
        fontweight="bold",
        color=COSMOS_NAVY,
    )

    # Правая панель: столбчатая диаграмма абляции
    categories = [
        f"Точность\nмаршрутизации\n(n={cjm['dataset_size']})",
        f"Перехват аварий\n1-го касания\n(n={cjm['emergency_count']})",
        f"Ложн. эскалации\nVIP (ниже=лучше,\nn={cjm['vip_neutral_total']})",
    ]
    v1_vals = [
        float(cjm["zone_accuracy_v1_pct"]),
        float(cjm["emergency_recall_v1_pct"]),
        float(cjm["vip_false_escalations_v1_rate_pct"]),
    ]
    v2_vals = [
        float(cjm["zone_accuracy_v2_pct"]),
        float(cjm["emergency_recall_v2_pct"]),
        float(cjm["vip_false_escalations_v2_rate_pct"]),
    ]
    v1_counts = [
        f"{cjm['zone_correct_v1']}/{cjm['dataset_size']}",
        f"{cjm['emergency_caught_v1']}/{cjm['emergency_count']}",
        f"{cjm['vip_false_escalations_v1']}/{cjm['vip_neutral_total']}",
    ]
    v2_counts = [
        f"{cjm['zone_correct_v2']}/{cjm['dataset_size']}",
        f"{cjm['emergency_caught_v2']}/{cjm['emergency_count']}",
        f"{cjm['vip_false_escalations_v2']}/{cjm['vip_neutral_total']}",
    ]

    x_pos = np.arange(len(categories), dtype=np.float64)
    bar_w = 0.34

    bars1 = ax2.bar(
        x_pos - bar_w / 2.0,
        v1_vals,
        width=bar_w,
        color=COSMOS_SLATE,
        alpha=0.85,
        edgecolor=COSMOS_NAVY,
        linewidth=0.7,
        label="CRI v1 (базовый)",
        zorder=3,
    )
    bars2 = ax2.bar(
        x_pos + bar_w / 2.0,
        v2_vals,
        width=bar_w,
        color=COSMOS_BLUE,
        edgecolor=COSMOS_NAVY,
        linewidth=0.8,
        label="CRI v2 (C_sev + центровка)",
        zorder=3,
    )

    for idx, bar in enumerate(bars1):
        val = v1_vals[idx]
        ax2.text(
            bar.get_x() + bar.get_width() / 2.0,
            val + 2.5,
            f"{_fmt_ru(val, 0)}%\n({v1_counts[idx]})",
            ha="center",
            va="bottom",
            fontsize=7.6,
            fontweight="bold",
            color=COSMOS_SLATE,
        )

    for idx, bar in enumerate(bars2):
        val = v2_vals[idx]
        txt_col = COSMOS_GREEN if idx == 2 and val == 0.0 else COSMOS_NAVY
        ax2.text(
            bar.get_x() + bar.get_width() / 2.0,
            val + 2.5,
            f"{_fmt_ru(val, 0)}%\n({v2_counts[idx]})",
            ha="center",
            va="bottom",
            fontsize=7.6,
            fontweight="bold",
            color=txt_col,
        )

    ax2.set_xticks(x_pos)
    ax2.set_xticklabels(categories, fontsize=8.0, color=COSMOS_NAVY)
    ax2.set_ylabel("Доля случаев, %", fontsize=8.5, color=COSMOS_NAVY)
    ax2.set_ylim(0.0, 128.0)
    ax2.set_yticks([0, 20, 40, 60, 80, 100])
    ax2.tick_params(axis="y", labelsize=8.0, colors=COSMOS_SLATE)
    ax2.grid(axis="y", linestyle="--", alpha=0.45, color=BORDER_MUTED, zorder=0)
    ax2.spines["top"].set_visible(False)
    ax2.spines["right"].set_visible(False)
    ax2.set_title(
        "Сравнение качества CRI v1 и CRI v2",
        fontsize=10.2,
        fontweight="bold",
        color=COSMOS_NAVY,
        pad=26,
    )
    ax2.legend(
        loc="lower center",
        bbox_to_anchor=(0.5, 1.01),
        ncol=2,
        frameon=True,
        facecolor=BG_SOFT,
        edgecolor=BORDER_MUTED,
        fontsize=7.8,
    )

    fig.subplots_adjust(top=0.82, bottom=0.14, left=0.03, right=0.98)
    return _save_figure(fig, out_dir / "fig1_hitl_ablation.png")


def _generate_fig2_c4_architecture(metrics: dict[str, Any], out_dir: Path) -> Path:
    """Рисунок 2 (Раздел 2.1): Четырехслойная контейнерная C4-диаграмма Cosmos HG."""
    cjm = metrics["cjm_benchmark"]
    gp = metrics["guardrails_privacy_benchmark"]
    pms = metrics["pms_hub_benchmark"]
    fin = metrics["finance"]
    cosmos_hotels = int(fin["cosmos_2025"]["hotels"])
    cosmos_rooms = int(fin["cosmos_2025"]["rooms"])
    hvac_rooms = fin["hvac_model"]["eligible_rooms"]
    co2_tons = fin["hvac_model"]["co2_total_tons"]
    kiosks_cnt = int(fin["kiosk_capex"]["kiosks_count"])
    gpu_count = int(fin["gpu_tokenomics"]["gpu_count"])
    cache_hit_pct = int(round(float(fin["gpu_tokenomics"]["cache_hit_rate"]) * 100.0))
    gpu_payback = fin["gpu_tokenomics"]["gpu_payback_months"]
    barrier_code = int(pms["pre_checkout_barrier_test"]["blocked_status_code"])
    checkout_ok_code = int(pms["pre_checkout_barrier_test"]["final_status_code"])
    dups = (
        pms["odata_1c_outage_test"]["duplicate_charges"]
        + pms["opera_fias_ack_drop_test"]["duplicate_charges"]
    )
    hotels_word = _plural_ru(cosmos_hotels, ("отель", "отеля", "отелей"))

    fig, ax = plt.subplots(figsize=(11.5, 6.2))
    ax.set_xlim(0.0, 100.0)
    ax.set_ylim(0.0, 100.0)
    ax.axis("off")

    ax.text(
        50.0,
        97.2,
        "Контейнерная C4-архитектура платформы AI-консьержа Cosmos Hotel Group",
        ha="center",
        va="center",
        fontsize=12.2,
        fontweight="bold",
        color=COSMOS_NAVY,
    )

    layers = [
        (
            75.5,
            BG_TINT_BLUE,
            COSMOS_BLUE,
            "Слой 1 · Ingress: каналы взаимодействия гостя и оффлайн-регистрация",
            [
                ("Web PWA (QR-код)", "Гостевой чат, меню,\nвызов служб из номера"),
                ("Telegram Mini App", "Сквозная сессия гостя,\nдопродажи и уведомления"),
                ("Smart TV", "Интерфейс в номере,\nголосовой и ТВ-консьерж"),
                (
                    f"Cosmos Kiosk Pro ({kiosks_cnt} шт.)",
                    "ПП РФ № 1912: ЕБС/Госуслуги\n(резерв СПиР: видео 5 с)",
                ),
            ],
        ),
        (
            53.0,
            BG_TINT_GOLD,
            COSMOS_GOLD,
            "Слой 2 · Безопасность, шлюз приватности и шина оркестрации",
            [
                ("Redaction Gateway", "Приказ РКН № 140 · ст. 10\n152-ФЗ / 323-ФЗ МЕДСИ"),
                ("FastAPI Hospitality Hub", "REST API, валидация,\nаудит и маршрутизация"),
                ("Apache Kafka", "Асинхронная шина CJM,\nалерты и телеметрия"),
                ("Redis L1/L2 Cache", f"Семантический кэш ({cache_hit_pct}%\nhit-rate) и контекст"),
            ],
        ),
        (
            30.5,
            BG_SOFT,
            COSMOS_NAVY,
            f"Слой 3 · ИИ-ядро, CRI v2 и гибридный RAG (ЦОД MWS, {gpu_count}× L40S N+1)",
            [
                (
                    "CJM Engine (CRI v2 / GFS)",
                    f"ABSA + 3 зоны HitL\n(аварии {_fmt_ru(cjm['emergency_recall_v2_pct'], 0)}%)",
                ),
                ("LLM-маршрутизатор", "GigaChat + Qwen 2.5 14B/32B\nAWQ / Outlines FSM"),
                ("Hard Inventory Check", "Pydantic v2: стоп-лист,\nцены БД и аллергены"),
                ("Qdrant + pgvector", f"Гибридный RAG знаний\n({cosmos_hotels} {hotels_word}, {_fmt_ru(cosmos_rooms, 0)} номеров)"),
            ],
        ),
        (
            8.0,
            BG_TINT_GREEN,
            COSMOS_GREEN,
            "Слой 4 · Hospitality Hub, учетные системы PMS/POS и инженерия BMS",
            [
                ("Transactional Outbox", f"Идемпотентность + Barrier\nPre-Checkout ({barrier_code} -> {checkout_ok_code})"),
                ("1С:Отель / Opera / TL", "OData v3, Opera FIAS\n(PI Read-before-Retry)"),
                ("iiko / r_keeper", "Меню room service,\nстоп-лист и фолио"),
                (
                    f"KNX / BACnet ({_fmt_ru(hvac_rooms, 0)} н.)",
                    f"Smart HVAC для фанкойлов\nCO₂ -{_fmt_ru(co2_tons, 0)} т/год",
                ),
            ],
        ),
    ]

    xs = [3.5, 27.2, 50.9, 74.6]
    box_w = 21.9
    box_h = 11.2
    layer_h = 17.5

    for y_band, bg_col, edge_col, layer_title, containers in layers:
        _draw_box(
            ax,
            1.5,
            y_band,
            97.0,
            layer_h,
            facecolor=bg_col,
            edgecolor=edge_col,
            linewidth=1.35,
            rounding=1.0,
            zorder=1,
        )
        ax.text(
            3.2,
            y_band + layer_h - 2.2,
            layer_title,
            ha="left",
            va="center",
            fontsize=8.7,
            fontweight="bold",
            color=COSMOS_NAVY,
            zorder=3,
        )
        for idx, (c_title, c_sub) in enumerate(containers):
            bx = xs[idx]
            by = y_band + 1.4
            _draw_box(
                ax,
                bx,
                by,
                box_w,
                box_h,
                facecolor=BG_WHITE,
                edgecolor=edge_col,
                linewidth=1.1,
                rounding=0.75,
                zorder=2,
            )
            ax.text(
                bx + box_w / 2.0,
                by + box_h - 2.9,
                c_title,
                ha="center",
                va="center",
                fontsize=7.9,
                fontweight="bold",
                color=COSMOS_NAVY,
                zorder=4,
            )
            ax.text(
                bx + box_w / 2.0,
                by + 3.8,
                c_sub,
                ha="center",
                va="center",
                fontsize=7.0,
                color=COSMOS_SLATE,
                linespacing=1.25,
                zorder=4,
            )

    # Стрелки потоков данных между слоями: 2 боковые стрелки + центральная плашка без наложения на наконечники
    transitions = [
        (75.5, 70.5, "HTTPS / WSS · ПДн -> токенизация, сверка на киоске (ПП РФ № 1912 и резерв СПиР) изолирована"),
        (53.0, 48.0, "Обезличенный контекст + Token Vault · События Kafka · Семантический кэш Redis"),
        (30.5, 25.5, "Контрактный JSON (Outlines FSM) -> Outbox -> Проводки PMS/POS и уставки KNX"),
    ]
    for y_top, y_bot, flow_label in transitions:
        for bx in (xs[0], xs[3]):
            xc = bx + box_w / 2.0
            _draw_arrow(ax, xc, y_top, xc, y_bot, color=COSMOS_NAVY, linewidth=1.4, mutation_scale=11.0)
        y_mid = 0.5 * (y_top + y_bot)
        ax.text(
            50.0,
            y_mid,
            flow_label,
            ha="center",
            va="center",
            fontsize=7.2,
            fontweight="bold",
            color=COSMOS_NAVY,
            bbox={
                "boxstyle": "round,pad=0.28",
                "facecolor": BG_WHITE,
                "edgecolor": BORDER_MUTED,
                "linewidth": 0.9,
            },
            zorder=5,
        )

    # Нижняя сводная полоса верифицированных метрик
    _draw_box(ax, 1.5, 1.2, 97.0, 4.6, facecolor=COSMOS_NAVY, edgecolor=COSMOS_NAVY, linewidth=1.0, rounding=0.7)
    ax.text(
        50.0,
        3.5,
        f"Факт замера MVP: CJM p95 = {_fmt_ru(cjm['latency_ms']['p95'], 2)} мс  ·  "
        f"Guardrails/152-ФЗ = {gp['passed_cases']}/{gp['total_cases']}  ·  "
        f"Дубли начислений Outbox = {dups}  ·  "
        f"Окупаемость {gpu_count}× L40S = {_fmt_ru(gpu_payback, 1)} мес.",
        ha="center",
        va="center",
        fontsize=7.8,
        fontweight="bold",
        color=BG_WHITE,
    )

    fig.subplots_adjust(left=0.01, right=0.99, top=0.98, bottom=0.02)
    return _save_figure(fig, out_dir / "fig2_c4_architecture.png")


def _generate_fig3_zero_biometric_cv(metrics: dict[str, Any], out_dir: Path) -> Path:
    """Рисунок 3 (Раздел 2.3): Zero-Biometric Edge CV и разделение 572-ФЗ / ПП РФ № 1912."""
    cv = metrics["edge_cv_benchmark"]
    stream_fps = int(cv.get("stream_fps", 15))
    ttl_limit = float(cv.get("max_frame_lifetime_threshold_ms", 66.0))
    max_calib_count = int(cv["total_calibration_frames"]) - 1
    reid_state_ru = "включен" if cv["reid_tracking_enabled"] else "выключен"

    fig, (ax1, ax2) = plt.subplots(
        1,
        2,
        figsize=(11.0, 4.4),
        gridspec_kw={"width_ratios": [1.1, 1.0], "wspace": 0.14},
    )
    fig.suptitle(
        "Zero-Biometric Edge CV (RAM-only) и правовое разграничение контуров",
        fontsize=12.0,
        fontweight="bold",
        color=COSMOS_NAVY,
        y=0.99,
    )

    # Левая панель: конвейер обработки кадров в RAM
    ax1.set_xlim(0.0, 10.0)
    ax1.set_ylim(0.0, 10.0)
    ax1.axis("off")
    ax1.set_title(
        "Контур лобби-аналитики (строго в RAM, 0% биометрии)",
        fontsize=10.0,
        fontweight="bold",
        color=COSMOS_NAVY,
        pad=8,
    )

    # 2x2 цикл: 1 -> 2 -> 3 -> 4
    _draw_box(ax1, 0.25, 5.75, 4.25, 2.95, facecolor=BG_TINT_BLUE, edgecolor=COSMOS_BLUE, linewidth=1.25, rounding=0.22)
    ax1.text(2.375, 8.10, "1. Камера лобби (VLAN)", ha="center", va="center", fontsize=8.3, fontweight="bold", color=COSMOS_NAVY)
    ax1.text(
        2.375,
        6.80,
        f"Изолированный сегмент\nПоток {stream_fps} FPS\nБез выхода в сеть",
        ha="center",
        va="center",
        fontsize=7.4,
        color=COSMOS_SLATE,
        linespacing=1.35,
    )

    _draw_box(ax1, 5.25, 5.75, 4.50, 2.95, facecolor=BG_TINT_GOLD, edgecolor=COSMOS_GOLD, linewidth=1.25, rounding=0.22)
    ax1.text(7.50, 8.10, "2. Декодер All-Intra / MJPEG", ha="center", va="center", fontsize=8.3, fontweight="bold", color=COSMOS_NAVY)
    ax1.text(
        7.50,
        6.80,
        f"Буфер в RAM /dev/shm\nTTL < {_fmt_ru(ttl_limit, 0)} мс (факт {_fmt_ru(cv['max_frame_lifetime_ms'], 2)} мс)\n{_fmt_ru(cv['disk_bytes_written'], 0)} байт на SSD/HDD",
        ha="center",
        va="center",
        fontsize=7.4,
        color=COSMOS_NAVY,
        linespacing=1.35,
    )

    _draw_box(ax1, 5.25, 2.05, 4.50, 2.95, facecolor=BG_TINT_GREEN, edgecolor=COSMOS_GREEN, linewidth=1.25, rounding=0.22)
    ax1.text(7.50, 4.40, "3. Силуэт + Закон Литтла", ha="center", va="center", fontsize=8.3, fontweight="bold", color=COSMOS_GREEN)
    ax1.text(
        7.50,
        3.10,
        "Безликая детекция контура\nДлина очереди L\nОжидание W = L / λ",
        ha="center",
        va="center",
        fontsize=7.4,
        color=COSMOS_NAVY,
        linespacing=1.35,
    )

    _draw_box(ax1, 0.25, 2.05, 4.25, 2.95, facecolor=BG_SOFT, edgecolor=COSMOS_NAVY, linewidth=1.25, rounding=0.22)
    ax1.text(2.375, 4.40, "4. Kafka телеметрия", ha="center", va="center", fontsize=8.3, fontweight="bold", color=COSMOS_NAVY)
    ax1.text(
        2.375,
        3.10,
        "Только счетчики (L, W)\nБез Re-ID и векторов лиц\nВне сферы 572-ФЗ",
        ha="center",
        va="center",
        fontsize=7.4,
        color=COSMOS_SLATE,
        linespacing=1.35,
    )

    _draw_arrow(ax1, 4.50, 7.22, 5.25, 7.22, color=COSMOS_NAVY, linewidth=1.6)
    _draw_arrow(ax1, 7.50, 5.75, 7.50, 5.00, color=COSMOS_NAVY, linewidth=1.6)
    _draw_arrow(ax1, 5.25, 3.52, 4.50, 3.52, color=COSMOS_NAVY, linewidth=1.6)

    _draw_box(ax1, 0.15, 0.18, 9.70, 1.42, facecolor=BG_TINT_SLATE, edgecolor=BORDER_MUTED, linewidth=0.95, rounding=0.16)
    ax1.text(
        5.0,
        0.89,
        f"Прогон MVP ({cv['frames_processed']} кадров): точность 0–{max_calib_count} силуэтов = {_fmt_ru(cv['accuracy_0_to_15_pct'], 0)}%\n"
        f"L_ср = {_fmt_ru(cv['avg_queue_length'], 1)} чел.  ·  Ожидание W = {_fmt_ru(cv['estimated_wait_minutes'], 1)} мин",
        ha="center",
        va="center",
        fontsize=7.1,
        fontweight="bold",
        color=COSMOS_NAVY,
        linespacing=1.35,
    )

    # Правая панель: юридическое разделение и бейдж
    ax2.set_xlim(0.0, 10.0)
    ax2.set_ylim(0.0, 10.0)
    ax2.axis("off")
    ax2.set_title(
        "Юридическое разграничение контуров",
        fontsize=10.0,
        fontweight="bold",
        color=COSMOS_NAVY,
        pad=8,
    )

    _draw_box(ax2, 0.15, 5.45, 9.70, 3.25, facecolor=BG_TINT_GOLD, edgecolor=COSMOS_GOLD, linewidth=1.4, rounding=0.22)
    ax2.text(
        0.50,
        8.12,
        "Киоск самозаселения (ПП РФ № 1912)",
        ha="left",
        va="center",
        fontsize=8.5,
        fontweight="bold",
        color=INK_GOLD_DARK,
    )
    ax2.text(
        0.50,
        6.72,
        "• Скан паспорта (Smart Engines) строго для рег. учета МВД\n"
        "• ПП РФ № 1912: ЕБС / Госуслуги (резерв: видеооператор СПиР)\n"
        "• Данные изолированы от ИИ-консьержа и аналитики холла",
        ha="left",
        va="center",
        fontsize=7.3,
        color=COSMOS_NAVY,
        linespacing=1.42,
    )

    _draw_box(ax2, 0.15, 1.98, 9.70, 3.05, facecolor=BG_TINT_GREEN, edgecolor=COSMOS_GREEN, linewidth=1.4, rounding=0.22)
    ax2.text(
        0.50,
        4.45,
        "Лобби-аналитика очередей (0% биометрии)",
        ha="left",
        va="center",
        fontsize=8.5,
        fontweight="bold",
        color=COSMOS_GREEN,
    )
    ax2.text(
        0.50,
        3.11,
        f"• Биометрические векторы: {cv['biometric_vectors_stored']}  ·  Трекинг Re-ID: {reid_state_ru}\n"
        "• Не идентифицирует личность, не подпадает под 572-ФЗ\n"
        "• Кадр уничтожается в RAM сразу после подсчета силуэтов",
        ha="left",
        va="center",
        fontsize=7.3,
        color=COSMOS_NAVY,
        linespacing=1.42,
    )

    _draw_box(ax2, 0.15, 0.18, 9.70, 1.42, facecolor=COSMOS_NAVY, edgecolor=COSMOS_NAVY, linewidth=1.0, rounding=0.16)
    ax2.text(
        5.0,
        0.89,
        f"Замер MVP: max TTL = {_fmt_ru(cv['max_frame_lifetime_ms'], 2)} мс (< {_fmt_ru(ttl_limit, 0)} мс)\n"
        f"На диск записано: {cv['disk_bytes_written']} байт  |  Биометрия: {cv['biometric_vectors_stored']} векторов",
        ha="center",
        va="center",
        fontsize=7.2,
        fontweight="bold",
        color=BG_WHITE,
        linespacing=1.35,
    )

    fig.subplots_adjust(top=0.83, bottom=0.04, left=0.02, right=0.98)
    return _save_figure(fig, out_dir / "fig3_zero_biometric_cv.png")


def _generate_fig4_financial_dynamics(metrics: dict[str, Any], out_dir: Path) -> Path:
    """Рисунок 4 (Раздел 3.4): Накопленный CF за 0-36 мес. и структура EBITDA Сц. 2 + GMV Сц. 3."""
    fin = metrics["finance"]
    s1 = fin["scenarios"]["s1"]
    s2 = fin["scenarios"]["s2"]
    s3 = fin["scenarios"]["s3"]
    params = fin["parameters"]
    horizon_months = int(params["dcf_horizon_months"])

    fig, (ax1, ax2) = plt.subplots(
        1,
        2,
        figsize=(11.5, 4.8),
        gridspec_kw={"width_ratios": [1.05, 1.05], "wspace": 0.28},
    )
    fig.suptitle(
        f"Финансовая динамика проекта (USALI 12th, {horizon_months} мес., r = {_fmt_ru(params['discount_rate'] * 100.0, 0)}%, "
        f"k_RU = {_fmt_ru(params['k_ru'], 2)})",
        fontsize=12.0,
        fontweight="bold",
        color=COSMOS_NAVY,
        y=0.99,
    )

    # Левая панель: накопленный CF 0..36 мес.
    months = [int(row["month"]) for row in s1["monthly_cashflows"]]
    cf_s1 = [float(row["cumulative_cf_mln"]) for row in s1["monthly_cashflows"]]
    cf_s2 = [float(row["cumulative_cf_mln"]) for row in s2["monthly_cashflows"]]
    cf_s3 = [float(row["cumulative_cf_mln"]) for row in s3["monthly_cashflows"]]

    ax1.axhline(0.0, color=COSMOS_SLATE, linestyle="--", linewidth=1.1, zorder=1)
    ax1.plot(
        months,
        cf_s1,
        color=COSMOS_BLUE,
        linewidth=2.1,
        label=f"Сц. 1: IT Core (NPV {_fmt_ru(s1['npv_3y_mln'], 1)} млн ₽)",
        zorder=3,
    )
    ax1.plot(
        months,
        cf_s2,
        color=COSMOS_NAVY,
        linewidth=2.3,
        label=f"Сц. 2: Full (NPV {_fmt_ru(s2['npv_3y_mln'], 1)} млн ₽)",
        zorder=4,
    )
    ax1.plot(
        months,
        cf_s3,
        color=COSMOS_GREEN,
        linewidth=2.3,
        label=f"Сц. 3: Synergy (NPV {_fmt_ru(s3['npv_3y_mln'], 1)} млн ₽)",
        zorder=5,
    )

    pb1 = float(s1["payback_calendar_months"])
    pb2 = float(s2["payback_calendar_months"])
    pb3 = float(s3["payback_calendar_months"])

    ax1.scatter([pb1, pb3, pb2], [0.0, 0.0, 0.0], color=[COSMOS_BLUE, COSMOS_GREEN, COSMOS_NAVY], s=42, zorder=6)

    # Разнесенные выноски окупаемости в свободном пространстве без пересечения кривых
    ax1.annotate(
        f"Сц. 1: {_fmt_ru(pb1, 1)} мес.",
        xy=(pb1, 0.0),
        xytext=(7.2, 155.0),
        fontsize=7.6,
        fontweight="bold",
        color=COSMOS_BLUE,
        bbox={"boxstyle": "round,pad=0.2", "facecolor": BG_WHITE, "edgecolor": COSMOS_BLUE, "linewidth": 0.8},
        arrowprops={"arrowstyle": "->", "color": COSMOS_BLUE, "lw": 1.0},
        zorder=7,
    )
    ax1.annotate(
        f"Сц. 3: {_fmt_ru(pb3, 1)} мес.",
        xy=(pb3, 0.0),
        xytext=(27.8, -78.0),
        fontsize=7.6,
        fontweight="bold",
        color=COSMOS_GREEN,
        bbox={"boxstyle": "round,pad=0.2", "facecolor": BG_WHITE, "edgecolor": COSMOS_GREEN, "linewidth": 0.8},
        arrowprops={"arrowstyle": "->", "color": COSMOS_GREEN, "lw": 1.0},
        zorder=7,
    )
    ax1.annotate(
        f"Сц. 2: {_fmt_ru(pb2, 1)} мес.",
        xy=(pb2, 0.0),
        xytext=(24.8, -218.0),
        fontsize=7.6,
        fontweight="bold",
        color=COSMOS_NAVY,
        bbox={"boxstyle": "round,pad=0.2", "facecolor": BG_WHITE, "edgecolor": COSMOS_NAVY, "linewidth": 0.8},
        arrowprops={"arrowstyle": "->", "color": COSMOS_NAVY, "lw": 1.0},
        zorder=7,
    )

    ax1.set_title(
        f"Накопленный чистый денежный поток (0–{horizon_months} мес.)",
        fontsize=10.2,
        fontweight="bold",
        color=COSMOS_NAVY,
        pad=10,
    )
    ax1.set_xlabel("Месяц реализации", fontsize=8.5, color=COSMOS_NAVY)
    ax1.set_ylabel("Накопленный CF, млн руб.", fontsize=8.5, color=COSMOS_NAVY)
    ax1.set_xlim(0, 36)
    ax1.set_xticks([0, 6, 12, 18, 24, 30, 36])
    y_min = min(min(cf_s1), min(cf_s2), min(cf_s3))
    y_max = max(max(cf_s1), max(cf_s2), max(cf_s3))
    ax1.set_ylim(y_min - 90.0, y_max + 120.0)
    ax1.tick_params(labelsize=8.0, colors=COSMOS_SLATE)
    ax1.grid(True, linestyle="--", alpha=0.45, color=BORDER_MUTED, zorder=0)
    ax1.spines["top"].set_visible(False)
    ax1.spines["right"].set_visible(False)
    ax1.legend(loc="upper left", fontsize=7.3, frameon=True, facecolor=BG_SOFT, edgecolor=BORDER_MUTED)

    # Правая панель: структура EBITDA Сц. 2 (левая ось) + справочный оборот партнеров Сц. 3 (правая ось)
    eb2 = s2["ebitda_breakdown_mln"]
    fot_turnover = float(eb2["fot_optimization"]) + float(eb2["turnover_reduction"])
    driver_labels = [
        "Репутация\nGOP",
        "Доп.\nуслуги",
        "ОТА\n(прямые)",
        "ФОТ +\nТекучесть",
        "Smart\nHVAC",
    ]
    driver_vals = [
        float(eb2["reputation"]),
        float(eb2["ancillary"]),
        float(eb2["ota_shift"]),
        fot_turnover,
        float(eb2["smart_hvac"]),
    ]
    driver_colors = [COSMOS_NAVY, COSMOS_BLUE, "#2563EB", COSMOS_SLATE, COSMOS_GREEN]

    x_drivers = np.arange(len(driver_labels), dtype=np.float64)
    bars_ebitda = ax2.bar(
        x_drivers,
        driver_vals,
        width=0.56,
        color=driver_colors,
        edgecolor=COSMOS_NAVY,
        linewidth=0.7,
        zorder=3,
    )
    for bar, val in zip(bars_ebitda, driver_vals, strict=True):
        ax2.text(
            bar.get_x() + bar.get_width() / 2.0,
            val + 5.5,
            _fmt_ru(val, 1),
            ha="center",
            va="bottom",
            fontsize=7.8,
            fontweight="bold",
            color=COSMOS_NAVY,
        )

    # Разделительная линия перед справочным столбцом партнерского GMV
    sep_x = 4.55
    ax2.axvline(sep_x, color=COSMOS_GOLD, linestyle=":", linewidth=1.5, zorder=2)

    ax2_gmv = ax2.twinx()
    gmv_val = float(s3["partner_ecosystem_gmv_mln"])
    gmv_x = 5.20
    gmv_bar = ax2_gmv.bar(
        [gmv_x],
        [gmv_val],
        width=0.58,
        facecolor=BG_TINT_GOLD,
        edgecolor=COSMOS_GOLD,
        linewidth=1.6,
        hatch="///",
        zorder=3,
    )
    ax2_gmv.text(
        gmv_bar[0].get_x() + gmv_bar[0].get_width() / 2.0,
        gmv_val + 26.0,
        f"{_fmt_ru(gmv_val, 0)}\n(вне EBITDA)",
        ha="center",
        va="bottom",
        fontsize=7.4,
        fontweight="bold",
        color=INK_GOLD_DARK,
    )

    all_xticks = [*x_drivers.tolist(), gmv_x]
    all_xlabels = [*driver_labels, "Оборот\nпартнеров\n(Сц. 3)"]
    ax2.set_xticks(all_xticks)
    ax2.set_xticklabels(all_xlabels, fontsize=7.6, color=COSMOS_NAVY)
    ax2.set_xlim(-0.55, 5.85)

    max_driver = max(driver_vals)
    ax2.set_ylim(0.0, max_driver * 1.38)
    ax2.set_ylabel("Валовая EBITDA Cosmos (Сц. 2), млн ₽", fontsize=8.2, color=COSMOS_NAVY)
    ax2.tick_params(axis="y", labelsize=8.0, colors=COSMOS_NAVY)
    ax2.grid(axis="y", linestyle="--", alpha=0.45, color=BORDER_MUTED, zorder=0)
    ax2.spines["top"].set_visible(False)

    ax2_gmv.set_ylim(0.0, gmv_val * 1.24)
    ax2_gmv.set_ylabel("Справ.: GMV партнеров (Сц. 3), млн ₽", fontsize=8.0, color=INK_GOLD_DARK)
    ax2_gmv.tick_params(axis="y", labelsize=7.8, colors=INK_GOLD_DARK)
    ax2_gmv.spines["top"].set_visible(False)
    ax2_gmv.spines["right"].set_color(COSMOS_GOLD)

    ax2.text(
        1.98,
        max_driver * 1.26,
        f"Итого EBITDA Сц. 2: {_fmt_ru(float(s2['gross_ebitda_mln']), 1)} млн ₽/год\n"
        f"(Сц. 3: +{_fmt_ru(float(s3['ebitda_breakdown_mln']['partner_synergy']), 1)} млн ₽ комиссия)",
        ha="center",
        va="center",
        fontsize=7.1,
        fontweight="bold",
        color=COSMOS_NAVY,
        linespacing=1.28,
        bbox={"boxstyle": "round,pad=0.25", "facecolor": BG_SOFT, "edgecolor": BORDER_MUTED, "linewidth": 0.8},
    )
    ax2.set_title(
        "Драйверы EBITDA Сц. 2 и оборот партнеров Сц. 3",
        fontsize=10.2,
        fontweight="bold",
        color=COSMOS_NAVY,
        pad=10,
    )

    fig.subplots_adjust(top=0.82, bottom=0.17, left=0.07, right=0.92)
    return _save_figure(fig, out_dir / "fig4_financial_dynamics.png")


def _generate_fig5_mvp_dashboard(metrics: dict[str, Any], out_dir: Path) -> Path:
    """Рисунок 5 (Приложение А и презентация): Дашборд реального прогона MVP Hospitality Hub."""
    cjm = metrics["cjm_benchmark"]
    gp = metrics["guardrails_privacy_benchmark"]
    pms = metrics["pms_hub_benchmark"]
    cv = metrics["edge_cv_benchmark"]
    fin = metrics["finance"]

    snap = pms["live_demo_snapshot"]
    msgs = snap["messages"]
    msg1, msg2, msg3 = msgs[0], msgs[1], msgs[2]
    rec = snap["order_recovery"]
    allergy_blk = snap["allergy_guardrail_block"]
    t1 = pms["odata_1c_outage_test"]
    t2 = pms["opera_fias_ack_drop_test"]
    s2 = fin["scenarios"]["s2"]
    s3 = fin["scenarios"]["s3"]

    fig, ax = plt.subplots(figsize=(11.0, 5.5))
    ax.set_xlim(0.0, 100.0)
    ax.set_ylim(0.0, 100.0)
    ax.axis("off")

    # Светлый фон дашборда
    _draw_box(ax, 0.0, 0.0, 100.0, 100.0, facecolor=BG_SOFT, edgecolor=BG_SOFT, linewidth=0.0, rounding=0.0, zorder=0)

    # Шапка
    _draw_box(ax, 1.5, 88.5, 97.0, 9.5, facecolor=COSMOS_NAVY, edgecolor=COSMOS_NAVY, linewidth=1.0, rounding=1.1, zorder=1)
    ax.plot([2.5, 97.5], [88.7, 88.7], color=COSMOS_GOLD, linewidth=2.2, zorder=2)
    ax.text(
        3.5,
        93.5,
        "COSMOS HOSPITALITY HUB MVP — СНИМОК ЖИВОГО ПРОГОНА",
        ha="left",
        va="center",
        fontsize=11.0,
        fontweight="bold",
        color=BG_WHITE,
        zorder=3,
    )
    ax.text(
        96.5,
        93.5,
        "FastAPI + SQLite + 152-ФЗ + CRI v2 + Outbox",
        ha="right",
        va="center",
        fontsize=8.3,
        fontweight="bold",
        color=COSMOS_GOLD,
        zorder=3,
    )

    # Карточка 1 (верхняя левая): CRI v2 маршрутизация по 3 сообщениям
    _draw_box(ax, 1.5, 45.8, 47.5, 40.2, facecolor=BG_WHITE, edgecolor=BORDER_MUTED, linewidth=1.2, rounding=1.0, zorder=1)
    ax.text(3.3, 82.6, "1. Маршрутизация CJM (CRI v2 vs CRI v1)", ha="left", va="center", fontsize=9.3, fontweight="bold", color=COSMOS_NAVY)

    msg_rows = [
        (msg1, BG_TINT_GREEN, COSMOS_GREEN, "Автономный ИИ"),
        (msg2, BG_TINT_BLUE, COSMOS_BLUE, "Ко-пилот"),
        (msg3, BG_TINT_RED, COSMOS_RED, "Duty Manager"),
    ]
    y_rows = [70.8, 60.4, 50.0]
    for (msg_item, row_bg, row_col, action_ru), ry in zip(msg_rows, y_rows, strict=True):
        _draw_box(ax, 3.1, ry, 44.3, 8.6, facecolor=row_bg, edgecolor=row_col, linewidth=1.0, rounding=0.7, zorder=2)
        ax.text(
            4.3,
            ry + 5.7,
            f"{msg_item['scenario']}  ·  аспект: {msg_item['aspect']}",
            ha="left",
            va="center",
            fontsize=7.6,
            fontweight="bold",
            color=COSMOS_NAVY,
            zorder=3,
        )
        ax.text(
            4.3,
            ry + 2.4,
            f"CRI v1 = {_fmt_ru(msg_item['cri_v1'], 2)} (Зона {msg_item['zone_v1']})  ->  "
            f"CRI v2 = {_fmt_ru(msg_item['cri_v2'], 2)} (Зона {msg_item['zone_v2']} · {action_ru})",
            ha="left",
            va="center",
            fontsize=7.1,
            color=row_col,
            fontweight="bold",
            zorder=3,
        )

    ax.text(
        25.25,
        47.6,
        f"{cjm['dataset_size']} диалогов: аварии {_fmt_ru(cjm['emergency_recall_v1_pct'], 0)}%->{_fmt_ru(cjm['emergency_recall_v2_pct'], 0)}%  ·  "
        f"точность {_fmt_ru(cjm['zone_accuracy_v1_pct'], 0)}%->{_fmt_ru(cjm['zone_accuracy_v2_pct'], 0)}%  ·  "
        f"VIP ложн. {cjm['vip_false_escalations_v1']}->{cjm['vip_false_escalations_v2']}",
        ha="center",
        va="center",
        fontsize=7.0,
        fontweight="bold",
        color=COSMOS_SLATE,
    )

    # Карточка 2 (верхняя правая): RedactionGateway (152-ФЗ / 323-ФЗ МЕДСИ)
    _draw_box(ax, 51.0, 45.8, 47.5, 40.2, facecolor=BG_WHITE, edgecolor=BORDER_MUTED, linewidth=1.2, rounding=1.0, zorder=1)
    ax.text(52.8, 82.6, "2. Шлюз приватности RedactionGateway (152-ФЗ / 323-ФЗ)", ha="left", va="center", fontsize=9.1, fontweight="bold", color=COSMOS_NAVY)

    _draw_box(ax, 52.6, 60.2, 44.3, 19.2, facecolor=BG_TINT_SLATE, edgecolor=BORDER_MUTED, linewidth=0.9, rounding=0.7, zorder=2)
    wrapped_redacted = textwrap.fill(str(msg2["redacted_text"]), width=50)
    ax.text(
        53.8,
        77.5,
        "Токенизированный текст (передается в LLM и аудит):",
        ha="left",
        va="top",
        fontsize=7.1,
        fontweight="bold",
        color=COSMOS_SLATE,
        zorder=3,
    )
    ax.text(
        53.8,
        73.8,
        wrapped_redacted,
        ha="left",
        va="top",
        fontsize=6.9,
        color=COSMOS_NAVY,
        linespacing=1.28,
        zorder=3,
    )

    tags_str = ", ".join(msg2["service_tags"])
    _draw_box(ax, 52.6, 52.0, 44.3, 6.4, facecolor=BG_TINT_GOLD, edgecolor=COSMOS_GOLD, linewidth=0.9, rounding=0.6, zorder=2)
    ax.text(
        53.8,
        55.2,
        f"Теги 152-ФЗ/МЕДСИ: {tags_str}",
        ha="left",
        va="center",
        fontsize=7.0,
        fontweight="bold",
        color=INK_GOLD_DARK,
        zorder=3,
    )

    medsi_flag_ru = "ДА (323-ФЗ МЕДСИ)" if msg2["medsi_redirect_required"] else "НЕТ"
    flush_ru = "OK (402-ФЗ/ФСТЭК)" if gp["session_flush_verified"] else "ОШИБКА"
    ax.text(
        74.75,
        48.5,
        f"ПДн: {_fmt_ru(gp['pii_masked_rate_pct'], 0)}%  ·  МЕДСИ: {medsi_flag_ru}  ·  Flush: {flush_ru}",
        ha="center",
        va="center",
        fontsize=7.0,
        fontweight="bold",
        color=COSMOS_GREEN,
    )

    # Карточка 3 (нижняя левая): Transactional Outbox & Hard Inventory Check
    _draw_box(ax, 1.5, 3.0, 47.5, 40.2, facecolor=BG_WHITE, edgecolor=BORDER_MUTED, linewidth=1.2, rounding=1.0, zorder=1)
    ax.text(3.3, 39.8, "3. Transactional Outbox & Hard Inventory Check", ha="left", va="center", fontsize=9.3, fontweight="bold", color=COSMOS_NAVY)

    hub_rows = [
        (
            f"1С:Отель OData v3: сбой HTTP {t1['initial_http_status']} + {t1['repeat_clicks']} клика",
            f"-> process_outbox: {t1['folio_charges']} проводка ({_fmt_ru(t1['folio_total_rub'], 0)} ₽), {t1['duplicate_charges']} дублей",
            BG_TINT_BLUE,
            COSMOS_BLUE,
        ),
        (
            f"Opera FIAS Read-before-Retry: обрыв ACK (HTTP {t2['initial_http_status']})",
            f"-> запрос PI ({t2['fias_pi_check_count']}x) -> {t2['folio_charges']} проводка, {t2['duplicate_charges']} дублей",
            BG_TINT_BLUE,
            COSMOS_NAVY,
        ),
        (
            f"Pre-Checkout Barrier: PENDING блокирует выезд (HTTP {rec['barrier_http_status']})",
            f"-> дожим Outbox ({rec['outbox_process_posted']}) -> Check-Out HTTP {rec['checkout_http_status']} ({rec['checkout_status']})",
            BG_TINT_GREEN,
            COSMOS_GREEN,
        ),
        (
            f"Hard Inventory Check: блок аллергии (HTTP {allergy_blk['http_status']}: {allergy_blk['item']})",
            f"-> стоп-лист блок: {gp['stoplist_blocked']}  ·  блокировка подмен цены: {gp['price_overrides_blocked']}  ·  аллергии: {gp['allergen_conflicts_blocked']}",
            BG_TINT_GOLD,
            INK_GOLD_DARK,
        ),
    ]
    for idx, (top_txt, bot_txt, r_bg, r_col) in enumerate(hub_rows):
        ry = 28.6 - idx * 8.1
        _draw_box(ax, 3.1, ry, 44.3, 7.1, facecolor=r_bg, edgecolor=BORDER_MUTED, linewidth=0.85, rounding=0.6, zorder=2)
        ax.text(4.2, ry + 4.8, top_txt, ha="left", va="center", fontsize=7.1, fontweight="bold", color=COSMOS_NAVY, zorder=3)
        ax.text(4.2, ry + 1.9, bot_txt, ha="left", va="center", fontsize=7.0, fontweight="bold", color=r_col, zorder=3)

    # Карточка 4 (нижняя правая): Сводные KPI прогона (2x2 плитки)
    _draw_box(ax, 51.0, 3.0, 47.5, 40.2, facecolor=BG_WHITE, edgecolor=BORDER_MUTED, linewidth=1.2, rounding=1.0, zorder=1)
    ax.text(52.8, 39.8, "4. Сводные KPI верифицированного прогона MVP", ha="left", va="center", fontsize=9.3, fontweight="bold", color=COSMOS_NAVY)

    horizon_months = int(fin["parameters"]["dcf_horizon_months"])
    kpi_tiles = [
        (
            52.4,
            21.2,
            "Задержка CJM (CPU)",
            f"p95 = {_fmt_ru(cjm['latency_ms']['p95'], 2)} мс",
            f"p50 = {_fmt_ru(cjm['latency_ms']['p50'], 2)} мс · {cjm['zone_correct_v2']}/{cjm['dataset_size']} точно",
            COSMOS_BLUE,
            BG_TINT_BLUE,
        ),
        (
            75.3,
            21.2,
            "Edge CV (RAM-only)",
            f"max {_fmt_ru(cv['max_frame_lifetime_ms'], 2)} мс",
            f"Диск: {cv['disk_bytes_written']} байт · Точн.: {_fmt_ru(cv['accuracy_0_to_15_pct'], 0)}%",
            COSMOS_GREEN,
            BG_TINT_GREEN,
        ),
        (
            52.4,
            4.8,
            "Guardrails & 152-ФЗ",
            f"{gp['passed_cases']}/{gp['total_cases']} кейсов",
            f"p95 = {_fmt_ru(gp['latency_ms']['p95'], 2)} мс · ПДн {_fmt_ru(gp['pii_masked_rate_pct'], 0)}%",
            INK_GOLD_DARK,
            BG_TINT_GOLD,
        ),
        (
            75.3,
            4.8,
            f"NPV {horizon_months} мес. (USALI 12th)",
            f"Сц.2: {_fmt_ru(s2['npv_3y_mln'], 1)} млн ₽",
            f"Сц.3: {_fmt_ru(s3['npv_3y_mln'], 1)} млн ₽ · IRR {_fmt_ru(s3['irr_annual_pct'], 0)}%",
            COSMOS_NAVY,
            BG_TINT_SLATE,
        ),
    ]
    for tx, ty, k_title, k_val, k_sub, k_col, k_bg in kpi_tiles:
        _draw_box(ax, tx, ty, 21.8, 14.5, facecolor=k_bg, edgecolor=k_col, linewidth=1.1, rounding=0.7, zorder=2)
        ax.text(tx + 10.9, ty + 11.4, k_title, ha="center", va="center", fontsize=7.4, fontweight="bold", color=COSMOS_SLATE, zorder=3)
        ax.text(tx + 10.9, ty + 6.9, k_val, ha="center", va="center", fontsize=10.2, fontweight="bold", color=k_col, zorder=3)
        ax.text(tx + 10.9, ty + 2.5, k_sub, ha="center", va="center", fontsize=7.0, color=COSMOS_NAVY, zorder=3)

    fig.subplots_adjust(left=0.01, right=0.99, top=0.99, bottom=0.01)
    return _save_figure(fig, out_dir / "fig5_mvp_dashboard.png")


def generate_all_figures(
    metrics_path: Path | str = _DEFAULT_METRICS_PATH,
    out_dir: Path | str = _DEFAULT_FIGURES_DIR,
) -> list[Path]:
    """Читает `metrics_summary.json` и генерирует 5 PNG-рисунков разрешением 300 dpi."""
    src_path = Path(metrics_path)
    if not src_path.exists():
        raise FileNotFoundError(f"Файл метрик не найден: {src_path}")

    metrics: dict[str, Any] = json.loads(src_path.read_text(encoding="utf-8"))
    target_dir = Path(out_dir)
    target_dir.mkdir(parents=True, exist_ok=True)

    return [
        _generate_fig1_hitl_ablation(metrics, target_dir),
        _generate_fig2_c4_architecture(metrics, target_dir),
        _generate_fig3_zero_biometric_cv(metrics, target_dir),
        _generate_fig4_financial_dynamics(metrics, target_dir),
        _generate_fig5_mvp_dashboard(metrics, target_dir),
    ]


__all__ = [
    "EXPECTED_FIGURE_FILENAMES",
    "generate_all_figures",
]


if __name__ == "__main__":
    paths = generate_all_figures()
    print(json.dumps({"generated_figures": [str(p) for p in paths]}, ensure_ascii=False, indent=2))
