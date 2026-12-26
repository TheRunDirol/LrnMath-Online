"""Opt-in Gemini question generation with strict local verification and cache."""

from copy import deepcopy
from datetime import datetime, timezone
from enum import Enum
from difflib import SequenceMatcher
import re
import time
from uuid import uuid4
from PySide6.QtCore import QThread, Signal, QTimer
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
from core.preferences import load_preferences
from ui.assessment import AssessmentSessionWidget
from ui.i18n import bind_combo, bind_message, topic_title, tr


CACHE_KEY = "ai_practice_cache_v2"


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
    PracticeState.PARTIAL:"Набор проверен частично",
    PracticeState.FAILED:"Генерация не удалась",
}


class GeminiGenerationWorker(QThread, AICancellableWorker):
    state_changed=Signal(str,str,str)
    generated=Signal(str,object)
    partial=Signal(str,object,int,int)
    failed=Signal(str,str)

    def __init__(self, request_id, subject, topic, count, difficulty, answer_type, gateway_factory=None, lesson=None, existing=None, parent=None, language="ru"):
        super().__init__(parent)
        self.request_id=request_id
        self.subject, self.topic, self.count = subject, topic, count
        self.difficulty, self.answer_type = difficulty, answer_type
        self.gateway_factory = gateway_factory
        self.lesson=lesson
        self.existing=list(existing or [])
        self.language=language if language in {"ru","kk","en"} else "ru"
        self._init_ai_cancellation()

    @staticmethod
    def _fingerprint(prompt):
        value=str(prompt or "").casefold().replace("−","-")
        return " ".join(re.findall(r"[^\W_]+|[+*/^=<>-]",value))

    @classmethod
    def _is_duplicate_or_near_duplicate(cls,prompt,previous_prompts):
        current=cls._fingerprint(prompt)
        if not current:return True
        for previous in previous_prompts:
            candidate=cls._fingerprint(previous)
            if current==candidate:return True
            # Distinct operands are meaningful even when the instructions match.
            if re.findall(r"\d+|[+*/^=<>-]",current)!=re.findall(r"\d+|[+*/^=<>-]",candidate):
                continue
            if min(len(current),len(candidate))<28:continue
            if SequenceMatcher(None,current,candidate,autojunk=False).ratio()>=0.90:return True
            left,right=set(current.split()),set(candidate.split())
            if left and right and len(left&right)/len(left|right)>=0.92:return True
        return False

    def run(self):
        started=time.monotonic(); started_at=datetime.now(timezone.utc).isoformat(timespec="seconds")
        model=active_model()
        payload={"subject_id":stable_id(self.subject),"topic_id":stable_id(self.topic),"questions":self.existing}
        chunk_size=self.count
        max_model_calls=4
        model_calls=0
        last_error=""
        terminal_transport_error=False
        try:
            self.state_changed.emit(self.request_id,PracticeState.REQUESTING.value,"Подключаемся к ИИ")
            if self.gateway_factory:
                gateway = self.gateway_factory()
            else:
                gateway = create_ai_gateway()
            self.bind_ai_gateway(gateway)
            if self.ai_request_cancelled():return
            model=getattr(gateway,"model",model)
            while len(payload["questions"]) < self.count and model_calls<max_model_calls:
                if self.ai_request_cancelled():return
                remaining=self.count-len(payload["questions"]); chunk=min(chunk_size,remaining)
                prompt = question_generation_prompt(self.subject, self.topic, chunk, self.difficulty, self.answer_type,self.lesson)
                language_name={"ru":"русском","kk":"казахском","en":"английском"}[self.language]
                prompt+=f"\nСформулируй вопрос, варианты, подсказку и объяснение на {language_name} языке; математические выражения и ответы сохраняй точными."
                previous_prompts=[item.get("prompt","") for item in payload["questions"]]
                if previous_prompts:
                    prompt+="\n\nУже проверенные вопросы (не повторяй и не перефразируй близко):\n- "+"\n- ".join(str(item)[:260] for item in previous_prompts)
                existing_types=sorted({str(item.get("answer_type")) for item in payload["questions"] if item.get("answer_type")})
                if self.answer_type=="mixed" and existing_types:
                    prompt+="\nУже присутствуют типы ответа: "+", ".join(existing_types)+". Для разнообразия добавь тип, которого ещё нет, если он поддерживается схемой."
                compact_retry=False;made_progress=False
                token_budget=min(16000,1800+900*chunk)
                prompt+=f"\nВерни сразу ровно {chunk} элементов questions с разными исходными данными. Только два коротких шага на задание. Без visualization. Не повторяй текст вариантов в условии."
                if self.topic=="Метод Гаусса":
                    prompt+=" Задавай один числовой вопрос о результате исключения. Например, после R2 ← R2 - 2R1 для строк [1,2,3] и [2,7,9] спроси второй элемент новой строки. Включи в условие точное выражение 7-2*2 с другими числами для каждого задания, verification.kind=expression_value, verification.expression совпадает с выражением. Не требуй ввода всей системы."
                if self.answer_type=="choice":
                    prompt+=" Для choice используй четыре разных числа без LaTeX, ID A,B,C,D. expected_answer содержит букву, final_answer содержит число. Для определителя используй determinant с matrix и запись [[a,b],[c,d]] с конкретными числами в условии."
                for attempt in range(2):
                    if model_calls>=max_model_calls:break
                    try:
                        if compact_retry:
                            request=prompt+"\n\nКОМПАКТНЫЙ ПОВТОР: верни ровно одно задание по той же теме в одном JSON-объекте; условие и каждый из двух шагов решения сформулируй кратко; не добавляй визуализацию, необязательные поля и пояснения вне JSON. Сохрани правильный ответ и все поля, обязательные схемой."
                        else:
                            request=(prompt if not last_error else
                                prompt+"\n\nИсправь предыдущую проблему и верни только JSON: "+last_error[:350])
                        self.state_changed.emit(self.request_id,PracticeState.GENERATING.value,"Создаём задания")
                        model_calls+=1
                        batch_payload = gateway.generate_json(request, QUESTION_SCHEMA,
                            system_instruction=f"Создавай только локально проверяемые задания на {language_name} языке и соблюдай смешение типов, если оно запрошено. Формулы и solution_steps оформляй корректным LaTeX, длинные решения разбивай на отдельные шаги.",
                            max_output_tokens=token_budget,
                            on_stage=lambda stage:self.state_changed.emit(self.request_id,stage,STATE_LABELS.get(PracticeState(stage),stage)),
                            operation="ai_practice_batch")
                        if self.ai_request_cancelled():return
                        self.state_changed.emit(self.request_id,PracticeState.VALIDATING.value,"Проверяем математические ответы")
                        validation_started=time.monotonic(); validation_at=datetime.now(timezone.utc).isoformat(timespec="seconds")
                        candidates=batch_payload.get("questions") if isinstance(batch_payload,dict) else None
                        if not isinstance(candidates,list):
                            raise ValueError("Ответ модели не содержит массива questions; ожидался JSON заданной схемы.")
                        accepted=[];reasons=[]
                        seen_ids={str(item.get("id")) for item in payload["questions"]}
                        prompts=[item.get("prompt","") for item in payload["questions"]]
                        for candidate in candidates:
                            if self.ai_request_cancelled():return
                            if len(payload["questions"])+len(accepted)>=self.count:break
                            try:
                                validated=validate_generated_set(
                                    {"subject_id":payload["subject_id"],"topic_id":payload["topic_id"],"questions":[candidate]},
                                    subject=self.subject,topic=self.topic,minimum=1,maximum=1)
                                question=validated.questions[0]
                                if question.difficulty!=self.difficulty:
                                    raise ValueError("Сложность задания не совпадает с выбранной.")
                                if self.answer_type!="mixed" and question.answer_type!=self.answer_type:
                                    raise ValueError("Тип ответа не совпадает с выбранным.")
                                if question.id in seen_ids:
                                    raise ValueError("В ответе повторяется ID задания.")
                                if self._is_duplicate_or_near_duplicate(question.prompt,prompts):
                                    raise ValueError("Вопрос повторяется или слишком похож на уже проверенный.")
                                current_types={str(item.get("answer_type")) for item in payload["questions"]+accepted}
                                if (self.answer_type=="mixed" and len(payload["questions"])+len(accepted)==self.count-1
                                        and len(current_types)==1 and question.answer_type in current_types):
                                    raise ValueError("Последнее задание должно добавить другой тип ответа для смешанного набора.")
                                raw_question=dict(candidate);raw_question["id"]=question.id
                                raw_question["id"]=f"ai-{uuid4().hex[:10]}-{question.id[:50]}"
                                accepted.append(raw_question);seen_ids.add(question.id);prompts.append(question.prompt)
                            except Exception as validation_error:
                                reasons.append(str(validation_error)[:240])
                        rejected=max(0,len(candidates)-len(accepted))
                        record_ai_operation(operation="ai_practice_validation",model=model,started_at=validation_at,
                            duration_ms=(time.monotonic()-validation_started)*1000,
                            status="success" if accepted else "failed",error_type=None if accepted else "math_validation",
                            generated=len(candidates),rejected=rejected)
                        if not accepted:
                            last_error="Локальная проверка отклонила задания: "+("; ".join(dict.fromkeys(reasons)) or "ответ пустой или все вопросы повторяются")
                            if attempt==0:continue
                            break
                        payload["questions"].extend(accepted)
                        last_error=("Часть заданий отклонена проверкой: "+"; ".join(dict.fromkeys(reasons))) if reasons else ""
                        self.state_changed.emit(self.request_id,PracticeState.SAVING.value,"Сохраняем проверенные вопросы")
                        self.partial.emit(self.request_id,deepcopy(payload),len(payload["questions"]),self.count)
                        made_progress=True
                        break
                    except Exception as exc:
                        if self.ai_request_cancelled():return
                        raw_error=str(exc)
                        lowered=raw_error.casefold()
                        last_error=raw_error[:350]
                        truncated=any(token in lowered for token in ("обрезан","truncated","json повреждён","лимит длины"))
                        timed_out=any(token in lowered for token in ("504","deadline_exceeded","deadline expired","timed out","timeout"))
                        if chunk>1 and (timed_out or truncated):
                            chunk_size=max(1,chunk//2)
                            self.state_changed.emit(self.request_id,PracticeState.GENERATING.value,
                                f"Ответ не поместился в лимит. Повторяем меньшей порцией: {chunk_size} задание.")
                            break
                        if chunk==1 and truncated and attempt==0:
                            compact_retry=True;token_budget=12000
                            self.state_changed.emit(self.request_id,PracticeState.GENERATING.value,
                                "Обрезался даже ответ на одно задание. Повторяем его в сокращённом формате с увеличенным лимитом ответа.")
                            continue
                        if chunk==1 and truncated:
                            last_error="Модель повторно обрезала даже короткий ответ. Проверьте лимит модели или выберите другую модель."
                            break
                        if any(token in lowered for token in ("не настроен","401","403","invalid_api_key","permission_denied")):
                            raise RuntimeError(last_error)
                        if attempt:
                            # A failed transport cannot be repaired by asking for another
                            # batch. Stop after this chunk's bounded retry instead of
                            # repeating the same failing request until the global quota.
                            terminal_transport_error=(
                                isinstance(exc,(OSError,TimeoutError,ConnectionError))
                                or any(token in lowered for token in (
                                    "network", "connection", "transport", "offline",
                                    "timed out", "timeout", "http 429", "http 502",
                                    "http 503", "http 504", "temporarily unavailable",
                                ))
                            )
                            break
                if terminal_transport_error:
                    break
                if not made_progress and model_calls>=max_model_calls:break
            if len(payload["questions"])<self.count:
                missing=self.count-len(payload["questions"])
                raise RuntimeError(f"Проверено {len(payload['questions'])} из {self.count}; осталось {missing}. {last_error or 'Лимит запросов к модели исчерпан.'}")
            if self.answer_type=="mixed" and len({item.get("answer_type") for item in payload["questions"]})<2:
                raise RuntimeError(f"Проверены все {self.count} заданий, но смешанный набор должен включать не менее двух типов ответов. Повторите генерацию для набора с разнообразием.")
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
        note=QLabel("Задания проверяются локально до показа. Экзамены используют только основной банк.")
        note.setWordWrap(True); note.setObjectName("Muted"); box.addWidget(note)
        row=QHBoxLayout(); self.subject_box=QComboBox(); self.topic_box=QComboBox(); self.difficulty_box=QComboBox()
        self.difficulty_box.addItem("Лёгкая", "easy"); self.difficulty_box.addItem("Средняя", "medium"); self.difficulty_box.addItem("Сложная", "hard")
        self.count_box=QComboBox(); self.count_box.addItems(["5", "8", "10", "15"])
        self.type_box=QComboBox(); self.type_box.addItem("Смешанный", "mixed"); self.type_box.addItem("Числовой ответ", "numeric"); self.type_box.addItem("Один вариант ответа", "choice"); self.type_box.addItem("Несколько вариантов", "multi_choice")
        for label, control in (("Дисциплина",self.subject_box),("Тема",self.topic_box),("Сложность",self.difficulty_box),("Заданий",self.count_box),("Тип",self.type_box)):
            column=QVBoxLayout(); caption=QLabel(label); caption.setObjectName("Muted"); column.addWidget(caption); column.addWidget(control); row.addLayout(column,1)
        box.addLayout(row)
        controls=QHBoxLayout(); self.generate_button=QPushButton("Создать задания и начать"); self.generate_button.setObjectName("Accent")
        self.partial_button=QPushButton("Начать с проверенными заданиями"); self.partial_button.hide()
        controls.addWidget(self.generate_button); controls.addWidget(self.partial_button); box.addLayout(controls)
        self.stop_button=QPushButton("Остановить")
        self.stop_button.hide()
        controls.addWidget(self.stop_button)
        self.stop_button.clicked.connect(self._stop_generation)
        self.deadline=QTimer(self)
        self.deadline.setSingleShot(True)
        self.deadline.timeout.connect(lambda:self._stop_generation(True))
        self.status=QLabel("Новые задания по выбранной теме будут созданы и сразу откроются для решения."); self.status.setWordWrap(True); self.status.setObjectName("Muted"); box.addWidget(self.status)
        self.state_label=QLabel("Состояние: ожидание"); self.state_label.setObjectName("Eyebrow"); box.addWidget(self.state_label)
        self.loading=QProgressBar(); self.loading.setRange(0,0); self.loading.setTextVisible(False); self.loading.setFixedHeight(5); self.loading.hide(); box.addWidget(self.loading)
        layout.addWidget(card); layout.addStretch(1); self.root.addWidget(self.config_page)
        for subject in subjects: self.subject_box.addItem(subject["name"], subject["name"])
        bind_combo(self.subject_box,lambda name,_:tr(name))
        bind_combo(self.difficulty_box,lambda key,_:tr({"easy":"Лёгкая","medium":"Средняя","hard":"Сложная"}[key]))
        bind_combo(self.type_box,lambda key,_:tr({"mixed":"Смешанный","numeric":"Числовой ответ","choice":"Один вариант ответа","multi_choice":"Несколько вариантов"}[key]))
        self.subject_box.setCurrentIndex(max(0,self.subject_box.findData(default_subject)))
        self.subject_box.currentIndexChanged.connect(self._fill_topics)
        self._fill_topics()
        index=self.topic_box.findData(default_topic)
        if index>=0:self.topic_box.setCurrentIndex(index)
        self.generate_button.clicked.connect(self.generate); self.partial_button.clicked.connect(self.start_partial)
        for box in (self.subject_box,self.topic_box,self.count_box,self.difficulty_box,self.type_box):
            box.currentIndexChanged.connect(self._reset_controls)

    def _reset_controls(self):
        if self.worker:return
        self.partial_button.hide()
        bind_message(self.generate_button,"Создать задания и начать")
        self._set_state(PracticeState.IDLE,"")

    def _fill_topics(self,*_):
        self.topic_box.clear(); name=self.subject_box.currentData()
        row=next((item for item in self.subjects if item["name"]==name),None)
        if row:
            for topic in row["topics"]: self.topic_box.addItem(topic,topic)
        bind_combo(self.topic_box,lambda topic,_:topic_title(self.subject_box.currentData(),topic))

    def _config(self):
        return (self.subject_box.currentData(),self.topic_box.currentData(),int(self.count_box.currentText()),
                self.difficulty_box.currentData(),self.type_box.currentData())

    def _cache(self): return self.db.get_json_setting(CACHE_KEY,{}) or {}

    def _cache_id_for(self,config):
        subject,topic,count,difficulty,kind=config
        base="|".join((stable_id(subject),stable_id(topic),str(count),difficulty,kind))
        language=getattr(self,"pending_language",None) or load_preferences(self.db)["language"]
        return base if language=="ru" else base+"|"+language

    def generate(self):
        if self.worker: return
        self.partial_button.hide()
        subject,topic,count,difficulty,kind=self._config()
        self.pending_language=load_preferences(self.db)["language"]
        self.pending_config=(subject,topic,count,difficulty,kind)
        prior=self._cache().get(self._cache_id_for(self.pending_config),{})
        existing=prior.get("questions",[]) if isinstance(prior,dict) else []
        diverse=len({item.get("answer_type") for item in existing})>=2
        if 0<len(existing)<count:
            bind_message(self.generate_button,"Догенерировать недостающие задания ({count}/{total})",count=len(existing),total=count)
        else:bind_message(self.generate_button,"Создать задания и начать")
        if len(existing)>=count and (kind!="mixed" or diverse):
            self._set_state(PracticeState.SAVING,"Открываем ранее сохранённый проверенный набор…")
            try:
                self._open_payload(prior,self.pending_config); self._set_state(PracticeState.COMPLETED,"Готово: {count} из {total} заданий из кэша.",count=count,total=count)
            except Exception as exc:self._set_state(PracticeState.FAILED,f"Не удалось открыть кэшированный набор: {exc}")
            return
        if len(existing)>=count:
            bind_message(self.partial_button,"Начать с проверенными заданиями ({count})",count=count)
            self.partial_button.show()
            self._set_state(PracticeState.PARTIAL,
                f"Проверены все {count} заданий, но в смешанном наборе нет двух разных типов ответа. Сохранённые задания оставлены; можно начать практику с ними.")
            return
        lesson=self.lesson_provider(subject,topic) if self.lesson_provider else None
        self.generate_button.setEnabled(False)
        for control in (self.subject_box,self.topic_box,self.difficulty_box,self.count_box,self.type_box):
            control.setEnabled(False)
        self.request_id=uuid4().hex; self.loading.show()
        self.stop_button.show()
        self.deadline.start(90000)
        self.loading.setRange(0,0)
        self._set_state(PracticeState.REQUESTING,
            "Подключаемся к ИИ. Уже проверено {count} из {total}; нужно получить ещё {remaining} заданий.",count=len(existing),total=count,remaining=count-len(existing))
        self.worker=GeminiGenerationWorker(self.request_id,subject,topic,count,difficulty,kind,self.gateway_factory,lesson,existing,self,
                                           language=self.pending_language)
        self.worker.state_changed.connect(self._worker_state_changed)
        self.worker.partial.connect(self._partial); self.worker.generated.connect(self._generated); self.worker.failed.connect(self._failed)
        self.worker.finished.connect(self._worker_finished); self.worker.start()

    def _set_state(self,state,message,**values):
        self.state=state if isinstance(state,PracticeState) else PracticeState(state)
        bind_message(self.state_label,"Состояние: {state}",state=lambda:tr(STATE_LABELS[self.state]))
        if values or message in STATE_LABELS.values() or tr(message)!=message:
            bind_message(self.status,message,**values)
        else:self.status.setText(message)

    def _stop_generation(self,expired=False):
        if not self.worker or not self.request_id:return
        self.request_id=""
        self.deadline.stop()
        self.worker.cancel_ai_request()
        self.loading.hide()
        self.stop_button.hide()
        if expired:
            self._failed("", "timeout")
        else:
            self._set_state(PracticeState.FAILED,"Генерация остановлена")

    def _worker_state_changed(self,request_id,state,message):
        if request_id!=self.request_id:return
        self._set_state(PracticeState(state),message)
        if self.loading.maximum()>0:
            self.status.setText(f"{self.status.text()} · {self.loading.value()}/{self.loading.maximum()}")

    def _generated(self,request_id,payload):
        if request_id!=self.request_id:return
        config=getattr(self,"pending_config",self._config())
        ready=len(payload.get("questions",[])) if isinstance(payload,dict) else 0
        if ready!=config[2]:
            self._partial(request_id,payload,ready,config[2])
            self._failed(request_id,f"Набор неполный: проверено {ready} из {config[2]}.")
            return
        cache={**self._cache(),self._cache_id_for(config):payload}
        try:
            self._set_state(PracticeState.SAVING,"Сохраняем и открываем проверенный набор…")
            self.db.set_json_setting(CACHE_KEY,cache)
            self._open_payload(payload,config)
            self._set_state(PracticeState.COMPLETED,"Готово: создано {count} из {total} заданий.",count=len(payload["questions"]),total=config[2])
        except Exception as exc:
            self._set_state(PracticeState.FAILED,f"Не удалось сохранить или открыть проверенные задания: {exc}")

    def _partial(self,request_id,payload,ready,total):
        if request_id!=self.request_id:return
        config=getattr(self,"pending_config",self._config())
        try:
            cache={**self._cache(),self._cache_id_for(config):payload}; self.db.set_json_setting(CACHE_KEY,cache)
            self.loading.setRange(0,total)
            self.loading.setValue(ready)
            self._set_state(PracticeState.SAVING,"Проверено {count} из {total}. Сохраняем эту часть и продолжаем генерацию недостающих заданий.",count=ready,total=total)
        except Exception as exc:
            self._set_state(PracticeState.FAILED,f"Ошибка локального сохранения: {exc}")
            if self.worker and self.worker.isRunning():self.worker.requestInterruption()

    def _failed(self,request_id,message):
        if request_id!=self.request_id:return
        config=getattr(self,"pending_config",self._config()); ready=len(self._cache().get(self._cache_id_for(config),{}).get("questions",[]))
        raw_reason=str(message)
        if raw_reason.startswith("Проверено ") and ". " in raw_reason:
            raw_reason=raw_reason.split(". ",1)[1]
        lowered=raw_reason.casefold()
        if any(token in lowered for token in ("обрезан","truncated","max_tokens","length limit")):
            reason="ответ модели был обрезан ограничением длины"
        elif any(token in lowered for token in ("timeout","timed out","deadline","504","время ожидания")):
            reason="истекло время ожидания ответа модели"
        elif any(token in lowered for token in ("429","quota","resource_exhausted","rate limit")):
            reason="провайдер временно ограничил число запросов; можно повторить генерацию недостающих заданий позже"
        elif any(token in lowered for token in ("401","403","invalid_api_key","permission_denied","доступа к модели","model not found","not supported")):
            reason="у выбранной модели нет доступа; проверьте настройки провайдера и выбранную модель"
        elif any(token in lowered for token in ("json","questions; ожидался","некорректный")):
            reason="модель вернула некорректный или неполный JSON"
        elif any(token in lowered for token in ("провер", "локальн", "вычислен", "матриц", "уравнен", "повторяется")):
            reason="часть заданий не прошла локальную математическую проверку или проверку на повторы"
        else:
            reason=raw_reason[:400]
        if ready:
            missing=max(0,config[2]-ready)
            detail=f"Проверено {ready} из {config[2]} заданий. "
            detail+=f"Не удалось проверить ещё {missing}. Причина: {reason}. Повторная попытка продолжит с недостающей части." if missing else f"Причина: {reason}."
            self._set_state(PracticeState.PARTIAL,detail)
            if missing:bind_message(self.generate_button,"Повторить генерацию недостающих ({count}/{total})",count=ready,total=config[2])
            else:bind_message(self.generate_button,"Повторить генерацию для смешанного набора")
            bind_message(self.partial_button,"Начать только с {count} проверенными заданиями",count=ready)
            self.partial_button.show()
        else:
            if reason==raw_reason[:400]:
                reason="Сервис ИИ не вернул задания. Проверьте подключение и выбранную модель."
            self._set_state(PracticeState.FAILED,"Не удалось создать проверенные задания. Причина: {reason}",reason=lambda:tr(reason))

    def start_partial(self):
        config=getattr(self,"pending_config",self._config())
        payload=self._cache().get(self._cache_id_for(config),{})
        if not payload.get("questions"):return
        if self.worker:self._stop_generation()
        try:
            self._open_payload(payload,config,allow_partial=True)
            self.partial_button.hide()
            self._set_state(PracticeState.PARTIAL,
                "Открыта сокращённая практика: {count} из {total} проверенных заданий. Остальные задания пока не добавлены.",count=len(payload["questions"]),total=config[2])
        except Exception as exc:self._set_state(PracticeState.FAILED,f"Не удалось открыть проверенные задания: {exc}")

    def _worker_finished(self):
        self.deadline.stop()
        self.stop_button.hide()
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
                hint=row["hint"],difficulty=row["difficulty"],options=tuple(row["options"]),visualization=row["visualization"],
                source_language=getattr(self,"pending_language",None) or load_preferences(self.db)["language"]))
        cache_id=self._cache_id_for(config)
        def completed(_result):
            cache=self._cache()
            cache.pop(cache_id,None)
            self.db.set_json_setting(CACHE_KEY,cache)
            self._reset_controls()
        self.active_session=AssessmentSessionWidget(self.db,questions,mode="practice",subject=subject,topic=topic,
            on_complete=completed,
            source="ai",sound_manager=self.sound_manager,on_mistakes=self.on_mistakes,
            on_topics=self._return_to_config,on_xp_changed=self.on_xp_changed)
        self.root.addWidget(self.active_session); self.root.setCurrentWidget(self.active_session)
        if self.preferences_applier:self.preferences_applier()

    def _return_to_config(self):
        self.root.setCurrentWidget(self.config_page)
        if self.active_session and self.active_session.result is not None:
            session=self.active_session
            self.active_session=None
            self.root.removeWidget(session)
            session.shutdown()
            session.deleteLater()
            self._reset_controls()

