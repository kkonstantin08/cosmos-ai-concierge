#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
generate_presentation_html.py
Генератор интерактивной HTML-презентации (10 слайдов 16:9) для защиты проекта.
Единый источник цифр и диаграмм:
- mvp/artifacts/metrics_summary.json
- mvp/artifacts/figures/fig1..fig5.png
"""

from __future__ import annotations

import html as html_lib
import json
from pathlib import Path
from typing import Any

ROOT_DIR = Path(__file__).resolve().parent.parent
METRICS_PATH = ROOT_DIR / "mvp" / "artifacts" / "metrics_summary.json"
OUTPUT_HTML_PATH = ROOT_DIR / "presentation.html"
GITHUB_REPO_URL = "https://github.com/kkonstantin08/cosmos-ai-concierge"
GITHUB_PAGES_URL = "https://kkonstantin08.github.io/cosmos-ai-concierge/"


def fmt_ru(value: float, decimals: int = 1) -> str:
    """Форматирует число в русском стандарте (пробел разрядов, запятая, минус U+2212)."""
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


def build_html(m: dict[str, Any]) -> str:
    """Формирует полную 10-слайдовую HTML-презентацию из metrics_summary.json."""
    cjm = m["cjm_benchmark"]
    ho = m["holdout_benchmark"]
    ho_v1 = ho["models"]["cri_v1"]
    ho_kw = ho["models"]["keyword_sentiment"]
    ho_v2 = ho["models"]["cri_v2_frozen"]
    ho_lr = ho["models"]["tfidf_logreg"]
    mc_lr = ho["comparisons"]["mcnemar_vs_tfidf_logreg"]
    gp = m["guardrails_privacy_benchmark"]
    cv = m["edge_cv_benchmark"]
    hub = m["pms_hub_benchmark"]
    odata = hub["odata_1c_outage_test"]
    fias = hub["opera_fias_ack_drop_test"]
    barrier = hub["pre_checkout_barrier_test"]
    fin = m["finance"]
    base = fin["cosmos_2025"]
    params = fin["parameters"]
    rep = fin["drivers"]["reputation_anderson"]
    labor = fin["drivers"]["labor_and_turnover"]
    gpu = fin["gpu_tokenomics"]
    hvac = fin["hvac_model"]
    s1 = fin["scenarios"]["s1"]
    s2 = fin["scenarios"]["s2"]
    s3 = fin["scenarios"]["s3"]
    phases = fin["roadmap_phases"]
    partners_data = fin["partner_synergy"]
    partners = partners_data["partners"]
    sens_pd = fin["sensitivity"]["p_detect"]
    sens_s2_kru = fin["sensitivity"]["s2"]["0.25"]["0.18"]
    sens_comm = fin["sensitivity"]["commercial_stress"]["ota_012_anc_050_zero_gri"]

    hotels = str(base["hotels"])
    rooms = fmt_ru(base["rooms"], 0)
    rev_bn = fmt_ru(base["revenue_total_mln"] / 1000.0, 1)
    oibda_bn = fmt_ru(base["oibda_mln"] / 1000.0, 1)

    phase_cards_html = "\n".join(
        f"""
        <div class="card-light {'card-accent-top-flame' if idx in (1, 3) else 'card-accent-top-blue'}">
          <div>
            <div class="badge-step">ФАЗА {ph['phase']} • МЕС. {html_lib.escape(str(ph['months']))}</div>
            <div class="card-title-sm">{html_lib.escape(ph['name'].split(': ', 1)[1] if ': ' in ph['name'] else ph['name'])}</div>
            <div style="font-size: 12.5px; font-weight: 700; color: var(--color-green); margin: 4px 0 6px;">
              +{ph['hotels_added']} отелей (всего {ph['cumulative_hotels']}) • {fmt_ru(ph['cumulative_rooms'], 0)} н.
            </div>
            <p class="card-text-sm">{html_lib.escape(ph['deliverables'])}</p>
          </div>
          <div class="card-foot">
            CAPEX: {fmt_ru(ph['capex_mln'], 1)} млн ₽ (накопл. {fmt_ru(ph['cumulative_capex_mln'], 1)})
          </div>
        </div>"""
        for idx, ph in enumerate(phases)
    )

    partner_cards_html = "\n".join(
        f"""
        <div class="card-light" style="padding: 14px 16px;">
          <div class="badge-step">{html_lib.escape(pt['partner'])}</div>
          <div style="font-size: 13px; font-weight: 800; color: var(--text-main); margin: 2px 0 4px;">
            GMV {fmt_ru(pt['gmv_mln'], 1)} млн ₽ • EBITDA +{fmt_ru(pt['cosmos_ebitda_mln'], 1)} млн ₽
          </div>
          <div style="font-size: 11.5px; color: var(--text-muted); line-height: 1.35;">{html_lib.escape(pt['segment'])}</div>
        </div>"""
        for pt in partners
    )

    return f"""<!DOCTYPE html>
<html lang="ru">
<head>
  <meta charset="UTF-8">
  <meta name="viewport" content="width=device-width, initial-scale=1.0">
  <title>ИИ-консьерж Cosmos Hotel Group | Конкурсная работа БФ «Система» 2026</title>
  <style>
    :root {{
      --font-sans: 'Arial', -apple-system, BlinkMacSystemFont, "Segoe UI", sans-serif;
      --font-serif: 'Georgia', serif;

      --canvas-bg: #FBF9F6;
      --card-bg: #FFFFFF;
      --card-subtle: #F6F2EC;
      --card-dark: #1C1917;
      --border-light: #ECE5DC;
      --border-card: #E4DCD2;

      --text-main: #141210;
      --text-muted: #58514A;
      --text-subtle: #787169;

      --flame: #D94E1F;
      --color-gold: #B45309;
      --color-green: #047857;
      --color-blue: #1D4ED8;

      --shadow-sm: 0 2px 6px rgba(20, 18, 16, 0.04);
    }}

    * {{
      box-sizing: border-box;
      margin: 0;
      padding: 0;
    }}

    html, body {{
      width: 100%;
      height: 100%;
      background: #11100E;
      font-family: var(--font-sans);
      color: var(--text-main);
      overflow: hidden;
      display: flex;
      align-items: center;
      justify-content: center;
      -webkit-font-smoothing: antialiased;
    }}

    .deck-container {{
      position: relative;
      width: min(96vw, calc(94vh * 16 / 9), 1440px);
      aspect-ratio: 16 / 9;
      background: var(--canvas-bg);
      border-radius: 10px;
      overflow: hidden;
      box-shadow: 0 24px 64px rgba(0, 0, 0, 0.52), 0 0 0 1px rgba(255, 255, 255, 0.08);
      display: flex;
      flex-direction: column;
    }}

    .top-progress {{
      position: absolute;
      top: 0;
      left: 0;
      width: 100%;
      height: 5px;
      background: rgba(20, 18, 16, 0.06);
      z-index: 50;
    }}

    .top-progress-fill {{
      height: 100%;
      width: 10%;
      background: var(--flame);
      transition: width 0.28s ease;
    }}

    .slide-viewport {{
      position: relative;
      width: 100%;
      height: 100%;
      overflow: hidden;
    }}

    .slide {{
      position: absolute;
      inset: 0;
      padding: 28px 48px 20px 48px;
      opacity: 0;
      pointer-events: none;
      transform: translateY(6px);
      transition: opacity 0.25s ease, transform 0.25s ease;
      display: flex;
      flex-direction: column;
      justify-content: space-between;
      background: var(--canvas-bg);
    }}

    .slide.active {{
      opacity: 1;
      pointer-events: auto;
      transform: translateY(0);
      z-index: 10;
    }}

    .eyebrow {{
      font-size: 11px;
      font-weight: 700;
      text-transform: uppercase;
      letter-spacing: 1.2px;
      color: var(--flame);
      margin-bottom: 4px;
      display: flex;
      align-items: center;
      gap: 7px;
    }}

    .eyebrow::before {{
      content: "";
      width: 6px;
      height: 6px;
      border-radius: 50%;
      background: var(--flame);
      display: inline-block;
    }}

    .display-title {{
      font-family: var(--font-sans);
      font-size: 30px;
      font-weight: 800;
      line-height: 1.12;
      letter-spacing: -0.02em;
      color: var(--text-main);
    }}

    .serif-accent {{
      font-family: var(--font-serif);
      font-style: italic;
      font-weight: 400;
      color: var(--flame);
    }}

    .slide-desc {{
      font-size: 13.5px;
      line-height: 1.4;
      color: var(--text-muted);
      margin-top: 4px;
    }}

    .card-light {{
      background: var(--card-bg);
      border: 1px solid var(--border-card);
      border-radius: 6px;
      padding: 16px 18px;
      display: flex;
      flex-direction: column;
      justify-content: space-between;
      box-shadow: var(--shadow-sm);
    }}

    .card-subtle {{
      background: var(--card-subtle);
    }}

    .card-dark {{
      background: var(--card-dark);
      border-color: var(--card-dark);
      color: #FFFFFF;
    }}

    .card-accent-left {{
      border-left: 4px solid var(--flame);
    }}

    .card-accent-left-green {{
      border-left: 4px solid var(--color-green);
    }}

    .card-accent-left-blue {{
      border-left: 4px solid var(--color-blue);
    }}

    .card-accent-top-flame {{
      border-top: 4px solid var(--flame);
    }}

    .card-accent-top-gold {{
      border-top: 4px solid var(--color-gold);
    }}

    .card-accent-top-blue {{
      border-top: 4px solid var(--color-blue);
    }}

    .card-accent-top-green {{
      border-top: 4px solid var(--color-green);
    }}

    .badge-step {{
      font-size: 10px;
      font-weight: 800;
      color: var(--flame);
      letter-spacing: 0.7px;
      text-transform: uppercase;
      margin-bottom: 4px;
    }}

    .card-title-sm {{
      font-size: 14px;
      font-weight: 800;
      text-transform: uppercase;
      color: var(--text-main);
    }}

    .card-text-sm {{
      font-size: 12px;
      line-height: 1.38;
      color: var(--text-muted);
    }}

    .card-foot {{
      margin-top: 10px;
      padding-top: 8px;
      border-top: 1px solid var(--border-light);
      font-size: 11.5px;
      font-weight: 700;
      color: var(--text-main);
    }}

    .grid-2col {{
      display: grid;
      grid-template-columns: 1fr 1fr;
      gap: 18px;
      flex: 1;
      min-height: 0;
      margin: 12px 0 8px;
    }}

    .grid-3col {{
      display: grid;
      grid-template-columns: repeat(3, 1fr);
      gap: 16px;
      min-height: 0;
    }}

    .grid-4col {{
      display: grid;
      grid-template-columns: repeat(4, 1fr);
      gap: 14px;
      min-height: 0;
    }}

    .figure-frame {{
      background: var(--card-bg);
      border: 1px solid var(--border-card);
      border-radius: 6px;
      padding: 10px 12px 8px;
      display: flex;
      flex-direction: column;
      align-items: center;
      justify-content: center;
      min-height: 0;
      overflow: hidden;
    }}

    .figure-frame img {{
      max-width: 100%;
      max-height: calc(100% - 22px);
      object-fit: contain;
      display: block;
    }}

    .figure-caption {{
      font-size: 11px;
      font-weight: 700;
      color: var(--text-muted);
      text-align: center;
      margin-top: 6px;
    }}

    .formula-bar {{
      background: var(--card-subtle);
      border: 1px solid var(--border-card);
      border-left: 4px solid var(--flame);
      border-radius: 6px;
      padding: 11px 16px;
      font-size: 14px;
      display: flex;
      align-items: center;
      gap: 10px;
      color: var(--text-main);
    }}

    .formula-bar sub {{
      font-size: 0.72em;
      vertical-align: sub;
    }}

    .slide-status-line {{
      display: flex;
      justify-content: space-between;
      align-items: center;
      border-top: 1px solid var(--border-light);
      padding-top: 8px;
      font-size: 11.5px;
      color: var(--text-subtle);
    }}

    .slide-badge-num {{
      font-weight: 800;
      color: var(--flame);
      margin-right: 8px;
    }}

    .nav-controls {{
      position: absolute;
      right: 18px;
      bottom: 46px;
      z-index: 60;
      display: flex;
      gap: 6px;
      opacity: 0.25;
      transition: opacity 0.2s ease;
    }}

    .deck-container:hover .nav-controls {{
      opacity: 0.95;
    }}

    .nav-btn {{
      background: var(--card-bg);
      border: 1px solid var(--border-card);
      border-radius: 5px;
      padding: 5px 10px;
      font-size: 12px;
      font-weight: 700;
      color: var(--text-main);
      cursor: pointer;
    }}

    .nav-btn:hover {{
      border-color: var(--flame);
      color: var(--flame);
    }}
  </style>
</head>
<body>
  <div class="deck-container">
    <div class="top-progress"><div class="top-progress-fill" id="progressBar"></div></div>
    <div class="nav-controls">
      <button type="button" class="nav-btn" id="btnPrev" aria-label="Предыдущий слайд">←</button>
      <button type="button" class="nav-btn" id="btnNext" aria-label="Следующий слайд">→</button>
    </div>

    <div class="slide-viewport">
      <!-- СЛАЙД 1: ТИТУЛЬНЫЙ -->
      <section class="slide active" data-slide="1">
        <div style="margin-top: 12px;">
          <div class="eyebrow">Стипендиальный конкурс БФ «Система» • Номинация № 10 «Технологии в индустрии гостеприимства»</div>
          <h1 class="display-title" style="font-size: 35px; margin-top: 18px; line-height: 1.18;">
            Создание интеллектуального программно-аппаратного комплекса ИИ-консьержа
            <span class="serif-accent">с непрерывной оценкой пути гостя (CJM Evaluation Engine)</span>
            для отелей сети Cosmos Hotel Group
          </h1>
          <p class="slide-desc" style="font-size: 15.5px; margin-top: 16px; max-width: 1050px;">
            Сквозная архитектура перехвата сервисных сбоев (CRI v2), суверенный стек инференса (12× L40S), небиометрическая видеоаналитика очередей и финансовая модель USALI 12th.
          </p>
        </div>

        <div class="card-light card-accent-left" style="padding: 22px 26px; display: grid; grid-template-columns: 1fr 1fr; gap: 28px;">
          <div>
            <div class="badge-step">Индустриальный партнер проекта</div>
            <div style="font-size: 17px; font-weight: 800; margin-bottom: 6px;">Cosmos Hotel Group (ПАО АФК «Система»)</div>
            <div style="font-size: 13.5px; color: var(--text-muted); line-height: 1.5;">
              Масштаб сети (2025 г.): <b>{hotels} отеля, {rooms} номеров</b><br>
              Выручка: <b>{rev_bn} млрд ₽</b> • OIBDA: <b>{oibda_bn} млрд ₽</b><br>
              Пилот → Кластер Москва → Регионы РФ (18 месяцев)<br>
              Открытый MVP: <a href="{GITHUB_REPO_URL}" target="_blank" rel="noopener noreferrer" style="color: var(--color-blue); font-weight: 700; text-decoration: underline;">github.com/kkonstantin08/cosmos-ai-concierge</a>
            </div>
          </div>
          <div style="border-left: 1px solid var(--border-card); padding-left: 26px;">
            <div class="badge-step">Автор и образовательная организация</div>
            <div style="font-size: 17px; font-weight: 800; margin-bottom: 6px;">Куташов Константин Александрович</div>
            <div style="font-size: 13px; color: var(--text-muted); line-height: 1.48;">
              АНО ВО «Университет Иннополис», Факультет компьютерных наук<br>
              Направление 09.03.01 «Информатика и вычислительная техника»<br>
              Профиль «Инженерия информационных систем», 2 курс бакалавриата<br>
              <b style="color: var(--flame);">г. Иннополис — 2026 г. • Регламент доклада: 10 минут</b>
            </div>
          </div>
        </div>

        <div class="slide-status-line">
          <div><span class="slide-badge-num">01 / 10</span><span>Конкурсная работа • Приложение № 3</span></div>
          <span>Управление презентацией: стрелки ← → / Пробел / клик</span>
        </div>
      </section>

      <!-- СЛАЙД 2: ПЛАН ЗАЩИТЫ И ПОСТАНОВКА ЗАДАЧИ -->
      <section class="slide" data-slide="2">
        <div>
          <div class="eyebrow">План защиты • Регламент: 10 минут (2 + 3 + 3 + 2)</div>
          <h2 class="display-title">План доклада и <span class="serif-accent">постановка задачи.</span></h2>
          <p class="slide-desc">Сквозная связка: Проблема HoReCa → CJM, CRI v2 &amp; Hold-out → Суверенный стек &amp; ПП № 1912 → Экономика USALI 12th &amp; Выводы.</p>
        </div>

        <div style="display: flex; flex-direction: column; gap: 11px; margin: 10px 0;">
          <div class="card-light card-accent-left" style="flex-direction: row; align-items: center; justify-content: space-between; padding: 14px 20px;">
            <div style="display: flex; align-items: center; gap: 18px;">
              <span style="font-size: 24px; font-weight: 800; color: var(--flame);">01</span>
              <div>
                <div class="card-title-sm">Проблема HoReCa и постановка задачи</div>
                <div class="card-text-sm">Дефицит персонала СПиР 25–35%, текучесть 80% (замена портье 302 тыс. ₽), уход зарубежных PMS и ужесточение 152-ФЗ / 572-ФЗ / ПП РФ № 1912 / 420-ФЗ.</div>
              </div>
            </div>
            <span style="font-size: 13px; font-weight: 800; color: var(--flame); background: var(--card-subtle); padding: 8px 14px; border-radius: 4px;">2 МИН</span>
          </div>

          <div class="card-light card-accent-left" style="flex-direction: row; align-items: center; justify-content: space-between; padding: 14px 20px;">
            <div style="display: flex; align-items: center; gap: 18px;">
              <span style="font-size: 24px; font-weight: 800; color: var(--flame);">02</span>
              <div>
                <div class="card-title-sm">Психология CJM, формула CRI v2, GFS и MVP-стенд</div>
                <div class="card-text-sm">Рамка MDP, формулы CRI(t) v2 и GFS (0,50/0,50), функц. тест ({cjm['dataset_size']} д.) + отложенный hold-out (N = {ho['dataset_size']}) и прототип FastAPI + Outbox (на имитации PMS) + Guardrails.</div>
              </div>
            </div>
            <span style="font-size: 13px; font-weight: 800; color: var(--flame); background: var(--card-subtle); padding: 8px 14px; border-radius: 4px;">3 МИН</span>
          </div>

          <div class="card-light card-accent-left" style="flex-direction: row; align-items: center; justify-content: space-between; padding: 14px 20px;">
            <div style="display: flex; align-items: center; gap: 18px;">
              <span style="font-size: 24px; font-weight: 800; color: var(--flame);">03</span>
              <div>
                <div class="card-title-sm">Суверенный стек, 12× L40S и Zero-Biometric CV</div>
                <div class="card-text-sm">4-слойная архитектура (Kafka, Qdrant, 1С OData v3 / Opera FIAS / iiko, Qwen 2.5 / GigaChat), Edge CV в RAM /dev/shm на синтетических кадрах (без YOLO в MVP, TTL &lt; 66 мс, 0 Б на диске) и ПП РФ № 1912.</div>
              </div>
            </div>
            <span style="font-size: 13px; font-weight: 800; color: var(--flame); background: var(--card-subtle); padding: 8px 14px; border-radius: 4px;">3 МИН</span>
          </div>

          <div class="card-light card-accent-left" style="flex-direction: row; align-items: center; justify-content: space-between; padding: 14px 20px;">
            <div style="display: flex; align-items: center; gap: 18px;">
              <span style="font-size: 24px; font-weight: 800; color: var(--flame);">04</span>
              <div>
                <div class="card-title-sm">Эконометрика USALI 12th, Roadmap и выводы</div>
                <div class="card-text-sm">Модель Андерсона + Smart HVAC как расширение ядра (~{fmt_ru(hvac['payback_years'], 1)} года, −{fmt_ru(hvac['co2_total_tons'], 0)} т CO₂/год), сценарии С1–С3, дорожная карта на {hotels} отеля ({rooms} н.) и выводы.</div>
              </div>
            </div>
            <span style="font-size: 13px; font-weight: 800; color: var(--flame); background: var(--card-subtle); padding: 8px 14px; border-radius: 4px;">2 МИН</span>
          </div>
        </div>

        <div class="card-light card-dark" style="padding: 11px 18px; font-size: 12.5px; font-weight: 700;">
          ИТОГОВЫЙ ХРОНОМЕТРАЖ: 2 + 3 + 3 + 2 = 10 МИНУТ • ЦЕЛЬ: ПЕРЕХВАТ СБОЕВ CJM И АВТОМАТИЗАЦИЯ РУТИНЫ БЕЗ БИОМЕТРИЧЕСКИХ РИСКОВ
        </div>

        <div class="slide-status-line">
          <div><span class="slide-badge-num">02 / 10</span><span>Cosmos Hotel Group • {hotels} отеля, {rooms} номеров</span></div>
          <span>План защиты (п. 1.2 Приложения № 3)</span>
        </div>
      </section>

      <!-- СЛАЙД 3: АКТУАЛЬНОСТЬ И КАДРОВО-ПРАВОВОЙ КОНТЕКСТ -->
      <section class="slide" data-slide="3">
        <div>
          <div class="eyebrow">Актуальность и предпосылки HoReCa 2026</div>
          <h2 class="display-title">Триада структурных вызовов <span class="serif-accent">гостиничной отрасли.</span></h2>
          <p class="slide-desc">Для сети из {hotels} отелей ({rooms} номеров) ручное обслуживание и шаблонный чат-бот не справляются с ростом нагрузки.</p>
        </div>

        <div class="grid-3col" style="flex: 1; margin: 14px 0;">
          <div class="card-light card-accent-top-flame">
            <div>
              <div class="badge-step">01 / Кадровый дефицит СПиР</div>
              <div style="font-size: 38px; font-weight: 800; color: var(--flame); margin: 8px 0 4px;">25–35%</div>
              <div class="card-title-sm">Текучесть 80% в год</div>
              <p class="card-text-sm" style="margin-top: 8px;">Прямой ущерб от замены одного портье составляет {fmt_ru(labor['replacement_cost_rub'] / 1000.0, 0)} тыс. ₽. Пиковые очереди при заезде разрушают впечатление на Фазе 2 CJM.</p>
            </div>
            <div class="card-foot">→ Цель: снятие рутины СПиР и очередей</div>
          </div>

          <div class="card-light card-accent-top-gold">
            <div>
              <div class="badge-step" style="color: var(--color-gold);">02 / Уход зарубежных PMS</div>
              <div style="font-size: 38px; font-weight: 800; color: var(--color-gold); margin: 8px 0 4px;">1С + FIAS</div>
              <div class="card-title-sm">Разрозненность систем</div>
              <p class="card-text-sm" style="margin-top: 8px;">Уход Oracle Opera и зоопарк PMS (1С:Отель, TravelLine, iiko) без единой транзакционной шины порождают дубли списаний и сбои при выезде.</p>
            </div>
            <div class="card-foot">→ Цель: детерминированный Outbox-шлюз</div>
          </div>

          <div class="card-light card-accent-top-blue">
            <div>
              <div class="badge-step" style="color: var(--color-blue);">03 / Регуляторика 2026</div>
              <div style="font-size: 38px; font-weight: 800; color: var(--color-blue); margin: 8px 0 4px;">152 / 572</div>
              <div class="card-title-sm">ПП РФ № 1912 и 420-ФЗ</div>
              <p class="card-text-sm" style="margin-top: 8px;">Ужесточение локализации ПДн (152-ФЗ ч. 5 ст. 18), запрет нелицензированной биометрии (572-ФЗ), сверка по ПП РФ № 1912 и оборотные штрафы по 420-ФЗ.</p>
            </div>
            <div class="card-foot">→ Цель: суверенный нормативный контур в РФ</div>
          </div>
        </div>

        <div class="card-light card-subtle card-accent-left" style="padding: 12px 18px;">
          <div class="badge-step">Постановка задачи проекта</div>
          <div style="font-size: 13px; font-weight: 700;">
            Создать не «чат-бот для галочки», а сквозную систему перехвата сбоев и автоматизации рутины без эффекта «Double Deviation» на базе CJM Evaluation Engine с нормативным контуром.
          </div>
        </div>

        <div class="slide-status-line">
          <div><span class="slide-badge-num">03 / 10</span><span>Аналитика HoReCa РФ и нормативная база 2026 г.</span></div>
          <span>Обоснование актуальности</span>
        </div>
      </section>

      <!-- СЛАЙД 4: АРХИТЕКТУРА КОМПЛЕКСА (C4 CONTAINER) -->
      <section class="slide" data-slide="4">
        <div>
          <div class="eyebrow">Системная архитектура • Контейнерная диаграмма C4</div>
          <h2 class="display-title">Архитектура комплекса и <span class="serif-accent">суверенный стек.</span></h2>
          <p class="slide-desc">4 слоя: Ingress → Redaction Gateway &amp; Kafka → ИИ-ядро ({gpu['gpu_count']}× L40S N+1 в ЦОД MWS + RAG Qdrant) → Hospitality Hub.</p>
        </div>

        <div style="display: grid; grid-template-columns: 1.85fr 1fr; gap: 16px; flex: 1; min-height: 0; margin: 10px 0;">
          <div class="figure-frame">
            <img src="mvp/artifacts/figures/fig2_c4_architecture.png" alt="Контейнерная C4-диаграмма комплекса ИИ-консьерж Cosmos">
            <div class="figure-caption">Рисунок 2 — Контейнерная C4-диаграмма программно-аппаратного комплекса «ИИ-консьерж Cosmos»</div>
          </div>

          <div style="display: flex; flex-direction: column; justify-content: space-between; gap: 8px;">
            <div class="card-light card-accent-left" style="padding: 11px 14px;">
              <div class="badge-step">01 / Ingress</div>
              <div class="card-title-sm" style="font-size: 12.5px;">Омниканальный вход</div>
              <div class="card-text-sm">Web PWA (QR номера), Telegram Mini App, Smart TV, киоски и АРМ СПиР.</div>
            </div>
            <div class="card-light card-accent-left-blue" style="padding: 11px 14px;">
              <div class="badge-step" style="color: var(--color-blue);">02 / Redaction Gateway &amp; Kafka</div>
              <div class="card-title-sm" style="font-size: 12.5px;">Маскирование ПДн и шина</div>
              <div class="card-text-sm">Обезличивание до LLM (152-ФЗ / РКН № 140), разделение потоков CJM и CV.</div>
            </div>
            <div class="card-light card-accent-left-green" style="padding: 11px 14px;">
              <div class="badge-step" style="color: var(--color-green);">03 / ИИ-ядро (ЦОД MWS)</div>
              <div class="card-title-sm" style="font-size: 12.5px;">{gpu['gpu_count']}× L40S N+1 + RAG Qdrant</div>
              <div class="card-text-sm">{gpu['servers_count']} сервера ({gpu['active_gpus']} Active + {gpu['standby_gpus']} Standby), Qwen 2.5 (Apache 2.0) / GigaChat 3.1 (MIT), Outlines FSM, изоляция по hotel_id.</div>
            </div>
            <div class="card-light" style="border-left: 4px solid var(--color-gold); padding: 11px 14px;">
              <div class="badge-step" style="color: var(--color-gold);">04 / Hospitality Hub</div>
              <div class="card-title-sm" style="font-size: 12.5px;">1С OData v3 / Opera FIAS / iiko</div>
              <div class="card-text-sm">Transactional Outbox (в MVP на имитации PMS/POS) и шлюз KNX/BACnet для Smart HVAC.</div>
            </div>
          </div>
        </div>

        <div class="slide-status-line">
          <div><span class="slide-badge-num">04 / 10</span><span>Размещение в суверенном ЦОД Cloud MWS (152-ФЗ, УЗ-1)</span></div>
          <span>Отказоустойчивость N+1</span>
        </div>
      </section>

      <!-- СЛАЙД 5: ПСИХОЛОГИЯ СЕРВИСА, MDP, GFS, CRI(t) v2 И HOLD-OUT -->
      <section class="slide" data-slide="5">
        <div>
          <div class="eyebrow">Психология сервиса, MDP и маршрутизация Human-in-the-Loop</div>
          <h2 class="display-title">CRI(t) v2, GFS и <span class="serif-accent">hold-out (N = {ho['dataset_size']}).</span></h2>
          <p class="slide-desc">Отказ от псевдоантропоморфизма (Mori; Gray &amp; Wegner), de Matos (2007), Choi et al. (2021, JSR) и рамка MDP M = ⟨S, A, P, R, γ⟩.</p>
        </div>

        <div style="display: grid; grid-template-columns: 1fr 1.55fr; gap: 16px; flex: 1; min-height: 0; margin: 10px 0;">
          <div class="card-light card-accent-left" style="padding: 12px 15px; justify-content: space-between;">
            <div>
              <div class="badge-step">Рамка MDP и индекс GFS (0,50 / 0,50)</div>
              <p class="card-text-sm" style="font-size: 11.2px; margin-bottom: 6px;">
                MDP <b>M = ⟨S, A, P, R, γ⟩</b>: до накопления логов пилота действует эвристическая политика <b>π<sub>CRI</sub>(s<sub>t</sub>)</b>.
                Интегральный индекс <b>GFS = 0,50·max + 0,50·mean</b> (экспертные веса, мгновенный оверрайд Зоны 3 по CRI(t)).
              </p>
              <div class="badge-step" style="color: var(--color-green); margin-top: 6px;">Функц. тест правил (N = {cjm['dataset_size']}, не обобщение)</div>
              <div style="font-size: 11.4px; font-weight: 800; color: var(--color-green); line-height: 1.38;">
                • Зоны: {fmt_ru(cjm['zone_accuracy_v1_pct'], 0)}% → {fmt_ru(cjm['zone_accuracy_v2_pct'], 0)}% • Аварии: {cjm['emergency_caught_v2']}/{cjm['emergency_count']} (было {cjm['emergency_caught_v1']}/{cjm['emergency_count']})<br>
                • VIP-шум: {cjm['vip_false_escalations_v1']}/{cjm['vip_neutral_total']} → {cjm['vip_false_escalations_v2']}/{cjm['vip_neutral_total']} • ABSA: {fmt_ru(cjm['aspect_accuracy_pct'], 0)}%
              </div>
            </div>
            <div style="border-top: 1px solid var(--border-light); padding-top: 7px;">
              <div class="badge-step" style="color: var(--color-blue);">Отложенный hold-out (N = {ho['dataset_size']}, тег {ho['frozen_tag']}, κ = Н/Д)</div>
              <div style="font-size: 10.1px; color: var(--text-main); line-height: 1.30;">
                50+25 кейсов по регламенту сгенерированы и размечены изолированным субагентом ИИ:<br>
                • <b>Recall аварий (n=17): CRI v2 {fmt_ru(ho_v2['emergency_recall_pct'], 1)}% {fmt_ci_ru(ho_v2['emergency_recall_wilson_95'])} ({ho_v2['emergency_caught']}/17)</b> vs <b>TF-IDF+LR+метаданные {fmt_ru(ho_lr['emergency_recall_pct'], 1)}% {fmt_ci_ru(ho_lr['emergency_recall_wilson_95'])} ({ho_lr['emergency_caught']}/17)</b> (v1 0,0%, Kw+S 70,6%)<br>
                • Зоны / Зона 2 / 3: CRI v2 {fmt_ru(ho_v2['zone_accuracy_pct'], 1)}% (Зона 2 = {ho_v2['confusion_matrix'][1][1]}/27 = 3,7%, Зона 3 = {fmt_ru(ho_v2['zone3_recall_pct'], 1)}%; 63/75 → Зона 1 ≈ конст. 32,0%) vs TF-IDF+LR+метаданные {fmt_ru(ho_lr['zone_accuracy_pct'], 1)}% ({fmt_ru(ho_lr['zone3_recall_pct'], 1)}%); {ho_v2['vip_false_escalations']}/{ho_v2['vip_neutral_total']} VIP FP ({ho_v2['confusion_matrix'][0][2]}/24)<br>
                • Макнемар vs TF-IDF+LR+метаданные: ({mc_lr['discordant_a_only']}, {mc_lr['discordant_b_only']}), <b>p = {format_sci_ru(float(mc_lr['p_value']))}</b> (стиль синтетики + метаданные) → RuBERT/LLM и CRI v2.1.
              </div>
            </div>
          </div>

          <div class="figure-frame">
            <img src="mvp/artifacts/figures/fig1_hitl_ablation.png" alt="Архитектура маршрутизации Human-in-the-Loop CRI v2: функц. тест и отложенный hold-out">
            <div class="figure-caption">Рисунок 1 — Архитектура Human-in-the-Loop (CRI v2): функц. тест (n={cjm['dataset_size']}) и отложенный hold-out (n={ho['dataset_size']})</div>
          </div>
        </div>

        <div class="formula-bar" style="flex-direction: column; align-items: flex-start; gap: 3px; padding: 8px 14px; font-size: 13px;">
          <div>
            <span style="font-size: 10.5px; font-weight: 800; color: var(--flame); text-transform: uppercase; margin-right: 6px;">CRI(t) v2:</span>
            <span>
              <b>CRI(t) = max(C<sub>sev</sub>(t),</b>
              0,40·max(0, −S<sub>ABSA</sub>(t)) +
              0,25·min(1; N<sub>повт</sub>(t)/3) +
              0,20·min(1; T<sub>wait</sub>(t)/(2·T<sub>SLA</sub>)) +
              0,15·E<sub>prior</sub><b>)</b>
            </span>
          </div>
          <div style="font-size: 11.5px; font-weight: 700; color: var(--text-muted);">
            GFS = 0,50·max m<sub>k</sub> + 0,50·mean m<sub>k</sub> • Зоны: &lt; 0,40 (ИИ) | [0,40; 0,70) (СПиР) | ≥ 0,70 (DM) • MDP: политика π<sub>CRI</sub>(s<sub>t</sub>)
          </div>
        </div>

        <div class="slide-status-line">
          <div><span class="slide-badge-num">05 / 10</span><span>Тег {ho['frozen_tag']} зафиксирован до разметки hold-out</span></div>
          <span>Функц. тест 100/100 и отложенный hold-out N = {ho['dataset_size']}</span>
        </div>
      </section>

      <!-- СЛАЙД 6: ОТКРЫТЫЙ MVP-ПРОТОТИП -->
      <section class="slide" data-slide="6">
        <div>
          <div class="eyebrow">Открытый MVP-прототип • Cosmos Hospitality Hub</div>
          <h2 class="display-title">Transactional Outbox, <span class="serif-accent">Guardrails и выбор LLM.</span></h2>
          <p class="slide-desc">FastAPI + SQLite + Pydantic v2, суверенный стек Qwen 2.5 / GigaChat и нагрузка {fmt_ru(gpu['total_api_calls_per_month'] / 1e6, 2)} млн вызов./мес.</p>
        </div>

        <div style="display: grid; grid-template-columns: 1.60fr 1fr; gap: 16px; flex: 1; min-height: 0; margin: 10px 0;">
          <div class="figure-frame">
            <img src="mvp/artifacts/figures/fig5_mvp_dashboard.png" alt="Снимок верифицированного прогона MVP">
            <div class="figure-caption">Рисунок 4 — Снимок верифицированного прогона прототипа Cosmos Hospitality Hub MVP</div>
          </div>

          <div style="display: flex; flex-direction: column; justify-content: space-between; gap: 8px;">
            <div class="card-light card-accent-left" style="padding: 10px 14px;">
              <div class="badge-step">01 / Transactional Outbox (имитация PMS)</div>
              <div class="card-title-sm" style="font-size: 12.5px;">1С OData v3 + Opera FIAS PI</div>
              <p class="card-text-sm" style="font-size: 11.4px; margin-top: 3px;">
                Read-before-Retry на имитации PMS дает {odata['duplicate_charges']} дублей за {odata['repeat_clicks']} повтора (FIAS ACK drop = {fias['duplicate_charges']}). Pre-Checkout Barrier: <b>{barrier['blocked_status_code']} → {barrier['final_status_code']}</b>.
              </p>
            </div>
            <div class="card-light card-accent-left-green" style="padding: 10px 14px;">
              <div class="badge-step" style="color: var(--color-green);">02 / Guardrails &amp; Выбор LLM</div>
              <div class="card-title-sm" style="font-size: 12.5px;">{gp['passed_cases']}/{gp['total_cases']} (100%) • Qwen 2.5 / GigaChat 3.1</div>
              <p class="card-text-sm" style="font-size: 11.2px; margin-top: 3px;">
                Блок стоп-листов ({gp['stoplist_blocked']}), аллергенов ({gp['allergen_conflicts_blocked']}), цен ({gp['price_overrides_blocked']}) и {gp['pii_entities_masked']}/{gp['pii_entities_total']} ПДн. Прод: <b>Qwen 2.5 14B/32B (Apache 2.0)</b>, <b>GigaChat-3.1-Lightning (10B)</b> / <b>20B-A3B (MIT)</b> под vLLM+Outlines; Ultra (702B) не влезает в 12× L40S без жёсткой квантизации.
              </p>
            </div>
            <div class="card-light card-accent-left-blue" style="padding: 10px 14px;">
              <div class="badge-step" style="color: var(--color-blue);">03 / CPU-скоринг правил vs LLM и нагрузка</div>
              <div class="card-title-sm" style="font-size: 12.5px;">CPU правила: p50 = {fmt_ru(cjm['latency_ms']['p50'], 2)} мс, p95 = {fmt_ru(cjm['latency_ms']['p95'], 2)} мс</div>
              <p class="card-text-sm" style="font-size: 11.2px; margin-top: 3px;">
                Скоринг без LLM-инференса на одной машине (Guardrails p95 = {fmt_ru(gp['latency_ms']['p95'], 2)} мс) отдельно от бюджета голоса (~650–850 мс). Нагрузка: {fmt_ru(gpu['occupied_rooms_daily'], 0)} × 6,0 × {fmt_ru(gpu['turns_per_contact'], 1)} репл. × 0,40 × 30,42 × 1,15 = <b>{fmt_ru(gpu['total_api_calls_per_month'] / 1e6, 2)} млн вызов./мес.</b> (запас на 100% номеров при выгодах для 35% adoption).
              </p>
            </div>
          </div>
        </div>

        <div class="slide-status-line">
          <div><span class="slide-badge-num">06 / 10</span><span>Код MVP: <a href="{GITHUB_REPO_URL}" target="_blank" rel="noopener noreferrer" style="color: var(--color-blue); text-decoration: underline;">github.com/kkonstantin08/cosmos-ai-concierge</a></span></div>
          <span>Точный биллинг и детерминизм схем</span>
        </div>
      </section>

      <!-- СЛАЙД 7: ПРАВОВОЙ КОМПЛАЕНС 2026 И ZERO-BIOMETRIC EDGE CV -->
      <section class="slide" data-slide="7">
        <div>
          <div class="eyebrow">Правовой комплаенс 2026 • 152-ФЗ, 572-ФЗ, ПП РФ № 1912, РКН № 140</div>
          <h2 class="display-title">Zero-Biometric Edge CV и <span class="serif-accent">разделение контуров.</span></h2>
          <p class="slide-desc">Контур спроектирован так, чтобы не обрабатывать биометрические ПДн в смысле 572-ФЗ; сверка личности на киоске разделена по ПП РФ № 1912.</p>
        </div>

        <div class="figure-frame" style="flex: 1.15; margin: 8px 0;">
          <img src="mvp/artifacts/figures/fig3_zero_biometric_cv.png" alt="Контур небиометрической видеоаналитики Zero-Biometric Edge CV">
          <div class="figure-caption">Доп. схема (репозиторий) — Контур небиометрической видеоаналитики Zero-Biometric Edge CV и разграничение контуров по ПП РФ № 1912</div>
        </div>

        <div class="grid-3col" style="flex: 0.72; margin-bottom: 6px;">
          <div class="card-light card-accent-top-green" style="padding: 12px 15px;">
            <div class="badge-step" style="color: var(--color-green);">01 / Edge CV в RAM /dev/shm (572-ФЗ)</div>
            <div class="card-title-sm" style="font-size: 12.2px;">TTL &lt; {int(cv['max_frame_lifetime_threshold_ms'])} мс • {cv['disk_bytes_written']} байт на диске</div>
            <p class="card-text-sm" style="font-size: 11.1px;">Спроектирован так, чтобы не обрабатывать биометрические ПДн (572-ФЗ); тест на синтетических кадрах (без YOLO в MVP) на одной машине: max = {fmt_ru(cv['max_frame_lifetime_ms'], 2)} мс (avg {fmt_ru(cv['avg_frame_lifetime_ms'], 2)} мс), {cv['biometric_vectors_stored']} биовекторов, Литтл ({cv['exact_matches_0_to_15']}/{cv['total_calibration_frames']}).</p>
          </div>
          <div class="card-light card-accent-top-flame" style="padding: 12px 15px;">
            <div class="badge-step">02 / Сверка личности (ПП РФ № 1912)</div>
            <div class="card-title-sm" style="font-size: 12.2px;">ЕБС / Госуслуги (резерв: видеооператор)</div>
            <p class="card-text-sm" style="font-size: 11.3px;">ПП РФ от 27.11.2025 № 1912: идентификация при заселении через ЕБС / Госуслуги, при отсутствии — резервный 5-сек. видеозвонок оператору СПиР; учёт МВД (713 / 109-ФЗ).</p>
          </div>
          <div class="card-light card-accent-top-blue" style="padding: 12px 15px;">
            <div class="badge-step" style="color: var(--color-blue);">03 / RedactionGateway &amp; Flush</div>
            <div class="card-title-sm" style="font-size: 12.2px;">Приказ РКН № 140 • 152-ФЗ • 323-ФЗ • 402-ФЗ</div>
            <p class="card-text-sm" style="font-size: 11.3px;">Обезличивание по Приказу РКН от 19.06.2025 № 140 (ГОСТ «Кузнечик»), редирект в ГК «МЕДСИ» (ст. 10 152-ФЗ / 323-ФЗ) и RoomSessionFlush при выезде (402-ФЗ).</p>
          </div>
        </div>

        <div class="slide-status-line">
          <div><span class="slide-badge-num">07 / 10</span><span>Нулевой риск оборотных штрафов по 420-ФЗ</span></div>
          <span>Strict Non-Biometric Pipeline</span>
        </div>
      </section>

      <!-- СЛАЙД 8: ЭКОНОМЕТРИКА, SMART HVAC И ФИНАНСЫ USALI 12TH -->
      <section class="slide" data-slide="8">
        <div>
          <div class="eyebrow">Эконометрика (Anderson) • {html_lib.escape(fin['accounting_standard'])} • adoption {int(params['guest_adoption_rate']*100)}%, p_detect = 0,50 (цель Фазы 1), WACC = {int(params['discount_rate'] * 100)}%</div>
          <h2 class="display-title">Финансовая модель и <span class="serif-accent">Smart HVAC.</span></h2>
          <p class="slide-desc">ΔGRI +{fmt_ru(rep['delta_gri_pp'], 2)} п.п. • {fmt_ru(labor['fte_saved'], 1)} FTE (остаток штата {int(round(labor['remaining_headcount']))} чел.) • −{int(round(params['overlap_haircut']*100))}% overlap_haircut • HVAC ({fmt_ru(hvac['eligible_rooms'], 0)} н.): ~{fmt_ru(hvac['net_savings_mln'], 1)} млн/г., ~{fmt_ru(hvac['payback_years'], 1)} года.</p>
        </div>

        <div class="figure-frame" style="flex: 1.15; margin: 8px 0;">
          <img src="mvp/artifacts/figures/fig4_financial_dynamics.png" alt="Финансовая динамика 36 мес. и структура EBITDA">
          <div class="figure-caption">Рисунок 3 — Финансовая динамика пофазного внедрения (36 мес.) и структура прироста EBITDA Cosmos HG</div>
        </div>

        <div class="grid-3col" style="flex: 0.72; margin-bottom: 6px;">
          <div class="card-light card-accent-top-blue" style="padding: 11px 14px;">
            <div class="badge-step" style="color: var(--color-blue);">Сц. 1 • IT Core ({fmt_ru(s1['capex_mln'], 2)} млн ₽)</div>
            <div class="card-title-sm" style="font-size: 13px;">Net CF: +{fmt_ru(s1['net_cf_runrate_mln'], 2)} млн ₽/год</div>
            <p class="card-text-sm" style="font-size: 10.6px; line-height: 1.32;">CAPEX: <b>{fmt_ru(s1['capex_mln'], 2)} млн</b> • OPEX: <b>{fmt_ru(s1['opex_mln'], 2)} млн</b> ({fmt_ru(gpu['cloud_annual_mln'], 2)} + {fmt_ru(s1['opex_breakdown_mln']['platform_support_24_7'], 2)})<br>Окупаемость: <b>{fmt_ru(s1['payback_calendar_months'], 1)} {fmt_payback_band_ru(s1['assumption_band'])} мес.</b> • IRR: <b>{fmt_ru(s1['irr_annual_pct'], 1)}% {fmt_irr_band_ru(s1['assumption_band'])}</b><br>NPV: <b>{fmt_band_int_ru(s1['assumption_band'])} млн</b> (база {fmt_ru(s1['npv_3y_mln'], 1)}; NPV &gt; 0 уже при ΔGRI = 0)<br>p<sub>detect</sub>=0,25 (≈k<sub>RU</sub>=0,25): <b>+{fmt_ru(sens_pd['s1']['0.25']['npv_3y_mln'], 1)}</b> • ОТА/допр.: <b>+{fmt_ru(sens_comm['s1']['npv_3y_mln'], 1)}</b> (песс. −13)</p>
          </div>
          <div class="card-light card-accent-top-gold" style="padding: 11px 14px;">
            <div class="badge-step" style="color: var(--color-gold);">Сц. 2 • Ядро + Киоски + HVAC ({fmt_ru(hvac['eligible_rooms'], 0)} н.)</div>
            <div class="card-title-sm" style="font-size: 13px;">Net CF: +{fmt_ru(s2['net_cf_runrate_mln'], 2)} млн ₽/год</div>
            <p class="card-text-sm" style="font-size: 10.6px; line-height: 1.32;">CAPEX: <b>{fmt_ru(s2['capex_mln'], 2)} млн</b> • OPEX: <b>{fmt_ru(s2['opex_mln'], 2)} млн/год</b> • −{fmt_ru(hvac['co2_total_tons'], 0)} т CO₂<br>Окупаемость: <b>{fmt_ru(s2['payback_calendar_months'], 1)} {fmt_payback_band_ru(s2['assumption_band'])} мес.</b> • IRR: <b>{fmt_ru(s2['irr_annual_pct'], 1)}% {fmt_irr_band_ru(s2['assumption_band'])}</b><br>NPV: <b>{fmt_band_int_ru(s2['assumption_band'])} млн</b> (база {fmt_ru(s2['npv_3y_mln'], 1)})<br>p<sub>detect</sub>=0,25: <b>+{fmt_ru(sens_pd['s2']['0.25']['npv_3y_mln'], 1)}</b> ≈ k<sub>RU</sub> = 0,25 ({fmt_ru(sens_s2_kru['npv_3y_mln'], 1)}) • Комб. стресс: <b>{fmt_ru(sens_comm['s2']['npv_3y_mln'], 1)}</b></p>
          </div>
          <div class="card-light card-accent-top-flame" style="padding: 11px 14px;">
            <div class="badge-step">Сц. 3 • Holding + 12× L40S + Партнеры</div>
            <div class="card-title-sm" style="font-size: 13px;">Net CF: +{fmt_ru(s3['net_cf_runrate_mln'], 2)} млн ₽/год</div>
            <p class="card-text-sm" style="font-size: 10.6px; line-height: 1.32;">CAPEX: <b>{fmt_ru(s3['capex_mln'], 2)} млн</b> • OPEX: <b>{fmt_ru(s3['opex_mln'], 2)} млн</b> (12× L40S −{fmt_ru(gpu['annual_opex_savings_mln'], 2)} млн)<br>Окупаемость: <b>{fmt_ru(s3['payback_calendar_months'], 1)} {fmt_payback_band_ru(s3['assumption_band'])} мес.</b> • IRR: <b>{fmt_ru(s3['irr_annual_pct'], 1)}% {fmt_irr_band_ru(s3['assumption_band'])}</b><br>NPV: <b>{fmt_band_int_ru(s3['assumption_band'])} млн</b> (база {fmt_ru(s3['npv_3y_mln'], 1)}) • GMV {fmt_ru(s3['partner_ecosystem_gmv_mln'], 1)} млн<br>p<sub>detect</sub>=0,25: <b>+{fmt_ru(sens_pd['s3']['0.25']['npv_3y_mln'], 1)}</b> • Комб. стресс: <b>{fmt_ru(sens_comm['s3']['npv_3y_mln'], 1)}</b> → старт с С1</p>
          </div>
        </div>

        <div class="slide-status-line">
          <div><span class="slide-badge-num">08 / 10</span><span>Модель в mvp/finance_model.py • Интервалы [Песс.; Опт.] из единой цепочки допущений</span></div>
          <span>Партнерский GMV приведен справочно</span>
        </div>
      </section>

      <!-- СЛАЙД 9: ДОРОЖНАЯ КАРТА И ПАРТНЕРСКАЯ ЭКОСИСТЕМА -->
      <section class="slide" data-slide="9">
        <div>
          <div class="eyebrow">Масштабирование Stage-Gate • {hotels} отеля, {rooms} номеров</div>
          <h2 class="display-title">Дорожная карта 18 мес. и <span class="serif-accent">партнерская экосистема.</span></h2>
          <p class="slide-desc">Ядро С1 (IT Core, CAPEX {fmt_ru(s1['capex_mln'], 2)} млн ₽) → прикладные расширения (киоски, Smart HVAC, Club 2.0); пилот оценивается методикой SCM.</p>
        </div>

        <div class="grid-4col" style="flex: 1.05; margin: 10px 0 8px;">
          {phase_cards_html}
        </div>

        <div class="grid-4col" style="flex: 0.68; margin-bottom: 8px;">
          {partner_cards_html}
        </div>

        <div class="card-light card-subtle card-accent-left-blue" style="padding: 10px 16px;">
          <div class="badge-step" style="color: var(--color-blue);">Ядро С1 → расширения и методика пилотной оценки (GMV {fmt_ru(partners_data['partner_ecosystem_gmv_mln'], 1)} млн ₽/год)</div>
          <div style="font-size: 12px; font-weight: 600;">
            Старт с ядра С1 (IT Core) и последующее подключение расширений (киоски, Smart HVAC, Cosmos Club 2.0 с контекстным ранжированием по фазе CJM); методика будущего пилота Фазы 1 использует синтетический контроль SCM (Abadie et al.).
          </div>
        </div>

        <div class="slide-status-line">
          <div><span class="slide-badge-num">09 / 10</span><span>Контрастный пилот в Фазе 1: Семеновская (120 н.) + Изумрудный Лес (143 н.)</span></div>
          <span>Полный охват сети РФ</span>
        </div>
      </section>

      <!-- СЛАЙД 10: ЗАКЛЮЧЕНИЕ И КЛЮЧЕВЫЕ ВЫВОДЫ -->
      <section class="slide" data-slide="10">
        <div>
          <div class="eyebrow">Заключение • Пп. 1.4 и 1.5 Приложения № 3</div>
          <h2 class="display-title">Заключение и <span class="serif-accent">ключевые выводы.</span></h2>
          <p class="slide-desc">Все 5 задач исследования доведены до проверяемого открытого MVP-стенда, честного hold-out и модели USALI 12th.</p>
        </div>

        <div style="display: grid; grid-template-columns: 1.55fr 1fr; gap: 16px; flex: 1; min-height: 0; margin: 10px 0;">
          <div class="card-light card-accent-left" style="padding: 14px 18px; justify-content: flex-start; gap: 8px;">
            <div class="badge-step">Ключевые выводы по 5 задачам исследования</div>
            <div style="font-size: 10.6px; line-height: 1.31;">
              <p style="margin-bottom: 4px;"><b>1. MDP, CRI(t) v2 и GFS:</b> функц. тест ({cjm['dataset_size']} д.): {fmt_ru(cjm['zone_accuracy_v1_pct'], 0)}% → {fmt_ru(cjm['zone_accuracy_v2_pct'], 0)}%, {cjm['emergency_caught_v2']}/{cjm['emergency_count']} аварий (CPU p50 = {fmt_ru(cjm['latency_ms']['p50'], 2)} мс на одной машине); отложенный hold-out (N={ho['dataset_size']}, {ho['frozen_tag']}, κ=Н/Д): recall аварий <b>{fmt_ru(ho_v2['emergency_recall_pct'], 1)}% {fmt_ci_ru(ho_v2['emergency_recall_wilson_95'])} ({ho_v2['emergency_caught']}/17)</b> vs <b>{fmt_ru(ho_lr['emergency_recall_pct'], 1)}% {fmt_ci_ru(ho_lr['emergency_recall_wilson_95'])} ({ho_lr['emergency_caught']}/17)</b> TF-IDF+LR+метаданные (зоны {fmt_ru(ho_v2['zone_accuracy_pct'], 1)}% vs {fmt_ru(ho_lr['zone_accuracy_pct'], 1)}%, Зона 2 = 1/27 = 3,7%, 63/75 → Зона 1 ≈ конст. 32,0%); 0/10 VIP FP → RuBERT/LLM и CRI v2.1 на новом наборе.</p>
              <p style="margin-bottom: 4px;"><b>2. Отказоустойчивая архитектура и LLM:</b> двухуровневый контур (Qwen 2.5 14B/32B Apache 2.0, GigaChat-3.1-Lightning и 20B-A3B MIT под vLLM+Outlines), Transactional Outbox (в MVP на имитации PMS 1С OData v3 / Opera FIAS PI: 0 дублей, барьер 409 → 200) и {gp['passed_cases']}/{gp['total_cases']} Guardrails.</p>
              <p style="margin-bottom: 4px;"><b>3. Правовой комплаенс РФ:</b> 152/323-ФЗ, Приказ РКН № 140 ({gp['pii_entities_masked']}/{gp['pii_entities_total']} ПДн, МЕДСИ, RoomSessionFlush), ПП РФ № 1912 на киоске; Edge CV в RAM /dev/shm на синтетических кадрах (без YOLO в MVP) спроектирован так, чтобы не обрабатывать биометрические ПДн в смысле 572-ФЗ (0 Б, max {fmt_ru(cv['max_frame_lifetime_ms'], 2)} мс &lt; {int(cv['max_frame_lifetime_threshold_ms'])} мс).</p>
              <p style="margin-bottom: 5px;"><b>4. Расширения ядра:</b> Smart HVAC на {fmt_ru(hvac['eligible_rooms'], 0)} пригодных н. (чистая экономия ~{fmt_ru(hvac['net_savings_mln'], 1)} млн ₽/год, окуп. ~{fmt_ru(hvac['payback_years'], 1)} года, −{fmt_ru(hvac['co2_total_tons'], 0)} т CO₂/год) и брокер Cosmos Club 2.0 (партнерский GMV {fmt_ru(s3['partner_ecosystem_gmv_mln'], 1)} млн ₽/год).</p>
              <p><b>5. Экономика USALI 12th и методика SCM:</b> при adoption 35%, −15% haircut, {fmt_ru(labor['fte_saved'], 1)} FTE (остаток штата {int(round(labor['remaining_headcount']))} чел.): NPV за 36 мес. — {fmt_band_int_ru(s1['assumption_band'])} млн (С1), {fmt_band_int_ru(s2['assumption_band'])} млн (С2) и {fmt_band_int_ru(s3['assumption_band'])} млн ₽ (С3); при комб. стрессе С1 сохраняет +10,6 млн (старт с С1), пилот по методике SCM.</p>
            </div>
          </div>

          <div style="display: flex; flex-direction: column; gap: 10px;">
            <div class="card-light card-dark" style="padding: 12px 15px;">
              <div class="badge-step">Апробация и код (тег {ho['frozen_tag']})</div>
              <div style="font-size: 11.6px; font-weight: 700; line-height: 1.44; margin-top: 3px;">
                • 133 автоматизированных pytest-проверок (-W error)<br>
                • Hold-out N={ho['dataset_size']} • 14/14 Guardrails • 0 дублей • 0 Б видео<br>
                • GitHub: <a href="{GITHUB_REPO_URL}" target="_blank" rel="noopener noreferrer" style="color: #fdba74; text-decoration: underline;">{GITHUB_REPO_URL}</a><br>
                • Slides: <a href="{GITHUB_PAGES_URL}" target="_blank" rel="noopener noreferrer" style="color: #93c5fd; text-decoration: underline;">{GITHUB_PAGES_URL}</a>
              </div>
            </div>

            <div class="card-light card-accent-top-blue" style="flex: 1; padding: 12px 15px; justify-content: flex-start; gap: 5px;">
              <div class="badge-step" style="color: var(--color-blue);">Ключевые источники (п. 1.5)</div>
              <ol style="padding-left: 16px; font-size: 10.9px; color: var(--text-muted); line-height: 1.38;">
                <li>152-ФЗ (ред. 08.08.2024 № 233-ФЗ), КоАП (30.11.2024 № 420-ФЗ), 323/402/572-ФЗ.</li>
                <li>ПП РФ от 27.11.2025 № 1912 (0001202511300001); Приказ РКН № 140 (0001202508010002).</li>
                <li>Пресс-релиз Cosmos HG / АФК «Система» (cosmosgroup.ru, 15.04.2026: 20,9 млрд ₽).</li>
                <li>USALI 12th (HFTP, 2024); Anderson C. K. (Cornell CHR, 2012, P. 6–11).</li>
                <li>de Matos (2007); Choi et al. (2021, JSR); Willard &amp; Louf (2023, Outlines).</li>
                <li>Hospitality Tech (Rose: +30% трат — наблюдаемая корреляция); Abadie (2010, SCM).</li>
              </ol>
            </div>
          </div>
        </div>

        <div class="slide-status-line">
          <div><span class="slide-badge-num">10 / 10</span><span>Работа полностью готова к защите и пилотному внедрению</span></div>
          <span style="font-weight: 800; color: var(--flame);">Спасибо за внимание! Готов ответить на вопросы.</span>
        </div>
      </section>
    </div>
  </div>

  <script>
    let currentSlide = 1;
    const totalSlides = 10;
    const slides = document.querySelectorAll('.slide');
    const progressBar = document.getElementById('progressBar');
    const btnPrev = document.getElementById('btnPrev');
    const btnNext = document.getElementById('btnNext');

    function goToSlide(n) {{
      currentSlide = Math.max(1, Math.min(totalSlides, n));
      slides.forEach(s => s.classList.remove('active'));
      const target = document.querySelector(`.slide[data-slide="${{currentSlide}}"]`);
      if (target) target.classList.add('active');
      if (progressBar) progressBar.style.width = `${{(currentSlide / totalSlides) * 100}}%`;
    }}

    if (btnPrev) btnPrev.addEventListener('click', (e) => {{ e.stopPropagation(); goToSlide(currentSlide - 1); }});
    if (btnNext) btnNext.addEventListener('click', (e) => {{ e.stopPropagation(); goToSlide(currentSlide + 1); }});

    document.querySelector('.slide-viewport').addEventListener('click', (e) => {{
      if (e.target.closest('a') || e.target.closest('button')) return;
      const rect = e.currentTarget.getBoundingClientRect();
      if (e.clientX - rect.left < rect.width * 0.25) goToSlide(currentSlide - 1);
      else goToSlide(currentSlide + 1);
    }});

    document.addEventListener('keydown', (e) => {{
      if (e.key === 'ArrowRight' || e.key === 'PageDown' || e.key === ' ') {{
        e.preventDefault();
        goToSlide(currentSlide + 1);
      }} else if (e.key === 'ArrowLeft' || e.key === 'PageUp') {{
        goToSlide(currentSlide - 1);
      }} else if (e.key === 'Home') {{
        goToSlide(1);
      }} else if (e.key === 'End') {{
        goToSlide(totalSlides);
      }} else if (e.key === 'f' || e.key === 'F') {{
        if (!document.fullscreenElement) document.documentElement.requestFullscreen().catch(() => {{}});
        else document.exitFullscreen().catch(() => {{}});
      }}
    }});

    let wheelCooldown = false;
    window.addEventListener('wheel', (e) => {{
      if (wheelCooldown) return;
      if (Math.abs(e.deltaY) > 30) {{
        goToSlide(e.deltaY > 0 ? currentSlide + 1 : currentSlide - 1);
        wheelCooldown = true;
        setTimeout(() => {{ wheelCooldown = false; }}, 380);
      }}
    }}, {{ passive: true }});

    goToSlide(1);
  </script>
</body>
</html>
"""


def main() -> Path:
    metrics = load_metrics()
    html_content = build_html(metrics)
    OUTPUT_HTML_PATH.write_text(html_content, encoding="utf-8")
    print(f"Presentation HTML saved successfully to {OUTPUT_HTML_PATH}")
    return OUTPUT_HTML_PATH


if __name__ == "__main__":
    main()
