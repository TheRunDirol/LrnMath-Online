"""Compact notification center dialog for Desktop."""
from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (QDialog, QVBoxLayout, QHBoxLayout, QLabel, QListWidget,
    QListWidgetItem, QPushButton, QTextBrowser)

from core.date_format import format_ru_datetime


class NotificationCenterDialog(QDialog):
    stateChanged=Signal(object)
    def __init__(self, store, parent=None):
        super().__init__(parent)
        self.store=store
        self.setWindowTitle("Уведомления LrnMath")
        self.setMinimumSize(380,440);self.resize(430,520)
        root=QVBoxLayout(self);root.setContentsMargins(14,14,14,14);root.setSpacing(9)
        heading=QHBoxLayout();title=QLabel("Уведомления");title.setStyleSheet("font-size:17px;font-weight:800");heading.addWidget(title);heading.addStretch()
        self.mark_all=QPushButton("Прочитать все");self.mark_all.clicked.connect(self._mark_all);heading.addWidget(self.mark_all);root.addLayout(heading)
        self.items=QListWidget();self.items.currentItemChanged.connect(self._show_detail);self.items.itemDoubleClicked.connect(self._mark_selected);root.addWidget(self.items,1)
        self.detail=QTextBrowser();self.detail.setMaximumHeight(95);self.detail.setOpenExternalLinks(False);root.addWidget(self.detail)
        controls=QHBoxLayout();self.mark_one=QPushButton("Отметить прочитанным");self.mark_one.clicked.connect(self._mark_selected);controls.addWidget(self.mark_one);controls.addStretch()
        close=QPushButton("Закрыть");close.clicked.connect(self.accept);controls.addWidget(close);root.addLayout(controls)
        self.refresh()

    def refresh(self):
        notifications=self.store.list();self.items.clear()
        for notification in notifications:
            prefix="" if notification.get("read") else "●  "
            text=f"{prefix}{notification.get('title','Уведомление')}\n{format_ru_datetime(notification.get('created_at'))}"
            row=QListWidgetItem(text);row.setData(Qt.ItemDataRole.UserRole,notification["id"])
            if not notification.get("read"):
                font=row.font();font.setBold(True);row.setFont(font)
            self.items.addItem(row)
        if self.items.count():self.items.setCurrentRow(0)
        else:self.detail.setText("Новых уведомлений пока нет.")
        self.mark_all.setEnabled(self.store.unread_count()>0)
        self.mark_one.setEnabled(False)

    def _current_notification(self):
        row=self.items.currentItem()
        if row is None:return None
        event_id=row.data(Qt.ItemDataRole.UserRole)
        return next((item for item in self.store.list() if item["id"]==event_id),None)

    def _show_detail(self,*_):
        item=self._current_notification()
        if not item:
            self.mark_one.setEnabled(False);return
        detail=f"{item.get('title','Уведомление')}\n{format_ru_datetime(item.get('created_at'))}\n\n{item.get('body','')}"
        if item.get("details"):detail+=f"\n\n{item['details']}"
        self.detail.setPlainText(detail)
        self.mark_one.setEnabled(not item.get("read",False))

    def _mark_selected(self,*_):
        row=self.items.currentItem()
        if row and self.store.mark_read(row.data(Qt.ItemDataRole.UserRole)):
            event_id=row.data(Qt.ItemDataRole.UserRole);self.refresh();self.stateChanged.emit({"read":event_id})

    def _mark_all(self):
        ids=[item["id"] for item in self.store.list() if not item.get("read")]
        if self.store.mark_all_read():self.refresh();self.stateChanged.emit({"read_all":ids})
