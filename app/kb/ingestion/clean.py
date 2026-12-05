"""Cleans and filters extracted page text according to knowledge base rules."""

import re
from typing import List, Dict, Any, Optional

# Regular expressions targeting manual section footers and headers:
# e.g., "On the road 14", "Know your scooter 5", "14 On the road", "Charge it up 32"
FOOTER_PATTERNS = [
    re.compile(
        r"(?m)^\s*(?:\d+\s+)?(?:Know your scooter|On the road|Charge it up|Scooter shutdown|Caring for your scooter)(?:\s+\d+)?\s*$",
        re.IGNORECASE,
    ),
]


def clean_page_text(
    raw_text: str,
    min_chars: int = 120,
    min_words: int = 20,
) -> Optional[str]:
    """Cleans extracted page text by stripping footers and discarding sparse diagram pages.

    Note: As per requirements, spelling and ligature errors are intentionally PRESERVED
    exactly as extracted from the PDF.

    Args:
        raw_text: The uncleaned page string extracted by PyMuPDF.
        min_chars: Minimum character threshold below which pages are considered diagram-only.
        min_words: Minimum word threshold below which pages are considered diagram-only.

    Returns:
        Cleaned text string, or None if the page is mostly diagrams / contains little text.
    """
    text = raw_text

    # (a) Remove section footers / headers
    for pattern in FOOTER_PATTERNS:
        text = pattern.sub("", text)

    lines = [line.strip() for line in text.splitlines()]

    # Strip standalone page numbers at beginning or end of page lines
    while lines and (not lines[0] or (lines[0].isdigit() and len(lines[0]) <= 2)):
        lines.pop(0)
    while lines and (not lines[-1] or (lines[-1].isdigit() and len(lines[-1]) <= 2)):
        lines.pop()

    cleaned = "\n".join(lines).strip()

    # (b) Skip pages that are mostly diagrams (little text)
    if len(cleaned) < min_chars or len(cleaned.split()) < min_words:
        return None

    return cleaned


def clean_pages(
    pages: List[Dict[str, Any]],
    min_chars: int = 120,
    min_words: int = 20,
) -> List[Dict[str, Any]]:
    """Filters and cleans a collection of parsed PDF pages.

    Args:
        pages: List of dicts with 'page' and 'text'.
        min_chars: Minimum characters required to retain a page.
        min_words: Minimum words required to retain a page.

    Returns:
        List of retained pages with cleaned 'text'.
    """
    cleaned_pages: List[Dict[str, Any]] = []

    for page_data in pages:
        cleaned_text = clean_page_text(
            page_data["text"],
            min_chars=min_chars,
            min_words=min_words,
        )
        if cleaned_text is not None:
            cleaned_pages.append({
                "page": page_data["page"],
                "text": cleaned_text,
            })

    return cleaned_pages
