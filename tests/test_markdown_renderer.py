import os
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest
from PySide6.QtWidgets import QApplication, QTextBrowser
from PySide6.QtGui import QTextTable

from ui.math_text import MathTextWidget, _markdown_html, assessment_math_markup


@pytest.fixture(scope="module")
def app():
    return QApplication.instance() or QApplication([])


def count_occurrences(source, value):
    return source.count(value)


def test_bullet_and_ordered_lists_keep_first_and_all_items_once():
    bullet = _markdown_html("- first apple\n- second pear\n- third plum")
    ordered = _markdown_html("1. first step\n2. second step\n3. third step")
    for text in ("first apple", "second pear", "third plum"):
        assert count_occurrences(bullet, text) == 1
    for text in ("first step", "second step", "third step"):
        assert count_occurrences(ordered, text) == 1
    assert "<ul" in bullet and "<ol" in ordered


def test_separate_numbered_steps_keep_their_source_number():
    assert "<ol start='2'" in _markdown_html("2. second step")
    assert "<ol start='3'" in _markdown_html("3. third step")


def test_plain_matrix_notation_is_formatted_without_changing_explicit_math():
    assert r"$\begin{vmatrix}-2 & 3\\4 & 1\end{vmatrix}$" in assessment_math_markup(
        "Вычислите det([[-2, 3], [4, 1]])."
    )
    assert r"$\begin{pmatrix}a & b\\c & d\end{pmatrix}$" in assessment_math_markup("A=[[a,b],[c,d]]")
    original=r"$\begin{pmatrix}1&2\\3&4\end{pmatrix}$"
    assert assessment_math_markup(original) == original


def test_plain_determinant_is_drawn_as_one_aligned_image(app):
    widget=MathTextWidget(assessment_math_markup("Вычислите det([[1, 2, 0], [0, 3, 1], [2, 0, 1]])."))
    browser=widget.findChild(QTextBrowser)
    assert browser is not None
    assert "data:image/png;base64" in browser.toHtml()
    assert browser.toHtml().count("data:image/png;base64") == 1


def test_nested_lists_keep_parent_child_order_and_each_line_once():
    source = "- parent one\n  - child one\n  - child two\n- parent two\n  1. numbered child"
    rendered = _markdown_html(source)
    for text in ("parent one", "child one", "child two", "parent two", "numbered child"):
        assert count_occurrences(rendered, text) == 1
    assert rendered.index("parent one") < rendered.index("child one") < rendered.index("child two") < rendered.index("parent two")
    assert "<ol" in rendered


def test_table_keeps_header_separator_and_multiple_rows_once():
    rendered = _markdown_html("| H1 | H2 |\n|---|---|\n| first row | a |\n| second row | b |\n| third row | c |")
    for text in ("H1", "H2", "first row", "second row", "third row"):
        assert count_occurrences(rendered, text) == 1
    assert rendered.count("<tr>") == 4
    assert rendered.count("<th ") == 2
    assert rendered.count("<td ") == 6


def test_prose_before_list_and_table_is_preserved_once():
    rendered = _markdown_html("Before list.\n- list first\n- list second\nBetween blocks.\n| A | B |\n|---|---|\n| table first | x |\n| table second | y |\nAfter table.")
    for text in ("Before list.", "list first", "list second", "Between blocks.", "table first", "table second", "After table."):
        assert count_occurrences(rendered, text) == 1
    assert rendered.index("Before list.") < rendered.index("list first") < rendered.index("Between blocks.") < rendered.index("table first") < rendered.index("After table.")


def test_adjacent_markdown_blocks_and_mixed_math_keep_source_content_once(app):
    source = "Intro $x^2$.\n- first item\n- second item\n\n| Name | Value |\n|---|---|\n| first row | $\\frac{1}{2}$ |\n| second row | $\\sqrt{9}$ |\n\n> quoted text\n\n$$\\sum_{k=1}^{n} k$$\n\nConclusion."
    rendered = _markdown_html(source)
    for text in ("Intro $x^2$.", "first item", "second item", "first row", "second row", "quoted text", "Conclusion."):
        assert count_occurrences(rendered, text) == 1
    widget = MathTextWidget(source, max_width=650)
    blocks = widget.findChildren(QTextBrowser)
    assert blocks
    for text in ("Intro", "first item", "first row", "quoted text", "Conclusion"):
        assert sum(block.toPlainText().count(text) for block in blocks) == 1
    images=sum(len(block.findChildren(QTextBrowser)) for block in blocks)
    assert images == 0
    assert "x^2" in widget._source and r"\frac{1}{2}" in widget._source and r"\sqrt{9}" in widget._source
    assert "Conclusion" in " ".join(block.toPlainText() for block in blocks)


def test_text_and_formula_content_can_be_selected_and_copied(app):
    widget = MathTextWidget("Copy this sentence and $x^2$.", max_width=500)
    browser = widget.findChild(QTextBrowser)
    assert browser is not None
    widget.copy_button.click()
    assert app.clipboard().text() == "Copy this sentence and $x^2$."


def test_copy_button_copies_original_inline_display_multiple_formula_source(app):
    source="Начало $x_1$.\n\n$$\\frac{1}{\\sqrt{x}}$$\n\nСередина \\( |x| \\) и $\\begin{pmatrix}1&2\\\\3&4\\end{pmatrix}$."
    widget=MathTextWidget(source)
    widget.copy_button.click()
    assert app.clipboard().text() == source
    assert app.clipboard().text().count("$") == source.count("$")


def test_formula_table_cells_keep_columns_and_latex_tokens(app):
    source="| Формула | Значение |\n|---|---|\n| дробь $\\frac{1}{2}$ | корень $\\sqrt{x^2}$ |\n| модуль $|x|$ | матрица $\\begin{pmatrix}a&b\\\\c&d\\end{pmatrix}$ |"
    widget=MathTextWidget(source)
    browser=widget.findChild(QTextBrowser)
    assert browser is not None
    # Verify the renderer's semantic HTML before Qt normalizes <th> into <td>.
    import re
    protected=[]
    import ui.math_text as renderer
    source_with_tokens=renderer._MATH.sub(lambda match: protected.append(match.group(0)) or f"LRNMATHPLACEHOLDER{len(protected)-1}TOKEN",source)
    parsed=renderer._markdown_html(source_with_tokens)
    assert len(re.findall(r"<td(?:\s|>)",parsed)) == 4
    assert len(re.findall(r"<th(?:\s|>)",parsed)) == 2
    assert parsed.count("<tr>") == 3
    assert parsed.count("LRNMATHPLACEHOLDER") == 4
    # QTextDocument represents the rendered table as 3 rows by 2 columns.
    tables=[frame for frame in browser.document().rootFrame().childFrames() if isinstance(frame,QTextTable)]
    assert len(tables) == 1
    assert (tables[0].rows(),tables[0].columns()) == (3,2)
    for value in ("дробь", "корень", "модуль", "матрица"):
        assert value in browser.toPlainText()
    assert "frac" not in browser.toPlainText()
    assert "sqrt" not in browser.toPlainText()
    widget.copy_button.click()
    assert app.clipboard().text() == source


def test_copy_button_survives_content_replacement_and_copies_new_source(app):
    widget=MathTextWidget("Old $x$")
    updated="Таблица | пример\n\n$$\\int_0^1 x\\,dx$$"
    widget.set_text(updated)
    assert not widget.copy_button.isHidden()
    widget.copy_button.click()
    assert app.clipboard().text() == updated
