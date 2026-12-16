"""Published question practice; answers are checked only by the server."""
from ui.i18n import bind_message as _bind_ui_message, tr as _ui_tr
import logging
from uuid import uuid4

from PySide6.QtCore import Qt, QObject, QThread, Signal, QUrl
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import (QWidget, QVBoxLayout, QHBoxLayout, QLabel, QPushButton,
                               QLineEdit, QCheckBox, QComboBox, QProgressBar)

from core.lesson_ids import stable_id
from ui.i18n import bind_message, language_state, message, tr

log = logging.getLogger("lrnmath.questions")
_active_requests = set()
_reaper = None


def active_practice_requests():
    """Strongly held threads that the window must drain before quitting Qt."""
    return tuple(_active_requests)


class _RequestReaper(QObject):
    def retire(self):
        worker=self.sender()
        if worker is None:return
        _active_requests.discard(worker)
        worker.deleteLater()


def _request_reaper():
    global _reaper
    if _reaper is None:_reaper=_RequestReaper()
    return _reaper


class PracticeRequest(QThread):
    done = Signal(object)
    failed = Signal(str)

    def __init__(self, client, topic_id, question=None, answer=None, request_id=None, parent=None):
        super().__init__(parent)
        self.client, self.topic_id = client, topic_id
        self.question, self.answer, self.request_id = question, answer, request_id
        self.language=language_state.language

    def run(self):
        if self.isInterruptionRequested():return
        try:
            if self.question is None:
                result = self.client.api_request("GET", f"/topics/{self.topic_id}/questions",
                    params={"lang":self.language})
            else:
                result = self.client.api_request("POST", "/attempts",
                    {"question_id": self.question["id"], "answer": self.answer},
                    params={"lang":self.language},
                    headers={"Idempotency-Key": self.request_id})
            if not self.isInterruptionRequested():self.done.emit(result)
        except Exception as error:
            if self.isInterruptionRequested():return
            log.warning("practice_api_failed topic_id=%s question_id=%s status=%s reason=%s",
                        self.topic_id, self.question.get("id") if self.question else None,
                        getattr(error, "status_code", None), type(error).__name__)
            self.failed.emit(str(error)[:280])


class OnlinePracticeWidget(QWidget):
    def __init__(self, client, subject, topic, fallback, parent=None):
        super().__init__(parent)
        self.client, self.subject, self.topic, self.fallback = client, subject, topic, fallback
        self.topic_id = stable_id(topic)
        self.subject_id = stable_id(subject)
        self.questions, self.index, self.worker, self.pending_id, self.pending_answer = [], 0, None, None, None
        self.awaiting_grade = False
        self._request_active = False
        self._disposed = False
        self._grade_complete = False
        layout = QVBoxLayout(self)
        self.status = QLabel("Получаем опубликованные вопросы…")
        self.status.setWordWrap(True); layout.addWidget(self.status)
        self.progress = QProgressBar(); self.progress.setRange(0, 0); layout.addWidget(self.progress)
        self.prompt = QLabel(); self.prompt.setWordWrap(True); layout.addWidget(self.prompt)
        self.image_link = QPushButton("Открыть иллюстрацию")
        self.image_link.hide(); layout.addWidget(self.image_link)
        self.answers = QVBoxLayout(); layout.addLayout(self.answers)
        self.feedback = QLabel(); self.feedback.setWordWrap(True); layout.addWidget(self.feedback)
        buttons = QHBoxLayout()
        self.submit = QPushButton("Проверить ответ"); self.submit.clicked.connect(self._submit); buttons.addWidget(self.submit)
        self.next = QPushButton("Следующий вопрос"); self.next.clicked.connect(self._next); buttons.addWidget(self.next)
        self.reload = QPushButton("Обновить вопросы"); self.reload.clicked.connect(self._load); buttons.addWidget(self.reload)
        self.local = QPushButton("Локальная практика"); self.local.clicked.connect(self._fallback); buttons.addWidget(self.local)
        layout.addLayout(buttons); layout.addStretch()
        self._set_busy(True); self._load()

    def _set_busy(self, busy):
        self.submit.setEnabled(not busy and bool(self.questions) and not self._grade_complete)
        self.next.setEnabled(not busy and bool(self.questions) and not self.awaiting_grade)
        self.reload.setEnabled(not busy and not self.awaiting_grade)
        self.local.setEnabled(not busy)
        self.progress.setVisible(busy)

    def _request(self, question=None, answer=None):
        if self._request_active or self._disposed:return False
        self._request_active = True
        self._set_busy(True)
        worker = PracticeRequest(self.client, self.topic_id, question, answer, self.pending_id)
        self.worker = worker
        _active_requests.add(worker)
        worker.done.connect(self._loaded if question is None else self._graded)
        worker.failed.connect(self._failed)
        worker.finished.connect(self._request_finished)
        worker.finished.connect(_request_reaper().retire)
        worker.destroyed.connect(self._worker_destroyed)
        self.destroyed.connect(worker.requestInterruption)
        try:worker.start()
        except RuntimeError:
            _active_requests.discard(worker)
            self.worker=None;self._request_active=False
            worker.deleteLater()
            self._set_busy(False)
            raise
        return True

    def _request_finished(self):
        worker=self.sender()
        if worker is not self.worker:return
        self.worker=None
        self._request_active=False
        if not self._disposed:self._set_busy(False)

    def _worker_destroyed(self,worker=None):
        if worker is self.worker:
            self.worker=None
            self._request_active=False

    def _load(self):
        if self._request_active or self._disposed:return
        _bind_ui_message(self.status, "Получаем опубликованные вопросы…", setter='setText')
        self._request()

    def _loaded(self, payload):
        if self._disposed:return
        rows = payload.get("items", []) if isinstance(payload, dict) else []
        unique = {}
        for row in rows:
            if not isinstance(row, dict): continue
            reason = None
            if row.get("topic_id") != self.topic_id: reason = "topic_id_mismatch"
            elif not row.get("id") or not row.get("question_text"): reason = "missing_fields"
            elif row.get("question_type") not in {"choice", "multi_choice", "numeric", "short_text", "matching", "fill_blank"}: reason = "unsupported_type"
            if reason:
                log.info("practice_question_excluded id=%s topic_id=%s active=%s source=api reason=%s",
                         row.get("id"), row.get("topic_id"), True, reason)
            else: unique[row["id"]] = row
        self.questions = list(unique.values()); self.index = 0; self.pending_id = None; self.pending_answer = None
        self.awaiting_grade = False
        self._grade_complete = False
        log.info("practice_api_result topic_id=%s subject_id=%s source=api returned=%s accepted=%s",
                 self.topic_id, self.subject_id, len(rows), len(self.questions))
        self.status.setText(f"Опубликовано вопросов: {len(self.questions)}" if self.questions else "Опубликованных вопросов пока нет.")
        self._show()

    def _failed(self, message):
        if self._disposed:return
        bind_message(self.status,"Не удалось получить ответ API. Локальная практика доступна ниже.")
        self.awaiting_grade=False

    def _clear_answers(self):
        while self.answers.count():
            item = self.answers.takeAt(0)
            if item.widget(): item.widget().deleteLater()

    def _show(self):
        self._clear_answers(); self.feedback.clear()
        if not self.questions:
            self.prompt.clear(); return
        row = self.questions[self.index]
        self.prompt.setText(f"{self.index + 1} / {len(self.questions)} · {row['question_text']}")
        image_url = row.get("image_url")
        self.image_link.setVisible(isinstance(image_url,str) and image_url.startswith("https://"))
        if self.image_link.isVisible():
            try:self.image_link.clicked.disconnect()
            except RuntimeError:pass
            self.image_link.clicked.connect(lambda _=False, url=image_url:QDesktopServices.openUrl(QUrl(url)))
        kind = row["question_type"]
        self.inputs = []
        if kind in ("choice", "multi_choice"):
            for option in row.get("options", []):
                field = QCheckBox(option["text"]); field.setProperty("answer_id", option["id"])
                if kind == "choice":
                    field.toggled.connect(lambda checked, selected=field: [other.setChecked(False) for other in self.inputs if checked and other is not selected])
                self.answers.addWidget(field); self.inputs.append(field)
        elif kind == "matching":
            for prompt in row.get("match_prompts", []):
                self.answers.addWidget(QLabel(prompt))
                field = QComboBox(); field.addItem("Выберите", "")
                for choice in row.get("match_choices", []): field.addItem(choice, choice)
                self.answers.addWidget(field); self.inputs.append((prompt, field))
        else:
            count = row["question_text"].count("{{blank}}") if kind == "fill_blank" else 1
            for _ in range(max(1, count)):
                field = QLineEdit(); _bind_ui_message(field, "Введите ответ", setter='setPlaceholderText')
                self.answers.addWidget(field); self.inputs.append(field)
        log.info("practice_question_visible id=%s topic_id=%s active=true source=api", row["id"], self.topic_id)

    def _answer(self):
        kind = self.questions[self.index]["question_type"]
        if kind == "matching": return {prompt: field.currentData() for prompt, field in self.inputs}
        if kind in ("choice", "multi_choice"):
            selected = [field.property("answer_id") for field in self.inputs if field.isChecked()]
            return selected if kind == "multi_choice" else (selected[0] if selected else "")
        values = [field.text().strip() for field in self.inputs]
        return values if kind == "fill_blank" else values[0]

    def _submit(self):
        if not self.questions or self._request_active or self._disposed or self._grade_complete:return
        answer = self._answer()
        if answer in ("", [], {}) or (isinstance(answer, (dict, list)) and not all(answer.values())):
            _bind_ui_message(self.feedback, "Введите ответ перед проверкой.", setter='setText'); return
        if self.pending_id is None:
            self.pending_id = str(uuid4()); self.pending_answer = answer
        self.awaiting_grade = True
        _bind_ui_message(self.status, "Проверяем ответ на сервере…", setter='setText')
        self._request(self.questions[self.index], self.pending_answer)

    def _graded(self, result):
        if self._disposed:return
        self.awaiting_grade = False
        self._grade_complete = True
        _bind_ui_message(self.status, "Ответ проверен сервером.", setter='setText')
        self.feedback.setText((tr("Верно. ") if result.get("is_correct") else tr("Неверно. ")) + (result.get("explanation") or ""))

    def _next(self):
        if not self.questions or self._request_active or self._disposed:return
        self.index = (self.index + 1) % len(self.questions)
        self.pending_id = None; self.pending_answer = None; self.awaiting_grade = False
        self._grade_complete = False
        self._show(); self._set_busy(False)

    def _fallback(self):
        if self._request_active:return
        widget = self.fallback()
        layout = self.parentWidget().layout()
        if layout:
            layout.replaceWidget(self, widget)
            self.hide(); self.deleteLater()

    def closeEvent(self,event):
        self._disposed=True
        if self.worker is not None:self.worker.requestInterruption()
        super().closeEvent(event)
