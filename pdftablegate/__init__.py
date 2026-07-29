"""pdf-table-gate -- decide whether a PDF page actually contains a table.

    import fitz
    from pdftablegate import has_table

    doc = fitz.open("report.pdf")
    for page in doc:
        if has_table(page):
            tables = page.find_tables(strategy="text", min_words_vertical=2)

See gate.py's module docstring for why this is needed.
"""

from .gate import DEFAULT, GateConfig, gutters, has_table, table_pages

__all__ = ["has_table", "table_pages", "gutters", "GateConfig", "DEFAULT"]
__version__ = "0.1.0"
