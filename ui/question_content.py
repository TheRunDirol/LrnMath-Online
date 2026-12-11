"""Resizable, non-executable renderers for CMS question materials."""
import math

from PySide6.QtCore import Qt, QRectF
from PySide6.QtGui import QColor, QPainter, QPen, QPainterPath
from PySide6.QtWidgets import QLabel, QTableWidget, QTableWidgetItem, QTextEdit, QSizePolicy, QWidget


class GraphMaterial(QWidget):
    def __init__(self, block, parent=None):
        super().__init__(parent)
        self.block=block
        self.points=self._points(block)
        self.setMinimumHeight(290)
        self.setSizePolicy(QSizePolicy.Policy.Expanding,QSizePolicy.Policy.Preferred)

    @staticmethod
    def _points(block):
        if block.get("type")=="points":
            return [(float(p["x"]),float(p["y"])) for p in block.get("points",[]) if isinstance(p,dict)]
        if isinstance(block.get("points"),list):
            return [(float(p[0]),float(p[1])) for p in block["points"] if isinstance(p,list) and len(p)==2]
        name=block.get("function")
        functions={"linear":lambda x:x,"quadratic":lambda x:x*x,"sin":math.sin,"cos":math.cos}
        fn=functions.get(name)
        return [(x/20,fn(x/20)) for x in range(-60,61)] if fn else []

    def paintEvent(self,event):
        painter=QPainter(self);painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.fillRect(self.rect(),QColor("#0a1a25"))
        bounds=QRectF(52,24,max(40,self.width()-76),max(40,self.height()-70))
        painter.setPen(QPen(QColor("#476579"),1));painter.drawRect(bounds)
        if not self.points:
            painter.setPen(QColor("#a8bac8"));painter.drawText(bounds,Qt.AlignmentFlag.AlignCenter,"Нет данных графика")
            return
        xs=[p[0] for p in self.points];ys=[p[1] for p in self.points]
        xmin,xmax=min(xs),max(xs);ymin,ymax=min(ys),max(ys)
        if xmax==xmin:xmax+=1;xmin-=1
        if ymax==ymin:ymax+=1;ymin-=1
        xpad=(xmax-xmin)*.04;ypad=(ymax-ymin)*.08
        xmin-=xpad;xmax+=xpad;ymin-=ypad;ymax+=ypad
        def position(x,y):
            return bounds.left()+(x-xmin)/(xmax-xmin)*bounds.width(),bounds.bottom()-(y-ymin)/(ymax-ymin)*bounds.height()
        painter.setPen(QPen(QColor("#587283"),1))
        if xmin<=0<=xmax:
            x,_=position(0,0);painter.drawLine(int(x),int(bounds.top()),int(x),int(bounds.bottom()))
        if ymin<=0<=ymax:
            _,y=position(0,0);painter.drawLine(int(bounds.left()),int(y),int(bounds.right()),int(y))
        painter.setPen(QColor("#a8bac8"))
        painter.drawText(4,int(bounds.bottom()),f"{ymin:.3g}")
        painter.drawText(4,int(bounds.top()+12),f"{ymax:.3g}")
        painter.drawText(int(bounds.left()),self.height()-12,f"{xmin:.3g}")
        painter.drawText(int(bounds.right()-45),self.height()-12,f"{xmax:.3g}")
        painter.setPen(QPen(QColor("#20dce8"),2))
        if self.block.get("type")=="points":
            painter.setBrush(QColor("#20dce8"))
            for index,(x,y) in enumerate(self.points):
                px,py=position(x,y);painter.drawEllipse(QRectF(px-4,py-4,8,8))
                label=str(self.block["points"][index].get("label") or "")
                if label:
                    painter.setPen(QColor("#d5e5f0"))
                    painter.drawText(QRectF(min(px+7,self.width()-110),max(4,py-25),100,22),
                                     Qt.AlignmentFlag.AlignLeft,label)
                    painter.setPen(QPen(QColor("#20dce8"),2))
        else:
            path=QPainterPath()
            for index,(x,y) in enumerate(self.points):
                px,py=position(x,y)
                if index:path.lineTo(px,py)
                else:path.moveTo(px,py)
            painter.drawPath(path)


def table_material(block):
    rows=block.get("rows") or []
    columns=max((len(row) for row in rows),default=0)
    table=QTableWidget(len(rows),columns)
    table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
    for r,row in enumerate(rows):
        for c,value in enumerate(row):table.setItem(r,c,QTableWidgetItem(str(value)))
    table.horizontalHeader().setStretchLastSection(True)
    table.setMinimumHeight(min(440,max(110,35*len(rows)+30)))
    return table


def code_material(block):
    editor=QTextEdit();editor.setReadOnly(True)
    editor.setPlainText(str(block.get("code") or ""))
    editor.setStyleSheet("font-family:Consolas,monospace")
    editor.setMinimumHeight(min(420,max(110,20*len(editor.toPlainText().splitlines())+30)))
    return editor
