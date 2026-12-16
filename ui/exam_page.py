"""Discipline-wide, untimed 15-question exam with persistent per-subject cooldown."""
from ui.i18n import bind_message as _bind_ui_message, tr as _ui_tr

import json
import random
from ui.i18n import bind_message, format_datetime as format_ru_datetime, language_state, message, on_language_changed, topic_title, tr
from core.content_language import localize_question
from collections import defaultdict
from datetime import datetime, timedelta
from pathlib import Path

from PySide6.QtCore import Qt, QTimer, QThread, Signal
from PySide6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QLabel, QPushButton, QFrame,
    QStackedWidget, QScrollArea,
)

from core.assessment_store import AssessmentStore
from core.exam_rules import seconds_until_retake, grade_for, RETAKE_DELAY
from core.catalog import CatalogStore
from core.lesson_ids import stable_id
from core.questions import Question
from ui.assessment import AssessmentResultWidget, AssessmentSessionWidget, _question_from_dict

ROOT = Path(__file__).resolve().parents[1]
SCALE = json.loads((ROOT / "data" / "exam_grading.json").read_text(encoding="utf-8"))
EXAM_QUESTION_COUNT = 15
MIN_EXAM_QUESTIONS = EXAM_QUESTION_COUNT
MIN_EXAM_TOPICS = 2
_ACTIVE_EXAM_WORKERS=set()


def active_exam_requests():
    return tuple(_ACTIVE_EXAM_WORKERS)


def _release_exam_worker(worker):
    _ACTIVE_EXAM_WORKERS.discard(worker)
    worker.deleteLater()


class ExamApiWorker(QThread):
    succeeded=Signal(object)
    failed=Signal(str)

    def __init__(self,client,path,payload=None,headers=None,parent=None):
        super().__init__(parent)
        self.client=client;self.path=path;self.payload=payload;self.headers=headers

    def run(self):
        try:self.succeeded.emit(self.client.api_request("POST",self.path,self.payload,headers=self.headers))
        except Exception as error:self.failed.emit(str(error)[:240])

    def cancel(self):
        self.requestInterruption()
        cancel=getattr(self.client,"cancel_pending_requests",None)
        if callable(cancel):cancel()


def select_exam_questions(pool, *, count=EXAM_QUESTION_COUNT, minimum_topics=MIN_EXAM_TOPICS, rng=None):
    """Sample uniquely, spreading the set across topics whenever the bank allows."""
    rng = rng or random
    unique = []
    seen = set()
    for question in pool:
        if question.id not in seen:
            seen.add(question.id); unique.append(question)
    topics=defaultdict(list)
    for question in unique: topics[question.topic].append(question)
    if len(unique)<count or len(topics)<minimum_topics:
        return []
    topic_names=list(topics); rng.shuffle(topic_names)
    selected=[]
    for topic in topic_names:
        if len(selected)>=count: break
        selected.append(rng.choice(topics[topic]))
    selected_ids={item.id for item in selected}
    remaining=[item for item in unique if item.id not in selected_ids]
    selected.extend(rng.sample(remaining,count-len(selected)))
    rng.shuffle(selected)
    return selected


def _question_count_message(pool, required=EXAM_QUESTION_COUNT, minimum_topics=MIN_EXAM_TOPICS):
    topics={item.topic for item in pool}
    details=message("Доступно {count} вопросов; требуется {required}.",count=len(pool),required=required)
    if len(pool)>=required and len(topics)<minimum_topics:
        details+=" "+message("Они охватывают {count} тем; для экзамена минимум из {required} тем.",count=len(topics),required=minimum_topics)
    elif len(pool)>=required:
        details+=" "+message("Банк охватывает {count} тем.",count=len(topics))
    return details


class ExamPage(QWidget):
    def __init__(self, db, subject, on_xp_changed=None, question_provider=None,
                 question_count=EXAM_QUESTION_COUNT, minimum_topics=MIN_EXAM_TOPICS,
                 on_mistakes=None, on_topics=None, sound_manager=None, online_client=None):
        super().__init__()
        self.db=db; self.subject=subject; self.on_xp_changed=on_xp_changed
        self.sound_manager=sound_manager
        self.online_client=online_client;self.exam_worker=None;self.pending_result=None
        self.catalog=CatalogStore(db.conn)
        self.question_provider=question_provider or self.catalog.questions_for_subject
        self.question_count=int(question_count); self.minimum_topics=int(minimum_topics)
        self.on_mistakes=on_mistakes; self.on_topics=on_topics
        self.store=AssessmentStore(db); self.questions=[]; self.mode="idle"
        self.setObjectName("ExamWorkspace")
        self.layout=QVBoxLayout(self); self.layout.setContentsMargins(0,0,0,0)
        self.stack=QStackedWidget(); self.layout.addWidget(self.stack)
        self.timer=QTimer(self); self.timer.setInterval(1000); self.timer.timeout.connect(self._refresh_countdown)
        self.session_widget=None; self.gate_page=None; self.countdown=None; self.start_button=None
        self.current_definition=None
        self.refresh_gate()
        on_language_changed(self,self._change_language)

    def _change_language(self, language):
        if self.gate_page is not None and self.stack.currentWidget() is self.gate_page:
            self.refresh_gate()

    def _pool(self):
        try:
            return [question for question in self.question_provider(self.subject)
                    if question.subject==self.subject and question.source!="cloud"]
        except (OSError, ValueError, json.JSONDecodeError):
            return []

    def _clear_stack(self):
        while self.stack.count():
            widget=self.stack.widget(0); self.stack.removeWidget(widget)
            widget.deleteLater()

    def refresh_gate(self):
        saved=self.store.load_session("exam",self.subject)
        if not saved or saved.get("status")!="in_progress":
            saved=self.store.active_website_exam(self.subject)
        if saved and saved.get("status")=="in_progress" and not self.session_widget:
            questions=[_question_from_dict(item) for item in saved.get("questions",[])]
            if questions and (not str(saved.get("source","")).startswith("website:") or saved.get("server_attempt_id")):
                self.current_definition=saved.get("exam_definition")
                self._open_session(questions,source=saved.get("source","standard"),
                    shuffle=False,duration_minutes=int(saved.get("duration_seconds") or 0)//60); return
        # A saved in-progress attempt is resumed rather than replaced by a new one.
        if self.session_widget and self.session_widget.session.get("status")=="in_progress":
            self.stack.setCurrentWidget(self.session_widget); return
        self.timer.stop(); self._clear_stack(); self.session_widget=None
        pool=self._pool(); history=self.db.exam_history(self.subject); last=history[0] if history else None
        definitions=self.catalog.exams_for_subject(self.subject)
        wait=seconds_until_retake(last["finished_at"]) if last else 0
        ready_questions=select_exam_questions(pool,count=self.question_count,minimum_topics=self.minimum_topics)
        ready=bool(ready_questions)
        self.mode="lock" if wait else "idle"
        page=QWidget(); outer=QVBoxLayout(page); outer.setContentsMargins(0,8,0,0); outer.setSpacing(12)
        header=QFrame(); header.setObjectName("Hero"); h=QVBoxLayout(header); h.setContentsMargins(18,16,18,16)
        title=QLabel(message("Экзамен · {subject}",subject=tr(self.subject))); title.setObjectName("Title"); title.setWordWrap(True); h.addWidget(title)
        intro=QLabel("15 случайных заданий из разных тем дисциплины · без лимита времени · ответы и пояснения открываются после завершения.")
        intro.setWordWrap(True); intro.setObjectName("Muted"); h.addWidget(intro); outer.addWidget(header)
        if definitions:
            published,published_layout=self._card("Экзамены Website Admin"); outer.addWidget(published)
            for definition in definitions:
                count=int(definition.get("question_count") or 0)
                row=QHBoxLayout(); label=QLabel(message("{title} · заданий: {count} · {minutes} мин. · проверка сервером",title=definition.get("title") or tr("Экзамен"),count=count,minutes=definition.get("duration_minutes") or 0))
                label.setWordWrap(True); row.addWidget(label,1)
                button=QPushButton("Начать"); button.setEnabled(self.online_client is not None and wait==0)
                button.clicked.connect(lambda _=False,exam=definition:self.start_published_exam(exam))
                row.addWidget(button); published_layout.addLayout(row)
        bank,bank_layout=self._card("Готовность банка вопросов"); outer.addWidget(bank)
        coverage=_question_count_message(pool,self.question_count,self.minimum_topics)
        self.availability=QLabel(coverage); self.availability.setWordWrap(True); bank_layout.addWidget(self.availability)
        if ready:
            available_topics=len({question.topic for question in pool})
            status=QLabel(message("Экзамен сформируется из {count} вопросов по {topics} темам. Внутри попытки вопросы не повторяются.",
                count=self.question_count,topics=available_topics))
            status.setStyleSheet("color:#65dfb1"); status.setWordWrap(True); bank_layout.addWidget(status)
        else:
            status=QLabel("Экзамен пока недоступен. Пополняйте банки тем этой дисциплины; задания из других дисциплин не используются.")
            status.setObjectName("Muted"); status.setWordWrap(True); bank_layout.addWidget(status)
        controls=QHBoxLayout(); self.start_button=QPushButton("Начать экзамен"); self.start_button.setObjectName("Accent")
        self.start_button.setEnabled(ready and wait==0); self.start_button.clicked.connect(self.start_exam); controls.addWidget(self.start_button)
        if self.on_topics:
            topics=QPushButton("Перейти к темам"); topics.clicked.connect(self.on_topics); controls.addWidget(topics)
        outer.addLayout(controls)
        self.countdown=QLabel(); self.countdown.setObjectName("Muted"); self.countdown.setWordWrap(True); outer.addWidget(self.countdown)
        if history:
            history_title=QLabel("История экзаменов"); history_title.setStyleSheet("font-size:17px;font-weight:750"); outer.addWidget(history_title)
            history_scroll=QScrollArea(); history_scroll.setWidgetResizable(True); history_scroll.setFrameShape(QFrame.Shape.NoFrame)
            host=QWidget(); history_layout=QVBoxLayout(host); history_layout.setContentsMargins(0,0,0,0); history_layout.setSpacing(8)
            for record in history:
                row=QFrame(); row.setObjectName("Card"); row_layout=QHBoxLayout(row)
                percent=round(record["correct"]*100/record["total"]) if record["total"] else 0
                label=QLabel(message("{date} · {correct}/{total} · {percent}% · оценка {grade}",date=format_ru_datetime(record["finished_at"]),correct=record["correct"],total=record["total"],percent=percent,grade=record["grade"]))
                label.setWordWrap(True); row_layout.addWidget(label,1)
                view=QPushButton("Разбор"); view.clicked.connect(lambda _=False,exam_id=record["id"]:self.review_exam(exam_id)); row_layout.addWidget(view)
                history_layout.addWidget(row)
            history_layout.addStretch(1); history_scroll.setWidget(host); outer.addWidget(history_scroll,1)
        else: outer.addStretch(1)
        from ui.i18n import retranslate_widgets
        retranslate_widgets(page,language_state.language)
        self.gate_page=page; self.stack.addWidget(page); self.stack.setCurrentWidget(page)
        self._refresh_countdown()
        if self.mode=="lock": self.timer.start()

    @staticmethod
    def _card(title=None):
        frame=QFrame(); frame.setObjectName("Card"); layout=QVBoxLayout(frame); layout.setContentsMargins(14,12,14,14); layout.setSpacing(9)
        if title:
            label=bind_message(QLabel(),title); label.setStyleSheet("font-size:14px;font-weight:750"); layout.addWidget(label)
        return frame,layout

    def _refresh_countdown(self):
        if not self.countdown or self.mode!="lock": return
        last=self.db.last_exam(self.subject)
        remaining=seconds_until_retake(last["finished_at"]) if last else 0
        if remaining:
            finished=datetime.fromisoformat(last["finished_at"])
            available=finished+RETAKE_DELAY
            self.countdown.setText(message("Повторная сдача доступна {date} · осталось {time}. Просмотр результатов и истории доступен.",date=format_ru_datetime(available),time=f"{remaining//3600:02d}:{remaining%3600//60:02d}:{remaining%60:02d}"))
            if self.start_button: self.start_button.setEnabled(False)
        else:
            _bind_ui_message(self.countdown, "12-часовой интервал завершён. Можно начать новую попытку.", setter='setText')
            if self.start_button: self.start_button.setEnabled(bool(select_exam_questions(self._pool(),count=self.question_count,minimum_topics=self.minimum_topics)))
            self.mode="idle"; self.timer.stop()

    def showEvent(self,event):
        super().showEvent(event)
        if self.mode=="lock": self.timer.start()

    def hideEvent(self,event):
        super().hideEvent(event)

    def start_exam(self):
        # Check the durable exam record on every start; navigating or reopening cannot bypass it.
        if self.session_widget and self.session_widget.session.get("status")=="in_progress":
            self.stack.setCurrentWidget(self.session_widget);return
        last=self.db.last_exam(self.subject)
        if last and seconds_until_retake(last["finished_at"]):
            self.refresh_gate(); return
        if self.store.load_session("exam",self.subject):
            self.refresh_gate(); return
        pool=self._pool()
        selected=select_exam_questions(pool,count=self.question_count,minimum_topics=self.minimum_topics)
        if not selected:
            self.refresh_gate(); return
        self.current_definition=None
        self._open_session(selected)

    def _definition_questions(self,definition,pool=None):
        pool=self._pool() if pool is None else pool
        by_id={q.id:q for q in pool}
        explicit=definition.get("question_ids") or []
        if explicit:
            return [by_id[qid] for qid in dict.fromkeys(explicit) if qid in by_id]
        topics=set(definition.get("topic_ids") or [])
        from core.lesson_ids import stable_id
        return [q for q in pool if not topics or stable_id(q.topic) in topics]

    def start_published_exam(self,definition):
        if self.session_widget and self.session_widget.session.get("status")=="in_progress":
            self.stack.setCurrentWidget(self.session_widget);return
        current=next((row for row in self.catalog.exams_for_subject(self.subject)
                      if row["id"]==definition["id"]),None)
        if not current:return self.refresh_gate()
        last=self.db.last_exam(self.subject)
        if last and seconds_until_retake(last["finished_at"]):return self.refresh_gate()
        if self.online_client is None or self.exam_worker is not None:return
        self.current_definition=current
        self._exam_request(f"/exams/{current['id']}/start",None,self._exam_started)

    def _exam_request(self,path,payload,on_success,headers=None):
        worker=ExamApiWorker(self.online_client,path,payload,headers)
        _ACTIVE_EXAM_WORKERS.add(worker)
        self.exam_worker=worker
        worker.succeeded.connect(on_success)
        worker.failed.connect(self._exam_failed)
        worker.finished.connect(self._exam_worker_finished)
        worker.finished.connect(lambda w=worker:_release_exam_worker(w))
        worker.start()

    def _exam_worker_finished(self):
        worker=self.sender()
        if worker is self.exam_worker:self.exam_worker=None

    def _exam_failed(self,message):
        if self.pending_result is not None and self.session_widget:
            self.session_widget.server_submission_failed(_ui_tr("Не удалось проверить экзамен. Попробуйте ещё раз."))
            self.pending_result=None
        elif self.gate_page:
            _bind_ui_message(self.countdown,"Не удалось начать экзамен. Попробуйте ещё раз.")

    def _exam_started(self,response):
        definition=self.current_definition
        if not isinstance(response,dict) or not isinstance(response.get("questions"),list) or not response.get("id"):
            self._exam_failed("Сервер вернул неполную попытку")
            return
        if response.get("version"):
            definition={**definition,"version":response["version"]}
            self.current_definition=definition
        topics={stable_id(topic):topic for subject in json.loads((ROOT/"data"/"subjects.json").read_text(encoding="utf-8"))
                for topic in subject["topics"]}
        questions=[Question(id=row["id"],subject=self.subject,topic=topics.get(row.get("topic_id"),""),
                            prompt=row["question_text"],answer_type=row["question_type"],
                            expected_answer=None,explanation="",difficulty=row.get("difficulty") or "medium",
                            options=tuple(row.get("options") or ()),image=row.get("image_url"),
                            materials=tuple(row.get("formulas") or ()),source="server_exam",
                            translations=row.get("display_translations") or {},
                            visualization={"match_prompts":row.get("match_prompts") or [],
                                           "match_choices":row.get("match_choices") or []})
                   for row in response["questions"]]
        questions=[localize_question(question,language_state.language) for question in questions]
        source=f"website:{definition['id']}:{response['id']}"
        self._open_session(questions,source=source,shuffle=False,
                           duration_minutes=definition.get("duration_minutes"))
        self.session_widget.session["server_attempt_id"]=response["id"]
        self.session_widget.session["deadline_at"]=response.get("deadline")
        self.session_widget._save_session()

    def _open_session(self,questions,source="standard",shuffle=True,duration_minutes=None):
        self.mode="exam"; self.timer.stop(); self.questions=list(questions)
        self.session_widget=AssessmentSessionWidget(
            self.db,questions,mode="exam",subject=self.subject,on_complete=self._save_exam,
            on_mistakes=self._open_mistakes,on_history=self.show_history,
            on_topics=self.on_topics,on_xp_changed=self.on_xp_changed,
            question_count=self.question_count,
            sound_manager=self.sound_manager,source=source,shuffle=shuffle,
            duration_minutes=duration_minutes,server_graded=source.startswith("website:"),
        )
        self.questions=self.session_widget.questions
        if self.current_definition and not self.session_widget.session.get("exam_definition"):
            self.session_widget.session["exam_definition"]=self.current_definition
            self.session_widget._save_session()
        self.session_widget.setObjectName("ExamAttempt")
        self.stack.addWidget(self.session_widget); self.stack.setCurrentWidget(self.session_widget)

    def _save_exam(self,result):
        definition=getattr(self,"current_definition",None)
        if definition and self.session_widget and self.session_widget.server_graded:
            if self.exam_worker is not None:return
            self.pending_result=result
            attempt_id=self.session_widget.session.get("server_attempt_id")
            self._exam_request("/exams/submit",{"exam_id":attempt_id,"answers":result["answers"]},
                               self._exam_submitted,headers={"Idempotency-Key":result["session_id"]})
            return
        if definition:
            points=round(result["correct"]*float(definition.get("max_points") or result["total"])/max(result["total"],1),2)
            result.update(exam_definition_id=definition["id"],exam_version=definition["version"],
                          exam_title=definition.get("title"),score=points,
                          passed=points>=float(definition.get("pass_points") or 0))
        rows=[]
        for item in result["items"]:
            rows.append({**item,"session_id":result["session_id"],"elapsed_seconds":result["elapsed_seconds"],
                         "exam_definition_id":result.get("exam_definition_id"),"exam_version":result.get("exam_version"),
                         "exam_title":result.get("exam_title"),"score":result.get("score"),"passed":result.get("passed")})
        grade=grade_for(result["correct"],result["total"],SCALE)
        exam_id=self.db.save_exam(self.subject,result["correct"],result["total"],grade,rows,result["finished_at"])
        result["grade"]=grade; result["exam_id"]=exam_id
        result["retake_available_at"]=(datetime.fromisoformat(result["finished_at"])+RETAKE_DELAY).isoformat(timespec="seconds")
        if grade>=3:
            self.db.award_xp(50)
            if self.on_xp_changed: self.on_xp_changed()
        self.mode="results"
        return result

    def _exam_submitted(self,response):
        pending=self.pending_result
        if not pending or not isinstance(response,dict) or "exam_points" not in response:
            self._exam_failed("Сервер вернул неполный результат")
            return
        self.pending_result=None
        definition=self.current_definition
        details={row["question_id"]:row for row in response.get("details",[])}
        items=[]
        for question in self.session_widget.questions:
            detail=details.get(question.id,{})
            answer=next((row["answer"] for row in pending["answers"] if row["question_id"]==question.id),"")
            items.append({"question_id":question.id,"subject":question.subject,"topic":question.topic,
                          "prompt":question.source_prompt or question.prompt,"answer_type":question.answer_type,"answer":answer,
                          "correct":bool(detail.get("is_correct")),"skipped":answer in ("",None,[]),
                          "explanation":detail.get("explanation") or "","options":list(question.options),
                          "source":"server_exam","visualization":question.visualization,
                          "image":question.image,"materials":list(question.materials)})
        correct=int(response["correct_answers"]);total=len(items);skipped=sum(row["skipped"] for row in items)
        finished=pending["finished_at"]
        result={"session_id":pending["session_id"],"mode":"exam","subject":self.subject,
                "source":"website","correct":correct,"total":total,"skipped":skipped,
                "incorrect":total-correct-skipped,"percent":round(float(response["score"])),
                "grade":grade_for(correct,total,SCALE),"elapsed_seconds":pending["elapsed_seconds"],
                "finished_at":finished,"items":items,"exam_definition_id":definition["id"],
                "exam_version":definition["version"],"exam_title":definition.get("title"),
                "score":response["exam_points"],"passed":response["passed"]}
        rows=[{**row,"session_id":result["session_id"],"elapsed_seconds":result["elapsed_seconds"],
               "exam_definition_id":result["exam_definition_id"],"exam_version":result["exam_version"],
               "exam_title":result["exam_title"],"score":result["score"],"passed":result["passed"]}
              for row in items]
        exam_id=self.db.save_exam(self.subject,correct,total,result["grade"],rows,finished,queue_online=False)
        result["exam_id"]=exam_id
        result["retake_available_at"]=(datetime.fromisoformat(finished)+RETAKE_DELAY).isoformat(timespec="seconds")
        self.mode="results"
        self.session_widget.complete_server_result(result)

    def finish_exam(self):
        if self.session_widget: return self.session_widget.finish_session()
        return None

    def show_history(self):
        history=self.db.exam_history(self.subject)
        page=QWidget(); outer=QVBoxLayout(page); outer.setContentsMargins(0,8,0,0)
        frame,layout=self._card("История экзаменов"); outer.addWidget(frame)
        back=QPushButton("← Назад"); back.clicked.connect(lambda:self.stack.setCurrentWidget(self.session_widget or self.gate_page)); layout.addWidget(back,0,Qt.AlignmentFlag.AlignLeft)
        for row in history:
            line=QHBoxLayout(); percent=round(row["correct"]*100/row["total"]) if row["total"] else 0
            label=QLabel(message("{date} · {correct}/{total} · {percent}% · оценка {grade}",date=format_ru_datetime(row["finished_at"]),correct=row["correct"],total=row["total"],percent=percent,grade=row["grade"])); label.setWordWrap(True); line.addWidget(label,1)
            button=QPushButton("Открыть результат"); button.clicked.connect(lambda _=False,exam_id=row["id"]:self.review_exam(exam_id)); line.addWidget(button); layout.addLayout(line)
        if not history: layout.addWidget(QLabel("Завершённых попыток пока нет."))
        self.stack.addWidget(page); self.stack.setCurrentWidget(page)
        return page

    def review_exam(self,exam_id):
        record=self.db.exam_by_id(exam_id)
        if not record: return
        saved=record["results"] if isinstance(record["results"],list) else json.loads(record["results"])
        items=[]
        for row in saved:
            answer=row.get("answer",""); skipped=answer in ("",None,[])
            items.append({
                **row,
                "question_id":row.get("question_id",str(len(items))),
                "subject":row.get("subject",record["subject"]),
                "topic":row.get("topic",""),
                "prompt":row.get("prompt",row.get("question","Задание из сохранённого экзамена")),
                "answer_type":row.get("answer_type","short_text"),
                "expected":row.get("expected",row.get("expected_answer",row.get("correct_answer",""))),
                "explanation":row.get("explanation","Подробное объяснение отсутствует в старой записи."),
                "options":row.get("options",[]),
                "skipped":row.get("skipped",skipped),
            })
        session_id=items[0].get("session_id") if items else None
        elapsed=items[0].get("elapsed_seconds",0) if items else 0
        skipped=sum(bool(item.get("skipped")) for item in items)
        review={"session_id":session_id,"mode":"exam","subject":record["subject"],"topic":None,
            "correct":record["correct"],"total":record["total"],"skipped":skipped,
            "incorrect":record["total"]-record["correct"]-skipped,
            "percent":round(record["correct"]*100/record["total"]) if record["total"] else 0,
            "grade":record["grade"],"elapsed_seconds":elapsed,"finished_at":record["finished_at"],"items":items}
        if items and items[0].get("exam_definition_id"):
            review.update({key:items[0].get(key) for key in
                           ("exam_definition_id","exam_version","exam_title","score","passed")})
        page=AssessmentResultWidget(review,on_mistakes=lambda:self._open_mistakes(session_id) if self.on_mistakes and session_id else None,
            on_history=self.show_history,on_topics=self.on_topics)
        self.stack.addWidget(page); self.stack.setCurrentWidget(page)
        return page

    def _open_mistakes(self,session_id):
        if self.on_mistakes: self.on_mistakes(session_id)


