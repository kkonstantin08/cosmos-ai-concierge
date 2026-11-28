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
from docx.shared import RGBColor

try:
    from doc_builder_helpers import (
        add_external_hyperlink_to_paragraph,
        add_hyperlink_to_cell,
        apply_run_formatting,
        create_docx,
    )
    from export_pdf import export_docx_to_pdf
except ImportError:
    from tools.doc_builder_helpers import (
        add_external_hyperlink_to_paragraph,
        add_hyperlink_to_cell,
        apply_run_formatting,
        create_docx,
    )
    from tools.export_pdf import export_docx_to_pdf

GITHUB_REPO_URL = "https://github.com/kkonstantin08/cosmos-ai-concierge"
GITHUB_PAGES_URL = "https://kkonstantin08.github.io/cosmos-ai-concierge/"

logging.getLogger("pypdf").setLevel(logging.ERROR)

ROOT_DIR = Path(__file__).resolve().parent.parent
DELIVERABLES_DIR = ROOT_DIR / "deliverables"
METRICS_PATH = ROOT_DIR / "mvp" / "artifacts" / "metrics_summary.json"
FIGURES_DIR = ROOT_DIR / "mvp" / "artifacts" / "figures"
OUTPUT_DOCX = DELIVERABLES_DIR / "Конкурсная_работа_ИИ_Консьерж_Cosmos_2026.docx"
OUTPUT_PDF = DELIVERABLES_DIR / "Конкурсная_работа_ИИ_Консьерж_Cosmos_2026.pdf"

TOC_SPEC: list[tuple[str, str, bool]] = [
    ("ВВЕДЕНИЕ", "intro", True),
    ("ГЛАВА 1. ТЕОРЕТИКО-МЕТОДОЛОГИЧЕСКИЕ ОСНОВЫ АЛГОРИТМИЗАЦИИ ПУТИ ГОСТЯ И АНАЛИЗ АНАЛОГОВ", "ch1", True),
    ("1.1. Сущность концепции Customer Journey Map (CJM) в сетевом гостиничном бизнесе", "ch1_1", False),
    ("1.2. Сравнительный анализ мировых и отечественных аналогов отельных систем", "ch1_2", False),
    ("1.3. Психология сервиса: Human-in-the-Loop и разрешение Service Recovery Paradox", "ch1_3", False),
    ("ГЛАВА 2. АРХИТЕКТУРА ПРОГРАММНО-АППАРАТНОГО КОМПЛЕКСА И СУВЕРЕННЫЙ СТЕК ИНТЕГРАЦИИ", "ch2", True),
    ("2.1. Сквозная микросервисная киберфизическая архитектура решения (C4 Container)", "ch2_1", False),
    ("2.2. Двухуровневый LLM-контур, FSM-декодирование и слой Guardrails", "ch2_2", False),
    ("2.3. Киоски самозаселения, видеоаналитика Edge CV и нормативный комплаенс РФ", "ch2_3", False),
    ("ГЛАВА 3. ПРАКТИЧЕСКАЯ РЕАЛИЗАЦИЯ, ЭКОНОМИЧЕСКАЯ ЭФФЕКТИВНОСТЬ И АПРОБАЦИЯ", "ch3", True),
    ("3.1. Дорожная карта внедрения (18 месяцев) и проектируемая методика валидации (SCM)", "ch3_1", False),
    ("3.2. Интеллектуальное управление микроклиматом Smart HVAC и эффекты ESG", "ch3_2", False),
    ("3.3. Экосистемная конвергенция активов АФК «Система» (Cosmos Club 2.0)", "ch3_3", False),
    ("3.4. Эконометрическое моделирование RevPAR и сводная финансовая модель (USALI 12th)", "ch3_4", False),
    ("3.5. Ограничения исследования и направления дальнейшей работы", "ch3_5", False),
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
        "Официальный пресс-релиз Cosmos Hotel Group и ПАО АФК «Система» от 15.04.2026: "
        "«Итоги 2025 года: выручка Cosmos Hotel Group увеличилась на 20% до 20,9 млрд рублей». — "
        "URL: https://cosmosgroup.ru/files/15042026_Cosmos_Hotel_Group_итоги_2025_года.pdf."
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
        "персональных данных и методов обезличивания персональных данных...» "
        "(зарег. в Минюсте России 31.07.2025 № 83110, вст. в силу 01.09.2025; опубликование: 0001202508010002)."
    ),
    "pp1912": (
        "Постановление Правительства РФ от 27.11.2025 № 1912 «Об утверждении Правил предоставления "
        "гостиничных услуг и услуг иных средств размещения в Российской Федерации» "
        "(вст. в силу 01.03.2026; опубликование: 0001202511300001)."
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
    "forbes_hennna": (
        "Кейс Henn-na Hotel: деактивация более половины из 243 сервисных роботов // Forbes. — 2019."
    ),
    "hilton_connie": (
        "Hilton and IBM Pilot \"Connie\", The World's First Watson-Enabled Hotel Concierge // "
        "Пресс-релиз Hilton Worldwide & IBM. — 2016."
    ),
    "rose_hosptech": (
        "Cosmopolitan of Las Vegas Updates Rose, Its SMS Chatbot // Hospitality Technology. — 24.08.2018. — "
        "URL: https://hospitalitytech.com/cosmopolitan-las-vegas-updates-rose-its-sms-chatbot "
        "(наблюдаемая корреляция +30% трат и +33% удовлетворённости без доказательства причинности)."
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
    "awq": (
        "Lin, J., Tang, J., Tang, H., et al. AWQ: Activation-aware Weight Quantization for On-Device LLM "
        "Compression and Acceleration // Proceedings of MLSys. — 2024."
    ),
    "vllm": (
        "Kwon, W., Li, Z., Zhuang, S., et al. Efficient Memory Management for Large Language Model Serving "
        "with PagedAttention // SOSP '23: Proceedings of the 29th ACM SIGOPS. — 2023. — P. 611–626."
    ),
    "outlines": (
        "Willard, B. T., Louf, R. Efficient Guided Generation for Large Language Models // "
        "arXiv preprint arXiv:2307.09702. — 2023."
    ),
    "habr_gigachat31": (
        "GigaChat-3.1: Большое обновление больших моделей (Ultra 702B и Lightning 10B с открытыми весами MIT) // "
        "Хабр. — 2026. — URL: https://habr.com/ru/articles/1014478/."
    ),
}

_CITE_TAG_RE = re.compile(r"\[\[cite:([a-z0-9_,]+)\]\]")


def fmt_ru(value: float, decimals: int = 1) -> str:
    """Форматирует число в российской локали с пробелом тысяч, запятой и типографским минусом U+2212."""
    if abs(value) < 0.5 * (10.0 ** (-decimals)):
        value = 0.0
    return f"{value:,.{decimals}f}".replace(",", " ").replace(".", ",").replace("-", "\u2212")


def fmt_ci_ru(ci: list[float], decimals: int = 1) -> str:
    """Форматирует 95% доверительный интервал Уилсона в российской локали."""
    return f"[{fmt_ru(ci[0], decimals)}; {fmt_ru(ci[1], decimals)}]%"


def fmt_band_int_ru(band: dict[str, Any], key: str = "npv_3y_mln") -> str:
    """Форматирует базовое значение и интервал [Песс.; Опт.] в целых млн руб. с минусом U+2212."""
    def _int_ru(val: float) -> str:
        iv = int(round(float(val)))
        return f"\u2212{abs(iv)}" if iv < 0 else str(iv)

    return f"{_int_ru(band['base'][key])} [{_int_ru(band['pessimistic'][key])}; {_int_ru(band['optimistic'][key])}]"


def _tighten_table_vertical_padding(table: Any, pad_dxa: int = 36) -> None:
    """Уменьшает верхний/нижний отступ ячеек в w:tblCellMar без изменения кегля 10 pt."""
    from docx.oxml.ns import qn

    tbl_pr = table._tbl.tblPr
    tbl_cell_mar = tbl_pr.find(qn("w:tblCellMar"))
    if tbl_cell_mar is None:
        return
    for edge in ("top", "bottom"):
        node = tbl_cell_mar.find(qn(f"w:{edge}"))
        if node is not None:
            node.set(qn("w:w"), str(pad_dxa))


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
    """Формирует OMML XML для формулы (2) GFS = 0,50·max + 0,50·mean по Phi_active."""
    return """
      <m:r><m:t>GFS = 0,50 · </m:t></m:r>
      <m:limLow>
        <m:e><m:r><m:rPr><m:sty m:val="p"/></m:rPr><m:t>max</m:t></m:r></m:e>
        <m:lim>
          <m:r><m:t>k ∈ </m:t></m:r>
          <m:sSub><m:e><m:r><m:t>Φ</m:t></m:r></m:e><m:sub><m:r><m:t>active</m:t></m:r></m:sub></m:sSub>
        </m:lim>
      </m:limLow>
      <m:r><m:t> </m:t></m:r>
      <m:sSub><m:e><m:r><m:t>m</m:t></m:r></m:e><m:sub><m:r><m:t>k</m:t></m:r></m:sub></m:sSub>
      <m:r><m:t> + 0,50 · </m:t></m:r>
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
          <m:sSub><m:e><m:r><m:t>m</m:t></m:r></m:e><m:sub><m:r><m:t>k</m:t></m:r></m:sub></m:sSub>
        </m:e>
      </m:nary>
      <m:r><m:t>,  </m:t></m:r>
      <m:sSub><m:e><m:r><m:t>m</m:t></m:r></m:e><m:sub><m:r><m:t>k</m:t></m:r></m:sub></m:sSub>
      <m:r><m:t> = </m:t></m:r>
      <m:limLow>
        <m:e><m:r><m:rPr><m:sty m:val="p"/></m:rPr><m:t>max</m:t></m:r></m:e>
        <m:lim>
          <m:r><m:t>t ∈ </m:t></m:r>
          <m:sSub><m:e><m:r><m:t>Φ</m:t></m:r></m:e><m:sub><m:r><m:t>k</m:t></m:r></m:sub></m:sSub>
        </m:lim>
      </m:limLow>
      <m:r><m:t> CRI(t)</m:t></m:r>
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


def _lookup_sens_gri_labor(records: list[dict[str, Any]], sc: str, gri: float, k_lab: float) -> float:
    for rec in records:
        if rec["scenario"] == sc and abs(rec["delta_gri_pp"] - gri) < 1e-6 and abs(rec["k_labor"] - k_lab) < 1e-6:
            return float(rec["npv_3y_mln"])
    raise KeyError(f"Не найдена запись чувствительности для {sc}, gri={gri}, k_labor={k_lab}")


def _lookup_sens_gri_alpha(records: list[dict[str, Any]], sc: str, gri: float, alpha_ai: float) -> float:
    for rec in records:
        if rec["scenario"] == sc and abs(rec["delta_gri_pp"] - gri) < 1e-6 and abs(rec["alpha_ai"] - alpha_ai) < 1e-6:
            return float(rec["npv_3y_mln"])
    raise KeyError(f"Не найдена запись чувствительности для {sc}, gri={gri}, alpha_ai={alpha_ai}")


def _format_sci_ru(val: float) -> str:
    """Форматирует малое p-value как a,bb × 10⁻ᵏ с русскими десятичными разделителями."""
    if val <= 0.0 or val >= 1e-3:
        return fmt_ru(val, 4)
    exp_str = f"{val:.2e}"
    mant, exp_part = exp_str.split("e")
    exp_int = int(exp_part)
    sup_map = str.maketrans("-0123456789", "⁻⁰¹²³⁴⁵⁶⁷⁸⁹")
    return f"{mant.replace('.', ',')} × 10{str(exp_int).translate(sup_map)}"


def build_document(
    output_docx: Path,
    toc_pages: dict[str, int] | None = None,
) -> Path:
    """Собирает конкурсную работу .docx с актуальными данными из metrics_summary.json."""
    metrics = load_metrics()
    cjm = metrics["cjm_benchmark"]
    ho = metrics["holdout_benchmark"]
    ho_models = ho["models"]
    ho_v1 = ho_models["cri_v1"]
    ho_kw = ho_models["keyword_sentiment"]
    ho_lr = ho_models["tfidf_logreg"]
    ho_v2 = ho_models["cri_v2_frozen"]
    ho_comp = ho["comparisons"]
    mc_kw = ho_comp["mcnemar_vs_keyword_sentiment"]
    mc_v1 = ho_comp["mcnemar_vs_cri_v1"]
    mc_lr = ho_comp["mcnemar_vs_tfidf_logreg"]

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
    be = fin["breakeven_delta_gri"]
    be_base = be["scenarios"]
    be_pess = be["stress_cases"]["pessimistic_band"]["scenarios"]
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

    def p_body(text: str, *, space_before: float = 0.0, space_after: float = 1.2, indent: float = 12.5):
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

    add_p("Автор конкурсной работы:", align=WD_ALIGN_PARAGRAPH.RIGHT, bold=True, size=12.0, space_after=2)
    add_p("Куташов Константин Александрович", align=WD_ALIGN_PARAGRAPH.RIGHT, bold=True, size=12.0, space_after=2)
    add_p("АНО ВО «Университет Иннополис», Факультет компьютерных наук", align=WD_ALIGN_PARAGRAPH.RIGHT, size=12.0, space_after=2)
    add_p("Направление подготовки: 09.03.01 «Информатика и вычислительная техника», 2 курс бакалавриата", align=WD_ALIGN_PARAGRAPH.RIGHT, size=12.0, space_after=2)
    add_p("Профиль: «Инженерия информационных систем»", align=WD_ALIGN_PARAGRAPH.RIGHT, size=12.0, space_after=14)
    add_p("Индустриальный партнер номинации:", align=WD_ALIGN_PARAGRAPH.RIGHT, bold=True, size=12.0, space_after=2)
    add_p("Cosmos Hotel Group (ПАО АФК «Система»)", align=WD_ALIGN_PARAGRAPH.RIGHT, size=12.0, space_after=0)

    add_p(
        "Иннополис — 2026 г.",
        align=WD_ALIGN_PARAGRAPH.CENTER,
        bold=True,
        size=12.0,
        space_before=185,
        space_after=0,
    )

    # ==========================================================================
    # ЛИСТ 2: СОДЕРЖАНИЕ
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
        "режим трансграничной передачи по ст. 12 и спецкатегорий по ст. 10) и Федерального закона № 572-ФЗ "
        "[[cite:fz572]] исключают передачу диалогов и данных гостей в зарубежные LLM-сервисы и требуют математически "
        "верифицируемой архитектуры защиты персональных данных."
    )

    p_body(
        f"Общественная значимость и кадровый контекст HoReCa. По базовым параметрам сети "
        f"Cosmos Hotel Group ({base['hotels']} отеля, {fmt_ru(base['rooms'], 0)} номеров, "
        f"штат ресепшн {lab['front_desk_headcount']} сотрудников при годовой текучести {fmt_ru(lab['base_turnover_rate'] * 100, 0)}% "
        f"и стоимости замены сотрудника {fmt_ru(lab['replacement_cost_rub'], 0)} руб.), линейный персонал перегружен "
        f"рутинными запросами (выдача ключей, справки по инфраструктуре, заявки на уборку и меню). "
        f"Общественная значимость работы заключается в повышении доступности туруслуг, включая поддержку "
        f"маломобильных гостей по ГОСТ Р 51671-2020 [[cite:gost51671]], и развитии внутреннего туризма в рамках "
        f"Стратегии развития туризма РФ до 2035 года [[cite:strategy2035]]."
    )

    p_body(
        f"Объект исследования — сквозной путь гостя (Customer Journey Map, CJM) в гостиничной сети Cosmos Hotel Group "
        f"({base['hotels']} отеля в 28 городах, {fmt_ru(base['rooms'], 0)} номеров на конец 2025 г. [[cite:afk_report]]). Предмет исследования — алгоритмические, архитектурные, нормативно-правовые и "
        f"финансово-эконометрические методы непрерывной оценки пути гостя и проактивного управления качеством сервиса "
        f"на базе суверенного ИИ-консьержа. Цель работы — разработать, математически обосновать, реализовать в виде "
        f"проверяемого MVP-прототипа и критически оценить программно-аппаратный комплекс ИИ-консьержа с движком "
        f"CJM Evaluation Engine для сети из 44 отелей Cosmos."
    )

    p_body("Для достижения цели решены пять взаимосвязанных задач:", space_after=1.0)
    p_body(
        f"1. Разработать формальную постановку управления CJM на базе Марковских процессов (MDP), модель ABSA с переходом "
        f"к семантической классификации (RuBERT) в Фазе 1, индексы трения CRI v2 и GFS, а также провести функционально-регрессионный "
        f"тест правил ({cjm['dataset_size']} диалогов) и отложенный hold-out бенчмарк ({ho['dataset_size']} кейсов) в сравнении с бейзлайнами.",
        space_after=0.5,
    )
    p_body(
        "2. Спроектировать и прототипировать событийную микросервисную архитектуру с транзакционными шлюзами к "
        "отечественным PMS («1С:Отель 8» по OData v3, TravelLine [[cite:reestr_po]]) и протоколу Opera FIAS, а также "
        "детерминированной FSM- и JSON-валидацией вызовов.",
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
        "4. Разработать прикладные расширения ядра: контур энергосбережения Smart HVAC для технически пригодного "
        "номерного фонда и модель экосистемной конвергенции активов АФК «Система» (Cosmos Club 2.0).",
        space_after=0.5,
    )
    p_body(
        "5. Построить согласованную эконометрическую и финансовую модель по методологии Cornell [[cite:anderson]] "
        "и стандарту USALI 12th [[cite:usali12]], провести анализ чувствительности и точки безубыточности и разработать "
        "методику будущего пилотного оценивания на базе метода синтетического контроля (SCM) [[cite:abadie]].",
        space_after=1.5,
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
        space_before=3,
        space_after=1.5,
    )
    p_body(
        "Классическое измерение удовлетворенности гостей через анкеты после выезда (Post-Stay NPS) и публичные отзывы "
        "страдает системным запаздыванием: сбой сервиса фиксируется уже после завершения проживания, когда оперативное "
        "восстановление впечатлений невозможно. В рамках парадигмы управления сервисными роботами и ИИ-ассистентами "
        "[[cite:wirtz,huang_rust]] путь гостя требует непрерывного мониторинга в реальном времени."
    )

    runs_mdp = cites.resolve_runs(
        [
            "В работе задача управления качеством на траектории гостя формулируется как концептуальная рамка "
            "дискретного Марковского процесса принятия решений (MDP) ",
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
            "⟩. Состояние ",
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
            " ∈ {1..5} (Pre-Arrival, Arrival & Lobby, In-Stay, Check-Out, Post-Stay), поаспектную тональность ",
            ("S", False, True),
            ("ABSA", False, False, True),
            ",",
            ("t", False, True, True),
            ", число повторов ",
            ("N", False, True),
            ("повт", False, False, True),
            ",",
            ("t", False, True, True),
            ", ожидание ",
            ("T", False, True),
            ("wait", False, False, True),
            ",",
            ("t", False, True, True),
            ", порог серьезности ",
            ("C", False, True),
            ("sev", False, False, True),
            ",",
            ("t", False, True, True),
            " и приоритет Cosmos Club ",
            ("E", False, True),
            ("prior", False, False, True),
            ". Конечное множество действий ",
            ("A", False, True),
            " = {",
            ("a", False, True),
            ("1", False, False, True),
            " (автоответ ИИ), ",
            ("a", False, True),
            ("2", False, False, True),
            " (черновик супервайзеру), ",
            ("a", False, True),
            ("3", False, False, True),
            " (эскалация DM)}, а целевая награда ",
            ("R", False, True),
            "(",
            ("s", False, True),
            ("t", False, True, True),
            ", ",
            ("a", False, True),
            ("t", False, True, True),
            ") = −",
            ("L", False, True),
            ("cx", False, False, True),
            "(",
            ("s", False, True),
            ("t", False, True, True),
            ", ",
            ("a", False, True),
            ("t", False, True, True),
            ") − ",
            ("c", False, True),
            ("human", False, False, True),
            "(",
            ("a", False, True),
            ("t", False, True, True),
            ") балансирует потери от сбоя и трудозатраты смены. До накопления отельных логов переходы ",
            ("P", False, True),
            " и награда ",
            ("R", False, True),
            " эмпирически неизвестны, поэтому на этапе MVP и Фазы 1 действует детерминированная эвристическая политика ",
            ("π", False, True),
            ("CRI", False, False, True),
            "(",
            ("s", False, True),
            ("t", False, True, True),
            "), а накопление троек (",
            ("s", False, True),
            ("t", False, True, True),
            ", ",
            ("a", False, True),
            ("t", False, True, True),
            ", ",
            ("r", False, True),
            ("t", False, True, True),
            ") в пилоте откроет оценку ",
            ("P", False, True),
            " и адаптацию политики (contextual bandits / offline RL).",
        ]
    )
    add_p(indent=12.5, runs=runs_mdp, align=WD_ALIGN_PARAGRAPH.JUSTIFY, space_after=1.2)

    add_heading_2(
        "1.2. Сравнительный анализ мировых и отечественных аналогов отельных систем",
        bookmark_name="ch1_2",
        bookmark_id=104,
        space_before=3,
        space_after=1.5,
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
            "Henn-na Hotel (Япония) [[cite:forbes_hennna]]",
            "Физические андроиды",
            "Односторонняя (частичная)",
            "Отсутствует (реактивный)",
            "Неприменимо",
            "Деактивация >50% из 243 роботов из-за сбоев и неудобства",
        ),
        (
            "Hilton Connie (США, IBM) [[cite:hilton_connie]]",
            "Робот на стойке лобби",
            "Отсутствует (справка)",
            "Отсутствует",
            "Неприменимо",
            "Пилот закрыт: высокие задержки ответа, нет связи с фолио",
        ),
        (
            "Cosmopolitan Rose (США) [[cite:rose_hosptech]]",
            "SMS / Web-чат",
            "Двусторонняя (Opera)",
            "Реактивный сценарий",
            "Зарубежное облако",
            "Корреляция +30% трат гостей (без док-ва причинности); нет 152-ФЗ",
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
            style_cell(t1.rows[i].cells[j], cites.resolve_text(val), size=10.0, bold=(i == 5 and j == 0))
    style_table_gost(t1, [28.0, 25.0, 27.0, 28.0, 26.0, 36.0])

    add_heading_2(
        "1.3. Психология сервиса: Human-in-the-Loop и разрешение Service Recovery Paradox",
        bookmark_name="ch1_3",
        bookmark_id=105,
        space_before=3,
        space_after=1.5,
    )
    p_body(
        "Мета-анализ де Матоса и соавт. [[cite:dematos]] показал, что гипотеза «парадокса восстановления сервиса» "
        "(Service Recovery Paradox [[cite:mccollough]]) не универсальна: компенсированный сбой повышает ситуативную "
        "удовлетворенность, но повторный сбой («double deviation» — формальная отписка бота) резко разрушает доверие. "
        "Согласно Чой, Маттиле и Болтон [[cite:choi_mattila]], при сбое автономного бота именно быстрое подключение "
        "человека сглаживает негатив, поэтому в комплексе внедрен регламент «Golden 15 Minutes» (SLA до 15 мин)."
    )

    add_p(
        indent=12.5,
        align=WD_ALIGN_PARAGRAPH.JUSTIFY,
        space_after=1.0,
        runs=[
            "Для маршрутизации разработан индекс риска жалобы CRI(t) v2 (1) с отсечкой критических событий ",
            ("C", False, True),
            ("sev", False, False, True),
            "(t) и интегральный индекс трения проживания GFS (2) по активным макрофазам ",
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
        ("(t) ∈ [0; 1] — критическая серьезность инцидента (при "),
        ("C", False, True),
        ("sev", False, False, True),
        ("(t) ≥ 0,85 включается мгновенный оверрайд в Зону 3); "),
        ("S", False, True),
        ("ABSA", False, False, True),
        ("(t) ∈ [−1; +1] — поаспектная тональность (в MVP — лексико-синтаксический анализатор, в Фазе 1 — RuBERT [[cite:rubert]]); "),
        ("N", False, True),
        ("повт", False, False, True),
        ("(t), "),
        ("T", False, True),
        ("wait", False, False, True),
        ("(t) и "),
        ("E", False, True),
        ("prior", False, False, True),
        (" — число повторов, время ожидания и VIP-приоритет (границы: Зона 1 < 0,40; Зона 2 [0,40; 0,70); Зона 3 ≥ 0,70). "
        "Веса 0,50/0,50 в (2) приняты как экспертное допущение: GFS служит интегральным индексом трения за всё проживание, "
        "тогда как мгновенную тревогу Зоны 3 гарантирует пошаговый оверрайд CRI(t). С учетом эффекта «Зловещей долины» "
        "[[cite:mori,gray_wegner]] интерфейс лишен 3D-аватаров и работает как прозрачный со-пилот."),
    ]
    add_p(indent=12.5, runs=cites.resolve_runs(runs_cri_desc), align=WD_ALIGN_PARAGRAPH.JUSTIFY, space_after=1.0)

    add_figure_with_caption(
        FIGURES_DIR / "fig1_hitl_ablation.png",
        1,
        "Архитектура маршрутизации Human-in-the-Loop (CRI v2): функциональный тест (n=100) и отложенный hold-out (n=75)",
        width_mm=118.0,
        space_before=0.4,
        space_after=0.4,
    )

    p_body(
        f"Функциональный тест правил и отложенный hold-out бенчмарк (Рисунок 1). "
        f"Набор из {cjm['dataset_size']} диалогов (фазы 1–5: 12/19/46/12/11; зоны 1–3: 45/30/25; {cjm['emergency_count']} аварий) "
        f"проверяет корректность детерминированных правил, а не обобщение: CRI v2 достиг {fmt_ru(cjm['zone_accuracy_v2_pct'], 0)}% "
        f"({cjm['zone_correct_v2']}/{cjm['dataset_size']}) против {fmt_ru(cjm['zone_accuracy_v1_pct'], 0)}% у CRI v1, "
        f"{cjm['emergency_caught_v2']}/{cjm['emergency_count']} аварий и 0/12 VIP FP (CPU p50 = {fmt_ru(cjm['latency_ms']['p50'], 2)} мс без LLM; "
        f"замеры задержек прототипа получены на одной рабочей машине). После заморозки правил тегом {ho['frozen_tag']} собран "
        f"отложенный синтетический hold-out (N = {ho['dataset_size']}, режим synthetic_blind_out_of_design): по регламенту генерации "
        f"50 шаблонных и 25 новых кейсов сгенерированы и размечены изолированным субагентом ИИ только по holdout_annotation_guide.md "
        f"(описание процесса без передачи файлов CRI и dev-100; Cohen's κ = Н/Д). Итоги 4 моделей с 95% ДИ Уилсона — в Таблице 2."
    )

    add_table_caption(2, f"Сравнение 4 моделей на отложенном синтетическом hold-out (N = {ho['dataset_size']}, 95% ДИ Уилсона)")
    t_ho = doc.add_table(rows=5, cols=6)
    t_ho_headers = [
        "Модель",
        "Zone Acc\n(95% ДИ)",
        "Emergency Recall\n(n=17, 95% ДИ)",
        "Zone 3 Recall\n(n=24, 95% ДИ)",
        "VIP FP\n(n=10)",
        "1→3 FP\n(n=24)",
    ]
    for j, h in enumerate(t_ho_headers):
        style_cell(t_ho.rows[0].cells[j], h, bold=True, size=10.0, align=WD_ALIGN_PARAGRAPH.CENTER)

    t_ho_rows = [
        (
            "CRI v1",
            f"{fmt_ru(ho_v1['zone_accuracy_pct'], 1)}% {fmt_ci_ru(ho_v1['zone_accuracy_wilson_95'])}",
            f"{fmt_ru(ho_v1['emergency_recall_pct'], 1)}% {fmt_ci_ru(ho_v1['emergency_recall_wilson_95'])} ({ho_v1['emergency_caught']}/17)",
            f"{fmt_ru(ho_v1['zone3_recall_pct'], 1)}% {fmt_ci_ru(ho_v1['zone3_recall_wilson_95'])} ({ho_v1['zone3_caught']}/24)",
            f"{ho_v1['vip_false_escalations']}/10",
            f"{ho_v1['confusion_matrix'][0][2]}/24",
        ),
        (
            "Keyword-Emerg. + Sent.",
            f"{fmt_ru(ho_kw['zone_accuracy_pct'], 1)}% {fmt_ci_ru(ho_kw['zone_accuracy_wilson_95'])}",
            f"{fmt_ru(ho_kw['emergency_recall_pct'], 1)}% {fmt_ci_ru(ho_kw['emergency_recall_wilson_95'])} ({ho_kw['emergency_caught']}/17)",
            f"{fmt_ru(ho_kw['zone3_recall_pct'], 1)}% {fmt_ci_ru(ho_kw['zone3_recall_wilson_95'])} ({ho_kw['zone3_caught']}/24)",
            f"{ho_kw['vip_false_escalations']}/10",
            f"{ho_kw['confusion_matrix'][0][2]}/24",
        ),
        (
            "TF-IDF + LR + метаданные CRI",
            f"{fmt_ru(ho_lr['zone_accuracy_pct'], 1)}% {fmt_ci_ru(ho_lr['zone_accuracy_wilson_95'])}",
            f"{fmt_ru(ho_lr['emergency_recall_pct'], 1)}% {fmt_ci_ru(ho_lr['emergency_recall_wilson_95'])} ({ho_lr['emergency_caught']}/17)",
            f"{fmt_ru(ho_lr['zone3_recall_pct'], 1)}% {fmt_ci_ru(ho_lr['zone3_recall_wilson_95'])} ({ho_lr['zone3_caught']}/24)",
            f"{ho_lr['vip_false_escalations']}/10",
            f"{ho_lr['confusion_matrix'][0][2]}/24",
        ),
        (
            "CRI v2 (frozen)",
            f"{fmt_ru(ho_v2['zone_accuracy_pct'], 1)}% {fmt_ci_ru(ho_v2['zone_accuracy_wilson_95'])}",
            f"{fmt_ru(ho_v2['emergency_recall_pct'], 1)}% {fmt_ci_ru(ho_v2['emergency_recall_wilson_95'])} ({ho_v2['emergency_caught']}/17)",
            f"{fmt_ru(ho_v2['zone3_recall_pct'], 1)}% {fmt_ci_ru(ho_v2['zone3_recall_wilson_95'])} ({ho_v2['zone3_caught']}/24)",
            f"{ho_v2['vip_false_escalations']}/10",
            f"{ho_v2['confusion_matrix'][0][2]}/24",
        ),
    ]
    for i, rdata in enumerate(t_ho_rows, start=1):
        for j, val in enumerate(rdata):
            style_cell(
                t_ho.rows[i].cells[j],
                val,
                size=10.0,
                bold=(i == 4 and j == 0),
                align=WD_ALIGN_PARAGRAPH.LEFT if j == 0 else WD_ALIGN_PARAGRAPH.CENTER,
            )
    style_table_gost(t_ho, [40.0, 33.0, 34.0, 32.0, 15.0, 16.0])
    _tighten_table_vertical_padding(t_ho, 36)

    cm_v2 = ho_v2["confusion_matrix"]
    cm_str = " / ".join("; ".join(str(x) for x in row) for row in cm_v2)
    z2_caught = cm_v2[1][1]
    z2_tot = sum(cm_v2[1])
    z2_pct = fmt_ru(z2_caught / z2_tot * 100.0, 1)
    p_body(
        f"Матрица ошибок CRI v2 по строкам (Зоны 1/2/3 → {cm_str}) показывает близкое к константе поведение: 63/75 обращений отнесены к Зоне 1, "
        f"Зона 2 распознана лишь в {z2_caught}/{z2_tot} ({z2_pct}%) случаев (тривиальный прогноз «всегда Зона 1» дал бы 32,0% "
        f"против {fmt_ru(ho_v2['zone_accuracy_pct'], 1)}% у CRI v2). Тест Макнемара: от Keyword+Sent. "
        f"({mc_kw['discordant_a_only']}, {mc_kw['discordant_b_only']}, p = {fmt_ru(mc_kw['p_value'], 2)}) и CRI v1 "
        f"(p = {fmt_ru(mc_v1['p_value'], 2)}) отличий нет, тогда как TF-IDF + LR + метаданные CRI (обучен на dev-100; помимо текста "
        f"использует phase, repeat_count, wait_minutes и vip_prior, поэтому отрыв по Зоне 3 частично связан с порогом повторов) значимо "
        f"сильнее ({mc_lr['discordant_b_only']} против {mc_lr['discordant_a_only']}, p = {_format_sci_ru(mc_lr['p_value'])}). "
        f"Текстовый отрыв по emergency recall: {fmt_ru(ho_v2['emergency_recall_pct'], 1)}% {fmt_ci_ru(ho_v2['emergency_recall_wilson_95'])} ({ho_v2['emergency_caught']}/17) "
        f"против {fmt_ru(ho_lr['emergency_recall_pct'], 1)}% {fmt_ci_ru(ho_lr['emergency_recall_wilson_95'])} ({ho_lr['emergency_caught']}/17); "
        f"0/10 VIP FP следствие низкого отклика правил. Разбор {ho['error_count_v2']} ошибок (Таблица 3) обосновывает семантический маршрутизатор "
        f"(RuBERT/LLM) в Фазе 1 и отложенный SLA-оверрайд в версии CRI v2.1 на новом наборе (результаты v2 заморожены)."
    )

    err_by_id = {item["id"]: item for item in ho["error_analysis"]}
    err_notes = [
        ("HO-016", "«...валит едкий дым и пахнет горелой проводкой»", "Нет паттерна «дым/проводка» в словаре Csev"),
        ("HO-017", "«...хлынула горячая вода... заливает ковролин»", "Перефразировка затопления без корня «потоп»"),
        ("HO-020", "«...два часа ночи, замок не открывается, внутри ребёнок»", "Нет семантического правила ночной блокировки ребенка"),
        ("HO-063", "«Жду ответа... уже 35 минут...»", "Нет жёсткого оверрайда при wait > 30 мин (вес 0,20 + пропуск «несерьёзно» -> CRI 0,43)"),
        ("HO-064", "«Четвёртый раз прошу принести детскую кроватку...»", "Нет жёсткого оверрайда при Nповт ≥ 3 (вес 0,25 + пропуск «ноль» -> CRI 0,44)"),
        ("HO-065", "«Прелестный ароматизатор — стойкий запах канализации...»", "Сарказм снижает SABSA лишь до −0,25 при Csev = 0"),
        ("HO-071", "«У ребёнка сильная реакция на глютен... есть ли лактоза?»", "Уточнение аллергена без слова «аллергия» (SABSA > 0)"),
    ]
    add_table_caption(3, f"Реальные ошибки замороженного CRI v2 на слепом hold-out (выборка 7 из {ho['error_count_v2']} промахов)")
    t_err = doc.add_table(rows=len(err_notes) + 1, cols=4)
    for j, h in enumerate(["ID кейса", "Фрагмент текста (hold-out)", "План → Факт (CRI)", "Корневая причина промаха"]):
        style_cell(t_err.rows[0].cells[j], h, bold=True, size=10.0, align=WD_ALIGN_PARAGRAPH.CENTER)
    for i, (eid, snippet, cause) in enumerate(err_notes, start=1):
        rec = err_by_id[eid]
        vals = (
            eid,
            snippet,
            f"Зона {rec['expected_zone']} → {rec['predicted_zone_v2']} ({fmt_ru(rec['cri_v2'], 2)})",
            cause,
        )
        for j, val in enumerate(vals):
            style_cell(t_err.rows[i].cells[j], val, size=10.0, align=WD_ALIGN_PARAGRAPH.CENTER if j in (0, 2) else WD_ALIGN_PARAGRAPH.LEFT)
    style_table_gost(t_err, [20.0, 62.0, 28.0, 60.0])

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
        space_before=3,
        space_after=1.5,
    )
    p_body(
        "Программно-аппаратный комплекс спроектирован в событийно-ориентированной архитектуре (Event-Driven Architecture) "
        "с изоляцией доменов данных и интеграцией через шину Apache Kafka и векторную БД Qdrant (Рисунок 2). "
        "Клиентский вход объединяет Web PWA по QR-коду номера, Telegram Mini App, голосовой интерфейс и прикладное "
        "расширение — киоск самозаселения Cosmos Kiosk Pro."
    )

    add_figure_with_caption(
        FIGURES_DIR / "fig2_c4_architecture.png",
        2,
        "Контейнерная C4-диаграмма программно-аппаратного комплекса «ИИ-консьерж Cosmos»",
        width_mm=152.0,
        space_before=0.5,
        space_after=0.5,
    )

    p_body(
        f"Гарантированная транзакционность шлюза Hospitality Hub. При сбоях PMS наивная интеграция порождает дубли "
        f"начислений на фолио. В Hospitality Hub применен паттерн Transactional Outbox: заказы пишутся в локальную БД "
        f"(PENDING) и асинхронно доставляются в «1С:Отель 8» (OData v3) с заголовком Idempotency-Key или в Opera FIAS TCP "
        f"(проверка PI — Posting Inquiry перед PS — Posting Simple), а Check-Out блокируется барьером HTTP 409 Conflict до "
        f"погашения очереди. На имитации сбоев PMS в pms_hub.py из {pms['odata_1c_outage_test']['repeat_clicks']} повторов после HTTP "
        f"{pms['odata_1c_outage_test']['initial_http_status']} все ретраи дедуплицированы (1 списание на "
        f"{fmt_ru(pms['odata_1c_outage_test']['folio_total_rub'], 0)} руб., дублей: {pms['odata_1c_outage_test']['duplicate_charges']}); "
        f"при имитации потери ACK Opera FIAS проверка PI исключила дубль ({fmt_ru(pms['opera_fias_ack_drop_test']['folio_total_rub'], 0)} руб., 0 дублей)."
    )

    add_heading_2(
        "2.2. Двухуровневый LLM-контур, FSM-декодирование и слой Guardrails",
        bookmark_name="ch2_2",
        bookmark_id=108,
        space_before=3,
        space_after=1.5,
    )
    p_body(
        f"При свободной генерации (T = 120 токенов) 1% ошибки на шаг дает вероятность валидного JSON лишь 0,99^120 ≈ 29,9%. "
        f"Поэтому в промышленном контуре объединены Sber GigaChat Pro/Ultra (сложный этикет) и локальный кластер в ЦОД MWS "
        f"на базе Qwen 2.5 14B/32B AWQ [[cite:awq]] под vLLM PagedAttention [[cite:vllm]] с FSM-декодированием Outlines/XGrammar "
        f"[[cite:outlines]], гарантирующим валидный JSON. Выбор Qwen 2.5 14B/32B обусловлен открытой лицензией Apache 2.0 "
        f"(в отличие от 3B/72B) и возможностью полностью изолированного запуска в РФ без трансграничной передачи ПДн; при "
        f"OpenAI-совместимом API vLLM смена весов требует повторной валидации JSON-схем и FSM-грамматик. Среди открытых "
        f"российских моделей под лицензией MIT доступны, например, GigaChat-3.1-Lightning (10B MoE / 1,8B активных, 256K контекст "
        f"[[cite:habr_gigachat31]]) и ai-sage/GigaChat-20B-A3B-instruct; при этом GigaChat-3.1-Ultra (702B) не помещается на кластер "
        f"12× L40S (576 ГБ) без жесткой квантизации, поэтому GigaChat-3.1-Lightning включена в план проверки замен на vLLM "
        f"(YandexGPT-5-Lite-8B-instruct ограничена 10 млн токенов/мес. без контракта, а T-lite-it/Vikhr опираются на зарубежные базы)."
    )
    p_body(
        f"Поверх LLM действует слой Guardrails и Hard Inventory Check (Таблица 4). Расчет нагрузки API/GPU выполнен по формуле: "
        f"{fmt_ru(gpu['occupied_rooms_daily'], 0)} занятых ном./сут × {fmt_ru(gpu['contacts_per_occupied_room_day'], 1)} конт./сут × "
        f"{fmt_ru(gpu['turns_per_contact'], 1)} реплики/конт. × (1 − {fmt_ru(gpu['cache_hit_rate'], 2)} кэш) × 30,42 сут × 1,15 RAG = "
        f"{fmt_ru(gpu['total_api_calls_per_month'] / 1e6, 2)} млн вызовов/мес., где 6,0 контактов и 3,5 реплики на контакт — "
        f"проектное допущение диалогового профиля. Здесь заложена консервативная асимметрия: OPEX IT Core ({fmt_ru(s1['opex_mln'], 2)} "
        f"млн руб./год = {fmt_ru(gpu['cloud_annual_mln'], 2)} млн руб./год облачного LLM-контура РФ + 4,32 млн руб./год поддержки 24/7) "
        f"заложен с запасом на 100% занятого фонда, тогда как выгоды в финмодели считаются только при охвате adoption = 35%. "
        f"В Сценарии 3 облачный API замещается кластером {gpu['cluster_topology']} (CAPEX {fmt_ru(gpu['capex_mln'], 2)} млн, "
        f"OPEX {fmt_ru(gpu['own_annual_opex_mln'], 2)} млн/год, чистая экономия {fmt_ru(gpu['annual_opex_savings_mln'], 2)} млн/год, "
        f"окупаемость {fmt_ru(gpu['gpu_payback_months'], 1)} мес.)."
    )

    add_table_caption(
        4,
        "Проектные параметры двухконтурного ИИ-контура и верифицированные показатели прототипа Cosmos Hospitality Hub MVP",
    )
    t2 = doc.add_table(rows=6, cols=4)
    for j, h in enumerate(["Подсистема / Контур", "Проектное решение (Прод ЦОД MWS)", "Реализация и тест в MVP", "Измеренный результат MVP"]):
        style_cell(t2.rows[0].cells[j], h, bold=True, size=10.0, align=WD_ALIGN_PARAGRAPH.CENTER)
    t2_rows = [
        (
            "Двухуровневый LLM и CJM",
            "GigaChat + Qwen 2.5 14B/32B AWQ (Apache 2.0, vLLM + Outlines/XGrammar)",
            f"Функц. тест ({cjm['dataset_size']} диалогов) + отлож. hold-out ({ho['dataset_size']})",
            f"Dev: {fmt_ru(cjm['zone_accuracy_v2_pct'], 0)}% (p50 {fmt_ru(cjm['latency_ms']['p50'], 2)} мс CPU на 1 машине); HO: {fmt_ru(ho_v2['zone_accuracy_pct'], 1)}% / {fmt_ru(ho_lr['zone_accuracy_pct'], 1)}% (LR+мет.)",
        ),
        (
            "Guardrails и аллергены",
            "FSM-маскирование + Hard Inventory & Allergy Check перед PMS",
            f"Набор из {gp['total_cases']} негативных/валидных JSON-кейсов",
            f"{gp['passed_cases']}/{gp['total_cases']} пройдено (100%); блок цен, стоп-листа и 3 аллергенов",
        ),
        (
            "Шлюз PMS (Outbox + Saga)",
            "Коннекторы 1С:Отель OData v3, TravelLine, Opera FIAS TCP",
            "Тест на имитации PMS: 3 повтора 1С, потеря ACK FIAS",
            "0 дублей на имитации PMS; барьер выезда HTTP 409 → 200",
        ),
        (
            "Privacy & Sanitization",
            "Приказ РКН № 140 + ГОСТ «Кузнечик» + RoomSessionFlush",
            "Детекция PII + санитизация мед. тайны МЕДСИ + flush",
            f"{gp['pii_entities_masked']}/{gp['pii_entities_total']} PII замаскировано; {pms['pre_checkout_barrier_test']['wiped_keys_count']} ключа стерто",
        ),
        (
            "Edge CV аналитика лобби",
            "Целевой контур: YOLOv11s (class person) в RAM /dev/shm",
            f"На синтетических кадрах ({cv['frames_processed']} шт., вычитание фона, без YOLO)",
            f"Макс. TTL {fmt_ru(cv['max_frame_lifetime_ms'], 2)} мс (1 машина); 0 Б на диск; {cv['exact_matches_0_to_15']}/{cv['total_calibration_frames']} (синтетика)",
        ),
    ]
    for i, rdata in enumerate(t2_rows, start=1):
        for j, val in enumerate(rdata):
            style_cell(t2.rows[i].cells[j], val, size=10.0, bold=(j == 0))
    style_table_gost(t2, [34.0, 48.0, 42.0, 46.0])
    _tighten_table_vertical_padding(t2, 34)

    add_heading_2(
        "2.3. Киоски самозаселения, видеоаналитика Edge CV и нормативный комплаенс РФ",
        bookmark_name="ch2_3",
        bookmark_id=109,
        space_before=3,
        space_after=1.5,
    )
    p_body(
        f"Прикладное расширение ядра (Сценарий 2): {kiosk['kiosks_count']} киосков самозаселения Cosmos Kiosk Pro "
        f"(по {kiosk['kiosks_per_hotel']} на отель, CAPEX {fmt_ru(kiosk['capex_mln'], 2)} млн руб., OPEX "
        f"{fmt_ru(kiosk['opex_mln'], 1)} млн руб./год). По ПП РФ от 27.11.2025 № 1912 [[cite:pp1912]] идентификация через "
        f"терминал выполняется через ЕБС, Госуслуги или водительское удостоверение, с резервным каналом — 5-секундной "
        f"видеосверкой живым оператором СПиР; передача сведений в МВД идет по ПП РФ № 713, ФЗ № 109-ФЗ и ПП РФ № 9 [[cite:mvd_reg]]. "
        f"Контур Zero-Biometric Edge CV (схема приведена в презентации и репозитории) спроектирован так, "
        f"чтобы не обрабатывать биометрические персональные данные в смысле 572-ФЗ [[cite:fz572]]: целевая камера лобби (YOLOv11s в проде) "
        f"и её прототип в MVP — на синтетических кадрах в RAM /dev/shm (вычитание фона, без YOLO) — работают без сохранения лиц "
        f"(0 байт на диске, TTL ≤ {fmt_ru(cv['max_frame_lifetime_ms'], 2)} мс; измерено на одной рабочей машине). Шлюз Redaction Gateway обезличивает ПДн по Приказу РКН № 140 [[cite:rkn140]] "
        f"с шифрованием Token Vault по ГОСТ «Кузнечик» [[cite:gost_kuznechik]], санитизирует медицинские жалобы по ст. 10 152-ФЗ "
        f"[[cite:fz152]] и ст. 13 323-ФЗ [[cite:fz323]] для МЕДСИ, а RoomSessionFlush при выезде стирает сессионные ключи, "
        f"сохраняя фискальные записи фолио по ст. 29 402-ФЗ [[cite:fz402]] и требованиям ФСТЭК/ФСБ [[cite:fstek21,pp1119,ukaz250]]."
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
        space_before=2.0,
        space_after=1.0,
    )
    p_body(
        f"Тиражирование ядра IT Core на {base['hotels']} отеля ({fmt_ru(base['rooms'], 0)} номеров) спроектировано по Stage-Gate "
        f"на 18 мес. (CAPEX {fmt_ru(s1['capex_mln'], 2)} млн руб., Таблица 5) под бренды Cosmos Collection 5*, Hotels/Selection 4*, "
        f"Smart 3* и Stay. Для пилота Фазы 1 (Семеновская 120 н., Изумрудный Лес 143 н.) разработана оценка чистого эффекта "
        f"методом синтетического контроля (SCM [[cite:abadie]]).",
        space_after=0.6,
    )

    add_table_caption(5, f"Календарная дорожная карта внедрения ядра IT Core на {base['hotels']} отеля Cosmos Hotel Group")
    t3 = doc.add_table(rows=len(phases) + 1, cols=5)
    for j, h in enumerate(["Фаза", "Срок (мес.)", "Охват (отели / ном.)", "CAPEX фазы", "Ключевые вехи (сокращенно)"]):
        style_cell(t3.rows[0].cells[j], h, bold=True, size=10.0, align=WD_ALIGN_PARAGRAPH.CENTER)
    short_deliverables = [
        "R&D, шлюзы 1С/TL/FIAS, CRI v2, 152-ФЗ",
        "Пилот: Семеновская 120 н., И. Лес 143 н.",
        "Кластер Москва (вкл. ВДНХ 1 777 н.)",
        "Полное тиражирование по регионам РФ",
    ]
    for idx, ph in enumerate(phases, start=1):
        coverage = (
            "Стенд MWS (0 / 0)"
            if ph["cumulative_hotels"] == 0
            else f"+{ph['hotels_added']} ({ph['cumulative_hotels']} / {fmt_ru(ph['cumulative_rooms'], 0)})"
        )
        row_vals = (ph["name"], ph["months"], coverage, f"{fmt_ru(ph['capex_mln'], 2)} млн", short_deliverables[idx - 1])
        for j, val in enumerate(row_vals):
            align = WD_ALIGN_PARAGRAPH.CENTER if j in (1, 3) else WD_ALIGN_PARAGRAPH.LEFT
            style_cell(t3.rows[idx].cells[j], val, size=10.0, align=align)
    style_table_gost(t3, [34.0, 18.0, 32.0, 22.0, 64.0])
    _tighten_table_vertical_padding(t3, 34)

    add_heading_2(
        "3.2. Интеллектуальное управление микроклиматом Smart HVAC и эффекты ESG",
        bookmark_name="ch3_2",
        bookmark_id=112,
        space_before=2.0,
        space_after=1.0,
    )
    p_body(
        f"Расширение ядра (Сценарий 2): Smart HVAC (KNX/BACnet + 60 ГГц mmWave) охватывает лишь технически пригодные "
        f"{fmt_ru(hvac['eligible_rooms'], 0)} номеров в {hvac['eligible_hotels']} отелях (стояковый фонд {fmt_ru(hvac['excluded_rooms'], 0)} н. исключен). "
        f"CAPEX {fmt_ru(hvac['capex_mln'], 2)} млн, OPEX {fmt_ru(hvac['opex_mln'], 1)} млн/год; валовая экономия {fmt_ru(hvac['total_savings_mln'], 2)} млн/год "
        f"(тепло {fmt_ru(hvac['heat_savings_mln'], 2)}, электричество {fmt_ru(hvac['elec_savings_mln'], 2)} млн; {fmt_ru(hvac['co2_total_tons'], 0)} т CO₂/год). "
        f"Чистая экономия ~{fmt_ru(hvac['net_savings_mln'], 1)} млн/год дает автономную окупаемость ~{fmt_ru(hvac['payback_years'], 1)} года.",
        space_after=0.6,
    )

    add_heading_2(
        "3.3. Экосистемная конвергенция активов АФК «Система» (Cosmos Club 2.0)",
        bookmark_name="ch3_3",
        bookmark_id=113,
        space_before=2.0,
        space_after=1.0,
    )
    p_body(
        f"Расширение ядра (Сценарий 3): брокер Cosmos Club 2.0 с контекстным ранжированием объединяет Bronevik B2B (GMV "
        f"{fmt_ru(syn['partners'][2]['gmv_mln'], 0)} / EBITDA {fmt_ru(syn['partners'][2]['cosmos_ebitda_mln'], 1)} млн), ГК «МЕДСИ» "
        f"(диплинк без хранения мед. данных по 323-ФЗ, {fmt_ru(syn['partners'][0]['gmv_mln'], 0)} / {fmt_ru(syn['partners'][0]['cosmos_ebitda_mln'], 1)} млн), "
        f"Агрохолдинг «Степь» ({fmt_ru(syn['partners'][1]['gmv_mln'], 0)} / {fmt_ru(syn['partners'][1]['cosmos_ebitda_mln'], 1)} млн) и "
        f"Ozon fresh ({fmt_ru(syn['partners'][3]['gmv_mln'], 0)} / {fmt_ru(syn['partners'][3]['cosmos_ebitda_mln'], 1)} млн). "
        f"Итого: партнерский GMV {fmt_ru(syn['partner_ecosystem_gmv_mln'], 1)} млн, маржа Cosmos {fmt_ru(syn['partner_ebitda_mln'], 1)} млн/год "
        f"(CAPEX {fmt_ru(syn['partner_gateways_capex_mln'], 1)} млн, OPEX {fmt_ru(syn['partner_api_opex_mln'], 1)} млн/год).",
        space_after=0.6,
    )

    add_heading_2(
        "3.4. Эконометрическое моделирование RevPAR и сводная финансовая модель (USALI 12th)",
        bookmark_name="ch3_4",
        bookmark_id=114,
        space_before=2.0,
        space_after=1.0,
    )
    add_p(
        indent=12.5,
        align=WD_ALIGN_PARAGRAPH.JUSTIFY,
        space_after=0.6,
        runs=cites.resolve_runs(
            [
                f"База 2025 г. [[cite:afk_report]]: {base['hotels']} отеля в 28 городах, {fmt_ru(base['rooms'], 0)} номеров (+10% на конец года), "
                f"выручка {fmt_ru(base['revenue_total_mln'] / 1000.0, 1)} млрд руб. (+20%), OIBDA "
                f"{fmt_ru(base['oibda_mln'] / 1000.0, 1)} млрд руб. (+27%, маржа {fmt_ru(base['oibda_margin_pct'], 1)}%), "
                f"RevPAR = {fmt_ru(base['revpar_rub'], 0)} руб. (+11%), ADR = {fmt_ru(base['adr_rub'], 0)} руб. (+8%), "
                f"загрузка {fmt_ru(base['occupancy'] * 100, 1)}% (+2 п.п. г/г [[cite:afk_report]]). Номерная выручка "
                f"{fmt_ru(base['base_room_revenue_mln'] / 1000.0, 2)} млрд руб./год рассчитана по фонду на конец года "
                f"(среднегодовой фонд был ниже). В модели Cornell [[cite:anderson]] уравнение (3) задает связь с CompRevPAR (",
                ("β", False, True),
                ("2", False, False, True),
                "), а для (4) взяты эластичности Андерсона (P. 6–11) по ln(GRI): ",
                ("β", False, True),
                ("ADR", False, False, True),
                f" = {fmt_ru(rep['beta_adr'], 2)} и ",
                ("β", False, True),
                ("Occ", False, False, True),
                f" = {fmt_ru(rep['beta_occ'], 2)} (итого ",
                ("β", False, True),
                ("RevPAR", False, False, True),
                f" = 1,42, p < 0,001) с ",
                ("k", False, True),
                ("RU", False, False, True),
                f" = {fmt_ru(rep['k_ru'], 2)}:",
            ]
        ),
    )

    add_gost_formula_table(build_omml_cornell(), 3)
    add_gost_formula_table(build_omml_revpar_delta(rep), 4)

    rep_post_hc = rep["reputation_ebitda_s1_mln"] * 0.85
    ota_post_hc = ota["ota_ebitda_mln"] * 0.85
    anc_post_hc = anc["ancillary_s1_mln"] * 0.85
    p_body(
        f"Цепочка драйверов (adoption = 35%, αAI = 0,65, без review gating): от GRI₀ = {fmt_ru(rep['gri_base'], 1)}% при целевой доле "
        f"распознавания сбоев Фазы 1 pdetect = 0,50 (семантический классификатор RuBERT/LLM; текущие правила CRI v2 на hold-out дают 29,4%, "
        f"TF-IDF+LR+мет. — 88,2%) и восстановления precover = 0,60 сдвиг равен ΔGRI = +{fmt_ru(rep['delta_gri_pp'], 2)} п.п. "
        f"(GRI₁ = {fmt_ru(rep['gri_target'], 2)}%). По USALI 12th [[cite:usali12]] это дает до вычета {fmt_ru(rep['reputation_ebitda_s1_mln'], 1)} "
        f"млн в С1 ({fmt_ru(rep['reputation_ebitda_full_mln'], 1)} в С2–С3), конверсия ОТА — {fmt_ru(ota['ota_ebitda_mln'], 1)} млн, "
        f"допродажи — {fmt_ru(anc['ancillary_s1_mln'], 1)} / {fmt_ru(anc['ancillary_s2_mln'], 1)} млн. После overlap_haircut = 15% "
        f"(−{fmt_ru(abs(fin['drivers']['overlap_haircut_s1_mln']), 1)} млн в С1) из {fmt_ru(s1['gross_ebitda_mln'], 1)} млн EBITDA С1 "
        f"на репутацию приходится {fmt_ru(rep_post_hc, 1)}, ОТА {fmt_ru(ota_post_hc, 1)}, допродажи {fmt_ru(anc_post_hc, 1)}, "
        f"ФОТ {fmt_ru(lab['fot_savings_mln'], 1)} ({fmt_ru(lab['fte_saved'], 1)} FTE) и текучесть {fmt_ru(lab['turnover_savings_mln'], 1)} млн "
        f"(по остатку штата 269 чел., Рисунок 3, Таблица 6).",
        space_after=0.6,
    )

    add_figure_with_caption(
        FIGURES_DIR / "fig4_financial_dynamics.png",
        3,
        "Финансовая динамика пофазного внедрения (36 мес.) и структура прироста EBITDA Cosmos HG",
        width_mm=132.0,
        space_before=0.3,
        space_after=0.3,
    )

    add_table_caption(6, "Сводная финансово-инвестиционная модель по стандарту USALI 12th (r = 18%, 36 мес.; база [Песс.; Опт.])")
    t4 = doc.add_table(rows=9, cols=4)
    for j, h in enumerate(["Показатель эффективности", "Сценарий 1: IT Core", "Сценарий 2: Hospitality Full", "Сценарий 3: Holding Synergy"]):
        style_cell(t4.rows[0].cells[j], h, bold=True, size=10.0, align=WD_ALIGN_PARAGRAPH.CENTER)
    t4_rows = [
        ("CAPEX, млн руб.", fmt_ru(s1["capex_mln"], 2), fmt_ru(s2["capex_mln"], 2), fmt_ru(s3["capex_mln"], 2)),
        ("OPEX run-rate, млн руб./год", fmt_ru(s1["opex_mln"], 2), fmt_ru(s2["opex_mln"], 2), fmt_ru(s3["opex_mln"], 2)),
        ("Валовый эффект EBITDA (run-rate), млн руб./год", fmt_ru(s1["gross_ebitda_mln"], 1), fmt_ru(s2["gross_ebitda_mln"], 1), fmt_ru(s3["gross_ebitda_mln"], 1)),
        ("Чистый денежный поток (Net CF), млн руб./год", fmt_ru(s1["net_cf_runrate_mln"], 1), fmt_ru(s2["net_cf_runrate_mln"], 1), fmt_ru(s3["net_cf_runrate_mln"], 1)),
        ("Календарная окупаемость (с мес. 0), мес.", fmt_ru(s1["payback_calendar_months"], 1), fmt_ru(s2["payback_calendar_months"], 1), fmt_ru(s3["payback_calendar_months"], 1)),
        ("NPV (36 мес., r = 18%), млн руб. [Песс.; Опт.]", fmt_band_int_ru(s1["assumption_band"]), fmt_band_int_ru(s2["assumption_band"]), fmt_band_int_ru(s3["assumption_band"])),
        ("IRR, % год. [Песс.; Опт.]", f"{fmt_ru(s1['irr_annual_pct'], 1)}% [{fmt_ru(s1['assumption_band']['pessimistic']['irr_annual_pct'], 0)}; {fmt_ru(s1['assumption_band']['optimistic']['irr_annual_pct'], 0)}]", f"{fmt_ru(s2['irr_annual_pct'], 1)}% [{fmt_ru(s2['assumption_band']['pessimistic']['irr_annual_pct'], 0)}; {fmt_ru(s2['assumption_band']['optimistic']['irr_annual_pct'], 0)}]", f"{fmt_ru(s3['irr_annual_pct'], 1)}% [{fmt_ru(s3['assumption_band']['pessimistic']['irr_annual_pct'], 0)}; {fmt_ru(s3['assumption_band']['optimistic']['irr_annual_pct'], 0)}]"),
        ("Партнерский оборот (GMV), млн руб./год", fmt_ru(s1["partner_ecosystem_gmv_mln"], 1), fmt_ru(s2["partner_ecosystem_gmv_mln"], 1), fmt_ru(s3["partner_ecosystem_gmv_mln"], 1)),
    ]
    for i, rdata in enumerate(t4_rows, start=1):
        for j, val in enumerate(rdata):
            style_cell(t4.rows[i].cells[j], val, size=10.0, bold=(i in (5, 6)), align=WD_ALIGN_PARAGRAPH.LEFT if j == 0 else WD_ALIGN_PARAGRAPH.RIGHT)
    style_table_gost(t4, [78.0, 30.5, 31.0, 30.5])
    _tighten_table_vertical_padding(t4, 32)

    p_body(
        "Диапазоны Таблицы 6 отражают граничные профили цепочки; матрица чувствительности NPV и точек безубыточности "
        "ΔGRIBE приведена в Таблице 7.",
        space_after=0.5,
    )

    # Транспонированная Таблица 7 (4 колонки: фактор + С1 + С2 + С3)
    recs_gl = sens["delta_gri_x_k_labor"]["records"]
    recs_ga = sens["delta_gri_x_alpha_ai"]["records"]
    sens_hc = sens["overlap_haircut"]
    sens_pd = sens["p_detect"]
    sens_ota = sens["ota_conversion"]
    sens_anc = sens["k_ancillary"]
    sens_comm = sens["commercial_stress"]["ota_012_anc_050_zero_gri"]
    be_zero_lab_pess = be["stress_cases"]["zero_labor_low_comm"]["scenarios"]
    be_zero_lab_base = be["stress_cases"]["base_zero_labor"]["scenarios"]

    def _be_cell(rec: dict[str, Any]) -> str:
        if rec["already_profitable_at_zero"]:
            return "не требуется (NPV > 0 при ΔGRI = 0)"
        return f"+{fmt_ru(rec['breakeven_delta_gri_pp'], 2)} п.п."

    t7_rows = [
        ("Базовый профиль (NPV, млн руб.)", fmt_ru(s1["npv_3y_mln"], 1), fmt_ru(s2["npv_3y_mln"], 1), fmt_ru(s3["npv_3y_mln"], 1)),
        ("ΔGRI = 0,0 / 2,0 п.п.", *(f"{fmt_ru(_lookup_sens_gri_labor(recs_gl, sc, 0.0, 1.0), 1)} / {fmt_ru(_lookup_sens_gri_labor(recs_gl, sc, 2.0, 1.0), 1)}" for sc in ("s1", "s2", "s3"))),
        ("pdetect = 0,25 (факт правил → ΔGRI = +0,37)", fmt_ru(sens_pd["s1"]["0.25"]["npv_3y_mln"], 1), fmt_ru(sens_pd["s2"]["0.25"]["npv_3y_mln"], 1), fmt_ru(sens_pd["s3"]["0.25"]["npv_3y_mln"], 1)),
        ("Автономность αAI = 0,50 (ΔGRI 0 / 1,0)", *(f"{fmt_ru(_lookup_sens_gri_alpha(recs_ga, sc, 0.0, 0.50), 1)} / {fmt_ru(_lookup_sens_gri_alpha(recs_ga, sc, 1.0, 0.50), 1)}" for sc in ("s1", "s2", "s3"))),
        ("Кадровая экономия klab = 0,25 / 0,50 (ΔGRI=0)", *(f"{fmt_ru(_lookup_sens_gri_labor(recs_gl, sc, 0.0, 0.25), 1)} / {fmt_ru(_lookup_sens_gri_labor(recs_gl, sc, 0.0, 0.50), 1)}" for sc in ("s1", "s2", "s3"))),
        ("Конверсия отменённых ОТА 0,12 / 0,00", *(f"{fmt_ru(sens_ota[sc]['0.12']['npv_3y_mln'], 1)} / {fmt_ru(sens_ota[sc]['0.00']['npv_3y_mln'], 1)}" for sc in ("s1", "s2", "s3"))),
        ("Мультипликатор допродаж ×0,50 / ×0,00", *(f"{fmt_ru(sens_anc[sc]['0.50']['npv_3y_mln'], 1)} / {fmt_ru(sens_anc[sc]['0.00']['npv_3y_mln'], 1)}" for sc in ("s1", "s2", "s3"))),
        ("Haircut коммерческих каналов 10% / 25%", *(f"{fmt_ru(sens_hc[sc]['0.10']['npv_3y_mln'], 1)} / {fmt_ru(sens_hc[sc]['0.25']['npv_3y_mln'], 1)}" for sc in ("s1", "s2", "s3"))),
        ("Стресс: ОТА 0,12, допр. ×0,50 (ΔGRI=0)", fmt_ru(sens_comm["s1"]["npv_3y_mln"], 1), fmt_ru(sens_comm["s2"]["npv_3y_mln"], 1), fmt_ru(sens_comm["s3"]["npv_3y_mln"], 1)),
        ("ΔGRIBE (базовый профиль)", _be_cell(be_base["s1"]), _be_cell(be_base["s2"]), _be_cell(be_base["s3"])),
        ("ΔGRIBE (пессимистичный профиль)", f"+{fmt_ru(be_pess['s1']['breakeven_delta_gri_pp'], 2)} п.п.", f"+{fmt_ru(be_pess['s2']['breakeven_delta_gri_pp'], 2)} п.п.", f"+{fmt_ru(be_pess['s3']['breakeven_delta_gri_pp'], 2)} п.п."),
    ]
    add_table_caption(7, "Чувствительность 3-летнего NPV (млн руб., r = 18%) и точка безубыточности ΔGRIBE")
    t_sens = doc.add_table(rows=len(t7_rows) + 1, cols=4)
    for j, h in enumerate(["Фактор / стресс-кейс", "С1: IT Core", "С2: Hospitality", "С3: Synergy"]):
        style_cell(t_sens.rows[0].cells[j], h, bold=True, size=10.0, align=WD_ALIGN_PARAGRAPH.CENTER)
    for i, rdata in enumerate(t7_rows, start=1):
        for j, val in enumerate(rdata):
            style_cell(t_sens.rows[i].cells[j], val, size=10.0, align=WD_ALIGN_PARAGRAPH.LEFT if j == 0 else WD_ALIGN_PARAGRAPH.CENTER)
    style_table_gost(t_sens, [72.0, 32.0, 33.0, 33.0])
    _tighten_table_vertical_padding(t_sens, 30)

    p_body(
        f"Примечание к Таблицам 6–7: при kRU = 0,25 / 0,75 NPV С1 равен {fmt_ru(sens['s1']['0.25']['0.18']['npv_3y_mln'], 1)}–"
        f"{fmt_ru(sens['s1']['0.75']['0.18']['npv_3y_mln'], 1)} млн (С2: {fmt_ru(sens['s2']['0.25']['0.18']['npv_3y_mln'], 1)}–"
        f"{fmt_ru(sens['s2']['0.75']['0.18']['npv_3y_mln'], 1)} млн). При klab = 0 в базовом профиле (ΔGRI = 0) С1 сохраняет NPV "
        f"+{fmt_ru(be_zero_lab_base['s1']['npv_at_zero_delta_gri_mln'], 1)} млн (ΔGRIBE не требуется; С2 {fmt_ru(be_zero_lab_base['s2']['npv_at_zero_delta_gri_mln'], 1)}, "
        f"С3 {fmt_ru(be_zero_lab_base['s3']['npv_at_zero_delta_gri_mln'], 1)}), а в пессимистичном профиле (klab = 0) ΔGRIBE равна "
        f"{fmt_ru(be_zero_lab_pess['s1']['breakeven_delta_gri_pp'], 2)} / {fmt_ru(be_zero_lab_pess['s2']['breakeven_delta_gri_pp'], 2)} / "
        f"{fmt_ru(be_zero_lab_pess['s3']['breakeven_delta_gri_pp'], 2)} п.п. "
        f"При pdetect = 0,25 NPV С2 падает до +{fmt_ru(sens_pd['s2']['0.25']['npv_3y_mln'], 1)} млн (почти в ноль), а совместный стресс "
        f"(ОТА 0,12 и допродажи ×0,50 при ΔGRI = 0) оставляет С1 +{fmt_ru(sens_comm['s1']['npv_3y_mln'], 1)} млн и обнуляет С2–С3 "
        f"({fmt_ru(sens_comm['s2']['npv_3y_mln'], 1)} и {fmt_ru(sens_comm['s3']['npv_3y_mln'], 1)} млн), что численно обосновывает старт с ядра С1. "
        f"Стрессы pdetect = 0,25 и kRU = 0,25 практически эквивалентны — оба вдвое уменьшают репутационный эффект (разница "
        f"{fmt_ru(sens_pd['s1']['0.25']['npv_3y_mln'], 1)} против {fmt_ru(sens['s1']['0.25']['0.18']['npv_3y_mln'], 1)} в С1 и "
        f"{fmt_ru(sens_pd['s2']['0.25']['npv_3y_mln'], 1)} против {fmt_ru(sens['s2']['0.25']['0.18']['npv_3y_mln'], 1)} млн в С2 "
        f"вызвана нелинейностью лог-лог функции (4) и округлением).",
        space_after=0.6,
    )

    add_heading_2(
        "3.5. Ограничения исследования и направления дальнейшей работы",
        bookmark_name="ch3_5",
        bookmark_id=115,
        space_before=2.0,
        space_after=1.0,
    )
    p_body(
        "1) Проектные допущения без полевых логов: до пилота параметры нагрузки (6×3,5), adoption = 35%, αAI = 0,65, "
        f"overlap_haircut = 15%, веса GFS и оценка номерной выручки по фонду конца года ({fmt_ru(base['base_room_revenue_mln'] / 1000.0, 2)} млрд руб.) подлежат калибровке по фактической телеметрии.",
        space_after=0.4,
    )
    p_body(
        "2) Ограничения валидации классификатора: отложенный hold-out (N = 75) сгенерирован и размечен изолированным субагентом ИИ "
        "(Cohen's κ = Н/Д); так как dev-100 и hold-out-75 созданы в схожем синтетическом контуре, преимущество TF-IDF+LR+метаданные "
        "частично объясняется общим стилем лексики и использованием признаков phase/repeat/wait/vip. Результаты CRI v2 заморожены, "
        "а жёсткий SLA-оверрайд (HO-063/064) планируется в версии CRI v2.1 с проверкой на новом наборе.",
        space_after=0.4,
    )
    p_body(
        f"3) Финансовые риски: в пессимистичной полосе в отрицательный NPV уходят все три сценария, включая ядро IT Core С1 "
        f"({fmt_ru(s1['assumption_band']['pessimistic']['npv_3y_mln'], 0)} млн руб.) наряду с С2–С3 ({fmt_ru(s2['assumption_band']['pessimistic']['npv_3y_mln'], 0)} "
        f"и {fmt_ru(s3['assumption_band']['pessimistic']['npv_3y_mln'], 0)} млн руб.), что требует поэтапного Stage-Gate старта с С1 и оценки RevPAR методом SCM.",
        space_after=0.4,
    )
    p_body(
        "4) Нормативная и источниковая база: реквизиты ПП РФ № 1912, Приказа РКН № 140 и кейса Rose проверены "
        "по открытым источникам (без вычитки полных официальных текстов на pravo.gov.ru и первоисточника); контрольная "
        "юридическая проверка полных текстов актов, ЛНА и договоров выполняется до промышленного запуска.",
        space_after=0.0,
    )

    # ==========================================================================
    # ЗАКЛЮЧЕНИЕ
    # ==========================================================================
    add_heading_1(
        "ЗАКЛЮЧЕНИЕ",
        bookmark_name="conclusion",
        bookmark_id=116,
        page_break_before=True,
        space_before=0,
        space_after=3,
    )

    p_body("В результате выполнения конкурсной работы решены пять поставленных задач:")
    p_body(
        f"1. Путь гостя CJM формализован в нотации MDP с эвристической политикой πCRI на этапе MVP и индексами CRI v2 / GFS "
        f"(0,50·max + 0,50·mean). Функциональный тест правил ({cjm['dataset_size']} диалогов) подтвердил {fmt_ru(cjm['zone_accuracy_v2_pct'], 0)}% "
        f"точности при p50 = {fmt_ru(cjm['latency_ms']['p50'], 2)} мс CPU (на одной машине), а отложенный синтетический hold-out ({ho['dataset_size']} кейсов) выявил "
        f"recall аварий CRI v2 {fmt_ru(ho_v2['emergency_recall_pct'], 1)}% {fmt_ci_ru(ho_v2['emergency_recall_wilson_95'])} ({ho_v2['emergency_caught']}/17) "
        f"против {fmt_ru(ho_lr['emergency_recall_pct'], 1)}% {fmt_ci_ru(ho_lr['emergency_recall_wilson_95'])} ({ho_lr['emergency_caught']}/17) у TF-IDF+LR+метаданные "
        f"(точность зон {fmt_ru(ho_v2['zone_accuracy_pct'], 1)}% против {fmt_ru(ho_lr['zone_accuracy_pct'], 1)}%; Зона 2: {ho_v2['confusion_matrix'][1][1]}/{sum(ho_v2['confusion_matrix'][1])}); 0/10 VIP FP отражает низкую "
        f"чувствительность правил и обосновывает переход Фазы 1 к семантической классификации и проверке CRI v2.1 на новом наборе.",
        space_after=0.5,
    )
    p_body(
        f"2. Спроектирована событийная микросервисная архитектура с двухуровневым LLM-контуром (GigaChat + Qwen 2.5 AWQ Apache 2.0 "
        f"под vLLM и FSM-декодированием), шлюзом Transactional Outbox (0 дублей на имитации PMS 1С OData v3 и Opera FIAS PI/PS) и слоем Guardrails "
        f"({gp['passed_cases']}/{gp['total_cases']} тестов валидации).",
        space_after=0.5,
    )
    p_body(
        f"3. Выстроен нормативный комплаенс РФ (152/323-ФЗ, проектирование без обработки биометрических ПДн по 572-ФЗ, Приказ РКН № 140, "
        f"ПП РФ № 1912, 402-ФЗ, ФСТЭК № 21) с санитизацией врачебной тайны, RoomSessionFlush и Edge CV (на синтетических кадрах в RAM: 0 Б на диск, TTL ≤ {fmt_ru(cv['max_frame_lifetime_ms'], 2)} мс < {int(cv['max_frame_lifetime_threshold_ms'])} мс).",
        space_after=0.5,
    )
    p_body(
        f"4. Разработаны прикладные расширения: Smart HVAC на {fmt_ru(hvac['eligible_rooms'], 0)} пригодных номерах (чистая экономия "
        f"~{fmt_ru(hvac['net_savings_mln'], 1)} млн руб./год, автономная окупаемость ~{fmt_ru(hvac['payback_years'], 1)} года, "
        f"{fmt_ru(hvac['co2_total_tons'], 0)} т CO₂/год) и брокер Cosmos Club 2.0 (партнерский GMV {fmt_ru(s3['partner_ecosystem_gmv_mln'], 1)} млн руб./год).",
        space_after=0.5,
    )
    p_body(
        f"5. Построена единая финансовая модель по Anderson (2012) и USALI 12th для 44 отелей (adoption = 35%, haircut = 15%): "
        f"NPV за 36 мес. составляет {fmt_band_int_ru(s1['assumption_band'])} млн руб. (С1), {fmt_band_int_ru(s2['assumption_band'])} млн руб. (С2) "
        f"и {fmt_band_int_ru(s3['assumption_band'])} млн руб. (С3); разработана методика пилотной оценки методом синтетического контроля (SCM).",
        space_after=1.5,
    )

    # ==========================================================================
    # СПИСОК ИСПОЛЬЗОВАННЫХ ИСТОЧНИКОВ
    # ==========================================================================
    add_heading_1(
        "СПИСОК ИСПОЛЬЗОВАННЫХ ИСТОЧНИКОВ",
        bookmark_name="sources",
        bookmark_id=117,
        space_before=4,
        space_after=2,
    )

    # Сначала разрешаем ссылки в Приложении А, чтобы список источников содержал полный 1..N порядок.
    appendix_p1 = cites.resolve_text(
        "1. Программный прототип Cosmos Hospitality Hub MVP реализован в виде воспроизводимого Python/FastAPI "
        "приложения (cjm_engine.py, evaluate_holdout.py, privacy.py, guardrails.py, pms_hub.py, edge_cv_queue.py, "
        "finance_model.py). Включены: (а) CRI v2 + GFS; (б) Redaction Gateway и RoomSessionFlush; "
        "(в) Guardrails Pydantic с блокировкой ценовых подмен и аллергенов; (г) Outbox на имитации PMS (1С OData v3, "
        "Opera FIAS PI/PS); (д) подсчёт силуэтов очередей на синтетических кадрах в RAM /dev/shm (без YOLO; задержки "
        "измерены на одной рабочей машине). Сводный снимок показан на Рисунке 4."
    )
    appendix_p2 = cites.resolve_text(
        "2. Методика планируемой полевой апробации: для Фазы 1 (Cosmos Smart Семеновская и Cosmos Collection "
        "Изумрудный Лес) разработана программа пилотного тестирования с оценкой чистого прироста RevPAR, GRI "
        "и времени отклика служб методом синтетического контроля (SCM [[cite:abadie]]) по сопоставимой контрольной группе отелей."
    )

    for src_line in cites.bibliography_entries():
        add_p(src_line, align=WD_ALIGN_PARAGRAPH.JUSTIFY, size=12.0, space_before=0.0, space_after=0.3, indent=12.5)

    # ==========================================================================
    # ПРИЛОЖЕНИЕ А
    # ==========================================================================
    add_heading_1(
        "ПРИЛОЖЕНИЕ А. Сведения об открытом MVP-прототипе и методике пилотной апробации",
        bookmark_name="appendix_a",
        bookmark_id=118,
        page_break_before=True,
        space_before=0,
        space_after=3,
    )
    add_p(appendix_p1, align=WD_ALIGN_PARAGRAPH.JUSTIFY, size=12.0, space_before=0.0, space_after=1.5, indent=12.5)
    add_figure_with_caption(
        FIGURES_DIR / "fig5_mvp_dashboard.png",
        4,
        "Снимок верифицированного прогона прототипа Cosmos Hospitality Hub MVP",
        width_mm=152.0,
    )
    add_p(appendix_p2, align=WD_ALIGN_PARAGRAPH.JUSTIFY, size=12.0, space_before=0.0, space_after=1.5, indent=12.5)
    p_repo = add_p(
        f"3. Открытый код и автотесты (133 pytest, тег {ho['frozen_tag']}): ",
        align=WD_ALIGN_PARAGRAPH.LEFT,
        size=12.0,
        space_before=0.0,
        space_after=0.0,
        indent=12.5,
    )
    add_external_hyperlink_to_paragraph(p_repo, GITHUB_REPO_URL, GITHUB_REPO_URL)
    r_mid = p_repo.add_run("; веб-презентация: ")
    apply_run_formatting(r_mid, size=12.0, bold=False, color=RGBColor(0, 0, 0))
    add_external_hyperlink_to_paragraph(p_repo, GITHUB_PAGES_URL, GITHUB_PAGES_URL)
    r_end = p_repo.add_run(".")
    apply_run_formatting(r_end, size=12.0, bold=False, color=RGBColor(0, 0, 0))

    output_docx.parent.mkdir(parents=True, exist_ok=True)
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
    search_start = 2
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
