"""Explicit, lesson-grounded AI explanation and supplemental-content actions."""

import json

from PySide6.QtCore import QThread, Signal
from PySide6.QtWidgets import (QDialog, QDialogButtonBox, QFrame, QHBoxLayout, QLabel,
    QComboBox, QLineEdit, QPushButton, QPlainTextEdit, QVBoxLayout, QWidget)

from core.ai_models import GeneratedExplanation, GeneratedLessonContent
from core.ai_prompts import EXPLANATION_SCHEMA, LESSON_CONTENT_SCHEMA, additional_content_prompt, lesson_context_prompt
from ui.math_text import MathTextWidget
from core.ai_cancellation import AICancellableWorker
from core.user_messages import user_error_message


class AIStudyWorker(QThread, AICancellableWorker):
    succeeded=Signal(object, str)
    failed=Signal(str)

    def __init__(self,action,prompt,schema,*,content=False,gateway_factory=None,parent=None):
        super().__init__(parent); self.action=action; self.prompt=prompt; self.schema=schema; self.content=content; self.gateway_factory=gateway_factory
        self._init_ai_cancellation()

    def run(self):
        try:
            if self.gateway_factory: gateway=self.gateway_factory()
            else:
                from core.ai_gateway import create_ai_gateway
                gateway=create_ai_gateway()
            self.bind_ai_gateway(gateway)
            if self.ai_request_cancelled():return
            payload=gateway.generate_json(self.prompt,self.schema,
                system_instruction="Ты — учебный помощник LrnMath. Действуй только по данному уроку. Отвечай на русском и соблюдай JSON-схему. Формулы записывай корректным LaTeX ($...$ или $$...$$), матрицы — в matrix-окружениях, определители — через \\det(A). Длинные решения разбивай на отдельные шаги и объясняй обозначения.",
                max_output_tokens=4500)
            result=GeneratedLessonContent.from_dict(payload) if self.content else GeneratedExplanation.from_dict(payload)
            if not self.ai_request_cancelled():self.succeeded.emit(result,"content" if self.content else "explanation")
        except Exception as exc:
            if not self.ai_request_cancelled():self.failed.emit(user_error_message(exc,"Не удалось получить объяснение. Проверьте соединение и попробуйте ещё раз."))
        finally:self.close_ai_gateway()


class AIStudyActionsWidget(QWidget):
    ACTIONS=("Объяснить проще","Подробное объяснение","Покажи другой пример","Дай подсказку","Объясни мою ошибку")

    def __init__(self,db,subject,topic,lesson,pet_name,*,gateway_factory=None,parent=None):
        super().__init__(parent); self.db=db; self.subject=subject; self.topic=topic; self.lesson=lesson
        self.pet_name=pet_name; self.gateway_factory=gateway_factory; self.worker=None; self.last_content=None
        frame=QFrame(); frame.setObjectName("Card"); box=QVBoxLayout(frame); box.setContentsMargins(14,12,14,12); box.setSpacing(8)
        title=QLabel("ИИ-помощник по материалу урока"); title.setStyleSheet("font-size:14px;font-weight:750"); box.addWidget(title)
        self.error_examples=[item for item in lesson.get("examples",[]) if item.get("answer") and item.get("solution_steps")]
        error_context=QHBoxLayout(); self.example_box=QComboBox(); self.example_box.addItem("Выберите разобранный пример для разбора ошибки")
        for index,example in enumerate(self.error_examples):self.example_box.addItem(f"Пример {index+1}: {example.get('problem','')[:75]}",index)
        self.student_answer=QLineEdit(); self.student_answer.setPlaceholderText("Ваш ответ / шаг, который вызвал затруднение")
        error_context.addWidget(self.example_box,1); error_context.addWidget(self.student_answer,2); box.addLayout(error_context)
        row=QHBoxLayout()
        for action in self.ACTIONS:
            button=QPushButton(action); button.clicked.connect(lambda _=False,name=action:self.request_explanation(name)); row.addWidget(button)
        box.addLayout(row)
        content_row=QHBoxLayout(); self.content_type=QComboBox(); self.content_type.addItem("Дополнительный пример", "example"); self.content_type.addItem("Упражнение с решением", "exercise"); self.content_type.addItem("Объяснение формулы", "formula_explanation"); self.content_type.addItem("Вопрос для повторения", "recall_question"); self.content_button=QPushButton("Создать дополнительный материал")
        self.content_button.clicked.connect(self.request_content); content_row.addWidget(self.content_type); content_row.addWidget(self.content_button); box.addLayout(content_row)
        self.status=QLabel("Запросы отправляются только после нажатия. Ответы опираются на текущий JSON-урок."); self.status.setObjectName("Muted"); self.status.setWordWrap(True); box.addWidget(self.status)
        layout=QVBoxLayout(self); layout.setContentsMargins(0,0,0,0); layout.addWidget(frame)

    def _set_busy(self,busy):
        for button in self.findChildren(QPushButton):button.setEnabled(not busy)

    def request_explanation(self,action):
        example=None; student_answer=""; checked_answer=""; problem=""
        if action=="Объясни мою ошибку":
            index=self.example_box.currentData()
            if index is None or not self.student_answer.text().strip():
                self.status.setText("Выберите пример из урока и введите свой ответ или шаг решения."); return
            example=self.error_examples[index]; problem=example.get("problem",""); student_answer=self.student_answer.text().strip()
            checked_answer=json.dumps({"answer":example.get("answer"),"solution_steps":example.get("solution_steps")},ensure_ascii=False)
        prompt=lesson_context_prompt(action,self.subject,self.topic,json.dumps(self.lesson,ensure_ascii=False),
            student_answer=student_answer,checked_answer=checked_answer,student_problem=problem)
        self._start(AIStudyWorker(action,prompt,EXPLANATION_SCHEMA,gateway_factory=self.gateway_factory,parent=self),f"Подготавливаю: {action.lower()}…")

    def request_content(self):
        kind=self.content_type.currentData()
        prompt=additional_content_prompt(self.subject,self.topic,json.dumps(self.lesson,ensure_ascii=False),kind)
        self._start(AIStudyWorker("Дополнительный материал",prompt,LESSON_CONTENT_SCHEMA,content=True,gateway_factory=self.gateway_factory,parent=self),"Готовлю дополнительный материал по текущему уроку…")

    def _start(self,worker,message):
        if self.worker and self.worker.isRunning():return
        self.worker=worker; self._set_busy(True); self.status.setText(message)
        worker.succeeded.connect(self._succeeded); worker.failed.connect(self._failed); worker.finished.connect(self._finished); worker.start()

    def _succeeded(self,result,kind):
        if kind=="content":self._show_content(result)
        else:self._show_explanation(result)
        self.status.setText("Готово. Исходный учебный материал не изменён.")

    def _show_explanation(self,result):
        dialog=QDialog(self); dialog.setWindowTitle("Объяснение по теме"); dialog.resize(700,500)
        layout=QVBoxLayout(dialog); title=QLabel("Ответ ИИ-учителя"); title.setStyleSheet("font-size:18px;font-weight:800"); layout.addWidget(title)
        layout.addWidget(MathTextWidget(result.body+"\n\nСвязь с уроком: "+result.lesson_alignment),1)
        buttons=QDialogButtonBox(QDialogButtonBox.StandardButton.Close); buttons.rejected.connect(dialog.reject); buttons.accepted.connect(dialog.accept); layout.addWidget(buttons); dialog.exec()

    def _show_content(self,result):
        self.last_content=result; dialog=QDialog(self); dialog.setWindowTitle("Дополнительный материал"); dialog.resize(720,560)
        layout=QVBoxLayout(dialog); layout.addWidget(QLabel(result.title))
        layout.addWidget(MathTextWidget(result.body+("\n\n"+"\n".join(f"{i}. {step}" for i,step in enumerate(result.solution_steps,1)) if result.solution_steps else "")),1)
        row=QHBoxLayout(); save=QPushButton("Сохранить в личные конспекты"); close=QPushButton("Закрыть"); row.addWidget(save); row.addWidget(close); layout.addLayout(row)
        save.clicked.connect(lambda:self._save_content(result,dialog)); close.clicked.connect(dialog.accept); dialog.exec()

    def _save_content(self,result,dialog):
        body=result.body+("\n\n"+"\n".join(f"{i}. {step}" for i,step in enumerate(result.solution_steps,1)) if result.solution_steps else "")
        self.db.save_note(None,self.subject,self.topic,result.title,body); self.status.setText("Дополнение сохранено в личные конспекты; урок не изменён."); dialog.accept()

    def _failed(self,message):self.status.setText("Не удалось получить материал от ИИ. "+message+" Локальный урок остаётся доступен.")

    def _finished(self):
        worker=self.worker; self.worker=None; self._set_busy(False)
        if worker:worker.deleteLater()
