"""Reproduce the failure this library exists to prevent.

Run:  python examples/measure.py

Builds a document of ordinary paragraphs -- no tables anywhere -- and asks
PyMuPDF's text table strategy to find tables in it, with and without the gate.
The numbers printed here are the ones quoted in the README.
"""

import fitz

from pdftablegate import has_table

PROSE = (
    "The quick brown fox jumps over the lazy dog and continues along the "
    "riverbank until the light fails. Nothing about this paragraph is "
    "tabular, though it is made of words separated by spaces, which is also "
    "true of every table ever printed. That ambiguity is the entire problem. "
)

PAGES = 7


def build_prose_document():
    doc = fitz.open()
    for _ in range(PAGES):
        page = doc.new_page()
        y = 72
        for _ in range(6):
            page.insert_textbox(fitz.Rect(72, y, 540, y + 90), PROSE,
                                fontsize=11, fontname="helv")
            y += 100
    return doc


def main():
    doc = build_prose_document()

    naive_tables = 0
    biggest = (0, 0)
    for page in doc:
        found = page.find_tables(strategy="text", min_words_vertical=2)
        for t in found.tables:
            naive_tables += 1
            rows, cols = len(t.extract()), t.col_count
            if rows * cols > biggest[0] * biggest[1]:
                biggest = (rows, cols)

    gated_tables = 0
    for page in doc:
        if has_table(page):
            gated_tables += len(page.find_tables(
                strategy="text", min_words_vertical=2).tables)

    print(f"Document: {PAGES} pages of prose, zero tables.\n")
    print(f"  find_tables(strategy='text') alone : {naive_tables} 'tables' found")
    if biggest != (0, 0):
        print(f"    largest hallucination            : {biggest[0]} rows x {biggest[1]} cols")
    print(f"  with has_table() as a gate         : {gated_tables} tables found")
    print()
    print("Correct answer is 0." if gated_tables == 0 else "GATE FAILED -- expected 0.")


if __name__ == "__main__":
    main()
