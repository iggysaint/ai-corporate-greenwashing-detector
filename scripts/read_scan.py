"""Read a scanned PDF report once and store its text for the app.

    python scripts/read_scan.py report.pdf app/scans/unil_2025.txt

Needs the free tools Tesseract and Poppler (`pdftoppm`) on the PATH. The app itself doesn't use them. Before adding the
report to `app/services/gse_reports.py`, check every quoted figure of its assessment against the pages.
"""

import hashlib
import os
import re
import subprocess
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from pypdf import PdfReader

DPI = "300"
# Tesseract reads printed bullets as one of these. Before a capital letter they can't be words.
MISREAD_BULLET = re.compile(r"^(?:[eo©»«*°]|\*»)[ \t]+(?=[A-Z])", re.M)


def read_page(pdf: str, number: int) -> str:
    with tempfile.TemporaryDirectory() as folder:
        image = os.path.join(folder, "page")
        subprocess.run(
            ["pdftoppm", "-r", DPI, "-gray", "-f", str(number), "-l", str(number), "-singlefile", pdf, image], check=True
        )
        result = subprocess.run(
            ["tesseract", image + ".pgm", "stdout", "--psm", "3"],
            check=True, capture_output=True, env={**os.environ, "OMP_THREAD_LIMIT": "1"},
        )
    # The form feed marks page breaks, so it must not appear inside a page
    text = MISREAD_BULLET.sub("• ", result.stdout.decode("utf-8").replace("\f", ""))
    return re.sub(r"\n{3,}", "\n\n", "\n".join(line.rstrip() for line in text.splitlines())).strip()


def main() -> None:
    pdf, output = sys.argv[1:3]
    count = len(PdfReader(pdf).pages)
    with ThreadPoolExecutor(max_workers=max(1, (os.cpu_count() or 2) - 1)) as pool:
        pages = list(pool.map(lambda n: read_page(pdf, n), range(1, count + 1)))
    digest = hashlib.sha256(Path(pdf).read_bytes()).hexdigest()
    Path(output).write_text(digest + "\n" + "\f".join(pages), encoding="utf-8", newline="\n")
    print(f"{count} pages, {sum(len(p.split()) for p in pages)} words, {sum(not p for p in pages)} blank pages")


if __name__ == "__main__":
    main()
