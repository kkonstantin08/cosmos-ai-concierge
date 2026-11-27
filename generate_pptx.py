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

ROOT_DIR = Path(__file__).resolve().parent
METRICS_PATH = ROOT_DIR / "mvp" / "artifacts" / "metrics_summary.json"
FIGURES_DIR = ROOT_DIR / "mvp" / "artifacts" / "figures"
OUTPUT_PATH = ROOT_DIR / "Презентация_ИИ_Консьерж_Cosmos_2026.pptx"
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
    """Форматирует число в русском стандарте с пробелами разрядов и запятой."""
    return f"{value:,.{decimals}f}".replace(",", " ").replace(".", ",")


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
    slide = prs.slides.add_slide(blank_layout)
    add_rect(slide, 0, 0, SLIDE_W, SLIDE_H, COLOR_CANVAS)
    add_header(
        slide,
        "План защиты • Регламент: 10 минут (2 + 3 + 3 + 2)",
        "План доклада и",
        "постановка задачи.",
        "Сквозная связка: Проблема HoReCa → CJM & CRI v2 → Суверенный стек & ПП № 1912 → Экономика USALI 12th & Выводы.",
    )
    add_footer(slide, 2)

    blocks = [
        (
            "01",
            "Проблема HoReCa и постановка задачи",
            "Дефицит персонала СПиР 25–35%, текучесть 70–80% (замена портье 302 тыс. ₽), уход зарубежных PMS "
            "и ужесточение 152-ФЗ / 572-ФЗ / ПП РФ № 1912 / 420-ФЗ.",
            "2 МИН",
        ),
        (
            "02",
            "Психология CJM, формула CRI v2 и MVP-стенд",
            "Защита от «Double Deviation» (de Matos, Choi et al.), формула CRI(t) v2, абляция на 100 диалогах "
            "и верифицированный прототип FastAPI + Transactional Outbox + Guardrails.",
            "3 МИН",
        ),
        (
            "03",
            "Суверенный стек, 12× L40S и Zero-Biometric CV",
            "4-слойная архитектура (Kafka, Qdrant, 1С OData v3 / Opera FIAS / iiko), контур очередей в RAM "
            "/dev/shm (TTL < 66 мс, 0 байт на диске) и разграничение по ПП РФ № 1912.",
            "3 МИН",
        ),
        (
            "04",
            "Эконометрика USALI 12th, Roadmap и выводы",
            "Модель Андерсона + Smart HVAC (-2 656 т CO₂/год), 3 сценария (Сц. 1–3), дорожная карта на "
            f"{base['hotels']} отеля ({fmt_ru(base['rooms'], 0)} н.) и итоговые выводы.",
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
            f"Текучесть линейных смен достигает 70–80% в год. Прямая стоимость найма и адаптации одного портье — {fmt_ru(labor['replacement_cost_rub'] / 1000.0, 0)} тыс. ₽.",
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
        "без эффекта «Double Deviation», с детерминированной интеграцией PMS и 100% правовым комплаенсом.",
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
            "RedactionGateway маскирует ПДн до LLM (152-ФЗ / РКН № 140); Kafka разделяет потоки CJM и CV.",
            COLOR_BLUE,
        ),
        (
            "03 / ИИ-ЯДРО (ЦОД MWS)",
            f"{gpu['gpu_count']}× L40S N+1 + RAG Qdrant",
            f"3 сервера ({gpu['active_gpus']} Active + {gpu['standby_gpus']} Standby), Outlines JSON-схемы и изоляция по hotel_id.",
            COLOR_GREEN,
        ),
        (
            "04 / HOSPITALITY HUB",
            "PMS, F&B и Smart HVAC",
            "1С:Отель OData v3, Opera FIAS, TravelLine, iiko через Transactional Outbox + KNX/BACnet.",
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
    """Слайд 5 — Психология сервиса, CRI(t) v2 и абляция на 100 диалогах (fig1_hitl_ablation.png)."""
    cjm = m["cjm_benchmark"]
    slide = prs.slides.add_slide(blank_layout)
    add_rect(slide, 0, 0, SLIDE_W, SLIDE_H, COLOR_CANVAS)
    add_header(
        slide,
        "Психология сервиса и маршрутизация Human-in-the-Loop",
        "CRI(t) v2 и абляция на",
        f"{cjm['dataset_size']} диалогах.",
        "Отказ от псевдоантропоморфизма (Mori, Gray & Wegner) и учет de Matos (2007) + Choi, Mattila & Bolton (2021, JSR).",
    )
    add_footer(slide, 5)

    # Левая колонка: научная мотивация + ключевые цифры абляции
    add_card(slide, Inches(0.65), Inches(1.42), Inches(4.55), Inches(4.42), accent_left=COLOR_FLAME)
    tf_l = add_textbox(slide, Inches(0.88), Inches(1.56), Inches(4.15), Inches(4.15))
    add_para_text(tf_l, "ПСИХОЛОГИЯ И ИЕРАРХИЯ ЗОН", 9.0, first=True, bold=True, color=COLOR_FLAME)
    add_para_text(
        tf_l,
        "Вмешательство человека сглаживает сбои автономного ИИ и предотвращает отток от «Double Deviation» (de Matos 2007; Choi et al. 2021).",
        9.5,
        space_before_pt=5,
        line_spacing=1.18,
        color=COLOR_TEXT_MUTED,
    )
    add_para_text(
        tf_l,
        "• Зона 1 (CRI < 0,40): Автономный ИИ (45/100)\n"
        "• Зона 2 (0,40 ≤ CRI < 0,70): Ко-пилот СПиР (30/100)\n"
        "• Зона 3 (CRI ≥ 0,70): Duty Manager (25/100)",
        9.5,
        space_before_pt=7,
        line_spacing=1.2,
        bold=True,
    )
    add_para_text(tf_l, f"АБЛЯЦИЯ v1 → v2 (N = {cjm['dataset_size']} ДИАЛОГОВ)", 9.0, space_before_pt=12, bold=True, color=COLOR_FLAME)
    add_para_text(
        tf_l,
        f"• Точность зонирования: {fmt_ru(cjm['zone_accuracy_v1_pct'], 0)}% → {fmt_ru(cjm['zone_accuracy_v2_pct'], 0)}%\n"
        f"• Перехват аварий (Зона 3): {cjm['emergency_caught_v2']}/{cjm['emergency_count']} (было {cjm['emergency_caught_v1']}/{cjm['emergency_count']})\n"
        f"• Ложные VIP-эскалации: {cjm['vip_false_escalations_v1']}/{cjm['vip_neutral_total']} (25%) → {cjm['vip_false_escalations_v2']}/{cjm['vip_neutral_total']} (0%)\n"
        f"• Точность аспектов ABSA: {fmt_ru(cjm['aspect_accuracy_pct'], 0)}%",
        9.8,
        space_before_pt=5,
        line_spacing=1.22,
        bold=True,
        color=COLOR_GREEN,
    )

    # Правая колонка: fig1_hitl_ablation.png
    add_card(slide, Inches(5.40), Inches(1.42), Inches(7.283), Inches(4.42))
    add_fitted_picture(slide, FIGURES_DIR / "fig1_hitl_ablation.png", Inches(5.52), Inches(1.52), Inches(7.04), Inches(3.88))
    tf_cap = add_textbox(slide, Inches(5.52), Inches(5.48), Inches(7.04), Inches(0.26))
    add_para_text(
        tf_cap,
        "Рисунок 1 — Архитектура Human-in-the-Loop (CRI v2) и результаты абляции на 100 диалогах",
        9.0,
        first=True,
        bold=True,
        color=COLOR_TEXT_MUTED,
        align=PP_ALIGN.CENTER,
    )

    # Нижняя формульная плашка CRI(t) v2 с реальными XML-индексами baseline="-25000"
    add_card(slide, Inches(0.65), Inches(5.98), Inches(12.033), Inches(0.82), fill_color=COLOR_CARD_SUBTLE, accent_left=COLOR_FLAME)
    tf_f = add_textbox(slide, Inches(0.88), Inches(6.14), Inches(11.65), Inches(0.50), anchor=MSO_ANCHOR.MIDDLE)
    p_f = tf_f.paragraphs[0]

    def f_run(txt: str, *, bold: bool = False, italic: bool = False, sub: bool = False, color: RGBColor = COLOR_TEXT_MAIN, size: float = 11.5) -> None:
        r = p_f.add_run()
        r.text = txt
        set_run_font(r, size, bold=bold, italic=italic, color=color, subscript=sub)

    f_run("CRI(t) v2:  ", bold=True, color=COLOR_FLAME, size=10.5)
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


def build_slide_6(prs: Presentation, blank_layout: Any, m: dict[str, Any]) -> None:
    """Слайд 6 — Открытый MVP-прототип: Transactional Outbox, Guardrails и демо (fig5_mvp_dashboard.png)."""
    cjm = m["cjm_benchmark"]
    gp = m["guardrails_privacy_benchmark"]
    hub = m["pms_hub_benchmark"]
    odata = hub["odata_1c_outage_test"]
    fias = hub["opera_fias_ack_drop_test"]
    barrier = hub["pre_checkout_barrier_test"]

    slide = prs.slides.add_slide(blank_layout)
    add_rect(slide, 0, 0, SLIDE_W, SLIDE_H, COLOR_CANVAS)
    add_header(
        slide,
        "Открытый MVP-прототип • github.com/kkonstantin08/cosmos-ai-concierge",
        "Transactional Outbox,",
        "Guardrails и демо.",
        "Работающий код на FastAPI + SQLite + Pydantic v2 подтверждает идемпотентность биллинга и защиту стоп-листов.",
    )
    add_footer(slide, 6)

    # Слева снимок MVP (fig5_mvp_dashboard.png)
    add_card(slide, Inches(0.65), Inches(1.42), Inches(7.55), Inches(5.32))
    add_fitted_picture(slide, FIGURES_DIR / "fig5_mvp_dashboard.png", Inches(0.77), Inches(1.52), Inches(7.31), Inches(4.78))
    tf_cap = add_textbox(slide, Inches(0.77), Inches(6.36), Inches(7.31), Inches(0.28))
    add_para_text(
        tf_cap,
        "Рисунок 5 — Снимок верифицированного прогона прототипа Cosmos Hospitality Hub MVP",
        9.0,
        first=True,
        bold=True,
        color=COLOR_TEXT_MUTED,
        align=PP_ALIGN.CENTER,
    )

    # Справа 3 инженерные карточки
    mvp_cards = [
        (
            "01 / TRANSACTIONAL OUTBOX & SAGA",
            "1С OData v3 + Opera FIAS PI",
            f"Read-before-Retry исключает дубли при сбое связи ({odata['duplicate_charges']} дублей за {odata['repeat_clicks']} повтора и FIAS ACK drop={fias['duplicate_charges']}). "
            f"Pre-Checkout Barrier: {barrier['blocked_status_code']} → {barrier['final_status_code']}.",
            COLOR_FLAME,
        ),
        (
            "02 / PYDANTIC V2 & INVENTORY CHECK",
            f"{gp['passed_cases']}/{gp['total_cases']} кейсов Guardrails (100%)",
            f"Жёсткая сверка с каталогом и аллергенами гостя: блокировка стоп-листов ({gp['stoplist_blocked']}), "
            f"аллергенов ({gp['allergen_conflicts_blocked']}), подмен цен ({gp['price_overrides_blocked']}) и маскирование ПДн ({gp['pii_entities_masked']}/{gp['pii_entities_total']}).",
            COLOR_GREEN,
        ),
        (
            "03 / ЧЕСТНЫЙ БЮДЖЕТ ЗАДЕРЖКИ",
            f"CJM ядро в MVP: p95 = {fmt_ru(cjm['latency_ms']['p95'], 2)} мс",
            f"Медиана ядра CRI v2: {fmt_ru(cjm['latency_ms']['p50'], 2)} мс (Guardrails p95 = {fmt_ru(gp['latency_ms']['p95'], 2)} мс). "
            "Честный бюджет прод-контура голоса с учетом VAD endpointing и WAN RTT: ~650–850 мс.",
            COLOR_BLUE,
        ),
    ]
    for idx, (badge, title, desc, col) in enumerate(mvp_cards):
        y = Inches(1.42) + idx * Inches(1.81)
        add_card(slide, Inches(8.40), y, Inches(4.283), Inches(1.68), accent_left=col)
        tf = add_textbox(slide, Inches(8.62), y + Inches(0.14), Inches(3.88), Inches(1.42))
        add_para_text(tf, badge, 9.0, first=True, bold=True, color=col)
        add_para_text(tf, title, 13.0, space_before_pt=3, bold=True)
        add_para_text(tf, desc, 9.5, space_before_pt=5, line_spacing=1.2, color=COLOR_TEXT_MUTED)


def build_slide_7(prs: Presentation, blank_layout: Any, m: dict[str, Any]) -> None:
    """Слайд 7 — Правовой комплаенс 2026 и Zero-Biometric Edge CV (fig3_zero_biometric_cv.png)."""
    cv = m["edge_cv_benchmark"]
    slide = prs.slides.add_slide(blank_layout)
    add_rect(slide, 0, 0, SLIDE_W, SLIDE_H, COLOR_CANVAS)
    add_header(
        slide,
        "Правовой комплаенс 2026 • 152-ФЗ, 572-ФЗ, ПП РФ № 1912",
        "Zero-Biometric Edge CV и",
        "разделение контуров.",
        "Архитектурное выведение видеоаналитики очередей из-под 572-ФЗ и легальная верификация личности на киоске.",
    )
    add_footer(slide, 7)

    # Верхняя широкая карточка с fig3_zero_biometric_cv.png
    add_card(slide, Inches(0.65), Inches(1.40), Inches(12.033), Inches(3.15))
    add_fitted_picture(slide, FIGURES_DIR / "fig3_zero_biometric_cv.png", Inches(0.80), Inches(1.48), Inches(11.733), Inches(2.68))
    tf_cap = add_textbox(slide, Inches(0.80), Inches(4.22), Inches(11.733), Inches(0.25))
    add_para_text(
        tf_cap,
        "Рисунок 3 — Контур небиометрической видеоаналитики Zero-Biometric Edge CV и разграничение контуров по ПП РФ № 1912",
        9.0,
        first=True,
        bold=True,
        color=COLOR_TEXT_MUTED,
        align=PP_ALIGN.CENTER,
    )

    # Нижние 3 контура комплаенса
    contours = [
        (
            "01 / ОЧЕРЕДИ В RAM /DEV/SHM (ВНЕ 572-ФЗ)",
            f"TTL < {int(cv['max_frame_lifetime_threshold_ms'])} мс • {cv['disk_bytes_written']} байт на диске",
            f"В MVP max время жизни кадра = {fmt_ru(cv['max_frame_lifetime_ms'], 2)} мс (avg {fmt_ru(cv['avg_frame_lifetime_ms'], 2)} мс), "
            f"{cv['biometric_vectors_stored']} векторов лиц, закон Литтла W = L / λ ({cv['exact_matches_0_to_15']}/{cv['total_calibration_frames']} кадров).",
            COLOR_GREEN,
        ),
        (
            "02 / СВЕРКА ЛИЧНОСТИ НА КИОСКЕ (ПП РФ № 1912)",
            "ЕБС / Госуслуги (резерв: видеооператор)",
            "Четкое разграничение контуров: идентификация при заселении проходит по ПП РФ № 1912 (ЕБС/Госуслуги), а при их отсутствии — через резервный 5-сек. видеозвонок оператору СПиР.",
            COLOR_FLAME,
        ),
        (
            "03 / REDACTIONGATEWAY & ROOMSESSIONFLUSH",
            "РКН № 140 • 152-ФЗ • 323-ФЗ • 402-ФЗ",
            "Обезличивание до LLM, прямой редирект меджалоб в ГК «МЕДСИ» (ст. 10 152-ФЗ / 323-ФЗ) и очистка гостевых ключей при выезде с сохранением бухгалтерской первички по 402-ФЗ.",
            COLOR_BLUE,
        ),
    ]
    for idx, (badge, title, desc, col) in enumerate(contours):
        x = Inches(0.65) + idx * Inches(4.10)
        add_card(slide, x, Inches(4.70), Inches(3.83), Inches(2.08), accent_top=col)
        tf = add_textbox(slide, x + Inches(0.20), Inches(4.84), Inches(3.43), Inches(1.84))
        add_para_text(tf, badge, 8.5, first=True, bold=True, color=col)
        add_para_text(tf, title, 11.0, space_before_pt=3, bold=True)
        add_para_text(tf, desc, 9.2, space_before_pt=5, line_spacing=1.18, color=COLOR_TEXT_MUTED)


def build_slide_8(prs: Presentation, blank_layout: Any, m: dict[str, Any]) -> None:
    """Слайд 8 — Эконометрика, Smart HVAC и финансы USALI 12th (fig4_financial_dynamics.png)."""
    fin = m["finance"]
    s1 = fin["scenarios"]["s1"]
    s2 = fin["scenarios"]["s2"]
    s3 = fin["scenarios"]["s3"]
    hvac = fin["hvac_model"]
    params = fin["parameters"]

    slide = prs.slides.add_slide(blank_layout)
    add_rect(slide, 0, 0, SLIDE_W, SLIDE_H, COLOR_CANVAS)
    add_header(
        slide,
        f"Эконометрика (Anderson) • {fin['accounting_standard']} • k_RU = {fmt_ru(params['k_ru'], 1)}, WACC = {int(params['discount_rate'] * 100)}%",
        "Финансовая модель и",
        "Smart HVAC.",
        f"Три сценария развертывания на 36 мес. (лаг стабилизации 2 мес.) + снижение выбросов на {fmt_ru(hvac['co2_total_tons'], 0)} т CO₂/год.",
    )
    add_footer(slide, 8)

    # Верхний блок с графиком fig4_financial_dynamics.png
    add_card(slide, Inches(0.65), Inches(1.38), Inches(12.033), Inches(3.22))
    add_fitted_picture(slide, FIGURES_DIR / "fig4_financial_dynamics.png", Inches(0.80), Inches(1.45), Inches(11.733), Inches(2.78))
    tf_cap = add_textbox(slide, Inches(0.80), Inches(4.28), Inches(11.733), Inches(0.24))
    add_para_text(
        tf_cap,
        "Рисунок 4 — Финансовая динамика пофазного внедрения (36 мес.) и структура прироста EBITDA Cosmos HG",
        9.0,
        first=True,
        bold=True,
        color=COLOR_TEXT_MUTED,
        align=PP_ALIGN.CENTER,
    )

    # Нижние 3 карточки сценариев строго из metrics_summary.json
    scenarios_cards = [
        (
            "СЦЕНАРИЙ 1 • IT CORE (141,80 МЛН ₽)",
            f"Net CF: +{fmt_ru(s1['net_cf_runrate_mln'], 2)} млн ₽/год",
            f"CAPEX: {fmt_ru(s1['capex_mln'], 2)} млн ₽  •  OPEX: {fmt_ru(s1['opex_mln'], 2)} млн ₽/год\n"
            f"Окупаемость: {fmt_ru(s1['payback_calendar_months'], 1)} мес.  •  NPV: {fmt_ru(s1['npv_3y_mln'], 1)} млн ₽  •  IRR: {fmt_ru(s1['irr_annual_pct'], 1)}%\n"
            f"Оценка: минимальный CAPEX и быстрая окупаемость ({fmt_ru(s1['payback_calendar_months'], 1)} мес.) без оборудования.",
            COLOR_BLUE,
        ),
        (
            f"СЦЕНАРИЙ 2 • FULL + КИОСКИ + HVAC ({fmt_ru(hvac['eligible_rooms'], 0)} Н.)",
            f"Net CF: +{fmt_ru(s2['net_cf_runrate_mln'], 2)} млн ₽/год",
            f"CAPEX: {fmt_ru(s2['capex_mln'], 2)} млн ₽  •  OPEX: {fmt_ru(s2['opex_mln'], 2)} млн ₽/год\n"
            f"Окупаемость: {fmt_ru(s2['payback_calendar_months'], 1)} мес.  •  NPV: {fmt_ru(s2['npv_3y_mln'], 1)} млн ₽  •  IRR: {fmt_ru(s2['irr_annual_pct'], 1)}%\n"
            f"ESG Smart HVAC: +{fmt_ru(hvac['total_savings_mln'], 2)} млн ₽/год и −{fmt_ru(hvac['co2_total_tons'], 0)} т CO₂/год.",
            COLOR_GOLD,
        ),
        (
            "СЦЕНАРИЙ 3 • HOLDING + 12× L40S + ПАРТНЕРЫ",
            f"Net CF: +{fmt_ru(s3['net_cf_runrate_mln'], 2)} млн ₽/год",
            f"CAPEX: {fmt_ru(s3['capex_mln'], 2)} млн ₽  •  OPEX: {fmt_ru(s3['opex_mln'], 2)} млн ₽/год (ниже Сц. 2!)\n"
            f"Окупаемость: {fmt_ru(s3['payback_calendar_months'], 1)} мес.  •  NPV: {fmt_ru(s3['npv_3y_mln'], 1)} млн ₽  •  IRR: {fmt_ru(s3['irr_annual_pct'], 1)}%\n"
            f"Справочно: партнерский GMV {fmt_ru(s3['partner_ecosystem_gmv_mln'], 1)} млн ₽/год (+68,5 млн ₽ EBITDA).",
            COLOR_FLAME,
        ),
    ]
    for idx, (badge, headline, body, col) in enumerate(scenarios_cards):
        x = Inches(0.65) + idx * Inches(4.10)
        add_card(slide, x, Inches(4.72), Inches(3.83), Inches(2.08), accent_top=col)
        tf = add_textbox(slide, x + Inches(0.18), Inches(4.86), Inches(3.47), Inches(1.86))
        add_para_text(tf, badge, 8.2, first=True, bold=True, color=col)
        add_para_text(tf, headline, 12.0, space_before_pt=3, bold=True)
        add_para_text(tf, body, 9.0, space_before_pt=6, line_spacing=1.22, color=COLOR_TEXT_MUTED)


def build_slide_9(prs: Presentation, blank_layout: Any, m: dict[str, Any]) -> None:
    """Слайд 9 — Дорожная карта масштабирования (18 мес., 44 отеля) и партнерская экосистема."""
    fin = m["finance"]
    phases = fin["roadmap_phases"]
    partners_data = fin["partner_synergy"]
    partners = partners_data["partners"]
    base = fin["cosmos_2025"]

    slide = prs.slides.add_slide(blank_layout)
    add_rect(slide, 0, 0, SLIDE_W, SLIDE_H, COLOR_CANVAS)
    add_header(
        slide,
        f"Масштабирование Stage-Gate • {base['hotels']} отеля, {fmt_ru(base['rooms'], 0)} номеров",
        "Дорожная карта 18 мес. и",
        "партнерская экосистема.",
        "Сумма CAPEX IT Core по 4 фазам точно равна 141,80 млн ₽; валидация пилота — методом синтетического контроля (SCM).",
    )
    add_footer(slide, 9)

    # Верхний ряд: 4 фазы Stage-Gate строго из roadmap_phases
    for idx, ph in enumerate(phases):
        x = Inches(0.65) + idx * Inches(3.04)
        col = COLOR_FLAME if idx == 3 else COLOR_BORDER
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

    # Нижний ряд: 4 партнерских кейса + плашка LightGCN & SCM
    for idx, pt_item in enumerate(partners):
        x = Inches(0.65) + idx * Inches(3.04)
        add_card(slide, x, Inches(4.22), Inches(2.90), Inches(1.65), fill_color=COLOR_CARD)
        tf = add_textbox(slide, x + Inches(0.18), Inches(4.36), Inches(2.54), Inches(1.40))
        partner_label = "Bronevik B2B / МТС" if pt_item["partner"] == "Bronevik B2B" else pt_item["partner"]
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
    tf_rec = add_textbox(slide, Inches(0.90), Inches(6.14), Inches(11.55), Inches(0.54))
    add_para_text(
        tf_rec,
        f"ЭКОСИСТЕМА И ВАЛИДАЦИЯ ПИЛОТА (СОВОКУПНЫЙ GMV {fmt_ru(partners_data['partner_ecosystem_gmv_mln'], 1)} МЛН ₽/ГОД)",
        9.0,
        first=True,
        bold=True,
        color=COLOR_BLUE,
    )
    add_para_text(
        tf_rec,
        "Рекомендательный движок использует LightGCN как 1-й этап отбора кандидатов с учетом стоп-листов и аллергенов; "
        "каузальная оценка эффекта в Фазе 1 проектируется методом синтетического контроля SCM (Abadie et al.).",
        9.8,
        space_before_pt=3,
        color=COLOR_TEXT_MAIN,
    )


def build_slide_10(prs: Presentation, blank_layout: Any, m: dict[str, Any]) -> None:
    """Слайд 10 — ЗАКЛЮЧЕНИЕ, ключевые выводы и источники (пп. 1.4 и 1.5 Приложения № 3)."""
    cjm = m["cjm_benchmark"]
    gp = m["guardrails_privacy_benchmark"]
    cv = m["edge_cv_benchmark"]
    fin = m["finance"]
    s1 = fin["scenarios"]["s1"]
    s3 = fin["scenarios"]["s3"]
    hvac = fin["hvac_model"]

    slide = prs.slides.add_slide(blank_layout)
    add_rect(slide, 0, 0, SLIDE_W, SLIDE_H, COLOR_CANVAS)
    add_header(
        slide,
        "Заключение • Пп. 1.4 и 1.5 Приложения № 3",
        "Заключение и",
        "ключевые выводы.",
        "Все 5 задач исследования доведены до проверяемого открытого MVP-стенда и воспроизводимой финмодели USALI 12th.",
    )
    add_footer(slide, 10)

    # Левая колонка: 5 итоговых выводов
    add_card(slide, Inches(0.65), Inches(1.42), Inches(7.35), Inches(5.36), accent_left=COLOR_FLAME)
    tf_concl = add_textbox(slide, Inches(0.90), Inches(1.56), Inches(6.90), Inches(5.10))
    add_para_text(tf_concl, "КЛЮЧЕВЫЕ ВЫВОДЫ ПО РЕЗУЛЬТАТАМ РАБОТЫ", 10.0, first=True, bold=True, color=COLOR_FLAME)

    conclusions = [
        (
            f"1. Путь гостя и CRI(t) v2: на {cjm['dataset_size']} диалогах точность зонирования выросла с "
            f"{fmt_ru(cjm['zone_accuracy_v1_pct'], 0)}% до {fmt_ru(cjm['zone_accuracy_v2_pct'], 0)}%, "
            f"перехват критических аварий — {cjm['emergency_caught_v2']}/{cjm['emergency_count']}, ложные VIP-эскалации — 0/12."
        ),
        (
            f"2. Надежность транзакций: FastAPI + Transactional Outbox (1С OData v3 / Opera FIAS PI) дали 0 дублей списаний, "
            f"барьер выезда 409 → 200 и {gp['passed_cases']}/{gp['total_cases']} защиту Guardrails (ядро CJM p95 = {fmt_ru(cjm['latency_ms']['p95'], 2)} мс)."
        ),
        (
            f"3. Правовой комплаенс 2026: Zero-Biometric Edge CV в RAM /dev/shm (max {fmt_ru(cv['max_frame_lifetime_ms'], 2)} мс < "
            f"{int(cv['max_frame_lifetime_threshold_ms'])} мс, 0 байт на диске) вне 572-ФЗ; сверка на киоске разделена по ПП РФ № 1912."
        ),
        (
            f"4. Финансовая эффективность USALI 12th: Сц. 1 (CAPEX {fmt_ru(s1['capex_mln'], 2)} млн ₽) дает Net CF +{fmt_ru(s1['net_cf_runrate_mln'], 2)} млн ₽/год "
            f"(окупаемость {fmt_ru(s1['payback_calendar_months'], 1)} мес., IRR {fmt_ru(s1['irr_annual_pct'], 1)}%); Сц. 3 — NPV {fmt_ru(s3['npv_3y_mln'], 1)} млн ₽ и −{fmt_ru(hvac['co2_total_tons'], 0)} т CO₂/год."
        ),
        (
            f"5. Готовность к внедрению: дорожная карта Stage-Gate (18 мес., {fin['cosmos_2025']['hotels']} отеля, "
            f"{fmt_ru(fin['cosmos_2025']['rooms'], 0)} н.) интегрирует 4 партнеров (GMV {fmt_ru(s3['partner_ecosystem_gmv_mln'], 1)} млн ₽/год) и валидацию методом SCM."
        ),
    ]
    for item in conclusions:
        add_para_text(tf_concl, item, 9.7, space_before_pt=8, line_spacing=1.22, color=COLOR_TEXT_MAIN)

    # Правая колонка: Апробация, ссылки и Ключевые источники
    add_card(slide, Inches(8.20), Inches(1.42), Inches(4.483), Inches(2.08), fill_color=COLOR_CARD_DARK, border_color=COLOR_CARD_DARK)
    tf_ap = add_textbox(slide, Inches(8.40), Inches(1.52), Inches(4.10), Inches(1.88))
    add_para_text(tf_ap, "АПРОБАЦИЯ И КОД ПРОЕКТА (V1.0.0)", 9.2, first=True, bold=True, color=COLOR_FLAME)
    add_para_text(
        tf_ap,
        "• 125 автотестов pytest (-W error) • 0 дублей Outbox\n"
        "• 20/20 аварий • 14/14 Guardrails • 0 Б видео на диск",
        9.2,
        space_before_pt=5,
        line_spacing=1.22,
        bold=True,
        color=COLOR_WHITE,
    )
    p_repo10 = tf_ap.add_paragraph()
    p_repo10.space_before = Pt(6)
    p_repo10.line_spacing = 1.15
    r_r10 = p_repo10.add_run()
    r_r10.text = GITHUB_REPO_URL
    r_r10.hyperlink.address = GITHUB_REPO_URL
    set_run_font(r_r10, 8.7, bold=True, color=RGBColor(253, 186, 116))

    p_pages10 = tf_ap.add_paragraph()
    p_pages10.space_before = Pt(3)
    p_pages10.line_spacing = 1.15
    r_p10 = p_pages10.add_run()
    r_p10.text = GITHUB_PAGES_URL
    r_p10.hyperlink.address = GITHUB_PAGES_URL
    set_run_font(r_p10, 8.7, bold=True, color=RGBColor(147, 197, 253))

    add_card(slide, Inches(8.20), Inches(3.62), Inches(4.483), Inches(3.16), accent_top=COLOR_BLUE)
    tf_src = add_textbox(slide, Inches(8.40), Inches(3.74), Inches(4.10), Inches(2.94))
    add_para_text(tf_src, "КЛЮЧЕВЫЕ ИСТОЧНИКИ (П. 1.5)", 9.2, first=True, bold=True, color=COLOR_BLUE)
    sources = [
        "1. 152-ФЗ (ч. 5 ст. 18, ст. 10), 572-ФЗ, 402-ФЗ, 323-ФЗ; КоАП (420-ФЗ).",
        "2. ПП РФ № 1912 (ЕБС и идентификация); Приказ РКН № 140.",
        "3. USALI 12th Revised Edition (HFTP, 2024).",
        "4. Anderson C. K. (Cornell CHR, 2012) — RevPAR & Reputation.",
        "5. de Matos C. A. et al. (2007, JSR) — Service Recovery Paradox.",
        "6. Choi S., Mattila A. S., Bolton L. E. (2021, JSR) — To Err Is Human(-oid).",
        "7. Willard B. T., Louf R. (2023) — Guided Generation (Outlines).",
    ]
    for src in sources:
        add_para_text(tf_src, src, 8.7, space_before_pt=4, line_spacing=1.15, color=COLOR_TEXT_MUTED)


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

    prs.save(str(output_path))
    print(f"Presentation saved successfully to {output_path} ({len(prs.slides)} slides)")
    return output_path


if __name__ == "__main__":
    create_presentation()
