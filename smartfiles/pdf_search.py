"""Search authorized PDF text on demand without storing document contents."""

import re
import time
import unicodedata
from io import BytesIO

from pypdf import PdfReader

from .file_preview import ChangedFile, LargeFile, read_inventory_file


def fold(text):
    return "".join(
        c for c in unicodedata.normalize("NFD", text.lower()) if not unicodedata.combining(c)
    )


def first_match(data, phrase):
    reader = PdfReader(BytesIO(data))
    if reader.is_encrypted:
        return None, "unreadable"
    has_text = False
    for number, page in enumerate(reader.pages, 1):
        if number > 100:
            return None, "partial"
        text = " ".join(page.extract_text().split())
        has_text |= bool(text)
        position = fold(text).find(phrase)
        if position >= 0:
            start = max(0, position - 85)
            end = position + len(phrase) + 110
            return {"page": number, "excerpt": text[start:end]}, "found"
    return None, "absent" if has_text else "unreadable"


def search_pdfs(folder, files, query, offset):
    phrase = fold(re.sub(r"\s+", " ", query.strip()))
    pdfs = [entry for entry in files if entry["extension"] == ".pdf"]
    results = []
    skipped = partial = 0
    deadline = time.monotonic() + 6
    index = offset
    for entry in pdfs[offset:]:
        try:
            data = read_inventory_file(folder, entry)
        except (OSError, ValueError, LargeFile, ChangedFile):
            skipped += 1
        else:
            try:
                match, status = first_match(data, phrase)
            except Exception:  # noqa: BLE001 - malformed PDFs can raise decoder-specific errors
                skipped += 1
            else:
                if match:
                    results.append({"path": entry["path"], **match})
                skipped += status == "unreadable"
                partial += status == "partial"
        index += 1
        if time.monotonic() >= deadline or len(results) >= 50:
            break
    return {
        "items": results,
        "checked": min(index, len(pdfs)),
        "total": len(pdfs),
        "skipped": skipped,
        "partial": partial,
    }
