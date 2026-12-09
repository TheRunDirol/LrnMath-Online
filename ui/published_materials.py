"""Offline reader for the published catalogue cached in this account's SQLite."""
import base64
from PySide6.QtCore import Qt
from PySide6.QtGui import QPixmap
from PySide6.QtWidgets import (QDialog,QVBoxLayout,QComboBox,QLabel,QScrollArea,
                                QWidget,QLineEdit,QPushButton,QCheckBox)
from ui.assessment import QuestionImage
from ui.formula_widget import FormulaWidget

class PublishedMaterials(QDialog):
    def __init__(self, db, sync, parent):
        super().__init__(parent)
        self.setWindowTitle("Опубликованные материалы")
        self.resize(760,600)
        self.db,self.sync=db,sync
        layout=QVBoxLayout(self)
        self.select=QComboBox()
        layout.addWidget(self.select)
        self.scroll=QScrollArea()
        self.scroll.setWidgetResizable(True)
        layout.addWidget(self.scroll)
        items=db.get_json_setting("online:catalog",{}) or {}
        for key,value in sorted(items.items(),key=lambda pair:tuple(pair[1]["record"][k] for k in ("subject","topic","title"))):
            row=value["record"]
            self.select.addItem(f"{row['subject']} / {row['topic']} · {row['title']}",row)
        self.select.currentIndexChanged.connect(self.render)
        self.render()

    def render(self,*_):
        host=QWidget()
        box=QVBoxLayout(host)
        self.scroll.setWidget(host)
        def text(value):
            label=QLabel(str(value))
            label.setTextFormat(Qt.TextFormat.PlainText)
            label.setWordWrap(True)
            box.addWidget(label)
        row=self.select.currentData()
        if not row:
            text("Опубликованных материалов пока нет. Проверьте синхронизацию.")
            return
        text(row["title"])
        content=row.get("content") or {}
        for field in ("definition","explanation"):
            if content.get(field):text(content[field])
        for formula in content.get("formulas",row.get("formulas",[])):
            if isinstance(formula,str):box.addWidget(FormulaWidget(formula,formula))
            elif isinstance(formula,dict):
                latex=formula.get("latex","")
                box.addWidget(FormulaWidget(latex,formula.get("plain_text") or latex))
        for src in content.get("images",[])+[row.get("image")]:
            if isinstance(src,str) and src.startswith("data:image/jpeg;base64,"):
                try:raw=base64.b64decode(src.partition(",")[2],validate=True)
                except ValueError:continue
                pix=QPixmap()
                if pix.loadFromData(raw,"JPEG"):box.addWidget(QuestionImage(pix))
        if row.get("kind"):
            if row.get("hint"):text(row["hint"])
            choices=[]
            if row["kind"]=="multi_choice":
                for option in row["options"]:
                    check=QCheckBox(option);box.addWidget(check);choices.append(check)
                answer=lambda:[c.text() for c in choices if c.isChecked()]
            elif row["kind"]=="choice":
                field=QComboBox();field.addItems(row["options"]);box.addWidget(field);answer=field.currentText
            else:
                field=QLineEdit();field.setPlaceholderText("Ваш ответ");box.addWidget(field);answer=field.text
            send=QPushButton("Сохранить ответ");box.addWidget(send)
            def save():
                value=answer()
                if not value:return
                owner=self.db.get_json_setting("online:active_user_id")
                if not owner:return
                with self.db.conn:
                    self.db._queue_online_event("attempt",dict(question_id=row["id"],subject=row["subject"],
                        topic=row["topic"],prompt=row["title"],answer=value))
                send.setDisabled(True);text("Ответ сохранён для проверки на сервере.");self.sync()
            send.clicked.connect(save)
        box.addStretch()
