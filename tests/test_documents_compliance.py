"""Тесты соответствия конкурсной работы (.docx и .pdf) требованиям Приложения № 2, ГОСТ 7.32-2017 и metrics_summary.json."""

from __future__ import annotations

import hashlib
import html as html_lib
import json
import logging
import re
import subprocess
import sys
import zipfile
from pathlib import Path
from typing import Any
import xml.etree.ElementTree as ET

import pypdf
import pytest

logging.getLogger("pypdf").setLevel(logging.ERROR)

ROOT_DIR = Path(__file__).resolve().parent.parent
DELIVERABLES_DIR = ROOT_DIR / "deliverables"
TOOLS_DIR = ROOT_DIR / "tools"
DOCX_PATH = DELIVERABLES_DIR / "Конкурсная_работа_ИИ_Консьерж_Cosmos_2026.docx"
PDF_PATH = DELIVERABLES_DIR / "Конкурсная_работа_ИИ_Консьерж_Cosmos_2026.pdf"
PPTX_PATH = DELIVERABLES_DIR / "Презентация_ИИ_Консьерж_Cosmos_2026.pptx"
HTML_PATH = ROOT_DIR / "presentation.html"
METRICS_PATH = ROOT_DIR / "mvp" / "artifacts" / "metrics_summary.json"
FIGURES_DIR = ROOT_DIR / "mvp" / "artifacts" / "figures"

W_NS = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
M_NS = "http://schemas.openxmlformats.org/officeDocument/2006/math"
A_NS = "http://schemas.openxmlformats.org/drawingml/2006/main"
P_NS = "http://schemas.openxmlformats.org/presentationml/2006/main"
R_NS = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
PKG_REL_NS = "http://schemas.openxmlformats.org/package/2006/relationships"

EXPECTED_FIGURES: tuple[tuple[int, str, str], ...] = (
    (
        1,
        "fig1_hitl_ablation.png",
        "Рисунок 1 — Архитектура маршрутизации Human-in-the-Loop (CRI v2): функциональный тест (n=100) и отложенный hold-out (n=75)",
    ),
    (
        2,
        "fig2_c4_architecture.png",
        "Рисунок 2 — Контейнерная C4-диаграмма программно-аппаратного комплекса «ИИ-консьерж Cosmos»",
    ),
    (
        0,
        "fig3_zero_biometric_cv.png",
        "Доп. схема (репозиторий) — Контур небиометрической видеоаналитики Zero-Biometric Edge CV и разграничение контуров по ПП РФ № 1912",
    ),
    (
        3,
        "fig4_financial_dynamics.png",
        "Рисунок 3 — Финансовая динамика пофазного внедрения (36 мес.) и структура прироста EBITDA Cosmos HG",
    ),
    (
        4,
        "fig5_mvp_dashboard.png",
        "Рисунок 4 — Снимок верифицированного прогона прототипа Cosmos Hospitality Hub MVP",
    ),
)

EXPECTED_DOCX_FIGURES: tuple[tuple[int, str, str], ...] = (
    (
        1,
        "fig1_hitl_ablation.png",
        "Рисунок 1 — Архитектура маршрутизации Human-in-the-Loop (CRI v2): функциональный тест (n=100) и отложенный hold-out (n=75)",
    ),
    (
        2,
        "fig2_c4_architecture.png",
        "Рисунок 2 — Контейнерная C4-диаграмма программно-аппаратного комплекса «ИИ-консьерж Cosmos»",
    ),
    (
        3,
        "fig4_financial_dynamics.png",
        "Рисунок 3 — Финансовая динамика пофазного внедрения (36 мес.) и структура прироста EBITDA Cosmos HG",
    ),
    (
        4,
        "fig5_mvp_dashboard.png",
        "Рисунок 4 — Снимок верифицированного прогона прототипа Cosmos Hospitality Hub MVP",
    ),
)

CANONICAL_TBLPR_ORDER = [
    "tblStyle",
    "tblpPr",
    "tblOverlap",
    "bidiVisual",
    "tblStyleRowBandSize",
    "tblStyleColBandSize",
    "tblW",
    "jc",
    "tblCellSpacing",
    "tblInd",
    "tblBorders",
    "shd",
    "tblLayout",
    "tblCellMar",
    "tblLook",
    "tblCaption",
    "tblDescription",
]

CANONICAL_TRPR_ORDER = [
    "cnfStyle",
    "divId",
    "gridBefore",
    "gridAfter",
    "wBefore",
    "wAfter",
    "cantSplit",
    "trHeight",
    "tblHeader",
    "tblCellSpacing",
    "jc",
    "hidden",
]

_CITATION_BRACKET_RE = re.compile(
    r"\[(\d+(?:\s*[–-]\s*\d+)?(?:\s*,\s*\d+(?:\s*[–-]\s*\d+)?)*)\]"
)


def _w_attr(elem: ET.Element, name: str) -> str | None:
    return elem.attrib.get(f"{{{W_NS}}}{name}")


def _m_attr(elem: ET.Element, name: str) -> str | None:
    return elem.attrib.get(f"{{{M_NS}}}{name}")


def _local_tag(elem: ET.Element) -> str:
    return elem.tag.split("}")[-1]


def _p_text(p: ET.Element) -> str:
    return "".join(t.text or "" for t in p.findall(f".//{{{W_NS}}}t"))


def _math_text(elem: ET.Element) -> str:
    return "".join(t.text or "" for t in elem.findall(f".//{{{M_NS}}}t"))


def _norm_ws(text: str) -> str:
    return " ".join(text.split())


def _fmt_ru(value: float, decimals: int = 1) -> str:
    return f"{value:,.{decimals}f}".replace(",", " ").replace(".", ",")


def _load_metrics() -> dict[str, Any]:
    return json.loads(METRICS_PATH.read_text(encoding="utf-8"))


def _load_docx_xmls() -> tuple[ET.Element, ET.Element, dict[str, bytes], dict[str, str], list[ET.Element]]:
    assert DOCX_PATH.exists(), f"Не найден файл {DOCX_PATH}"
    with zipfile.ZipFile(DOCX_PATH, "r") as zf:
        doc_root = ET.fromstring(zf.read("word/document.xml"))
        styles_root = ET.fromstring(zf.read("word/styles.xml"))
        rels_root = ET.fromstring(zf.read("word/_rels/document.xml.rels"))
        media: dict[str, bytes] = {
            name: zf.read(name)
            for name in zf.namelist()
            if name.startswith("word/media/")
        }
        footers: list[ET.Element] = [
            ET.fromstring(zf.read(name))
            for name in sorted(zf.namelist())
            if name.startswith("word/footer") and name.endswith(".xml")
        ]
    rels_map: dict[str, str] = {}
    for rel in rels_root.findall(f"{{{PKG_REL_NS}}}Relationship"):
        rid = rel.attrib.get("Id", "")
        target = rel.attrib.get("Target", "")
        if rid and target:
            rels_map[rid] = target
    return doc_root, styles_root, media, rels_map, footers


def _load_pdf_pages() -> list[str]:
    assert PDF_PATH.exists(), f"Не найден файл {PDF_PATH}"
    reader = pypdf.PdfReader(str(PDF_PATH))
    return [page.extract_text() or "" for page in reader.pages]


def _extract_citations_from_text(text: str) -> list[int]:
    """Извлекает последовательность номеров источников из ссылок вида [1], [3–6, 8]."""
    nums: list[int] = []
    for match in _CITATION_BRACKET_RE.finditer(text):
        body = match.group(1)
        for part in body.split(","):
            token = part.strip()
            if "-" in token or "–" in token:
                sep = "–" if "–" in token else "-"
                start_s, end_s = [s.strip() for s in token.split(sep, 1)]
                start_n, end_n = int(start_s), int(end_s)
                nums.extend(range(start_n, end_n + 1))
            else:
                nums.append(int(token))
    return nums


def test_docx_font_size_spacing_and_language() -> None:
    """Проверяет Times New Roman, кегль 12 pt (таблицы >= 10 pt), интервал 1,0 и язык ru-RU."""
    doc_root, styles_root, _, _, footers = _load_docx_xmls()

    # 1. styles.xml: docDefaults и Normal
    doc_defaults = styles_root.find(f"{{{W_NS}}}docDefaults")
    assert doc_defaults is not None, "Отсутствует w:docDefaults в styles.xml"
    r_fonts_def = doc_defaults.find(f".//{{{W_NS}}}rFonts")
    assert r_fonts_def is not None
    assert _w_attr(r_fonts_def, "ascii") == "Times New Roman"
    assert _w_attr(r_fonts_def, "hAnsi") == "Times New Roman"

    lang_def = doc_defaults.find(f".//{{{W_NS}}}lang")
    assert lang_def is not None
    assert _w_attr(lang_def, "val") == "ru-RU"

    sz_def = doc_defaults.find(f".//{{{W_NS}}}sz")
    assert sz_def is not None and _w_attr(sz_def, "val") == "24"

    sp_def = doc_defaults.find(f".//{{{W_NS}}}spacing")
    assert sp_def is not None and _w_attr(sp_def, "line") == "240"

    normal_style = next(
        (s for s in styles_root.findall(f"{{{W_NS}}}style") if _w_attr(s, "styleId") == "Normal"),
        None,
    )
    assert normal_style is not None, "Отсутствует стиль Normal"
    normal_fonts = normal_style.find(f".//{{{W_NS}}}rFonts")
    assert normal_fonts is not None and _w_attr(normal_fonts, "ascii") == "Times New Roman"
    normal_sz = normal_style.find(f".//{{{W_NS}}}sz")
    assert normal_sz is not None and _w_attr(normal_sz, "val") == "24"
    normal_sp = normal_style.find(f".//{{{W_NS}}}spacing")
    assert normal_sp is not None and _w_attr(normal_sp, "line") == "240"

    # 2. Отсутствие w:line="252" (1.05) и проверка шрифтов во всем документе
    all_roots = [styles_root, doc_root, *footers]
    for root in all_roots:
        for spacing in root.findall(f".//{{{W_NS}}}spacing"):
            line_val = _w_attr(spacing, "line")
            line_rule = _w_attr(spacing, "lineRule")
            if line_val is not None and (line_rule is None or line_rule == "auto"):
                assert line_val == "240", f"Найден недопустимый межстрочный интервал w:line={line_val!r}"
        for rfonts in root.findall(f".//{{{W_NS}}}rFonts"):
            for attr in ("ascii", "hAnsi", "cs"):
                val = _w_attr(rfonts, attr)
                if val is not None:
                    assert val == "Times New Roman", f"Найден посторонний шрифт {attr}={val!r}"

    # 3. Кегли: вне таблиц строго 24 (12 pt), в СОДЕРЖАНИЕ (Table 0) строго 24, в плотных таблицах >= 20
    body = doc_root.find(f"{{{W_NS}}}body")
    assert body is not None

    toc_table_seen = False
    for child in list(body):
        tag = _local_tag(child)
        if tag == "p":
            for sz in child.findall(f".//{{{W_NS}}}sz"):
                assert _w_attr(sz, "val") == "24", (
                    f"Абзац '{_p_text(child)[:50]}' содержит кегль w:sz={_w_attr(sz, 'val')!r} вместо 24 (12 pt)"
                )
        elif tag == "tbl":
            has_math = child.find(f".//{{{M_NS}}}oMath") is not None
            if has_math:
                for sz in child.findall(f".//{{{W_NS}}}sz"):
                    assert _w_attr(sz, "val") == "24", (
                        f"Формула/номер содержит кегль w:sz={_w_attr(sz, 'val')!r} вместо 24"
                    )
            elif not toc_table_seen:
                toc_table_seen = True
                for sz in child.findall(f".//{{{W_NS}}}sz"):
                    assert _w_attr(sz, "val") == "24", (
                        f"В СОДЕРЖАНИЕ (Table 0) кегль должен быть 24 (12 pt), найден {_w_attr(sz, 'val')!r}"
                    )
            else:
                for sz in child.findall(f".//{{{W_NS}}}sz"):
                    val = int(_w_attr(sz, "val") or "0")
                    assert 20 <= val <= 24, (
                        f"В таблице найден кегль w:sz={val} (< 10 pt или > 12 pt)"
                    )

    # 4. Колонтитул (номера страниц) >= 20 (желательно 24) и Times New Roman
    assert len(footers) >= 1, "Отсутствует нижний колонтитул с нумерацией страниц"
    for f_root in footers:
        for sz in f_root.findall(f".//{{{W_NS}}}sz"):
            assert int(_w_attr(sz, "val") or "0") >= 20

    # 5. Основной текст выровнен по ширине с красной строкой 12,5 мм (~709 dxa)
    justified_indented_count = 0
    for child in list(body):
        if _local_tag(child) != "p":
            continue
        pPr = child.find(f"{{{W_NS}}}pPr")
        if pPr is None:
            continue
        jc = pPr.find(f"{{{W_NS}}}jc")
        ind = pPr.find(f"{{{W_NS}}}ind")
        if jc is not None and _w_attr(jc, "val") == "both" and ind is not None:
            fl = int(_w_attr(ind, "firstLine") or "0")
            if 690 <= fl <= 730:
                justified_indented_count += 1
    assert justified_indented_count >= 25, (
        f"Слишком мало абзацев основного текста с выравниванием по ширине и красной строкой 12,5 мм: {justified_indented_count}"
    )


def test_docx_margins_table_widths_and_xml_order() -> None:
    """Проверяет поля А4 (ширина поля 170 мм), ширину всех таблиц <= 9639 dxa, совпадение tblGrid и каноничность XML."""
    doc_root, _, _, _, _ = _load_docx_xmls()
    body = doc_root.find(f"{{{W_NS}}}body")
    assert body is not None

    sect_pr = body.find(f"{{{W_NS}}}sectPr")
    assert sect_pr is not None
    pg_sz = sect_pr.find(f"{{{W_NS}}}pgSz")
    pg_mar = sect_pr.find(f"{{{W_NS}}}pgMar")
    assert pg_sz is not None and pg_mar is not None

    pg_w = int(_w_attr(pg_sz, "w") or "0")
    pg_h = int(_w_attr(pg_sz, "h") or "0")
    left = int(_w_attr(pg_mar, "left") or "0")
    right = int(_w_attr(pg_mar, "right") or "0")
    top = int(_w_attr(pg_mar, "top") or "0")
    bottom = int(_w_attr(pg_mar, "bottom") or "0")

    assert 11880 <= pg_w <= 11930
    assert 16810 <= pg_h <= 16860
    assert 1400 <= left <= 1435  # 25 мм
    assert 835 <= right <= 865   # 15 мм
    assert 1115 <= top <= 1150   # 20 мм
    assert 1115 <= bottom <= 1150  # 20 мм

    tables = body.findall(f"{{{W_NS}}}tbl")
    assert len(tables) >= 9, f"Ожидались СОДЕРЖАНИЕ + 4 формулы + таблицы данных (>= 9), найдено {len(tables)}"

    for idx, tbl in enumerate(tables):
        tbl_pr = tbl.find(f"{{{W_NS}}}tblPr")
        assert tbl_pr is not None
        pr_tags = [_local_tag(c) for c in list(tbl_pr)]
        pr_positions = [CANONICAL_TBLPR_ORDER.index(t) for t in pr_tags if t in CANONICAL_TBLPR_ORDER]
        assert pr_positions == sorted(pr_positions), f"Таблица #{idx}: нарушен порядок элементов tblPr: {pr_tags}"

        tbl_w = tbl_pr.find(f"{{{W_NS}}}tblW")
        if tbl_w is not None and _w_attr(tbl_w, "type") == "dxa":
            w_val = int(_w_attr(tbl_w, "w") or "0")
            assert 1 <= w_val <= 9639, f"Таблица #{idx}: w:tblW={w_val} > 9639 dxa"

        tbl_grid = tbl.find(f"{{{W_NS}}}tblGrid")
        assert tbl_grid is not None
        grid_cols = [int(_w_attr(gc, "w") or "0") for gc in tbl_grid.findall(f"{{{W_NS}}}gridCol")]
        assert len(grid_cols) >= 2
        assert sum(grid_cols) <= 9639, f"Таблица #{idx}: сумма gridCol={sum(grid_cols)} > 9639 dxa (170 мм)"

        for r_idx, tr in enumerate(tbl.findall(f"{{{W_NS}}}tr")):
            tr_pr = tr.find(f"{{{W_NS}}}trPr")
            if tr_pr is not None:
                tr_tags = [_local_tag(c) for c in list(tr_pr)]
                tr_pos = [CANONICAL_TRPR_ORDER.index(t) for t in tr_tags if t in CANONICAL_TRPR_ORDER]
                assert tr_pos == sorted(tr_pos), f"Таблица #{idx} строка {r_idx}: нарушен порядок trPr: {tr_tags}"

            tc_widths = []
            for tc in tr.findall(f"{{{W_NS}}}tc"):
                tc_pr = tc.find(f"{{{W_NS}}}tcPr")
                assert tc_pr is not None
                tc_w = tc_pr.find(f"{{{W_NS}}}tcW")
                assert tc_w is not None and _w_attr(tc_w, "type") == "dxa"
                tc_widths.append(int(_w_attr(tc_w, "w") or "0"))

            assert sum(tc_widths) <= 9639, f"Таблица #{idx} строка {r_idx}: сумма tcW={sum(tc_widths)} > 9639 dxa"
            assert tc_widths == grid_cols, (
                f"Таблица #{idx} строка {r_idx}: tcW {tc_widths} не совпадает с tblGrid {grid_cols}"
            )


def test_docx_embeds_real_png_figures_with_captions_below() -> None:
    """Проверяет встраивание реальных PNG-рисунков (300 dpi) из EXPECTED_DOCX_FIGURES с подписями Рисунок 1..4 ПОД ними."""
    doc_root, _, media, rels_map, _ = _load_docx_xmls()
    body = doc_root.find(f"{{{W_NS}}}body")
    assert body is not None

    # 1. Все PNG из EXPECTED_DOCX_FIGURES должны быть в word/media/
    media_hashes = {hashlib.sha256(data).hexdigest(): name for name, data in media.items()}
    expected_hashes: dict[str, str] = {}
    for _, fname, _ in EXPECTED_DOCX_FIGURES:
        fpath = FIGURES_DIR / fname
        assert fpath.exists(), f"Отсутствует рисунок {fpath}"
        digest = hashlib.sha256(fpath.read_bytes()).hexdigest()
        assert digest in media_hashes, f"Рисунок {fname} не встроен в word/media/ архива .docx"
        expected_hashes[digest] = fname

    # 2. Порядок появления рисунков в теле документа и подписи под ними
    body_children = list(body)
    found_figures: list[tuple[str, str]] = []
    for idx, elem in enumerate(body_children):
        if _local_tag(elem) != "p":
            continue
        blip = elem.find(f".//{{{A_NS}}}blip")
        if blip is None:
            continue
        rid = blip.attrib.get(f"{{{R_NS}}}embed", "")
        target = rels_map.get(rid, "")
        media_key = f"word/{target}" if not target.startswith("word/") else target
        assert media_key in media, f"Не найден бинарник для {rid} -> {media_key}"
        digest = hashlib.sha256(media[media_key]).hexdigest()
        fig_fname = expected_hashes.get(digest, media_key)

        assert idx + 1 < len(body_children), "После рисунка отсутствует подпись"
        cap_elem = body_children[idx + 1]
        assert _local_tag(cap_elem) == "p", "Непосредственно после рисунка должен идти абзац подписи"
        cap_text = _norm_ws(_p_text(cap_elem))
        pPr = cap_elem.find(f"{{{W_NS}}}pPr")
        jc = pPr.find(f"{{{W_NS}}}jc") if pPr is not None else None
        assert jc is not None and _w_attr(jc, "val") == "center", f"Подпись рисунка не выровнена по центру: {cap_text}"
        assert cap_elem.find(f".//{{{W_NS}}}i") is None, f"Подпись рисунка не должна быть курсивом: {cap_text}"
        found_figures.append((fig_fname, cap_text))

    assert len(found_figures) == len(EXPECTED_DOCX_FIGURES), (
        f"Ожидалось {len(EXPECTED_DOCX_FIGURES)} встроенных рисунков, найдено {len(found_figures)}: {found_figures}"
    )
    for (exp_idx, exp_fname, exp_caption), (got_fname, got_caption) in zip(
        EXPECTED_DOCX_FIGURES, found_figures, strict=True
    ):
        assert got_fname == exp_fname, f"Рисунок {exp_idx}: ожидался {exp_fname}, получен {got_fname}"
        assert got_caption == exp_caption, f"Рисунок {exp_idx}: неверная подпись {got_caption!r}"


def test_docx_table_captions_above_without_empty_paragraphs() -> None:
    """Проверяет наличие 7 таблиц данных с подписями 'Таблица N — ...' строго НАД таблицей без пустой строки."""
    doc_root, _, _, _, _ = _load_docx_xmls()
    body = doc_root.find(f"{{{W_NS}}}body")
    assert body is not None

    body_children = list(body)
    data_tables_captions: list[str] = []
    toc_seen = False

    for idx, elem in enumerate(body_children):
        if _local_tag(elem) != "tbl":
            continue
        if elem.find(f".//{{{M_NS}}}oMath") is not None:
            continue
        if not toc_seen:
            toc_seen = True
            continue

        assert idx > 0, "Таблица не может начинать документ"
        prev_elem = body_children[idx - 1]
        assert _local_tag(prev_elem) == "p", "Перед таблицей должен идти абзац подписи"
        cap_text = _norm_ws(_p_text(prev_elem))
        assert cap_text.startswith(f"Таблица {len(data_tables_captions) + 1} — "), (
            f"Перед таблицей #{len(data_tables_captions) + 1} должна быть подпись 'Таблица N — ...', найдено: {cap_text!r}"
        )
        assert prev_elem.find(f".//{{{W_NS}}}i") is None, f"Подпись таблицы не должна быть курсивом: {cap_text}"
        pPr = prev_elem.find(f"{{{W_NS}}}pPr")
        assert pPr is not None and pPr.find(f"{{{W_NS}}}keepNext") is not None, (
            f"Подпись таблицы должна иметь keep_with_next=True: {cap_text}"
        )
        jc = pPr.find(f"{{{W_NS}}}jc")
        assert jc is None or _w_attr(jc, "val") in ("left", None), (
            f"Подпись таблицы должна быть выровнена по левому краю: {cap_text}"
        )
        data_tables_captions.append(cap_text)

        if idx + 1 < len(body_children) and _local_tag(body_children[idx + 1]) == "p":
            next_txt = _norm_ws(_p_text(body_children[idx + 1]))
            assert not next_txt.startswith("Таблица "), f"Обнаружена подпись таблицы ПОД таблицей: {next_txt}"

    assert len(data_tables_captions) == 7, (
        f"Ожидалось 7 таблиц данных (Таблица 1..7), найдено {len(data_tables_captions)}: {data_tables_captions}"
    )


def test_docx_omml_formulas_updated_and_formatted() -> None:
    """Проверяет все 4 OMML-формулы: явные Times New Roman 12 pt, минус U+2212, limLow и актуальные формулы."""
    doc_root, _, _, _, _ = _load_docx_xmls()
    body = doc_root.find(f"{{{W_NS}}}body")
    assert body is not None

    formula_tables: list[tuple[int, ET.Element]] = []
    for idx, elem in enumerate(list(body)):
        if _local_tag(elem) == "tbl" and elem.find(f".//{{{M_NS}}}oMath") is not None:
            formula_tables.append((idx, elem))

    assert len(formula_tables) == 4, f"Ожидалось 4 таблицы с формулами OMML, найдено {len(formula_tables)}"

    # Формулы не должны быть сгруппированы в самом конце документа
    assert formula_tables[0][0] < formula_tables[2][0] - 10

    for f_num, (_, tbl) in enumerate(formula_tables, start=1):
        omaths = tbl.findall(f".//{{{M_NS}}}oMath")
        assert len(omaths) == 1
        omath = omaths[0]
        m_runs = omath.findall(f".//{{{M_NS}}}r")
        assert len(m_runs) > 0
        for mr in m_runs:
            w_rpr = mr.find(f"{{{W_NS}}}rPr")
            assert w_rpr is not None, f"В формуле ({f_num}) отсутствует <w:rPr> внутри <m:r>"
            rfonts = w_rpr.find(f"{{{W_NS}}}rFonts")
            sz = w_rpr.find(f"{{{W_NS}}}sz")
            assert rfonts is not None and _w_attr(rfonts, "ascii") == "Times New Roman"
            assert sz is not None and _w_attr(sz, "val") == "24"

        # Проверка номера (N) справа
        cells = tbl.findall(f".//{{{W_NS}}}tc")
        assert len(cells) == 2
        assert _norm_ws(_p_text(cells[1])) == f"({f_num})"

    f1_txt = _math_text(formula_tables[0][1])
    assert "CRI" in f1_txt and "0,40" in f1_txt and "0,25" in f1_txt and "0,20" in f1_txt and "0,15" in f1_txt
    assert "sev" in f1_txt and "ABSA" in f1_txt
    assert "\u2212" in f1_txt, "Формула (1) должна использовать типографский минус U+2212"
    assert "-" not in f1_txt, "Формула (1) не должна содержать ASCII-дефис вместо минуса"

    f2_tbl = formula_tables[1][1]
    assert f2_tbl.find(f".//{{{M_NS}}}limLow") is not None, "Формула (2) GFS должна использовать <m:limLow> для max"
    f2_txt = _math_text(f2_tbl)
    assert "GFS" in f2_txt and "active" in f2_txt and "CRI" in f2_txt and "0,50" in f2_txt

    f3_tbl = formula_tables[2][1]
    f3_txt = _math_text(f3_tbl)
    assert "ln" in f3_txt and "RevPAR" in f3_txt and "GRI" in f3_txt and "CompRevPAR" in f3_txt
    sty_vals = [_m_attr(s, "val") for s in f3_tbl.findall(f".//{{{M_NS}}}sty")]
    assert "p" in sty_vals, "Оператор ln в формуле (3) должен иметь прямой стиль <m:sty m:val='p'/>"

    metrics = _load_metrics()
    rep = metrics["finance"]["drivers"]["reputation_anderson"]
    f4_txt = _math_text(formula_tables[3][1])
    assert "\u2212" in f4_txt
    assert _fmt_ru(rep["delta_adr"], 4) in f4_txt
    assert _fmt_ru(rep["delta_occ"], 4) in f4_txt
    assert _fmt_ru(rep["delta_revpar"] * 100.0, 2) in f4_txt


def test_docx_title_page_and_exact_toc_entries() -> None:
    """Проверяет реквизиты титульного листа и точное совпадение СОДЕРЖАНИЕ (включая Приложение А) с заголовками."""
    doc_root, _, _, _, _ = _load_docx_xmls()
    body = doc_root.find(f"{{{W_NS}}}body")
    assert body is not None

    body_children = list(body)
    toc_idx = next(i for i, el in enumerate(body_children) if _local_tag(el) == "tbl")
    title_text = "\n".join(_p_text(el) for el in body_children[:toc_idx] if _local_tag(el) == "p")

    for required in (
        "Номинация № 10",
        "Технологии в индустрии гостеприимства",
        "Создание ИИ консьержа, позволяющий оценить путь гостя для улучшения качества сервиса в отеле",
        "Куташов Константин Александрович",
        "АНО ВО «Университет Иннополис»",
        "Факультет компьютерных наук",
        "09.03.01",
        "Информатика и вычислительная техника",
        "2 курс бакалавриата",
        "Инженерия информационных систем",
        "Cosmos Hotel Group",
        "Иннополис — 2026 г.",
    ):
        assert required in title_text, f"На титульном листе отсутствует обязательный фрагмент: {required!r}"

    toc_tbl = body_children[toc_idx]
    toc_entries: list[tuple[str, str]] = []
    for tr in toc_tbl.findall(f"{{{W_NS}}}tr"):
        cells = tr.findall(f"{{{W_NS}}}tc")
        assert len(cells) == 2
        toc_entries.append((_norm_ws(_p_text(cells[0])), _norm_ws(_p_text(cells[1]))))

    titles = [t for t, _ in toc_entries]
    assert "ВВЕДЕНИЕ" in titles
    assert "2.2. Двухуровневый LLM-контур, FSM-декодирование и слой Guardrails" in titles
    assert "3.5. Ограничения исследования и направления дальнейшей работы" in titles
    assert "ЗАКЛЮЧЕНИЕ" in titles
    assert "СПИСОК ИСПОЛЬЗОВАННЫХ ИСТОЧНИКОВ" in titles
    assert any(t.startswith("ПРИЛОЖЕНИЕ А.") for t in titles), "Приложение А должно быть в СОДЕРЖАНИЕ"

    # Проверка точного (буква в букву) наличия всех пунктов оглавления среди абзацев документа после СОДЕРЖАНИЕ
    body_paragraphs_norm = [
        _norm_ws(_p_text(el)) for el in body_children[toc_idx + 1 :] if _local_tag(el) == "p"
    ]
    for title in titles:
        assert title in body_paragraphs_norm, f"Заголовок из СОДЕРЖАНИЕ не найден буква в букву в тексте: {title!r}"


def test_citations_sequential_and_all_sources_cited() -> None:
    """Проверяет, что все источники [1]..[N] процитированы и первое появление строго последовательно."""
    doc_root, _, _, _, _ = _load_docx_xmls()
    body = doc_root.find(f"{{{W_NS}}}body")
    assert body is not None

    body_children = list(body)
    sources_heading_idx = next(
        (
            i
            for i, el in enumerate(body_children)
            if _local_tag(el) == "p" and _norm_ws(_p_text(el)) == "СПИСОК ИСПОЛЬЗОВАННЫХ ИСТОЧНИКОВ"
        ),
        None,
    )
    assert sources_heading_idx is not None, "Не найден заголовок СПИСОК ИСПОЛЬЗОВАННЫХ ИСТОЧНИКОВ"

    appendix_idx = next(
        (
            i
            for i, el in enumerate(body_children)
            if _local_tag(el) == "p" and _norm_ws(_p_text(el)).startswith("ПРИЛОЖЕНИЕ А.")
        ),
        len(body_children),
    )

    # Извлечение нумерованных источников между заголовком списка источников и Приложением А
    source_numbers: list[int] = []
    for el in body_children[sources_heading_idx + 1 : appendix_idx]:
        if _local_tag(el) != "p":
            continue
        txt = _norm_ws(_p_text(el))
        m = re.match(r"^(\d+)\.\s+", txt)
        if m:
            source_numbers.append(int(m.group(1)))

    n_sources = len(source_numbers)
    assert n_sources >= 15, f"Слишком мало источников: {n_sources}"
    assert source_numbers == list(range(1, n_sources + 1)), f"Нарушена нумерация источников: {source_numbers}"

    # Извлечение цитирований в тексте работы (до списка источников + Приложение А)
    pre_sources_elements = body_children[:sources_heading_idx] + body_children[appendix_idx:]
    all_text_blocks: list[str] = []
    for el in pre_sources_elements:
        if _local_tag(el) == "p":
            all_text_blocks.append(_p_text(el))
        elif _local_tag(el) == "tbl" and el.find(f".//{{{M_NS}}}oMath") is None:
            for p in el.findall(f".//{{{W_NS}}}p"):
                all_text_blocks.append(_p_text(p))

    citations_order: list[int] = []
    for block in all_text_blocks:
        citations_order.extend(_extract_citations_from_text(block))

    first_appearance: list[int] = []
    seen: set[int] = set()
    for num in citations_order:
        assert 1 <= num <= n_sources, f"Обнаружена несуществующая ссылка [{num}] (всего источников {n_sources})"
        if num not in seen:
            seen.add(num)
            first_appearance.append(num)

    assert seen == set(range(1, n_sources + 1)), (
        f"Найдены непроцитированные источники: {sorted(set(range(1, n_sources + 1)) - seen)}"
    )
    assert first_appearance == list(range(1, n_sources + 1)), (
        f"Нарушен порядок первого появления ссылок: {first_appearance}"
    )


def test_no_obsolete_or_fabricated_tokens_in_docx_and_pdf() -> None:
    """Проверяет полное отсутствие устаревших/выдуманных фактов и старых цифр в .docx и .pdf."""
    doc_root, _, _, _, _ = _load_docx_xmls()
    docx_full_text = _norm_ws(" ".join(_p_text(p) for p in doc_root.findall(f".//{{{W_NS}}}p")))
    pdf_full_text = _norm_ws(" ".join(_load_pdf_pages()))

    banned_substrings = (
        "МТС Travel",
        "№ 996",
        "№ 1853",
        "30.08.2013",
        "А40-202958",
        "ст. 18.5",
        "USALI 11",
        "Магма",
        "ВАК",
        "РИНЦ",
        "Роспатент",
        "пилотными замерами",
        "23 дня",
        "1500%",
        "8 214",
        "8214",
        "103038",
        "Art. 124",
        "d = -0.04",
        "6 154",
        "416 мс",
        "675 мс",
        "500 одновременных",
        "86% оттока",
        "на 86%",
        "на 82%",
        "88% гостей",
        "Правило 30 мин",
        ">4 с",
        "DeepSeekMath",
        "GRPO",
        "0,962",
        "98,4%",
        "X-Idempotency-Key",
        "OData v4",
        "141,88",
        "271,68",
        "306,97",
        "315,21",
        "566,1",
        "1 773,30",
        "4 839,80",
        "65,95",
        "7,8 месяца",
        "126,9",
        "5,4 месяца",
        "Москва — 2026",
        "Warmth and Competence",
        "International Journal of Hospitality Management",
        "P. 6–15",
        "C_sev",
        "Φ_active",
        "E_prior",
        "k_RU",
        "230 н",
        "Изумрудный Лес 230",
        "Изумрудный Лес (230",
        "23.07.2025 № 233-ФЗ",
        "в ред. федеральных законов от 30.11.2024 № 420-ФЗ",
        "Opera FIAS PR",
        "FIAS PR",
        "PR — Posting",
        "проверка PR",
        "Nповт, CRI, vLTV",
        "Service Crash Scenario",
        "with PagedAttention (vLLM)",
        "Constrained Decoding (Outlines)",
        "for Russian Language (RuBERT)",
        "117+",
        "LightGCN",
        "73 FTE",
        "73 чел",
        "+39%",
        "+2,0 п.п.",
        "GRI с 86% до 88%",
        "до 88%",
        "не подпадает под 572-ФЗ",
        "выведен из-под сферы 572-ФЗ",
        "О внесении изменений в Правила предоставления гостиничных услуг",
        "19,4–23,1",
        "175,0 / 325,4 / 476,9",
        "503,5",
        "267,8",
        "349,1",
        "8,5% OTA",
        "38%",
        "Требует ΔGRI ≥ 0,29",
        "С1 при klab = 0,25 / 0,50",
        "без SLA-парсера",
        "без явного счетчика Nповт",
        "до подачи",
        "v1.0.0",
        "Единственной открытой",
        "разметка одним автором",
        "146,3 (",
        "расширением периметра",
        "независимый",
        "single_human_out_of_design",
        "7 070",
        "100% правовым комплаенсом",
        "отложенный слепой hold-out",
        "itogi-2025-goda-vyrucka-cosmos-hotel-group-uvelicilas-na-20-do-209-mlrd-rublej",
        "сверены; локальные акты",
    )
    banned_regexes = (
        re.compile(r"(?<!\d)996(?!\d)"),
        re.compile(r"(?<!\d)1853(?!\d)"),
    )

    for source_name, text in (("DOCX", docx_full_text), ("PDF", pdf_full_text)):
        for token in banned_substrings:
            assert token not in text, f"В {source_name} обнаружен запрещенный устаревший токен: {token!r}"
        for pattern in banned_regexes:
            assert pattern.search(text) is None, f"В {source_name} обнаружен запрещенный номер НПА: {pattern.pattern}"

    required_bib_tokens = (
        "To Err Is Human(-oid)",
        "Journal of Service Research",
        "P. 6–11",
        "«1С:Предприятие 8. Отель»",
        "0001202511300001",
        "0001202508010002",
        "Об утверждении Правил предоставления гостиничных услуг и услуг иных средств размещения в Российской Федерации",
        "cosmosgroup.ru/files/15042026_Cosmos_Hotel_Group_итоги_2025_года.pdf",
        "hospitalitytech.com",
        "habr.com/ru/articles/1014478",
    )
    pdf_url_norm = re.sub(r"\s+", "", pdf_full_text)
    for token in required_bib_tokens:
        assert token in docx_full_text, f"В DOCX отсутствует обязательная библиографическая запись/фрагмент: {token!r}"
        assert token in pdf_full_text or token in pdf_full_text.replace("- ", "-") or token.replace(" ", "") in pdf_url_norm, (
            f"В PDF отсутствует обязательная библиографическая запись/фрагмент: {token!r}"
        )


def test_pdf_page_count_formulas_metrics_and_toc_sync() -> None:
    """Проверяет <= 15 страниц PDF, отсутствие вылета формул, метрики metrics_summary.json и точность СОДЕРЖАНИЕ."""
    pages = _load_pdf_pages()
    assert 10 <= len(pages) <= 15, f"Объем PDF должен быть 10..15 листов, получено {len(pages)}"

    norm_pages = [_norm_ws(p) for p in pages]
    full_pdf = " ".join(norm_pages)

    # 1. Отсутствие вылетающих OMML-формул на последнюю страницу
    assert "(1)" not in norm_pages[-1] or "(2)" not in norm_pages[-1] or "(3)" not in norm_pages[-1], (
        "На последней странице PDF обнаружены вылетевшие формулы (1)-(3)"
    )
    page_with_1_3 = next((i for i, txt in enumerate(norm_pages) if i >= 2 and "1.3." in txt), None)
    page_with_3_4 = next((i for i, txt in enumerate(norm_pages) if i >= 2 and "3.4." in txt), None)
    assert page_with_1_3 is not None and page_with_3_4 is not None
    assert any("(1)" in norm_pages[p] for p in range(page_with_1_3, min(len(norm_pages), page_with_1_3 + 2)))
    assert any("(2)" in norm_pages[p] for p in range(page_with_1_3, min(len(norm_pages), page_with_1_3 + 2)))
    assert any("(3)" in norm_pages[p] for p in range(page_with_3_4, min(len(norm_pages), page_with_3_4 + 2)))
    assert any("(4)" in norm_pages[p] for p in range(page_with_3_4, min(len(norm_pages), page_with_3_4 + 2)))

    # 2. Ключевые числа из metrics_summary.json присутствуют в тексте PDF
    m = _load_metrics()
    cjm = m["cjm_benchmark"]
    ho = m["holdout_benchmark"]
    ho_v2 = ho["models"]["cri_v2_frozen"]
    ho_lr = ho["models"]["tfidf_logreg"]
    gp = m["guardrails_privacy_benchmark"]
    cv = m["edge_cv_benchmark"]
    fin = m["finance"]
    rep = fin["drivers"]["reputation_anderson"]
    lab = fin["drivers"]["labor_and_turnover"]
    s1 = fin["scenarios"]["s1"]
    s2 = fin["scenarios"]["s2"]
    s3 = fin["scenarios"]["s3"]
    hvac = fin["hvac_model"]
    base = fin["cosmos_2025"]

    required_tokens = [
        str(base["hotels"]),
        _fmt_ru(base["rooms"], 0),
        _fmt_ru(base["revenue_total_mln"] / 1000.0, 1),
        _fmt_ru(base["oibda_mln"] / 1000.0, 1),
        f"{_fmt_ru(base['occupancy'] * 100.0, 1)}%",
        _fmt_ru(base["revpar_rub"], 0),
        _fmt_ru(base["adr_rub"], 0),
        f"{_fmt_ru(cjm['zone_accuracy_v1_pct'], 0)}%",
        f"{_fmt_ru(cjm['zone_accuracy_v2_pct'], 0)}%",
        f"{cjm['emergency_caught_v2']}/{cjm['emergency_count']}",
        str(ho["dataset_size"]),
        f"{_fmt_ru(ho_v2['zone_accuracy_pct'], 1)}%",
        f"{_fmt_ru(ho_lr['zone_accuracy_pct'], 1)}%",
        f"{_fmt_ru(ho_v2['emergency_recall_pct'], 1)}%",
        f"{_fmt_ru(ho_lr['emergency_recall_pct'], 1)}%",
        "cri-v2-frozen",
        "Н/Д",
        f"{gp['passed_cases']}/{gp['total_cases']}",
        f"{int(cv['max_frame_lifetime_threshold_ms'])} мс",
        _fmt_ru(rep["delta_gri_pp"], 2),
        _fmt_ru(rep["gri_target"], 2),
        _fmt_ru(lab["fte_saved"], 1),
        "269",
        "15%",
        "3,5 реплики",
        "ai-sage/GigaChat-20B-A3B-instruct",
        "YandexGPT-5-Lite",
        "Apache 2.0",
        "4,5 года",
        _fmt_ru(hvac["net_savings_mln"], 1),
        _fmt_ru(s1["capex_mln"], 2),
        _fmt_ru(s2["capex_mln"], 2),
        _fmt_ru(s3["capex_mln"], 2),
        _fmt_ru(s1["npv_3y_mln"], 1),
        _fmt_ru(s2["npv_3y_mln"], 1),
        _fmt_ru(s3["npv_3y_mln"], 1),
        _fmt_ru(s1["payback_calendar_months"], 1),
        _fmt_ru(s2["payback_calendar_months"], 1),
        _fmt_ru(s3["payback_calendar_months"], 1),
        _fmt_ru(s3["partner_ecosystem_gmv_mln"], 1),
        _fmt_ru(hvac["eligible_rooms"], 0),
        _fmt_ru(hvac["total_savings_mln"], 2),
        _fmt_ru(hvac["co2_total_tons"], 0),
        "спроектирован так, чтобы не обрабатывать биометрические",
        "синтетического контроля (SCM)",
        "αAI = 0,50",
        "kRU = 0,25 / 0,75",
        "13,3; 53,1",
        "65,7; 96,7",
        "GigaChat-3.1-Lightning",
        "GigaChat-3.1-Ultra",
        "не требуется (NPV > 0 при ΔGRI = 0)",
        "9,8",
        "10,6",
        "−147,4",
        "−93,3",
        "38,7",
        "1,37 / 3,43 / 2,45",
        "44 отеля в 28 городах",
        "7 072",
        "+8%",
        "фонду на конец года",
        "среднегодовой фонд",
        "19,14",
        "122,8",
        "122,7",
        "CRI v2.1",
        "146 [−13; 366]",
        "57 [−157; 387]",
        "111 [−103; 441]",
        "изолированным субагентом",
        "отложенный",
        "TF-IDF + LR + метаданные",
        "1/27",
        "3,7%",
        "63/75",
        "32,0%",
        "на синтетических кадрах",
        "на имитации PMS",
        "эквивалентны",
        "9,7",
        "одной рабочей машине",
        "по открытым источникам",
    ]
    full_pdf_hyphen_norm = full_pdf.replace("- ", "-").replace(" -", "-")
    for tok in required_tokens:
        assert tok in full_pdf or tok in full_pdf_hyphen_norm, (
            f"Ключевое значение из metrics_summary.json отсутствует в PDF: {tok!r}"
        )

    # 3. Точная синхронизация номеров страниц в СОДЕРЖАНИЕ с реальными страницами PDF
    doc_root, _, _, _, _ = _load_docx_xmls()
    body = doc_root.find(f"{{{W_NS}}}body")
    assert body is not None
    toc_tbl = body.find(f"{{{W_NS}}}tbl")
    assert toc_tbl is not None

    for tr in toc_tbl.findall(f"{{{W_NS}}}tr"):
        cells = tr.findall(f"{{{W_NS}}}tc")
        title = _norm_ws(_p_text(cells[0]))
        page_num = int(_norm_ws(_p_text(cells[1])))
        assert 1 <= page_num <= len(norm_pages), f"Некорректный номер страницы {page_num} в СОДЕРЖАНИЕ для {title!r}"
        page_txt_cf = norm_pages[page_num - 1].casefold()
        # Проверяем наличие полного заголовка (или с учетом возможного мягкого переноса в PDF)
        cleaned_page_cf = page_txt_cf.replace("\xad", "").replace("- ", "")
        assert title.casefold() in cleaned_page_cf, (
            f"Раздел {title!r} указан в СОДЕРЖАНИЕ на стр. {page_num}, но не найден на этой странице PDF!"
        )

    # 4. Проверка структуры транспонированной Таблицы 7 (4 колонки) и 4 раздельных абзацев раздела 3.5
    body_elems = list(body)
    data_tables = [
        el for el in body_elems
        if _local_tag(el) == "tbl" and el.find(f".//{{{M_NS}}}oMath") is None
    ][1:]
    assert len(data_tables) == 7
    tbl2_rows = data_tables[1].findall(f"{{{W_NS}}}tr")
    assert len(tbl2_rows[0].findall(f"{{{W_NS}}}tc")) == 6
    tbl2_text = _norm_ws(" ".join(_p_text(p) for p in data_tables[1].findall(f".//{{{W_NS}}}p")))
    assert "13,3; 53,1" in tbl2_text and "65,7; 96,7" in tbl2_text

    tbl7_rows = data_tables[6].findall(f"{{{W_NS}}}tr")
    assert len(tbl7_rows) >= 12, f"Ожидалась транспонированная Таблица 7 (>= 12 строк), получено {len(tbl7_rows)}"
    assert len(tbl7_rows[0].findall(f"{{{W_NS}}}tc")) == 4, (
        "Таблица 7 должна быть транспонирована в формат 4 колонок (фактор + С1 + С2 + С3)"
    )

    idx_3_5 = next(
        i for i, el in enumerate(body_elems)
        if _local_tag(el) == "p" and _norm_ws(_p_text(el)) == "3.5. Ограничения исследования и направления дальнейшей работы"
    )
    idx_zakl = next(
        i for i, el in enumerate(body_elems)
        if _local_tag(el) == "p" and _norm_ws(_p_text(el)) == "ЗАКЛЮЧЕНИЕ"
    )
    p_3_5 = [_norm_ws(_p_text(el)) for el in body_elems[idx_3_5 + 1 : idx_zakl] if _local_tag(el) == "p"]
    assert len(p_3_5) == 4, f"Раздел 3.5 должен состоять из 4 отдельных абзацев, найдено {len(p_3_5)}"
    for item_idx in range(1, 5):
        assert p_3_5[item_idx - 1].startswith(f"{item_idx}) "), (
            f"Абзац #{item_idx} раздела 3.5 должен начинаться с '{item_idx}) ', получено: {p_3_5[item_idx - 1][:40]!r}"
        )
    assert "−13 млн" in p_3_5[2], "В п. 3 раздела 3.5 должно быть прямо указано падение С1 до −13 млн руб."
    zakl_p = [_norm_ws(_p_text(el)) for el in body_elems[idx_zakl + 1 : idx_zakl + 5] if _local_tag(el) == "p"]
    assert any("29,4%" in p and "88,2%" in p and "13,3; 53,1" in p for p in zakl_p), (
        "Пункт 1 ЗАКЛЮЧЕНИЯ должен содержать recall аварий с 95% ДИ Уилсона"
    )


def _load_pptx_xmls() -> tuple[list[tuple[str, ET.Element]], dict[str, bytes]]:
    """Загружает XML всех слайдов по порядку (slide1..slideN) и словарь ppt/media/."""
    assert PPTX_PATH.exists(), f"Не найден файл {PPTX_PATH}"
    with zipfile.ZipFile(PPTX_PATH, "r") as zf:
        slide_names = sorted(
            (n for n in zf.namelist() if re.fullmatch(r"ppt/slides/slide\d+\.xml", n)),
            key=lambda s: int(re.search(r"(\d+)", s).group(1)),
        )
        slides = [(name, ET.fromstring(zf.read(name))) for name in slide_names]
        media = {
            name: zf.read(name)
            for name in zf.namelist()
            if name.startswith("ppt/media/")
        }
    return slides, media


def _slide_text(slide_root: ET.Element) -> str:
    return _norm_ws(" ".join(t.text or "" for t in slide_root.findall(f".//{{{A_NS}}}t")))


def _presentation_banned_tokens() -> tuple[tuple[str, ...], tuple[re.Pattern[str], ...]]:
    banned_substrings = (
        "МТС Travel",
        "А40-202958",
        "2x NVIDIA L40S",
        "675 МС",
        "675 мс",
        "P99 ГОЛОСА",
        "Voice-to-Voice: 416",
        "416 мс",
        "65.9 млн",
        "65,9 млн",
        "-8 214",
        "8 214",
        "N = 6 154",
        "86%",
        "315.21",
        "315,21",
        "566.1",
        "566,1",
        "5.4 МЕСЯЦА",
        "5,4 мес",
        "141.88",
        "141,88",
        "28 из 28",
        "9 мин 15 сек",
        "N_rep",
        "100.0%",
        "0.0% ошибок",
        "Лес (5*)",
        "USALI 11",
        "Магма",
        "ВАК",
        "Роспатент",
        "23 дня",
        "1500%",
        "пилотными замерами",
        "8x L40S",
        "117+",
        "FIAS PR",
        "Изумрудный Лес (230",
        "230 н.",
        "LightGCN",
        "73 FTE",
        "73 чел",
        "+39%",
        "+2,0 п.п.",
        "до 88%",
        "38%",
        "8,5% OTA",
        "не подпадает под 572-ФЗ",
        "выведен из-под сферы 572-ФЗ",
        "полностью выведен из-под сферы 572-ФЗ",
        "выведение видеоаналитики очередей из-под 572-ФЗ",
        "выведение аналитики очередей из-под 572-ФЗ",
        "вне 572-ФЗ",
        "вне сферы 572-ФЗ",
        "без 572-ФЗ",
        "О внесении изменений в Правила предоставления гостиничных услуг",
        "379,4",
        "476,9",
        "503,5",
        "267,8",
        "349,1",
        "19,4–23,1",
        "+379,4М",
        "303,5",
        "325,4",
        "19,4 мес",
        "23,1 мес",
        "23,0 мес",
        "366,94",
        "338,44",
        "560,13",
        "513,93",
        "628,63",
        "590,59",
        "181,2%",
        "104,0%",
        "104,9%",
        "0,41 мс",
        "8,49 мс",
        "125 PYTEST",
        "125 автотестов",
        "125 автоматизированных",
        "Bronevik B2B / МТС",
        "BRONEVIK B2B / МТС",
        "70–80%",
        "70-80%",
        "1 разметчик",
        "разметка одним автором",
        "Единственной открытой",
        "Рисунок 3 — Контур",
        "Рисунок 4 — Финансовая",
        "Рисунок 5 — Снимок",
        "ΔGRI=0 не треб. BE",
        "независимый",
        "single_human_out_of_design",
        "7 070",
        "100% правовым комплаенсом",
        "+ слепой hold-out",
        "отложенный слепой hold-out",
        "(k_RU 9,7)",
        "(k RU 9,7)",
    )
    banned_regexes = (
        re.compile(r"(?<!\d)996(?!\d)"),
        re.compile(r"(?<!\d)1853(?!\d)"),
        re.compile(r"(?<!\d)125(?!\d)"),
    )
    return banned_substrings, banned_regexes


def _fmt_band_int_ru(band: dict[str, Any], key: str = "npv_3y_mln") -> str:
    def _int_ru(val: float) -> str:
        iv = int(round(float(val)))
        return f"\u2212{abs(iv)}" if iv < 0 else str(iv)

    return f"{_int_ru(band['base'][key])} [{_int_ru(band['pessimistic'][key])}; {_int_ru(band['optimistic'][key])}]"


def _presentation_required_metrics_tokens() -> list[str]:
    m = _load_metrics()
    cjm = m["cjm_benchmark"]
    ho = m["holdout_benchmark"]
    ho_v2 = ho["models"]["cri_v2_frozen"]
    ho_lr = ho["models"]["tfidf_logreg"]
    gp = m["guardrails_privacy_benchmark"]
    cv = m["edge_cv_benchmark"]
    fin = m["finance"]
    rep = fin["drivers"]["reputation_anderson"]
    lab = fin["drivers"]["labor_and_turnover"]
    gpu = fin["gpu_tokenomics"]
    s1 = fin["scenarios"]["s1"]
    s2 = fin["scenarios"]["s2"]
    s3 = fin["scenarios"]["s3"]
    hvac = fin["hvac_model"]
    base = fin["cosmos_2025"]

    return [
        str(base["hotels"]),
        _fmt_ru(base["rooms"], 0),
        _fmt_ru(base["revenue_total_mln"] / 1000.0, 1),
        _fmt_ru(base["oibda_mln"] / 1000.0, 1),
        f"{_fmt_ru(cjm['zone_accuracy_v1_pct'], 0)}%",
        f"{_fmt_ru(cjm['zone_accuracy_v2_pct'], 0)}%",
        f"{cjm['emergency_caught_v2']}/{cjm['emergency_count']}",
        _fmt_ru(cjm["latency_ms"]["p50"], 2),
        _fmt_ru(cjm["latency_ms"]["p95"], 2),
        str(ho["dataset_size"]),
        ho["frozen_tag"],
        f"{_fmt_ru(ho_v2['zone_accuracy_pct'], 1)}%",
        f"{_fmt_ru(ho_lr['zone_accuracy_pct'], 1)}%",
        f"{ho_v2['vip_false_escalations']}/{ho_v2['vip_neutral_total']}",
        f"{gp['passed_cases']}/{gp['total_cases']}",
        f"{int(cv['max_frame_lifetime_threshold_ms'])}",
        _fmt_ru(cv["max_frame_lifetime_ms"], 2),
        _fmt_ru(hvac["eligible_rooms"], 0),
        _fmt_ru(hvac["co2_total_tons"], 0),
        _fmt_ru(hvac["net_savings_mln"], 1),
        _fmt_ru(hvac["payback_years"], 1),
        _fmt_ru(rep["delta_gri_pp"], 2),
        _fmt_ru(lab["fte_saved"], 1),
        "269",
        _fmt_ru(gpu["total_api_calls_per_month"] / 1e6, 2),
        _fmt_ru(gpu["cloud_annual_mln"], 2),
        _fmt_ru(s1["capex_mln"], 2),
        _fmt_ru(s1["opex_mln"], 2),
        _fmt_ru(s1["net_cf_runrate_mln"], 2),
        _fmt_ru(s1["payback_calendar_months"], 1),
        _fmt_ru(s1["npv_3y_mln"], 1),
        _fmt_band_int_ru(s1["assumption_band"]),
        _fmt_ru(s1["irr_annual_pct"], 1),
        _fmt_ru(s2["capex_mln"], 2),
        _fmt_ru(s2["opex_mln"], 2),
        _fmt_ru(s2["net_cf_runrate_mln"], 2),
        _fmt_ru(s2["payback_calendar_months"], 1),
        _fmt_ru(s2["npv_3y_mln"], 1),
        _fmt_band_int_ru(s2["assumption_band"]),
        _fmt_ru(s2["irr_annual_pct"], 1),
        _fmt_ru(s3["capex_mln"], 2),
        _fmt_ru(s3["opex_mln"], 2),
        _fmt_ru(s3["net_cf_runrate_mln"], 2),
        _fmt_ru(s3["payback_calendar_months"], 1),
        _fmt_ru(s3["npv_3y_mln"], 1),
        _fmt_band_int_ru(s3["assumption_band"]),
        _fmt_ru(s3["irr_annual_pct"], 1),
        _fmt_ru(s3["partner_ecosystem_gmv_mln"], 1),
    ]


def test_pptx_structure_media_fonts_formula_and_metrics() -> None:
    """Проверяет 10 слайдов .pptx, все 5 PNG в ppt/media/, системные шрифты, XML-индексы CRI v2 и цифры."""
    slides, media = _load_pptx_xmls()
    assert len(slides) == 10, f"Ожидалось ровно 10 слайдов .pptx, получено {len(slides)}"

    # 1. Все 5 графиков из mvp/artifacts/figures/ встроены в ppt/media/
    media_hashes = {hashlib.sha256(data).hexdigest() for data in media.values()}
    for _, fname, _ in EXPECTED_FIGURES:
        fpath = FIGURES_DIR / fname
        assert fpath.exists(), f"Отсутствует файл рисунка {fpath}"
        digest = hashlib.sha256(fpath.read_bytes()).hexdigest()
        assert digest in media_hashes, f"Рисунок {fname} не встроен в ppt/media/ презентации .pptx"

    # 2. Шрифты только системные (Arial / Georgia)
    allowed_fonts = {"Arial", "Georgia"}
    for slide_name, slide_root in slides:
        for font_tag in ("latin", "ea", "cs"):
            for el in slide_root.findall(f".//{{{A_NS}}}{font_tag}"):
                tf = el.attrib.get("typeface")
                if tf:
                    assert tf in allowed_fonts, (
                        f"На слайде {slide_name} обнаружен несистемный/запрещенный шрифт {font_tag} typeface={tf!r}"
                    )

    # 2b. Слайд 2 и Слайд 3: выравнивание hold-out ("отложенный") и отказ от "100% правовым комплаенсом"
    slide2_txt = _slide_text(slides[1][1])
    assert "отложенный hold-out" in slide2_txt and "слепой" not in slide2_txt.casefold(), (
        f"На Слайде 2 .pptx должно быть 'отложенный hold-out' без 'слепой': {slide2_txt!r}"
    )
    slide3_txt = _slide_text(slides[2][1])
    assert "нормативным контуром" in slide3_txt and "100% правовым комплаенсом" not in slide3_txt, (
        f"На Слайде 3 .pptx должно быть 'нормативным контуром': {slide3_txt!r}"
    )

    # 3. Титульный слайд (Слайд 1) и Слайд 10 (Выводы и источники)
    slide1_txt = _slide_text(slides[0][1])
    for required in (
        "Номинация № 10",
        "Технологии в индустрии гостеприимства",
        "Создание интеллектуального программно-аппаратного комплекса ИИ-консьержа",
        "Cosmos Hotel Group",
        "Куташов Константин Александрович",
        "АНО ВО «Университет Иннополис»",
        "Факультет компьютерных наук",
        "09.03.01",
        "Информатика и вычислительная техника",
        "Инженерия информационных систем",
        "2 курс бакалавриата",
        "2026",
        "10 минут",
    ):
        assert required in slide1_txt, f"На Слайде 1 .pptx отсутствует реквизит: {required!r}"

    slide10_txt = _slide_text(slides[9][1])
    slide10_cf = slide10_txt.casefold()
    assert any(w in slide10_cf for w in ("вывод", "итог", "заключен")), (
        "На Слайде 10 .pptx должен присутствовать раздел выводов/заключения"
    )
    assert "источник" in slide10_cf or "152-фз" in slide10_cf, (
        "На Слайде 10 .pptx должен присутствовать блок апробации и источников"
    )
    for required_s10 in (
        "133",
        "cri-v2-frozen",
        "0001202511300001",
        "0001202508010002",
        "cosmosgroup.ru",
        "15.04.2026",
        "30%",
    ):
        assert required_s10 in slide10_txt, f"На Слайде 10 .pptx отсутствует обязательный реквизит: {required_s10!r}"

    # 4. Слайд 5: формула CRI(t) v2 с нижними индексами baseline="-25000", GFS, MDP, hold-out
    slide5_root = slides[4][1]
    slide5_txt = _slide_text(slide5_root)
    assert "CRI" in slide5_txt and "0,40" in slide5_txt and "0,25" in slide5_txt and "0,20" in slide5_txt and "0,15" in slide5_txt
    assert "повт" in slide5_txt and "ABSA" in slide5_txt and "SLA" in slide5_txt
    for required_s5 in ("GFS", "0,50", "MDP", "hold-out", "cri-v2-frozen", "Н/Д", "1,62 × 10⁻⁶"):
        assert required_s5 in slide5_txt, f"На Слайде 5 .pptx отсутствует элемент: {required_s5!r}"
    for req5_extra in ("29,4%", "13,3; 53,1", "88,2%", "65,7; 96,7", "5/17", "15/17", "Рисунок 1", "изолированным субагентом", "отложенный", "TF-IDF+LR+метаданные", "1/27", "63/75"):
        assert req5_extra in slide5_txt, f"На Слайде 5 .pptx отсутствует элемент: {req5_extra!r}"
    sub_runs: list[str] = []
    for r in slide5_root.findall(f".//{{{A_NS}}}r"):
        rpr = r.find(f"{{{A_NS}}}rPr")
        t = r.find(f"{{{A_NS}}}t")
        if rpr is not None and rpr.attrib.get("baseline") == "-25000" and t is not None and t.text:
            sub_runs.append(t.text.strip())
    for expected_sub in ("sev", "ABSA", "повт", "wait", "SLA", "prior"):
        assert any(expected_sub in s for s in sub_runs), (
            f"На Слайде 5 .pptx отсутствует нижний индекс baseline='-25000' для {expected_sub!r}; найдено {sub_runs}"
        )

    # 5. Слайды 4, 6, 7, 8, 9, 10: специализированные проверки синхронизации
    slide4_txt = _slide_text(slides[3][1])
    assert "Рисунок 2" in slide4_txt and "GigaChat 3.1" in slide4_txt
    assert "имитации PMS" in slide4_txt and "синтетических" in slide4_txt
    slide6_txt = _slide_text(slides[5][1])
    for req6 in ("Qwen 2.5", "Apache 2.0", "GigaChat-3.1-Lightning", "MIT", "3,5 репл", "2,18", "CPU", "Рисунок 4", "имитации PMS", "одной машине"):
        assert req6 in slide6_txt, f"На Слайде 6 .pptx отсутствует элемент: {req6!r}"

    slide7_txt = _slide_text(slides[6][1])
    for req7 in ("спроектирован так, чтобы не обрабатывать биометрические", "1912", "140", "Доп. схема", "синтетических кадрах", "без YOLO"):
        assert req7 in slide7_txt, f"На Слайде 7 .pptx отсутствует элемент: {req7!r}"

    slide8_txt = _slide_text(slides[7][1])
    for req8 in ("66,6 FTE", "остаток штата 269", "0,74", "15%", "24,18", "4,32", "4,5 года", "29,5", "Рисунок 3", "122,8", "9,8", "≈ k_RU = 0,25 (9,7) • Комб. стресс:", "10,6", "−13", "NPV > 0 уже при ΔGRI = 0"):
        assert req8 in slide8_txt, f"На Слайде 8 .pptx отсутствует элемент: {req8!r}"

    assert "29,4%" in slide10_txt and "88,2%" in slide10_txt and "CRI v2.1" in slide10_txt and "остаток штата 269" in slide10_txt

    slide9_txt = _slide_text(slides[8][1])
    assert "LightGCN" not in slide9_txt
    assert "SCM" in slide9_txt and "пилот" in slide9_txt.casefold()

    # 6. Все ключевые цифры из metrics_summary.json и отсутствие запрещенных токенов
    full_pptx_text = " ".join(_slide_text(root) for _, root in slides)
    for tok in _presentation_required_metrics_tokens():
        assert tok in full_pptx_text, f"В .pptx отсутствует ключевая метрика из metrics_summary.json: {tok!r}"

    banned_substrings, banned_regexes = _presentation_banned_tokens()
    for tok in banned_substrings:
        assert tok not in full_pptx_text, f"В .pptx обнаружен запрещенный устаревший токен: {tok!r}"
    for pattern in banned_regexes:
        assert pattern.search(full_pptx_text) is None, f"В .pptx обнаружен запрещенный номер: {pattern.pattern}"


def test_html_presentation_structure_figures_cri_and_metrics() -> None:
    """Проверяет 10 слайдов presentation.html, все 5 PNG, реквизиты, CRI v2 и metrics_summary.json."""
    assert HTML_PATH.exists(), f"Не найден файл {HTML_PATH}"
    html = HTML_PATH.read_text(encoding="utf-8")

    # 1. Ровно 10 слайдов
    slide_nums = re.findall(r'data-slide="(\d+)"', html)
    assert slide_nums == [str(i) for i in range(1, 11)], f"Ожидались слайды 1..10, найдено: {slide_nums}"

    # 2. Встроены все 5 PNG из mvp/artifacts/figures/
    for _, fname, _ in EXPECTED_FIGURES:
        rel_src = f"mvp/artifacts/figures/{fname}"
        assert rel_src in html, f"В presentation.html отсутствует ссылка на {rel_src!r}"

    # 3. Профиль, направление, вуз, автор и название работы
    for required in (
        "Номинация № 10",
        "Технологии в индустрии гостеприимства",
        "Создание интеллектуального программно-аппаратного комплекса ИИ-консьержа",
        "Куташов Константин Александрович",
        "АНО ВО «Университет Иннополис»",
        "Факультет компьютерных наук",
        "09.03.01",
        "Информатика и вычислительная техника",
        "Инженерия информационных систем",
        "2 курс бакалавриата",
        "10 минут",
    ):
        assert required in html, f"В presentation.html отсутствует обязательный реквизит: {required!r}"

    # 4. Корректная формула CRI v2 с N<sub>повт</sub> без N_rep + GFS + MDP + hold-out + источники
    assert "N<sub>повт</sub>" in html, "В presentation.html должна использоваться запись N<sub>повт</sub>"
    assert "N_rep" not in html, "В presentation.html не должно быть N_rep"

    # 5. Заключение, выводы, источники и ключевые уточнения ревью
    html_cf = html.casefold()
    assert "заключен" in html_cf and "вывод" in html_cf and "источник" in html_cf

    plain_html = _norm_ws(html_lib.unescape(re.sub(r"<[^>]+>", " ", html)))
    for req_review in (
        "GFS",
        "MDP",
        "cri-v2-frozen",
        "Н/Д",
        "1,62 × 10⁻⁶",
        "Qwen 2.5",
        "Apache 2.0",
        "GigaChat-3.1-Lightning",
        "MIT",
        "спроектирован так, чтобы не обрабатывать биометрические",
        "0001202511300001",
        "0001202508010002",
        "cosmosgroup.ru",
        "15.04.2026",
        "133",
        "29,4%",
        "13,3; 53,1",
        "88,2%",
        "65,7; 96,7",
        "Доп. схема",
        "остаток штата 269",
        "CRI v2.1",
        "изолированным субагентом",
        "9,8",
        "10,6",
        "отложенный",
        "TF-IDF+LR+метаданные",
        "1/27",
        "63/75",
        "синтетических кадрах",
        "имитации PMS",
        "NPV > 0 уже при ΔGRI = 0",
        "одной машине",
        "нормативным контуром",
        "отложенный hold-out",
        "≈ k RU = 0,25 (9,7) • Комб. стресс:",
    ):
        assert req_review in plain_html, f"В presentation.html отсутствует обязательный элемент: {req_review!r}"

    for tok in _presentation_required_metrics_tokens():
        assert tok in plain_html, f"В presentation.html отсутствует ключевая метрика из metrics_summary.json: {tok!r}"

    banned_substrings, banned_regexes = _presentation_banned_tokens()
    for tok in banned_substrings:
        assert tok not in html and tok not in plain_html, (
            f"В presentation.html обнаружен запрещенный устаревший токен: {tok!r}"
        )
    for pattern in banned_regexes:
        assert pattern.search(plain_html) is None, (
            f"В presentation.html обнаружен запрещенный номер: {pattern.pattern}"
        )


def test_root_directory_is_clean_from_temporary_junk() -> None:
    """Проверяет отсутствие временных/пустых мусорных файлов в корневой директории проекта."""
    forbidden_exact = (
        "Amenity",
        "Booked",
        "Prefers",
        "RoomType",
        "Service",
        "out1.pdf",
        "test_natural.pdf",
        "ch1_code.txt",
        "ch2_code.txt",
        "docx_extracted_text.txt",
        "scratch_generator.py",
        "update_full_docx.py",
        "test_math_out.docx",
        "test_math_out.pdf",
        "test_math_out.png",
        "test_table_styling.docx",
        "test_tighten.docx",
        "generate_full_docx.py",
        "generate_pptx.py",
        "generate_presentation_html.py",
        "doc_builder_helpers.py",
        "export_pdf.py",
        "Конкурсная_работа_ИИ_Консьерж_Cosmos_2026.docx",
        "Конкурсная_работа_ИИ_Консьерж_Cosmos_2026.pdf",
        "Презентация_ИИ_Консьерж_Cosmos_2026.pptx",
    )
    for name in forbidden_exact:
        assert not (ROOT_DIR / name).exists(), f"В корневой директории остался лишний/временный файл: {name}"

    root_test_scripts = [p.name for p in ROOT_DIR.glob("test_*.py")]
    assert not root_test_scripts, f"В корневой директории остались временные скрипты: {root_test_scripts}"
    assert not (ROOT_DIR / "tmp").exists(), "В корневой директории осталась временная папка tmp/"
    assert not (ROOT_DIR / "docs" / "superpowers").exists(), "Служебная папка docs/superpowers не должна присутствовать в main"


def test_github_repo_config_and_sensitive_exclusions() -> None:
    """Проверяет наличие конфигов репозитория, перенос скриптов в tools/, версии 1.1.0 и исключения в .gitignore."""
    for fname in (
        ".gitignore",
        "LICENSE",
        "requirements.txt",
        "pyproject.toml",
        "docs/DEVELOPMENT.md",
        ".github/workflows/ci.yml",
        ".github/workflows/pages.yml",
        "tools/generate_full_docx.py",
        "tools/generate_pptx.py",
        "tools/generate_presentation_html.py",
        "tools/doc_builder_helpers.py",
        "tools/export_pdf.py",
        "deliverables/Конкурсная_работа_ИИ_Консьерж_Cosmos_2026.docx",
        "deliverables/Конкурсная_работа_ИИ_Консьерж_Cosmos_2026.pdf",
        "deliverables/Презентация_ИИ_Консьерж_Cosmos_2026.pptx",
    ):
        assert (ROOT_DIR / fname).is_file(), f"Отсутствует файл репозитория: {fname}"

    gitignore = (ROOT_DIR / ".gitignore").read_text(encoding="utf-8")
    for excluded in (
        ".agents/",
        "docs/research/",
        "docs/architecture/",
        "docs/superpowers/",
        ".worktrees/",
        "mvp/artifacts/*.db",
        "__pycache__/",
    ):
        assert excluded in gitignore, f"В .gitignore отсутствует критическое исключение: {excluded!r}"
    for organizer_name in (
        "Согласия_стипендии.pdf",
        "Положение о стипендиальном конкурсе",
        "Номинации и темы для вузов",
        "Приложение 2_Вузы.pdf",
        "Структура презентации_вузы.pdf",
    ):
        assert organizer_name not in gitignore, (
            f"Имя служебного файла организаторов {organizer_name!r} следует держать в .git/info/exclude, а не в .gitignore"
        )

    dev_doc = (ROOT_DIR / "docs" / "DEVELOPMENT.md").read_text(encoding="utf-8")
    assert "пересборка нужна только при изменении" in dev_doc, (
        "В docs/DEVELOPMENT.md нужно уточнить, что готовые PDF/DOCX уже лежат в deliverables/"
    )

    pyproject = (ROOT_DIR / "pyproject.toml").read_text(encoding="utf-8")
    assert 'version = "1.1.0"' in pyproject, "В pyproject.toml ожидается version = \"1.1.0\""
    assert 'requires-python = ">=3.12"' in pyproject, "В pyproject.toml ожидается requires-python = \">=3.12\""

    reqs = [
        ln.strip()
        for ln in (ROOT_DIR / "requirements.txt").read_text(encoding="utf-8").splitlines()
        if ln.strip() and not ln.strip().startswith("#")
    ]
    assert reqs, "requirements.txt не должен быть пустым"
    for req_line in reqs:
        assert "==" in req_line and ">=" not in req_line, (
            f"Зависимость в requirements.txt должна быть зафиксирована через ==: {req_line!r}"
        )

    probe = (
        "import json, sys; from pathlib import Path; "
        "sys.path.insert(0, str(Path('tools').resolve())); "
        "import generate_full_docx, generate_pptx, generate_presentation_html, export_pdf; "
        "print(json.dumps({"
        "'docx': str(generate_full_docx.OUTPUT_DOCX), "
        "'pdf': str(generate_full_docx.OUTPUT_PDF), "
        "'pptx': str(generate_pptx.OUTPUT_PATH), "
        "'html': str(generate_presentation_html.OUTPUT_HTML_PATH), "
        "'export_docx': str(export_pdf.DEFAULT_DOCX), "
        "'export_pdf': str(export_pdf.DEFAULT_PDF)"
        "}))"
    )
    res = subprocess.run(
        [sys.executable, "-c", probe],
        cwd=str(ROOT_DIR),
        capture_output=True,
        text=True,
        check=False,
    )
    assert res.returncode == 0, f"Ошибка импорта tools/*: stdout={res.stdout!r}, stderr={res.stderr!r}"
    paths = json.loads(res.stdout)
    assert Path(paths["docx"]) == DOCX_PATH
    assert Path(paths["pdf"]) == PDF_PATH
    assert Path(paths["pptx"]) == PPTX_PATH
    assert Path(paths["html"]) == HTML_PATH
    assert Path(paths["export_docx"]) == DOCX_PATH
    assert Path(paths["export_pdf"]) == PDF_PATH


def test_readme_and_svg_assets_valid_and_sync_with_metrics() -> None:
    """Проверяет README.md, проектные SVG (viewBox 1200, <title>, <desc>, без script/foreignObject) и метрики."""
    readme_path = ROOT_DIR / "README.md"
    assert readme_path.is_file(), "Отсутствует README.md"
    readme = readme_path.read_text(encoding="utf-8")
    hero_svg = (ROOT_DIR / "assets/readme/hero.svg").read_text(encoding="utf-8")
    pipe_svg = (ROOT_DIR / "assets/readme/pipeline.svg").read_text(encoding="utf-8")

    for svg_rel in ("assets/readme/hero.svg", "assets/readme/pipeline.svg"):
        assert svg_rel in readme, f"README.md не ссылается на {svg_rel}"
        svg_path = ROOT_DIR / svg_rel
        assert svg_path.is_file(), f"Отсутствует SVG-ассет {svg_rel}"
        svg_root = ET.fromstring(svg_path.read_text(encoding="utf-8"))
        vb = svg_root.attrib.get("viewBox", "")
        assert vb.startswith("0 0 1200 "), f"Некорректный viewBox в {svg_rel}: {vb!r}"
        tags = {node.tag.rsplit("}", 1)[-1] for node in svg_root.iter()}
        assert "title" in tags and "desc" in tags, f"В {svg_rel} обязательны <title> и <desc>"
        assert "script" not in tags and "foreignObject" not in tags and "image" not in tags

    assert "https://github.com/kkonstantin08/cosmos-ai-concierge" in readme
    assert "https://kkonstantin08.github.io/cosmos-ai-concierge/" in readme
    assert "holdout_dialogues.json" in readme
    assert "holdout_dataset_75.json" not in readme
    assert "v1.0.0" not in readme
    assert "docs/superpowers/" not in readme
    for req_readme in (
        "actions/workflows/ci.yml/badge.svg",
        "./deliverables/Конкурсная_работа_ИИ_Консьерж_Cosmos_2026.pdf",
        "./deliverables/Презентация_ИИ_Консьерж_Cosmos_2026.pptx",
        "tools/",
        "docs/DEVELOPMENT.md",
        "/api/pms/mock-outage",
        "/api/outbox/process",
        "не для публичного хостинга",
        "v1.1.0",
    ):
        assert req_readme in readme, f"В README.md отсутствует обязательный элемент: {req_readme!r}"
    for _, fname, _ in EXPECTED_FIGURES:
        assert f"mvp/artifacts/figures/{fname}" in readme, f"README.md не встраивает {fname}"

    m = _load_metrics()
    cjm = m["cjm_benchmark"]
    ho = m["holdout_benchmark"]
    ho_v2 = ho["models"]["cri_v2_frozen"]
    ho_lr = ho["models"]["tfidf_logreg"]
    gp = m["guardrails_privacy_benchmark"]
    cv = m["edge_cv_benchmark"]
    fin = m["finance"]
    hvac = fin["hvac_model"]
    lab = fin["drivers"]["labor_and_turnover"]
    s1 = fin["scenarios"]["s1"]
    s2 = fin["scenarios"]["s2"]
    s3 = fin["scenarios"]["s3"]
    combined_assets = f"{readme}\n{hero_svg}\n{pipe_svg}"
    for tok in (
        f"{_fmt_ru(cjm['zone_accuracy_v2_pct'], 0)}%",
        f"{cjm['emergency_caught_v2']}/{cjm['emergency_count']}",
        _fmt_ru(cjm["latency_ms"]["p50"], 2),
        _fmt_ru(cjm["latency_ms"]["p95"], 2),
        ho["frozen_tag"],
        f"{_fmt_ru(ho_v2['zone_accuracy_pct'], 1)}%",
        f"{_fmt_ru(ho_lr['zone_accuracy_pct'], 1)}%",
        f"{gp['passed_cases']}/{gp['total_cases']}",
        _fmt_ru(cv["max_frame_lifetime_ms"], 2),
        _fmt_ru(lab["fte_saved"], 1),
        _fmt_ru(hvac["payback_years"], 1),
        _fmt_ru(s1["capex_mln"], 2),
        _fmt_ru(s2["capex_mln"], 2),
        _fmt_ru(s3["capex_mln"], 2),
        _fmt_band_int_ru(s1["assumption_band"]),
        _fmt_band_int_ru(s2["assumption_band"]),
        _fmt_band_int_ru(s3["assumption_band"]),
        "спроектирован так, чтобы не обрабатывать биометрические",
        "Read-before-Retry (PI)",
        "133 PYTEST",
        "29,4%",
        "13,3; 53,1",
        "88,2%",
        "65,7; 96,7",
        "GigaChat-3.1-Lightning",
        "Доп. схема",
        "остаток штата 269",
        "CRI v2.1",
        "отложенный",
        "TF-IDF + LR + метаданные",
        "1/27",
        "синтетических кадрах",
        "имитации PMS",
        "одной рабочей машине",
        "7 072",
        "+8%",
    ):
        assert tok in combined_assets, f"Отсутствует актуальный токен {tok!r} в README/SVG"

    banned_substrings, banned_regexes = _presentation_banned_tokens()
    for asset_name, asset_txt in (("README.md", readme), ("hero.svg", hero_svg), ("pipeline.svg", pipe_svg)):
        for banned in banned_substrings:
            assert banned not in asset_txt, f"В {asset_name} обнаружен запрещенный устаревший токен: {banned!r}"
        for pattern in banned_regexes:
            assert pattern.search(asset_txt) is None, f"В {asset_name} обнаружен запрещенный номер: {pattern.pattern}"


def test_github_links_present_in_all_deliverables() -> None:
    """Проверяет наличие ссылок на публичный репозиторий GitHub и веб-презентацию в DOCX, PDF, PPTX и HTML."""
    repo_url = "https://github.com/kkonstantin08/cosmos-ai-concierge"
    pages_url = "https://kkonstantin08.github.io/cosmos-ai-concierge/"

    doc_root, _, _, rels_map, _ = _load_docx_xmls()
    docx_full_text = _norm_ws(" ".join(_p_text(p) for p in doc_root.findall(f".//{{{W_NS}}}p")))
    assert repo_url in docx_full_text, "В DOCX отсутствует URL GitHub-репозитория"
    assert pages_url in docx_full_text, "В DOCX отсутствует URL GitHub Pages"
    assert repo_url in rels_map.values(), "В DOCX отсутствует внешняя гиперссылка на GitHub-репозиторий"
    assert pages_url in rels_map.values(), "В DOCX отсутствует внешняя гиперссылка на GitHub Pages"

    pdf_full_text = _norm_ws(" ".join(_load_pdf_pages()))
    assert repo_url in pdf_full_text, "В PDF отсутствует URL GitHub-репозитория"
    assert pages_url in pdf_full_text, "В PDF отсутствует URL GitHub Pages"

    slides, _ = _load_pptx_xmls()
    pptx_text = " ".join(_slide_text(root) for _, root in slides)
    assert repo_url in pptx_text, "В PPTX отсутствует URL GitHub-репозитория"
    assert pages_url in pptx_text, "В PPTX отсутствует URL GitHub Pages"

    html_text = HTML_PATH.read_text(encoding="utf-8")
    assert repo_url in html_text, "В presentation.html отсутствует URL GitHub-репозитория"
    assert pages_url in html_text, "В presentation.html отсутствует URL GitHub Pages"


def test_corrected_research_legal_fias_and_mdp_compliance() -> None:
    """Проверяет исправленные научные, юридические и технические детали в DOCX, PDF, PPTX, HTML, README и SVG."""
    doc_root, _, _, _, _ = _load_docx_xmls()
    docx_full_text = _norm_ws(" ".join(_p_text(p) for p in doc_root.findall(f".//{{{W_NS}}}p")))
    pdf_full_text = _norm_ws(" ".join(_load_pdf_pages()))

    for source_name, txt in (("DOCX", docx_full_text), ("PDF", pdf_full_text)):
        for expected in (
            "08.08.2024 № 233-ФЗ",
            "30.11.2024 № 420-ФЗ",
            "PI — Posting Inquiry",
            "PS — Posting Simple",
            "Изумрудный Лес 143 н.",
            "in Relation to Disconfirmation, Service Quality, and Attribution Based Theories",
            "SABSA",
            "Twait",
            "Csev",
            "Eprior",
            "133",
            "резерв",
        ):
            assert expected in txt, f"В {source_name} отсутствует исправленная формулировка: {expected!r}"

    slides, _ = _load_pptx_xmls()
    pptx_text = " ".join(_slide_text(root) for _, root in slides)
    html_text = HTML_PATH.read_text(encoding="utf-8")
    readme_text = (ROOT_DIR / "README.md").read_text(encoding="utf-8")
    hero_svg = (ROOT_DIR / "assets/readme/hero.svg").read_text(encoding="utf-8")
    pipe_svg = (ROOT_DIR / "assets/readme/pipeline.svg").read_text(encoding="utf-8")

    for name, content in (("PPTX", pptx_text), ("HTML", html_text)):
        assert "143 н." in content, f"В {name} отсутствует исправленный номерной фонд Изумрудный Лес 143 н."
        assert "FIAS PI" in content, f"В {name} отсутствует корректный код FIAS PI"
        assert "133" in content, f"В {name} отсутствует актуальное число автотестов (133)"
        assert "cri-v2-frozen" in content, f"В {name} отсутствует тег заморозки cri-v2-frozen"
        assert "резерв" in content.casefold(), f"В {name} 5-сек. видеосверка должна быть указана как резервная процедура СПиР"

    m = _load_metrics()
    cv_max_ru = _fmt_ru(m["edge_cv_benchmark"]["max_frame_lifetime_ms"], 2)
    cjm_p50_ru = _fmt_ru(m["cjm_benchmark"]["latency_ms"]["p50"], 2)
    cjm_p95_ru = _fmt_ru(m["cjm_benchmark"]["latency_ms"]["p95"], 2)
    s1_int = str(int(round(float(m["finance"]["scenarios"]["s1"]["npv_3y_mln"]))))
    s3_int = str(int(round(float(m["finance"]["scenarios"]["s3"]["npv_3y_mln"]))))
    assert s1_int in hero_svg and s3_int in hero_svg
    assert "133 PYTEST" in hero_svg
    assert cv_max_ru in pipe_svg
    assert cjm_p50_ru in pipe_svg and cjm_p95_ru in pipe_svg
    assert s1_int in pipe_svg and s3_int in pipe_svg
    assert "Outbox &amp; FIAS PI" in pipe_svg
    assert "FIAS PI" in readme_text
    assert "133" in readme_text
    assert "cri-v2-frozen" in readme_text





