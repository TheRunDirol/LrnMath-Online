"""Shared Markdown and inline math renderer for lessons, assessments and chat."""

import html
import re
import base64

from PySide6.QtCore import QTimer, Qt
from PySide6.QtWidgets import QApplication, QFrame, QLabel, QSizePolicy, QTextBrowser, QTextEdit, QVBoxLayout, QWidget

from ui.formula_widget import FormulaWidget, formula_data_uri, normalize_math, _MATRIX_ENV


_MATH = re.compile(r"(\$\$[\s\S]*?\$\$|\\begin\{(?P<math_env>pmatrix|bmatrix|Bmatrix|vmatrix|Vmatrix|matrix|smallmatrix|array|cases|aligned|gathered)\}(?:\{[^{}]*\})?[\s\S]*?\\end\{(?P=math_env)\}|\\\[[\s\S]*?\\\]|\$[^$\n]+\$|\\\([^\n]+?\\\))")


class _RichTextBlock(QTextBrowser):
    def __init__(self,parent=None):
        super().__init__(parent); self.setReadOnly(True); self.setOpenLinks(False); self.setFrameShape(QFrame.Shape.NoFrame)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.setLineWrapMode(QTextEdit.LineWrapMode.WidgetWidth)
        self.setSizePolicy(QSizePolicy.Policy.Expanding,QSizePolicy.Policy.Preferred); self.setMinimumSize(0,0)
        self.setStyleSheet("background:transparent;border:0;padding:0;color:#e7edf6")

    def set_html(self,value):
        self.setHtml(value); self._fit_document()

    def _fit_document(self):
        width=max(80,self.viewport().width()); self.document().setTextWidth(width)
        self.setFixedHeight(max(18,int(self.document().size().height())+5))

    def resizeEvent(self,event):
        super().resizeEvent(event); self._fit_document()


def _markdown_html(text, color="#e7edf6"):
    raw_lines=text.splitlines(); blocks=[]; paragraph=[]; index=0
    separator=re.compile(r"^\s*\|?\s*:?-{3,}:?\s*(?:\|\s*:?-{3,}:?\s*)+\|?\s*$")
    def cells(raw):return [part.strip().replace(r"\|","|") for part in re.split(r"(?<!\\)\|",raw.strip().strip("|"))]
    def inline(raw):
        value=html.escape(raw.strip(),quote=False)
        return re.sub(r"\*\*(.+?)\*\*",r"<strong>\1</strong>",value)
    def flush_paragraph():
        if paragraph:
            blocks.append("<p style='margin:0 0 9px;line-height:1.55'>"+"<br>".join(paragraph)+"</p>")
            paragraph.clear()
    while index<len(raw_lines):
        raw=raw_lines[index]
        if not raw.strip():
            flush_paragraph(); index+=1; continue
        if "|" in raw and index+1<len(raw_lines) and separator.match(raw_lines[index+1]):
            flush_paragraph(); header=cells(raw); index+=2; rows=[]
            while index<len(raw_lines) and "|" in raw_lines[index]:rows.append(cells(raw_lines[index])); index+=1
            rendered=["<table width='100%' style='border-collapse:collapse;table-layout:fixed;margin:4px 0 10px'>"]
            for row_index,row in enumerate([header,*rows]):
                tag="th" if row_index==0 else "td"; content="".join(f"<{tag} style='padding:6px 8px;border:1px solid #304250;word-wrap:break-word;text-align:left'>{html.escape(value,quote=False)}</{tag}>" for value in row)
                rendered.append("<tr>"+content+"</tr>")
            rendered.append("</table>"); blocks.append("".join(rendered)); continue
        index+=1
        heading=re.match(r"^\s{0,3}(#{1,6})\s+(.*)$",raw)
        if heading:
            flush_paragraph(); level=min(5,len(heading.group(1))+1)
            blocks.append(f'<h{level} style="margin:6px 0 8px;line-height:1.3">{inline(heading.group(2))}</h{level}>'); continue
        bullet=re.match(r"^\s*[-*+]\s+(.*)$",raw)
        if bullet:
            flush_paragraph(); items=[]
            while index<len(raw_lines):
                found=re.match(r"^\s*[-*+]\s+(.*)$",raw_lines[index])
                if not found:break
                items.append("<li style='margin:2px 0'>"+inline(found.group(1))+"</li>"); index+=1
            blocks.append("<ul style='margin:0 0 10px;padding-left:22px;line-height:1.45'>"+"".join(items)+"</ul>"); continue
        ordered=re.match(r"^\s*\d+[.)]\s+(.*)$",raw)
        if ordered:
            flush_paragraph(); items=[]
            while index<len(raw_lines):
                found=re.match(r"^\s*\d+[.)]\s+(.*)$",raw_lines[index])
                if not found:break
                items.append("<li style='margin:2px 0'>"+inline(found.group(1))+"</li>"); index+=1
            blocks.append("<ol style='margin:0 0 10px;padding-left:24px;line-height:1.45'>"+"".join(items)+"</ol>"); continue
        paragraph.append(inline(raw))
    flush_paragraph()
    return f"<div style='white-space:normal;color:{color}'>"+"".join(blocks)+"</div>"


def _fallback_math(token):
    value=token.strip()
    if value.startswith("$$") and value.endswith("$$"):value=value[2:-2]
    elif value.startswith(("$",r"\(",r"\[")):
        value=value[2:-2] if value.startswith((r"\(",r"\[")) else value[1:-1]
    value=normalize_math(value)
    value=re.sub(r"\\frac\{([^{}]+)\}\{([^{}]+)\}",r"(\1)/(\2)",value)
    value=re.sub(r"\\sqrt\{([^{}]+)\}",r"√(\1)",value)
    for source,target in ((r"\Longrightarrow","⇒"),(r"\Longleftarrow","⇐"),(r"\Longleftrightarrow","⇔"),
        (r"\mid","∣"),(r"\cdot","·"),(r"\times","×"),(r"\le","≤"),(r"\leq","≤"),(r"\ge","≥"),(r"\geq","≥"),
        (r"\neq","≠"),(r"\infty","∞"),(r"\partial","∂"),(r"\nabla","∇"),(r"\forall","∀"),(r"\exists","∃"),
        (r"\alpha","α"),(r"\beta","β"),(r"\gamma","γ"),(r"\delta","δ"),(r"\epsilon","ε"),(r"\lambda","λ"),
        (r"\mu","μ"),(r"\sigma","σ"),(r"\phi","φ"),(r"\pi","π"),(r"\theta","θ"),
        (r"\mathbb{R}","ℝ"),(r"\mathbb{C}","ℂ"),(r"\mathbb{N}","ℕ"),(r"\mathbb{Z}","ℤ")):
        value=value.replace(source,target)
    value=re.sub(r"\\(?:mathrm|operatorname|mathbf|mathit)\{([^{}]+)\}",r"\1",value)
    value=re.sub(r"\\([A-Za-z]+)",r"\1",value).replace("{", "").replace("}", "")
    return html.escape(value,quote=False)


class MathTextWidget(QWidget):
    """Render Markdown text and formulas; unsupported math degrades per token."""

    def __init__(self,text,parent=None,*,max_width=None):
        super().__init__(parent); self.setObjectName("MathText")
        self.render_width=max_width or 640
        self.setSizePolicy(QSizePolicy.Policy.Expanding,QSizePolicy.Policy.Preferred); self.setMinimumWidth(0)
        layout=QVBoxLayout(self); layout.setContentsMargins(0,0,0,0); layout.setSpacing(4)
        source=str(text or "")[:20000]
        self._source=source; self._layout=layout; self._reflow_queued=False
        app = QApplication.instance()
        self._theme = "light" if app and app.property("_lrnmath_theme") == "light" else "dark"
        self._populate(source)

    def set_math_theme(self, theme):
        if self._theme != theme:
            self._theme = theme
            self._reflow()

    def set_text(self, text):
        """Replace rendered content while keeping the widget and its layout alive."""
        while self._layout.count():
            item=self._layout.takeAt(0)
            widget=item.widget()
            if widget:
                widget.hide(); widget.setParent(None); widget.deleteLater()
        self._source=str(text or "")[:20000]
        self._populate(self._source)
        self._reflow()

    def _populate(self,source):
        layout=self._layout
        sections=re.split(r"(```[\s\S]*?```)",source)
        for section in sections:
            if not section:continue
            if section.startswith("```"):
                code=QLabel(section.strip("`\n ")); code.setWordWrap(True); code.setTextFormat(Qt.TextFormat.PlainText)
                code.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
                colors = "color:#182c43;background:#e6eff7" if self._theme == "light" else "color:#e7edf6;background:#101b25"
                code.setStyleSheet(f"font-family:Consolas,monospace;{colors};padding:7px;border-radius:5px")
                layout.addWidget(code); continue
            self._render_section(layout,section)

    def resizeEvent(self,event):
        super().resizeEvent(event)
        width=max(120,event.size().width())
        if abs(width-self.render_width)>48 and not self._reflow_queued:
            self.render_width=width; self._reflow_queued=True
            QTimer.singleShot(0,self._reflow)

    def _reflow(self):
        self._reflow_queued=False
        while self._layout.count():
            item=self._layout.takeAt(0); widget=item.widget()
            if widget:widget.deleteLater()
        self._populate(self._source)

    def _render_section(self,layout,section):
        cursor=0; rich=[]
        color = "#182c43" if self._theme == "light" else "#e7edf6"
        def flush():
            if rich:
                block=_RichTextBlock(); block.set_html("".join(rich)); layout.addWidget(block); rich.clear()
        for match in _MATH.finditer(section):
            if match.start()>cursor:rich.append(_markdown_html(section[cursor:match.start()], color))
            token=match.group(0); is_display=token.startswith(("$$",r"\[",r"\begin{"))
            if token.startswith(r"\begin{"):latex=token
            else:latex=token[2:-2] if token.startswith(("$$",r"\(",r"\[")) else token[1:-1]
            latex=normalize_math(latex)
            if _MATRIX_ENV.search(latex):
                flush()
                layout.addWidget(FormulaWidget(latex,token,display=is_display))
            elif is_display or len(latex)>42:
                flush()
                try:
                    widget=FormulaWidget(latex,token,display=True)
                    layout.addWidget(widget)
                except Exception:
                    rich.append(f'<span style="font-family:Cambria Math,Segoe UI;color:{color}">{_fallback_math(token)}</span>')
            else:
                try:
                    data=formula_data_uri(latex,is_display,self._theme)
                    if data is None:raise ValueError("unsupported formula")
                    bounds=base64.b64decode(data.partition(",")[2][:32])
                    width=min(int.from_bytes(bounds[16:20], "big"),max(60,self.render_width-14))
                    image=f'<img src="{data}" width="{width}" style="vertical-align:middle">'
                    rich.append(f'<div align="center">{image}</div>' if is_display else image)
                except Exception:
                    rich.append(f'<span style="font-family:Cambria Math,Segoe UI;color:{color}">{_fallback_math(token)}</span>')
            cursor=match.end()
        if cursor<len(section):rich.append(_markdown_html(section[cursor:], color))
        flush()

