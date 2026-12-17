from pypdf import PdfReader

from pathlib import Path
path = Path(__file__).resolve().parents[2] / "TEMPLETE FOR THESIS.pdf"
reader = PdfReader(path)
for index, page in enumerate(reader.pages, start=1):
    print(f"\n===== PAGE {index} =====\n")
    print(page.extract_text() or "")
