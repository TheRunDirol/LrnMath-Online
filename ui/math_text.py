"""Shared Markdown and inline math renderer for lessons, assessments and chat."""

import html
import re
import base64

from PySide6.QtCore import QTimer, Qt
from PySide6.QtWidgets import QApplication, QFrame, QLabel, QSizePolicy, QTextBrowser, QTextEdit, QVBoxLayout, QWidget

from ui.formula_widget import FormulaWidget, formula_data_uri, matrix_data_uri, normalize_math, _MATRIX_ENV, _matrix_parts


_MATH = re.compile(r"(\$\$[\s\S]*?\$\$|\\begin\{(?P<math_env>pmatrix|bmatrix|Bmatrix|vmatrix|Vmatrix|matrix|smallmatrix|array|cases|aligned|aligned\*|gathered|gather|gather\*|align|align\*|equation|equation\*|multline)\}(?:\{[^{}]*\})?[\s\S]*?\\end\{(?P=math_env)\}|\\\[[\s\S]*?\\\]|\$[^$\n]+\$|\\\([^\n]+?\\\))")
_LESSON_FRACTION=re.compile(r"(?<![\w.])(\([^()\n]+\)|[+\-]?(?:\d+(?:[.,]\d+)?|[^\W\d_][\w₀-₉]*))\s*/\s*(\([^()\n]+\)|[+\-]?(?:\d+(?:[.,]\d+)?|[^\W\d_][\w₀-₉]*))(?![\w.])",re.UNICODE)
_LESSON_DATE=re.compile(r"(?<!\d)\d{1,4}[./-]\d{1,2}[./-]\d{1,4}(?!\d)")
_LESSON_MATH=re.compile(r"\$\$[\s\S]*?\$\$|\\\[[\s\S]*?\\\]|\\\([^\n]*?\\\)|\$[^$\n]+\$|\\begin\{([A-Za-z*]+)\}[\s\S]*?\\end\{\1\}")
_PLAIN_MATRIX=re.compile(r"(?<![\w\\])(?:(?P<det>det)\s*\(\s*)?(?P<matrix>\[\s*\[[^\[\]\n]+\](?:\s*,\s*\[[^\[\]\n]+\])+\s*\])\s*(?(det)\))")

def lesson_math_markup(value):
    """Render slash fractions in authored math prose without rewriting date-like text."""
    source=str(value or "");math_tokens=[];date_tokens=[]
    def protect_math(match):
        math_tokens.append(match.group(0));return f"LESSONMATH{len(math_tokens)-1}TOKEN"
    source=_LESSON_MATH.sub(protect_math,source)
    def protect_date(match):
        date_tokens.append(match.group(0));return f"LESSONDATE{len(date_tokens)-1}TOKEN"
    source=_LESSON_DATE.sub(protect_date,source)
    source=_LESSON_FRACTION.sub(lambda match:"$\\frac{"+match.group(1).strip("()")+"}{"+match.group(2).strip("()")+"}$",source)
    for index,token in enumerate(date_tokens):source=source.replace(f"LESSONDATE{index}TOKEN",token)
    for index,token in enumerate(math_tokens):source=source.replace(f"LESSONMATH{index}TOKEN",token)
    return source


def assessment_math_markup(value):
    """Format plain matrix notation for display without altering stored answers."""
    source=str(value or "")
    protected=[]
    def protect(match):
        protected.append(match.group(0))
        return f"LRNPROTECTED{len(protected)-1}TOKEN"
    source=_LESSON_MATH.sub(protect,source)
    def matrix(match):
        rows=re.findall(r"\[([^\[\]]+)\]",match.group("matrix"))
        cells=[[cell.strip() for cell in row.split(",")] for row in rows]
        if (not 2<=len(cells)<=6 or not 2<=len(cells[0])<=6 or
                any(len(row)!=len(cells[0]) or any(not re.fullmatch(r"[\w.+\-*/^() ]{1,30}",cell) for cell in row) for row in cells)):
            return match.group(0)
        environment="vmatrix" if match.group("det") else "pmatrix"
        body=r"\\".join(" & ".join(row) for row in cells)
        return "$\\begin{"+environment+"}"+body+"\\end{"+environment+"}$"
    source=_PLAIN_MATRIX.sub(matrix,source)
    source=re.sub(r"(?<![\w\\])det\s*\(\s*([A-Za-z][A-Za-z0-9_]*)\s*\)",
                  lambda match:r"$\det("+match.group(1)+")$",source)
    for index,token in enumerate(protected):
        source=source.replace(f"LRNPROTECTED{index}TOKEN",token)
    return lesson_math_markup(source)


class _RichTextBlock(QTextBrowser):
    def __init__(self,parent=None,*,theme="dark"):
        super().__init__(parent); self.setReadOnly(True); self.setOpenLinks(False); self.setFrameShape(QFrame.Shape.NoFrame)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.setLineWrapMode(QTextEdit.LineWrapMode.WidgetWidth)
        self.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse | Qt.TextInteractionFlag.TextBrowserInteraction)
        self.setSizePolicy(QSizePolicy.Policy.Expanding,QSizePolicy.Policy.Preferred); self.setMinimumSize(0,0)
        light=theme=="light"; foreground="#17242d" if light else "#e7edf6"
        self.setStyleSheet(f"background:transparent;border:0;padding:0;color:{foreground};font-family:Inter,'Segoe UI',sans-serif;font-size:14px")
        border="#c9c1b7" if light else "#385064"; muted="#52616a" if light else "#b7cad6"
        code="#f1ece5" if light else "#101b25"
        self.document().setDefaultStyleSheet(f"body{{font-family:Inter,'Segoe UI',sans-serif;font-size:14px;line-height:1.6;color:{foreground}}} table{{border-collapse:collapse;width:100%}} th,td{{border:1px solid {border};padding:5px 8px}} blockquote{{border-left:3px solid #31c7d0;margin:4px 0;padding:2px 10px;color:{muted}}} pre{{white-space:pre-wrap;background:{code};padding:8px;border-radius:6px}}")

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
        value=re.sub(r"`([^`]+)`",r"<code>\1</code>",value)
        value=re.sub(r"\*\*(.+?)\*\*",r"<strong>\1</strong>",value)
        value=re.sub(r"(?<!\*)\*([^*]+)\*(?!\*)",r"<em>\1</em>",value)
        return value
    def flush_paragraph():
        if paragraph:
            blocks.append("<p style='margin:0 0 9px;line-height:1.55'>"+"<br>".join(paragraph)+"</p>")
            paragraph.clear()
    def list_markup(start):
        marker=re.match(r"^(\s*)([-*+]|\d+[.)])\s+(.*)$",raw_lines[start])
        base_indent=len(marker.group(1).expandtabs(4)); ordered=marker.group(2)[0].isdigit()
        items=[]; cursor=start
        while cursor<len(raw_lines):
            found=re.match(r"^(\s*)([-*+]|\d+[.)])\s+(.*)$",raw_lines[cursor])
            if not found or len(found.group(1).expandtabs(4))<base_indent:break
            indent=len(found.group(1).expandtabs(4))
            if indent>base_indent:
                if not items: break
                nested,nxt=list_markup(cursor)
                items[-1]+=nested;cursor=nxt;continue
            if found.group(2)[0].isdigit()!=ordered:break
            items.append("<li style='margin:2px 0'>"+inline(found.group(3)))
            cursor+=1
            while cursor<len(raw_lines) and not raw_lines[cursor].strip():
                next_nonblank=cursor+1
                if next_nonblank>=len(raw_lines) or not re.match(r"^\s*(?:[-*+]|\d+[.)])\s+",raw_lines[next_nonblank]):break
                cursor+=1
            if cursor<len(raw_lines) and re.match(r"^\s+.+$",raw_lines[cursor]) and not re.match(r"^\s*(?:[-*+]|\d+[.)])\s+",raw_lines[cursor]):
                items[-1]+="<br>"+inline(raw_lines[cursor].strip());cursor+=1
        tag="ol" if ordered else "ul"
        start_value=f" start='{int(marker.group(2)[:-1])}'" if ordered else ""
        return f"<{tag}{start_value} style='margin:0 0 10px;padding-left:22px;line-height:1.45'>"+"".join(item+"</li>" for item in items)+f"</{tag}>",cursor
    while index<len(raw_lines):
        raw=raw_lines[index]
        if not raw.strip():
            flush_paragraph(); index+=1; continue
        quote=re.match(r"^\s*>\s?(.*)$",raw)
        if quote:
            flush_paragraph(); quoted=[inline(quote.group(1))]
            index+=1
            while index<len(raw_lines):
                item=re.match(r"^\s*>\s?(.*)$",raw_lines[index])
                if not item:break
                quoted.append(inline(item.group(1)));index+=1
            blocks.append("<blockquote>"+"<br>".join(quoted)+"</blockquote>");continue
        if "|" in raw and index+1<len(raw_lines) and separator.match(raw_lines[index+1]):
            flush_paragraph(); header=cells(raw); index+=2; rows=[]
            while index<len(raw_lines) and "|" in raw_lines[index]:rows.append(cells(raw_lines[index])); index+=1
            rendered=["<table width='100%' style='border-collapse:collapse;table-layout:fixed;margin:4px 0 10px'>"]
            for row_index,row in enumerate([header,*rows]):
                tag="th" if row_index==0 else "td"; content="".join(f"<{tag} style='padding:6px 8px;border:1px solid #304250;word-wrap:break-word;text-align:left'>{inline(value)}</{tag}>" for value in row)
                rendered.append("<tr>"+content+"</tr>")
            rendered.append("</table>"); blocks.append("".join(rendered)); continue
        if re.match(r"^\s*([-*_])(?:\s*\1){2,}\s*$",raw):
            flush_paragraph(); blocks.append("<hr style='border:0;border-top:1px solid #385064;margin:7px 0'>"); index+=1; continue
        heading=re.match(r"^\s{0,3}(#{1,6})\s+(.*)$",raw)
        if heading:
            flush_paragraph(); level=min(5,len(heading.group(1))+1)
            blocks.append(f'<h{level} style="margin:6px 0 8px;line-height:1.3">{inline(heading.group(2))}</h{level}>'); index+=1; continue
        if re.match(r"^\s*(?:[-*+]|\d+[.)])\s+",raw):
            flush_paragraph(); markup,index=list_markup(index);blocks.append(markup);continue
        paragraph.append(inline(raw)); index+=1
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


def _recover_math_escapes(source):
    """Repair control characters caused by common single-escaped JSON sequences."""
    value=(str(source).replace("\x08egin",r"\begin").replace("\right",r"\right")
           .replace("\frac",r"\frac").replace("\text",r"\text"))
    environments="pmatrix|bmatrix|Bmatrix|vmatrix|Vmatrix|matrix|smallmatrix|array|cases|aligned|gathered|gather|align|equation|multline"
    return re.sub(r"\\(begin|end)("+environments+r")\b",r"\\\1{\2}",value)


class MathTextWidget(QWidget):
    """Render Markdown text and formulas; unsupported math degrades per token."""

    def __init__(self,text,parent=None,*,max_width=None):
        super().__init__(parent); self.setObjectName("MathText")
        self.render_width=max_width or 640
        self.content_alignment="left"
        self.content_font_size=14
        self.setSizePolicy(QSizePolicy.Policy.Expanding,QSizePolicy.Policy.Preferred); self.setMinimumWidth(0)
        layout=QVBoxLayout(self); layout.setContentsMargins(0,0,0,0); layout.setSpacing(4)
        source=str(text or "")[:20000]
        self._source=source; self._layout=layout; self._reflow_queued=False
        app = QApplication.instance()
        self._theme = "light" if app and app.property("_lrnmath_theme") == "light" else "dark"
        self._populate(source)

    def _math_html(self, token, color):
        latex=token
        if token.startswith("$$"):latex=token[2:-2]
        elif token.startswith((r"\(",r"\[")):latex=token[2:-2]
        elif token.startswith("$"):latex=token[1:-1]
        latex=normalize_math(latex)
        try:
            if _MATRIX_ENV.search(latex):
                matrix_image=matrix_data_uri(latex,self._theme)
                if matrix_image:
                    return '<img alt="'+html.escape(token,quote=True)+'" src="'+matrix_image+'" style="display:inline-block;vertical-align:middle;max-width:100%;object-fit:contain">'
                parts=_matrix_parts(latex)
                if parts:
                    _env, rows, _separators, left, right, prefix, suffix = parts
                    rendered_rows=[]
                    for row in rows:
                        rendered_cells=[]
                        for cell in row:
                            data=formula_data_uri(cell,False,self._theme)
                            if data:
                                rendered_cells.append(f'<img alt="{html.escape(cell,quote=True)}" src="{data}" style="vertical-align:middle;max-width:100%;max-height:240px;object-fit:contain">')
                            else:
                                rendered_cells.append('<span>'+_fallback_math(cell)+'</span>')
                        rendered_rows.append('<span style="white-space:nowrap">'+'&nbsp;&nbsp;'.join(rendered_cells)+'</span>')
                    matrix='<span style="display:inline-block;vertical-align:middle;text-align:center">'+'<br>'.join(rendered_rows)+'</span>'
                    return ''.join(("<span>"+_fallback_math(prefix)+"</span>" if prefix else "",html.escape(left) if left else "",matrix,html.escape(right) if right else "", "<span>"+_fallback_math(suffix)+"</span>" if suffix else ""))
                return "<span style=\"font-family:Cambria Math,Segoe UI;color:"+color+"\">"+_fallback_math(token)+"</span>"
            data=formula_data_uri(latex,token.startswith(("$$",r"\[")),self._theme)
            if data:return "<img alt=\""+html.escape(token,quote=True)+"\" src=\""+data+"\" style=\"display:inline-block;max-width:100%;max-height:420px;object-fit:contain;vertical-align:middle\">"
        except Exception:
            pass
        return "<span style=\"font-family:Cambria Math,Segoe UI;color:"+color+"\">"+_fallback_math(token)+"</span>"

    def setTextInteractionFlags(self, flags):
        """Apply text selection/copy behavior to rich-text children."""
        for child in self.findChildren(QTextBrowser):
            child.setTextInteractionFlags(flags)

    def set_math_theme(self, theme):
        if self._theme != theme:
            self._theme = theme
            self._reflow()

    def set_content_alignment(self,alignment):
        """Set text alignment for rendered blocks without selecting document text."""
        self.content_alignment="center" if alignment in {"center",Qt.AlignmentFlag.AlignCenter} else "left"
        self._apply_content_alignment()

    def set_content_font_size(self,pixels):
        self.content_font_size=max(12,min(24,int(pixels)))
        self._apply_content_alignment()

    def _apply_content_alignment(self,browser=None):
        browsers=[browser] if browser is not None else self.findChildren(QTextBrowser)
        for child in browsers:
            base=child.document().defaultStyleSheet()
            base=re.sub(r"\s*body\s*\{[^}]*text-align\s*:[^;}]+;?[^}]*\}","",base,flags=re.I)
            child.document().setDefaultStyleSheet(base+f" body{{font-size:{self.content_font_size}px;text-align:{self.content_alignment}}}")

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
                lines=section.splitlines(); body="\n".join(lines[1:-1] if len(lines)>1 else lines)
                code=_RichTextBlock(theme=self._theme); code.set_html("<pre><code>"+html.escape(body,quote=False)+"</code></pre>")
                self._apply_content_alignment(code)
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
            if widget:
                widget.hide(); widget.setParent(None); widget.deleteLater()
        self._populate(self._source)

    def _render_section(self,layout,section):
        color = "#182c43" if self._theme == "light" else "#e7edf6"
        section=_recover_math_escapes(section)
        tokens=[]
        def preserve(match):
            tokens.append(match.group(0));return f"LRNMATHPLACEHOLDER{len(tokens)-1}TOKEN"
        protected=_MATH.sub(preserve,section)
        rendered=_markdown_html(protected,color)
        for index,token in enumerate(tokens):
            rendered=rendered.replace(f"LRNMATHPLACEHOLDER{index}TOKEN",self._math_html(token,color))
        block=_RichTextBlock(theme=self._theme);block.set_html(rendered);self._apply_content_alignment(block);layout.addWidget(block)

