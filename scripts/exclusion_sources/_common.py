"""Helpers shared by exclusion source modules."""

import csv
import io

import httpx

UA = "Mozilla/5.0 (compatible; pdg-list-refresh; +https://pdg.neprovenance.com/methodology)"


def get(url: str, **kw) -> httpx.Response:
    r = httpx.get(url, timeout=180, follow_redirects=True, headers={"User-Agent": UA}, **kw)
    r.raise_for_status()
    return r


def last_modified(r: httpx.Response) -> str:
    return r.headers.get("last-modified", "")


def csv_rows(text: str, **kw) -> list[dict]:
    return list(csv.DictReader(io.StringIO(text), **kw))


def xlsx_rows(content: bytes, sheet: int = 0, header_row: int | None = None) -> list[dict]:
    """Rows of an XLSX sheet as dicts. The header is the first row with 3+
    non-empty cells, unless header_row (1-based) is given."""
    import openpyxl
    wb = openpyxl.load_workbook(io.BytesIO(content), read_only=True, data_only=True)
    ws = wb.worksheets[sheet]
    rows = [[("" if c is None else str(c).strip()) for c in r] for r in ws.iter_rows(values_only=True)]
    if header_row is None:
        header_row = next(i + 1 for i, r in enumerate(rows) if sum(1 for c in r if c) >= 3)
    hdr = rows[header_row - 1]
    return [dict(zip(hdr, r)) for r in rows[header_row:] if any(r)]


def person_name(first: str = "", middle: str = "", last: str = "") -> str:
    return " ".join(x.strip() for x in (first or "", middle or "", last or "") if x and x.strip())
