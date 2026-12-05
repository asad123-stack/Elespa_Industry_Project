"""Extracts raw text per page from PDF documents using PyMuPDF."""

from pathlib import Path
from typing import List, Dict, Any, Union
import pymupdf


def parse_pdf(file_path: Union[str, Path]) -> List[Dict[str, Any]]:
    """Opens a PDF file and extracts text page-by-page, retaining 1-indexed page numbers.

    Args:
        file_path: Path to the target PDF document.

    Returns:
        List of dictionaries with keys:
            - 'page': int (1-indexed page number)
            - 'text': str (raw extracted text content)
    """
    path = Path(file_path)
    if not path.is_file():
        raise FileNotFoundError(f"PDF document not found: {path}")

    pages: List[Dict[str, Any]] = []
    doc = pymupdf.open(str(path))

    try:
        for page_idx, page in enumerate(doc):
            extracted_text = page.get_text()
            pages.append({
                "page": page_idx + 1,
                "text": extracted_text,
            })
    finally:
        doc.close()

    return pages
