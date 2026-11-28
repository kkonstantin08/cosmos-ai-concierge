#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
generate_pptx.py
Генератор презентации PowerPoint (.pptx) по Приложению № 3 (10 слайдов 16:9).
Единый источник цифр и диаграмм:
- mvp/artifacts/metrics_summary.json
- mvp/artifacts/figures/fig1..fig5.png

Типографика: системные шрифты Arial (основной) и Georgia (акцентный курсив).
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from PIL import Image
from pptx import Presentation
from pptx.dml.color import RGBColor
from pptx.enum.shapes import MSO_SHAPE
from pptx.enum.text import MSO_ANCHOR, PP_ALIGN
from pptx.oxml.ns import qn
from pptx.util import Inches, Pt

ROOT_DIR = Path(__file__).resolve().parent.parent
DELIVERABLES_DIR = ROOT_DIR / "deliverables"
METRICS_PATH = ROOT_DIR / "mvp" / "artifacts" / "metrics_summary.json"
FIGURES_DIR = ROOT_DIR / "mvp" / "artifacts" / "figures"
OUTPUT_PATH = DELIVERABLES_DIR / "Презентация_ИИ_Консьерж_Cosmos_2026.pptx"
GITHUB_REPO_URL = "https://github.com/kkonstantin08/cosmos-ai-concierge"
GITHUB_PAGES_URL = "https://kkonstantin08.github.io/cosmos-ai-concierge/"

# ==============================================================================
# ЦВЕТОВАЯ ПАЛИТРА И СИСТЕМНЫЕ ШРИФТЫ
# ==============================================================================
COLOR_CANVAS = RGBColor(251, 249, 246)       # #FBF9F6
COLOR_CARD = RGBColor(255, 255, 255)         # #FFFFFF
COLOR_CARD_SUBTLE = RGBColor(246, 242, 236)  # #F6F2EC
COLOR_CARD_DARK = RGBColor(28, 25, 23)       # #1C1917
COLOR_BORDER = RGBColor(228, 220, 210)       # #E4DCD2
COLOR_BORDER_LIGHT = RGBColor(238, 232, 224) # #EEE8E0
COLOR_TEXT_MAIN = RGBColor(20, 18, 16)       # #141210
COLOR_TEXT_MUTED = RGBColor(88, 81, 74)      # #58514A
COLOR_TEXT_SUBTLE = RGBColor(120, 113, 105)  # #787169
COLOR_FLAME = RGBColor(217, 78, 31)          # #D94E1F (высококонтрастный акцент)
COLOR_GOLD = RGBColor(180, 83, 9)            # #B45309
COLOR_GREEN = RGBColor(4, 120, 87)           # #047857
COLOR_BLUE = RGBColor(29, 78, 216)           # #1D4ED8
COLOR_WHITE = RGBColor(255, 255, 255)

FONT_SANS = "Arial"
FONT_SERIF = "Georgia"

SLIDE_W = Inches(13.333)
SLIDE_H = Inches(7.5)


def fmt_ru(value: float, decimals: int = 1) -> str:
    """Форматирует число в русском стандарте с пробелами разрядов, запятой и минусом U+2212."""
    if abs(value) < 0.5 * (10.0 ** (-decimals)):
        value = 0.0
    return f"{value:,.{decimals}f}".replace(",", " ").replace(".", ",").replace("-", "\u2212")


def fmt_band_int_ru(band: dict[str, Any], key: str = "npv_3y_mln") -> str:
    """Форматирует базовое значение и интервал [Песс.; Опт.] в целых млн ₽ с минусом U+2212."""
    def _int_ru(val: float) -> str:
        iv = int(round(float(val)))
        return f"\u2212{abs(iv)}" if iv < 0 else str(iv)

    return f"{_int_ru(band['base'][key])} [{_int_ru(band['pessimistic'][key])}; {_int_ru(band['optimistic'][key])}]"


def fmt_ci_ru(ci: list[float], decimals: int = 1) -> str:
    """Форматирует 95% ДИ Уилсона в российской локали."""
    return f"[{fmt_ru(ci[0], decimals)}; {fmt_ru(ci[1], decimals)}]%"


def fmt_payback_band_ru(band: dict[str, Any]) -> str:
    """Форматирует интервал календарной окупаемости [Песс.; Опт.] в мес."""
    def _p(val: Any) -> str:
        return ">36" if val is None else fmt_ru(float(val), 1)
    return f"[{_p(band['pessimistic']['payback_calendar_months'])}; {_p(band['optimistic']['payback_calendar_months'])}]"


def fmt_irr_band_ru(band: dict[str, Any]) -> str:
    """Форматирует интервал IRR [Песс.; Опт.] в целых процентах."""
    pess_v = int(round(float(band["pessimistic"]["irr_annual_pct"])))
    opt_v = int(round(float(band["optimistic"]["irr_annual_pct"])))
    return f"[{pess_v}; {opt_v}]"


def format_sci_ru(val: float) -> str:
    """Форматирует малое p-value как a,bb × 10⁻ᵏ с русскими разделителями."""
    if val <= 0.0 or val >= 1e-3:
        return fmt_ru(val, 2)
    exp_str = f"{val:.2e}"
    mant, exp_part = exp_str.split("e")
    exp_int = int(exp_part)
    sup_map = str.maketrans("-0123456789", "⁻⁰¹²³⁴⁵⁶⁷⁸⁹")
    return f"{mant.replace('.', ',')} × 10{str(exp_int).translate(sup_map)}"


def load_metrics() -> dict[str, Any]:
    """Загружает единый источник верифицированных метрик проекта."""
    return json.loads(METRICS_PATH.read_text(encoding="utf-8"))


def set_run_font(
    run: Any,
    size_pt: float,
    *,
    name: str = FONT_SANS,
    bold: bool = False,
    italic: bool = False,
    color: RGBColor = COLOR_TEXT_MAIN,
    subscript: bool = False,
) -> None:
    """Настраивает шрифт прогона и явный XML-индекс baseline='-25000' для подстрочных символов."""
    run.font.name = name
    run.font.size = Pt(size_pt)
    run.font.bold = bold
    run.font.italic = italic
    run.font.color.rgb = color
    rpr = run._r.get_or_add_rPr()
    for tag in ("a:latin", "a:ea", "a:cs"):
        el = rpr.find(qn(tag))
        if el is not None:
            el.set("typeface", name)
    if subscript:
        rpr.set("baseline", "-25000")


def add_rect(
    slide: Any,
    left: int,
    top: int,
    width: int,
    height: int,
    fill_color: RGBColor,
    border_color: RGBColor | None = None,
    border_pt: float = 1.0,
) -> Any:
    """Добавляет прямоугольник без тени."""
    shape = slide.shapes.add_shape(MSO_SHAPE.RECTANGLE, left, top, width, height)
    shape.fill.solid()
    shape.fill.fore_color.rgb = fill_color
    if border_color is not None:
        shape.line.color.rgb = border_color
        shape.line.width = Pt(border_pt)
    else:
        shape.line.fill.background()
    shape.shadow.inherit = False
    return shape


def add_card(
    slide: Any,
    left: int,
    top: int,
    width: int,
    height: int,
    *,
    fill_color: RGBColor = COLOR_CARD,
    border_color: RGBColor = COLOR_BORDER,
    accent_left: RGBColor | None = None,
    accent_top: RGBColor | None = None,
) -> Any:
    """Добавляет карточку с опциональной левой или верхней акцентной полосой."""
    card = add_rect(slide, left, top, width, height, fill_color, border_color, 1.0)
    if accent_left is not None:
        add_rect(slide, left, top, Inches(0.06), height, accent_left)
    if accent_top is not None:
        add_rect(slide, left, top, width, Inches(0.055), accent_top)
    return card


def add_textbox(
    slide: Any,
    left: int,
    top: int,
    width: int,
    height: int,
    *,
    word_wrap: bool = True,
    anchor: MSO_ANCHOR = MSO_ANCHOR.TOP,
) -> Any:
    """Создает текстовый блок с нулевыми внутренними полями."""
    tb = slide.shapes.add_textbox(left, top, width, height)
    tf = tb.text_frame
    tf.word_wrap = word_wrap
    tf.vertical_anchor = anchor
    tf.margin_left = 0
    tf.margin_top = 0
    tf.margin_right = 0
    tf.margin_bottom = 0
    return tf


def add_header(
    slide: Any,
    eyebrow: str,
    title_main: str,
    title_accent: str = "",
    subtitle: str = "",
) -> None:
    """Единый заголовочный блок слайдов 2–10."""
    add_rect(slide, Inches(0), Inches(0), SLIDE_W, Inches(0.07), COLOR_FLAME)

    tf_e = add_textbox(slide, Inches(0.65), Inches(0.24), Inches(12.033), Inches(0.22))
    p_e = tf_e.paragraphs[0]
    r_e = p_e.add_run()
    r_e.text = f"●  {eyebrow.upper()}"
    set_run_font(r_e, 9.0, bold=True, color=COLOR_FLAME)

    tf_t = add_textbox(slide, Inches(0.65), Inches(0.47), Inches(12.033), Inches(0.48))
    p_t = tf_t.paragraphs[0]
    r_m = p_t.add_run()
    r_m.text = title_main + (" " if title_accent else "")
    set_run_font(r_m, 22.0, bold=True, color=COLOR_TEXT_MAIN)
    if title_accent:
        r_a = p_t.add_run()
        r_a.text = title_accent
        set_run_font(r_a, 24.0, name=FONT_SERIF, italic=True, color=COLOR_FLAME)

    if subtitle:
        tf_s = add_textbox(slide, Inches(0.65), Inches(0.95), Inches(12.033), Inches(0.32))
        p_s = tf_s.paragraphs[0]
        r_s = p_s.add_run()
        r_s.text = subtitle
        set_run_font(r_s, 10.5, color=COLOR_TEXT_MUTED)


def add_footer(slide: Any, current_slide: int, total_slides: int = 10) -> None:
    """Единый нижний колонтитул с нумерацией слайдов."""
    add_rect(slide, Inches(0.65), Inches(6.95), Inches(12.033), Inches(0.015), COLOR_BORDER_LIGHT)

    tf_l = add_textbox(slide, Inches(0.65), Inches(7.02), Inches(7.2), Inches(0.28))
    p_l = tf_l.paragraphs[0]
    r_num = p_l.add_run()
    r_num.text = f"{current_slide:02d} / {total_slides:02d}  "
    set_run_font(r_num, 9.0, bold=True, color=COLOR_FLAME)
    r_proj = p_l.add_run()
    r_proj.text = "|  Cosmos Hotel Group & БФ «Система» • ИИ-консьерж и CJM Evaluation Engine"
    set_run_font(r_proj, 8.5, color=COLOR_TEXT_SUBTLE)

    tf_r = add_textbox(slide, Inches(7.9), Inches(7.02), Inches(4.783), Inches(0.28))
    p_r = tf_r.paragraphs[0]
    p_r.alignment = PP_ALIGN.RIGHT
    r_r = p_r.add_run()
    r_r.text = "Куташов К. А. • Университет Иннополис • 2026"
    set_run_font(r_r, 8.5, color=COLOR_TEXT_SUBTLE)


def add_fitted_picture(
    slide: Any,
    image_path: Path,
    left: int,
    top: int,
    max_width: int,
    max_height: int,
) -> Any:
    """Встраивает PNG в точном пропорциональном масштабе по центру заданной рамки."""
    with Image.open(image_path) as im:
        img_w, img_h = im.size
    ratio = img_w / img_h
    box_ratio = max_width / max_height
    if ratio >= box_ratio:
        target_w = int(max_width)
        target_h = int(max_width / ratio)
    else:
        target_h = int(max_height)
        target_w = int(max_height * ratio)
    pos_x = int(left + (max_width - target_w) / 2)
    pos_y = int(top + (max_height - target_h) / 2)
    return slide.shapes.add_picture(str(image_path), pos_x, pos_y, width=target_w, height=target_h)


def add_para_text(
    tf: Any,
    text: str,
    size_pt: float,
    *,
    first: bool = False,
    space_before_pt: float = 0.0,
    line_spacing: float = 1.15,
    bold: bool = False,
    italic: bool = False,
    name: str = FONT_SANS,
    color: RGBColor = COLOR_TEXT_MAIN,
    align: PP_ALIGN = PP_ALIGN.LEFT,
) -> Any:
    """Добавляет абзац с заданным форматированием."""
    p = tf.paragraphs[0] if first else tf.add_paragraph()
    if space_before_pt:
        p.space_before = Pt(space_before_pt)
    p.line_spacing = line_spacing
    p.alignment = align
    r = p.add_run()
    r.text = text
    set_run_font(r, size_pt, name=name, bold=bold, italic=italic, color=color)
    return p


def build_slide_1(prs: Presentation, blank_layout: Any, m: dict[str, Any]) -> None:
    """Слайд 1 — Титульный слайд (п. 1.1 Приложения № 3)."""
    base = m["finance"]["cosmos_2025"]
    hotels = str(base["hotels"])
    rooms = fmt_ru(base["rooms"], 0)
    rev_bn = fmt_ru(base["revenue_total_mln"] / 1000.0, 1)
    oibda_bn = fmt_ru(base["oibda_mln"] / 1000.0, 1)

    slide = prs.slides.add_slide(blank_layout)
    add_rect(slide, 0, 0, SLIDE_W, SLIDE_H, COLOR_CANVAS)
    add_rect(slide, 0, 0, SLIDE_W, Inches(0.16), COLOR_FLAME)

    tf_eye = add_textbox(slide, Inches(0.75), Inches(0.55), Inches(11.833), Inches(0.32))
    add_para_text(
        tf_eye,
        "●  Стипендиальный конкурс БФ «Система» • Номинация № 10 «Технологии в индустрии гостеприимства»",
        10.5,
        first=True,
        bold=True,
        color=COLOR_FLAME,
    )

    tf_title = add_textbox(slide, Inches(0.75), Inches(1.10), Inches(11.833), Inches(2.55))
    p_t = tf_title.paragraphs[0]
    p_t.line_spacing = 1.15
    r1 = p_t.add_run()
    r1.text = "Создание интеллектуального программно-аппаратного комплекса ИИ-консьержа "
    set_run_font(r1, 28.0, bold=True, color=COLOR_TEXT_MAIN)
    r2 = p_t.add_run()
    r2.text = "с непрерывной оценкой пути гостя (CJM Evaluation Engine)"
    set_run_font(r2, 29.0, name=FONT_SERIF, italic=True, color=COLOR_FLAME)
    r3 = p_t.add_run()
    r3.text = " для отелей сети Cosmos Hotel Group"
    set_run_font(r3, 28.0, bold=True, color=COLOR_TEXT_MAIN)

    tf_sub = add_textbox(slide, Inches(0.75), Inches(3.72), Inches(11.833), Inches(0.55))
    add_para_text(
        tf_sub,
        "Сквозная архитектура перехвата сервисных сбоев (CRI v2), суверенный стек инференса (12× L40S), "
        "небиометрическая аналитика очередей и финансовая модель USALI 12th.",
        12.5,
        first=True,
        color=COLOR_TEXT_MUTED,
    )

    # Нижняя карточка реквизитов (две колонки)
    add_card(slide, Inches(0.75), Inches(4.55), Inches(11.833), Inches(2.25), accent_left=COLOR_FLAME)
    add_rect(slide, Inches(6.55), Inches(4.78), Inches(0.015), Inches(1.78), COLOR_BORDER)

    tf_l = add_textbox(slide, Inches(1.05), Inches(4.78), Inches(5.25), Inches(1.85))
    add_para_text(tf_l, "ИНДУСТРИАЛЬНЫЙ ПАРТНЕР ПРОЕКТА", 9.5, first=True, bold=True, color=COLOR_FLAME)
    add_para_text(tf_l, "Cosmos Hotel Group (ПАО АФК «Система»)", 13.5, space_before_pt=5, bold=True)
    add_para_text(
        tf_l,
        f"Масштаб сети (2025 г.): {hotels} отеля, {rooms} номеров\n"
        f"Выручка: {rev_bn} млрд ₽ • OIBDA: {oibda_bn} млрд ₽",
        10.5,
        space_before_pt=6,
        line_spacing=1.25,
        color=COLOR_TEXT_MUTED,
    )
    add_para_text(
        tf_l,
        "Пилот → Кластер Москва → Регионы РФ (18 месяцев)",
        10.0,
        space_before_pt=7,
        bold=True,
        color=COLOR_TEXT_MAIN,
    )
    p_gh1 = tf_l.add_paragraph()
    p_gh1.space_before = Pt(5)
    r_gh_lbl = p_gh1.add_run()
    r_gh_lbl.text = "Открытый MVP: "
    set_run_font(r_gh_lbl, 9.5, bold=True, color=COLOR_TEXT_MUTED)
    r_gh_url = p_gh1.add_run()
    r_gh_url.text = "github.com/kkonstantin08/cosmos-ai-concierge"
    r_gh_url.hyperlink.address = GITHUB_REPO_URL
    set_run_font(r_gh_url, 9.5, bold=True, color=COLOR_BLUE)

    tf_r = add_textbox(slide, Inches(6.85), Inches(4.78), Inches(5.45), Inches(1.85))
    add_para_text(tf_r, "АВТОР И ОБРАЗОВАТЕЛЬНАЯ ОРГАНИЗАЦИЯ", 9.5, first=True, bold=True, color=COLOR_FLAME)
    add_para_text(tf_r, "Куташов Константин Александрович", 13.5, space_before_pt=5, bold=True)
    add_para_text(
        tf_r,
        "АНО ВО «Университет Иннополис», Факультет компьютерных наук\n"
        "Направление 09.03.01 «Информатика и вычислительная техника»\n"
        "Профиль «Инженерия информационных систем», 2 курс бакалавриата",
        10.0,
        space_before_pt=5,
        line_spacing=1.22,
        color=COLOR_TEXT_MUTED,
    )
    add_para_text(
        tf_r,
        "г. Иннополис — 2026 г. • Регламент доклада: 10 минут",
        10.0,
        space_before_pt=7,
        bold=True,
        color=COLOR_FLAME,
    )


def build_slide_2(prs: Presentation, blank_layout: Any, m: dict[str, Any]) -> None:
    """Слайд 2 — План защиты и постановка задачи (2 + 3 + 3 + 2 = 10 минут)."""
    base = m["finance"]["cosmos_2025"]
    hvac = m["finance"]["hvac_model"]
    ho = m["holdout_benchmark"]
    cjm = m["cjm_benchmark"]
    slide = prs.slides.add_slide(blank_layout)
    add_rect(slide, 0, 0, SLIDE_W, SLIDE_H, COLOR_CANVAS)
    add_header(
        slide,
        "План защиты • Регламент: 10 минут (2 + 3 + 3 + 2)",
        "План доклада и",
        "постановка задачи.",
        "Сквозная связка: Проблема HoReCa → CJM, CRI v2 & Hold-out → Суверенный стек & ПП № 1912 → Экономика USALI 12th & Выводы.",
    )
    add_footer(slide, 2)

    blocks = [
        (
            "01",
            "Проблема HoReCa и постановка задачи",
            "Дефицит персонала СПиР 25–35%, текучесть 80% (замена портье 302 тыс. ₽), уход зарубежных PMS "
            "и ужесточение 152-ФЗ / 572-ФЗ / ПП РФ № 1912 / 420-ФЗ.",
            "2 МИН",
        ),
        (
            "02",
            "Психология CJM, формула CRI v2, GFS и MVP-стенд",
            f"Рамка MDP, формулы CRI(t) v2 и GFS (0,50/0,50), функц. тест ({cjm['dataset_size']} д.) + отложенный hold-out "
            f"(N = {ho['dataset_size']}) и прототип FastAPI + Outbox + Guardrails.",
            "3 МИН",
        ),
        (
            "03",
            "Суверенный стек, 12× L40S и Zero-Biometric CV",
            "4-слойная архитектура (Kafka, Qdrant, 1С OData v3 / Opera FIAS / iiko, Qwen 2.5 / GigaChat), Edge CV в RAM "
            "/dev/shm (TTL < 66 мс, 0 Б на диске) и комплаенс ПП РФ № 1912.",
            "3 МИН",
        ),
        (
            "04",
            "Эконометрика USALI 12th, Roadmap и выводы",
            f"Модель Андерсона + Smart HVAC как расширение ядра (~{fmt_ru(hvac['payback_years'], 1)} года, −{fmt_ru(hvac['co2_total_tons'], 0)} т CO₂/год), "
            f"сценарии С1–С3 на {base['hotels']} отеля ({fmt_ru(base['rooms'], 0)} н.) и выводы.",
            "2 МИН",
        ),
    ]

    for idx, (num, title, desc, dur) in enumerate(blocks):
        y = Inches(1.48) + idx * Inches(1.16)
        add_card(slide, Inches(0.65), y, Inches(12.033), Inches(1.02), accent_left=COLOR_FLAME)

        tf_num = add_textbox(slide, Inches(0.90), y + Inches(0.24), Inches(0.65), Inches(0.55))
        add_para_text(tf_num, num, 22.0, first=True, bold=True, color=COLOR_FLAME)

        tf_body = add_textbox(slide, Inches(1.62), y + Inches(0.14), Inches(8.7), Inches(0.76))
        add_para_text(tf_body, title.upper(), 12.5, first=True, bold=True)
        add_para_text(tf_body, desc, 10.0, space_before_pt=3, color=COLOR_TEXT_MUTED)

        add_card(
            slide,
            Inches(10.65),
            y + Inches(0.24),
            Inches(1.75),
            Inches(0.52),
            fill_color=COLOR_CARD_SUBTLE,
            border_color=COLOR_BORDER,
        )
        tf_d = add_textbox(slide, Inches(10.65), y + Inches(0.35), Inches(1.75), Inches(0.32))
        add_para_text(tf_d, dur, 12.0, first=True, bold=True, color=COLOR_FLAME, align=PP_ALIGN.CENTER)

    add_card(
        slide,
        Inches(0.65),
        Inches(6.20),
        Inches(12.033),
        Inches(0.56),
        fill_color=COLOR_CARD_DARK,
        border_color=COLOR_CARD_DARK,
    )
    tf_sum = add_textbox(slide, Inches(0.90), Inches(6.34), Inches(11.533), Inches(0.30))
    add_para_text(
        tf_sum,
        "ИТОГОВЫЙ ХРОНОМЕТРАЖ: 2 + 3 + 3 + 2 = 10 МИНУТ  •  ЦЕЛЬ: СНИЖЕНИЕ НАГРУЗКИ СПиР И УДЕРЖАНИЕ ГОСТЕЙ БЕЗ БИОМЕТРИЧЕСКИХ РИСКОВ",
        10.0,
        first=True,
        bold=True,
        color=COLOR_WHITE,
    )


def build_slide_3(prs: Presentation, blank_layout: Any, m: dict[str, Any]) -> None:
    """Слайд 3 — Актуальность и кадрово-правовой контекст HoReCa 2026."""
    base = m["finance"]["cosmos_2025"]
    labor = m["finance"]["drivers"]["labor_and_turnover"]
    slide = prs.slides.add_slide(blank_layout)
    add_rect(slide, 0, 0, SLIDE_W, SLIDE_H, COLOR_CANVAS)
    add_header(
        slide,
        "Актуальность и предпосылки HoReCa 2026",
        "Триада структурных вызовов",
        "гостиничной отрасли.",
        f"Для сети из {base['hotels']} отелей ({fmt_ru(base['rooms'], 0)} номеров) ручное обслуживание и разрозненные боты перестали масштабироваться.",
    )
    add_footer(slide, 3)

    cards = [
        (
            "01 / КАДРОВЫЙ ДЕФИЦИТ И ВЫГОРАНИЕ",
            "25–35%",
            "дефицит персонала СПиР",
            f"Текучесть линейных смен достигает 80% в год. Прямая стоимость найма и адаптации одного портье — {fmt_ru(labor['replacement_cost_rub'] / 1000.0, 0)} тыс. ₽.",
            "Риск для CJM: пиковые очереди на стойке в Фазе 2 (Check-in) снижают удовлетворенность гостя.",
            COLOR_FLAME,
        ),
        (
            "02 / ТЕХНОЛОГИЧЕСКИЙ РАЗРЫВ PMS",
            "1С + FIAS",
            "уход зарубежных систем",
            "Ограничение поддержки Oracle Opera и разрозненность PMS (1С:Отель, TravelLine, iiko) без транзакционной шины порождают рассинхрон фолио.",
            "Риск для биллинга: повторные клики при обрыве связи приводят к дублям списаний и спорам при выезде.",
            COLOR_GOLD,
        ),
        (
            "03 / РЕГУЛЯТОРНЫЙ ПРЕССИНГ 2026",
            "152 / 572",
            "и ПП РФ № 1912 + 420-ФЗ",
            "Обязательная локализация ПДн в РФ (152-ФЗ ч. 5 ст. 18), запрет теневой биометрии (572-ФЗ), регламент ЕБС (ПП № 1912) и оборотные штрафы 420-ФЗ.",
            "Риск для ИТ: зарубежные облачные LLM и сохранение видео с лицами юридически недопустимы.",
            COLOR_BLUE,
        ),
    ]

    for idx, (badge, metric, metric_sub, body, risk, col) in enumerate(cards):
        x = Inches(0.65) + idx * Inches(4.10)
        add_card(slide, x, Inches(1.48), Inches(3.83), Inches(4.25), accent_top=col)
        tf = add_textbox(slide, x + Inches(0.24), Inches(1.68), Inches(3.35), Inches(3.85))
        add_para_text(tf, badge, 9.5, first=True, bold=True, color=col)
        add_para_text(tf, metric, 34.0, space_before_pt=8, bold=True, color=col)
        add_para_text(tf, metric_sub.upper(), 11.0, space_before_pt=2, bold=True)
        add_para_text(tf, body, 10.5, space_before_pt=10, line_spacing=1.22, color=COLOR_TEXT_MUTED)
        add_para_text(tf, f"→ {risk}", 10.0, space_before_pt=14, line_spacing=1.18, bold=True, color=COLOR_TEXT_MAIN)

    add_card(
        slide,
        Inches(0.65),
        Inches(5.92),
        Inches(12.033),
        Inches(0.86),
        fill_color=COLOR_CARD_SUBTLE,
        accent_left=COLOR_FLAME,
    )
    tf_goal = add_textbox(slide, Inches(0.95), Inches(6.04), Inches(11.50), Inches(0.62))
    add_para_text(tf_goal, "ПОСТАНОВКА ЗАДАЧИ ИССЛЕДОВАНИЯ", 9.5, first=True, bold=True, color=COLOR_FLAME)
    add_para_text(
        tf_goal,
        "Создать не «чат-бот для галочки», а сквозную систему перехвата сервисных сбоев (CRI v2) и автоматизации рутины "
        "без эффекта «Double Deviation», с детерминированной интеграцией PMS и нормативным контуром.",
        11.0,
        space_before_pt=3,
        bold=True,
    )


def build_slide_4(prs: Presentation, blank_layout: Any, m: dict[str, Any]) -> None:
    """Слайд 4 — Архитектура комплекса (C4 Container) и стек (fig2_c4_architecture.png)."""
    gpu = m["finance"]["gpu_tokenomics"]
    slide = prs.slides.add_slide(blank_layout)
    add_rect(slide, 0, 0, SLIDE_W, SLIDE_H, COLOR_CANVAS)
    add_header(
        slide,
        "Системная архитектура • Контейнерная диаграмма C4",
        "Архитектура комплекса и",
        "суверенный стек.",
        "4 изолированных слоя: от омниканального входа гостя до отказоустойчивого GPU-ядра в ЦОД MWS и коннекторов PMS.",
    )
    add_footer(slide, 4)

    # Левая широкая карточка с реальной схемой C4 (fig2_c4_architecture.png)
    add_card(slide, Inches(0.65), Inches(1.42), Inches(8.15), Inches(5.32), border_color=COLOR_BORDER)
    fig2_path = FIGURES_DIR / "fig2_c4_architecture.png"
    add_fitted_picture(slide, fig2_path, Inches(0.77), Inches(1.52), Inches(7.91), Inches(4.78))
    tf_cap = add_textbox(slide, Inches(0.80), Inches(6.36), Inches(7.85), Inches(0.28))
    add_para_text(
        tf_cap,
        "Рисунок 2 — Контейнерная C4-диаграмма программно-аппаратного комплекса «ИИ-консьерж Cosmos»",
        9.0,
        first=True,
        bold=True,
        color=COLOR_TEXT_MUTED,
        align=PP_ALIGN.CENTER,
    )

    # Правая колонка: 4 слоя архитектуры
    layers = [
        (
            "01 / INGRESS-КОНТУР",
            "Каналы гостя и персонала",
            "Web PWA (QR номера), Telegram Mini App, Smart TV, киоски саморегистрации, АРМ СПиР.",
            COLOR_FLAME,
        ),
        (
            "02 / REDACTION & KAFKA",
            "Защита ПДн и шина событий",
            "RedactionGateway (152-ФЗ / РКН № 140); Kafka разделяет CJM и Edge CV (в MVP на синтетических кадрах).",
            COLOR_BLUE,
        ),
        (
            "03 / ИИ-ЯДРО (ЦОД MWS)",
            f"{gpu['gpu_count']}× L40S N+1 + RAG Qdrant",
            f"{gpu['servers_count']} сервера ({gpu['active_gpus']} Active + {gpu['standby_gpus']} Standby), Qwen 2.5 (Apache 2.0) / GigaChat 3.1 (MIT), Outlines JSON и изоляция по hotel_id.",
            COLOR_GREEN,
        ),
        (
            "04 / HOSPITALITY HUB",
            "PMS, F&B и Smart HVAC",
            "1С:Отель OData v3, Opera FIAS, TravelLine, iiko через Transactional Outbox (тест на имитации PMS) + KNX.",
            COLOR_GOLD,
        ),
    ]
    for idx, (badge, title, desc, col) in enumerate(layers):
        y = Inches(1.42) + idx * Inches(1.36)
        add_card(slide, Inches(9.00), y, Inches(3.683), Inches(1.24), accent_left=col)
        tf = add_textbox(slide, Inches(9.20), y + Inches(0.11), Inches(3.34), Inches(1.04))
        add_para_text(tf, badge, 8.5, first=True, bold=True, color=col)
        add_para_text(tf, title, 11.0, space_before_pt=2, bold=True)
        add_para_text(tf, desc, 9.0, space_before_pt=3, line_spacing=1.15, color=COLOR_TEXT_MUTED)


def build_slide_5(prs: Presentation, blank_layout: Any, m: dict[str, Any]) -> None:
    """Слайд 5 — Психология сервиса, MDP, CRI(t) v2, GFS, тест 100 и слепой hold-out (fig1_hitl_ablation.png)."""
    cjm = m["cjm_benchmark"]
    ho = m["holdout_benchmark"]
    ho_v1 = ho["models"]["cri_v1"]
    ho_kw = ho["models"]["keyword_sentiment"]
    ho_v2 = ho["models"]["cri_v2_frozen"]
    ho_lr = ho["models"]["tfidf_logreg"]
    mc_lr = ho["comparisons"]["mcnemar_vs_tfidf_logreg"]

    slide = prs.slides.add_slide(blank_layout)
    add_rect(slide, 0, 0, SLIDE_W, SLIDE_H, COLOR_CANVAS)
    add_header(
        slide,
        "Психология сервиса, MDP и маршрутизация Human-in-the-Loop",
        "CRI(t) v2, GFS и",
        f"hold-out (N = {ho['dataset_size']}).",
        "Отказ от псевдоантропоморфизма (Mori; Gray & Wegner), de Matos (2007), Choi et al. (2021, JSR) и MDP-рамка задачи.",
    )
    add_footer(slide, 5)

    # Левая колонка: MDP, GFS, функциональный тест 100 и слепой hold-out 75
    add_card(slide, Inches(0.65), Inches(1.40), Inches(4.55), Inches(4.42), accent_left=COLOR_FLAME)
    tf_l = add_textbox(slide, Inches(0.86), Inches(1.50), Inches(4.15), Inches(4.24))
    add_para_text(tf_l, "РАМКА MDP И ИНДЕКС GFS (0,50 / 0,50)", 8.8, first=True, bold=True, color=COLOR_FLAME)
    add_para_text(
        tf_l,
        "M = ⟨S, A, P, R, γ⟩ задаёт рамку маршрутизации: до логов пилота действует эвристическая политика π_CRI(s_t). "
        "GFS = 0,50·max + 0,50·mean по Φ_active (экспертные веса, мгновенный оверрайд Зоны 3 по CRI(t)).",
        8.8,
        space_before_pt=3,
        line_spacing=1.14,
        color=COLOR_TEXT_MUTED,
    )
    add_para_text(tf_l, f"ФУНКЦ. ТЕСТ ПРАВИЛ (N = {cjm['dataset_size']}, НЕ ОБОБЩЕНИЕ)", 8.8, space_before_pt=7, bold=True, color=COLOR_FLAME)
    add_para_text(
        tf_l,
        f"• Зоны: {fmt_ru(cjm['zone_accuracy_v1_pct'], 0)}% → {fmt_ru(cjm['zone_accuracy_v2_pct'], 0)}%  •  Аварии: {cjm['emergency_caught_v2']}/{cjm['emergency_count']} (было {cjm['emergency_caught_v1']}/{cjm['emergency_count']})\n"
        f"• VIP-шум: {cjm['vip_false_escalations_v1']}/{cjm['vip_neutral_total']} → {cjm['vip_false_escalations_v2']}/{cjm['vip_neutral_total']}  •  ABSA: {fmt_ru(cjm['aspect_accuracy_pct'], 0)}%",
        8.8,
        space_before_pt=3,
        line_spacing=1.16,
        bold=True,
        color=COLOR_GREEN,
    )
    add_para_text(
        tf_l,
        f"ОТЛОЖЕННЫЙ HOLD-OUT (N = {ho['dataset_size']}, {ho['frozen_tag']}, κ = Н/Д)",
        8.4,
        space_before_pt=5,
        bold=True,
        color=COLOR_BLUE,
    )
    add_para_text(
        tf_l,
        f"50+25 кейсов сгенерированы и размечены изолированным субагентом ИИ (без передачи CRI/dev-100):\n"
        f"• Recall аварий (n=17): CRI v2 {fmt_ru(ho_v2['emergency_recall_pct'], 1)}% {fmt_ci_ru(ho_v2['emergency_recall_wilson_95'])} ({ho_v2['emergency_caught']}/17) "
        f"vs TF-IDF+LR+метаданные {fmt_ru(ho_lr['emergency_recall_pct'], 1)}% {fmt_ci_ru(ho_lr['emergency_recall_wilson_95'])} ({ho_lr['emergency_caught']}/17)\n"
        f"• Зоны / Зона 2: CRI v2 {fmt_ru(ho_v2['zone_accuracy_pct'], 1)}% (Зона 2 = {ho_v2['confusion_matrix'][1][1]}/{sum(ho_v2['confusion_matrix'][1])}, 63/75 → Зона 1 vs конст. 32,0%); "
        f"{ho_v2['vip_false_escalations']}/{ho_v2['vip_neutral_total']} VIP FP следствие низкого отклика\n"
        f"• Макнемар vs LR+мет.: ({mc_lr['discordant_a_only']}, {mc_lr['discordant_b_only']}), p = {format_sci_ru(float(mc_lr['p_value']))} (лексика + repeat/wait/vip) → RuBERT/LLM и CRI v2.1.",
        7.5,
        space_before_pt=2,
        line_spacing=1.10,
        color=COLOR_TEXT_MAIN,
    )

    # Правая колонка: fig1_hitl_ablation.png
    add_card(slide, Inches(5.40), Inches(1.40), Inches(7.283), Inches(4.42))
    add_fitted_picture(slide, FIGURES_DIR / "fig1_hitl_ablation.png", Inches(5.52), Inches(1.48), Inches(7.04), Inches(3.90))
    tf_cap = add_textbox(slide, Inches(5.52), Inches(5.46), Inches(7.04), Inches(0.28))
    add_para_text(
        tf_cap,
        f"Рисунок 1 — Архитектура Human-in-the-Loop (CRI v2): функц. тест (n={cjm['dataset_size']}) и отложенный hold-out (n={ho['dataset_size']})",
        8.6,
        first=True,
        bold=True,
        color=COLOR_TEXT_MUTED,
        align=PP_ALIGN.CENTER,
    )

    # Нижняя формульная плашка CRI(t) v2 + GFS с реальными XML-индексами baseline="-25000"
    add_card(slide, Inches(0.65), Inches(5.96), Inches(12.033), Inches(0.84), fill_color=COLOR_CARD_SUBTLE, accent_left=COLOR_FLAME)
    tf_f = add_textbox(slide, Inches(0.88), Inches(6.02), Inches(11.65), Inches(0.72), anchor=MSO_ANCHOR.MIDDLE)
    p_f = tf_f.paragraphs[0]

    def f_run(txt: str, *, bold: bool = False, italic: bool = False, sub: bool = False, color: RGBColor = COLOR_TEXT_MAIN, size: float = 10.8) -> None:
        r = p_f.add_run()
        r.text = txt
        set_run_font(r, size, bold=bold, italic=italic, color=color, subscript=sub)

    f_run("CRI(t) v2:  ", bold=True, color=COLOR_FLAME, size=10.2)
    f_run("CRI(t) = max(C", bold=True, italic=True)
    f_run("sev", bold=True, sub=True)
    f_run("(t), 0,40·max(0, −S", italic=True)
    f_run("ABSA", sub=True)
    f_run("(t)) + 0,25·min(1; N", italic=True)
    f_run("повт", sub=True)
    f_run("(t)/3) + 0,20·min(1; T", italic=True)
    f_run("wait", sub=True)
    f_run("(t)/(2·T", italic=True)
    f_run("SLA", sub=True)
    f_run(")) + 0,15·E", italic=True)
    f_run("prior", sub=True)
    f_run(")", italic=True)

    add_para_text(
        tf_f,
        "GFS = 0,50·max m_k + 0,50·mean m_k  •  Зоны: < 0,40 (ИИ) | [0,40; 0,70) (СПиР) | ≥ 0,70 (DM)  •  MDP: политика π_CRI(s_t)",
        9.2,
        space_before_pt=2,
        bold=True,
        color=COLOR_TEXT_MUTED,
    )


def build_slide_6(prs: Presentation, blank_layout: Any, m: dict[str, Any]) -> None:
    """Слайд 6 — Открытый MVP-прототип: Transactional Outbox, Guardrails, CPU vs LLM и выбор моделей."""
    cjm = m["cjm_benchmark"]
    gp = m["guardrails_privacy_benchmark"]
    hub = m["pms_hub_benchmark"]
    odata = hub["odata_1c_outage_test"]
    fias = hub["opera_fias_ack_drop_test"]
    barrier = hub["pre_checkout_barrier_test"]
    gpu = m["finance"]["gpu_tokenomics"]

    slide = prs.slides.add_slide(blank_layout)
    add_rect(slide, 0, 0, SLIDE_W, SLIDE_H, COLOR_CANVAS)
    add_header(
        slide,
        "Открытый MVP-прототип • github.com/kkonstantin08/cosmos-ai-concierge",
        "Transactional Outbox,",
        "Guardrails и выбор LLM.",
        "FastAPI + SQLite + Pydantic v2, суверенный инференс Qwen 2.5 / GigaChat и раздельный профиль нагрузки 2,18 млн вызов./мес.",
    )
    add_footer(slide, 6)

    # Слева снимок MVP (fig5_mvp_dashboard.png)
    add_card(slide, Inches(0.65), Inches(1.40), Inches(7.55), Inches(5.36))
    add_fitted_picture(slide, FIGURES_DIR / "fig5_mvp_dashboard.png", Inches(0.77), Inches(1.50), Inches(7.31), Inches(4.82))
    tf_cap = add_textbox(slide, Inches(0.77), Inches(6.38), Inches(7.31), Inches(0.28))
    add_para_text(
        tf_cap,
        "Рисунок 4 — Снимок верифицированного прогона прототипа Cosmos Hospitality Hub MVP",
        8.8,
        first=True,
        bold=True,
        color=COLOR_TEXT_MUTED,
        align=PP_ALIGN.CENTER,
    )

    # Справа 3 инженерные карточки
    mvp_cards = [
        (
            "01 / TRANSACTIONAL OUTBOX (ИМИТАЦИЯ PMS)",
            "1С OData v3 + Opera FIAS PI (моки)",
            f"На имитации PMS: Read-before-Retry даёт {odata['duplicate_charges']} дублей за {odata['repeat_clicks']} повтора (FIAS ACK drop={fias['duplicate_charges']}). "
            f"Барьер выезда: {barrier['blocked_status_code']} → {barrier['final_status_code']}.",
            COLOR_FLAME,
            Inches(1.40),
            Inches(1.48),
        ),
        (
            "02 / GUARDRAILS & ВЫБОР LLM",
            f"{gp['passed_cases']}/{gp['total_cases']} (100%) • Qwen 2.5 / GigaChat 3.1",
            f"Pydantic v2 + Inventory Check (стоп-лист {gp['stoplist_blocked']}, аллергены {gp['allergen_conflicts_blocked']}, цены {gp['price_overrides_blocked']}, ПДн {gp['pii_entities_masked']}/{gp['pii_entities_total']}). "
            "Локально: Qwen 2.5 14B/32B (Apache 2.0), GigaChat-3.1-Lightning (10B) / 20B-A3B (MIT); план замен под vLLM+Outlines.",
            COLOR_GREEN,
            Inches(2.98),
            Inches(1.86),
        ),
        (
            "03 / CPU-СКОРИНГ ПРАВИЛ VS LLM",
            f"CPU (1 машина): p50={fmt_ru(cjm['latency_ms']['p50'], 2)}, p95={fmt_ru(cjm['latency_ms']['p95'], 2)} мс",
            f"Арифметика/regex на одной машине (Guardrails p95 = {fmt_ru(gp['latency_ms']['p95'], 2)} мс) отдельно от LLM (~650–850 мс). "
            f"Нагрузка: {fmt_ru(gpu['occupied_rooms_daily'], 0)} × 6,0 × {fmt_ru(gpu['turns_per_contact'], 1)} репл. × 0,40 × 30,42 × 1,15 = {fmt_ru(gpu['total_api_calls_per_month'] / 1e6, 2)} млн/мес. (запас на 100% ном.).",
            COLOR_BLUE,
            Inches(4.94),
            Inches(1.82),
        ),
    ]
    for badge, title, desc, col, y, h in mvp_cards:
        add_card(slide, Inches(8.40), y, Inches(4.283), h, accent_left=col)
        tf = add_textbox(slide, Inches(8.60), y + Inches(0.11), Inches(3.92), h - Inches(0.20))
        add_para_text(tf, badge, 8.4, first=True, bold=True, color=col)
        add_para_text(tf, title, 11.4, space_before_pt=2, bold=True)
        add_para_text(tf, desc, 8.4, space_before_pt=4, line_spacing=1.15, color=COLOR_TEXT_MUTED)


def build_slide_7(prs: Presentation, blank_layout: Any, m: dict[str, Any]) -> None:
    """Слайд 7 — Правовой комплаенс 2026 и Zero-Biometric Edge CV (fig3_zero_biometric_cv.png)."""
    cv = m["edge_cv_benchmark"]
    slide = prs.slides.add_slide(blank_layout)
    add_rect(slide, 0, 0, SLIDE_W, SLIDE_H, COLOR_CANVAS)
    add_header(
        slide,
        "Правовой комплаенс 2026 • 152-ФЗ, 572-ФЗ, ПП РФ № 1912, РКН № 140",
        "Zero-Biometric Edge CV и",
        "разделение контуров.",
        "Контур спроектирован так, чтобы не обрабатывать биометрические ПДн в смысле 572-ФЗ; сверка личности разделена по ПП РФ № 1912.",
    )
    add_footer(slide, 7)

    # Верхняя широкая карточка с fig3_zero_biometric_cv.png
    add_card(slide, Inches(0.65), Inches(1.40), Inches(12.033), Inches(3.15))
    add_fitted_picture(slide, FIGURES_DIR / "fig3_zero_biometric_cv.png", Inches(0.80), Inches(1.48), Inches(11.733), Inches(2.68))
    tf_cap = add_textbox(slide, Inches(0.80), Inches(4.22), Inches(11.733), Inches(0.25))
    add_para_text(
        tf_cap,
        "Доп. схема (репозиторий) — Контур небиометрической видеоаналитики Zero-Biometric Edge CV и разграничение контуров по ПП РФ № 1912",
        8.6,
        first=True,
        bold=True,
        color=COLOR_TEXT_MUTED,
        align=PP_ALIGN.CENTER,
    )

    # Нижние 3 контура комплаенса
    contours = [
        (
            "01 / EDGE CV В RAM /DEV/SHM (572-ФЗ)",
            f"TTL < {int(cv['max_frame_lifetime_threshold_ms'])} мс • {cv['disk_bytes_written']} байт на диске",
            f"Спроектирован так, чтобы не обрабатывать биометрические ПДн (572-ФЗ). На синтетических кадрах в MVP (вычитание фона, без YOLO; измерено на одной машине): "
            f"max = {fmt_ru(cv['max_frame_lifetime_ms'], 2)} мс, 0 биовекторов, калибровка {cv['exact_matches_0_to_15']}/{cv['total_calibration_frames']}.",
            COLOR_GREEN,
        ),
        (
            "02 / СВЕРКА ЛИЧНОСТИ НА КИОСКЕ (ПП РФ № 1912)",
            "ЕБС / Госуслуги (резерв: видеооператор)",
            "ПП РФ от 27.11.2025 № 1912: идентификация при заселении через ЕБС/Госуслуги, при отсутствии — через резервный 5-сек. видеозвонок оператору СПиР; учет МВД (713 / 109-ФЗ).",
            COLOR_FLAME,
        ),
        (
            "03 / REDACTIONGATEWAY & ROOMSESSIONFLUSH",
            "Приказ РКН № 140 • 152-ФЗ • 323-ФЗ • 402-ФЗ",
            "Обезличивание по Приказу РКН от 19.06.2025 № 140 (ГОСТ «Кузнечик»), редирект меджалоб в ГК «МЕДСИ» (ст. 10 152-ФЗ / 323-ФЗ) и очистка ключей при выезде (402-ФЗ).",
            COLOR_BLUE,
        ),
    ]
    for idx, (badge, title, desc, col) in enumerate(contours):
        x = Inches(0.65) + idx * Inches(4.10)
        add_card(slide, x, Inches(4.70), Inches(3.83), Inches(2.08), accent_top=col)
        tf = add_textbox(slide, x + Inches(0.20), Inches(4.84), Inches(3.43), Inches(1.84))
        add_para_text(tf, badge, 8.3, first=True, bold=True, color=col)
        add_para_text(tf, title, 10.6, space_before_pt=3, bold=True)
        add_para_text(tf, desc, 8.8, space_before_pt=4, line_spacing=1.15, color=COLOR_TEXT_MUTED)


def build_slide_8(prs: Presentation, blank_layout: Any, m: dict[str, Any]) -> None:
    """Слайд 8 — Эконометрика, пересчитанные сценарии С1–С3 и Smart HVAC как расширение (fig4_financial_dynamics.png)."""
    fin = m["finance"]
    s1 = fin["scenarios"]["s1"]
    s2 = fin["scenarios"]["s2"]
    s3 = fin["scenarios"]["s3"]
    hvac = fin["hvac_model"]
    params = fin["parameters"]
    rep = fin["drivers"]["reputation_anderson"]
    lab = fin["drivers"]["labor_and_turnover"]
    gpu = fin["gpu_tokenomics"]
    partners_data = fin["partner_synergy"]
    sens_pd = fin["sensitivity"]["p_detect"]
    sens_s2_kru = fin["sensitivity"]["s2"]["0.25"]["0.18"]
    sens_comm = fin["sensitivity"]["commercial_stress"]["ota_012_anc_050_zero_gri"]

    slide = prs.slides.add_slide(blank_layout)
    add_rect(slide, 0, 0, SLIDE_W, SLIDE_H, COLOR_CANVAS)
    add_header(
        slide,
        f"Эконометрика (Anderson) • {fin['accounting_standard']} • adoption {int(params['guest_adoption_rate']*100)}%, p_detect = 0,50 (цель Фазы 1), WACC = {int(params['discount_rate'] * 100)}%",
        "Финансовая модель и",
        "Smart HVAC.",
        f"ΔGRI +{fmt_ru(rep['delta_gri_pp'], 2)} п.п. • {fmt_ru(lab['fte_saved'], 1)} FTE (остаток штата {int(round(lab['remaining_headcount']))} чел.) • −{int(round(params['overlap_haircut']*100))}% overlap_haircut • HVAC: ~{fmt_ru(hvac['net_savings_mln'], 1)} млн/г., ~{fmt_ru(hvac['payback_years'], 1)} года.",
    )
    add_footer(slide, 8)

    # Верхний блок с графиком fig4_financial_dynamics.png
    add_card(slide, Inches(0.65), Inches(1.38), Inches(12.033), Inches(3.20))
    add_fitted_picture(slide, FIGURES_DIR / "fig4_financial_dynamics.png", Inches(0.80), Inches(1.45), Inches(11.733), Inches(2.76))
    tf_cap = add_textbox(slide, Inches(0.80), Inches(4.26), Inches(11.733), Inches(0.24))
    add_para_text(
        tf_cap,
        "Рисунок 3 — Финансовая динамика пофазного внедрения (36 мес.) и структура прироста EBITDA Cosmos HG",
        9.0,
        first=True,
        bold=True,
        color=COLOR_TEXT_MUTED,
        align=PP_ALIGN.CENTER,
    )

    # Нижние 3 карточки сценариев строго из metrics_summary.json
    scenarios_cards = [
        (
            f"СЦЕНАРИЙ 1 • IT CORE ({fmt_ru(s1['capex_mln'], 2)} МЛН ₽)",
            f"Net CF: +{fmt_ru(s1['net_cf_runrate_mln'], 2)} млн ₽/год",
            f"CAPEX: {fmt_ru(s1['capex_mln'], 2)} млн • OPEX: {fmt_ru(s1['opex_mln'], 2)} млн ({fmt_ru(gpu['cloud_annual_mln'], 2)} + {fmt_ru(s1['opex_breakdown_mln']['platform_support_24_7'], 2)})\n"
            f"Окупаемость: {fmt_ru(s1['payback_calendar_months'], 1)} {fmt_payback_band_ru(s1['assumption_band'])} мес. • IRR: {fmt_ru(s1['irr_annual_pct'], 1)}% {fmt_irr_band_ru(s1['assumption_band'])}\n"
            f"NPV: {fmt_band_int_ru(s1['assumption_band'])} млн (база {fmt_ru(s1['npv_3y_mln'], 1)}; NPV > 0 уже при ΔGRI = 0)\n"
            f"p_detect=0,25: +{fmt_ru(sens_pd['s1']['0.25']['npv_3y_mln'], 1)} • Стресс ОТА/допр.: +{fmt_ru(sens_comm['s1']['npv_3y_mln'], 1)} (песс. −13)",
            COLOR_BLUE,
        ),
        (
            f"СЦЕНАРИЙ 2 • ЯДРО + КИОСКИ + HVAC ({fmt_ru(hvac['eligible_rooms'], 0)} Н.)",
            f"Net CF: +{fmt_ru(s2['net_cf_runrate_mln'], 2)} млн ₽/год",
            f"CAPEX: {fmt_ru(s2['capex_mln'], 2)} млн • OPEX: {fmt_ru(s2['opex_mln'], 2)} млн ₽/год • −{fmt_ru(hvac['co2_total_tons'], 0)} т CO₂\n"
            f"Окупаемость: {fmt_ru(s2['payback_calendar_months'], 1)} {fmt_payback_band_ru(s2['assumption_band'])} мес. • IRR: {fmt_ru(s2['irr_annual_pct'], 1)}% {fmt_irr_band_ru(s2['assumption_band'])}\n"
            f"NPV: {fmt_band_int_ru(s2['assumption_band'])} млн (база {fmt_ru(s2['npv_3y_mln'], 1)})\n"
            f"p_detect=0,25: +{fmt_ru(sens_pd['s2']['0.25']['npv_3y_mln'], 1)} ≈ k_RU = 0,25 ({fmt_ru(sens_s2_kru['npv_3y_mln'], 1)}) • Комб. стресс: {fmt_ru(sens_comm['s2']['npv_3y_mln'], 1)}",
            COLOR_GOLD,
        ),
        (
            "СЦЕНАРИЙ 3 • HOLDING + 12× L40S + ПАРТНЕРЫ",
            f"Net CF: +{fmt_ru(s3['net_cf_runrate_mln'], 2)} млн ₽/год",
            f"CAPEX: {fmt_ru(s3['capex_mln'], 2)} млн • OPEX: {fmt_ru(s3['opex_mln'], 2)} млн (12× L40S −{fmt_ru(gpu['annual_opex_savings_mln'], 2)} млн)\n"
            f"Окупаемость: {fmt_ru(s3['payback_calendar_months'], 1)} {fmt_payback_band_ru(s3['assumption_band'])} мес. • IRR: {fmt_ru(s3['irr_annual_pct'], 1)}% {fmt_irr_band_ru(s3['assumption_band'])}\n"
            f"NPV: {fmt_band_int_ru(s3['assumption_band'])} млн (база {fmt_ru(s3['npv_3y_mln'], 1)}) • GMV {fmt_ru(s3['partner_ecosystem_gmv_mln'], 1)} млн\n"
            f"p_detect=0,25: +{fmt_ru(sens_pd['s3']['0.25']['npv_3y_mln'], 1)} • Комб. стресс: {fmt_ru(sens_comm['s3']['npv_3y_mln'], 1)} → старт с С1",
            COLOR_FLAME,
        ),
    ]
    for idx, (badge, headline, body, col) in enumerate(scenarios_cards):
        x = Inches(0.65) + idx * Inches(4.10)
        add_card(slide, x, Inches(4.70), Inches(3.83), Inches(2.10), accent_top=col)
        tf = add_textbox(slide, x + Inches(0.16), Inches(4.80), Inches(3.51), Inches(1.94))
        add_para_text(tf, badge, 7.8, first=True, bold=True, color=col)
        add_para_text(tf, headline, 11.0, space_before_pt=2, bold=True)
        add_para_text(tf, body, 7.7, space_before_pt=4, line_spacing=1.13, color=COLOR_TEXT_MUTED)


def build_slide_9(prs: Presentation, blank_layout: Any, m: dict[str, Any]) -> None:
    """Слайд 9 — Дорожная карта масштабирования (18 мес., 44 отеля), расширения и методика SCM."""
    fin = m["finance"]
    phases = fin["roadmap_phases"]
    partners_data = fin["partner_synergy"]
    partners = partners_data["partners"]
    base = fin["cosmos_2025"]
    s1 = fin["scenarios"]["s1"]

    slide = prs.slides.add_slide(blank_layout)
    add_rect(slide, 0, 0, SLIDE_W, SLIDE_H, COLOR_CANVAS)
    add_header(
        slide,
        f"Масштабирование Stage-Gate • {base['hotels']} отеля, {fmt_ru(base['rooms'], 0)} номеров",
        "Дорожная карта 18 мес. и",
        "партнерская экосистема.",
        f"Ядро С1 (IT Core, CAPEX {fmt_ru(s1['capex_mln'], 2)} млн ₽) → прикладные расширения (киоски, Smart HVAC, Club 2.0); пилот оценивается методикой SCM.",
    )
    add_footer(slide, 9)

    # Верхний ряд: 4 фазы Stage-Gate строго из roadmap_phases
    for idx, ph in enumerate(phases):
        x = Inches(0.65) + idx * Inches(3.04)
        add_card(slide, x, Inches(1.44), Inches(2.90), Inches(2.60), accent_left=(COLOR_FLAME if idx == 3 else None))
        add_rect(slide, x, Inches(1.44), Inches(2.90), Inches(0.05), COLOR_FLAME if idx in (1, 3) else COLOR_BLUE)

        tf = add_textbox(slide, x + Inches(0.18), Inches(1.60), Inches(2.54), Inches(2.32))
        add_para_text(tf, f"ФАЗА {ph['phase']} • МЕС. {ph['months']}", 9.0, first=True, bold=True, color=COLOR_FLAME)
        short_name = ph["name"].split(": ", 1)[1] if ": " in ph["name"] else ph["name"]
        add_para_text(tf, short_name.upper(), 11.0, space_before_pt=3, bold=True)
        add_para_text(
            tf,
            f"+{ph['hotels_added']} отелей (всего {ph['cumulative_hotels']}) • {fmt_ru(ph['cumulative_rooms'], 0)} н.",
            9.5,
            space_before_pt=4,
            bold=True,
            color=COLOR_GREEN,
        )
        add_para_text(tf, ph["deliverables"], 8.8, space_before_pt=5, line_spacing=1.18, color=COLOR_TEXT_MUTED)
        add_para_text(
            tf,
            f"CAPEX: {fmt_ru(ph['capex_mln'], 1)} млн ₽ (накопл. {fmt_ru(ph['cumulative_capex_mln'], 1)})",
            9.0,
            space_before_pt=8,
            bold=True,
            color=COLOR_TEXT_MAIN,
        )

    # Нижний ряд: 4 партнерских кейса + плашка Ядро С1 -> Расширения & методика SCM
    for idx, pt_item in enumerate(partners):
        x = Inches(0.65) + idx * Inches(3.04)
        add_card(slide, x, Inches(4.22), Inches(2.90), Inches(1.65), fill_color=COLOR_CARD)
        tf = add_textbox(slide, x + Inches(0.18), Inches(4.36), Inches(2.54), Inches(1.40))
        partner_label = pt_item["partner"]
        add_para_text(tf, partner_label.upper(), 9.5, first=True, bold=True, color=COLOR_FLAME)
        add_para_text(
            tf,
            f"GMV {fmt_ru(pt_item['gmv_mln'], 1)} млн ₽ • EBITDA +{fmt_ru(pt_item['cosmos_ebitda_mln'], 1)} млн ₽",
            9.5,
            space_before_pt=4,
            bold=True,
        )
        add_para_text(tf, pt_item["segment"], 8.8, space_before_pt=4, line_spacing=1.18, color=COLOR_TEXT_MUTED)

    add_card(
        slide,
        Inches(0.65),
        Inches(6.02),
        Inches(12.033),
        Inches(0.76),
        fill_color=COLOR_CARD_SUBTLE,
        accent_left=COLOR_BLUE,
    )
    tf_rec = add_textbox(slide, Inches(0.90), Inches(6.12), Inches(11.55), Inches(0.58))
    add_para_text(
        tf_rec,
        f"ЯДРО С1 → РАСШИРЕНИЯ И МЕТОДИКА ПИЛОТНОЙ ОЦЕНКИ (GMV {fmt_ru(partners_data['partner_ecosystem_gmv_mln'], 1)} МЛН ₽/ГОД)",
        8.8,
        first=True,
        bold=True,
        color=COLOR_BLUE,
    )
    add_para_text(
        tf_rec,
        "Старт с ядра С1 (IT Core) и последующее подключение расширений (киоски, Smart HVAC, Cosmos Club 2.0 с контекстным ранжированием по фазе CJM); "
        "методика будущего пилота Фазы 1 использует синтетический контроль SCM (Abadie et al.).",
        9.2,
        space_before_pt=2,
        color=COLOR_TEXT_MAIN,
    )


def build_slide_10(prs: Presentation, blank_layout: Any, m: dict[str, Any]) -> None:
    """Слайд 10 — ЗАКЛЮЧЕНИЕ, 5 выводов под 5 задач и ключевые источники (пп. 1.4 и 1.5 Приложения № 3)."""
    cjm = m["cjm_benchmark"]
    ho = m["holdout_benchmark"]
    ho_v2 = ho["models"]["cri_v2_frozen"]
    ho_lr = ho["models"]["tfidf_logreg"]
    mc_lr = ho["comparisons"]["mcnemar_vs_tfidf_logreg"]
    gp = m["guardrails_privacy_benchmark"]
    cv = m["edge_cv_benchmark"]
    fin = m["finance"]
    s1 = fin["scenarios"]["s1"]
    s2 = fin["scenarios"]["s2"]
    s3 = fin["scenarios"]["s3"]
    hvac = fin["hvac_model"]
    lab = fin["drivers"]["labor_and_turnover"]

    slide = prs.slides.add_slide(blank_layout)
    add_rect(slide, 0, 0, SLIDE_W, SLIDE_H, COLOR_CANVAS)
    add_header(
        slide,
        "Заключение • Пп. 1.4 и 1.5 Приложения № 3",
        "Заключение и",
        "ключевые выводы.",
        "Все 5 задач исследования доведены до проверяемого открытого MVP-стенда, честного hold-out и модели USALI 12th.",
    )
    add_footer(slide, 10)

    # Левая колонка: 5 итоговых выводов к 5 задачам
    add_card(slide, Inches(0.65), Inches(1.40), Inches(7.35), Inches(5.38), accent_left=COLOR_FLAME)
    tf_concl = add_textbox(slide, Inches(0.88), Inches(1.52), Inches(6.92), Inches(5.16))
    add_para_text(tf_concl, "КЛЮЧЕВЫЕ ВЫВОДЫ ПО 5 ЗАДАЧАМ ИССЛЕДОВАНИЯ", 9.6, first=True, bold=True, color=COLOR_FLAME)

    conclusions = [
        (
            f"1. MDP, CRI(t) v2 и GFS: функц. тест ({cjm['dataset_size']} д.): {fmt_ru(cjm['zone_accuracy_v1_pct'], 0)}% → {fmt_ru(cjm['zone_accuracy_v2_pct'], 0)}%, "
            f"{cjm['emergency_caught_v2']}/{cjm['emergency_count']} аварий (CPU p50 = {fmt_ru(cjm['latency_ms']['p50'], 2)} мс на 1 машине); "
            f"отложенный hold-out (N={ho['dataset_size']}, {ho['frozen_tag']}, κ=Н/Д): recall {fmt_ru(ho_v2['emergency_recall_pct'], 1)}% {fmt_ci_ru(ho_v2['emergency_recall_wilson_95'])} ({ho_v2['emergency_caught']}/17) "
            f"vs {fmt_ru(ho_lr['emergency_recall_pct'], 1)}% {fmt_ci_ru(ho_lr['emergency_recall_wilson_95'])} ({ho_lr['emergency_caught']}/17) у TF-IDF+LR+метаданные "
            f"(зоны {fmt_ru(ho_v2['zone_accuracy_pct'], 1)}% vs {fmt_ru(ho_lr['zone_accuracy_pct'], 1)}%, Зона 2: 1/27); 0/10 VIP FP следствие низкого отклика → RuBERT/LLM и CRI v2.1."
        ),
        (
            f"2. Отказоустойчивая архитектура и LLM: двухуровневый контур (Qwen 2.5 14B/32B Apache 2.0 / GigaChat-3.1-Lightning и 20B-A3B MIT под vLLM+Outlines), "
            f"Outbox (0 дублей на имитации PMS 1С OData v3 / Opera FIAS PI, 409 → 200) и {gp['passed_cases']}/{gp['total_cases']} Guardrails."
        ),
        (
            f"3. Правовой комплаенс РФ: 152/323-ФЗ, Приказ РКН № 140 ({gp['pii_entities_masked']}/{gp['pii_entities_total']} ПДн, МЕДСИ, RoomSessionFlush), "
            f"ПП РФ № 1912 на киоске; Edge CV (на синтетических кадрах в RAM, без YOLO, 1 машина): 0 Б, max {fmt_ru(cv['max_frame_lifetime_ms'], 2)} мс < {int(cv['max_frame_lifetime_threshold_ms'])} мс."
        ),
        (
            f"4. Расширения ядра: Smart HVAC на {fmt_ru(hvac['eligible_rooms'], 0)} пригодных н. (чистая экономия ~{fmt_ru(hvac['net_savings_mln'], 1)} млн ₽/год, "
            f"окуп. ~{fmt_ru(hvac['payback_years'], 1)} года, −{fmt_ru(hvac['co2_total_tons'], 0)} т CO₂/год) и брокер Cosmos Club 2.0 (партнерский GMV {fmt_ru(s3['partner_ecosystem_gmv_mln'], 1)} млн ₽/год)."
        ),
        (
            f"5. Экономика USALI 12th и методика SCM: при adoption 35%, −15% haircut, {fmt_ru(lab['fte_saved'], 1)} FTE (остаток штата {int(round(lab['remaining_headcount']))} чел.): "
            f"NPV за 36 мес. — {fmt_band_int_ru(s1['assumption_band'])} млн (С1), {fmt_band_int_ru(s2['assumption_band'])} млн (С2) и {fmt_band_int_ru(s3['assumption_band'])} млн ₽ (С3); "
            "при стрессе (ОТА 0,12, допр. ×0,50, ΔGRI=0) С1 сохраняет +10,6 млн (старт с С1); пилот по методике SCM."
        ),
    ]
    for item in conclusions:
        add_para_text(tf_concl, item, 8.4, space_before_pt=5, line_spacing=1.13, color=COLOR_TEXT_MAIN)

    # Правая колонка: Апробация, ссылки и Ключевые источники
    add_card(slide, Inches(8.20), Inches(1.40), Inches(4.483), Inches(2.04), fill_color=COLOR_CARD_DARK, border_color=COLOR_CARD_DARK)
    tf_ap = add_textbox(slide, Inches(8.40), Inches(1.50), Inches(4.10), Inches(1.86))
    add_para_text(tf_ap, f"АПРОБАЦИЯ И КОД (ТЕГ {ho['frozen_tag'].upper()})", 8.8, first=True, bold=True, color=COLOR_FLAME)
    add_para_text(
        tf_ap,
        "• 133 автотеста pytest (-W error) • 0 дублей Outbox\n"
        f"• Hold-out N={ho['dataset_size']} • 14/14 Guardrails • 0 Б видео",
        8.8,
        space_before_pt=4,
        line_spacing=1.18,
        bold=True,
        color=COLOR_WHITE,
    )
    p_repo10 = tf_ap.add_paragraph()
    p_repo10.space_before = Pt(5)
    p_repo10.line_spacing = 1.12
    r_r10 = p_repo10.add_run()
    r_r10.text = GITHUB_REPO_URL
    r_r10.hyperlink.address = GITHUB_REPO_URL
    set_run_font(r_r10, 8.4, bold=True, color=RGBColor(253, 186, 116))

    p_pages10 = tf_ap.add_paragraph()
    p_pages10.space_before = Pt(3)
    p_pages10.line_spacing = 1.12
    r_p10 = p_pages10.add_run()
    r_p10.text = GITHUB_PAGES_URL
    r_p10.hyperlink.address = GITHUB_PAGES_URL
    set_run_font(r_p10, 8.4, bold=True, color=RGBColor(147, 197, 253))

    add_card(slide, Inches(8.20), Inches(3.56), Inches(4.483), Inches(3.22), accent_top=COLOR_BLUE)
    tf_src = add_textbox(slide, Inches(8.38), Inches(3.68), Inches(4.14), Inches(3.04))
    add_para_text(tf_src, "КЛЮЧЕВЫЕ ИСТОЧНИКИ (П. 1.5)", 8.8, first=True, bold=True, color=COLOR_BLUE)
    sources = [
        "1. 152-ФЗ (ред. 08.08.2024 № 233-ФЗ), КоАП (30.11.2024 № 420-ФЗ), 323/402/572-ФЗ.",
        "2. ПП РФ от 27.11.2025 № 1912 (0001202511300001); Приказ РКН № 140 (0001202508010002).",
        "3. Пресс-релиз Cosmos HG / АФК «Система» (cosmosgroup.ru, 15.04.2026: 20,9 млрд ₽).",
        "4. USALI 12th (HFTP, 2024); Anderson C. K. (Cornell CHR, 2012, P. 6–11).",
        "5. de Matos (2007); Choi et al. (2021, JSR); Willard & Louf (2023, Outlines).",
        "6. Hospitality Tech (Rose: +30% трат — наблюдаемая корреляция); Abadie (2010, SCM).",
    ]
    for src in sources:
        add_para_text(tf_src, src, 8.1, space_before_pt=4, line_spacing=1.13, color=COLOR_TEXT_MUTED)


def create_presentation(output_path: Path = OUTPUT_PATH) -> Path:
    """Собирает 10-слайдовую презентацию PowerPoint из единого источника metrics_summary.json."""
    metrics = load_metrics()
    prs = Presentation()
    prs.slide_width = SLIDE_W
    prs.slide_height = SLIDE_H
    blank_layout = prs.slide_layouts[6]

    build_slide_1(prs, blank_layout, metrics)
    build_slide_2(prs, blank_layout, metrics)
    build_slide_3(prs, blank_layout, metrics)
    build_slide_4(prs, blank_layout, metrics)
    build_slide_5(prs, blank_layout, metrics)
    build_slide_6(prs, blank_layout, metrics)
    build_slide_7(prs, blank_layout, metrics)
    build_slide_8(prs, blank_layout, metrics)
    build_slide_9(prs, blank_layout, metrics)
    build_slide_10(prs, blank_layout, metrics)

    output_path.parent.mkdir(parents=True, exist_ok=True)
    prs.save(str(output_path))
    print(f"Presentation saved successfully to {output_path} ({len(prs.slides)} slides)")
    return output_path


if __name__ == "__main__":
    create_presentation()
