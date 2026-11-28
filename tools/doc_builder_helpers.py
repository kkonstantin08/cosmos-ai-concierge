"""Вспомогательные функции генерации .docx по ГОСТ 7.32-2017 и Приложению № 2."""

from __future__ import annotations

import html
from pathlib import Path
from typing import Iterable, Sequence

import docx
from docx.enum.table import WD_ALIGN_VERTICAL, WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement, parse_xml
from docx.oxml.ns import nsdecls, qn
from docx.shared import Mm, Pt, RGBColor

W_NS = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
M_NS = "http://schemas.openxmlformats.org/officeDocument/2006/math"

MAX_TEXT_WIDTH_DXA = 9639  # 170 мм (210 - 25 - 15) = 9637.8 dxa

CANONICAL_TBLPR_ORDER = {
    "tblStyle": 1,
    "tblpPr": 2,
    "tblOverlap": 3,
    "bidiVisual": 4,
    "tblStyleRowBandSize": 5,
    "tblStyleColBandSize": 6,
    "tblW": 7,
    "jc": 8,
    "tblCellSpacing": 9,
    "tblInd": 10,
    "tblBorders": 11,
    "shd": 12,
    "tblLayout": 13,
    "tblCellMar": 14,
    "tblLook": 15,
    "tblCaption": 16,
    "tblDescription": 17,
}

CANONICAL_TRPR_ORDER = {
    "cnfStyle": 1,
    "divId": 2,
    "gridBefore": 3,
    "gridAfter": 4,
    "wBefore": 5,
    "wAfter": 6,
    "cantSplit": 7,
    "trHeight": 8,
    "tblHeader": 9,
    "tblCellSpacing": 10,
    "jc": 11,
    "hidden": 12,
}


def mm_to_dxa(mm_val: float) -> int:
    """Преобразует миллиметры в целые dxa (twips)."""
    return int(round(mm_val * 1440.0 / 25.4))


def clean_tbl_pr(tblPr: OxmlElement) -> None:
    """Сортирует дочерние элементы w:tblPr в каноническом порядке ECMA-376."""
    children = list(tblPr)
    for c in children:
        tblPr.remove(c)
    children.sort(key=lambda elem: CANONICAL_TBLPR_ORDER.get(elem.tag.split("}")[-1], 99))
    for c in children:
        tblPr.append(c)


def clean_tr_pr(trPr: OxmlElement) -> None:
    """Сортирует дочерние элементы w:trPr в каноническом порядке ECMA-376."""
    children = list(trPr)
    for c in children:
        trPr.remove(c)
    children.sort(key=lambda elem: CANONICAL_TRPR_ORDER.get(elem.tag.split("}")[-1], 99))
    for c in children:
        trPr.append(c)


def set_rfonts_times_new_roman(rFonts_el: OxmlElement) -> None:
    """Заменяет все атрибуты шрифта (включая theme) на Times New Roman."""
    for attr in list(rFonts_el.attrib):
        del rFonts_el.attrib[attr]
    rFonts_el.set(qn("w:ascii"), "Times New Roman")
    rFonts_el.set(qn("w:hAnsi"), "Times New Roman")
    rFonts_el.set(qn("w:cs"), "Times New Roman")
    rFonts_el.set(qn("w:eastAsia"), "Times New Roman")


def apply_run_formatting(
    run,
    *,
    size: float = 12.0,
    bold: bool = False,
    italic: bool = False,
    color: RGBColor = RGBColor(0, 0, 0),
    subscript: bool = False,
    superscript: bool = False,
) -> None:
    """Применяет Times New Roman, точный кегль и цвет ко всем слотам OpenXML run."""
    if bold:
        run.bold = True
    if italic:
        run.italic = True
    run.font.name = "Times New Roman"
    run.font.size = Pt(size)
    run.font.color.rgb = color
    if subscript:
        run.font.subscript = True
    if superscript:
        run.font.superscript = True

    rPr = run._r.get_or_add_rPr()
    rFonts = rPr.find(qn("w:rFonts"))
    if rFonts is None:
        rFonts = OxmlElement("w:rFonts")
        rPr.insert(0, rFonts)
    set_rfonts_times_new_roman(rFonts)

    sz_val = str(int(round(size * 2)))
    for tag in ("w:sz", "w:szCs"):
        el = rPr.find(qn(tag))
        if el is None:
            el = OxmlElement(tag)
            rPr.append(el)
        el.set(qn("w:val"), sz_val)


def normalize_styles_xml(doc: docx.Document) -> None:
    """Нормализует styles.xml: Times New Roman, 12 pt, интервал 1,0 (w:line=240) и ru-RU."""
    styles_el = doc.styles.element

    # 1. Настройка w:docDefaults
    doc_defaults = styles_el.find(qn("w:docDefaults"))
    if doc_defaults is None:
        doc_defaults = OxmlElement("w:docDefaults")
        styles_el.insert(0, doc_defaults)

    rPrDef = doc_defaults.find(qn("w:rPrDefault"))
    if rPrDef is None:
        rPrDef = OxmlElement("w:rPrDefault")
        doc_defaults.insert(0, rPrDef)
    rPr = rPrDef.find(qn("w:rPr"))
    if rPr is None:
        rPr = OxmlElement("w:rPr")
        rPrDef.append(rPr)

    rFonts = rPr.find(qn("w:rFonts"))
    if rFonts is None:
        rFonts = OxmlElement("w:rFonts")
        rPr.insert(0, rFonts)
    set_rfonts_times_new_roman(rFonts)

    for tag in ("w:sz", "w:szCs"):
        el = rPr.find(qn(tag))
        if el is None:
            el = OxmlElement(tag)
            rPr.append(el)
        el.set(qn("w:val"), "24")

    lang = rPr.find(qn("w:lang"))
    if lang is None:
        lang = OxmlElement("w:lang")
        rPr.append(lang)
    lang.set(qn("w:val"), "ru-RU")
    lang.set(qn("w:eastAsia"), "ru-RU")

    pPrDef = doc_defaults.find(qn("w:pPrDefault"))
    if pPrDef is None:
        pPrDef = OxmlElement("w:pPrDefault")
        doc_defaults.append(pPrDef)
    pPr = pPrDef.find(qn("w:pPr"))
    if pPr is None:
        pPr = OxmlElement("w:pPr")
        pPrDef.append(pPr)
    sp = pPr.find(qn("w:spacing"))
    if sp is None:
        sp = OxmlElement("w:spacing")
        pPr.append(sp)
    sp.set(qn("w:before"), "0")
    sp.set(qn("w:after"), "0")
    sp.set(qn("w:line"), "240")
    sp.set(qn("w:lineRule"), "auto")

    # 2. Глобальная зачистка всех встроенных стилей (rFonts и spacing)
    for rf in styles_el.findall(f".//{{{W_NS}}}rFonts"):
        set_rfonts_times_new_roman(rf)

    for s_el in styles_el.findall(f".//{{{W_NS}}}spacing"):
        line_val = s_el.get(qn("w:line"))
        line_rule = s_el.get(qn("w:lineRule"))
        if line_val is not None and (line_rule is None or line_rule == "auto"):
            s_el.set(qn("w:line"), "240")

    # 3. Явная фиксация стиля Normal
    normal_style = doc.styles["Normal"]
    normal_style.font.name = "Times New Roman"
    normal_style.font.size = Pt(12)
    normal_style.font.color.rgb = RGBColor(0, 0, 0)
    normal_style.paragraph_format.line_spacing = 1.0
    normal_style.paragraph_format.space_before = Pt(0)
    normal_style.paragraph_format.space_after = Pt(0)

    n_el = normal_style.element
    n_rPr = n_el.find(qn("w:rPr"))
    if n_rPr is None:
        n_rPr = OxmlElement("w:rPr")
        n_el.append(n_rPr)
    n_rf = n_rPr.find(qn("w:rFonts"))
    if n_rf is None:
        n_rf = OxmlElement("w:rFonts")
        n_rPr.insert(0, n_rf)
    set_rfonts_times_new_roman(n_rf)
    for tag in ("w:sz", "w:szCs"):
        el = n_rPr.find(qn(tag))
        if el is None:
            el = OxmlElement(tag)
            n_rPr.append(el)
        el.set(qn("w:val"), "24")
    n_lang = n_rPr.find(qn("w:lang"))
    if n_lang is None:
        n_lang = OxmlElement("w:lang")
        n_rPr.append(n_lang)
    n_lang.set(qn("w:val"), "ru-RU")

    n_pPr = n_el.find(qn("w:pPr"))
    if n_pPr is None:
        n_pPr = OxmlElement("w:pPr")
        n_el.append(n_pPr)
    n_sp = n_pPr.find(qn("w:spacing"))
    if n_sp is None:
        n_sp = OxmlElement("w:spacing")
        n_pPr.append(n_sp)
    n_sp.set(qn("w:before"), "0")
    n_sp.set(qn("w:after"), "0")
    n_sp.set(qn("w:line"), "240")
    n_sp.set(qn("w:lineRule"), "auto")


def set_table_exact_widths(table, col_widths_mm: Sequence[float]) -> None:
    """Устанавливает точные ширины в dxa для tblW, tblGrid и всех tcW (сумма <= 9639 dxa)."""
    dxa_widths = [mm_to_dxa(w) for w in col_widths_mm]
    total_dxa = sum(dxa_widths)
    if total_dxa > MAX_TEXT_WIDTH_DXA:
        raise ValueError(
            f"Ширина таблицы {total_dxa} dxa превышает ширину текстового поля {MAX_TEXT_WIDTH_DXA} dxa"
        )

    table.autofit = False
    tbl = table._tbl
    tblPr = tbl.tblPr

    tblW = tblPr.find(qn("w:tblW"))
    if tblW is None:
        tblW = OxmlElement("w:tblW")
        tblPr.append(tblW)
    tblW.set(qn("w:w"), str(total_dxa))
    tblW.set(qn("w:type"), "dxa")

    tblLayout = tblPr.find(qn("w:tblLayout"))
    if tblLayout is None:
        tblLayout = OxmlElement("w:tblLayout")
        tblPr.append(tblLayout)
    tblLayout.set(qn("w:type"), "fixed")

    clean_tbl_pr(tblPr)

    tblGrid = tbl.find(qn("w:tblGrid"))
    if tblGrid is None:
        tblGrid = OxmlElement("w:tblGrid")
        tbl.insert(1, tblGrid)
    for child in list(tblGrid):
        tblGrid.remove(child)
    for w_dxa in dxa_widths:
        gc = OxmlElement("w:gridCol")
        gc.set(qn("w:w"), str(w_dxa))
        tblGrid.append(gc)

    for row in table.rows:
        if len(row.cells) != len(dxa_widths):
            raise ValueError(
                f"Число ячеек в строке ({len(row.cells)}) не совпадает с числом колонок ({len(dxa_widths)})"
            )
        for j, cell in enumerate(row.cells):
            tcPr = cell._tc.get_or_add_tcPr()
            tcW = tcPr.find(qn("w:tcW"))
            if tcW is None:
                tcW = OxmlElement("w:tcW")
                tcPr.insert(0, tcW)
            tcW.set(qn("w:w"), str(dxa_widths[j]))
            tcW.set(qn("w:type"), "dxa")


def add_hyperlink_to_cell(
    cell,
    text: str,
    anchor: str,
    bold: bool = False,
    italic: bool = False,
    size: float = 12.0,
    align: WD_ALIGN_PARAGRAPH = WD_ALIGN_PARAGRAPH.LEFT,
) -> None:
    """Добавляет гиперссылку в ячейку СОДЕРЖАНИЕ (строго Times New Roman, 12 pt, интервал 1,0)."""
    cell.text = ""
    p = cell.paragraphs[0]
    p.alignment = align
    p.paragraph_format.line_spacing = 1.0
    p.paragraph_format.space_before = Pt(1)
    p.paragraph_format.space_after = Pt(1)

    for child in list(p._p):
        if child.tag.endswith("}r"):
            p._p.remove(child)

    sz_val = str(int(round(size * 2)))
    hyperlink = parse_xml(f'<w:hyperlink {nsdecls("w")} w:anchor="{anchor}" w:history="1"/>')
    r = parse_xml(f'<w:r {nsdecls("w")}/>')
    rPr = parse_xml(f'<w:rPr {nsdecls("w")}/>')
    rPr.append(
        parse_xml(
            f'<w:rFonts {nsdecls("w")} '
            f'w:ascii="Times New Roman" w:hAnsi="Times New Roman" '
            f'w:cs="Times New Roman" w:eastAsia="Times New Roman"/>'
        )
    )
    rPr.append(parse_xml(f'<w:sz {nsdecls("w")} w:val="{sz_val}"/>'))
    rPr.append(parse_xml(f'<w:szCs {nsdecls("w")} w:val="{sz_val}"/>'))
    if bold:
        rPr.append(parse_xml(f'<w:b {nsdecls("w")}/>'))
    if italic:
        rPr.append(parse_xml(f'<w:i {nsdecls("w")}/>'))
    rPr.append(parse_xml(f'<w:color {nsdecls("w")} w:val="000000"/>'))

    t = parse_xml(f'<w:t {nsdecls("w")} xml:space="preserve">{html.escape(text)}</w:t>')
    r.append(rPr)
    r.append(t)
    hyperlink.append(r)
    p._p.append(hyperlink)
    cell.vertical_alignment = WD_ALIGN_VERTICAL.CENTER


def add_external_hyperlink_to_paragraph(
    p,
    text: str,
    url: str,
    size: float = 12.0,
    bold: bool = False,
    italic: bool = False,
    color_hex: str = "003366",
    underline: bool = True,
) -> None:
    """Добавляет внешнюю кликабельную гиперссылку в абзац (строго Times New Roman, 12 pt)."""
    part = p.part
    r_id = part.relate_to(url, docx.opc.constants.RELATIONSHIP_TYPE.HYPERLINK, is_external=True)
    sz_val = str(int(round(size * 2)))
    hyperlink = parse_xml(f'<w:hyperlink {nsdecls("w", "r")} r:id="{r_id}" w:history="1"/>')
    r = parse_xml(f'<w:r {nsdecls("w")}/>')
    rPr = parse_xml(f'<w:rPr {nsdecls("w")}/>')
    rPr.append(
        parse_xml(
            f'<w:rFonts {nsdecls("w")} '
            f'w:ascii="Times New Roman" w:hAnsi="Times New Roman" '
            f'w:cs="Times New Roman" w:eastAsia="Times New Roman"/>'
        )
    )
    rPr.append(parse_xml(f'<w:sz {nsdecls("w")} w:val="{sz_val}"/>'))
    rPr.append(parse_xml(f'<w:szCs {nsdecls("w")} w:val="{sz_val}"/>'))
    if bold:
        rPr.append(parse_xml(f'<w:b {nsdecls("w")}/>'))
    if italic:
        rPr.append(parse_xml(f'<w:i {nsdecls("w")}/>'))
    if underline:
        rPr.append(parse_xml(f'<w:u {nsdecls("w")} w:val="single"/>'))
    rPr.append(parse_xml(f'<w:color {nsdecls("w")} w:val="{color_hex}"/>'))

    t = parse_xml(f'<w:t {nsdecls("w")} xml:space="preserve">{html.escape(text)}</w:t>')
    r.append(rPr)
    r.append(t)
    hyperlink.append(r)
    p._p.append(hyperlink)


def add_bookmark_to_paragraph(p, name: str, b_id: int) -> None:
    """Оборачивает абзац закладкой OpenXML для переходов из СОДЕРЖАНИЕ."""
    start = parse_xml(f'<w:bookmarkStart {nsdecls("w")} w:id="{b_id}" w:name="{name}"/>')
    end = parse_xml(f'<w:bookmarkEnd {nsdecls("w")} w:id="{b_id}"/>')
    pPr = p._p.pPr
    if pPr is not None:
        idx = list(p._p).index(pPr)
        p._p.insert(idx + 1, start)
    else:
        p._p.insert(0, start)
    p._p.append(end)


def _inject_omml_rpr(math_elem: OxmlElement) -> None:
    """Добавляет <w:rPr> (Times New Roman 12 pt) в каждый <m:r> внутри OMML-формулы."""
    for mr in math_elem.findall(f".//{{{M_NS}}}r"):
        if mr.find(f"{{{W_NS}}}rPr") is not None:
            continue
        w_rPr = parse_xml(
            f'<w:rPr {nsdecls("w")}>'
            f'<w:rFonts w:ascii="Times New Roman" w:hAnsi="Times New Roman" '
            f'w:cs="Times New Roman" w:eastAsia="Times New Roman"/>'
            f'<w:sz w:val="24"/>'
            f'<w:szCs w:val="24"/>'
            f'</w:rPr>'
        )
        m_rPr = mr.find(f"{{{M_NS}}}rPr")
        if m_rPr is not None:
            idx = list(mr).index(m_rPr)
            mr.insert(idx + 1, w_rPr)
        else:
            mr.insert(0, w_rPr)


def create_docx(filename: str = "Конкурсная_работа_ИИ_Консьерж_Cosmos_2026.docx"):
    """Создает и настраивает объект Document и возвращает кортеж строительных хелперов."""
    del filename  # Имя файла задается при doc.save(...) в вызывающем скрипте.
    doc = docx.Document()
    normalize_styles_xml(doc)

    # Параметры страницы А4 с полями ГОСТ 7.32-2017 (текстовое поле 170 мм)
    section = doc.sections[0]
    section.page_width = Mm(210)
    section.page_height = Mm(297)
    section.top_margin = Mm(20)
    section.bottom_margin = Mm(20)
    section.left_margin = Mm(25)
    section.right_margin = Mm(15)
    section.different_first_page_header_footer = True

    # Нижний колонтитул с нумерацией страниц (со 2-го листа, Times New Roman 12 pt)
    footer = section.footer
    f_p = footer.paragraphs[0]
    f_p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    f_p.paragraph_format.line_spacing = 1.0
    f_p.paragraph_format.space_before = Pt(0)
    f_p.paragraph_format.space_after = Pt(0)
    f_run = f_p.add_run()
    apply_run_formatting(f_run, size=12.0, bold=False, color=RGBColor(0, 0, 0))

    fldChar1 = OxmlElement("w:fldChar")
    fldChar1.set(qn("w:fldCharType"), "begin")
    instrText = OxmlElement("w:instrText")
    instrText.set(qn("xml:space"), "preserve")
    instrText.text = "PAGE"
    fldChar2 = OxmlElement("w:fldChar")
    fldChar2.set(qn("w:fldCharType"), "separate")
    fldChar3 = OxmlElement("w:fldChar")
    fldChar3.set(qn("w:fldCharType"), "end")
    f_run._r.append(fldChar1)
    f_run._r.append(instrText)
    f_run._r.append(fldChar2)
    f_run._r.append(fldChar3)

    def add_p(
        text: str = "",
        align: WD_ALIGN_PARAGRAPH = WD_ALIGN_PARAGRAPH.JUSTIFY,
        bold: bool = False,
        italic: bool = False,
        size: float = 12.0,
        space_before: float = 0.0,
        space_after: float = 1.5,
        indent: float = 0.0,
        color: RGBColor = RGBColor(0, 0, 0),
        runs: Iterable | None = None,
        page_break_before: bool = False,
        keep_with_next: bool = False,
    ):
        p = doc.add_paragraph()
        p.alignment = align
        p.paragraph_format.line_spacing = 1.0
        p.paragraph_format.space_before = Pt(space_before)
        p.paragraph_format.space_after = Pt(space_after)
        if page_break_before:
            p.paragraph_format.page_break_before = True
        if keep_with_next:
            p.paragraph_format.keep_with_next = True
        if indent > 0:
            p.paragraph_format.first_line_indent = Mm(indent)
        if runs is not None:
            for r_spec in runs:
                if isinstance(r_spec, str):
                    r_text = r_spec
                    r_bold = False
                    r_italic = False
                    r_sub = False
                    r_sup = False
                    r_size = size
                else:
                    r_text = r_spec[0]
                    r_bold = bool(r_spec[1]) if len(r_spec) > 1 else False
                    r_italic = bool(r_spec[2]) if len(r_spec) > 2 else False
                    r_sub = bool(r_spec[3]) if len(r_spec) > 3 else False
                    r_sup = bool(r_spec[4]) if len(r_spec) > 4 else False
                    r_size = float(r_spec[5]) if len(r_spec) > 5 else size
                run = p.add_run(r_text)
                apply_run_formatting(
                    run,
                    size=r_size,
                    bold=r_bold,
                    italic=r_italic,
                    color=color,
                    subscript=r_sub,
                    superscript=r_sup,
                )
        else:
            run = p.add_run(text)
            apply_run_formatting(run, size=size, bold=bold, italic=italic, color=color)
        return p

    def add_heading_1(
        text: str,
        bookmark_name: str | None = None,
        bookmark_id: int | None = None,
        page_break_before: bool = False,
        space_before: float = 4.0,
        space_after: float = 4.0,
    ):
        p = add_p(
            text,
            align=WD_ALIGN_PARAGRAPH.CENTER,
            bold=True,
            size=12.0,
            space_before=space_before,
            space_after=space_after,
            page_break_before=page_break_before,
            keep_with_next=True,
        )
        if bookmark_name and bookmark_id is not None:
            add_bookmark_to_paragraph(p, bookmark_name, bookmark_id)
        return p

    def add_heading_2(
        text: str,
        bookmark_name: str | None = None,
        bookmark_id: int | None = None,
        space_before: float = 5.0,
        space_after: float = 2.0,
    ):
        p = add_p(
            text,
            align=WD_ALIGN_PARAGRAPH.LEFT,
            bold=True,
            size=12.0,
            space_before=space_before,
            space_after=space_after,
            indent=12.5,
            keep_with_next=True,
        )
        if bookmark_name and bookmark_id is not None:
            add_bookmark_to_paragraph(p, bookmark_name, bookmark_id)
        return p

    def add_table_caption(num: int, title: str, space_before: float = 4.0, space_after: float = 1.5):
        return add_p(
            f"Таблица {num} — {title}",
            align=WD_ALIGN_PARAGRAPH.LEFT,
            bold=False,
            italic=False,
            size=12.0,
            space_before=space_before,
            space_after=space_after,
            indent=0.0,
            keep_with_next=True,
        )

    def add_figure_with_caption(
        img_path: str | Path,
        num: int,
        caption: str,
        width_mm: float = 164.0,
        space_before: float = 3.0,
        space_after: float = 3.0,
    ):
        p_img = doc.add_paragraph()
        p_img.alignment = WD_ALIGN_PARAGRAPH.CENTER
        p_img.paragraph_format.line_spacing = 1.0
        p_img.paragraph_format.space_before = Pt(space_before)
        p_img.paragraph_format.space_after = Pt(1.5)
        p_img.paragraph_format.keep_with_next = True
        run_img = p_img.add_run()
        apply_run_formatting(run_img, size=12.0)
        run_img.add_picture(str(img_path), width=Mm(width_mm))

        p_cap = add_p(
            f"Рисунок {num} — {caption}",
            align=WD_ALIGN_PARAGRAPH.CENTER,
            bold=False,
            italic=False,
            size=12.0,
            space_before=0.0,
            space_after=space_after,
            indent=0.0,
        )
        return p_img, p_cap

    def add_gost_formula_table(omml_body_xml: str, formula_num: int | None = None):
        """Вставляет выключную OMML-формулу в 2-колоночную невидимую таблицу шириной 170 мм."""
        tbl = doc.add_table(rows=1, cols=2)
        tbl.alignment = WD_TABLE_ALIGNMENT.CENTER

        tblPr = tbl._tbl.tblPr
        borders = parse_xml(
            f'<w:tblBorders {nsdecls("w")}>'
            f'<w:top w:val="none"/><w:left w:val="none"/><w:bottom w:val="none"/>'
            f'<w:right w:val="none"/><w:insideH w:val="none"/><w:insideV w:val="none"/>'
            f'</w:tblBorders>'
        )
        cell_mar = parse_xml(
            f'<w:tblCellMar {nsdecls("w")}>'
            f'<w:top w:w="30" w:type="dxa"/><w:bottom w:w="30" w:type="dxa"/>'
            f'<w:left w:w="0" w:type="dxa"/><w:right w:w="0" w:type="dxa"/>'
            f'</w:tblCellMar>'
        )
        tblPr.append(borders)
        tblPr.append(cell_mar)
        set_table_exact_widths(tbl, [152.0, 18.0])

        row = tbl.rows[0]
        c1, c2 = row.cells[0], row.cells[1]

        p1 = c1.paragraphs[0]
        p1.alignment = WD_ALIGN_PARAGRAPH.CENTER
        p1.paragraph_format.line_spacing = 1.0
        p1.paragraph_format.space_before = Pt(1)
        p1.paragraph_format.space_after = Pt(1)
        math_xml = (
            f'<m:oMath xmlns:m="{M_NS}" xmlns:w="{W_NS}">'
            f"{omml_body_xml}"
            f"</m:oMath>"
        )
        elem = parse_xml(math_xml)
        _inject_omml_rpr(elem)
        p1._p.append(elem)
        c1.vertical_alignment = WD_ALIGN_VERTICAL.CENTER

        p2 = c2.paragraphs[0]
        p2.alignment = WD_ALIGN_PARAGRAPH.RIGHT
        p2.paragraph_format.line_spacing = 1.0
        p2.paragraph_format.space_before = Pt(1)
        p2.paragraph_format.space_after = Pt(1)
        if formula_num is not None:
            run_num = p2.add_run(f"({formula_num})")
            apply_run_formatting(run_num, size=12.0, bold=False)
        c2.vertical_alignment = WD_ALIGN_VERTICAL.CENTER

        trPr = row._tr.get_or_add_trPr()
        trPr.append(parse_xml(f'<w:cantSplit {nsdecls("w")}/>'))
        clean_tr_pr(trPr)
        return tbl

    def style_cell(
        cell,
        text: str,
        bold: bool = False,
        italic: bool = False,
        size: float = 10.0,
        align: WD_ALIGN_PARAGRAPH = WD_ALIGN_PARAGRAPH.LEFT,
        bg_hex: str | None = None,
    ) -> None:
        cell.text = ""
        p = cell.paragraphs[0]
        p.alignment = align
        p.paragraph_format.line_spacing = 1.0
        p.paragraph_format.space_before = Pt(1)
        p.paragraph_format.space_after = Pt(1)
        run = p.add_run(text)
        apply_run_formatting(run, size=size, bold=bold, italic=italic)
        if bg_hex:
            shading_elm = parse_xml(f'<w:shd {nsdecls("w")} w:fill="{bg_hex}"/>')
            cell._tc.get_or_add_tcPr().append(shading_elm)
        cell.vertical_alignment = WD_ALIGN_VERTICAL.CENTER

    def set_table_borders(table, color_hex: str = "FFFFFF", col_widths_mm: Sequence[float] | None = None) -> None:
        tblPr = table._tbl.tblPr
        cell_mar = parse_xml(
            f'<w:tblCellMar {nsdecls("w")}>'
            f'<w:top w:w="50" w:type="dxa"/><w:left w:w="80" w:type="dxa"/>'
            f'<w:bottom w:w="50" w:type="dxa"/><w:right w:w="80" w:type="dxa"/>'
            f'</w:tblCellMar>'
        )
        borders = parse_xml(
            f'<w:tblBorders {nsdecls("w")}>'
            f'<w:top w:val="single" w:sz="4" w:space="0" w:color="{color_hex}"/>'
            f'<w:bottom w:val="single" w:sz="4" w:space="0" w:color="{color_hex}"/>'
            f'<w:insideH w:val="single" w:sz="4" w:space="0" w:color="{color_hex}"/>'
            f'<w:insideV w:val="single" w:sz="4" w:space="0" w:color="{color_hex}"/>'
            f'<w:left w:val="single" w:sz="4" w:space="0" w:color="{color_hex}"/>'
            f'<w:right w:val="single" w:sz="4" w:space="0" w:color="{color_hex}"/>'
            f'</w:tblBorders>'
        )
        tblPr.append(borders)
        tblPr.append(cell_mar)
        if col_widths_mm is not None:
            set_table_exact_widths(table, col_widths_mm)
        else:
            clean_tbl_pr(tblPr)

        for row in table.rows:
            trPr = row._tr.get_or_add_trPr()
            trPr.append(parse_xml(f'<w:cantSplit {nsdecls("w")}/>'))
            clean_tr_pr(trPr)

    def style_table_gost(
        table,
        col_widths_mm: Sequence[float],
        custom_header_bg: str = "F2F4F7",
        zebra: bool = True,
        border_style: str = "gost",
    ) -> None:
        """Применяет академический стиль ГОСТ 7.32-2017 с точными ширинами <= 170 мм."""
        table.alignment = WD_TABLE_ALIGNMENT.CENTER
        tblPr = table._tbl.tblPr

        if border_style == "gost":
            borders = parse_xml(
                f'<w:tblBorders {nsdecls("w")}>'
                f'<w:top w:val="single" w:sz="8" w:space="0" w:color="333333"/>'
                f'<w:bottom w:val="single" w:sz="8" w:space="0" w:color="333333"/>'
                f'<w:insideH w:val="single" w:sz="4" w:space="0" w:color="E0E0E0"/>'
                f'<w:insideV w:val="none"/>'
                f'<w:left w:val="none"/>'
                f'<w:right w:val="none"/>'
                f'</w:tblBorders>'
            )
        elif border_style == "box":
            borders = parse_xml(
                f'<w:tblBorders {nsdecls("w")}>'
                f'<w:top w:val="single" w:sz="4" w:space="0" w:color="D0D5DD"/>'
                f'<w:bottom w:val="single" w:sz="4" w:space="0" w:color="D0D5DD"/>'
                f'<w:insideH w:val="single" w:sz="4" w:space="0" w:color="E0E0E0"/>'
                f'<w:insideV w:val="single" w:sz="4" w:space="0" w:color="E0E0E0"/>'
                f'<w:left w:val="single" w:sz="4" w:space="0" w:color="D0D5DD"/>'
                f'<w:right w:val="single" w:sz="4" w:space="0" w:color="D0D5DD"/>'
                f'</w:tblBorders>'
            )
        else:
            borders = parse_xml(f'<w:tblBorders {nsdecls("w")}/>')

        cell_mar = parse_xml(
            f'<w:tblCellMar {nsdecls("w")}>'
            f'<w:top w:w="70" w:type="dxa"/><w:left w:w="100" w:type="dxa"/>'
            f'<w:bottom w:w="70" w:type="dxa"/><w:right w:w="100" w:type="dxa"/>'
            f'</w:tblCellMar>'
        )

        tblPr.append(borders)
        tblPr.append(cell_mar)
        set_table_exact_widths(table, col_widths_mm)

        for i, row in enumerate(table.rows):
            trPr = row._tr.get_or_add_trPr()
            trPr.append(parse_xml(f'<w:cantSplit {nsdecls("w")}/>'))
            if i == 0:
                trPr.append(parse_xml(f'<w:tblHeader {nsdecls("w")}/>'))
            clean_tr_pr(trPr)

            if zebra:
                bg_color = custom_header_bg if i == 0 else ("FFFFFF" if i % 2 == 1 else "FAF9F8")
                for cell in row.cells:
                    shd = parse_xml(f'<w:shd {nsdecls("w")} w:fill="{bg_color}"/>')
                    cell._tc.get_or_add_tcPr().append(shd)

    return (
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
        add_hyperlink_to_cell,
    )
