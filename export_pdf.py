"""Экспорт .docx в .pdf через Microsoft Word (macOS AppleScript)."""

from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

DEFAULT_DOCX = "Конкурсная_работа_ИИ_Консьерж_Cosmos_2026.docx"
DEFAULT_PDF = "Конкурсная_работа_ИИ_Консьерж_Cosmos_2026.pdf"


def export_docx_to_pdf(
    docx_path: str | Path = DEFAULT_DOCX,
    pdf_path: str | Path = DEFAULT_PDF,
) -> Path:
    """Конвертирует файл .docx в .pdf средствами Microsoft Word и возвращает путь к PDF."""
    abs_docx = Path(os.path.abspath(str(docx_path)))
    abs_pdf = Path(os.path.abspath(str(pdf_path)))

    if not abs_docx.exists():
        raise FileNotFoundError(f"Не найден входной файл DOCX: {abs_docx}")

    if abs_pdf.exists():
        abs_pdf.unlink()

    docx_posix = str(abs_docx).replace('"', '\\"')
    pdf_posix = str(abs_pdf).replace('"', '\\"')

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
        raise RuntimeError(
            f"Ошибка экспорта PDF через Microsoft Word (code={res.returncode}): "
            f"stdout={res.stdout!r}, stderr={res.stderr!r}"
        )

    if not abs_pdf.exists() or abs_pdf.stat().st_size == 0:
        raise RuntimeError(f"Microsoft Word завершился без ошибки, но файл {abs_pdf} не создан.")

    return abs_pdf


def main() -> int:
    docx_arg = sys.argv[1] if len(sys.argv) > 1 else DEFAULT_DOCX
    pdf_arg = sys.argv[2] if len(sys.argv) > 2 else DEFAULT_PDF
    out = export_docx_to_pdf(docx_arg, pdf_arg)
    print(f"PDF exported successfully: {out} ({out.stat().st_size} bytes)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
