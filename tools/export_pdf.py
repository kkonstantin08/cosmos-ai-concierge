"""Экспорт .docx в .pdf через Microsoft Word (macOS AppleScript)."""

from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent.parent
DELIVERABLES_DIR = ROOT_DIR / "deliverables"
DEFAULT_DOCX = DELIVERABLES_DIR / "Конкурсная_работа_ИИ_Консьерж_Cosmos_2026.docx"
DEFAULT_PDF = DELIVERABLES_DIR / "Конкурсная_работа_ИИ_Консьерж_Cosmos_2026.pdf"


def export_docx_to_pdf(
    docx_path: str | Path = DEFAULT_DOCX,
    pdf_path: str | Path = DEFAULT_PDF,
) -> Path:
    """Конвертирует файл .docx в .pdf средствами Microsoft Word и возвращает путь к PDF."""
    abs_docx = Path(os.path.abspath(str(docx_path)))
    abs_pdf = Path(os.path.abspath(str(pdf_path)))

    if not abs_docx.exists():
        raise FileNotFoundError(f"Не найден входной файл DOCX: {abs_docx}")

    abs_pdf.parent.mkdir(parents=True, exist_ok=True)
    tmp_pdf = abs_pdf.with_name(f".{abs_pdf.stem}.tmp{abs_pdf.suffix}")
    if tmp_pdf.exists():
        tmp_pdf.unlink()

    docx_posix = str(abs_docx).replace('"', '\\"')
    pdf_posix = str(tmp_pdf).replace('"', '\\"')

    script = f'''
with timeout of 120 seconds
    tell application "Microsoft Word"
        set openedDoc to open file name POSIX file "{docx_posix}"
        save as openedDoc file name "{pdf_posix}" file format format PDF
        close openedDoc saving no
    end tell
end timeout
'''

    res = subprocess.run(["osascript", "-e", script], capture_output=True, text=True)
    if res.returncode != 0:
        if tmp_pdf.exists():
            tmp_pdf.unlink()
        raise RuntimeError(
            f"Ошибка экспорта PDF через Microsoft Word (code={res.returncode}): "
            f"stdout={res.stdout!r}, stderr={res.stderr!r}"
        )

    if not tmp_pdf.exists() or tmp_pdf.stat().st_size == 0:
        raise RuntimeError(f"Microsoft Word завершился без ошибки, но файл {tmp_pdf} не создан.")

    tmp_pdf.replace(abs_pdf)
    return abs_pdf


def main() -> int:
    docx_arg = sys.argv[1] if len(sys.argv) > 1 else DEFAULT_DOCX
    pdf_arg = sys.argv[2] if len(sys.argv) > 2 else DEFAULT_PDF
    out = export_docx_to_pdf(docx_arg, pdf_arg)
    print(f"PDF exported successfully: {out} ({out.stat().st_size} bytes)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
