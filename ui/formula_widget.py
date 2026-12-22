"""Shared local MathText renderer, including aligned matrix environments."""

import base64
from functools import lru_cache
from io import BytesIO
import re

from matplotlib import rc_context
from matplotlib.backends.backend_agg import FigureCanvasAgg
from matplotlib.figure import Figure
from matplotlib.transforms import Bbox
from PySide6.QtCore import Qt, QBuffer, QIODevice
from PySide6.QtGui import QColor, QFont, QFontMetrics, QImage, QPainter, QPainterPath, QPen, QPixmap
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


@lru_cache(maxsize=256)
def matrix_data_uri(latex, theme="dark"):
    """Draw an aligned matrix as one image so rich text cannot split its rows."""
    parts=_matrix_parts(normalize_math(latex))
    if not parts:return None
    _env,rows,_separators,left,right,prefix,suffix=parts
    if prefix or suffix or len(rows)>8 or len(rows[0])>8:return None
    font=QFont("Cambria Math",15)
    metrics=QFontMetrics(font)
    cells=[]; widths=[0]*len(rows[0]); heights=[]
    for row in rows:
        rendered=[]; row_height=metrics.height()
        for column,cell in enumerate(row):
            uri=formula_data_uri(cell,True,theme) if cell else None
            picture=QImage.fromData(base64.b64decode(uri.split(",",1)[1])) if uri else QImage()
            cell_width=picture.width() if not picture.isNull() else metrics.horizontalAdvance(cell or " ")
            cell_height=picture.height() if not picture.isNull() else metrics.height()
            widths[column]=max(widths[column],cell_width)
            row_height=max(row_height,cell_height)
            rendered.append((picture,cell))
        cells.append(rendered);heights.append(row_height)
    gap=14; row_gap=6; side=18 if left or right else 8
    width=sum(widths)+gap*(len(widths)-1)+side*2
    height=sum(heights)+row_gap*(len(heights)-1)+12
    if width>2400 or height>1600:return None
    image=QImage(width,height,QImage.Format.Format_ARGB32_Premultiplied)
    image.fill(Qt.GlobalColor.transparent)
    painter=QPainter(image);painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    color=QColor("#182c43" if theme=="light" else "#f3f2fa")
    painter.setPen(QPen(color,2));painter.setFont(font)
    y=6
    for row_index,row in enumerate(cells):
        x=side
        for column,(picture,cell) in enumerate(row):
            cell_width=picture.width() if not picture.isNull() else metrics.horizontalAdvance(cell or " ")
            cell_height=picture.height() if not picture.isNull() else metrics.height()
            cell_x=x+(widths[column]-cell_width)//2
            cell_y=y+(heights[row_index]-cell_height)//2
            if picture.isNull():painter.drawText(cell_x,cell_y+metrics.ascent(),cell)
            else:painter.drawImage(cell_x,cell_y,picture)
            x+=widths[column]+gap
        y+=heights[row_index]+row_gap
    top,bottom=4,height-4
    def delimiter(symbol,x,mirror=False):
        if symbol in ("|","‖"):
            painter.drawLine(x,top,x,bottom)
            if symbol=="‖":painter.drawLine(x+(3 if not mirror else -3),top,x+(3 if not mirror else -3),bottom)
        elif symbol in ("[","]"):
            painter.drawLine(x,top,x,bottom)
            end=x+(5 if not mirror else -5)
            painter.drawLine(x,top,end,top);painter.drawLine(x,bottom,end,bottom)
        elif symbol in ("(",")"):
            path=QPainterPath();path.moveTo(x+(6 if not mirror else -6),top)
            path.cubicTo(x-(3 if not mirror else -3),top+height*.25,x-(3 if not mirror else -3),bottom-height*.25,x+(6 if not mirror else -6),bottom)
            painter.drawPath(path)
    if left:delimiter(left,7)
    if right:delimiter(right,width-8,True)
    painter.end()
    buffer=QBuffer();buffer.open(QIODevice.OpenModeFlag.WriteOnly)
    image.save(buffer,"PNG")
    return "data:image/png;base64,"+base64.b64encode(bytes(buffer.data())).decode("ascii")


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
