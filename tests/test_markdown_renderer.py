import os
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest
from PySide6.QtWidgets import QApplication, QTextBrowser
from PySide6.QtGui import QTextTable

from ui.formula_widget import FormulaWidget, _matrix_parts, _render_formula, normalize_math
from ui.math_text import MathTextWidget, _markdown_html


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


def copy_selection(browser, app):
    browser.selectAll()
    browser.copy()
    return app.clipboard().text()


def test_text_and_formula_content_can_be_selected_and_copied(app):
    widget = MathTextWidget("Copy this sentence and $x^2$.", max_width=500)
    browser = widget.findChild(QTextBrowser)
    assert browser is not None
    copied=copy_selection(browser,app)
    assert "Copy this sentence and" in copied
    assert "$x^2$" in copied


def test_selection_copy_preserves_original_inline_display_and_multiple_latex(app):
    source="Начало $x_1$.\n\n$$\\frac{1}{\\sqrt{x}}$$\n\nСередина \\( |x| \\) и $\\begin{pmatrix}1&2\\\\3&4\\end{pmatrix}$."
    widget=MathTextWidget(source)
    browser=widget.findChild(QTextBrowser)
    assert browser is not None
    copied=copy_selection(browser,app)
    for fragment in ("Начало", "$x_1$", "Середина", r"\frac{1}{\sqrt{x}}", r"\( |x| \)", r"\begin{pmatrix}1&2\\3&4\end{pmatrix}"):
        assert fragment in copied
    assert copied.count("$x_1$") == 1


def test_lesson_inverse_matrix_uses_existing_matrix_renderer(app):
    import json
    from pathlib import Path

    lesson_path = (Path(__file__).resolve().parents[1] / "data" / "lessons"
                   / "lineynaya_i_vysshaya_algebra" / "obratnye_matritsy.json")
    lesson = json.loads(lesson_path.read_text(encoding="utf-8"))
    formula = next(item for item in lesson["formulas"]
                   if item["id"] == "obratnye_matritsy_formula_2")
    parts = _matrix_parts(normalize_math(formula["latex"]))

    assert parts is not None
    environment, rows, _, left, right, prefix, suffix = parts
    assert environment == "pmatrix"
    assert rows == [["d", "-b"], ["-c", "a"]]
    assert left == "(" and right == ")"
    assert prefix.startswith("A^{-1}=") and r"\frac{1}{ad-bc}" in prefix
    assert not suffix

    widget = FormulaWidget(formula["latex"], formula["plain_text"])
    component_formulas = widget.findChildren(FormulaWidget)
    assert len(component_formulas) == 5  # prefix plus four matrix entries
    assert all(not component._pixmap.isNull() for component in component_formulas)


def test_group_operation_asterisk_renders_as_associativity_symbol(app):
    import json
    from pathlib import Path
    from matplotlib.mathtext import MathTextParser

    lesson_path = (Path(__file__).resolve().parents[1] / "data" / "lessons"
                   / "lineynaya_i_vysshaya_algebra" / "gruppy_koltsa_i_polya.json")
    lesson = json.loads(lesson_path.read_text(encoding="utf-8"))
    formula = next(item for item in lesson["formulas"]
                   if item["id"] == "gruppy_koltsa_i_polya_formula_1")
    assert "(G,*)" in " ".join(item["symbol"] for item in lesson["notations"])
    MathTextParser("path").parse(f"${formula['latex']}$", dpi=100)
    assert _render_formula(normalize_math(formula["latex"]), 16, "#f3f2fa")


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
    copied=copy_selection(browser,app)
    for latex in (r"$\frac{1}{2}$",r"$\sqrt{x^2}$",r"$|x|$",r"$\begin{pmatrix}a&b\\c&d\end{pmatrix}$"):
        assert latex in copied
    assert copied.count("\n") >= 2


def test_selection_copy_uses_replaced_content_without_stale_formula_source(app):
    widget=MathTextWidget("Old $x$")
    updated="Таблица | пример\n\n$$\\int_0^1 x\\,dx$$"
    widget.set_text(updated)
    browser=widget.findChild(QTextBrowser)
    assert browser is not None
    copied=copy_selection(browser,app)
    assert "Таблица" in copied and "пример" in copied
    assert r"$$\int_0^1 x\,dx$$" in copied
    assert "Old" not in copied and "$x$" not in copied
