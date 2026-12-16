"""Shared local MathText renderer, including aligned matrix environments."""

import base64
from functools import lru_cache
from io import BytesIO
import re

from matplotlib import rc_context
from matplotlib.backends.backend_agg import FigureCanvasAgg
from matplotlib.figure import Figure
from matplotlib.transforms import Bbox
from PySide6.QtCore import Qt
from PySide6.QtGui import QPixmap
from PySide6.QtWidgets import QApplication, QFrame, QGridLayout, QHBoxLayout, QLabel, QSizePolicy, QVBoxLayout, QWidget


_MATRIX_ENV = re.compile(r"\\begin\{(pmatrix|bmatrix|Bmatrix|vmatrix|Vmatrix|matrix|smallmatrix|array|cases|aligned|aligned\*|gathered|gather|gather\*|align|align\*|equation|equation\*|multline)\}(?:\{([^{}]*)\})?(.*?)\\end\{\1\}", re.S)
_MATRIX_DELIMITERS = {
    "pmatrix": ("(", ")"), "bmatrix": ("[", "]"), "Bmatrix": ("{", "}"),
    "vmatrix": ("|", "|"), "Vmatrix": ("‖", "‖"), "cases": ("{", ""),
}

_SUBSCRIPT = {char:str(number) for number,char in enumerate("₀₁₂₃₄₅₆₇₈₉")}
_SUBSCRIPT.update({"₊":"+","₋":"-","₌":"=","₍":"(","₎":")",
                   "ₐ":"a","ₑ":"e","ₕ":"h","ᵢ":"i","ⱼ":"j","ₖ":"k",
                   "ₗ":"l","ₘ":"m","ₙ":"n","ₒ":"o","ₚ":"p","ᵣ":"r",
                   "ₛ":"s","ₜ":"t","ᵤ":"u","ᵥ":"v","ₓ":"x"})
_SUPERSCRIPT = {char:str(number) for number,char in enumerate("⁰¹²³⁴⁵⁶⁷⁸⁹")}
_SUPERSCRIPT.update({"⁺":"+","⁻":"-","⁼":"=","⁽":"(","⁾":")",
                     "ᵃ":"a","ᵇ":"b","ᶜ":"c","ᵈ":"d","ᵉ":"e","ᶠ":"f",
                     "ᵍ":"g","ʰ":"h","ⁱ":"i","ʲ":"j","ᵏ":"k","ˡ":"l",
                     "ᵐ":"m","ⁿ":"n","ᵒ":"o","ᵖ":"p","ʳ":"r","ˢ":"s",
                     "ᵗ":"t","ᵘ":"u","ᵛ":"v","ʷ":"w","ˣ":"x","ʸ":"y",
                     "ᶻ":"z","ᵧ":"y"})


def _expand_unicode_scripts(value):
    """Express Unicode scripts in MathText syntax instead of missing font glyphs."""
    for mapping,prefix in ((_SUBSCRIPT,"_"),(_SUPERSCRIPT,"^")):
        pattern="["+re.escape("".join(mapping))+"]+"
        value=re.sub(pattern,lambda match:prefix+"{"+"".join(mapping[char] for char in match.group())+"}",value)
    return value


def normalize_math(latex):
    """Map common LaTeX aliases and text fragments to MathText equivalents."""
    value = str(latex or "").strip()
    # Recover a few common single-escaped Python/JSON sequences from generated text.
    value=(value.replace("\x08egin",r"\begin").replace("\right",r"\right")
           .replace("\frac",r"\frac").replace("\text",r"\text"))
    value=re.sub(r"\\(begin|end)(pmatrix|bmatrix|Bmatrix|vmatrix|Vmatrix|matrix|smallmatrix|array|cases|aligned|gathered|gather|align|equation|multline)\b",r"\\\1{\2}",value)
    value=re.sub(r"\\\\(?=(?:begin|end|implies|impliedby|iff|frac|dfrac|tfrac|sqrt|int|iiint|oint|sum|prod|lim|partial|nabla|mathbb|mathcal|mathfrak|mathrm|mathbf|operatorname|text|mid|le|ge|neq|alpha|beta|gamma|lambda|pi|theta|left|right|overline|underline|widehat|widetilde|overset|underset|stackrel|forall|exists|in)\b)",r"\\",value)
    for source, target in ((r"\implies",r"\Longrightarrow"),(r"\impliedby",r"\Longleftarrow"),
                           (r"\iff",r"\Longleftrightarrow"),(r"\dfrac",r"\frac"),(r"\tfrac",r"\frac"),
                           (r"\varnothing",r"\emptyset"),(r"\coloneqq",r"\coloneq")):
        value=value.replace(source,target)
    value=re.sub(r"\\text\{([^{}]*)\}",lambda match:r"\mathrm{"+match.group(1).replace(" ",r"\ ")+"}",value)
    value=value.replace(r"\;",r"\quad ").replace(r"\,",r"\, ")
    return _expand_unicode_scripts(value)


def _matrix_parts(latex):
    match=_MATRIX_ENV.search(latex)
    if not match:return None
    env,columns,body=match.groups(); rows=[]
    for raw_row in re.split(r"\\\\(?:\[[^\]]*\])?|\\cr",body):
        row=re.sub(r"\\(?:hline|cline\{[^}]*\})", "", raw_row).strip()
        if row:rows.append([cell.strip() for cell in re.split(r"(?<!\\)&",row)])
    if not rows:return None
    width=max(map(len,rows)); rows=[row+[""]*(width-len(row)) for row in rows]
    separators=[]
    if env=="array" and columns:
        spec=columns.strip()
        column_index=0
        for token in re.finditer(r"[clr]|\|+",spec):
            if token.group(0) in ("c","l","r"):column_index+=1
            elif 0<column_index<width:separators.append(column_index)
    left,right=_MATRIX_DELIMITERS.get(env,("", ""))
    prefix=latex[:match.start()].strip(); suffix=latex[match.end():].strip()
    # A common \\left[\\begin{matrix}...\\end{matrix}\\right] wrapper.
    if prefix.endswith(r"\left[") or prefix.endswith("["):
        left="["; prefix=prefix[:-6] if prefix.endswith(r"\left[") else prefix[:-1]
    elif prefix.endswith(r"\left(") or prefix.endswith("("):
        left="("; prefix=prefix[:-len(r"\left(")] if prefix.endswith(r"\left(") else prefix[:-1]
    elif prefix.endswith(r"\left|") or prefix.endswith("|"):
        left="|"; prefix=prefix[:-6] if prefix.endswith(r"\left|") else prefix[:-1]
    elif prefix.endswith(r"\left\{"):
        left="{"; prefix=prefix[:-7]
    if suffix.startswith(r"\right]") or suffix.startswith("]"):
        right="]"; suffix=suffix[7:] if suffix.startswith(r"\right]") else suffix[1:]
    elif suffix.startswith(r"\right)") or suffix.startswith(")"):
        right=")"; suffix=suffix[7:] if suffix.startswith(r"\right)") else suffix[1:]
    elif suffix.startswith(r"\right|") or suffix.startswith("|"):
        right="|"; suffix=suffix[7:] if suffix.startswith(r"\right|") else suffix[1:]
    elif suffix.startswith(r"\right\}"):
        right="}"; suffix=suffix[len(r"\right\}"):]
    return env,rows,separators,left,right,prefix,suffix


@lru_cache(maxsize=256)
def formula_data_uri(latex, display=False, theme="dark"):
    """Render one ordinary formula into a local PNG for inline rich text."""
    latex=normalize_math(latex)
    if _MATRIX_ENV.search(latex):return None
    image = _render_formula(latex, 17 if display else 14, "#182c43" if theme == "light" else "#f3f2fa")
    return "data:image/png;base64," + base64.b64encode(image).decode("ascii") if image else None


class FormulaWidget(QWidget):
    """Render supported LaTeX via Matplotlib MathText with safe text fallback."""

    def __init__(self, latex, plain_text, parent=None, *, display=False, compact=False):
        super().__init__(parent)
        self.setObjectName("FormulaView"); self.setAccessibleName(plain_text or "Математическая формула"); self.setToolTip(plain_text)
        latex=normalize_math(latex)
        parts=_matrix_parts(latex)
        if parts:
            self._build_matrix(parts,plain_text)
            return
        layout = QVBoxLayout(self)
        layout.setContentsMargins(2, 2, 2, 2)
        self._latex, self._plain, self._font_size = latex, plain_text or latex, 14 if compact else 16
        self._formula_label = QLabel()
        self._formula_label.setTextFormat(Qt.TextFormat.PlainText)
        self._formula_label.setWordWrap(True)
        self._formula_label.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        self._formula_label.setAlignment(Qt.AlignmentFlag.AlignHCenter if display else Qt.AlignmentFlag.AlignLeft)
        self._formula_label.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        layout.addWidget(self._formula_label, 1)
        app = QApplication.instance()
        self.set_formula_theme(app.property("_lrnmath_theme") if app else "dark")

    def set_formula_theme(self, theme):
        if not hasattr(self, "_formula_label") or getattr(self, "_rendered_theme", None) == theme:
            return
        self._rendered_theme = theme
        color = "#182c43" if theme == "light" else "#f3f2fa"
        try:
            image = _render_formula(self._latex, self._font_size, color)
        except (ValueError, OverflowError, RuntimeError):
            image = b""
        self._pixmap = QPixmap()
        if image and self._pixmap.loadFromData(image, "PNG"):
            self._render_to_width()
        else:
            self._formula_label.setText(self._plain)
            self._formula_label.setStyleSheet(f"font-family: Cambria Math; color: {color}")

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self._render_to_width()

    def _render_to_width(self):
        if not hasattr(self, "_pixmap") or self._pixmap.isNull():
            return
        width = min(max(1, self.width() - 4), self._pixmap.width())
        if width < self._pixmap.width() * 0.65:
            self._formula_label.setText(self._plain)
        else:
            self._formula_label.setPixmap(self._pixmap.scaledToWidth(width, Qt.TransformationMode.SmoothTransformation))

    def _build_matrix(self,parts,plain_text):
        env,rows,separators,left,right,prefix,suffix=parts
        layout=QHBoxLayout(self); layout.setContentsMargins(4,2,4,2); layout.setSpacing(3)
        layout.setAlignment(Qt.AlignmentFlag.AlignCenter if not prefix and not suffix else Qt.AlignmentFlag.AlignLeft)
        if prefix:layout.addWidget(FormulaWidget(prefix,prefix,display=False))
        if left:
            delim=QLabel(left); delim.setAlignment(Qt.AlignmentFlag.AlignVCenter|Qt.AlignmentFlag.AlignHCenter)
            delim.setStyleSheet("font-family:Cambria Math,Segoe UI;font-size:28px;color:#f3f2fa"); layout.addWidget(delim)
        grid=QGridLayout(); grid.setContentsMargins(2,2,2,2); grid.setHorizontalSpacing(9 if env!="smallmatrix" else 4); grid.setVerticalSpacing(2)
        for row_index,row in enumerate(rows):
            for col_index,cell in enumerate(row):
                if cell:
                    widget=FormulaWidget(cell,cell,display=False,compact=True); widget.setMinimumWidth(0)
                else:
                    widget=QLabel(" "); widget.setMinimumWidth(5)
                grid.addWidget(widget,row_index,col_index)
        for col in separators:
            line=QFrame(); line.setFrameShape(QFrame.Shape.VLine); line.setStyleSheet("color:#aab5c7"); grid.addWidget(line,0,col,grid.rowCount(),1)
        layout.addLayout(grid)
        if right:
            delim=QLabel(right); delim.setAlignment(Qt.AlignmentFlag.AlignVCenter|Qt.AlignmentFlag.AlignHCenter)
            delim.setStyleSheet("font-family:Cambria Math,Segoe UI;font-size:28px;color:#f3f2fa"); layout.addWidget(delim)
        if suffix:layout.addWidget(FormulaWidget(suffix,suffix,display=False))
        self.setSizePolicy(QSizePolicy.Policy.Expanding,QSizePolicy.Policy.Preferred)


@lru_cache(maxsize=256)
def _render_formula(latex, font_size, color):
    figure = Figure(figsize=(2, 1), dpi=110, facecolor="none")
    canvas = FigureCanvasAgg(figure)
    with rc_context({"mathtext.fontset": "stix"}):
        label = figure.text(0.01, 0.5, f"${latex}$", va="center", fontsize=font_size, color=color)
        bounds = label.get_window_extent(canvas.get_renderer())
        if bounds.width > 3000:
            return b""
        crop = Bbox.from_extents(bounds.x0 - 3, bounds.y0 - 3, bounds.x1 + 3, bounds.y1 + 3)
        output = BytesIO()
        figure.savefig(output, format="png", transparent=True, bbox_inches=crop.transformed(figure.dpi_scale_trans.inverted()))
    return output.getvalue()
