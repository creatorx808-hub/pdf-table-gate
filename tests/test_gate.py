"""Tests for the gate.

The negative cases are the important ones. Any detector can find a table in a
table; the whole reason this library exists is that the obvious approach also
finds tables in paragraphs. Every positive test here has a prose counterpart.

Fixtures are generated rather than committed, so the suite is self-contained
and you can see exactly what each page looks like.
"""

import fitz
import pytest

from pdftablegate import GateConfig, gutters, has_table, table_pages

PROSE = (
    "The quick brown fox jumps over the lazy dog and continues along the "
    "riverbank until the light fails. Nothing about this paragraph is "
    "tabular, though it is made of words separated by spaces, which is also "
    "true of every table ever printed. That ambiguity is the entire problem. "
)


def _doc():
    return fitz.open()


def _prose_page(doc, paragraphs=6):
    page = doc.new_page()
    y = 72
    for _ in range(paragraphs):
        rect = fitz.Rect(72, y, 540, y + 90)
        page.insert_textbox(rect, PROSE, fontsize=11, fontname="helv")
        y += 100
    return page


def _table_page(doc, rows=12, columns=(72, 220, 340, 450)):
    """A table held together by alignment only -- no ruling lines anywhere."""
    page = doc.new_page()
    page.insert_text((72, 60), "Date", fontsize=11, fontname="helv")
    page.insert_text((220, 60), "Description", fontsize=11, fontname="helv")
    page.insert_text((340, 60), "Debit", fontsize=11, fontname="helv")
    page.insert_text((450, 60), "Balance", fontsize=11, fontname="helv")
    y = 80
    for i in range(rows):
        cells = [f"0{i % 9 + 1} Mar", f"Payment {i}", f"{i * 12}.50", f"{9000 - i * 12}.00"]
        for x, text in zip(columns, cells):
            page.insert_text((x, y), text, fontsize=10, fontname="helv")
        y += 18
    return page


# --- the negative cases ------------------------------------------------------

def test_prose_is_not_tabular():
    doc = _doc()
    page = _prose_page(doc)
    assert has_table(page) is False


def test_prose_has_no_gutters():
    doc = _doc()
    page = _prose_page(doc)
    assert gutters(page) == []


def test_every_page_of_a_prose_document_is_rejected():
    """The measured failure that motivated this library: 7 prose pages in,
    7 confident 'tables' out of the naive approach."""
    doc = _doc()
    for _ in range(7):
        _prose_page(doc)
    assert table_pages(doc) == []


def test_empty_page_is_not_tabular():
    doc = _doc()
    assert has_table(doc.new_page()) is False


def test_too_few_rows_is_not_tabular():
    """Two aligned lines are not evidence of a table."""
    doc = _doc()
    page = doc.new_page()
    page.insert_text((72, 100), "Name", fontsize=11, fontname="helv")
    page.insert_text((340, 100), "Value", fontsize=11, fontname="helv")
    page.insert_text((72, 120), "Alpha", fontsize=11, fontname="helv")
    page.insert_text((340, 120), "1", fontsize=11, fontname="helv")
    assert has_table(page) is False


def test_a_scan_has_no_words_so_is_rejected():
    """A page whose only content is an image reads as not tabular, which is
    correct -- there is nothing to measure until OCR has run."""
    doc = _doc()
    page = doc.new_page()
    pix = fitz.Pixmap(fitz.csRGB, fitz.IRect(0, 0, 400, 400))
    pix.clear_with(255)
    page.insert_image(fitz.Rect(72, 72, 472, 472), pixmap=pix)
    assert has_table(page) is False


# --- the positive cases ------------------------------------------------------

def test_unruled_table_is_tabular():
    doc = _doc()
    page = _table_page(doc)
    assert has_table(page) is True


def test_unruled_table_reports_gutters():
    doc = _doc()
    page = _table_page(doc)
    found = gutters(page)
    assert found, "expected at least one column gutter"
    assert all(b > a for a, b in found)


def test_table_pages_finds_only_the_table():
    doc = _doc()
    _prose_page(doc)
    _table_page(doc)
    _prose_page(doc)
    assert table_pages(doc) == [1]


def test_survives_a_row_that_spans_the_gutter():
    """Real tables carry merged cells -- a section header or a totals line that
    reaches across columns. A handful of those must not disqualify the page."""
    doc = _doc()
    page = _table_page(doc, rows=20)
    page.insert_text((72, 300), "S U B T O T A L   C A R R I E D   F O R W A R D",
                     fontsize=10, fontname="helv")
    assert has_table(page) is True


# --- configuration -----------------------------------------------------------

def test_min_gutter_can_be_tightened_to_reject():
    """Sanity check that the knobs actually bite."""
    doc = _doc()
    page = _table_page(doc)
    assert has_table(page, GateConfig(min_gutter_pt=400.0)) is False


def test_min_rows_can_be_tightened_to_reject():
    doc = _doc()
    page = _table_page(doc, rows=12)
    assert has_table(page, GateConfig(min_rows=100)) is False


def test_config_is_immutable():
    cfg = GateConfig()
    with pytest.raises(Exception):
        cfg.min_rows = 9
