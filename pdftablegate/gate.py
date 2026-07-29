"""Decide whether a PDF page actually contains a table.

THE PROBLEM THIS SOLVES
-----------------------
PyMuPDF ships an excellent table finder. On tables drawn with ruling lines
(`strategy="lines_strict"`) it is reliable. On tables held together by
alignment alone it offers `strategy="text"`, which splits on whitespace -- and
that strategy cannot tell a table from a paragraph.

Measured against a 7-page prose document: `find_tables(strategy="text")`
returned SEVEN confident tables of roughly 29 rows x 24 columns, each row a
sentence shredded at its spaces:

    Paragraph | number | 0 w | ith | s | ome | fi | ller | ...

There are no tables on those pages. The extractor is not broken -- it is
answering "where are the columns" on a page where that question is meaningless.
Nothing in its output signals low confidence, so the failure is silent: you get
a spreadsheet of confetti under a cheerful "7 tables found."

WHAT THIS DOES INSTEAD
----------------------
It answers the prior question -- *is this page tabular at all?* -- using a
physical property of the layout rather than a guess about content.

A real table without ruling lines has something prose never has: a band of
blank space running top-to-bottom that every row respects. A column gutter.
Prose fills the full measure on nearly every line, so no such band survives.

So: use this as a gate, then let PyMuPDF decide where the columns are.

    if has_table(page):
        tables = page.find_tables(strategy="text", min_words_vertical=2)

Each half does the job it is actually good at. The gutter detector is too
coarse to place columns -- a cell that reaches across a gutter will merge two
columns into one -- but it is reliable at the yes/no question. `find_tables`
resolves columns correctly but hallucinates on prose.

WHAT IT IS NOT
--------------
Not an extractor. It returns a boolean, not data.

Not a classifier of *content*. A page of aligned code, a two-column CV, or a
form laid out in columns will read as tabular, because structurally they are.
That is the honest boundary of a geometric test.

Not useful on scans. A scanned page holds a picture of a table, with no words
to measure. `has_table` returns False, correctly -- run OCR first.
"""

from __future__ import annotations

__all__ = ["has_table", "table_pages", "gutters", "GateConfig"]

from dataclasses import dataclass


@dataclass(frozen=True)
class GateConfig:
    """Tuning knobs. The defaults are measured, not guessed -- see README.

    row_tol_frac:
        Words merge into one visual row when their vertical centres fall within
        this fraction of the median glyph height. 0.6 keeps a subscript on the
        same row as its baseline without swallowing the row beneath.

    min_gutter_pt:
        A blank channel narrower than this is an ordinary inter-word space, not
        a column gap. Below roughly 5pt the test starts finding "columns"
        between the words of a sentence.

    gutter_leak:
        Fraction of rows permitted to span a gutter without disqualifying it.
        Real tables have merged cells, section headers and totals rows that
        reach across columns. 0 rejects almost every genuine table; large
        values start accepting prose. 0.04 is the measured middle.

    min_rows:
        Fewer visual rows than this is not enough evidence to call anything a
        table, whatever the whitespace looks like.
    """

    row_tol_frac: float = 0.6
    min_gutter_pt: float = 5.0
    gutter_leak: float = 0.04
    min_rows: int = 3


DEFAULT = GateConfig()


def _visual_rows(words, cfg):
    """Cluster words into visual rows.

    `words` are PyMuPDF word tuples: (x0, y0, x1, y1, text, block, line, word).
    Rows are built from vertical centres rather than baselines so that mixed
    font sizes in one row still cluster together.
    """
    if not words:
        return []

    heights = sorted(w[3] - w[1] for w in words)
    median_height = heights[len(heights) // 2] or 8.0
    tol = median_height * cfg.row_tol_frac

    rows = []
    for w in sorted(words, key=lambda w: ((w[1] + w[3]) / 2, w[0])):
        centre = (w[1] + w[3]) / 2
        if rows and abs(centre - rows[-1][0]) <= tol:
            rows[-1][1].append(w)
        else:
            rows.append([centre, [w]])
    return [sorted(r[1], key=lambda w: w[0]) for r in rows]


def _gutters(rows, x_min, x_max, cfg):
    """Vertical whitespace channels shared by (almost) every row.

    Implemented with a difference array, so the cost is O(words + page width)
    rather than O(rows * width). A dense page has plenty of both.
    """
    lo, hi = int(x_min), int(x_max) + 1
    width = hi - lo
    if width <= 0 or len(rows) < cfg.min_rows:
        return []

    diff = [0] * (width + 1)
    for row in rows:
        # Merge each row's word boxes into disjoint spans first. Without this a
        # row with overlapping boxes counts twice over the same x, which makes
        # the leak tolerance mean something different per row.
        spans = []
        for w in row:
            a = max(lo, int(w[0])) - lo
            b = min(hi, int(w[2]) + 1) - lo
            if b <= a:
                continue
            if spans and a <= spans[-1][1]:
                spans[-1][1] = max(spans[-1][1], b)
            else:
                spans.append([a, b])
        for a, b in spans:
            diff[a] += 1
            diff[b] -= 1

    allowed = int(len(rows) * cfg.gutter_leak)
    found, running, start = [], 0, None
    for i in range(width):
        running += diff[i]
        if running <= allowed:
            if start is None:
                start = i
        elif start is not None:
            found.append((start + lo, i + lo))
            start = None
    if start is not None:
        found.append((start + lo, width + lo))

    # A channel running off either edge of the text block is margin, not a
    # column gap. Without this every page has two "gutters" and everything
    # looks tabular.
    return [
        (a, b)
        for a, b in found
        if b - a >= cfg.min_gutter_pt and a > x_min + 0.5 and b < x_max - 0.5
    ]


def gutters(page, config: GateConfig = DEFAULT):
    """Return the column gutters found on `page`, as (x_start, x_end) pairs.

    Exposed for inspection and tuning -- draw these on the page and you can see
    exactly what the gate is reacting to. An empty list is why `has_table`
    returned False.
    """
    words = page.get_text("words")
    if not words:
        return []
    rows = _visual_rows(words, config)
    if len(rows) < config.min_rows:
        return []
    return _gutters(rows, min(w[0] for w in words), max(w[2] for w in words), config)


def has_table(page, config: GateConfig = DEFAULT) -> bool:
    """True when `page` has a real column gutter. False means prose.

    `page` is a PyMuPDF Page. Cheap -- one text extraction and a linear sweep,
    so it is worth calling before every `find_tables` rather than after.
    """
    return bool(gutters(page, config))


def table_pages(doc, config: GateConfig = DEFAULT):
    """Return the 0-based indexes of pages in `doc` that look tabular.

    Convenience for the usual job: skip straight to the pages worth extracting.
    """
    return [i for i, page in enumerate(doc) if has_table(page, config)]
