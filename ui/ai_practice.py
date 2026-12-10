"""Opt-in Gemini question generation with strict local verification and cache."""

from copy import deepcopy
from datetime import datetime, timezone
from enum import Enum
import time
from uuid import uuid4
from PySide6.QtCore import QThread, Signal
from PySide6.QtWidgets import (QComboBox, QFrame, QHBoxLayout, QLabel, QMessageBox,
    QPushButton, QProgressBar, QStackedWidget, QVBoxLayout, QWidget)
from core.ai_diagnostics import error_category, record_ai_operation
from core.ai_gateway import create_ai_gateway
from core.ai_config import active_model

from core.ai_prompts import QUESTION_SCHEMA, question_generation_prompt
from core.ai_validator import validate_generated_set
from core.ai_cancellation import AICancellableWorker
from core.lesson_ids import stable_id
from core.questions import Question
from ui.assessment import AssessmentSessionWidget


CACHE_KEY = "ai_practice_cache_v1"


class PracticeState(str,Enum):
    IDLE="IDLE"; REQUESTING="REQUESTING"; GENERATING="GENERATING"; PARSING="PARSING"
    VALIDATING="VALIDATING"; SAVING="SAVING"; COMPLETED="COMPLETED"; PARTIAL="PARTIAL"; FAILED="FAILED"


STATE_LABELS={
    PracticeState.IDLE:"Ожидание",
    PracticeState.REQUESTING:"Подключаемся к ИИ",
    PracticeState.GENERATING:"Создаём задания",
    PracticeState.PARSING:"Разбираем ответ",
    PracticeState.VALIDATING:"Проверяем математические ответы",
    PracticeState.SAVING:"Сохраняем проверенные вопросы",
    PracticeState.COMPLETED:"Набор готов",
    PracticeState.PARTIAL:"Готова только часть набора",
    PracticeState.FAILED:"Генерация не удалась",
}


class GeminiGenerationWorker(QThread, AICancellableWorker):
    state_changed=Signal(str,str,str)
    generated=Signal(str,object)
    partial=Signal(str,object,int,int)
    failed=Signal(str,str)

    def __init__(self, request_id, subject, topic, count, difficulty, answer_type, gateway_factory=None, lesson=None, existing=None, parent=None):
        super().__init__(parent)
        self.request_id=request_id
        self.subject, self.topic, self.count = subject, topic, count
        self.difficulty, self.answer_type = difficulty, answer_type
        self.gateway_factory = gateway_factory
        self.lesson=lesson
        self.existing=list(existing or [])
        self._init_ai_cancellation()

    def run(self):
        started=time.monotonic(); started_at=datetime.now(timezone.utc).isoformat(timespec="seconds")
        model=active_model()
        payload={"subject_id":stable_id(self.subject),"topic_id":stable_id(self.topic),"questions":self.existing}
        chunk_size=3 if self.answer_type=="mixed" else 2
        try:
            self.state_changed.emit(self.request_id,PracticeState.REQUESTING.value,"Подключаемся к ИИ")
            if self.gateway_factory:
                gateway = self.gateway_factory()
            else:
                gateway = create_ai_gateway()
            self.bind_ai_gateway(gateway)
            if self.ai_request_cancelled():return
            model=getattr(gateway,"model",model)
            while len(payload["questions"]) < self.count:
                if self.ai_request_cancelled():return
                remaining=self.count-len(payload["questions"]); chunk=min(chunk_size,remaining)
                prompt = question_generation_prompt(self.subject, self.topic, chunk, self.difficulty, self.answer_type,self.lesson)
                last_error=""
                for attempt in range(2):
                    try:
                        request=prompt if not last_error else prompt+"\nИсправь ответ: "+last_error
                        self.state_changed.emit(self.request_id,PracticeState.GENERATING.value,"Создаём задания")
                        batch_payload = gateway.generate_json(request, QUESTION_SCHEMA,
                            system_instruction="Создавай только локально проверяемые задания и соблюдай смешение типов, если оно запрошено. Формулы и solution_steps оформляй корректным LaTeX, длинные решения разбивай на отдельные шаги.",
                            max_output_tokens=min(5000, 700 + chunk * 700),
                            on_stage=lambda stage:self.state_changed.emit(self.request_id,stage,STATE_LABELS.get(PracticeState(stage),stage)),
                            operation="ai_practice_batch")
                        if self.ai_request_cancelled():return
                        self.state_changed.emit(self.request_id,PracticeState.VALIDATING.value,"Проверяем математические ответы")
                        validation_started=time.monotonic(); validation_at=datetime.now(timezone.utc).isoformat(timespec="seconds")
                        try:
                            validated=validate_generated_set(batch_payload, subject=self.subject, topic=self.topic, minimum=chunk, maximum=chunk)
                            if self.answer_type=="mixed" and chunk>=2 and len({item.answer_type for item in validated.questions})<2:
                                raise ValueError("В этой порции смешанного режима должны быть разные типы ответов.")
                        except Exception as validation_error:
                            rejected=len(batch_payload.get("questions",[])) if isinstance(batch_payload,dict) else 0
                            record_ai_operation(operation="ai_practice_validation",model=model,started_at=validation_at,
                                duration_ms=(time.monotonic()-validation_started)*1000,status="failed",
                                error_type="math_validation",generated=rejected,rejected=rejected)
                            raise
                        record_ai_operation(operation="ai_practice_validation",model=model,started_at=validation_at,
                            duration_ms=(time.monotonic()-validation_started)*1000,status="success",generated=chunk)
                        seen={" ".join(item.get("prompt","").casefold().split()) for item in payload["questions"]}
                        fingerprints=[" ".join(item.get("prompt","").casefold().split()) for item in batch_payload["questions"]]
                        if len(set(fingerprints))!=len(fingerprints) or any(item in seen for item in fingerprints):
                            raise ValueError("Генератор повторил задание из текущего набора.")
                        batch=uuid4().hex[:10]
                        for question in batch_payload["questions"]:
                            question["id"]=f"ai-{batch}-{question['id'][:50]}"
                        payload["questions"].extend(batch_payload["questions"])
                        self.state_changed.emit(self.request_id,PracticeState.SAVING.value,"Сохраняем проверенные вопросы")
                        self.partial.emit(self.request_id,deepcopy(payload),len(payload["questions"]),self.count)
                        break
                    except Exception as exc:
                        if self.ai_request_cancelled():return
                        last_error=str(exc)[:350]
                        if chunk>1 and any(token in last_error.casefold() for token in ("504","deadline_exceeded","deadline expired")):
                            chunk_size=1
                            self.state_changed.emit(self.request_id,PracticeState.GENERATING.value,
                                "Сервис задержал ответ. Повторяем генерацию меньшей порцией: 1 вопрос.")
                            break
                        if attempt or any(token in last_error.casefold() for token in ("quota", "resource_exhausted", "429", "503", "504", "deadline", "не настроен", "401", "403")):
                            raise RuntimeError(last_error)
            if self.answer_type=="mixed" and len({item.get("answer_type") for item in payload["questions"]})<2:
                raise RuntimeError("Смешанный набор должен содержать разные типы ответов. Повторите генерацию.")
            if not self.ai_request_cancelled():self.generated.emit(self.request_id,deepcopy(payload))
        except Exception as exc:
            if not self.ai_request_cancelled():
                category=error_category(exc)
                record_ai_operation(operation="ai_practice",model=model,started_at=started_at,
                    duration_ms=(time.monotonic()-started)*1000,status="failed",error_type=category,
                    generated=len(payload.get("questions",[])),rejected=0)
                self.failed.emit(self.request_id,str(exc)[:500])
        finally:self.close_ai_gateway()


class AiPracticeWidget(QWidget):
    def __init__(self, db, subjects, default_subject, default_topic, *, sound_manager=None,
                 on_mistakes=None, on_topics=None, on_xp_changed=None, gateway_factory=None,
                 preferences_applier=None, lesson_provider=None, parent=None):
        super().__init__(parent)
        self.db=db; self.subjects=subjects; self.sound_manager=sound_manager
        self.on_mistakes=on_mistakes; self.on_topics=on_topics; self.on_xp_changed=on_xp_changed
        self.gateway_factory=gateway_factory; self.worker=None; self.active_session=None
        self.request_id=None; self.state=PracticeState.IDLE
        self.preferences_applier=preferences_applier
        self.lesson_provider=lesson_provider
        self.root=QStackedWidget(); self.root.setObjectName("AiPracticeStack")
        outer=QVBoxLayout(self); outer.setContentsMargins(0,0,0,0); outer.addWidget(self.root)
        self.config_page=QWidget(); layout=QVBoxLayout(self.config_page); layout.setContentsMargins(0,0,0,0); layout.setSpacing(10)
        card=QFrame(); card.setObjectName("Card"); box=QVBoxLayout(card); box.setContentsMargins(16,14,16,16); box.setSpacing(10)
        title=QLabel("AI-практика · новые проверяемые задания"); title.setStyleSheet("font-size:17px;font-weight:800"); box.addWidget(title)
        note=QLabel("Задания создаются небольшими порциями и проверяются локально до показа; экзамены используют только основной банк.")
        note.setWordWrap(True); note.setObjectName("Muted"); box.addWidget(note)
        row=QHBoxLayout(); self.subject_box=QComboBox(); self.topic_box=QComboBox(); self.difficulty_box=QComboBox()
        self.difficulty_box.addItem("Лёгкая", "easy"); self.difficulty_box.addItem("Средняя", "medium"); self.difficulty_box.addItem("Сложная", "hard")
        self.count_box=QComboBox(); self.count_box.addItems(["15", "5", "8", "10"])
        self.type_box=QComboBox(); self.type_box.addItem("Смешанный", "mixed"); self.type_box.addItem("Числовой ответ", "numeric"); self.type_box.addItem("Один вариант ответа", "choice"); self.type_box.addItem("Несколько вариантов", "multi_choice")
        for label, control in (("Дисциплина",self.subject_box),("Тема",self.topic_box),("Сложность",self.difficulty_box),("Заданий",self.count_box),("Тип",self.type_box)):
            column=QVBoxLayout(); caption=QLabel(label); caption.setObjectName("Muted"); column.addWidget(caption); column.addWidget(control); row.addLayout(column,1)
        box.addLayout(row)
        controls=QHBoxLayout(); self.generate_button=QPushButton("Создать задания и начать"); self.generate_button.setObjectName("Accent")
        self.partial_button=QPushButton("Начать с проверенными заданиями"); self.partial_button.hide()
        controls.addWidget(self.generate_button); controls.addWidget(self.partial_button); box.addLayout(controls)
        self.status=QLabel("Новые задания по выбранной теме будут созданы и сразу откроются для решения."); self.status.setWordWrap(True); self.status.setObjectName("Muted"); box.addWidget(self.status)
        self.state_label=QLabel("Состояние: ожидание"); self.state_label.setObjectName("Eyebrow"); box.addWidget(self.state_label)
        self.loading=QProgressBar(); self.loading.setRange(0,0); self.loading.setTextVisible(False); self.loading.setFixedHeight(5); self.loading.hide(); box.addWidget(self.loading)
        layout.addWidget(card); layout.addStretch(1); self.root.addWidget(self.config_page)
        for subject in subjects: self.subject_box.addItem(subject["name"], subject["name"])
        self.subject_box.setCurrentIndex(max(0,self.subject_box.findData(default_subject)))
        self.subject_box.currentIndexChanged.connect(self._fill_topics)
        self._fill_topics()
        index=self.topic_box.findData(default_topic)
        if index>=0:self.topic_box.setCurrentIndex(index)
        self.generate_button.clicked.connect(self.generate); self.partial_button.clicked.connect(self.start_partial)

    def _fill_topics(self,*_):
        self.topic_box.clear(); name=self.subject_box.currentData()
        row=next((item for item in self.subjects if item["name"]==name),None)
        if row:
            for topic in row["topics"]: self.topic_box.addItem(topic,topic)

    def _config(self):
        return (self.subject_box.currentData(),self.topic_box.currentData(),int(self.count_box.currentText()),
                self.difficulty_box.currentData(),self.type_box.currentData())

    def _cache(self): return self.db.get_json_setting(CACHE_KEY,{}) or {}

    @staticmethod
    def _cache_id_for(config):
        subject,topic,count,difficulty,kind=config
        return "|".join((stable_id(subject),stable_id(topic),str(count),difficulty,kind))

    def generate(self):
        if self.worker and self.worker.isRunning(): return
        self.partial_button.hide()
        subject,topic,count,difficulty,kind=self._config()
        self.pending_config=(subject,topic,count,difficulty,kind)
        prior=self._cache().get(self._cache_id_for(self.pending_config),{})
        existing=prior.get("questions",[]) if isinstance(prior,dict) else []
        diverse=len({item.get("answer_type") for item in existing})>=2
        if len(existing)>=count and (kind!="mixed" or diverse):
            self._set_state(PracticeState.SAVING,"Открываем ранее сохранённый проверенный набор…")
            try:
                self._open_payload(prior,self.pending_config); self._set_state(PracticeState.COMPLETED,f"Готово: {count} из {count} заданий из кэша.")
            except Exception as exc:self._set_state(PracticeState.FAILED,f"Не удалось открыть кэшированный набор: {exc}")
            return
        if len(existing)>=count: existing=[]
        lesson=self.lesson_provider(subject,topic) if self.lesson_provider else None
        self.generate_button.setEnabled(False)
        for control in (self.subject_box,self.topic_box,self.difficulty_box,self.count_box,self.type_box):
            control.setEnabled(False)
        self.request_id=uuid4().hex; self.loading.show()
        self._set_state(PracticeState.REQUESTING,f"Подключаемся к ИИ. Уже готово: {len(existing)} из {count}.")
        self.worker=GeminiGenerationWorker(self.request_id,subject,topic,count,difficulty,kind,self.gateway_factory,lesson,existing,self)
        self.worker.state_changed.connect(self._worker_state_changed)
        self.worker.partial.connect(self._partial); self.worker.generated.connect(self._generated); self.worker.failed.connect(self._failed)
        self.worker.finished.connect(self._worker_finished); self.worker.start()

    def _set_state(self,state,message):
        self.state=state if isinstance(state,PracticeState) else PracticeState(state)
        self.state_label.setText(f"Состояние: {STATE_LABELS[self.state]}")
        self.status.setText(message)

    def _worker_state_changed(self,request_id,state,message):
        if request_id!=self.request_id:return
        self._set_state(PracticeState(state),message)

    def _generated(self,request_id,payload):
        if request_id!=self.request_id:return
        config=getattr(self,"pending_config",self._config())
        cache={**self._cache(),self._cache_id_for(config):payload}
        try:
            self._set_state(PracticeState.SAVING,"Сохраняем и открываем проверенный набор…")
            self.db.set_json_setting(CACHE_KEY,cache)
            self._open_payload(payload,config)
            self._set_state(PracticeState.COMPLETED,f"Готово: создано {len(payload['questions'])} из {config[2]} заданий.")
        except Exception as exc:
            self._set_state(PracticeState.FAILED,f"Не удалось сохранить или открыть проверенные задания: {exc}")

    def _partial(self,request_id,payload,ready,total):
        if request_id!=self.request_id:return
        config=getattr(self,"pending_config",self._config())
        try:
            cache={**self._cache(),self._cache_id_for(config):payload}; self.db.set_json_setting(CACHE_KEY,cache)
            self._set_state(PracticeState.SAVING,f"Сохранено проверенных заданий: {ready} из {total}.")
        except Exception as exc:
            self._set_state(PracticeState.FAILED,f"Ошибка локального сохранения: {exc}")
            if self.worker and self.worker.isRunning():self.worker.requestInterruption()

    def _failed(self,request_id,message):
        if request_id!=self.request_id:return
        config=getattr(self,"pending_config",self._config()); ready=len(self._cache().get(self._cache_id_for(config),{}).get("questions",[]))
        if ready:
            self._set_state(PracticeState.PARTIAL,f"Готово: создано {ready} из {config[2]} заданий. Не удалось создать оставшиеся задания: {message} Повторная попытка продолжит с недостающей части.")
            self.partial_button.setText(f"Начать с проверенными заданиями ({ready})"); self.partial_button.show()
        else:
            self._set_state(PracticeState.FAILED,f"Не удалось создать проверенные задания: {message}")

    def start_partial(self):
        config=getattr(self,"pending_config",self._config())
        payload=self._cache().get(self._cache_id_for(config),{})
        if not payload.get("questions"):return
        try:
            self._open_payload(payload,config,allow_partial=True)
            self.partial_button.hide()
            self._set_state(PracticeState.PARTIAL,f"Открыта практика с {len(payload['questions'])} проверенными заданиями.")
        except Exception as exc:self._set_state(PracticeState.FAILED,f"Не удалось открыть проверенные задания: {exc}")

    def _worker_finished(self):
        worker=self.worker; self.worker=None
        if worker:worker.deleteLater()
        self.loading.hide()
        self.generate_button.setEnabled(True)
        for control in (self.subject_box,self.topic_box,self.difficulty_box,self.count_box,self.type_box):
            control.setEnabled(True)

    def _open_payload(self,payload,config=None,*,allow_partial=False):
        subject,topic,count,_,_=config or self._config()
        generated=validate_generated_set(payload,subject=subject,topic=topic,minimum=1 if allow_partial else count,maximum=count)
        questions=[]
        for item in generated.questions:
            row=item.as_dict(subject=subject,topic=topic)
            questions.append(Question(id=row["id"],subject=subject,topic=topic,prompt=row["prompt"],
                answer_type=row["answer_type"],expected_answer=row["expected_answer"],explanation=row["explanation"],
                hint=row["hint"],difficulty=row["difficulty"],options=tuple(row["options"]),visualization=row["visualization"]))
        self.active_session=AssessmentSessionWidget(self.db,questions,mode="practice",subject=subject,topic=topic,
            source="ai",sound_manager=self.sound_manager,on_mistakes=self.on_mistakes,
            on_topics=self._return_to_config,on_xp_changed=self.on_xp_changed)
        self.root.addWidget(self.active_session); self.root.setCurrentWidget(self.active_session)
        if self.preferences_applier:self.preferences_applier()

    def _return_to_config(self):
        self.root.setCurrentWidget(self.config_page)

