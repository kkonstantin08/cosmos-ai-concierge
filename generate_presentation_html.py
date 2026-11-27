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

ROOT_DIR = Path(__file__).resolve().parent
METRICS_PATH = ROOT_DIR / "mvp" / "artifacts" / "metrics_summary.json"
OUTPUT_HTML_PATH = ROOT_DIR / "presentation.html"
GITHUB_REPO_URL = "https://github.com/kkonstantin08/cosmos-ai-concierge"
GITHUB_PAGES_URL = "https://kkonstantin08.github.io/cosmos-ai-concierge/"


def fmt_ru(value: float, decimals: int = 1) -> str:
    """Форматирует число в русском стандарте (пробел разрядов, запятая)."""
    return f"{value:,.{decimals}f}".replace(",", " ").replace(".", ",")


def load_metrics() -> dict[str, Any]:
    """Загружает единый источник верифицированных метрик проекта."""
    return json.loads(METRICS_PATH.read_text(encoding="utf-8"))


def build_html(m: dict[str, Any]) -> str:
    """Формирует полную 10-слайдовую HTML-презентацию из metrics_summary.json."""
    cjm = m["cjm_benchmark"]
    gp = m["guardrails_privacy_benchmark"]
    cv = m["edge_cv_benchmark"]
    hub = m["pms_hub_benchmark"]
    odata = hub["odata_1c_outage_test"]
    fias = hub["opera_fias_ack_drop_test"]
    barrier = hub["pre_checkout_barrier_test"]
    fin = m["finance"]
    base = fin["cosmos_2025"]
    params = fin["parameters"]
    labor = fin["drivers"]["labor_and_turnover"]
    gpu = fin["gpu_tokenomics"]
    hvac = fin["hvac_model"]
    s1 = fin["scenarios"]["s1"]
    s2 = fin["scenarios"]["s2"]
    s3 = fin["scenarios"]["s3"]
    phases = fin["roadmap_phases"]
    partners_data = fin["partner_synergy"]
    partners = partners_data["partners"]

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
          <div class="badge-step">{html_lib.escape('Bronevik B2B / МТС' if pt['partner'] == 'Bronevik B2B' else pt['partner'])}</div>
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
          <p class="slide-desc">Сквозная связка: Проблема HoReCa → CJM &amp; CRI v2 → Суверенный стек &amp; ПП № 1912 → Экономика USALI 12th &amp; Выводы.</p>
        </div>

        <div style="display: flex; flex-direction: column; gap: 11px; margin: 10px 0;">
          <div class="card-light card-accent-left" style="flex-direction: row; align-items: center; justify-content: space-between; padding: 14px 20px;">
            <div style="display: flex; align-items: center; gap: 18px;">
              <span style="font-size: 24px; font-weight: 800; color: var(--flame);">01</span>
              <div>
                <div class="card-title-sm">Проблема HoReCa и постановка задачи</div>
                <div class="card-text-sm">Дефицит персонала СПиР 25–35%, текучесть 70–80% (замена портье 302 тыс. ₽), уход зарубежных PMS и ужесточение 152-ФЗ / 572-ФЗ / ПП РФ № 1912 / 420-ФЗ.</div>
              </div>
            </div>
            <span style="font-size: 13px; font-weight: 800; color: var(--flame); background: var(--card-subtle); padding: 8px 14px; border-radius: 4px;">2 МИН</span>
          </div>

          <div class="card-light card-accent-left" style="flex-direction: row; align-items: center; justify-content: space-between; padding: 14px 20px;">
            <div style="display: flex; align-items: center; gap: 18px;">
              <span style="font-size: 24px; font-weight: 800; color: var(--flame);">02</span>
              <div>
                <div class="card-title-sm">Психология CJM, формула CRI v2 и MVP-стенд</div>
                <div class="card-text-sm">Защита от «Double Deviation» (de Matos, Choi et al.), формула CRI(t) v2, абляция на 100 диалогах и прототип FastAPI + Transactional Outbox + Guardrails.</div>
              </div>
            </div>
            <span style="font-size: 13px; font-weight: 800; color: var(--flame); background: var(--card-subtle); padding: 8px 14px; border-radius: 4px;">3 МИН</span>
          </div>

          <div class="card-light card-accent-left" style="flex-direction: row; align-items: center; justify-content: space-between; padding: 14px 20px;">
            <div style="display: flex; align-items: center; gap: 18px;">
              <span style="font-size: 24px; font-weight: 800; color: var(--flame);">03</span>
              <div>
                <div class="card-title-sm">Суверенный стек, 12× L40S и Zero-Biometric CV</div>
                <div class="card-text-sm">4-слойная архитектура (Kafka, Qdrant, 1С OData v3 / Opera FIAS / iiko), контур очередей в RAM /dev/shm (TTL &lt; 66 мс, 0 байт на диске) и комплаенс ПП РФ № 1912.</div>
              </div>
            </div>
            <span style="font-size: 13px; font-weight: 800; color: var(--flame); background: var(--card-subtle); padding: 8px 14px; border-radius: 4px;">3 МИН</span>
          </div>

          <div class="card-light card-accent-left" style="flex-direction: row; align-items: center; justify-content: space-between; padding: 14px 20px;">
            <div style="display: flex; align-items: center; gap: 18px;">
              <span style="font-size: 24px; font-weight: 800; color: var(--flame);">04</span>
              <div>
                <div class="card-title-sm">Эконометрика USALI 12th, Roadmap и выводы</div>
                <div class="card-text-sm">Модель Андерсона + Smart HVAC (−2 656 т CO₂/год), 3 сценария (Сц. 1–3), дорожная карта на {hotels} отеля ({rooms} н.) и итоговые выводы.</div>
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
              <div class="card-title-sm">Текучесть 70–80% в год</div>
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
            <div class="card-foot">→ Цель: 100% суверенный контур в РФ</div>
          </div>
        </div>

        <div class="card-light card-subtle card-accent-left" style="padding: 12px 18px;">
          <div class="badge-step">Постановка задачи проекта</div>
          <div style="font-size: 13px; font-weight: 700;">
            Создать не «чат-бот для галочки», а сквозную систему перехвата сбоев и автоматизации рутины без эффекта «Double Deviation» на базе CJM Evaluation Engine.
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
              <div class="card-text-sm">{gpu['servers_count']} сервера ({gpu['active_gpus']} Active + {gpu['standby_gpus']} Standby), Outlines FSM, изоляция по hotel_id.</div>
            </div>
            <div class="card-light" style="border-left: 4px solid var(--color-gold); padding: 11px 14px;">
              <div class="badge-step" style="color: var(--color-gold);">04 / Hospitality Hub</div>
              <div class="card-title-sm" style="font-size: 12.5px;">1С OData v3 / Opera FIAS / iiko</div>
              <div class="card-text-sm">Transactional Outbox в PMS/POS и шлюз KNX/BACnet для Smart HVAC.</div>
            </div>
          </div>
        </div>

        <div class="slide-status-line">
          <div><span class="slide-badge-num">04 / 10</span><span>Размещение в суверенном ЦОД Cloud MWS (152-ФЗ, УЗ-1)</span></div>
          <span>Отказоустойчивость N+1</span>
        </div>
      </section>

      <!-- СЛАЙД 5: ПСИХОЛОГИЯ СЕРВИСА, CRI(t) v2 И АБЛЯЦИЯ -->
      <section class="slide" data-slide="5">
        <div>
          <div class="eyebrow">Психология сервиса и маршрутизация Human-in-the-Loop</div>
          <h2 class="display-title">CRI(t) v2 и абляция на <span class="serif-accent">{cjm['dataset_size']} диалогах.</span></h2>
          <p class="slide-desc">Отказ от псевдоантропоморфизма (Mori, Gray &amp; Wegner) и учет de Matos (2007) + Choi, Mattila &amp; Bolton (2021, JSR).</p>
        </div>

        <div style="display: grid; grid-template-columns: 1fr 1.55fr; gap: 16px; flex: 1; min-height: 0; margin: 10px 0;">
          <div class="card-light card-accent-left" style="padding: 14px 16px;">
            <div>
              <div class="badge-step">Психология и 3 зоны маршрутизации</div>
              <p class="card-text-sm" style="margin-bottom: 8px;">
                Вмешательство человека сглаживает сбои автономного сервиса и устраняет «Double Deviation».
              </p>
              <div style="font-size: 12px; font-weight: 700; line-height: 1.45;">
                • Зона 1 (CRI &lt; 0,40): Автономный ИИ (45/100)<br>
                • Зона 2 (0,40 ≤ CRI &lt; 0,70): Ко-пилот (30/100)<br>
                • Зона 3 (CRI ≥ 0,70): Duty Manager (25/100)
              </div>
            </div>
            <div style="border-top: 1px solid var(--border-light); padding-top: 10px;">
              <div class="badge-step" style="color: var(--color-green);">Абляция v1 → v2 (N = {cjm['dataset_size']})</div>
              <div style="font-size: 12.5px; font-weight: 800; color: var(--color-green); line-height: 1.5;">
                • Точность зонирования: {fmt_ru(cjm['zone_accuracy_v1_pct'], 0)}% → {fmt_ru(cjm['zone_accuracy_v2_pct'], 0)}%<br>
                • Перехват аварий: {cjm['emergency_caught_v2']}/{cjm['emergency_count']} (против {cjm['emergency_caught_v1']}/{cjm['emergency_count']})<br>
                • Ложные VIP-эскалации: {cjm['vip_false_escalations_v1']}/{cjm['vip_neutral_total']} (25%) → {cjm['vip_false_escalations_v2']}/{cjm['vip_neutral_total']} (0%)<br>
                • Точность аспектов ABSA: {fmt_ru(cjm['aspect_accuracy_pct'], 0)}%
              </div>
            </div>
          </div>

          <div class="figure-frame">
            <img src="mvp/artifacts/figures/fig1_hitl_ablation.png" alt="Результаты абляции CRI v2 на 100 диалогах">
            <div class="figure-caption">Рисунок 1 — Архитектура маршрутизации Human-in-the-Loop (CRI v2) и абляция на 100 диалогах</div>
          </div>
        </div>

        <div class="formula-bar">
          <span style="font-size: 11px; font-weight: 800; color: var(--flame); text-transform: uppercase;">CRI(t) v2:</span>
          <span>
            <b>CRI(t) = max(C<sub>sev</sub>(t),</b>
            0,40·max(0, −S<sub>ABSA</sub>(t)) +
            0,25·min(1; N<sub>повт</sub>(t)/3) +
            0,20·min(1; T<sub>wait</sub>(t)/(2·T<sub>SLA</sub>)) +
            0,15·E<sub>prior</sub><b>)</b>
          </span>
        </div>

        <div class="slide-status-line">
          <div><span class="slide-badge-num">05 / 10</span><span>Защита от Double Deviation: правило первых 15 минут</span></div>
          <span>Верифицировано на 100 сценариях CJM</span>
        </div>
      </section>

      <!-- СЛАЙД 6: ОТКРЫТЫЙ MVP-ПРОТОТИП -->
      <section class="slide" data-slide="6">
        <div>
          <div class="eyebrow">Открытый MVP-прототип • Cosmos Hospitality Hub</div>
          <h2 class="display-title">Transactional Outbox, <span class="serif-accent">Guardrails и демо.</span></h2>
          <p class="slide-desc">Воспроизводимый стек FastAPI + SQLite + Pydantic v2 подтверждает идемпотентность фолио и 100% защиту от аллергенов и стоп-листов.</p>
        </div>

        <div style="display: grid; grid-template-columns: 1.65fr 1fr; gap: 16px; flex: 1; min-height: 0; margin: 10px 0;">
          <div class="figure-frame">
            <img src="mvp/artifacts/figures/fig5_mvp_dashboard.png" alt="Снимок верифицированного прогона MVP">
            <div class="figure-caption">Рисунок 5 — Снимок верифицированного прогона прототипа Cosmos Hospitality Hub MVP</div>
          </div>

          <div style="display: flex; flex-direction: column; justify-content: space-between; gap: 10px;">
            <div class="card-light card-accent-left" style="padding: 13px 15px;">
              <div class="badge-step">01 / Transactional Outbox</div>
              <div class="card-title-sm" style="font-size: 13px;">1С OData v3 + Opera FIAS PI</div>
              <p class="card-text-sm" style="margin-top: 4px;">
                Read-before-Retry дает {odata['duplicate_charges']} дублей за {odata['repeat_clicks']} повтора (FIAS ACK drop = {fias['duplicate_charges']}). Pre-Checkout Barrier: <b>{barrier['blocked_status_code']} → {barrier['final_status_code']}</b>.
              </p>
            </div>
            <div class="card-light card-accent-left-green" style="padding: 13px 15px;">
              <div class="badge-step" style="color: var(--color-green);">02 / Pydantic v2 + Inventory Check</div>
              <div class="card-title-sm" style="font-size: 13px;">{gp['passed_cases']}/{gp['total_cases']} кейсов Guardrails (100%)</div>
              <p class="card-text-sm" style="margin-top: 4px;">
                Блокировка стоп-листов ({gp['stoplist_blocked']}), аллергенов ({gp['allergen_conflicts_blocked']}), подмены цен ({gp['price_overrides_blocked']}) и маскирование {gp['pii_entities_masked']}/{gp['pii_entities_total']} сущностей ПДн.
              </p>
            </div>
            <div class="card-light card-accent-left-blue" style="padding: 13px 15px;">
              <div class="badge-step" style="color: var(--color-blue);">03 / Честный бюджет задержки</div>
              <div class="card-title-sm" style="font-size: 13px;">CJM ядро в MVP: p95 = {fmt_ru(cjm['latency_ms']['p95'], 2)} мс</div>
              <p class="card-text-sm" style="margin-top: 4px;">
                Медиана ядра CRI v2: {fmt_ru(cjm['latency_ms']['p50'], 2)} мс (Guardrails p95 = {fmt_ru(gp['latency_ms']['p95'], 2)} мс). Прод-бюджет голоса с VAD endpointing и WAN RTT: ~650–850 мс.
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
          <div class="eyebrow">Правовой комплаенс 2026 • 152-ФЗ, 572-ФЗ, ПП РФ № 1912</div>
          <h2 class="display-title">Zero-Biometric Edge CV и <span class="serif-accent">разделение контуров.</span></h2>
          <p class="slide-desc">Выведение аналитики очередей из-под 572-ФЗ и легальная верификация личности на киоске по ПП РФ № 1912.</p>
        </div>

        <div class="figure-frame" style="flex: 1.15; margin: 8px 0;">
          <img src="mvp/artifacts/figures/fig3_zero_biometric_cv.png" alt="Контур небиометрической видеоаналитики Zero-Biometric Edge CV">
          <div class="figure-caption">Рисунок 3 — Контур небиометрической видеоаналитики Zero-Biometric Edge CV и разграничение контуров по ПП РФ № 1912</div>
        </div>

        <div class="grid-3col" style="flex: 0.72; margin-bottom: 6px;">
          <div class="card-light card-accent-top-green" style="padding: 12px 15px;">
            <div class="badge-step" style="color: var(--color-green);">01 / Очереди в RAM /dev/shm (вне 572-ФЗ)</div>
            <div class="card-title-sm" style="font-size: 12.5px;">TTL &lt; {int(cv['max_frame_lifetime_threshold_ms'])} мс • {cv['disk_bytes_written']} байт на диске</div>
            <p class="card-text-sm">В MVP max = {fmt_ru(cv['max_frame_lifetime_ms'], 2)} мс (avg {fmt_ru(cv['avg_frame_lifetime_ms'], 2)} мс), {cv['biometric_vectors_stored']} биовекторов, закон Литтла W = L / λ ({cv['exact_matches_0_to_15']}/{cv['total_calibration_frames']} кадров).</p>
          </div>
          <div class="card-light card-accent-top-flame" style="padding: 12px 15px;">
            <div class="badge-step">02 / Сверка личности (ПП РФ № 1912)</div>
            <div class="card-title-sm" style="font-size: 12.5px;">ЕБС / Госуслуги (резерв: видеооператор)</div>
            <p class="card-text-sm">Разделение контуров: идентификация при заселении идет по ПП РФ № 1912 (ЕБС / Госуслуги) или через резервную 5-сек. видеосвязь с СПиР.</p>
          </div>
          <div class="card-light card-accent-top-blue" style="padding: 12px 15px;">
            <div class="badge-step" style="color: var(--color-blue);">03 / RedactionGateway &amp; Flush</div>
            <div class="card-title-sm" style="font-size: 12.5px;">РКН № 140 • 152-ФЗ • 323-ФЗ • 402-ФЗ</div>
            <p class="card-text-sm">Редирект медконтекста в ГК «МЕДСИ» (ст. 10 152-ФЗ / 323-ФЗ) и RoomSessionFlush при выезде с сохранением первички 402-ФЗ.</p>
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
          <div class="eyebrow">Эконометрика (Anderson) • {html_lib.escape(fin['accounting_standard'])} • k_RU = {fmt_ru(params['k_ru'], 1)}, WACC = {int(params['discount_rate'] * 100)}%</div>
          <h2 class="display-title">Финансовая модель и <span class="serif-accent">Smart HVAC.</span></h2>
          <p class="slide-desc">Горизонт 36 мес., лаг стабилизации 2 мес. • Экологический эффект на {fmt_ru(hvac['eligible_rooms'], 0)} пригодных номерах: −{fmt_ru(hvac['co2_total_tons'], 0)} т CO₂/год.</p>
        </div>

        <div class="figure-frame" style="flex: 1.15; margin: 8px 0;">
          <img src="mvp/artifacts/figures/fig4_financial_dynamics.png" alt="Финансовая динамика 36 мес. и структура EBITDA">
          <div class="figure-caption">Рисунок 4 — Финансовая динамика пофазного внедрения (36 мес.) и структура прироста EBITDA Cosmos HG</div>
        </div>

        <div class="grid-3col" style="flex: 0.72; margin-bottom: 6px;">
          <div class="card-light card-accent-top-blue" style="padding: 12px 15px;">
            <div class="badge-step" style="color: var(--color-blue);">Сц. 1 • IT Core</div>
            <div class="card-title-sm" style="font-size: 13.5px;">Net CF: +{fmt_ru(s1['net_cf_runrate_mln'], 2)} млн ₽/год</div>
            <p class="card-text-sm">CAPEX: <b>{fmt_ru(s1['capex_mln'], 2)} млн ₽</b> • OPEX: <b>{fmt_ru(s1['opex_mln'], 2)} млн ₽/год</b><br>Окупаемость: <b>{fmt_ru(s1['payback_calendar_months'], 1)} мес.</b> • NPV: <b>{fmt_ru(s1['npv_3y_mln'], 1)} млн ₽</b> • IRR: <b>{fmt_ru(s1['irr_annual_pct'], 1)}%</b></p>
          </div>
          <div class="card-light card-accent-top-gold" style="padding: 12px 15px;">
            <div class="badge-step" style="color: var(--color-gold);">Сц. 2 • Full + Киоски + HVAC</div>
            <div class="card-title-sm" style="font-size: 13.5px;">Net CF: +{fmt_ru(s2['net_cf_runrate_mln'], 2)} млн ₽/год</div>
            <p class="card-text-sm">CAPEX: <b>{fmt_ru(s2['capex_mln'], 2)} млн ₽</b> • OPEX: <b>{fmt_ru(s2['opex_mln'], 2)} млн ₽/год</b><br>Окупаемость: <b>{fmt_ru(s2['payback_calendar_months'], 1)} мес.</b> • NPV: <b>{fmt_ru(s2['npv_3y_mln'], 1)} млн ₽</b> • IRR: <b>{fmt_ru(s2['irr_annual_pct'], 1)}%</b> • −{fmt_ru(hvac['co2_total_tons'], 0)} т CO₂/год</p>
          </div>
          <div class="card-light card-accent-top-flame" style="padding: 12px 15px;">
            <div class="badge-step">Сц. 3 • Holding + 12× L40S + Партнеры</div>
            <div class="card-title-sm" style="font-size: 13.5px;">Net CF: +{fmt_ru(s3['net_cf_runrate_mln'], 2)} млн ₽/год</div>
            <p class="card-text-sm">CAPEX: <b>{fmt_ru(s3['capex_mln'], 2)} млн ₽</b> • OPEX: <b>{fmt_ru(s3['opex_mln'], 2)} млн ₽/год</b> (ниже Сц. 2!)<br>Окупаемость: <b>{fmt_ru(s3['payback_calendar_months'], 1)} мес.</b> • NPV: <b>{fmt_ru(s3['npv_3y_mln'], 1)} млн ₽</b> • IRR: <b>{fmt_ru(s3['irr_annual_pct'], 1)}%</b> • GMV {fmt_ru(s3['partner_ecosystem_gmv_mln'], 1)} млн ₽/год</p>
          </div>
        </div>

        <div class="slide-status-line">
          <div><span class="slide-badge-num">08 / 10</span><span>Модель в mvp/finance_model.py • Календарная окупаемость с учетом графика Stage-Gate</span></div>
          <span>Партнерский GMV приведен справочно</span>
        </div>
      </section>

      <!-- СЛАЙД 9: ДОРОЖНАЯ КАРТА И ПАРТНЕРСКАЯ ЭКОСИСТЕМА -->
      <section class="slide" data-slide="9">
        <div>
          <div class="eyebrow">Масштабирование Stage-Gate • {hotels} отеля, {rooms} номеров</div>
          <h2 class="display-title">Дорожная карта 18 мес. и <span class="serif-accent">партнерская экосистема.</span></h2>
          <p class="slide-desc">Последовательный ввод 0 + 2 + 12 + 30 = {hotels} отеля (сумма CAPEX IT Core = {fmt_ru(s1['capex_mln'], 2)} млн ₽) и синергия с партнерами.</p>
        </div>

        <div class="grid-4col" style="flex: 1.05; margin: 10px 0 8px;">
          {phase_cards_html}
        </div>

        <div class="grid-4col" style="flex: 0.68; margin-bottom: 8px;">
          {partner_cards_html}
        </div>

        <div class="card-light card-subtle card-accent-left-blue" style="padding: 10px 16px;">
          <div class="badge-step" style="color: var(--color-blue);">Рекомендации и валидация эффекта (Суммарный GMV {fmt_ru(partners_data['partner_ecosystem_gmv_mln'], 1)} млн ₽/год)</div>
          <div style="font-size: 12px; font-weight: 600;">
            LightGCN используется как 1-й этап отбора кандидатов с учетом стоп-листов и аллергенов; каузальная валидация пилота проектируется методом синтетического контроля SCM (Abadie et al.).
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
          <p class="slide-desc">Все 5 задач исследования подтверждены открытым MVP-прототипом, бенчмарками и расчетом USALI 12th.</p>
        </div>

        <div style="display: grid; grid-template-columns: 1.55fr 1fr; gap: 16px; flex: 1; min-height: 0; margin: 10px 0;">
          <div class="card-light card-accent-left" style="padding: 16px 20px; justify-content: flex-start; gap: 10px;">
            <div class="badge-step">5 итоговых выводов по задачам исследования</div>
            <div style="font-size: 12.5px; line-height: 1.45;">
              <p style="margin-bottom: 8px;"><b>1. Путь гостя и CRI(t) v2:</b> на {cjm['dataset_size']} диалогах точность зонирования выросла с {fmt_ru(cjm['zone_accuracy_v1_pct'], 0)}% до {fmt_ru(cjm['zone_accuracy_v2_pct'], 0)}%, перехват аварий — {cjm['emergency_caught_v2']}/{cjm['emergency_count']}, ложные VIP-эскалации — 0/12.</p>
              <p style="margin-bottom: 8px;"><b>2. Надежность транзакций:</b> FastAPI + Transactional Outbox (1С OData v3 / Opera FIAS PI) обеспечили 0 дублей списаний, барьер выезда 409 → 200 и {gp['passed_cases']}/{gp['total_cases']} защиту Guardrails (ядро CJM p95 = {fmt_ru(cjm['latency_ms']['p95'], 2)} мс).</p>
              <p style="margin-bottom: 8px;"><b>3. Правовой комплаенс 2026:</b> Zero-Biometric Edge CV в RAM /dev/shm (max {fmt_ru(cv['max_frame_lifetime_ms'], 2)} мс &lt; {int(cv['max_frame_lifetime_threshold_ms'])} мс, 0 байт на диске) вне 572-ФЗ; сверка на киоске разделена по ПП РФ № 1912.</p>
              <p style="margin-bottom: 8px;"><b>4. Экономика USALI 12th:</b> Сц. 1 ({fmt_ru(s1['capex_mln'], 2)} млн ₽) дает Net CF +{fmt_ru(s1['net_cf_runrate_mln'], 2)} млн ₽/год (окупаемость {fmt_ru(s1['payback_calendar_months'], 1)} мес., IRR {fmt_ru(s1['irr_annual_pct'], 1)}%); Сц. 3 — NPV {fmt_ru(s3['npv_3y_mln'], 1)} млн ₽ и −{fmt_ru(hvac['co2_total_tons'], 0)} т CO₂/год от Smart HVAC.</p>
              <p><b>5. Готовность к внедрению:</b> план Stage-Gate (18 мес., {hotels} отеля, {rooms} н.) объединяет 4 партнеров (GMV {fmt_ru(s3['partner_ecosystem_gmv_mln'], 1)} млн ₽/год) и валидацию методом SCM.</p>
            </div>
          </div>

          <div style="display: flex; flex-direction: column; gap: 12px;">
            <div class="card-light card-dark" style="padding: 13px 16px;">
              <div class="badge-step">Апробация, код и веб-презентация</div>
              <div style="font-size: 12px; font-weight: 700; line-height: 1.48; margin-top: 4px;">
                • 125 автоматизированных pytest-проверок (-W error)<br>
                • 20/20 аварий • 14/14 Guardrails • 0 дублей Outbox<br>
                • GitHub: <a href="{GITHUB_REPO_URL}" target="_blank" rel="noopener noreferrer" style="color: #fdba74; text-decoration: underline;">{GITHUB_REPO_URL}</a><br>
                • Slides: <a href="{GITHUB_PAGES_URL}" target="_blank" rel="noopener noreferrer" style="color: #93c5fd; text-decoration: underline;">{GITHUB_PAGES_URL}</a>
              </div>
            </div>

            <div class="card-light card-accent-top-blue" style="flex: 1; padding: 14px 16px; justify-content: flex-start; gap: 6px;">
              <div class="badge-step" style="color: var(--color-blue);">Ключевые источники (п. 1.5)</div>
              <ol style="padding-left: 16px; font-size: 11.5px; color: var(--text-muted); line-height: 1.44;">
                <li>152-ФЗ (ч. 5 ст. 18, ст. 10), 572-ФЗ, 402-ФЗ, 323-ФЗ; КоАП (420-ФЗ).</li>
                <li>ПП РФ № 1912 (ЕБС); Приказ РКН № 140.</li>
                <li>USALI 12th Revised Edition (HFTP, 2024).</li>
                <li>Anderson C. K. (Cornell CHR, 2012) — RevPAR &amp; Reputation.</li>
                <li>de Matos C. A. et al. (2007, JSR) — Service Recovery Paradox.</li>
                <li>Choi S., Mattila A. S., Bolton L. E. (2021, JSR) — To Err Is Human(-oid).</li>
                <li>Willard B. T., Louf R. (2023) — Guided Generation (Outlines).</li>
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
