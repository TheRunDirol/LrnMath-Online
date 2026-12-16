"""Non-blocking in-app tutor chat using the shared configured AI gateway."""
from ui.i18n import bind_message as _bind_ui_message, tr as _ui_tr

import json

from PySide6.QtCore import QEvent, Qt, QThread, Signal, QTimer
from PySide6.QtGui import QColor
from PySide6.QtWidgets import (
    QDialog, QFrame, QGraphicsDropShadowEffect, QHBoxLayout, QLabel, QMessageBox, QPlainTextEdit,
    QPushButton, QScrollArea, QSizePolicy, QVBoxLayout, QWidget,
)
from ui.math_text import MathTextWidget
from ui.i18n import language_state, message, retranslate_widgets, tr
from ui.pet_assets import pet_pixmap
from core.ai_config import active_ai_configured, active_provider_label
from core.ai_cancellation import AICancellableWorker


class GeminiWorker(QThread, AICancellableWorker):
    succeeded = Signal(str, list)
    failed = Signal(str)

    def __init__(self, prompt, history, system_instruction, gateway_factory=None, parent=None):
        super().__init__(parent)
        self.gateway_factory = gateway_factory
        self.prompt = prompt
        self.history = history
        self.system_instruction = system_instruction
        self._init_ai_cancellation()

    def run(self):
        try:
            if self.gateway_factory: gateway=self.gateway_factory()
            else:
                from core.ai_gateway import create_ai_gateway
                gateway=create_ai_gateway()
            self.bind_ai_gateway(gateway)
            if self.ai_request_cancelled():
                return
            answer, history = gateway.chat(self.prompt,self.history,self.system_instruction)
            if self.ai_request_cancelled():
                return
            self.succeeded.emit(answer,history)
        except Exception as exc:
            if not self.ai_request_cancelled():
                self.failed.emit(str(exc)[:500])
        finally:
            self.close_ai_gateway()


class PetChatDialog(QDialog):
    settingsRequested = Signal()

    def __init__(self, pet_name, topic=None, parent=None, *, initial_prompt=None, system_context=None, gateway_factory=None, database=None):
        super().__init__(parent)
        _bind_ui_message(self, "Чат с ИИ", setter='setWindowTitle')
        self.setObjectName("AiChat")
        self.setMinimumSize(520, 420)
        self.resize(760, 680)
        self.pet_name = pet_name
        self._conversation_started = False
        self.topic = topic
        self.history = []
        self.worker = None
        self._close_after_cancel = False
        self.initial_prompt=initial_prompt
        self.system_context=system_context or ""
        self.gateway_factory=gateway_factory
        self.database=database
        self._chat_state_key="ai_pet_chat_history_v1"
        self.pending_prompt=""

        outer = QVBoxLayout(self)
        outer.setContentsMargins(18, 16, 18, 16)
        outer.setSpacing(10)

        heading = QHBoxLayout()
        self.pet_image = QLabel()
        self.pet_image.setFixedSize(46, 46)
        self.pet_image.setPixmap(pet_pixmap(pet_name, 46))
        heading.addWidget(self.pet_image)
        titlebox = QVBoxLayout()
        title = QLabel(pet_name)
        self.title_label = title
        title.setStyleSheet("font-size:18px;font-weight:800;color:#00d8e7")
        subtitle = QLabel("Спросите о теме, формуле или решении задачи.")
        subtitle.setObjectName("Muted")
        titlebox.addWidget(title)
        titlebox.addWidget(subtitle)
        heading.addLayout(titlebox, 1)
        clear = QPushButton("Очистить чат")
        clear.clicked.connect(self.clear_chat)
        heading.addWidget(clear, 0, Qt.AlignmentFlag.AlignTop)
        outer.addLayout(heading)

        self.scroll = QScrollArea()
        self.scroll.setWidgetResizable(True)
        self.scroll.setFrameShape(QFrame.Shape.NoFrame)
        self.scroll.setStyleSheet("QScrollArea, QScrollArea > QWidget, QScrollArea > QWidget > QWidget { background: transparent; }")
        self.scroll.viewport().setAutoFillBackground(False)
        self.scroll.viewport().setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.transcript = QWidget()
        self.transcript.setAutoFillBackground(False)
        self.transcript.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.messages = QVBoxLayout(self.transcript)
        self.messages.setContentsMargins(2, 4, 2, 4)
        self.messages.setSpacing(8)
        self.transcript.setMinimumWidth(0); self.transcript.setSizePolicy(QSizePolicy.Policy.Expanding,QSizePolicy.Policy.Preferred)
        self.messages.addStretch(1)
        self.scroll.setWidget(self.transcript)
        outer.addWidget(self.scroll, 1)

        self.status = QLabel()
        self.status.setObjectName("Muted")
        self.status.setWordWrap(True)
        outer.addWidget(self.status)
        self.settings_link = QPushButton("Настройки ИИ")
        self.settings_link.setObjectName("Ghost")
        self.settings_link.clicked.connect(self.settingsRequested.emit)
        self.settings_link.setVisible(not active_ai_configured())
        outer.addWidget(self.settings_link, 0, Qt.AlignmentFlag.AlignLeft)

        composer = QHBoxLayout()
        self.input = QPlainTextEdit()
        _bind_ui_message(self.input, "Напишите вопрос… (Ctrl+Enter — отправить)", setter='setPlaceholderText')
        self.input.setFixedHeight(72)
        self.input.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        composer.addWidget(self.input, 1)
        self.send = QPushButton("Отправить  ➤")
        self.send.setObjectName("Accent")
        self.send.setMinimumHeight(42)
        self.send.clicked.connect(self.send_message)
        composer.addWidget(self.send)
        outer.addLayout(composer)
        self.input.installEventFilter(self)

        configured = active_ai_configured()
        self.ai_configured = configured
        if configured:
            self._welcome_bubble = self.add_message("assistant", self._welcome_text())
        else:
            self._welcome_bubble = self.add_message("assistant", "ИИ не настроен. Укажите ключ доступа в локальных настройках запуска приложения.")
        self._restore_chat_history()
        if not configured:
            _bind_ui_message(self.status, "Подключение недоступно: проверьте локальную настройку ИИ.", setter='setText')
        else:
            _bind_ui_message(self.status, "Подключение настроено. Готов к вопросам.", setter='setText')
            if initial_prompt:
                self.input.setPlainText(initial_prompt)
                QTimer.singleShot(100,self.send_message)
        language_state.changed.connect(self.refresh_language)
        self.refresh_language()

    def eventFilter(self, watched, event):
        if watched is self.input and event.type() == QEvent.Type.KeyPress:
            if event.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter) and event.modifiers() & Qt.KeyboardModifier.ControlModifier:
                self.send_message()
                return True
        return super().eventFilter(watched, event)

    def add_message(self, role, text):
        bubble = QFrame()
        bubble.setObjectName("ChatUser" if role == "user" else "ChatAssistant")
        bubble.setMinimumWidth(0); bubble.setSizePolicy(QSizePolicy.Policy.Expanding,QSizePolicy.Policy.Preferred)
        bubble.setMaximumWidth(min(max(160,self.scroll.viewport().width()-18),1100))
        shadow=QGraphicsDropShadowEffect(bubble); shadow.setBlurRadius(14); shadow.setOffset(0,2)
        shadow.setColor(QColor(0,0,0,38)); bubble.setGraphicsEffect(shadow)
        layout = QVBoxLayout(bubble)
        layout.setContentsMargins(12, 9, 12, 9)
        layout.setSpacing(4)
        label = QLabel("Вы" if role == "user" else self.pet_name)
        label.setStyleSheet("font-size:10px;font-weight:800;color:#00d8e7")
        body = MathTextWidget(text,bubble,max_width=max(150,self.scroll.viewport().width()-44))
        body.setMinimumWidth(0); body.setSizePolicy(QSizePolicy.Policy.Expanding,QSizePolicy.Policy.Preferred)
        body.setMaximumWidth(max(220,self.scroll.viewport().width()-24))
        layout.addWidget(label)
        layout.addWidget(body)
        self.messages.insertWidget(self.messages.count() - 1, bubble)
        QTimer.singleShot(0,self._scroll_to_bottom)
        return bubble

    def set_pet_name(self, pet_name):
        self.pet_name = str(pet_name)
        _bind_ui_message(self, "Чат с ИИ", setter='setWindowTitle')
        self.title_label.setText(tr(self.pet_name))
        self.pet_image.setPixmap(pet_pixmap(self.pet_name, 46))
        # Keep the conversation intact while updating its welcome card.
        if self._welcome_bubble:
            labels = self._welcome_bubble.findChildren(QLabel)
            if labels:
                labels[0].setText(self.pet_name)
            body = self._welcome_bubble.findChild(MathTextWidget)
            if body:
                body.set_text(self._welcome_text())

    def _welcome_text(self):
        if not self.ai_configured:
            return tr("ИИ не настроен. Укажите ключ доступа в локальных настройках запуска приложения.")
        return (message("Я {name}, ваш ИИ-помощник. Задайте вопрос, и я объясню по шагам.", name=tr(self.pet_name))
                + (message(" Сейчас открыта тема: «{topic}».", topic=tr(self.topic)) if self.topic else ""))

    def refresh_language(self, *_):
        retranslate_widgets(self, language_state.language)
        self.title_label.setText(tr(self.pet_name))
        if self._welcome_bubble:
            body = self._welcome_bubble.findChild(MathTextWidget)
            if body:
                body.set_text(self._welcome_text())

    def _save_chat_state(self):
        if self.database is not None:
            self.database.set_json_setting(self._chat_state_key, {
                "provider_history": self.history[-24:],
                "transcript": self.transcript[-100:],
            })

    def _restore_chat_history(self):
        self.transcript=[]
        if self.database is None:
            return
        saved=self.database.get_json_setting(self._chat_state_key,{}) or {}
        if not isinstance(saved,dict):
            return
        provider_history=saved.get("provider_history",[])
        transcript=saved.get("transcript",[])
        self.history=provider_history[-24:] if isinstance(provider_history,list) else []
        if not isinstance(transcript,list):
            return
        for item in transcript[-100:]:
            if (not isinstance(item,dict) or item.get("role") not in {"user","assistant"}
                    or not isinstance(item.get("text"),str)):
                continue
            text=item["text"][:20000]
            self.transcript.append({"role":item["role"],"text":text})
            self.add_message(item["role"],text)
        self._conversation_started=bool(self.transcript)

    def _record_transcript(self, role, text):
        self.transcript.append({"role":role,"text":str(text)[:20000]})
        self.transcript=self.transcript[-100:]
        self._save_chat_state()

    def _scroll_to_bottom(self):
        bar=self.scroll.verticalScrollBar(); bar.setValue(bar.maximum())

    def resizeEvent(self,event):
        super().resizeEvent(event)
        bar=self.scroll.verticalScrollBar(); was_at_bottom=bar.value()>=bar.maximum()-4
        width=max(160,self.scroll.viewport().width()-18)
        for index in range(self.messages.count()-1):
            bubble=self.messages.itemAt(index).widget()
            if not bubble:continue
            bubble.setMaximumWidth(min(width,1100))
            body=bubble.findChild(MathTextWidget)
            if body:body.setMaximumWidth(max(130,width-24))
        if was_at_bottom:QTimer.singleShot(0,self._scroll_to_bottom)

    def send_message(self):
        prompt = self.input.toPlainText().strip()
        if not prompt:
            return
        if len(prompt)>6000:
            _bind_ui_message(self.status, "Сообщение слишком длинное. Ограничение — 6000 символов.", setter='setText')
            return
        if not active_ai_configured():
            self.settings_link.setVisible(True)
            _bind_ui_message(self.status,"Настройте {provider}: введите API-ключ в разделе настроек ИИ.",provider=active_provider_label)
            return
        if self.worker and self.worker.isRunning():
            return

        self.add_message("user", prompt)
        self._conversation_started = True
        self._record_transcript("user",prompt)
        self.pending_prompt=prompt
        self.input.clear()
        self.status.setText(message("{name} печатает…", name=tr(self.pet_name)))
        self.send.setEnabled(False)
        self.input.setEnabled(False)
        topic_context = f"Текущая тема ученика: {self.topic}." if self.topic else ""
        language=language_state.language
        language_rule={
            "ru":"Отвечай по-русски, если ученик прямо не попросил другой язык или перевод.",
            "kk":"Қазақ тілінде жауап бер, егер оқушы басқа тілде жауап беруді немесе аударуды тікелей сұрамаса.",
            "en":"Reply in English unless the student explicitly asks for another language or a translation.",
        }.get(language,"Отвечай по-русски, если ученик прямо не попросил другой язык или перевод.")
        system_instruction = (
            f"Ты — {self.pet_name}, доброжелательный ИИ-компаньон приложения LrnMath. "
            f"{language_rule} Объясняй математику "
            "понятно и по шагам, проверяй вычисления, задавай уточняющий вопрос при нехватке "
            "условия. Не выдумывай факты о программе или успеваемости ученика. "
            "Формулы оформляй корректным LaTeX: $...$ внутри текста и $$...$$ отдельной строкой. "
            "Матрицы записывай через \\begin{pmatrix}...\\end{pmatrix}, определители через \\det(A). "
            "Не пиши степени и дроби обычным текстом, если можно использовать LaTeX. "
            "Длинные преобразования разбивай на отдельные строки и объясняй обозначения. "
            f"{topic_context} {self.system_context}"
        )
        bounded_history=list(self.history[-12:])
        while bounded_history and len(json.dumps(bounded_history,ensure_ascii=False))>16000:
            bounded_history.pop(0)
        self.worker = GeminiWorker(prompt, bounded_history, system_instruction, self.gateway_factory, self)
        self.worker.succeeded.connect(self.on_answer)
        self.worker.failed.connect(self.on_error)
        self.worker.finished.connect(self._worker_finished)
        self.worker.start()

    def on_answer(self, answer, history):
        self.history = history
        self.add_message("assistant", answer)
        self._record_transcript("assistant",answer)
        self.pending_prompt=""
        _bind_ui_message(self.status, "Ответ получен. Готов к вопросам.", setter='setText')
        self._finish_request()

    def on_error(self, error):
        self.status.setText(error if error.startswith(("ИИ ", "Достигнут лимит")) else f"Не удалось получить ответ: {error}")
        if self.pending_prompt:
            self.input.setPlainText(self.pending_prompt)
            cursor=self.input.textCursor(); cursor.movePosition(cursor.MoveOperation.End); self.input.setTextCursor(cursor)
        self._finish_request()

    def _finish_request(self):
        self.send.setEnabled(True)
        self.input.setEnabled(True)
        self.input.setFocus()

    def _worker_finished(self):
        worker = self.worker
        self.worker = None
        if worker:
            worker.deleteLater()
        if self._close_after_cancel:
            self._close_after_cancel = False
            QTimer.singleShot(0, self.close)

    def clear_chat(self):
        if self.worker and self.worker.isRunning():
            return
        while self.messages.count() > 1:
            item = self.messages.takeAt(0)
            widget = item.widget()
            if widget:
                widget.deleteLater()
        self.history.clear()
        self.transcript=[]
        self._conversation_started = False
        self._save_chat_state()
        configured = active_ai_configured()
        self.ai_configured = configured
        if configured:
            self._welcome_bubble = self.add_message("assistant", self._welcome_text())
            self.status.setText("")
        else:
            self._welcome_bubble = self.add_message("assistant", self._welcome_text())
            _bind_ui_message(self.status, "Подключение недоступно: проверьте локальную настройку ИИ.", setter='setText')

    def closeEvent(self, event):
        if self.worker and self.worker.isRunning():
            self._close_after_cancel = True
            self.worker.cancel_ai_request()
            _bind_ui_message(self.status, "Отменяю текущий запрос…", setter='setText')
            event.ignore()
            return
        super().closeEvent(event)
