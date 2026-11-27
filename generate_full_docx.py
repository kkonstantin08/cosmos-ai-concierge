# -*- coding: utf-8 -*-
"""Генератор конкурсной работы в .docx с динамическими метриками и 2-проходной синхронизацией PDF через Word."""

from __future__ import annotations

import argparse
import json
import logging
import re
from pathlib import Path
from typing import Any

import pypdf
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.shared import Pt, RGBColor

from doc_builder_helpers import (
    add_external_hyperlink_to_paragraph,
    add_hyperlink_to_cell,
    apply_run_formatting,
    create_docx,
)
from export_pdf import export_docx_to_pdf

GITHUB_REPO_URL = "https://github.com/kkonstantin08/cosmos-ai-concierge"
GITHUB_PAGES_URL = "https://kkonstantin08.github.io/cosmos-ai-concierge/"

logging.getLogger("pypdf").setLevel(logging.ERROR)

ROOT_DIR = Path(__file__).resolve().parent
METRICS_PATH = ROOT_DIR / "mvp" / "artifacts" / "metrics_summary.json"
FIGURES_DIR = ROOT_DIR / "mvp" / "artifacts" / "figures"
OUTPUT_DOCX = ROOT_DIR / "Конкурсная_работа_ИИ_Консьерж_Cosmos_2026.docx"
OUTPUT_PDF = ROOT_DIR / "Конкурсная_работа_ИИ_Консьерж_Cosmos_2026.pdf"

TOC_SPEC: list[tuple[str, str, bool]] = [
    ("ВВЕДЕНИЕ", "intro", True),
    ("ГЛАВА 1. ТЕОРЕТИКО-МЕТОДОЛОГИЧЕСКИЕ ОСНОВЫ АЛГОРИТМИЗАЦИИ ПУТИ ГОСТЯ И АНАЛИЗ АНАЛОГОВ", "ch1", True),
    ("1.1. Сущность концепции Customer Journey Map (CJM) в сетевом гостиничном бизнесе", "ch1_1", False),
    ("1.2. Сравнительный анализ мировых и отечественных аналогов отельных систем", "ch1_2", False),
    ("1.3. Психология сервиса: Human-in-the-Loop и разрешение Service Recovery Paradox", "ch1_3", False),
    ("ГЛАВА 2. АРХИТЕКТУРА ПРОГРАММНО-АППАРАТНОГО КОМПЛЕКСА И СУВЕРЕННЫЙ СТЕК ИНТЕГРАЦИИ", "ch2", True),
    ("2.1. Сквозная микросервисная киберфизическая архитектура решения (C4 Container)", "ch2_1", False),
    ("2.2. Двухуровневый LLM-контур, Guardrails и гарантированная транзакционность", "ch2_2", False),
    ("2.3. Киоски самозаселения, видеоаналитика Edge CV и нормативный комплаенс РФ", "ch2_3", False),
    ("ГЛАВА 3. ПРАКТИЧЕСКАЯ РЕАЛИЗАЦИЯ, ЭКОНОМИЧЕСКАЯ ЭФФЕКТИВНОСТЬ И АПРОБАЦИЯ", "ch3", True),
    ("3.1. Дорожная карта внедрения (18 месяцев) и проектируемая методика валидации (SCM)", "ch3_1", False),
    ("3.2. Интеллектуальное управление микроклиматом Smart HVAC и эффекты ESG", "ch3_2", False),
    ("3.3. Экосистемная конвергенция активов АФК «Система» (Cosmos Club 2.0)", "ch3_3", False),
    ("3.4. Эконометрическое моделирование RevPAR и сводная финансовая модель (USALI 12th)", "ch3_4", False),
    ("ЗАКЛЮЧЕНИЕ", "conclusion", True),
    ("СПИСОК ИСПОЛЬЗОВАННЫХ ИСТОЧНИКОВ", "sources", True),
    ("ПРИЛОЖЕНИЕ А. Сведения об открытом MVP-прототипе и методике пилотной апробации", "appendix_a", True),
]

SOURCES_CATALOG: dict[str, str] = {
    "fz152": (
        "Федеральный закон от 27.07.2006 № 152-ФЗ «О персональных данных» "
        "(в ред. федеральных законов от 08.08.2024 № 233-ФЗ, от 28.02.2025 № 23-ФЗ, "
        "от 24.06.2025 № 156-ФЗ; административная ответственность — КоАП РФ в ред. "
        "Федерального закона от 30.11.2024 № 420-ФЗ)."
    ),
    "fz572": (
        "Федеральный закон от 29.12.2022 № 572-ФЗ «Об осуществлении идентификации и (или) "
        "аутентификации физических лиц с использованием биометрических персональных данных...»."
    ),
    "gost51671": (
        "ГОСТ Р 51671-2020. Средства связи и информации технические общего пользования, "
        "доступные для инвалидов. Классификация. Требования доступности и безопасности. — М.: Стандартинформ, 2020."
    ),
    "strategy2035": (
        "Стратегия развития туризма в Российской Федерации на период до 2035 года "
        "(утв. Распоряжением Правительства РФ от 20.09.2019 № 2129-р)."
    ),
    "afk_report": (
        "Официальные операционные и финансовые раскрытия ПАО АФК «Система» и Cosmos Hotel Group "
        "за 2025 г. — М.: ПАО АФК «Система», 2026."
    ),
    "reestr_po": (
        "Единый реестр российских программ для ЭВМ и БД (Минцифры России): "
        "записи № 1312 («1С:Предприятие 8. Отель») и № 10999 («TravelLine: Platform»). — "
        "URL: https://reestr.digital.gov.ru/."
    ),
    "fz323": (
        "Федеральный закон от 21.11.2011 № 323-ФЗ «Об основах охраны здоровья граждан в Российской Федерации» "
        "(ст. 13 «Соблюдение врачебной тайны»)."
    ),
    "rkn140": (
        "Приказ Роскомнадзора от 19.06.2025 № 140 «Об утверждении требований к обезличиванию "
        "персональных данных, методов обезличивания персональных данных...»."
    ),
    "pp1912": (
        "Постановление Правительства РФ от 27.11.2025 № 1912 «О внесении изменений в Правила "
        "предоставления гостиничных услуг в Российской Федерации»."
    ),
    "mvd_reg": (
        "Постановление Правительства РФ от 17.07.1995 № 713, Федеральный закон от 18.07.2006 № 109-ФЗ "
        "и Постановление Правительства РФ от 15.01.2007 № 9 (регламент регистрационного и миграционного учета в МВД России)."
    ),
    "fz402": (
        "Федеральный закон от 06.12.2011 № 402-ФЗ «О бухгалтерском учете» "
        "(ст. 29 «Хранение документов бухгалтерского учета»)."
    ),
    "fstek21": (
        "Приказ ФСТЭК России от 18.02.2013 № 21 «Об утверждении Состава и содержания организационных "
        "и технических мер по обеспечению безопасности персональных данных...»."
    ),
    "pp1119": (
        "Постановление Правительства РФ от 01.11.2012 № 1119 «Об утверждении требований к защите "
        "персональных данных при их обработке в информационных системах персональных данных»."
    ),
    "gost_kuznechik": (
        "ГОСТ Р 34.12-2015. Информационная технология. Криптографическая защита информации. "
        "Блочные шифры («Кузнечик»). — М.: Стандартинформ, 2015."
    ),
    "ukaz250": (
        "Указ Президента РФ от 01.05.2022 № 250 «О дополнительных мерах по обеспечению "
        "информационной безопасности Российской Федерации»."
    ),
    "anderson": (
        "Anderson, C. K. The Impact of Social Media on Lodging Performance // "
        "Cornell Hospitality Report. — 2012. — Vol. 12, No. 15. — P. 6–11."
    ),
    "usali12": (
        "Uniform System of Accounts for the Lodging Industry (USALI). 12th Revised Edition. — "
        "Hospitality Financial and Technology Professionals (HFTP) & AHLA, 2024."
    ),
    "abadie": (
        "Abadie, A., Diamond, A., Hainmueller, J. Synthetic Control Methods for Comparative Case Studies // "
        "Journal of the American Statistical Association. — 2010. — Vol. 105, No. 490. — P. 493–505."
    ),
    "wirtz": (
        "Wirtz, J., Patterson, P. G., Kunz, W. H., et al. Brave New World: Service Robots in the Frontline // "
        "Journal of Service Management. — 2018. — Vol. 29, No. 5. — P. 907–931."
    ),
    "huang_rust": (
        "Huang, M. H., Rust, R. T. Artificial Intelligence in Service // "
        "Journal of Service Research. — 2018. — Vol. 21, No. 2. — P. 155–172."
    ),
    "dematos": (
        "de Matos, C. A., Henrique, J. L., Rossi, C. A. V. Service Recovery Paradox: A Meta-Analysis // "
        "Journal of Service Research. — 2007. — Vol. 10, No. 1. — P. 60–77."
    ),
    "mccollough": (
        "McCollough, M. A., Bharadwaj, S. G. The Recovery Paradox: An Examination of Consumer Satisfaction "
        "in Relation to Disconfirmation, Service Quality, and Attribution Based Theories // "
        "Marketing Theory and Applications. — 1992. — Vol. 3. — P. 119."
    ),
    "choi_mattila": (
        "Choi, S., Mattila, A. S., Bolton, L. E. To Err Is Human(-oid): How Do Consumers React to Robot "
        "Service Failure and Recovery? // Journal of Service Research. — 2021. — Vol. 24, No. 3. — P. 354–371."
    ),
    "rubert": (
        "Kuratov, Y., Arkhipov, M. Adaptation of Deep Bidirectional Multilingual Transformers for Russian Language // "
        "Computational Linguistics and Intellectual Technologies. — 2019. — P. 333–339."
    ),
    "mori": (
        "Mori, M., MacDorman, K. F., Kageki, N. The Uncanny Valley // "
        "IEEE Robotics & Automation Magazine. — 2012. — Vol. 19, No. 2. — P. 98–100."
    ),
    "gray_wegner": (
        "Gray, K., Wegner, D. M. Feeling Robots and Human Zombies: Mind Perception and the Uncanny Valley // "
        "Cognition. — 2012. — Vol. 125, No. 1. — P. 125–130."
    ),
    "outlines": (
        "Willard, B. T., Louf, R. Efficient Guided Generation for Large Language Models // "
        "arXiv preprint arXiv:2307.09702. — 2023."
    ),
    "vllm": (
        "Kwon, W., Li, Z., Zhuang, S., et al. Efficient Memory Management for Large Language Model Serving "
        "with PagedAttention // SOSP '23: Proceedings of the 29th ACM SIGOPS. — 2023. — P. 611–626."
    ),
    "awq": (
        "Lin, J., Tang, J., Tang, H., et al. AWQ: Activation-aware Weight Quantization for On-Device LLM "
        "Compression and Acceleration // Proceedings of MLSys. — 2024."
    ),
    "lightgcn": (
        "He, X., Deng, K., Wang, X., et al. LightGCN: Simplifying and Powering Graph Convolution Network "
        "for Recommendation // SIGIR '20. — 2020. — P. 639–648."
    ),
}

_CITE_TAG_RE = re.compile(r"\[\[cite:([a-z0-9_,]+)\]\]")


def fmt_ru(value: float, decimals: int = 1) -> str:
    """Форматирует число в российской локали с неразрывным пробелом тысяч и запятой."""
    return f"{value:,.{decimals}f}".replace(",", " ").replace(".", ",")


def load_metrics() -> dict[str, Any]:
    """Загружает единый источник верифицированных метрик metrics_summary.json."""
    return json.loads(METRICS_PATH.read_text(encoding="utf-8"))


class CitationResolver:
    """Детерминированно нумерует источники [1..N] строго по порядку первого появления в тексте."""

    def __init__(self, catalog: dict[str, str]) -> None:
        self.catalog = catalog
        self.key_to_num: dict[str, int] = {}
        self.ordered_keys: list[str] = []

    def _get_num(self, key: str) -> int:
        if key not in self.catalog:
            raise KeyError(f"Неизвестный ключ источника: {key!r}")
        if key not in self.key_to_num:
            self.ordered_keys.append(key)
            self.key_to_num[key] = len(self.ordered_keys)
        return self.key_to_num[key]

    @staticmethod
    def _format_numbers(nums: list[int]) -> str:
        # Группируем последовательные номера в диапазоны [a–b], сохраняя порядок первого появления.
        parts: list[str] = []
        i = 0
        while i < len(nums):
            start = nums[i]
            end = start
            while i + 1 < len(nums) and nums[i + 1] == end + 1:
                i += 1
                end = nums[i]
            if end - start >= 2:
                parts.append(f"{start}–{end}")
            elif end - start == 1:
                parts.append(f"{start}, {end}")
            else:
                parts.append(str(start))
            i += 1
        return "[" + ", ".join(parts) + "]"

    def resolve_text(self, text: str) -> str:
        def _repl(match: re.Match[str]) -> str:
            keys = [k.strip() for k in match.group(1).split(",") if k.strip()]
            nums = [self._get_num(k) for k in keys]
            return self._format_numbers(nums)

        return _CITE_TAG_RE.sub(_repl, text)

    def resolve_runs(self, runs: list) -> list:
        resolved: list = []
        for item in runs:
            if isinstance(item, str):
                resolved.append(self.resolve_text(item))
            else:
                new_tuple = (self.resolve_text(item[0]), *item[1:])
                resolved.append(new_tuple)
        return resolved

    def bibliography_entries(self) -> list[str]:
        return [f"{idx}. {self.catalog[key]}" for idx, key in enumerate(self.ordered_keys, start=1)]


def build_omml_cri_v2(cri_params: dict[str, Any]) -> str:
    """Формирует OMML XML для формулы (1) CRI(t) v2 с типографским минусом U+2212."""
    w_s = fmt_ru(float(cri_params["w_sentiment"]), 2)
    w_r = fmt_ru(float(cri_params["w_repeat"]), 2)
    w_w = fmt_ru(float(cri_params["w_wait"]), 2)
    w_v = fmt_ru(float(cri_params["w_vip"]), 2)
    return f"""
      <m:r><m:t>CRI(t) = </m:t></m:r>
      <m:r><m:rPr><m:sty m:val="p"/></m:rPr><m:t>max</m:t></m:r>
      <m:d>
        <m:dPr><m:begChr m:val="("/><m:endChr m:val=")"/></m:dPr>
        <m:e>
          <m:sSub><m:e><m:r><m:t>C</m:t></m:r></m:e><m:sub><m:r><m:t>sev</m:t></m:r></m:sub></m:sSub>
          <m:r><m:t>(t); {w_s} · </m:t></m:r>
          <m:r><m:rPr><m:sty m:val="p"/></m:rPr><m:t>max</m:t></m:r>
          <m:d>
            <m:dPr><m:begChr m:val="("/><m:endChr m:val=")"/></m:dPr>
            <m:e>
              <m:r><m:t>0, \u2212</m:t></m:r>
              <m:sSub><m:e><m:r><m:t>S</m:t></m:r></m:e><m:sub><m:r><m:t>ABSA</m:t></m:r></m:sub></m:sSub>
              <m:r><m:t>(t)</m:t></m:r>
            </m:e>
          </m:d>
          <m:r><m:t> + {w_r} · </m:t></m:r>
          <m:r><m:rPr><m:sty m:val="p"/></m:rPr><m:t>min</m:t></m:r>
          <m:d>
            <m:dPr><m:begChr m:val="("/><m:endChr m:val=")"/></m:dPr>
            <m:e>
              <m:r><m:t>1,0; </m:t></m:r>
              <m:f>
                <m:fPr><m:type m:val="bar"/></m:fPr>
                <m:num>
                  <m:sSub><m:e><m:r><m:t>N</m:t></m:r></m:e><m:sub><m:r><m:t>повт</m:t></m:r></m:sub></m:sSub>
                  <m:r><m:t>(t)</m:t></m:r>
                </m:num>
                <m:den><m:r><m:t>3</m:t></m:r></m:den>
              </m:f>
            </m:e>
          </m:d>
          <m:r><m:t> + {w_w} · </m:t></m:r>
          <m:r><m:rPr><m:sty m:val="p"/></m:rPr><m:t>min</m:t></m:r>
          <m:d>
            <m:dPr><m:begChr m:val="("/><m:endChr m:val=")"/></m:dPr>
            <m:e>
              <m:r><m:t>1,0; </m:t></m:r>
              <m:f>
                <m:fPr><m:type m:val="bar"/></m:fPr>
                <m:num>
                  <m:sSub><m:e><m:r><m:t>T</m:t></m:r></m:e><m:sub><m:r><m:t>wait</m:t></m:r></m:sub></m:sSub>
                  <m:r><m:t>(t)</m:t></m:r>
                </m:num>
                <m:den>
                  <m:r><m:t>2 · </m:t></m:r>
                  <m:sSub><m:e><m:r><m:t>T</m:t></m:r></m:e><m:sub><m:r><m:t>SLA</m:t></m:r></m:sub></m:sSub>
                </m:den>
              </m:f>
            </m:e>
          </m:d>
          <m:r><m:t> + {w_v} · </m:t></m:r>
          <m:sSub><m:e><m:r><m:t>E</m:t></m:r></m:e><m:sub><m:r><m:t>prior</m:t></m:r></m:sub></m:sSub>
        </m:e>
      </m:d>
    """


def build_omml_gfs() -> str:
    """Формирует OMML XML для формулы (2) GFS по непустым фазам Phi_active с limLow."""
    return """
      <m:r><m:t>GFS = </m:t></m:r>
      <m:f>
        <m:fPr><m:type m:val="bar"/></m:fPr>
        <m:num><m:r><m:t>1</m:t></m:r></m:num>
        <m:den>
          <m:r><m:t>|</m:t></m:r>
          <m:sSub><m:e><m:r><m:t>Φ</m:t></m:r></m:e><m:sub><m:r><m:t>active</m:t></m:r></m:sub></m:sSub>
          <m:r><m:t>|</m:t></m:r>
        </m:den>
      </m:f>
      <m:nary>
        <m:naryPr>
          <m:chr m:val="∑"/>
          <m:limLoc m:val="undOvr"/>
          <m:subHide m:val="0"/>
          <m:supHide m:val="1"/>
        </m:naryPr>
        <m:sub>
          <m:r><m:t>k ∈ </m:t></m:r>
          <m:sSub><m:e><m:r><m:t>Φ</m:t></m:r></m:e><m:sub><m:r><m:t>active</m:t></m:r></m:sub></m:sSub>
        </m:sub>
        <m:sup/>
        <m:e>
          <m:limLow>
            <m:e><m:r><m:rPr><m:sty m:val="p"/></m:rPr><m:t>max</m:t></m:r></m:e>
            <m:lim>
              <m:r><m:t>t ∈ </m:t></m:r>
              <m:sSub><m:e><m:r><m:t>Φ</m:t></m:r></m:e><m:sub><m:r><m:t>k</m:t></m:r></m:sub></m:sSub>
            </m:lim>
          </m:limLow>
          <m:r><m:t> CRI(t)</m:t></m:r>
        </m:e>
      </m:nary>
    """


def build_omml_cornell() -> str:
    """Формирует OMML XML для формулы (3) Cornell ln(RevPAR)."""
    return """
      <m:r><m:rPr><m:sty m:val="p"/></m:rPr><m:t>ln</m:t></m:r>
      <m:d>
        <m:dPr><m:begChr m:val="("/><m:endChr m:val=")"/></m:dPr>
        <m:e><m:sSub><m:e><m:r><m:t>RevPAR</m:t></m:r></m:e><m:sub><m:r><m:t>it</m:t></m:r></m:sub></m:sSub></m:e>
      </m:d>
      <m:r><m:t> = </m:t></m:r>
      <m:sSub><m:e><m:r><m:t>β</m:t></m:r></m:e><m:sub><m:r><m:t>0</m:t></m:r></m:sub></m:sSub>
      <m:r><m:t> + </m:t></m:r>
      <m:sSub><m:e><m:r><m:t>β</m:t></m:r></m:e><m:sub><m:r><m:t>1</m:t></m:r></m:sub></m:sSub>
      <m:r><m:t> · </m:t></m:r>
      <m:r><m:rPr><m:sty m:val="p"/></m:rPr><m:t>ln</m:t></m:r>
      <m:d>
        <m:dPr><m:begChr m:val="("/><m:endChr m:val=")"/></m:dPr>
        <m:e><m:sSub><m:e><m:r><m:t>GRI</m:t></m:r></m:e><m:sub><m:r><m:t>it</m:t></m:r></m:sub></m:sSub></m:e>
      </m:d>
      <m:r><m:t> + </m:t></m:r>
      <m:sSub><m:e><m:r><m:t>β</m:t></m:r></m:e><m:sub><m:r><m:t>2</m:t></m:r></m:sub></m:sSub>
      <m:r><m:t> · </m:t></m:r>
      <m:r><m:rPr><m:sty m:val="p"/></m:rPr><m:t>ln</m:t></m:r>
      <m:d>
        <m:dPr><m:begChr m:val="("/><m:endChr m:val=")"/></m:dPr>
        <m:e><m:sSub><m:e><m:r><m:t>CompRevPAR</m:t></m:r></m:e><m:sub><m:r><m:t>it</m:t></m:r></m:sub></m:sSub></m:e>
      </m:d>
      <m:r><m:t> + </m:t></m:r>
      <m:sSub><m:e><m:r><m:t>μ</m:t></m:r></m:e><m:sub><m:r><m:t>i</m:t></m:r></m:sub></m:sSub>
      <m:r><m:t> + </m:t></m:r>
      <m:sSub><m:e><m:r><m:t>λ</m:t></m:r></m:e><m:sub><m:r><m:t>t</m:t></m:r></m:sub></m:sSub>
      <m:r><m:t> + </m:t></m:r>
      <m:sSub><m:e><m:r><m:t>ε</m:t></m:r></m:e><m:sub><m:r><m:t>it</m:t></m:r></m:sub></m:sSub>
    """


def build_omml_revpar_delta(rep: dict[str, Any]) -> str:
    """Формирует OMML XML для формулы (4) ΔRevPAR из metrics_summary.json."""
    d_adr = fmt_ru(float(rep["delta_adr"]), 4)
    d_occ = fmt_ru(float(rep["delta_occ"]), 4)
    d_revpar_pct = fmt_ru(float(rep["delta_revpar"]) * 100.0, 2)
    return f"""
      <m:r><m:t>ΔRevPAR = (1 + {d_adr}) · (1 + {d_occ}) \u2212 1 = +{d_revpar_pct}%</m:t></m:r>
    """


def build_document(
    output_docx: Path,
    toc_pages: dict[str, int] | None = None,
) -> Path:
    """Собирает конкурсную работу .docx с актуальными данными из metrics_summary.json."""
    metrics = load_metrics()
    cjm = metrics["cjm_benchmark"]
    gp = metrics["guardrails_privacy_benchmark"]
    pms = metrics["pms_hub_benchmark"]
    cv = metrics["edge_cv_benchmark"]
    fin = metrics["finance"]
    base = fin["cosmos_2025"]
    rep = fin["drivers"]["reputation_anderson"]
    ota = fin["drivers"]["ota_channel_shift"]
    anc = fin["drivers"]["ancillary_upsell"]
    lab = fin["drivers"]["labor_and_turnover"]
    hvac = fin["hvac_model"]
    kiosk = fin["kiosk_capex"]
    gpu = fin["gpu_tokenomics"]
    syn = fin["partner_synergy"]
    s1 = fin["scenarios"]["s1"]
    s2 = fin["scenarios"]["s2"]
    s3 = fin["scenarios"]["s3"]
    sens = fin["sensitivity"]
    phases = fin["roadmap_phases"]

    cites = CitationResolver(SOURCES_CATALOG)

    (
        doc,
        add_p,
        add_heading_1,
        add_heading_2,
        add_table_caption,
        add_figure_with_caption,
        add_gost_formula_table,
        style_cell,
        style_table_gost,
        set_table_borders,
        _,
    ) = create_docx(str(output_docx))

    def p_body(text: str, *, space_before: float = 0.0, space_after: float = 1.5, indent: float = 12.5):
        return add_p(
            cites.resolve_text(text),
            align=WD_ALIGN_PARAGRAPH.JUSTIFY,
            size=12.0,
            space_before=space_before,
            space_after=space_after,
            indent=indent,
        )

    # ==========================================================================
    # ЛИСТ 1: ТИТУЛЬНЫЙ ЛИСТ (СТРОГО 12 PT, TIMES NEW ROMAN, ИНТЕРВАЛ 1,0)
    # ==========================================================================
    add_p(
        "БЛАГОТВОРИТЕЛЬНЫЙ ФОНД «СИСТЕМА»",
        align=WD_ALIGN_PARAGRAPH.CENTER,
        bold=True,
        size=12.0,
        space_before=6,
        space_after=2,
    )
    add_p(
        "СТИПЕНДИАЛЬНЫЙ КОНКУРС «СИСТЕМА» ДЛЯ ОБУЧАЮЩИХСЯ ОБРАЗОВАТЕЛЬНЫХ ОРГАНИЗАЦИЙ ВЫСШЕГО ОБРАЗОВАНИЯ 2026/2027 УЧ. ГОДА",
        align=WD_ALIGN_PARAGRAPH.CENTER,
        bold=True,
        size=12.0,
        space_before=0,
        space_after=28,
    )

    add_p(
        "Номинация № 10: «Технологии в индустрии гостеприимства»",
        align=WD_ALIGN_PARAGRAPH.CENTER,
        bold=True,
        size=12.0,
        space_before=0,
        space_after=4,
    )
    add_p(
        "Направление: «Создание ИИ консьержа, позволяющий оценить путь гостя для улучшения качества сервиса в отеле»",
        align=WD_ALIGN_PARAGRAPH.CENTER,
        italic=True,
        size=12.0,
        space_before=0,
        space_after=28,
    )

    add_p(
        "КОНКУРСНАЯ РАБОТА",
        align=WD_ALIGN_PARAGRAPH.CENTER,
        bold=True,
        size=12.0,
        space_before=0,
        space_after=8,
    )
    add_p(
        "Интеллектуальный программно-аппаратный комплекс ИИ-консьержа с непрерывной оценкой пути гостя "
        "(CJM Evaluation Engine) для отелей сети Cosmos Hotel Group",
        align=WD_ALIGN_PARAGRAPH.CENTER,
        bold=True,
        size=12.0,
        space_before=0,
        space_after=36,
    )

    add_p(
        "Автор конкурсной работы:",
        align=WD_ALIGN_PARAGRAPH.RIGHT,
        bold=True,
        size=12.0,
        space_before=0,
        space_after=2,
    )
    add_p(
        "Куташов Константин Александрович",
        align=WD_ALIGN_PARAGRAPH.RIGHT,
        bold=True,
        size=12.0,
        space_before=0,
        space_after=2,
    )
    add_p(
        "АНО ВО «Университет Иннополис», Факультет компьютерных наук",
        align=WD_ALIGN_PARAGRAPH.RIGHT,
        size=12.0,
        space_before=0,
        space_after=2,
    )
    add_p(
        "Направление подготовки: 09.03.01 «Информатика и вычислительная техника», 2 курс бакалавриата",
        align=WD_ALIGN_PARAGRAPH.RIGHT,
        size=12.0,
        space_before=0,
        space_after=2,
    )
    add_p(
        "Профиль: «Инженерия информационных систем»",
        align=WD_ALIGN_PARAGRAPH.RIGHT,
        size=12.0,
        space_before=0,
        space_after=14,
    )

    add_p(
        "Индустриальный партнер номинации:",
        align=WD_ALIGN_PARAGRAPH.RIGHT,
        bold=True,
        size=12.0,
        space_before=0,
        space_after=2,
    )
    add_p(
        "Cosmos Hotel Group (ПАО АФК «Система»)",
        align=WD_ALIGN_PARAGRAPH.RIGHT,
        size=12.0,
        space_before=0,
        space_after=0,
    )

    add_p(
        "Иннополис — 2026 г.",
        align=WD_ALIGN_PARAGRAPH.CENTER,
        bold=True,
        size=12.0,
        space_before=185,
        space_after=0,
    )

    # ==========================================================================
    # ЛИСТ 2: СОДЕРЖАНИЕ (С ТОЧНЫМИ НОМЕРАМИ СТРАНИЦ ИЗ ДВУПРОХОДНОЙ СИНХРОНИЗАЦИИ)
    # ==========================================================================
    add_heading_1(
        "СОДЕРЖАНИЕ",
        bookmark_name="toc_head",
        bookmark_id=100,
        page_break_before=True,
        space_before=0,
        space_after=6,
    )

    toc_table = doc.add_table(rows=len(TOC_SPEC), cols=2)
    toc_table.alignment = WD_TABLE_ALIGNMENT.CENTER
    for idx, (title, anchor, is_main) in enumerate(TOC_SPEC):
        row = toc_table.rows[idx]
        page_str = str(toc_pages.get(anchor, 0) if toc_pages else 0)
        display_title = title if is_main else f"  {title}"
        add_hyperlink_to_cell(row.cells[0], display_title, anchor, bold=is_main, size=12.0)
        add_hyperlink_to_cell(
            row.cells[1],
            page_str,
            anchor,
            bold=is_main,
            size=12.0,
            align=WD_ALIGN_PARAGRAPH.RIGHT,
        )
    set_table_borders(toc_table, "FFFFFF", col_widths_mm=[150.0, 20.0])

    # ==========================================================================
    # ЛИСТ 3: ВВЕДЕНИЕ
    # ==========================================================================
    add_heading_1(
        "ВВЕДЕНИЕ",
        bookmark_name="intro",
        bookmark_id=101,
        page_break_before=True,
        space_before=0,
        space_after=4,
    )

    p_body(
        "Актуальность темы в условиях импортозамещения. Российская индустрия гостеприимства в 2024–2026 гг. "
        "завершает переход на суверенный технологический стек после ухода зарубежных агрегаторов и поставщиков "
        "облачных платформ (Booking.com, Airbnb, Duve, Canary Tech, Oracle Opera/Fidelio). "
        "Императивы Федерального закона № 152-ФЗ [[cite:fz152]] (первичная локализация баз данных в РФ по ч. 5 ст. 18, "
        "строгий режим трансграничной передачи по ст. 12 и спецкатегорий по ст. 10) и Федерального закона № 572-ФЗ "
        "[[cite:fz572]] исключают передачу диалогов и данных гостей в зарубежные LLM-сервисы и требуют математически "
        "верифицируемой архитектуры защиты персональных данных."
    )

    p_body(
        f"Общественная значимость и кадровый контекст HoReCa. По оценкам отрасли и базовым параметрам сети "
        f"Cosmos Hotel Group ({base['hotels']} отеля, {fmt_ru(base['rooms'], 0)} номеров, штат ресепшн "
        f"{lab['front_desk_headcount']} сотрудников при годовой текучести {fmt_ru(lab['base_turnover_rate'] * 100, 0)}% "
        f"и стоимости замены сотрудника {fmt_ru(lab['replacement_cost_rub'], 0)} руб.), линейный персонал перегружен "
        f"рутинными запросами (выдача ключей, справки по инфраструктуре, заявки на уборку и меню). "
        f"Общественная значимость работы заключается в повышении доступности туруслуг, включая поддержку "
        f"маломобильных гостей по ГОСТ Р 51671-2020 [[cite:gost51671]], и развитии внутреннего туризма в рамках "
        f"Стратегии развития туризма РФ до 2035 года [[cite:strategy2035]]."
    )

    p_body(
        "Объект исследования — сквозной путь гостя (Customer Journey Map, CJM) в гостиничной сети Cosmos Hotel Group "
        "[[cite:afk_report]]. Предмет исследования — алгоритмические, архитектурные, нормативно-правовые и "
        "финансово-эконометрические методы непрерывной оценки пути гостя и проактивного управления качеством сервиса "
        "на базе суверенного ИИ-консьержа. Цель работы — разработать, математически обосновать, реализовать в виде "
        "проверяемого MVP-прототипа и экономически оценить программно-аппаратный комплекс ИИ-консьержа с движком "
        "CJM Evaluation Engine для сети из 44 отелей Cosmos."
    )

    p_body(
        "Для достижения цели решены пять взаимосвязанных задач:",
        space_after=1.0,
    )
    p_body(
        "1. Разработать формальную постановку задачи управления CJM на базе Марковских процессов (MDP), модель "
        "поаспектного анализа тональности (ABSA) с переходом к классификатору RuBERT в промышленном контуре и "
        "индексы трения CRI v2 и GFS.",
        space_after=0.5,
    )
    p_body(
        "2. Спроектировать и прототипировать событийную микросервисную архитектуру с транзакционными шлюзами к "
        "отечественным PMS («1С:Отель 8» по OData v3, TravelLine [[cite:reestr_po]]) и протоколу Opera FIAS, а также "
        "детерминированной валидацией JSON-вызовов.",
        space_after=0.5,
    )
    p_body(
        "3. Сформировать нормативно-правовой контур по 152-ФЗ [[cite:fz152]], 323-ФЗ [[cite:fz323]], 572-ФЗ "
        "[[cite:fz572]], Приказу РКН № 140 [[cite:rkn140]], ПП РФ № 1912 [[cite:pp1912]], ПП РФ № 713 / ФЗ № 109-ФЗ "
        "/ ПП РФ № 9 [[cite:mvd_reg]], 402-ФЗ [[cite:fz402]] и требованиям ФСТЭК/ФСБ "
        "[[cite:fstek21,pp1119,gost_kuznechik,ukaz250]].",
        space_after=0.5,
    )
    p_body(
        "4. Разработать модель кросс-холдинговой конвергенции с активами и партнерами АФК «Система» и контур "
        "энергосбережения Smart HVAC для технически пригодного номерного фонда.",
        space_after=0.5,
    )
    p_body(
        "5. Построить доказательную эконометрическую модель прироста RevPAR по методологии Cornell [[cite:anderson]] "
        "и стандарту USALI 12th [[cite:usali12]], провести анализ чувствительности и спроектировать методику "
        "будущего пилотного оценивания на базе метода синтетического контроля (SCM) [[cite:abadie]].",
        space_after=2.0,
    )

    # ==========================================================================
    # ГЛАВА 1
    # ==========================================================================
    add_heading_1(
        "ГЛАВА 1. ТЕОРЕТИКО-МЕТОДОЛОГИЧЕСКИЕ ОСНОВЫ АЛГОРИТМИЗАЦИИ ПУТИ ГОСТЯ И АНАЛИЗ АНАЛОГОВ",
        bookmark_name="ch1",
        bookmark_id=102,
        page_break_before=True,
        space_before=0,
        space_after=3,
    )

    add_heading_2(
        "1.1. Сущность концепции Customer Journey Map (CJM) в сетевом гостиничном бизнесе",
        bookmark_name="ch1_1",
        bookmark_id=103,
    )
    p_body(
        "Классическое измерение удовлетворенности гостей через анкеты после выезда (Post-Stay NPS) и публичные отзывы "
        "страдает системным запаздыванием: сбой сервиса фиксируется уже после завершения проживания, когда оперативное "
        "восстановление впечатлений невозможно. В рамках парадигмы управления сервисными роботами и ИИ-ассистентами "
        "[[cite:wirtz,huang_rust]] путь гостя требует непрерывного мониторинга в реальном времени."
    )

    runs_mdp = cites.resolve_runs(
        [
            "В работе задача управления качеством на траектории гостя математически формулируется как дискретный "
            "Марковский процесс принятия решений (MDP) ",
            ("M", False, True),
            " = ⟨",
            ("S", False, True),
            ", ",
            ("A", False, True),
            ", ",
            ("P", False, True),
            ", ",
            ("R", False, True),
            ", ",
            ("γ", False, True),
            "⟩. Состояние в момент диалога ",
            ("s", False, True),
            ("t", False, True, True),
            " = (",
            ("φ", False, True),
            ("t", False, True, True),
            ", ",
            ("S", False, True),
            ("ABSA", False, False, True),
            ",",
            ("t", False, True, True),
            ", ",
            ("N", False, True),
            ("повт", False, False, True),
            ",",
            ("t", False, True, True),
            ", ",
            ("T", False, True),
            ("wait", False, False, True),
            ",",
            ("t", False, True, True),
            ", ",
            ("C", False, True),
            ("sev", False, False, True),
            ",",
            ("t", False, True, True),
            ", ",
            ("E", False, True),
            ("prior", False, False, True),
            ") без циклического включения индекса CRI объединяет макрофазу ",
            ("φ", False, True),
            ("t", False, True, True),
            " ∈ {1, 2, 3, 4, 5} (Pre-Arrival, Arrival & Lobby, In-Stay, Check-Out, Post-Stay), оценку поаспектной "
            "тональности ",
            ("S", False, True),
            ("ABSA", False, False, True),
            ",",
            ("t", False, True, True),
            ", число повторных обращений ",
            ("N", False, True),
            ("повт", False, False, True),
            ",",
            ("t", False, True, True),
            ", накопленное время ожидания ",
            ("T", False, True),
            ("wait", False, False, True),
            ",",
            ("t", False, True, True),
            ", порог серьезности события ",
            ("C", False, True),
            ("sev", False, False, True),
            ",",
            ("t", False, True, True),
            " и приоритет статуса Cosmos Club ",
            ("E", False, True),
            ("prior", False, False, True),
            ". На первом этапе внедрения и в реализованном MVP используется детерминированная пороговая политика "
            "маршрутизации ",
            ("π", False, True),
            ("CRI", False, False, True),
            "(",
            ("s", False, True),
            ("t", False, True, True),
            "), переводящая обращение в одну из трех зон ответственности (автономный ответ ИИ, драфт с проверкой "
            "супервайзера или срочная эскалация на дежурного менеджера).",
        ]
    )
    add_p(indent=12.5, runs=runs_mdp, align=WD_ALIGN_PARAGRAPH.JUSTIFY)

    add_heading_2(
        "1.2. Сравнительный анализ мировых и отечественных аналогов отельных систем",
        bookmark_name="ch1_2",
        bookmark_id=104,
    )
    p_body(
        "Сравнительный анализ зарубежных и российских решений автоматизации гостиничного сервиса (Таблица 1) "
        "выявляет две крайности: либо дорогие антропоморфные роботы без интеграции с фолио PMS, либо простые "
        "кнопочные чат-боты, не способные перехватывать критические инциденты во время проживания."
    )

    add_table_caption(1, "Сравнительный анализ мировых и отечественных систем автоматизации отельного сервиса")
    t1 = doc.add_table(rows=6, cols=6)
    t1_headers = [
        "Система / Проект",
        "Каналы и интерфейс",
        "Интеграция с PMS",
        "In-Stay перехват",
        "Комплаенс РФ",
        "Отраслевой вывод",
    ]
    for j, h in enumerate(t1_headers):
        style_cell(t1.rows[0].cells[j], h, bold=True, size=10.0, align=WD_ALIGN_PARAGRAPH.CENTER)

    t1_rows = [
        (
            "Henn-na Hotel (Япония)",
            "Физические андроиды",
            "Односторонняя (частичная)",
            "Отсутствует (реактивный)",
            "Неприменимо",
            "Деактивация около 50% роботов из-за сбоев и неудобства",
        ),
        (
            "Hilton Connie (США, IBM)",
            "Робот на стойке лобби",
            "Отсутствует (справка)",
            "Отсутствует",
            "Неприменимо",
            "Пилот закрыт: высокие задержки ответа, нет связи с фолио",
        ),
        (
            "Cosmopolitan Rose (США)",
            "SMS / Web-чат",
            "Двусторонняя (Opera)",
            "Реактивный сценарий",
            "Зарубежное облако",
            "Рост трат гостей (+39%), но риск галлюцинаций и нет 152-ФЗ",
        ),
        (
            "Боты РФ (TravelLine / Bnovo)",
            "Мессенджеры",
            "Чтение броней и статусов",
            "Статические опросы",
            "Соответствует",
            "Низкая вовлеченность в диалог без превентивного скоринга",
        ),
        (
            "Cosmos AI Concierge (проект)",
            "PWA, Telegram, киоск, голос",
            "1С OData v3, TL, Opera FIAS",
            "Предиктивный (CRI v2)",
            "152/323/572-ФЗ, ПП 1912",
            f"Окупаемость {fmt_ru(s1['payback_calendar_months'], 1)}–{fmt_ru(s2['payback_calendar_months'], 1)} мес. (USALI 12th), MVP готов",
        ),
    ]
    for i, row_data in enumerate(t1_rows, start=1):
        for j, val in enumerate(row_data):
            style_cell(t1.rows[i].cells[j], val, size=10.0, bold=(i == 5 and j == 0))
    style_table_gost(t1, [28.0, 25.0, 27.7, 26.8, 26.5, 36.0])

    add_heading_2(
        "1.3. Психология сервиса: Human-in-the-Loop и разрешение Service Recovery Paradox",
        bookmark_name="ch1_3",
        bookmark_id=105,
    )
    p_body(
        "Мета-анализ эмпирических исследований де Матоса и соавт. [[cite:dematos]] показал, что гипотеза «парадокса "
        "восстановления сервиса» (Service Recovery Paradox [[cite:mccollough]]) не является универсальной: компенсированный "
        "сбой статистически значимо повышает ситуативную удовлетворенность, однако не создает устойчивого бонуса "
        "поведенческой лояльности и повторных покупок, а повторный сбой («double deviation» — формальная отписка бота на жалобу) резко снижает доверие. "
        "Экспериментальные исследования Чой, Маттилы и Болтон [[cite:choi_mattila]] подтверждают, что при провале "
        "автономного сервисного робота или бота именно своевременное вмешательство человека сглаживает негативную "
        "реакцию гостя. Для предотвращения повторных ошибок в комплексе внедрен регламент «Golden 15 Minutes»: "
        "тревоги высокой критичности немедленно передаются дежурному менеджеру с целевым SLA реакции до 15 минут."
    )

    add_p(
        indent=12.5,
        align=WD_ALIGN_PARAGRAPH.JUSTIFY,
        runs=[
            "Для маршрутизации обращений разработан модифицированный индекс риска жалобы CRI(t) v2 с явной отсечкой "
            "критической серьезности инцидента ",
            ("C", False, True),
            ("sev", False, False, True),
            "(t) и интегральный индекс трения гостевого пути GFS по всем активным (непустым) макрофазам проживания ",
            ("Φ", False, True),
            ("active", False, False, True),
            ":",
        ],
    )

    add_gost_formula_table(build_omml_cri_v2(cjm["cri_v2_params"]), 1)
    add_gost_formula_table(build_omml_gfs(), 2)

    runs_cri_desc = [
        ("где "),
        ("C", False, True),
        ("sev", False, False, True),
        ("(t) ∈ [0; 1] — оценка критической серьезности инцидента (при "),
        ("C", False, True),
        ("sev", False, False, True),
        ("(t) ≥ 0,85 включается аварийный оверрайд в Зону 3 независимо от тональности); "),
        ("S", False, True),
        ("ABSA", False, False, True),
        ("(t) ∈ [−1; +1] — поаспектная эмоциональная валентность (в MVP реализована на базе словарно-синтаксического "
        "анализатора с окном отрицания и усилителями, в промышленном контуре — дообученный классификатор RuBERT "
        "[[cite:rubert]]); "),
        ("N", False, True),
        ("повт", False, False, True),
        ("(t) — счетчик повторных обращений; "),
        ("T", False, True),
        ("wait", False, False, True),
        ("(t) / (2 · "),
        ("T", False, True),
        ("SLA", False, False, True),
        (") — нормированное время ожидания реакции служб; "),
        ("E", False, True),
        ("prior", False, False, True),
        (" ∈ [0; 1] — поправочный приоритет статуса Cosmos Club. С учетом эффекта «Зловещей долины» (Uncanny Valley "
        "и Mind Perception Theory [[cite:mori,gray_wegner]]) интерфейс сознательно лишен 3D-аватаров и имитации "
        "человеческих эмоций, работая как прозрачный сервисный со-пилот с границами Зоны 1 (CRI < 0,40), Зоны 2 "
        "(0,40 ≤ CRI < 0,70) и Зоны 3 (CRI ≥ 0,70)."),
    ]
    add_p(indent=12.5, runs=cites.resolve_runs(runs_cri_desc), align=WD_ALIGN_PARAGRAPH.JUSTIFY)

    add_figure_with_caption(
        FIGURES_DIR / "fig1_hitl_ablation.png",
        1,
        "Архитектура маршрутизации Human-in-the-Loop (CRI v2) и результаты абляции на 100 диалогах",
        width_mm=138.0,
        space_before=1.0,
        space_after=1.0,
    )

    p_body(
        f"Абляционный эксперимент в детерминированном MVP-прототипе на {cjm['dataset_size']} размеченных диалогах (распределение по фазам "
        f"1–5: 12/19/46/12/11; по зонам 1–3: 45/30/25; включая {cjm['emergency_count']} аварийных инцидентов, "
        f"Рисунок 1) подтвердил необходимость аварийного оверрайда: линейная версия CRI v1 пропустила все аварийные "
        f"кейсы ({cjm['emergency_caught_v1']}/{cjm['emergency_count']}, {fmt_ru(cjm['emergency_recall_v1_pct'], 0)}%) "
        f"и показала точность маршрутизации {fmt_ru(cjm['zone_accuracy_v1_pct'], 0)}% при "
        f"{cjm['vip_false_escalations_v1']}/{cjm['vip_neutral_total']} "
        f"({fmt_ru(cjm['vip_false_escalations_v1_rate_pct'], 0)}%) ложных эскалациях на нейтральных VIP-запросах. "
        f"Модель CRI v2 достигла {fmt_ru(cjm['zone_accuracy_v2_pct'], 0)}% точности зон "
        f"({cjm['zone_correct_v2']}/{cjm['dataset_size']}), "
        f"{cjm['emergency_caught_v2']}/{cjm['emergency_count']} ({fmt_ru(cjm['emergency_recall_v2_pct'], 0)}%) "
        f"перехвата аварий, {fmt_ru(cjm['aspect_accuracy_pct'], 0)}% точности аспектов и "
        f"{fmt_ru(cjm['vip_false_escalations_v2_rate_pct'], 0)}% ложных VIP-эскалаций при медиане задержки "
        f"скоринга p50 = {fmt_ru(cjm['latency_ms']['p50'], 2)} мс (p99 = {fmt_ru(cjm['latency_ms']['p99'], 2)} мс)."
    )

    # ==========================================================================
    # ГЛАВА 2
    # ==========================================================================
    add_heading_1(
        "ГЛАВА 2. АРХИТЕКТУРА ПРОГРАММНО-АППАРАТНОГО КОМПЛЕКСА И СУВЕРЕННЫЙ СТЕК ИНТЕГРАЦИИ",
        bookmark_name="ch2",
        bookmark_id=106,
        page_break_before=True,
        space_before=0,
        space_after=3,
    )

    add_heading_2(
        "2.1. Сквозная микросервисная киберфизическая архитектура решения (C4 Container)",
        bookmark_name="ch2_1",
        bookmark_id=107,
    )
    p_body(
        "Программно-аппаратный комплекс спроектирован в событийно-ориентированной архитектуре (Event-Driven "
        "Architecture) с жесткой изоляцией доменов данных и сквозной интеграцией через шину Apache Kafka и векторную "
        "базу знаний Qdrant (Рисунок 2). Клиентский вход объединяет Web PWA по QR-коду номера, Telegram Mini App, "
        "киоск самозаселения Cosmos Kiosk Pro и голосовой интерфейс, не требуя установки мобильных приложений."
    )

    add_figure_with_caption(
        FIGURES_DIR / "fig2_c4_architecture.png",
        2,
        "Контейнерная C4-диаграмма программно-аппаратного комплекса «ИИ-консьерж Cosmos»",
        width_mm=164.0,
    )

    p_body(
        f"Гарантированная транзакционность шлюза Hospitality Hub. При обрыве связи с PMS отеля наивная интеграция "
        f"вызывает двойные списания на фолио гостя или рассинхронизацию при выезде. В Hospitality Hub реализован "
        f"паттерн Transactional Outbox: заказы сохраняются в локальной БД со статусом PENDING и асинхронно доставляются "
        f"в «1С:Отель 8» (протокол OData v3) с заголовком Idempotency-Key или в Opera FIAS TCP (предварительная "
        f"проверка PI — Posting Inquiry перед PS — Posting Simple), а Check-Out блокируется барьером HTTP 409 Conflict "
        f"до полного погашения очереди. В верифицированном тесте сбоя 1С OData v3 из {pms['odata_1c_outage_test']['repeat_clicks']} "
        f"повторных кликов после первичного HTTP {pms['odata_1c_outage_test']['initial_http_status']} все ретраи "
        f"дедуплицированы (1 списание на {fmt_ru(pms['odata_1c_outage_test']['folio_total_rub'], 0)} руб., дублей: "
        f"{pms['odata_1c_outage_test']['duplicate_charges']}); в тесте потери ACK Opera FIAS проверка PI исключила "
        f"дубль при сумме {fmt_ru(pms['opera_fias_ack_drop_test']['folio_total_rub'], 0)} руб. ({pms['opera_fias_ack_drop_test']['duplicate_charges']} дублей)."
    )

    add_heading_2(
        "2.2. Двухуровневый LLM-контур, Guardrails и гарантированная транзакционность",
        bookmark_name="ch2_2",
        bookmark_id=108,
    )
    p_body(
        f"При свободной авторегрессионной генерации длиной T = 120 токенов даже 1% локальной ошибки на шаг дает "
        f"вероятность безошибочного JSON лишь 0,99^120 ≈ 29,9%, что недопустимо для начисления счетов и учета "
        f"пищевых аллергенов. Поэтому в целевом промышленном контуре объединены: (1) Sber GigaChat Pro/Ultra для "
        f"сложного этикета и нестандартных сценариев и (2) локальный кластер в ЦОД MWS ({gpu['cluster_topology']}) "
        f"на базе квантованной модели Qwen 2.5 14B/32B AWQ [[cite:awq]] под движком vLLM PagedAttention [[cite:vllm]] "
        f"с детерминированным декодированием Outlines/XGrammar [[cite:outlines]], маскирующим недопустимые логиты "
        f"конечным автоматом (FSM). С учетом VAD endpointing (200–400 мс), потоковых ASR/TTS и сетевого RTT "
        f"(20–60 мс) целевой полный цикл голосового ответа составляет p50 ~ 650–850 мс. Поверх вывода LLM действует "
        f"детерминированный слой Guardrails и Hard Inventory Check (проверка реального меню, цен и аллергенов). "
        f"Сопоставление проектных характеристик и фактически измеренных показателей MVP приведено в Таблице 2."
    )

    add_table_caption(
        2,
        "Проектные параметры двухконтурного ИИ-контура и верифицированные показатели прототипа Cosmos Hospitality Hub MVP",
    )
    t2 = doc.add_table(rows=6, cols=4)
    t2_headers = [
        "Подсистема / Контур",
        "Проектное решение (Прод ЦОД MWS)",
        "Реализация и тест в MVP",
        "Измеренный результат MVP",
    ]
    for j, h in enumerate(t2_headers):
        style_cell(t2.rows[0].cells[j], h, bold=True, size=10.0, align=WD_ALIGN_PARAGRAPH.CENTER)

    t2_rows = [
        (
            "Двухуровневый LLM и CJM",
            "GigaChat Pro/Ultra + Qwen 2.5 14B/32B AWQ (vLLM + Outlines/XGrammar, 12× L40S N+1)",
            f"Абляция CRI v2 на {cjm['dataset_size']} диалогах ({cjm['emergency_count']} аварий)",
            f"{fmt_ru(cjm['zone_accuracy_v2_pct'], 0)}% точность зон; {cjm['emergency_caught_v2']}/{cjm['emergency_count']} аварий; p50 {fmt_ru(cjm['latency_ms']['p50'], 2)} мс",
        ),
        (
            "Guardrails и аллергены",
            "FSM-маскирование + Hard Inventory & Allergy Check перед PMS",
            f"Набор из {gp['total_cases']} негативных/валидных JSON-кейсов",
            f"{gp['passed_cases']}/{gp['total_cases']} пройдено (100%); блокировка цен, стоп-листа и 3 аллергенов",
        ),
        (
            "Шлюз PMS (Outbox + Saga)",
            "Go-коннекторы 1С:Отель OData v3, TravelLine, Opera FIAS TCP",
            "Отказ 1С (3 повтора), потеря ACK FIAS, барьер выезда",
            "0 дублей списаний; HTTP 409 барьер Check-Out до синхронизации",
        ),
        (
            "Privacy & Sanitization",
            "Приказ РКН № 140 + ГОСТ «Кузнечик» Token Vault + RoomSessionFlush",
            "Детекция PII + санитизация мед. тайны МЕДСИ + flush",
            f"{gp['pii_entities_masked']}/{gp['pii_entities_total']} PII замаскировано; {pms['pre_checkout_barrier_test']['wiped_keys_count']} ключа стерто, {pms['pre_checkout_barrier_test']['retained_audit_count']} фиск. сохранено",
        ),
        (
            "Edge CV аналитика лобби",
            "YOLOv11s (только class person) в /dev/shm без сохранения кадров",
            f"Поток {cv['frames_processed']} кадров ({cv['stream_fps']} FPS) + калибровка 0–15 чел.",
            f"Макс. TTL {fmt_ru(cv['max_frame_lifetime_ms'], 2)} мс (< {int(cv['max_frame_lifetime_threshold_ms'])} мс); 0 Б на диск; {cv['exact_matches_0_to_15']}/{cv['total_calibration_frames']} точно",
        ),
    ]
    for i, rdata in enumerate(t2_rows, start=1):
        for j, val in enumerate(rdata):
            style_cell(t2.rows[i].cells[j], val, size=10.0, bold=(j == 0))
    style_table_gost(t2, [34.0, 52.0, 40.0, 44.0])

    p_body(
        f"Экономика собственной GPU-инфраструктуры. Для {fmt_ru(gpu['rooms'], 0)} номеров при загрузке "
        f"{fmt_ru(gpu['occupancy'] * 100, 1)}% ({fmt_ru(gpu['occupied_rooms_daily'], 0)} занятых номеров/сут), "
        f"6 контактах/день и 60% попаданий в семантический кэш нагрузка составляет {fmt_ru(gpu['total_api_calls_per_month'] / 1e6, 2)} млн "
        f"API-вызовов/мес. (с учетом RAG 1,15×), что в облаке стоит {fmt_ru(gpu['cloud_annual_mln'], 2)} млн руб./год. "
        f"Консолидированный кластер из {gpu['gpu_count']} ускорителей NVIDIA L40S 48GB (3 сервера: 8 Active + 4 Standby N+1) "
        f"в ЦОД MWS требует {fmt_ru(gpu['capex_mln'], 2)} млн руб. CAPEX и {fmt_ru(gpu['own_annual_opex_mln'], 2)} млн руб./год OPEX, "
        f"снижая OPEX на {fmt_ru(gpu['annual_opex_savings_mln'], 2)} млн руб./год (окупаемость GPU-кластера — "
        f"{fmt_ru(gpu['gpu_payback_months'], 1)} мес.)."
    )

    add_heading_2(
        "2.3. Киоски самозаселения, видеоаналитика Edge CV и нормативный комплаенс РФ",
        bookmark_name="ch2_3",
        bookmark_id=109,
    )
    p_body(
        f"Для разгрузки стойки СПиР предусмотрено {kiosk['kiosks_count']} киосков самозаселения Cosmos Kiosk Pro "
        f"(по {kiosk['kiosks_per_hotel']} на отель, CAPEX {fmt_ru(kiosk['capex_mln'], 2)} млн руб., OPEX "
        f"{fmt_ru(kiosk['opex_mln'], 1)} млн руб./год) со сканером паспортов, энкодером ключей и терминалом МИР/СБП. "
        f"В соответствии с ПП РФ от 27.11.2025 № 1912 [[cite:pp1912]] идентификация личности гостя при заселении через "
        f"терминал выполняется через ЕБС, портал Госуслуг или водительское удостоверение, а при отсутствии цифрового "
        f"профиля предусмотрен резервный канал — 5-секундная видеосверка живым оператором СПиР; передача сведений в МВД "
        f"автоматизирована по регламенту ПП РФ № 713, ФЗ № 109-ФЗ и ПП РФ № 9 [[cite:mvd_reg]]."
    )

    add_figure_with_caption(
        FIGURES_DIR / "fig3_zero_biometric_cv.png",
        3,
        "Контур небиометрической видеоаналитики Zero-Biometric Edge CV и разграничение контуров по ПП РФ № 1912",
        width_mm=164.0,
    )

    p_body(
        f"Контур Zero-Biometric Edge CV (Рисунок 3) полностью выведен из-под сферы 572-ФЗ [[cite:fz572]]: камера лобби "
        f"используется исключительно для подсчета длины очереди по обезличенным силуэтам (class person) в оперативной "
        f"памяти (/dev/shm) без моделей распознавания лиц, без Re-ID трекинга и при аппаратном запрете записи на диск "
        f"(в тесте MVP: 0 байт на диске, 0 биометрических векторов, максимальное время жизни кадра "
        f"{fmt_ru(cv['max_frame_lifetime_ms'], 2)} мс при пороге {int(cv['max_frame_lifetime_threshold_ms'])} мс). "
        f"Шлюз Redaction Gateway обеспечивает обезличивание методом введения идентификаторов по Приказу РКН № 140 "
        f"[[cite:rkn140]] с шифрованием Token Vault по ГОСТ Р 34.12-2015 («Кузнечик») [[cite:gost_kuznechik]], "
        f"санитизирует медицинские жалобы по ст. 10 152-ФЗ [[cite:fz152]] и ст. 13 323-ФЗ [[cite:fz323]] перед "
        f"хэндоффом в МЕДСИ, а протокол RoomSessionFlush при Check-Out стирает диалоговые и сессионные ключи, "
        f"сохраняя фискальные записи фолио по ст. 29 402-ФЗ [[cite:fz402]] и требованиям ФСТЭК № 21 / ПП РФ № 1119 "
        f"[[cite:fstek21,pp1119,ukaz250]]."
    )

    # ==========================================================================
    # ГЛАВА 3
    # ==========================================================================
    add_heading_1(
        "ГЛАВА 3. ПРАКТИЧЕСКАЯ РЕАЛИЗАЦИЯ, ЭКОНОМИЧЕСКАЯ ЭФФЕКТИВНОСТЬ И АПРОБАЦИЯ",
        bookmark_name="ch3",
        bookmark_id=110,
        page_break_before=True,
        space_before=0,
        space_after=3,
    )

    add_heading_2(
        "3.1. Дорожная карта внедрения (18 месяцев) и проектируемая методика валидации (SCM)",
        bookmark_name="ch3_1",
        bookmark_id=111,
    )
    p_body(
        f"Тиражирование ядра IT Core на все {base['hotels']} отеля ({fmt_ru(base['rooms'], 0)} номеров) спроектировано "
        f"по методологии Stage-Gate на 18 месяцев с общим бюджетом IT Core {fmt_ru(s1['capex_mln'], 2)} млн руб. (Таблица 3) "
        f"и адаптацией UX под бренды Cosmos Collection 5* («невидимый батлер»), Cosmos Hotels/Selection 4*, "
        f"Cosmos Smart 3* и Cosmos Stay. Для будущего полевого пилота на контрастной паре Фазы 1 (Cosmos Smart "
        f"Семеновская 120 н. и Cosmos Collection Изумрудный Лес 143 н.) спроектирована квазиэкспериментальная методика "
        f"оценки чистого инкрементального эффекта методом синтетического контроля (Synthetic Control Method, SCM "
        f"[[cite:abadie]]) в связке с Difference-in-Differences, позволяющая изолировать влияние ИИ-консьержа от "
        f"сезонности и макроэкономических сдвигов."
    )

    add_table_caption(3, f"Календарная дорожная карта внедрения ядра IT Core на {base['hotels']} отеля Cosmos Hotel Group")
    t3 = doc.add_table(rows=len(phases) + 1, cols=5)
    t3_headers = ["Фаза", "Срок (мес.)", "Охват (накоп. отели / номера)", "CAPEX фазы", "Ключевые результаты и вехи"]
    for j, h in enumerate(t3_headers):
        style_cell(t3.rows[0].cells[j], h, bold=True, size=10.0, align=WD_ALIGN_PARAGRAPH.CENTER)

    for idx, ph in enumerate(phases, start=1):
        coverage = (
            "Стенд MWS (0 / 0)"
            if ph["cumulative_hotels"] == 0
            else f"+{ph['hotels_added']} ({ph['cumulative_hotels']} / {fmt_ru(ph['cumulative_rooms'], 0)})"
        )
        row_vals = (
            ph["name"],
            ph["months"],
            coverage,
            f"{fmt_ru(ph['capex_mln'], 2)} млн руб.",
            ph["deliverables"],
        )
        for j, val in enumerate(row_vals):
            align = WD_ALIGN_PARAGRAPH.CENTER if j in (1, 3) else WD_ALIGN_PARAGRAPH.LEFT
            style_cell(t3.rows[idx].cells[j], val, size=10.0, align=align)
    style_table_gost(t3, [34.0, 18.0, 34.0, 26.0, 58.0])

    add_p(
        indent=12.5,
        align=WD_ALIGN_PARAGRAPH.JUSTIFY,
        runs=[
            "Типологическая адаптация под брендовый портфель сети предусматривает дифференциацию UX-сценариев: "
            "для Cosmos Collection 5* консьерж работает в режиме «невидимого батлера» (формирует подсказки персоналу с "
            "повышенным весом ",
            ("E", False, True),
            ("prior", False, False, True),
            "), для Cosmos Hotels и Selection 4* — как омниканальный сервис бронирования ресторанов, SPA и MICE-услуг, "
            "для Cosmos Smart 3* — с фокусом на экспресс-заселение через киоски, а для апарт-отелей Cosmos Stay — "
            "с управлением регулярным клинингом и доставкой.",
        ],
    )

    add_heading_2(
        "3.2. Интеллектуальное управление микроклиматом Smart HVAC и эффекты ESG",
        bookmark_name="ch3_2",
        bookmark_id=112,
    )
    p_body(
        "Алгоритм управления климатом (FSM Climate Engine) связывает контроллеры KNX/BACnet и миллиметровые датчики "
        "присутствия 60 ГГц mmWave с фазами CJM через четыре режима: (1) Vacant — дежурный экономный профиль после "
        "Check-Out; (2) Pre-Arrival — плавный выход на целевые 22 °C перед заездом гостя; (3) In-Room — поддержание "
        "персональных уставок температуры из профиля Cosmos Club; (4) Out-of-Room — сдвиг уставки на 2,5 °C при "
        "отсутствии гостя или открытом окне."
    )
    p_body(
        f"Контур Smart HVAC (протоколы KNX/BACnet + датчики присутствия 60 ГГц mmWave в связке с состояниями CJM: "
        f"Vacant / Pre-Arrival / In-Room / Out-of-Room) применим не ко всему фонду сети, а строго к технически "
        f"пригодным {fmt_ru(hvac['eligible_rooms'], 0)} номерам в {hvac['eligible_hotels']} отелях с автоматизированным "
        f"климатом; старый стояковый фонд ({fmt_ru(hvac['excluded_rooms'], 0)} номеров, включая ГК «Космос» ВДНХ 1979 г. "
        f"постройки) осознанно исключен из сметы. При CAPEX {fmt_ru(hvac['capex_mln'], 2)} млн руб. "
        f"({fmt_ru(hvac['room_retrofit_capex_rub'], 0)} руб./номер + {fmt_ru(hvac['hotel_bms_gateway_capex_rub'], 0)} руб./шлюз "
        f"BMS) и OPEX {fmt_ru(hvac['opex_mln'], 1)} млн руб./год расчетная годовая экономия составляет "
        f"{fmt_ru(hvac['heat_savings_mln'], 2)} млн руб. по теплу ({fmt_ru(hvac['heat_saving_pct'] * 100, 1)}%, "
        f"{fmt_ru(hvac['heat_saved_gcal'], 0)} Гкал) и {fmt_ru(hvac['elec_savings_mln'], 2)} млн руб. по электроэнергии "
        f"({fmt_ru(hvac['elec_saving_pct'] * 100, 1)}%, {fmt_ru(hvac['elec_saved_ths_kwh'], 0)} тыс. кВт·ч), суммарно "
        f"{fmt_ru(hvac['total_savings_mln'], 2)} млн руб./год при предотвращении выбросов "
        f"{fmt_ru(hvac['co2_total_tons'], 0)} т CO₂/год ({fmt_ru(hvac['co2_scope1_tons'], 0)} т Scope 1 и "
        f"{fmt_ru(hvac['co2_scope2_tons'], 0)} т Scope 2)."
    )

    add_heading_2(
        "3.3. Экосистемная конвергенция активов АФК «Система» (Cosmos Club 2.0)",
        bookmark_name="ch3_3",
        bookmark_id=113,
    )
    p_body(
        f"В рамках программы лояльности Cosmos Club 2.0 реализован брокер экосистемных сервисов с отбором кандидатов "
        f"первого этапа на графовой модели LightGCN [[cite:lightgcn]] и последующим контекстным ранжированием по фазе "
        f"CJM: (1) Bronevik B2B (экосистема МТС: корпоративные и MICE-бронирования, оборот {fmt_ru(syn['partners'][2]['gmv_mln'], 0)} "
        f"млн руб., EBITDA {fmt_ru(syn['partners'][2]['cosmos_ebitda_mln'], 1)} млн); (2) ГК «МЕДСИ» (защищенный "
        f"диплинк телемедицины и чекапов по 323-ФЗ без сохранения медицинских данных в БД отеля, оборот "
        f"{fmt_ru(syn['partners'][0]['gmv_mln'], 0)} млн руб., EBITDA {fmt_ru(syn['partners'][0]['cosmos_ebitda_mln'], 1)} млн); "
        f"(3) Агрохолдинг «Степь» (поставки Farm-to-Table F&B, оборот {fmt_ru(syn['partners'][1]['gmv_mln'], 0)} млн руб., "
        f"EBITDA {fmt_ru(syn['partners'][1]['cosmos_ebitda_mln'], 1)} млн); (4) коммерческое партнерство с Ozon fresh "
        f"(экспресс-доставка в номер, оборот {fmt_ru(syn['partners'][3]['gmv_mln'], 0)} млн руб., EBITDA "
        f"{fmt_ru(syn['partners'][3]['cosmos_ebitda_mln'], 1)} млн). Совокупный партнерский оборот составляет "
        f"{fmt_ru(syn['partner_ecosystem_gmv_mln'], 1)} млн руб./год, чистая маржа Cosmos — "
        f"{fmt_ru(syn['partner_ebitda_mln'], 1)} млн руб./год (CAPEX шлюзов {fmt_ru(syn['partner_gateways_capex_mln'], 1)} млн, "
        f"OPEX {fmt_ru(syn['partner_api_opex_mln'], 1)} млн/год)."
    )

    add_heading_2(
        "3.4. Эконометрическое моделирование RevPAR и сводная финансовая модель (USALI 12th)",
        bookmark_name="ch3_4",
        bookmark_id=114,
    )
    add_p(
        indent=12.5,
        align=WD_ALIGN_PARAGRAPH.JUSTIFY,
        runs=cites.resolve_runs(
            [
                f"Оценка доходного эффекта опирается на официальную базу Cosmos Hotel Group за 2025 г. [[cite:afk_report]]: "
                f"{base['hotels']} отеля, {fmt_ru(base['rooms'], 0)} номеров, совокупная выручка "
                f"{fmt_ru(base['revenue_total_mln'] / 1000.0, 1)} млрд руб., OIBDA {fmt_ru(base['oibda_mln'] / 1000.0, 1)} млрд руб. "
                f"(рентабельность {fmt_ru(base['oibda_margin_pct'], 1)}%), загрузка {fmt_ru(base['occupancy'] * 100, 1)}%, "
                f"RevPAR = {fmt_ru(base['revpar_rub'], 0)} руб., ADR = {fmt_ru(base['adr_rub'], 0)} руб. (номерная выручка "
                f"{fmt_ru(base['base_room_revenue_mln'] / 1000.0, 2)} млрд руб./год). Для моделирования репутационной эластичности "
                f"применено панельное уравнение Cornell University [[cite:anderson]] с российским коэффициентом консервативности "
                f"переноса ",
                ("k", False, True),
                ("RU", False, False, True),
                f" = {fmt_ru(rep['k_ru'], 2)} (β₁ = {fmt_ru(rep['beta_adr'], 2)}, β₂ = {fmt_ru(rep['beta_occ'], 2)}):",
            ]
        ),
    )

    add_gost_formula_table(build_omml_cornell(), 3)
    add_gost_formula_table(build_omml_revpar_delta(rep), 4)

    p_body(
        f"При целевом росте интегрального рейтинга GRI с {fmt_ru(rep['gri_base'], 0)}% до {fmt_ru(rep['gri_target'], 0)}% "
        f"репутационный прирост выручки составляет {fmt_ru(rep['reputation_revenue_mln'], 1)} млн руб., что по нормам "
        f"маржинальности USALI 12th Revised Edition [[cite:usali12]] (GOP-маржа 80% на ADR и 60% на загрузке) дает "
        f"{fmt_ru(rep['reputation_ebitda_full_mln'], 1)} млн руб. EBITDA (в Сценарии 1 без киосков учтено 50% эффекта — "
        f"{fmt_ru(rep['reputation_ebitda_s1_mln'], 1)} млн руб.). Дополнительно формируются: переключение 8,5% OTA-ночей "
        f"в прямой канал ({fmt_ru(ota['ota_ebitda_mln'], 1)} млн руб. при чистой экономии {fmt_ru(ota['savings_per_night_rub'], 2)} "
        f"руб./ночь), допродажи допуслуг ({fmt_ru(anc['ancillary_s1_mln'], 1)} млн в С1 и {fmt_ru(anc['ancillary_s2_mln'], 1)} "
        f"млн в С2–С3), оптимизация ФОТ ({lab['fte_saved']} FTE = {fmt_ru(lab['fot_savings_mln'], 2)} млн) и снижение "
        f"текучести СПиР на 35% ({fmt_ru(lab['turnover_savings_mln'], 2)} млн руб.). Финансовая динамика по 36-месячному "
        f"дисконтированному денежному потоку (r = {fmt_ru(fin['parameters']['discount_rate'] * 100, 0)}%, календарное "
        f"развертывание по фазам 0–3 и лаг стабилизации 2 мес.) показана на Рисунке 4 и сведена в Таблице 4."
    )

    add_figure_with_caption(
        FIGURES_DIR / "fig4_financial_dynamics.png",
        4,
        "Финансовая динамика пофазного внедрения (36 мес.) и структура прироста EBITDA Cosmos HG",
        width_mm=164.0,
    )

    add_table_caption(4, "Сводная финансово-инвестиционная модель по стандарту USALI 12th (r = 18%, горизонт 36 мес.)")
    t4 = doc.add_table(rows=9, cols=4)
    t4_headers = [
        "Показатель эффективности",
        "Сценарий 1: IT Core",
        "Сценарий 2: Hospitality Full",
        "Сценарий 3: Holding Synergy",
    ]
    for j, h in enumerate(t4_headers):
        style_cell(t4.rows[0].cells[j], h, bold=True, size=10.0, align=WD_ALIGN_PARAGRAPH.CENTER)

    t4_rows = [
        ("Капитальные затраты (CAPEX), млн руб.", fmt_ru(s1["capex_mln"], 2), fmt_ru(s2["capex_mln"], 2), fmt_ru(s3["capex_mln"], 2)),
        ("Операционные расходы (OPEX run-rate), млн руб./год", fmt_ru(s1["opex_mln"], 2), fmt_ru(s2["opex_mln"], 2), fmt_ru(s3["opex_mln"], 2)),
        ("Валовый эффект EBITDA (run-rate), млн руб./год", fmt_ru(s1["gross_ebitda_mln"], 1), fmt_ru(s2["gross_ebitda_mln"], 1), fmt_ru(s3["gross_ebitda_mln"], 1)),
        ("Чистый денежный поток (Net CF run-rate), млн руб./год", fmt_ru(s1["net_cf_runrate_mln"], 1), fmt_ru(s2["net_cf_runrate_mln"], 1), fmt_ru(s3["net_cf_runrate_mln"], 1)),
        ("Календарный срок окупаемости (с мес. 0), мес.", fmt_ru(s1["payback_calendar_months"], 1), fmt_ru(s2["payback_calendar_months"], 1), fmt_ru(s3["payback_calendar_months"], 1)),
        ("Дисконтированный NPV (36 мес., r = 18%), млн руб.", fmt_ru(s1["npv_3y_mln"], 1), fmt_ru(s2["npv_3y_mln"], 1), fmt_ru(s3["npv_3y_mln"], 1)),
        ("Внутренняя норма доходности (IRR), % год.", f"{fmt_ru(s1['irr_annual_pct'], 1)}%", f"{fmt_ru(s2['irr_annual_pct'], 1)}%", f"{fmt_ru(s3['irr_annual_pct'], 1)}%"),
        ("Экосистемный оборот партнеров (GMV), млн руб./год", fmt_ru(s1["partner_ecosystem_gmv_mln"], 1), fmt_ru(s2["partner_ecosystem_gmv_mln"], 1), fmt_ru(s3["partner_ecosystem_gmv_mln"], 1)),
    ]
    for i, rdata in enumerate(t4_rows, start=1):
        for j, val in enumerate(rdata):
            align = WD_ALIGN_PARAGRAPH.LEFT if j == 0 else WD_ALIGN_PARAGRAPH.RIGHT
            style_cell(t4.rows[i].cells[j], val, size=10.0, bold=(i in (5, 6)), align=align)
    style_table_gost(t4, [74.0, 32.0, 32.0, 32.0])

    s1_low = sens["s1"]["0.25"]["0.18"]
    s1_mid = sens["s1"]["0.50"]["0.18"]
    s1_hi = sens["s1"]["0.75"]["0.18"]
    s2_low = sens["s2"]["0.25"]["0.18"]
    s2_mid = sens["s2"]["0.50"]["0.18"]
    s2_hi = sens["s2"]["0.75"]["0.18"]
    add_p(
        indent=12.5,
        align=WD_ALIGN_PARAGRAPH.JUSTIFY,
        runs=[
            "Проверка устойчивости при варьировании коэффициента переноса репутации ",
            ("k", False, True),
            ("RU", False, False, True),
            " ∈ {0,25; 0,50; 0,75} (r = 18%) подтверждает положительный NPV даже при жестком консерватизме ",
            ("k", False, True),
            ("RU", False, False, True),
            f" = 0,25: в Сценарии 1 NPV составляет "
            f"{fmt_ru(s1_low['npv_3y_mln'], 1)} / {fmt_ru(s1_mid['npv_3y_mln'], 1)} / {fmt_ru(s1_hi['npv_3y_mln'], 1)} млн руб. "
            f"(IRR {fmt_ru(s1_low['irr_annual_pct'], 1)}%–{fmt_ru(s1_hi['irr_annual_pct'], 1)}%), в Сценарии 2 — "
            f"{fmt_ru(s2_low['npv_3y_mln'], 1)} / {fmt_ru(s2_mid['npv_3y_mln'], 1)} / {fmt_ru(s2_hi['npv_3y_mln'], 1)} млн руб. "
            f"(окупаемость {fmt_ru(s2_low['payback_calendar_months'], 1)}–{fmt_ru(s2_hi['payback_calendar_months'], 1)} мес.).",
        ],
    )

    # ==========================================================================
    # ЗАКЛЮЧЕНИЕ
    # ==========================================================================
    add_heading_1(
        "ЗАКЛЮЧЕНИЕ",
        bookmark_name="conclusion",
        bookmark_id=115,
        page_break_before=True,
        space_before=0,
        space_after=3,
    )

    p_body(
        "В результате выполнения конкурсной работы решены все поставленные научные, инженерные, правовые и "
        "экономические задачи:"
    )
    p_body(
        f"1. Формализован путь гостя CJM в нотации MDP и создан модифицированный движок оценки риска CRI v2 / GFS, "
        f"обеспечивший в апробации на {cjm['dataset_size']} диалогах {fmt_ru(cjm['zone_accuracy_v2_pct'], 0)}% точности "
        f"маршрутизации и {cjm['emergency_caught_v2']}/{cjm['emergency_count']} перехвата критических инцидентов "
        f"(против {cjm['emergency_caught_v1']}/{cjm['emergency_count']} в базовой линейной модели).",
        space_after=0.5,
    )
    p_body(
        f"2. Спроектирована событийная микросервисная архитектура и реализован шлюз Hospitality Hub с паттерном "
        f"Transactional Outbox (1С OData v3, Opera FIAS PI/PS) и детерминированным слоем Guardrails, подтвердивший "
        f"{gp['passed_cases']}/{gp['total_cases']} прохождения тестов валидации заказов и 0 дублей списаний.",
        space_after=0.5,
    )
    p_body(
        f"3. Выстроен полный нормативный комплаенс РФ (152-ФЗ, 323-ФЗ, 572-ФЗ, Приказ РКН № 140, ПП РФ № 1912, "
        f"402-ФЗ, ФСТЭК № 21) с санитизацией врачебной тайны, протоколом RoomSessionFlush и контуром "
        f"Zero-Biometric Edge CV (0 Б на диск, TTL < {int(cv['max_frame_lifetime_threshold_ms'])} мс).",
        space_after=0.5,
    )
    p_body(
        f"4. Построена честная финансовая модель по USALI 12th для 44 отелей Cosmos: CAPEX "
        f"{fmt_ru(s1['capex_mln'], 2)}–{fmt_ru(s3['capex_mln'], 2)} млн руб., трехлетний NPV "
        f"{fmt_ru(s1['npv_3y_mln'], 1)}–{fmt_ru(s3['npv_3y_mln'], 1)} млн руб., календарная окупаемость "
        f"{fmt_ru(s1['payback_calendar_months'], 1)}–{fmt_ru(s2['payback_calendar_months'], 1)} мес., экологический "
        f"эффект Smart HVAC на {fmt_ru(hvac['eligible_rooms'], 0)} пригодных номерах ({fmt_ru(hvac['total_savings_mln'], 2)} "
        f"млн руб./год, {fmt_ru(hvac['co2_total_tons'], 0)} т CO₂/год) и партнерский GMV "
        f"{fmt_ru(s3['partner_ecosystem_gmv_mln'], 1)} млн руб./год.",
        space_after=2.0,
    )

    # ==========================================================================
    # СПИСОК ИСПОЛЬЗОВАННЫХ ИСТОЧНИКОВ
    # ==========================================================================
    add_heading_1(
        "СПИСОК ИСПОЛЬЗОВАННЫХ ИСТОЧНИКОВ",
        bookmark_name="sources",
        bookmark_id=116,
        space_before=6,
        space_after=3,
    )

    # Примечание: в Приложении А ссылки также разрешаются до печати списка источников,
    # поэтому сначала формируем текст Приложения А, а затем выводим полный список источников 1..N.
    appendix_p1 = cites.resolve_text(
        f"1. Программный прототип Cosmos Hospitality Hub MVP реализован в виде воспроизводимого Python/FastAPI "
        f"приложения (модули cjm_engine.py, privacy.py, guardrails.py, pms_hub.py, edge_cv_queue.py, finance_model.py). "
        f"Прототип включает в себя: (а) движок CRI v2 + GFS; (б) шлюз Redaction Gateway и RoomSessionFlush; "
        f"(в) валидатор заказов Pydantic с блокировкой ценовых подмен и аллергенов; (г) Transactional Outbox "
        f"для 1С OData v3 и Opera FIAS PI/PS; (д) оперативную видеоаналитику очередей в RAM (/dev/shm). "
        f"Сводный снимок верифицированного прогона прототипа показан на Рисунке 5."
    )
    appendix_p2 = cites.resolve_text(
        "2. Методика планируемой полевой апробации: для Фазы 1 (Cosmos Smart Семеновская и Cosmos Collection "
        "Изумрудный Лес) разработана программа пилотного тестирования с оценкой чистого прироста RevPAR, GRI "
        "и времени отклика служб с помощью метода синтетического контроля (SCM [[cite:abadie]]) по сопоставимой "
        "контрольной группе отелей без внедренного ИИ-консьержа."
    )

    for src_line in cites.bibliography_entries():
        add_p(src_line, align=WD_ALIGN_PARAGRAPH.JUSTIFY, size=12.0, space_before=0.0, space_after=0.8, indent=12.5)

    # ==========================================================================
    # ПРИЛОЖЕНИЕ А
    # ==========================================================================
    add_heading_1(
        "ПРИЛОЖЕНИЕ А. Сведения об открытом MVP-прототипе и методике пилотной апробации",
        bookmark_name="appendix_a",
        bookmark_id=117,
        page_break_before=True,
        space_before=0,
        space_after=3,
    )
    add_p(appendix_p1, align=WD_ALIGN_PARAGRAPH.JUSTIFY, size=12.0, space_before=0.0, space_after=1.5, indent=12.5)
    add_figure_with_caption(
        FIGURES_DIR / "fig5_mvp_dashboard.png",
        5,
        "Снимок верифицированного прогона прототипа Cosmos Hospitality Hub MVP",
        width_mm=160.0,
    )
    add_p(appendix_p2, align=WD_ALIGN_PARAGRAPH.JUSTIFY, size=12.0, space_before=0.0, space_after=1.5, indent=12.5)
    p_repo = add_p(
        "3. Открытый код, тесты (125 проверок) и веб-презентация размещены на GitHub: ",
        align=WD_ALIGN_PARAGRAPH.JUSTIFY,
        size=12.0,
        space_before=0.0,
        space_after=0.0,
        indent=12.5,
    )
    add_external_hyperlink_to_paragraph(p_repo, GITHUB_REPO_URL, GITHUB_REPO_URL)
    r_mid = p_repo.add_run(" (релиз v1.0.0; веб-версия презентации: ")
    apply_run_formatting(r_mid, size=12.0, bold=False, color=RGBColor(0, 0, 0))
    add_external_hyperlink_to_paragraph(p_repo, GITHUB_PAGES_URL, GITHUB_PAGES_URL)
    r_end = p_repo.add_run(").")
    apply_run_formatting(r_end, size=12.0, bold=False, color=RGBColor(0, 0, 0))

    doc.save(str(output_docx))
    return output_docx


def extract_toc_pages_from_pdf(pdf_path: Path) -> dict[str, int]:
    """Определяет реальные номера страниц PDF (1-based) для каждого заголовка из TOC_SPEC."""
    reader = pypdf.PdfReader(str(pdf_path))
    norm_pages = [
        " ".join((page.extract_text() or "").split()).casefold().replace("\xad", "").replace("- ", "")
        for page in reader.pages
    ]

    found: dict[str, int] = {}
    search_start = 2  # Страница 1 — титул, страница 2 — СОДЕРЖАНИЕ.
    for title, anchor, _ in TOC_SPEC:
        needle = " ".join(title.split()).casefold()
        matched_page = None
        for idx in range(search_start, len(norm_pages)):
            if needle in norm_pages[idx]:
                matched_page = idx + 1
                search_start = idx
                break
        if matched_page is None:
            for idx in range(2, len(norm_pages)):
                if needle in norm_pages[idx]:
                    matched_page = idx + 1
                    break
        if matched_page is None:
            raise RuntimeError(f"Заголовок из СОДЕРЖАНИЕ не найден в PDF: {title!r}")
        found[anchor] = matched_page
    return found


def build_two_pass(export_pdf: bool = True) -> tuple[Path, Path | None, int | None]:
    """Выполняет 2-проходную сборку .docx и экспорт в .pdf через Microsoft Word с синхронизацией СОДЕРЖАНИЕ."""
    build_document(OUTPUT_DOCX, toc_pages=None)
    if not export_pdf:
        return OUTPUT_DOCX, None, None

    export_docx_to_pdf(OUTPUT_DOCX, OUTPUT_PDF)
    toc_pages_pass1 = extract_toc_pages_from_pdf(OUTPUT_PDF)

    build_document(OUTPUT_DOCX, toc_pages=toc_pages_pass1)
    export_docx_to_pdf(OUTPUT_DOCX, OUTPUT_PDF)
    toc_pages_pass2 = extract_toc_pages_from_pdf(OUTPUT_PDF)

    if toc_pages_pass2 != toc_pages_pass1:
        build_document(OUTPUT_DOCX, toc_pages=toc_pages_pass2)
        export_docx_to_pdf(OUTPUT_DOCX, OUTPUT_PDF)

    page_count = len(pypdf.PdfReader(str(OUTPUT_PDF)).pages)
    return OUTPUT_DOCX, OUTPUT_PDF, page_count


def main() -> int:
    parser = argparse.ArgumentParser(description="Сборка конкурсной работы .docx и экспорт .pdf")
    parser.add_argument("--no-pdf", action="store_true", help="Собрать только .docx без экспорта в PDF")
    args = parser.parse_args()

    docx_path, pdf_path, page_count = build_two_pass(export_pdf=not args.no_pdf)
    print(f"DOCX generated: {docx_path}")
    if pdf_path is not None:
        print(f"PDF exported:   {pdf_path} ({page_count} pages)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
