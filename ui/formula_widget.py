"""Shared local MathText renderer, including aligned matrix environments."""

import base64
from functools import lru_cache
from io import BytesIO
import re

from matplotlib import rc_context
from matplotlib.backends.backend_agg import FigureCanvasAgg
from matplotlib.backends.backend_qtagg import FigureCanvasQTAgg
from matplotlib.figure import Figure
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QFrame, QGridLayout, QHBoxLayout, QLabel, QSizePolicy, QVBoxLayout, QWidget


_MATRIX_ENV = re.compile(r"\\begin\{(pmatrix|bmatrix|Bmatrix|vmatrix|Vmatrix|matrix|smallmatrix|array|cases|aligned|gathered)\}(?:\{([^{}]*)\})?(.*?)\\end\{\1\}", re.S)
_MATRIX_DELIMITERS = {
    "pmatrix": ("(", ")"), "bmatrix": ("[", "]"), "Bmatrix": ("{", "}"),
    "vmatrix": ("|", "|"), "Vmatrix": ("‖", "‖"), "cases": ("{", ""),
}


def normalize_math(latex):
    """Map common LaTeX aliases and text fragments to MathText equivalents."""
    value = str(latex or "").strip()
    value=re.sub(r"\\\\(?=(?:begin|end|implies|impliedby|iff|frac|dfrac|tfrac|sqrt|int|iiint|oint|sum|prod|lim|partial|nabla|mathbb|mathcal|mathfrak|mathrm|mathbf|operatorname|text|mid|le|ge|neq|alpha|beta|gamma|lambda|pi|theta|left|right|overline|underline|widehat|widetilde|overset|underset|stackrel|forall|exists|in)\b)",r"\\",value)
    for source, target in ((r"\implies",r"\Longrightarrow"),(r"\impliedby",r"\Longleftarrow"),
                           (r"\iff",r"\Longleftrightarrow"),(r"\dfrac",r"\frac"),(r"\tfrac",r"\frac"),
                           (r"\varnothing",r"\emptyset"),(r"\coloneqq",r"\coloneq")):
        value=value.replace(source,target)
    value=re.sub(r"\\text\{([^{}]*)\}",lambda match:r"\mathrm{"+match.group(1).replace(" ",r"\ ")+"}",value)
    value=value.replace(r"\;",r"\quad ").replace(r"\,",r"\, ")
    return value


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
def formula_data_uri(latex, display=False):
    """Render one ordinary formula into a local PNG for inline rich text."""
    latex=normalize_math(latex)
    if _MATRIX_ENV.search(latex):return None
    width=max(1.25,min(8.0,len(latex)*0.095+0.35))
    figure=Figure(figsize=(width,0.72 if not display else 0.86),dpi=120,facecolor="none")
    figure.patch.set_alpha(0)
    axis=figure.add_subplot(111); axis.set_axis_off()
    axis.patch.set_alpha(0)
    fontsize=max(7.5,14.5-max(0,len(latex)-36)*0.075)
    with rc_context({"mathtext.fontset":"stix","font.family":"DejaVu Sans"}):
        axis.text(0.5 if display else 0.01,0.5,f"${latex}$",transform=axis.transAxes,
                  ha="center" if display else "left",va="center",color="#f3f2fa",fontsize=fontsize)
        canvas=FigureCanvasAgg(figure)
        canvas.draw()
        buffer=BytesIO(); canvas.print_png(buffer)
    return "data:image/png;base64,"+base64.b64encode(buffer.getvalue()).decode("ascii")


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
        layout=QVBoxLayout(self); layout.setContentsMargins(2,2,2,2); layout.setSpacing(0)
        figure_width=max(0.35,min(0.85,len(str(latex or ""))*0.08+0.25)) if compact else max(0.75,min(7.4,len(str(latex or ""))*0.11+0.45))
        figure=Figure(figsize=(figure_width,0.40 if compact else 0.68),dpi=120,facecolor="none")
        figure.patch.set_alpha(0)
        axis=figure.add_subplot(111); axis.set_axis_off()
        axis.patch.set_alpha(0)
        normalized=normalize_math(latex)
        font_size=max(6.5,12-max(0,len(normalized)-12)*0.1) if compact else max(8,15-max(0,len(normalized)-34)*0.12)
        with rc_context({"mathtext.fontset":"stix","font.family":"DejaVu Sans"}):
            axis.text(0.5 if display else 0.015,0.5,f"${normalized}$",transform=axis.transAxes,
                      ha="center" if display else "left",va="center",color="#f3f2fa",fontsize=font_size)
        figure.subplots_adjust(left=0.01,right=0.99,top=0.96,bottom=0.04)
        canvas=FigureCanvasQTAgg(figure); canvas.setObjectName("FormulaCanvas")
        canvas.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground,True)
        canvas.setStyleSheet("background:transparent;border:0")
        canvas.setMinimumSize(0,30 if compact else 44); canvas.setSizePolicy(QSizePolicy.Policy.Expanding,QSizePolicy.Policy.Preferred)
        try:
            with rc_context({"mathtext.fontset":"stix","font.family":"DejaVu Sans"}):canvas.draw()
        except Exception:
            canvas.deleteLater(); fallback=QLabel(plain_text); fallback.setObjectName("FormulaPlainText")
            fallback.setWordWrap(True); fallback.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
            fallback.setStyleSheet("font-family:Cambria Math, Segoe UI;font-size:15px;color:#f3f2fa"); layout.addWidget(fallback)
        else:layout.addWidget(canvas)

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
