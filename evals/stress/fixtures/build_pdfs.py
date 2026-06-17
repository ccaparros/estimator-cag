"""Generate deterministic synthetic PDF attachments for stress tests."""

from __future__ import annotations

from pathlib import Path

from fpdf import FPDF

LOREM = (
    "Lorem ipsum dolor sit amet, consectetur adipiscing elit. Sed do eiusmod tempor "
    "incididunt ut labore et dolore magna aliqua. Ut enim ad minim veniam, quis nostrud "
    "exercitation ullamco laboris nisi ut aliquip ex ea commodo consequat. "
    "Duis aute irure dolor in reprehenderit in voluptate velit esse cillum dolore eu "
    "fugiat nulla pariatur. Excepteur sint occaecat cupidatat non proident, sunt in "
    "culpa qui officia deserunt mollit anim id est laborum. "
    "REQUISITO_CLAVE: integracion obligatoria con HubSpot y exportacion CSV semanal."
)


def _build_pdf(target_bytes: int) -> bytes:
    chunk = (LOREM + "\n") * 4
    pages = max(1, target_bytes // 2000)
    while pages <= 500:
        pdf = FPDF()
        pdf.set_auto_page_break(auto=True, margin=15)
        for _ in range(pages):
            pdf.add_page()
            pdf.set_font("Helvetica", size=10)
            pdf.multi_cell(0, 5, chunk)
        result = bytes(pdf.output())
        if len(result) >= target_bytes:
            return result
        pages += 1
    return result


def build_pdfs(output_dir: Path) -> dict[int, Path]:
    output_dir.mkdir(parents=True, exist_ok=True)
    sizes_kb = [5, 20, 50, 100]
    paths: dict[int, Path] = {}
    for size_kb in sizes_kb:
        pdf_bytes = _build_pdf(size_kb * 1024)
        path = output_dir / f"attach_{size_kb}kb.pdf"
        path.write_bytes(pdf_bytes)
        paths[size_kb] = path
    return paths


def main() -> None:
    fixtures_dir = Path(__file__).resolve().parent
    paths = build_pdfs(fixtures_dir)
    for size_kb, path in paths.items():
        print(f"{path.name}: {path.stat().st_size} bytes (~{size_kb} KB target)")


if __name__ == "__main__":
    main()
